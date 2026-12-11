#!/usr/bin/env python3
"""Push one WAV file through the real STT + translation pipeline.

Same backends as translate_server.py, but no microphone and no glasses: it
prints what the glasses would have received.  Use it to check an API key, a
model id or the local Whisper model without speaking into anything.

    python3 tools/probe_pipeline.py --provider openrouter --wav .work/test_en.wav
    python3 tools/probe_pipeline.py --provider gemini --dst-lang en -w hello.wav

Exit code 0 means the whole path (recognition -> translation) worked.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import translate_server as ts  # noqa: E402
from aiohttp import ClientSession  # noqa: E402


async def run(args: argparse.Namespace) -> int:
    with open(args.wav, "rb") as fh:
        wav = fh.read()

    async with ClientSession() as session:
        if args.backend == "openai":
            backend = ts.OpenAIBackend(args, session)
        elif args.backend == "gemini":
            backend = ts.GeminiBackend(args, session)
        else:
            backend = ts.OpenRouterBackend(args, session)

        t0 = time.monotonic()
        try:
            sub = await backend.translate(wav, [])
        except Exception as exc:  # noqa: BLE001
            print("FAILED: %s" % exc)
            return 1
        elapsed = time.monotonic() - t0

    print("source : %s" % (sub.src or "<empty>"))
    print("target : %s" % (sub.dst or "<empty>"))
    if sub.src_lang:
        print("lang   : %s -> %s" % (sub.src_lang, sub.dst_lang or args.dst_lang))
    print("took   : %.2f s" % elapsed)
    if not sub.dst:
        print("(no translation: check the model id / key)")
        return 1
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="Run one WAV through the translation pipeline (no mic, no glasses)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("-w", "--wav", required=True, help="16-bit mono WAV file")
    p.add_argument("--provider", "--backend", dest="backend",
                   choices=["openai", "gemini", "openrouter"], default="openrouter")
    p.add_argument("--dst-lang", default="zh")
    p.add_argument("--src-lang", default="auto")
    p.add_argument("--model", default=os.environ.get("VTG_MODEL"))
    p.add_argument("--chat-model", default=os.environ.get("VTG_CHAT_MODEL", "gpt-4o-mini"))
    p.add_argument("--stt-model", default=os.environ.get("VTG_STT_MODEL"))
    p.add_argument("--stt-provider", choices=["auto", "api", "local"], default="auto")
    p.add_argument("--local-stt-model", default=os.environ.get("VTG_LOCAL_STT_MODEL", "base"))
    p.add_argument("--local-stt-device", default="auto")
    p.add_argument("--local-stt-compute", default="int8")
    p.add_argument("--openrouter-mode", choices=["text", "omni"], default="text")
    p.add_argument("--reasoning-effort", choices=["none", "low", "medium", "high"],
                   default="low")
    p.add_argument("--no-partials", dest="partials", action="store_false", default=False)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    ts.load_dotenv()
    if args.stt_provider == "auto":
        args.stt_provider = "local" if args.backend == "openrouter" else "api"

    import logging

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)-5s %(message)s",
    )
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
