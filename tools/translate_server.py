#!/usr/bin/env python3
"""Verta glasses — translation server (v1).

    microphone (this machine) -> cloud STT -> translation -> NDJSON/WebSocket
                                                       -> ESP32-S3 glasses

The glasses connect *to* this server (they are the WebSocket client), so run it
on a laptop/PC/Raspberry Pi that is on the same Wi-Fi as the glasses:

    export OPENAI_API_KEY=sk-...          # or GEMINI_API_KEY=...
    python3 tools/translate_server.py --provider openai --dst-lang zh

Then point the glasses at ws://<this-machine-ip>:8765/v1 (the SoftAP setup page
asks for exactly that URI).

Providers
    demo     canned bilingual phrases, no key, no microphone — smoke test
    text     type lines on stdin:  "source || translation"  (or just translation)
    openai   /v1/audio/transcriptions + streaming chat translation
    gemini   one generateContent call with inline WAV (STT + translation)

Protocol: docs/protocol.md.  Each final subtitle is
    {"v":1,"t":"sub","id":7,"k":"final","txt":"你好","src":"Hello","ttl":8000}

No third-party packages beyond aiohttp and sounddevice (only needed for real
microphone capture).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import logging
import math
import os
import queue
import signal
import socket
import sys
import tempfile
import time
import wave
from array import array
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, List, Optional, Sequence, Tuple

try:
    from aiohttp import ClientSession, FormData, WSMsgType, web
except ImportError:  # pragma: no cover
    sys.stderr.write("aiohttp is required:  python3 -m pip install -r tools/requirements.txt\n")
    raise

LOG = logging.getLogger("verta")

# --------------------------------------------------------------------------- #
# Protocol helpers
# --------------------------------------------------------------------------- #

PROTOCOL_VERSION = 1

LANG_NAMES = {
    "zh": "Simplified Chinese",
    "zh-cn": "Simplified Chinese",
    "zh-tw": "Traditional Chinese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ru": "Russian",
    "ar": "Arabic",
    "th": "Thai",
    "vi": "Vietnamese",
    "id": "Indonesian",
    "pt": "Portuguese",
    "it": "Italian",
}


def lang_name(code: str) -> str:
    return LANG_NAMES.get(code.lower(), code)


def ndjson(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def translation_system_prompt(
    dst_lang: str, context: Sequence[Tuple[str, str]], json_reply: bool = False
) -> str:
    prompt = (
        "You are a real-time interpreter for smart glasses. "
        "Translate the user's transcript into %s. "
        "Keep it short and natural, at most about 80 characters. "
        "Output ONLY the translation: no quotes, no notes, no romanization."
        % lang_name(dst_lang)
    )
    if json_reply:
        prompt = (
            "You are a real-time interpreter for smart glasses. "
            "First transcribe the speech in the audio, then translate it into %s. "
            "Keep the translation short and natural (at most about 80 characters). "
            "Reply with JSON only, exactly this shape: "
            '{"src":"transcript","dst":"translation","slang":"BCP-47 source language"}'
            % lang_name(dst_lang)
        )
    if context:
        recent = "\n".join("%s => %s" % (s, d) for s, d in list(context)[-3:])
        prompt += "\nRecent conversation for context (do not repeat it):\n" + recent
    return prompt


def parse_translation_json(text: str, dst_lang: str) -> "Subtitle":
    clean = text.strip()
    if clean.startswith("```"):
        clean = clean.strip("`")
        if clean.startswith("json"):
            clean = clean[4:]
    try:
        obj = json.loads(clean)
        return Subtitle(
            src=str(obj.get("src", "")).strip(),
            dst=str(obj.get("dst", "")).strip(),
            src_lang=str(obj.get("slang", "")),
            dst_lang=dst_lang,
        )
    except (json.JSONDecodeError, AttributeError):
        LOG.warning("model returned non-JSON: %s", clean[:120])
        return Subtitle(src="", dst=clean)


@dataclass
class Subtitle:
    src: str
    dst: str
    src_lang: str = ""
    dst_lang: str = ""
    ttl_ms: int = 8000


class Hub:
    """Connected glasses + fan-out of subtitle messages."""

    def __init__(self) -> None:
        self.clients: set[web.WebSocketResponse] = set()
        self.last: Deque[dict] = deque(maxlen=20)
        self.next_id = 1
        self.rx = 0
        self.tx = 0
        self.started = time.time()
        self.backend_name = "none"

    def alloc_id(self) -> int:
        ident = self.next_id
        self.next_id = self.next_id + 1 if self.next_id < 0xFFFFFFFF else 1
        return ident

    async def _send(self, line: str) -> int:
        sent = 0
        for ws in list(self.clients):
            if ws.closed:
                self.clients.discard(ws)
                continue
            try:
                await ws.send_str(line)
                sent += 1
            except (ConnectionResetError, RuntimeError):
                self.clients.discard(ws)
        if sent:
            self.tx += 1
        return sent

    async def subtitle(self, sub: Subtitle, ident: int, final: bool) -> None:
        if not sub.dst and not sub.src:
            return
        msg = {
            "v": PROTOCOL_VERSION,
            "t": "sub",
            "id": ident,
            "k": "final" if final else "partial",
            "txt": (sub.dst or sub.src)[:500],
        }
        if sub.src:
            msg["src"] = sub.src[:500]
        if sub.src_lang:
            msg["slang"] = sub.src_lang
        if sub.dst_lang:
            msg["lang"] = sub.dst_lang
        if final:
            msg["ttl"] = max(500, min(120000, sub.ttl_ms))
            self.last.appendleft({"ts": time.time(), "src": sub.src, "dst": sub.dst})
        await self._send(ndjson(msg))
        LOG.info("%s  %s  ->  %s", "FINAL  " if final else "partial", sub.src, sub.dst)

    async def error(self, text: str) -> None:
        await self._send(ndjson({"v": PROTOCOL_VERSION, "t": "err", "error": text[:300]}))

    async def clear(self) -> None:
        await self._send(ndjson({"v": PROTOCOL_VERSION, "t": "clear"}))
        self.last.clear()


# --------------------------------------------------------------------------- #
# Audio helpers
# --------------------------------------------------------------------------- #


def wav_bytes(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def rms16(chunk: bytes) -> float:
    try:
        import audioop  # deprecated, removed in 3.13

        return float(audioop.rms(chunk, 2))
    except Exception:
        samples = array("h")
        samples.frombytes(chunk[: len(chunk) // 2 * 2])
        if not samples:
            return 0.0
        return math.sqrt(sum(v * v for v in samples) / len(samples))


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class Microphone:
    """sounddevice capture -> thread-safe queue of s16le chunks."""

    def __init__(self, rate: int, device: Optional[int], block_ms: int = 30) -> None:
        try:
            import sounddevice as sd
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "sounddevice is required for microphone mode: "
                "python3 -m pip install sounddevice"
            ) from exc
        self._sd = sd
        self.rate = rate
        self.blocksize = max(1, int(rate * block_ms / 1000))
        self.q: "queue.Queue[bytes]" = queue.Queue(maxsize=400)
        self.stream = sd.RawInputStream(
            samplerate=rate,
            blocksize=self.blocksize,
            device=device,
            channels=1,
            dtype="int16",
            callback=self._callback,
        )

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        if status:
            LOG.debug("audio status: %s", status)
        try:
            self.q.put_nowait(bytes(indata))
        except queue.Full:
            pass  # drop oldest? better to drop new than block the audio thread

    def start(self) -> None:
        self.stream.start()
        LOG.info("microphone open: %d Hz, block %d frames", self.rate, self.blocksize)

    def stop(self) -> None:
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass

    def get(self, timeout: float = 1.0) -> Optional[bytes]:
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None


# --------------------------------------------------------------------------- #
# Backends
# --------------------------------------------------------------------------- #

PartialFn = Callable[[str, str], "asyncio.Future"]


class LocalWhisper:
    """faster-whisper on this machine: free, private, no API quota."""

    def __init__(self, model_size: str, device: str, compute_type: str, language: str) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "faster-whisper is not installed: "
                "python3 -m pip install -r tools/requirements-local-stt.txt"
            ) from exc
        self.language = None if language in ("", "auto") else language
        LOG.info("loading faster-whisper %s (%s/%s)...", model_size, device, compute_type)
        # Prefer the cached snapshot: without this faster-whisper asks
        # huggingface.co for the model revision first, which stalls for over a
        # minute on blocked/slow networks even when the model is already local.
        try:
            self.model = WhisperModel(
                model_size, device=device, compute_type=compute_type, local_files_only=True
            )
        except Exception:
            LOG.info("model %s is not cached yet, downloading...", model_size)
            self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        LOG.info("local STT ready")

    def _run(self, wav: bytes) -> str:
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            with open(path, "wb") as fh:
                fh.write(wav)
            segments, info = self.model.transcribe(
                path,
                language=self.language,
                beam_size=1,
                vad_filter=False,
                condition_on_previous_text=False,
            )
            text = "".join(seg.text for seg in segments).strip()
            LOG.info("STT %.2fs: %s", info.duration, text or "<silence>")
            return text
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    async def transcribe(self, wav: bytes) -> str:
        return await asyncio.get_running_loop().run_in_executor(None, self._run, wav)


class Backend:
    name = "none"

    async def translate(
        self,
        wav: bytes,
        context: Sequence[Tuple[str, str]],
        on_partial: Optional[PartialFn] = None,
    ) -> Subtitle:
        raise NotImplementedError


class DemoBackend(Backend):
    """Canned phrases; no network, no microphone."""

    name = "demo"
    PHRASES: List[Tuple[str, str]] = [
        ("Where is the train station?", "火车站在哪里？"),
        ("Could you speak a little slower, please?", "你能说慢一点吗？"),
        ("I would like a table for two.", "我想要一张两人的桌子。"),
        ("How much does this cost?", "这个多少钱？"),
        ("The meeting starts at nine thirty.", "会议九点半开始。"),
        ("Please take me to this address.", "请带我去这个地址。"),
        ("Do you have this in a larger size?", "这个有大一号的吗？"),
        ("Thank you, that was very helpful.", "谢谢，很有帮助。"),
    ]

    async def translate(
        self,
        wav: bytes,
        context: Sequence[Tuple[str, str]],
        on_partial: Optional[PartialFn] = None,
    ) -> Subtitle:
        src, dst = self.PHRASES[0]
        return Subtitle(src=src, dst=dst, src_lang="en", dst_lang="zh")


class OpenAIBackend(Backend):
    name = "openai"

    def __init__(self, args: argparse.Namespace, session: ClientSession) -> None:
        self.args = args
        self.session = session
        self.key = os.environ.get("OPENAI_API_KEY", "")
        if not self.key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        self.base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.stt_model = args.stt_model or "gpt-4o-mini-transcribe"
        self.chat_model = args.chat_model
        self.max_tokens = 220
        self.local_stt = None
        if getattr(args, "stt_provider", "api") == "local":
            self.local_stt = LocalWhisper(
                args.local_stt_model, args.local_stt_device, args.local_stt_compute,
                args.src_lang,
            )

    @property
    def headers(self) -> dict:
        return {"Authorization": "Bearer " + self.key}

    def _extra_body(self) -> dict:
        """Provider-specific fields merged into chat-completions payloads."""
        return {}

    async def transcribe(self, wav: bytes) -> str:
        if self.local_stt is not None:
            return await self.local_stt.transcribe(wav)
        return await self._transcribe(wav)

    async def _transcribe(self, wav: bytes) -> str:
        form = FormData()
        form.add_field("file", wav, filename="utterance.wav", content_type="audio/wav")
        form.add_field("model", self.stt_model)
        if self.args.src_lang and self.args.src_lang != "auto":
            form.add_field("language", self.args.src_lang)
        form.add_field("response_format", "json")
        async with self.session.post(
            self.base + "/audio/transcriptions",
            headers=self.headers,
            data=form,
            timeout=60,
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise RuntimeError("STT HTTP %d: %s" % (resp.status, body[:200]))
            return str(json.loads(body).get("text", "")).strip()

    def _messages(self, src: str, context: Sequence[Tuple[str, str]]) -> List[dict]:
        return [
            {"role": "system", "content": translation_system_prompt(self.args.dst_lang, context)},
            {"role": "user", "content": src},
        ]

    async def translate(
        self,
        wav: bytes,
        context: Sequence[Tuple[str, str]],
        on_partial: Optional[PartialFn] = None,
    ) -> Subtitle:
        src = await self.transcribe(wav)
        if not src:
            return Subtitle(src="", dst="")
        if not self.args.partials:
            return Subtitle(src=src, dst=await self._translate_full(src, context))

        # Streaming translation: push partials as tokens arrive.
        payload = {
            "model": self.chat_model,
            "messages": self._messages(src, context),
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
            "stream": True,
            **self._extra_body(),
        }
        acc = ""
        async with self.session.post(
            self.base + "/chat/completions",
            headers={**self.headers, "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        ) as resp:
            if resp.status != 200:
                body = await resp.text()
                raise RuntimeError("translate HTTP %d: %s" % (resp.status, body[:200]))
            while True:
                raw = await resp.content.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content", "")
                except (KeyError, IndexError, json.JSONDecodeError):
                    continue
                if delta:
                    acc += delta
                    if on_partial:
                        await on_partial(src, acc)
        return Subtitle(src=src, dst=acc.strip())

    async def _translate_full(self, src: str, context: Sequence[Tuple[str, str]]) -> str:
        payload = {
            "model": self.chat_model,
            "messages": self._messages(src, context),
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
            **self._extra_body(),
        }
        async with self.session.post(
            self.base + "/chat/completions",
            headers={**self.headers, "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise RuntimeError("translate HTTP %d: %s" % (resp.status, body[:200]))
            data = json.loads(body)
        return data["choices"][0]["message"]["content"].strip()


class GeminiBackend(Backend):
    """One call does speech recognition and translation."""

    name = "gemini"

    def __init__(self, args: argparse.Namespace, session: ClientSession) -> None:
        self.args = args
        self.session = session
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
        if not self.key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        self.base = os.environ.get(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/")
        self.model = args.model or "gemini-2.5-flash"

    def _prompt(self, context: Sequence[Tuple[str, str]]) -> str:
        return translation_system_prompt(self.args.dst_lang, context, json_reply=True)

    async def translate(
        self,
        wav: bytes,
        context: Sequence[Tuple[str, str]],
        on_partial: Optional[PartialFn] = None,
    ) -> Subtitle:
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": self._prompt(context)},
                        {
                            "inlineData": {
                                "mimeType": "audio/wav",
                                "data": base64.b64encode(wav).decode("ascii"),
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 300,
                "responseMimeType": "application/json",
            },
        }
        url = "%s/models/%s:generateContent" % (self.base, self.model)
        async with self.session.post(
            url,
            headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise RuntimeError("gemini HTTP %d: %s" % (resp.status, body[:300]))
            data = json.loads(body)

        text = ""
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError):
            pass
        if not text:
            raise RuntimeError("gemini returned no text")

        return parse_translation_json(text, self.args.dst_lang)


class OpenRouterBackend(OpenAIBackend):
    """OpenRouter.

    mode=text : cheap STT endpoint + a free chat model for translation
    mode=omni : one free audio-capable model does STT + translation in one call

    No free STT model exists on OpenRouter; whisper-large-v3-turbo costs about
    $0.0002 per minute of audio, i.e. effectively free at subtitle lengths.
    """

    name = "openrouter"
    FREE_TEXT_MODEL = "baidu/ernie-5.5-flash-preview:free"
    FREE_OMNI_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
    CHEAP_STT_MODEL = "openai/whisper-large-v3-turbo"

    def __init__(self, args: argparse.Namespace, session: ClientSession) -> None:
        self.args = args
        self.session = session
        self.key = os.environ.get("OPENROUTER_API_KEY", "")
        if not self.key:
            raise RuntimeError("OPENROUTER_API_KEY is not set")
        self.base = os.environ.get(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ).rstrip("/")
        self.mode = args.openrouter_mode
        self.chat_model = args.model or (
            self.FREE_OMNI_MODEL if self.mode == "omni" else self.FREE_TEXT_MODEL
        )
        self.stt_model = args.stt_model or self.CHEAP_STT_MODEL
        # Free reasoning models may spend tokens on hidden reasoning first.
        self.max_tokens = 800
        self.local_stt = None
        if getattr(args, "stt_provider", "api") == "local":
            self.local_stt = LocalWhisper(
                args.local_stt_model, args.local_stt_device, args.local_stt_compute,
                args.src_lang,
            )

    def _extra_body(self) -> dict:
        if self.args.reasoning_effort == "none":
            return {}
        return {"reasoning": {"effort": self.args.reasoning_effort, "exclude": True}}

    @property
    def headers(self) -> dict:
        return {
            "Authorization": "Bearer " + self.key,
            "X-Title": "Verta Glasses",
        }

    async def _transcribe(self, wav: bytes) -> str:
        payload = {
            "model": self.stt_model,
            "input_audio": {
                "data": base64.b64encode(wav).decode("ascii"),
                "format": "wav",
            },
        }
        if self.args.src_lang and self.args.src_lang != "auto":
            payload["language"] = self.args.src_lang
        async with self.session.post(
            self.base + "/audio/transcriptions",
            headers={**self.headers, "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise RuntimeError("STT HTTP %d: %s" % (resp.status, body[:200]))
            return str(json.loads(body).get("text", "")).strip()

    async def translate(
        self,
        wav: bytes,
        context: Sequence[Tuple[str, str]],
        on_partial: Optional[PartialFn] = None,
    ) -> Subtitle:
        if self.mode == "omni":
            return await self._translate_omni(wav, context)
        return await super().translate(wav, context, on_partial)

    async def _translate_omni(
        self, wav: bytes, context: Sequence[Tuple[str, str]]
    ) -> Subtitle:
        payload = {
            "model": self.chat_model,
            "instructions": translation_system_prompt(
                self.args.dst_lang, context, json_reply=True
            ),
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "Transcribe and translate this audio."},
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": base64.b64encode(wav).decode("ascii"),
                                "format": "wav",
                            },
                        },
                    ],
                }
            ],
            "temperature": 0.2,
            "max_output_tokens": 400,
        }
        if self.args.reasoning_effort != "none":
            payload["reasoning"] = {"effort": self.args.reasoning_effort}

        try:
            data = await self._post_responses(payload)
        except RuntimeError as exc:
            # Older/other endpoints may reject the OpenRouter reasoning hint.
            if "reasoning" in str(exc).lower() and "reasoning" in payload:
                payload.pop("reasoning", None)
                data = await self._post_responses(payload)
            else:
                raise

        text = self._response_text(data)
        if not text:
            raise RuntimeError("omni model returned no text")
        return parse_translation_json(text, self.args.dst_lang)

    async def _post_responses(self, payload: dict) -> dict:
        async with self.session.post(
            self.base + "/responses",
            headers={**self.headers, "Content-Type": "application/json"},
            json=payload,
            timeout=120,
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise RuntimeError("responses HTTP %d: %s" % (resp.status, body[:300]))
            return json.loads(body)

    @staticmethod
    def _response_text(data: dict) -> str:
        direct = data.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()
        parts: List[str] = []
        for item in data.get("output") or []:
            for part in item.get("content") or []:
                if not isinstance(part, dict):
                    continue
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    parts.append(str(part["text"]))
        return "".join(parts).strip()


# --------------------------------------------------------------------------- #
# Pipelines
# --------------------------------------------------------------------------- #


async def demo_loop(hub: Hub, args: argparse.Namespace) -> None:
    await asyncio.sleep(1.5)
    index = 0
    while True:
        src, dst = DemoBackend.PHRASES[index % len(DemoBackend.PHRASES)]
        index += 1
        ident = hub.alloc_id()
        # Simulate a partial translation, then the final one.
        await hub.subtitle(Subtitle(src=src, dst=dst[: max(1, len(dst) // 3)], src_lang="en"),
                           ident, final=False)
        await asyncio.sleep(0.7)
        await hub.subtitle(Subtitle(src=src, dst=dst, src_lang="en", dst_lang="zh",
                                    ttl_ms=args.ttl), ident, final=True)
        await asyncio.sleep(args.demo_interval)


async def text_loop(hub: Hub, args: argparse.Namespace) -> None:
    """Read lines from stdin: 'src || translation' or just the translation."""
    LOG.info("text mode: type 'source || translation', blank line = clear")
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if line == "":  # EOF
            await asyncio.sleep(0.5)
            continue
        line = line.strip()
        if not line:
            await hub.clear()
            continue
        if "||" in line:
            src, dst = [p.strip() for p in line.split("||", 1)]
        else:
            src, dst = "", line
        await hub.subtitle(Subtitle(src=src, dst=dst,
                                    src_lang="" if args.src_lang == "auto" else args.src_lang,
                                    dst_lang=args.dst_lang, ttl_ms=args.ttl),
                           hub.alloc_id(), final=True)


async def audio_loop(hub: Hub, backend: Backend, mic: Microphone, args: argparse.Namespace) -> None:
    loop = asyncio.get_running_loop()
    rate = args.sample_rate
    chunk_ms = 1000.0 * mic.blocksize / rate
    preroll: Deque[bytes] = deque()
    preroll_ms = 0.0
    speech = bytearray()
    speaking = False
    silence_ms = 0.0
    speech_ms = 0.0
    context: List[Tuple[str, str]] = []

    async def emit_partial(ident: int, src: str, text: str) -> None:
        if text.strip():
            await hub.subtitle(
                Subtitle(src=src, dst=text.strip(),
                         src_lang="" if args.src_lang == "auto" else args.src_lang),
                ident, final=False)

    while True:
        chunk = await loop.run_in_executor(None, mic.get)
        if chunk is None:
            continue
        level = rms16(chunk)

        if not speaking:
            preroll.append(chunk)
            preroll_ms += chunk_ms
            while preroll_ms > 400 and preroll:
                preroll.popleft()
                preroll_ms -= chunk_ms
            if level >= args.vad_threshold:
                speaking = True
                speech = bytearray(b"".join(preroll))
                speech_ms = preroll_ms
                silence_ms = 0.0
                preroll.clear()
                preroll_ms = 0.0
                LOG.debug("speech start")
            continue

        speech += chunk
        speech_ms += chunk_ms
        silence_ms = silence_ms + chunk_ms if level < args.vad_threshold else 0.0

        too_long = speech_ms >= args.max_utterance_ms
        ended = silence_ms >= args.silence_ms and speech_ms >= args.min_speech_ms
        if not (too_long or ended):
            continue

        # Trim the trailing silence, keep a little tail.
        trim = int(rate * max(0.0, silence_ms - 150) / 1000.0) * 2
        pcm = bytes(speech[: max(0, len(speech) - trim)] if trim else speech)
        speaking = False
        speech = bytearray()
        speech_ms = silence_ms = 0.0

        if len(pcm) < rate * 2 * args.min_speech_ms // 1000:
            continue

        ident = hub.alloc_id()
        started = time.monotonic()
        duration = speech_ms
        last_partial = ""
        last_partial_at = 0.0

        async def on_partial(src: str, text: str, _id: int = ident) -> None:
            nonlocal last_partial, last_partial_at
            text = text.strip()
            now = time.monotonic()
            if not text or text == last_partial:
                return
            if now - last_partial_at < 0.12 and not text.endswith(("。", "！", "？", ".", "!", "?")):
                return
            last_partial = text
            last_partial_at = now
            await emit_partial(_id, src, text)

        try:
            sub = await backend.translate(wav_bytes(pcm, rate), context, on_partial)
        except Exception as exc:  # noqa: BLE001
            LOG.warning("backend failed: %s", exc)
            await hub.error(str(exc))
            continue

        sub.ttl_ms = args.ttl
        sub.dst_lang = sub.dst_lang or args.dst_lang
        if sub.dst or sub.src:
            await hub.subtitle(sub, ident, final=True)
            if sub.src and sub.dst:
                context.append((sub.src, sub.dst))
                del context[:-3]
        LOG.debug("utterance %.0f ms -> %.2f s", duration, time.monotonic() - started)


# --------------------------------------------------------------------------- #
# HTTP / WebSocket server
# --------------------------------------------------------------------------- #

PAGE = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Verta server</title>
<style>
 :root{color-scheme:dark}
 body{font-family:-apple-system,system-ui,sans-serif;background:#0b0d10;color:#e8eaed;
      margin:0;padding:24px;max-width:720px}
 h1{font-size:20px;margin:0 0 4px}
 .muted{color:#9aa0a6;font-size:13px}
 .card{background:#15191e;border:1px solid #232830;border-radius:12px;padding:14px 16px;margin:14px 0}
 .row{display:flex;justify-content:space-between;gap:12px;font-size:14px}
 .dst{font-size:18px;margin-top:4px}
 .src{color:#9aa0a6;font-size:13px}
 .ok{color:#5ad07a}.bad{color:#ff7b72}
</style>
<h1>Verta translation server</h1>
<div class="muted">Glasses connect to <code>ws://HOST:PORT/v1</code></div>
<div class="card" id="status">loading…</div>
<div id="list"></div>
<script>
async function tick(){
  const s = await (await fetch('/api/status')).json();
  status.innerHTML =
    '<div class="row"><span>Backend</span><b>'+s.backend+'</b></div>'+
    '<div class="row"><span>Glasses</span><b class="'+(s.clients?'ok':'bad')+'">'+
      s.clients+' connected</b></div>'+
    '<div class="row"><span>Uptime</span><b>'+Math.round(s.uptime)+' s</b></div>';
  list.innerHTML = s.last.map(x =>
    '<div class="card"><div class="dst">'+esc(x.dst)+'</div>'+
    (x.src?'<div class="src">'+esc(x.src)+'</div>':'')+'</div>').join('');
}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
setInterval(tick, 1500); tick();
</script>"""


def make_app(hub: Hub, args: argparse.Namespace) -> web.Application:
    app = web.Application()

    async def index(_request: web.Request) -> web.Response:
        return web.Response(text=PAGE, content_type="text/html")

    async def status(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "ok": True,
                "backend": hub.backend_name,
                "clients": len(hub.clients),
                "uptime": time.time() - hub.started,
                "rx": hub.rx,
                "tx": hub.tx,
                "last": list(hub.last)[:10],
            }
        )

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    async def websocket(request: web.Request) -> web.WebSocketResponse:
        if args.token and request.query.get("token") != args.token:
            return web.Response(status=401, text="bad token")

        ws = web.WebSocketResponse(heartbeat=30, max_msg_size=64 * 1024)
        await ws.prepare(request)
        hub.clients.add(ws)
        peer = request.remote
        LOG.info("glasses connected from %s (%d total)", peer, len(hub.clients))

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    hub.rx += 1
                    try:
                        data = json.loads(msg.data)
                    except json.JSONDecodeError:
                        LOG.warning("bad json from glasses: %r", msg.data[:120])
                        continue
                    kind = data.get("t")
                    if kind == "hello":
                        LOG.info(
                            "hello id=%s fw=%s model=%s",
                            data.get("id"), data.get("fw"), data.get("model"),
                        )
                        await ws.send_str(
                            ndjson({"v": 1, "t": "hello_ack", "seq": int(data.get("seq", 0))})
                        )
                    elif kind == "ping":
                        await ws.send_str(ndjson({"v": 1, "t": "pong", "ts": data.get("ts", 0)}))
                    elif kind == "status":
                        LOG.info(
                            "status battery=%s rssi=%s fw=%s",
                            data.get("battery"), data.get("rssi"), data.get("fw"),
                        )
                elif msg.type == WSMsgType.BINARY:
                    LOG.debug("binary uplink %d bytes (ignored)", len(msg.data))
                elif msg.type == WSMsgType.ERROR:
                    LOG.warning("ws error: %s", ws.exception())
        finally:
            hub.clients.discard(ws)
            LOG.info("glasses disconnected (%s)", peer)
        return ws

    app.router.add_get("/", index)
    app.router.add_get("/api/status", status)
    app.router.add_get("/health", health)
    app.router.add_get("/v1", websocket)
    return app


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Verta glasses translation server",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--provider", choices=["demo", "text", "openai", "gemini", "openrouter"],
                   default="demo")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--token", default=os.environ.get("VTG_TOKEN", ""),
                   help="require ?token=... on the WebSocket")
    p.add_argument("--dst-lang", default="zh", help="target language name or code")
    p.add_argument("--src-lang", default="auto", help="source language hint for STT models")
    p.add_argument("--ttl", type=int, default=8000, help="subtitle lifetime, ms")
    p.add_argument("--partials", dest="partials", action="store_true", default=True,
                   help="stream partial translations (openai / openrouter text mode)")
    p.add_argument("--no-partials", dest="partials", action="store_false")
    p.add_argument("--demo-interval", type=float, default=3.5)
    p.add_argument("--model", default=os.environ.get("VTG_MODEL"),
                   help="model id (gemini / openrouter); default depends on provider")
    p.add_argument("--chat-model", default=os.environ.get("VTG_CHAT_MODEL", "gpt-4o-mini"),
                   help="openai chat model")
    p.add_argument("--stt-model", default=os.environ.get("VTG_STT_MODEL"),
                   help="STT model id; default depends on provider")
    p.add_argument("--stt-provider", choices=["auto", "api", "local"], default="auto",
                   help="auto = local for openrouter, api otherwise; local = faster-whisper")
    p.add_argument("--local-stt-model", default=os.environ.get("VTG_LOCAL_STT_MODEL", "base"),
                   help="faster-whisper model: tiny/base/small/medium/large-v3")
    p.add_argument("--local-stt-device", default="auto", help="faster-whisper device")
    p.add_argument("--local-stt-compute", default="int8", help="faster-whisper compute type")
    p.add_argument("--openrouter-mode", choices=["text", "omni"], default="text",
                   help="text = cheap STT + free text model; omni = one free audio model")
    p.add_argument("--reasoning-effort", choices=["none", "low", "medium", "high"],
                   default="low", help="reasoning hint for openrouter omni mode")
    p.add_argument("--device", type=int, default=None, help="microphone device index")
    p.add_argument("--list-audio", action="store_true", help="list microphones and exit")
    p.add_argument("--sample-rate", type=int, default=16000)
    p.add_argument("--vad-threshold", type=int, default=500, help="RMS gate (0-32767)")
    p.add_argument("--silence-ms", type=int, default=650, help="pause that ends a phrase")
    p.add_argument("--min-speech-ms", type=int, default=350)
    p.add_argument("--max-utterance-ms", type=int, default=12000)
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def amain(args: argparse.Namespace) -> None:
    # OpenRouter's audio endpoints require a paid balance, so default its text
    # pipeline to local Whisper instead of silently hitting a 402.
    if args.stt_provider == "auto":
        args.stt_provider = "local" if args.provider == "openrouter" else "api"

    if args.list_audio:
        import sounddevice as sd

        print(sd.query_devices())
        return

    hub = Hub()
    hub.backend_name = args.provider

    async with ClientSession() as session:
        backend: Optional[Backend] = None
        mic: Optional[Microphone] = None
        tasks: List[asyncio.Task] = []

        if args.provider == "demo":
            tasks.append(asyncio.create_task(demo_loop(hub, args)))
        elif args.provider == "text":
            tasks.append(asyncio.create_task(text_loop(hub, args)))
        else:
            if args.provider == "openai":
                backend = OpenAIBackend(args, session)
            elif args.provider == "gemini":
                backend = GeminiBackend(args, session)
            else:
                backend = OpenRouterBackend(args, session)
            async def ensure_mic(first: bool = False) -> None:
                nonlocal mic
                if mic is not None:
                    return
                try:
                    m = Microphone(args.sample_rate, args.device)
                    m.start()
                except Exception as exc:  # noqa: BLE001
                    # A missing/renumbered microphone must not take the whole
                    # server down: keep serving so the glasses stay linked.
                    if first:
                        LOG.warning("microphone unavailable (%s); retrying every 5 s", exc)
                    else:
                        LOG.debug("microphone still unavailable: %s", exc)
                    return
                mic = m
                LOG.info("microphone open: %d Hz, block %d frames, device %s",
                         args.sample_rate, int(args.sample_rate * 0.03), args.device)
                tasks.append(asyncio.create_task(audio_loop(hub, backend, mic, args)))

            await ensure_mic(first=True)

            async def mic_watchdog() -> None:
                """Pick the microphone up when it appears (e.g. BT headset reconnects)."""
                while True:
                    await asyncio.sleep(5)
                    await ensure_mic()

            tasks.append(asyncio.create_task(mic_watchdog()))

        # A short shutdown timeout makes cleanup() cancel idle WebSocket handlers
        # immediately.  We deliberately do NOT send a CLOSE frame: the ESP32
        # client stops after a clean close (enable_close_reconnect=false) and
        # would never come back; dropping TCP lets its auto-reconnect work.
        runner = web.AppRunner(make_app(hub, args), access_log=LOG, shutdown_timeout=1.0)
        await runner.setup()
        site = web.TCPSite(runner, args.host, args.port)
        await site.start()

        ip = lan_ip()
        print()
        print("  Verta glasses translation server")
        print("  ---------------------------------")
        print("  backend : %s%s" % (args.provider,
                                      "/" + args.openrouter_mode
                                      if args.provider == "openrouter" else ""))
        print("  glasses : ws://%s:%d/v1%s" % (ip, args.port,
                                                "?token=" + args.token if args.token else ""))
        print("  status  : http://%s:%d/" % (ip, args.port))
        if backend is not None:
            print("  model   : %s" % getattr(backend, "chat_model",
                                               getattr(backend, "model", "?")))
            print("  source  : %s" % args.src_lang)
            print("  target  : %s   (Ctrl-C to stop)" % args.dst_lang)
        print()
        sys.stdout.flush()  # keep the address visible when logging to a file

        stop = asyncio.Event()

        def _stop(*_a) -> None:  # noqa: ANN001
            stop.set()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _stop)
            except NotImplementedError:  # pragma: no cover
                pass

        try:
            await stop.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if mic:
                mic.stop()
            # cleanup() honours shutdown_timeout (1 s), so the process exits
            # promptly and the glasses' TCP connection drops; their auto-reconnect
            # then reattaches them to the new instance within a few seconds.
            await runner.cleanup()


def load_dotenv(paths: Sequence[str] = ("tools/.env", ".env")) -> None:
    """Load KEY=VALUE lines from .env files; real environment variables win.

    Keeps API keys out of the shell history and out of the code, and makes
    tools/.env.example actually meaningful (nothing read it before).
    """
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    key = key.strip()
                    val = val.strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                        val = val[1:-1]
                    if key and val and key not in os.environ:
                        os.environ[key] = val
        except OSError:
            continue


def main(argv: Optional[Sequence[str]] = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-5s %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        asyncio.run(amain(args))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
