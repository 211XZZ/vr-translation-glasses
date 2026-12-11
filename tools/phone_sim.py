#!/usr/bin/env python3
"""Reference implementation of the phone -> glasses link (UDP 4210).

This is what a mobile app has to do; it is also the quickest way to test the
protocol without a phone.  Everything here is plain NDJSON (docs/protocol.md).

    # who is on the network?
    python3 tools/phone_sim.py discover

    # push a finished subtitle
    python3 tools/phone_sim.py send --host 192.168.88.205 --text "火车站在哪里？" \
        --src "Where is the train station?"

    # show how a partial grows into a final, like a real STT would
    python3 tools/phone_sim.py demo --host 192.168.88.205

    # watch the glasses' status/heartbeat replies
    python3 tools/phone_sim.py listen --host 192.168.88.205

Notes for the app:
  * discovery uses a broadcast `hello`; the glasses answer with `hello_ack`
    plus their own `hello`.  This only works while the glasses are NOT
    connected to a WebSocket server (their replies then prefer the WS link).
  * every message that arrives refreshes a 30 s "reply to this peer" window,
    so a heartbeat every ~10 s keeps status replies flowing.
  * UDP datagrams should stay under ~1400 bytes; the firmware buffer is 1500.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import socket
import subprocess
import sys
import time
from typing import List, Optional, Tuple

PORT = 4210
BROADCAST = "255.255.255.255"


def _local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


def _line_broadcast(line: str) -> Optional[Tuple[str, str]]:
    """(ip, broadcast) for one ifconfig / `ip addr` line, or None."""
    inet = re.search(r"\binet (?:addr:)?(\d+\.\d+\.\d+\.\d+)(?:/(\d+))?", line)
    if not inet or "-->" in line or "peer" in line:
        return None
    ip = inet.group(1)
    brd = re.search(r"\b(?:broadcast|brd|Bcast:)\s*(\d+\.\d+\.\d+\.\d+)", line)
    if brd:
        return ip, brd.group(1)
    mask = re.search(r"\bnetmask (0x[0-9a-fA-F]{8}|\d+\.\d+\.\d+\.\d+)", line)
    try:
        if mask:
            m = mask.group(1)
            m = str(ipaddress.IPv4Address(int(m, 16))) if m.startswith("0x") else m
        elif inet.group(2):
            m = inet.group(2)
        else:
            return None
        net = ipaddress.IPv4Network("%s/%s" % (ip, m), strict=False)
    except ValueError:
        return None
    if net.prefixlen >= 31:
        return None
    return ip, str(net.broadcast_address)


def subnet_broadcast() -> str:
    """Broadcast address of the LAN interface (default-route one preferred)."""
    try:
        default_ip = _local_ip()
    except OSError:
        default_ip = ""
    candidates: List[Tuple[str, str]] = []
    for cmd in (["ifconfig"], ["ip", "-4", "addr"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for line in out.splitlines():
            found = _line_broadcast(line)
            if found:
                candidates.append(found)
        if candidates:
            break
    for ip, brd in candidates:
        if ip == default_ip:
            return brd
    for ip, brd in candidates:
        addr = ipaddress.IPv4Address(ip)
        if addr.is_private and not addr.is_loopback and not addr.is_link_local:
            return brd
    return BROADCAST


def _socket(timeout: float = 0.5) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("0.0.0.0", 0))
    s.settimeout(timeout)
    return s


def _msg(kind: str, **kw) -> bytes:
    return json.dumps({"v": 1, "t": kind, **kw}, ensure_ascii=False).encode()


def discover(timeout: float = 3.0) -> dict:
    """Broadcast hello and collect the devices that answer."""
    s = _socket()
    target = subnet_broadcast()
    print("broadcasting hello to %s:%d" % (target, PORT))
    s.sendto(_msg("hello", id="phone-sim", fw="sim", model="phone-sim"), (target, PORT))
    found: dict = {}
    end = time.time() + timeout
    while time.time() < end:
        try:
            data, peer = s.recvfrom(2048)
        except socket.timeout:
            continue
        try:
            msg = json.loads(data)
        except json.JSONDecodeError:
            continue
        if msg.get("t") == "hello":
            found[peer[0]] = msg
    s.close()
    return found


def send(host: str, text: str, src: str = "", ttl: int = 8000,
         final: bool = True, ident: int = 1) -> None:
    s = _socket()
    payload = _msg(
        "sub", id=ident, k="final" if final else "partial", txt=text, ttl=ttl,
        **({"src": src} if src else {}),
    )
    s.sendto(payload, (host, PORT))
    s.close()
    print("sent %.1f B to %s:%d" % (len(payload), host, PORT))


def listen(host: str, seconds: float = 15.0) -> None:
    s = _socket(timeout=0.5)
    s.sendto(_msg("hello", id="phone-sim"), (host, PORT))
    print("listening %.0fs ..." % seconds)
    end = time.time() + seconds
    while time.time() < end:
        try:
            data, peer = s.recvfrom(2048)
        except socket.timeout:
            continue
        print("%5.1fs  %s:%d  %s" % (end - time.time(), peer[0], peer[1],
                                     data.decode("utf-8", "replace")[:140]))
    s.close()


def demo(host: str, ttl: int = 8000) -> None:
    ident = int(time.time()) % 100000
    steps = ["火车", "火车站在", "火车站在哪里？"]
    for i, part in enumerate(steps):
        final = i == len(steps) - 1
        send(host, part, src="Where is the train station?", ttl=ttl,
             final=final, ident=ident)
        time.sleep(0.8)


def main() -> int:
    p = argparse.ArgumentParser(description="Phone -> glasses UDP reference client")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("discover", help="broadcast hello and list devices")
    d.add_argument("--timeout", type=float, default=3.0)

    s = sub.add_parser("send", help="send one subtitle")
    s.add_argument("--host", required=True)
    s.add_argument("--text", required=True)
    s.add_argument("--src", default="")
    s.add_argument("--ttl", type=int, default=8000)
    s.add_argument("--partial", action="store_true")

    l = sub.add_parser("listen", help="show status/heartbeat replies")
    l.add_argument("--host", required=True)
    l.add_argument("--seconds", type=float, default=15.0)

    m = sub.add_parser("demo", help="partial -> final sequence")
    m.add_argument("--host", required=True)
    m.add_argument("--ttl", type=int, default=8000)

    args = p.parse_args()
    if args.cmd == "discover":
        found = discover(args.timeout)
        if not found:
            print("no glasses answered (is the WebSocket server down? see the note above)")
            return 1
        for ip, msg in found.items():
            print("%-16s id=%s fw=%s model=%s"
                  % (ip, msg.get("id"), msg.get("fw"), msg.get("model")))
        return 0
    if args.cmd == "send":
        send(args.host, args.text, args.src, args.ttl, not args.partial)
        return 0
    if args.cmd == "listen":
        listen(args.host, args.seconds)
        return 0
    demo(args.host, args.ttl)
    return 0


if __name__ == "__main__":
    sys.exit(main())
