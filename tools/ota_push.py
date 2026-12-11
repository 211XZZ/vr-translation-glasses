#!/usr/bin/env python3
"""Push a Verta firmware image to the glasses over Wi-Fi.

The glasses run a tiny HTTP server on port 80:

    GET  /version   -> which OTA slot is running / next
    POST /ota       -> raw application image (verta_glasses.bin)

Every request carries `X-VTG-Pin: <6-digit pin>`; the upload also carries
`X-SHA256: <hex sha256 of the image>`.

    export VTG_PIN=123456
    python3 tools/ota_push.py 192.168.4.1          # setup AP mode
    python3 tools/ota_push.py 192.168.88.42        # joined Wi-Fi

The device answers, reboots into the new slot, and keeps the old image as a
fallback (A/B partitions).  Afterwards this script polls /version to confirm
the new image is actually running.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import struct
import sys
import time
from typing import Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_IMAGE = os.path.join(ROOT, "firmware", "build", "verta_glasses.bin")

ESP_IMAGE_MAGIC = 0xE9
ESP32S3_CHIP_ID = 9
CHIP_ID_OFFSET = 12
APP_DESC_MAGIC = 0xABCD5432
APP_DESC_OFFSET = 24 + 8
APP_DESC_VERSION = (APP_DESC_OFFSET + 16, 32)
APP_DESC_PROJECT = (APP_DESC_OFFSET + 48, 32)
APP_DESC_MIN_LEN = APP_DESC_OFFSET + 80

VERIFY_WINDOW_S = 60.0
VERIFY_POLL_S = 2.0
VERSION_KEYS = ("version", "app_version", "fw")


class ImageError(ValueError):
    pass


def human(n: int) -> str:
    return "%.1f KB" % (n / 1024.0) if n < 1024 * 1024 else "%.2f MB" % (n / 1048576.0)


def _cstr(image: bytes, field: Tuple[int, int]) -> str:
    start, size = field
    return image[start:start + size].split(b"\0", 1)[0].decode("utf-8", "replace")


def validate_image(image: bytes) -> Tuple[str, str]:
    """Check an ESP32-S3 app image; return (project_name, version)."""
    if len(image) < APP_DESC_MIN_LEN:
        raise ImageError("image too small (%d bytes)" % len(image))
    if image[0] != ESP_IMAGE_MAGIC:
        raise ImageError(
            "not an ESP32 app image (magic 0x%02X, expected 0xE9); "
            "send build/verta_glasses.bin, not a merged flash image" % image[0]
        )
    chip_id = struct.unpack_from("<H", image, CHIP_ID_OFFSET)[0]
    if chip_id != ESP32S3_CHIP_ID:
        raise ImageError("image is for chip id %d, expected %d (ESP32-S3)"
                         % (chip_id, ESP32S3_CHIP_ID))
    desc_magic = struct.unpack_from("<I", image, APP_DESC_OFFSET)[0]
    if desc_magic != APP_DESC_MAGIC:
        raise ImageError("app descriptor magic 0x%08X at offset %d, expected 0x%08X"
                         % (desc_magic, APP_DESC_OFFSET, APP_DESC_MAGIC))
    return _cstr(image, APP_DESC_PROJECT), _cstr(image, APP_DESC_VERSION)


def get_version(host: str, port: int, pin: str, timeout: float) -> Tuple[int, str]:
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/version", headers={"X-VTG-Pin": pin})
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


def parse_info(body: str) -> Optional[dict]:
    try:
        info = json.loads(body)
    except ValueError:
        return None
    return info if isinstance(info, dict) else None


def reported_version(info: dict) -> Optional[str]:
    for key in VERSION_KEYS:
        if info.get(key):
            return str(info[key])
    return None


def describe(info: dict) -> str:
    text = "running=%s next=%s" % (info.get("running"), info.get("next"))
    version = reported_version(info)
    return text + (" version=%s" % version if version else "")


def probe(host: str, port: int, pin: str, timeout: float) -> Tuple[bool, Optional[dict]]:
    try:
        status, body = get_version(host, port, pin, timeout)
    except OSError as exc:
        print("! cannot reach http://%s:%d/version — %s" % (host, port, exc))
        return False, None

    if status in (401, 403):
        print("! /version rejected the PIN (HTTP %d): %s" % (status, body[:200]))
        return False, None
    if status != 200:
        print("! /version returned HTTP %d: %s" % (status, body[:200]))
        return False, None

    info = parse_info(body)
    print("device: %s" % (describe(info) if info else body[:200]))
    return True, info


def upload(host: str, port: int, image: bytes, pin: str, timeout: float) -> Optional[bool]:
    """True = HTTP 2xx, False = HTTP error, None = connection dropped (maybe rebooted)."""
    digest = hashlib.sha256(image).hexdigest()
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    chunk = 16 * 1024
    sent = 0
    t0 = time.monotonic()
    last_draw = 0.0

    try:
        conn.putrequest("POST", "/ota")
        conn.putheader("Content-Type", "application/octet-stream")
        conn.putheader("Content-Length", str(len(image)))
        conn.putheader("X-VTG-Pin", pin)
        conn.putheader("X-SHA256", digest)
        conn.endheaders()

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
    except (BrokenPipeError, ConnectionResetError, http.client.RemoteDisconnected) as exc:
        print()
        print("  connection closed by the device after %s (%s)" % (human(sent), exc))
        return None
    finally:
        conn.close()

    print("  HTTP %d: %s" % (resp.status, body[:300]))
    if resp.status in (401, 403):
        print("! the device rejected the PIN")
    return 200 <= resp.status < 300


def verify(host: str, port: int, pin: str, version: str, before: Optional[dict]) -> bool:
    """Poll /version until the pushed image is confirmed running."""
    target_slot = before.get("next") if before else None
    old_slot = before.get("running") if before else None
    print("waiting for the device to come back (up to %.0f s) ..." % VERIFY_WINDOW_S)
    deadline = time.monotonic() + VERIFY_WINDOW_S
    time.sleep(VERIFY_POLL_S)
    last: Optional[dict] = None
    last_raw = ""

    while time.monotonic() < deadline:
        try:
            status, body = get_version(host, port, pin, timeout=3.0)
        except OSError:
            time.sleep(VERIFY_POLL_S)
            continue
        last_raw = "HTTP %d: %s" % (status, body[:200])
        info = parse_info(body) if status == 200 else None
        if info is not None:
            last = info
            running_version = reported_version(info)
            if running_version is not None:
                if running_version == version:
                    print("device: %s" % describe(info))
                    print("OK: version %s is running" % version)
                    return True
            elif target_slot and info.get("running") == target_slot:
                print("device: %s" % describe(info))
                print("OK: device booted from %s (the slot just written); "
                      "/version does not report an app version" % target_slot)
                return True
        time.sleep(VERIFY_POLL_S)

    if last is None:
        print("! device did not answer /version within %.0f s%s"
              % (VERIFY_WINDOW_S, (" (last: %s)" % last_raw) if last_raw else ""))
        return False
    print("device: %s" % describe(last))
    if reported_version(last) is None and not target_slot:
        print("! cannot confirm the update: /version reports no app version and the "
              "pre-upload slot is unknown (--skip-probe)")
    elif old_slot and last.get("running") == old_slot:
        print("! still running %s: the new image likely failed and was rolled back" % old_slot)
    else:
        print("! running version does not match %s: likely rolled back" % version)
    return False


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="OTA update for Verta glasses")
    p.add_argument("host", help="glasses IP, e.g. 192.168.4.1 or 192.168.88.42")
    p.add_argument("-f", "--file", default=DEFAULT_IMAGE, help="firmware .bin")
    p.add_argument("--port", type=int, default=80)
    p.add_argument("--pin", default=os.environ.get("VTG_PIN", ""),
                   help="6-digit device PIN (default: $VTG_PIN)")
    p.add_argument("--timeout", type=float, default=120.0)
    p.add_argument("--skip-probe", action="store_true",
                   help="skip the /version reachability check")
    args = p.parse_args(argv)

    pin = args.pin.strip()
    if not pin:
        print("! no PIN: pass --pin 123456 or set VTG_PIN (shown on the glasses' setup page)")
        return 2
    if not re.fullmatch(r"\d{6}", pin):
        print("! PIN must be exactly 6 digits")
        return 2

    if not os.path.exists(args.file):
        print("! image not found: %s\n  build it first: cd firmware && idf.py build" % args.file)
        return 2

    with open(args.file, "rb") as fh:
        image = fh.read()

    try:
        project, version = validate_image(image)
    except ImageError as exc:
        print("! %s: %s" % (args.file, exc))
        return 2

    print("image : %s (%s)" % (args.file, human(len(image))))
    print("app   : %s %s" % (project, version))
    print("sha256: %s" % hashlib.sha256(image).hexdigest())

    before: Optional[dict] = None
    if not args.skip_probe:
        ok, before = probe(args.host, args.port, pin, args.timeout)
        if not ok:
            print("\nChecklist:")
            print("  - glasses powered on, OLED showing the Verta splash")
            print("  - same Wi-Fi / connected to the Verta-XXXX hotspot")
            print("  - setup AP address is 192.168.4.1")
            print("  - PIN matches the one shown by the glasses")
            return 1

    print("uploading to http://%s:%d/ota" % (args.host, args.port))
    result = upload(args.host, args.port, image, pin, args.timeout)
    if result is False:
        return 1

    if not verify(args.host, args.port, pin, version, before):
        return 1
    print("\nDone. Old firmware stays in the other slot.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
