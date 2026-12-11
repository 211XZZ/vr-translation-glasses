#!/usr/bin/env python3
"""Reference server for the "phone runs the WebSocket server" plan.

The glasses only care about the URI: ws://<phone-ip>:8765/v1.  This script is
the exact same server logic the Android foreground service implements, so it
can be used to verify the protocol on real hardware before the APK exists.

    # run it (stop translate_server.py first, it uses the same port)
    python3 tools/phone_server_sim.py

    # in another shell, watch it accept the glasses, then:
    python3 tools/phone_server_sim.py --say "火车站在哪里？" --src "Where is the train station?"

    # canned partial -> final sequence, like streaming STT
    python3 tools/phone_server_sim.py --demo

    # type lines on stdin; every line becomes one final subtitle
    python3 tools/phone_server_sim.py

Protocol: docs/protocol.md (NDJSON v1).  Server -> glasses messages:
  {"v":1,"t":"sub","id":N,"k":"partial"|"final","txt":"...","src":"...","ttl":8000}
  {"v":1,"t":"clear"}
Glasses -> server: hello, status, ping (answered with hello_ack / pong).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import threading
from typing import Optional, Set

from aiohttp import WSMsgType, web

CLIENTS: Set[web.WebSocketResponse] = set()
SEND_TIMEOUT_S = 2.0


def ndjson(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def as_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


async def handle_message(ws: web.WebSocketResponse, data: dict) -> None:
    kind = data.get("t")
    if kind == "hello":
        print("hello id=%s fw=%s model=%s" % (
            data.get("id"), data.get("fw"), data.get("model")), flush=True)
        await ws.send_str(ndjson({"v": 1, "t": "hello_ack",
                                  "seq": as_int(data.get("seq", 0))}))
    elif kind == "ping":
        await ws.send_str(ndjson({"v": 1, "t": "pong", "ts": data.get("ts", 0)}))
    elif kind == "status":
        print("status battery=%s rssi=%s" % (
            data.get("battery"), data.get("rssi")), flush=True)


async def ws_handler(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    CLIENTS.add(ws)
    print("glasses connected from %s (clients=%d)" % (request.remote, len(CLIENTS)), flush=True)
    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                try:
                    await handle_message(ws, data)
                except Exception as exc:  # noqa: BLE001
                    print("cannot handle %r: %s" % (msg.data[:120], exc), flush=True)
            elif msg.type == WSMsgType.BINARY:
                print("binary uplink %d bytes (ignored)" % len(msg.data), flush=True)
    finally:
        CLIENTS.discard(ws)
        print("glasses disconnected (clients=%d)" % len(CLIENTS), flush=True)
    return ws


async def broadcast(text: str) -> None:
    if not CLIENTS:
        print("(no glasses connected)")
        return

    async def send_one(ws: web.WebSocketResponse) -> None:
        try:
            await asyncio.wait_for(ws.send_str(text), SEND_TIMEOUT_S)
        except Exception:  # noqa: BLE001
            CLIENTS.discard(ws)

    await asyncio.gather(*(send_one(ws) for ws in list(CLIENTS)))


class Sub:
    """Small helper that mirrors what the Android service will do.

    A sentence gets its id when it starts; its partials and its final share it.
    """

    def __init__(self) -> None:
        self.ident = 0
        self.current: Optional[int] = None

    def _sentence_id(self) -> int:
        if self.current is None:
            self.ident += 1
            self.current = self.ident
        return self.current

    async def partial(self, text: str, ttl: int = 3000) -> None:
        await broadcast(ndjson({"v": 1, "t": "sub", "id": self._sentence_id(),
                                "k": "partial", "txt": text, "ttl": ttl}))

    async def final(self, text: str, src: str = "", ttl: int = 8000) -> None:
        body = {"v": 1, "t": "sub", "id": self._sentence_id(), "k": "final",
                "txt": text, "ttl": ttl}
        self.current = None
        if src:
            body["src"] = src
        await broadcast(ndjson(body))

    async def clear(self) -> None:
        await broadcast(ndjson({"v": 1, "t": "clear"}))


async def stdin_loop(sub: Sub) -> None:
    loop = asyncio.get_running_loop()
    lines: "asyncio.Queue[str]" = asyncio.Queue()

    def reader() -> None:
        while True:
            line = sys.stdin.readline()
            try:
                loop.call_soon_threadsafe(lines.put_nowait, line)
            except RuntimeError:
                return
            if not line:
                return

    threading.Thread(target=reader, name="stdin", daemon=True).start()
    while True:
        line = await lines.get()
        if not line:
            print("stdin closed; server keeps running (Ctrl-C to stop)", flush=True)
            await asyncio.Event().wait()
        text = line.strip()
        if text:
            await sub.final(text)
            print("sent: %s" % text, flush=True)


async def demo(sub: Sub) -> None:
    steps = [("火车", False), ("火车站在", False), ("火车站在哪里？", True)]
    for text, is_final in steps:
        if is_final:
            await sub.final(text, src="Where is the train station?")
        else:
            await sub.partial(text)
        await asyncio.sleep(0.8)
    await asyncio.sleep(3)
    await sub.clear()


async def index(_request: web.Request) -> web.Response:
    return web.Response(text="Verta phone server\n")


async def amain(args: argparse.Namespace) -> None:
    app = web.Application()
    app.router.add_get("/v1", ws_handler)
    app.router.add_get("/", index)
    runner = web.AppRunner(app, shutdown_timeout=1.0)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", args.port)
    await site.start()
    print("phone server on ws://0.0.0.0:%d/v1" % args.port, flush=True)

    sub = Sub()
    tasks = []
    if args.say:
        tasks.append(asyncio.create_task(_say_all(sub, args)))
    elif args.demo:
        tasks.append(asyncio.create_task(demo(sub)))
    else:
        tasks.append(asyncio.create_task(stdin_loop(sub)))

    try:
        await asyncio.gather(*tasks)
    finally:
        await runner.cleanup()


async def _say_all(sub: Sub, args: argparse.Namespace) -> None:
    waited = 0.0
    while args.wait_client > waited and not CLIENTS:
        await asyncio.sleep(0.5)
        waited += 0.5
    for text in args.say:
        await sub.final(text, src=args.src or "")
        await asyncio.sleep(1.0)
    await asyncio.sleep(args.hold)
    await sub.clear()


def main() -> int:
    p = argparse.ArgumentParser(description="phone-side WebSocket server (reference)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--say", action="append", help="send these subtitles then exit")
    p.add_argument("--src", default="", help="source text for --say")
    p.add_argument("--demo", action="store_true", help="partial -> final demo")
    p.add_argument("--hold", type=float, default=30.0, help="keep alive after --say")
    p.add_argument("--wait-client", type=float, default=0.0,
                   help="wait up to N seconds for the glasses before --say")
    args = p.parse_args()
    try:
        asyncio.run(amain(args))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
