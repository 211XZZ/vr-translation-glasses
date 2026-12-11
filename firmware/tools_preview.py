#!/usr/bin/env python3
"""Render the glasses screensaver fish sprite for review.

The sprite is authored as ASCII in fish_sprite.h, so this script reads that
header directly (no second copy of the artwork to drift out of sync),
validates it, and writes:

    fish_frames.png   both frames at 14x with a pixel grid
    fish_swim.gif     short glide loop on the 128x64 panel, 260 ms/frame
    fish_panel.png    128x64 panel mock, frame 0 / frame 1 side by side

Usage: python3 tools_preview.py [--out DIR]
"""

import argparse
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
HEADER = HERE / "components/vtg_display/include/vtg/fish_sprite.h"
DEFAULT_OUT = HERE.parent / "docs" / "preview"

# Panel geometry and animation timing mirror the firmware.
PANEL_W, PANEL_H = 128, 64
FRAME_MS = 260
FISH_X, FISH_Y = 34, 30
BUBBLES = [(64, 22), (72, 18), (58, 15)]
FOOD = (96, 38)

ROW_RE = re.compile(r'^\s*"([#.]*)",?\s*$', re.MULTILINE)


def load_sprite(path):
    """Pull the ASCII frames out of the C++ header."""
    text = path.read_text(encoding="utf-8")
    width = int(re.search(r"kSpriteW\s*=\s*(\d+)", text).group(1))
    height = int(re.search(r"kSpriteH\s*=\s*(\d+)", text).group(1))
    count = int(re.search(r"kFrameCount\s*=\s*(\d+)", text).group(1))

    rows = [r for r in ROW_RE.findall(text) if set(r) <= {"#", "."}]
    if not rows:
        raise SystemExit("no sprite rows found in {}".format(path))
    if len(rows) != count * height:
        raise SystemExit(
            "expected {} rows ({} frames x {}), found {}".format(
                count * height, count, height, len(rows)
            )
        )
    frames = [rows[i * height:(i + 1) * height] for i in range(count)]
    for f, frame in enumerate(frames):
        for y, row in enumerate(frame):
            if len(row) != width:
                raise SystemExit(
                    "frame {} row {} is {} px, expected {}".format(f, y, len(row), width)
                )
    return width, height, frames


def render_frames(width, height, frames, path, scale=14):
    """Both frames side by side, with a 1 px grid and a native-size strip."""
    pad, gap, label_h, native_gap = 24, 12, 30, 24
    cell_w, cell_h = width * scale, height * scale
    img_w = pad * 2 + cell_w * len(frames) + gap * (len(frames) - 1)
    img_h = pad * 2 + label_h + cell_h + native_gap + height + 18
    img = Image.new("L", (img_w, img_h), 0)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    for f, frame in enumerate(frames):
        ox = pad + f * (cell_w + gap)
        oy = pad + label_h
        d.rectangle([ox - 1, oy - 1, ox + cell_w, oy + cell_h], outline=64)
        for y in range(height + 1):
            d.line([(ox, oy + y * scale), (ox + cell_w, oy + y * scale)], fill=26)
        for x in range(width + 1):
            d.line([(ox + x * scale, oy), (ox + x * scale, oy + cell_h)], fill=26)
        for y, row in enumerate(frame):
            for x, ch in enumerate(row):
                if ch == "#":
                    d.rectangle(
                        [ox + x * scale + 1, oy + y * scale + 1,
                         ox + (x + 1) * scale - 2, oy + (y + 1) * scale - 2],
                        fill=255,
                    )
        d.text((ox, pad), "frame {} ({}x{})".format(f, width, height),
               fill=200, font=font)

    # 1:1 strip underneath: this is the size it will really be on the glasses.
    ny = pad + label_h + cell_h + native_gap
    d.text((pad, ny - 14), "actual size on the panel (1:1)", fill=140, font=font)
    x0 = pad
    for f, frame in enumerate(frames):
        for y, row in enumerate(frame):
            for x, ch in enumerate(row):
                if ch == "#":
                    img.putpixel((x0 + x, ny + y), 255)
        x0 += width + 16
    img.save(path)


def panel_image(frame, scale=5):
    """One 128x64 panel frame with the fish, bubbles and a food pellet."""
    img = Image.new("L", (PANEL_W * scale, PANEL_H * scale), 0)
    d = ImageDraw.Draw(img)

    def lit(x, y):
        if 0 <= x < PANEL_W and 0 <= y < PANEL_H:
            d.rectangle([x * scale, y * scale, (x + 1) * scale - 1,
                         (y + 1) * scale - 1], fill=255)

    for y, row in enumerate(frame):
        for x, ch in enumerate(row):
            if ch == "#":
                lit(FISH_X + x, FISH_Y + y)
    for bx, by in BUBBLES:
        lit(bx, by)
        lit(bx + 1, by)
        lit(bx, by + 1)
        lit(bx + 2, by)
        lit(bx + 2, by + 1)
    lit(*FOOD)
    lit(FOOD[0] + 1, FOOD[1])
    lit(FOOD[0], FOOD[1] + 1)
    return img


def render_panel(frames, path):
    scale, gap, label_h = 5, 16, 22
    pw, ph = PANEL_W * scale, PANEL_H * scale
    img = Image.new("L", (pw * 2 + gap, ph + label_h), 0)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    d.text((0, 4), "screensaver on the 128x64 panel", fill=200, font=font)
    for f, frame in enumerate(frames):
        img.paste(panel_image(frame, scale), (f * (pw + gap), label_h))
    img.save(path)


def render_swim_gif(width, height, frames, path, scale=4):
    """Short glide loop on the real 128x64 panel, tail beating every 260 ms.

    The fish moves 2 px per frame and turns around at the ends, matching how
    IdleAnim steers it; bubbles rise one pixel per frame.
    """
    panel = Image.new("L", (PANEL_W * scale, PANEL_H * scale), 0)
    gif = []
    steps = range(12)
    for direction in (1, -1):
        for i in steps:
            x = (FISH_X - 8 + 2 * i) if direction > 0 else (FISH_X + 16 - 2 * i)
            img = Image.new("P", panel.size, 0)
            img.putpalette([0, 0, 0, 255, 255, 255] + [0] * 762)
            d = ImageDraw.Draw(img)

            def lit(px, py):
                if 0 <= px < PANEL_W and 0 <= py < PANEL_H:
                    d.rectangle([px * scale, py * scale,
                                 (px + 1) * scale - 1, (py + 1) * scale - 1], fill=1)

            frame = frames[i % len(frames)]
            for y, row in enumerate(frame):
                for sx, ch in enumerate(row):
                    if ch == "#":
                        lit(x + (sx if direction > 0 else width - 1 - sx),
                            FISH_Y + y)
            for bx, by in BUBBLES:
                top = by - i
                if top > 2:
                    lit(bx, top)
                    lit(bx + 1, top)
                    lit(bx, top + 1)
                    lit(bx + 2, top)
                    lit(bx + 2, top + 1)
            gif.append(img)
    gif[0].save(path, save_all=True, append_images=gif[1:],
                duration=FRAME_MS, loop=0, optimize=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    width, height, frames = load_sprite(HEADER)
    differing = [y for y in range(height) if frames[0][y] != frames[1][y]]
    print("sprite {}x{} x {} frames".format(width, height, len(frames)))
    for f, frame in enumerate(frames):
        print("  frame {}: {} lit pixels".format(f, sum(r.count("#") for r in frame)))
    print("  rows that move (tail): {}".format(differing))

    render_frames(width, height, frames, args.out / "fish_frames.png")
    render_swim_gif(width, height, frames, args.out / "fish_swim.gif")
    render_panel(frames, args.out / "fish_panel.png")
    for name in ("fish_frames.png", "fish_swim.gif", "fish_panel.png"):
        print("wrote {}".format(args.out / name))


if __name__ == "__main__":
    main()
