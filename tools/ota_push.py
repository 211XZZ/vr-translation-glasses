#!/usr/bin/env python3
"""Push a Verta firmware image to the glasses over Wi-Fi.

The glasses run a tiny HTTP server on port 80:

    GET  /version   -> which OTA slot is running / next
    POST /ota       -> raw application image (verta_glasses.bin)

Works in both states:

    setup AP mode   -> python3 tools/ota_push.py 192.168.4.1
    joined Wi-Fi    -> python3 tools/ota_push.py 192.168.88.42

The device answers, reboots into the new slot, and keeps the old image as a
fallback (A/B partitions).
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import time

DEFAULT_IMAGE = os.path.join("firmware", "build", "verta_glasses.bin")


def human(n: int) -> str:
    return "%.1f KB" % (n / 1024.0) if n < 1024 * 1024 else "%.2f MB" % (n / 1048576.0)


def probe(host: str, port: int, timeout: float) -> bool:
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        conn.request("GET", "/version")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace")
        conn.close()
    except OSError as exc:
        print("! cannot reach http://%s:%d/version — %s" % (host, port, exc))
        return False

    if resp.status != 200:
        print("! /version returned HTTP %d: %s" % (resp.status, body[:200]))
        return False

    try:
        info = json.loads(body)
        print("device: running=%s next=%s" % (info.get("running"), info.get("next")))
    except json.JSONDecodeError:
        print("device: %s" % body[:200])
    return True


def upload(host: str, port: int, image: bytes, timeout: float) -> bool:
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    conn.putrequest("POST", "/ota")
    conn.putheader("Content-Type", "application/octet-stream")
    conn.putheader("Content-Length", str(len(image)))
    conn.endheaders()

    chunk = 16 * 1024
    sent = 0
    t0 = time.monotonic()
    last_draw = 0.0

    while sent < len(image):
        piece = image[sent:sent + chunk]
        conn.send(piece)
        sent += len(piece)
        now = time.monotonic()
        if now - last_draw > 0.1 or sent == len(image):
            last_draw = now
            elapsed = max(now - t0, 0.001)
            pct = sent * 100.0 / len(image)
            sys.stdout.write(
                "\r  %5.1f%%  %s / %s  %.0f KB/s"
                % (pct, human(sent), human(len(image)), sent / elapsed / 1024.0)
            )
            sys.stdout.flush()

    print()
    resp = conn.getresponse()
    body = resp.read().decode("utf-8", "replace")
    conn.close()

    print("  HTTP %d: %s" % (resp.status, body[:300]))
    return 200 <= resp.status < 300


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="OTA update for Verta glasses")
    p.add_argument("host", help="glasses IP, e.g. 192.168.4.1 or 192.168.88.42")
    p.add_argument("-f", "--file", default=DEFAULT_IMAGE, help="firmware .bin")
    p.add_argument("--port", type=int, default=80)
    p.add_argument("--timeout", type=float, default=120.0)
    p.add_argument("--skip-probe", action="store_true",
                   help="skip the /version reachability check")
    args = p.parse_args(argv)

    if not os.path.exists(args.file):
        print("! image not found: %s\n  build it first: cd firmware && idf.py build" % args.file)
        return 2

    with open(args.file, "rb") as fh:
        image = fh.read()

    if not image:
        print("! image is empty")
        return 2
    if image[0] != 0xE9:
        print("! %s is not an ESP32 app image (magic 0x%02X, expected 0xE9)" % (args.file, image[0]))
        print("  send build/verta_glasses.bin, not a merged flash image")
        return 2

    print("image : %s (%s)" % (args.file, human(len(image))))

    if not args.skip_probe and not probe(args.host, args.port, args.timeout):
        print("\nChecklist:")
        print("  - glasses powered on, OLED showing the Verta splash")
        print("  - same Wi-Fi / connected to the Verta-XXXX hotspot")
        print("  - setup AP address is 192.168.4.1")
        return 1

    print("uploading to http://%s:%d/ota" % (args.host, args.port))
    if not upload(args.host, args.port, image, args.timeout):
        return 1

    print("\nDone. The glasses reboot in about a second.")
    print("The OLED should show the Verta splash again; old firmware stays in the other slot.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
