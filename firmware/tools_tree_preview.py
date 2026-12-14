#!/usr/bin/env python3
"""Offline replay of TreeAnim (rotating Christmas tree) for visual review.

Ports tick()/draw() from xmas_tree_anim.cpp one line at a time so the frames
match what the firmware will render on the 128x64 SSD1306 panel.  Writes a
contact sheet PNG and a looping GIF to docs/preview/tree_*.{png,gif}.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "preview"

PW, PH = 128, 64
MOVE_MS = 400
APEX_X, APEX_Y = 64.0, 8.0
BASE_X, BASE_Y = 64.0, 50.0
BASE_RX, BASE_RY = 26.0, 7.0
HEIGHT = BASE_Y - APEX_Y
TWO_PI = 6.28318
ROT_STEP = 0.55

BAUBLES = [
    (0.20, 0.4), (0.20, 3.5), (0.42, 1.1), (0.42, 4.2),
    (0.64, 1.9), (0.64, 4.9), (0.85, 2.7), (0.85, 5.6),
]


class TreeAnim:
    def __init__(self):
        self.phase = 0.0
        self.tick_count = 0
        self.lights_ticks = 0
        self.last_move_ms = 0

    def reset(self):
        self.phase = 0.0
        self.tick_count = 0
        self.lights_ticks = 0
        self.last_move_ms = 0

    def feed(self, now_ms):
        self.lights_ticks = 5

    def tick(self, now_ms):
        if self.last_move_ms == 0:
            self.last_move_ms = now_ms
            return
        if now_ms - self.last_move_ms < MOVE_MS:
            return
        self.last_move_ms = now_ms
        self.tick_count += 1
        self.phase += ROT_STEP
        if self.phase >= TWO_PI:
            self.phase -= TWO_PI
        if self.lights_ticks > 0:
            self.lights_ticks -= 1

    def erase(self, fb):
        fb.fill_rect(36, 4, 58, 58, False)

    def draw(self, fb):
        def dot(x, y):
            if 0 <= x < PW and 0 <= y < PH:
                fb.px[y][x] = True

        fb.fill_rect(61, 53, 7, 7, True)  # trunk

        for i in range(72):  # base ring
            a = i * TWO_PI / 72.0
            z = math.cos(a)
            x = round(BASE_X + BASE_RX * math.sin(a))
            y = round(BASE_Y + BASE_RY * math.cos(a))
            if z > 0.0 or i % 2 == 0:
                dot(x, y)

        for k in range(6):  # longitude ribs
            a = self.phase + k * (TWO_PI / 6.0)
            z = math.cos(a)
            front, back = z > 0.15, z < -0.15
            if not front and not back:
                continue
            ex = BASE_X + BASE_RX * math.sin(a)
            ey = BASE_Y + BASE_RY * math.cos(a)
            for i in range(1, 44):
                if back and i % 2 != 0:
                    continue
                t = i / 44.0
                dot(round(APEX_X + (ex - APEX_X) * t),
                    round(APEX_Y + (ey - APEX_Y) * t))

        for h in (0.38, 0.72):  # garland rings, front arcs
            rx, ry = BASE_RX * (1 - h), BASE_RY * (1 - h)
            cy = APEX_Y + HEIGHT * h
            for i in range(90):
                a = i * TWO_PI / 90.0
                if math.cos(a) <= 0.05:
                    continue
                dot(round(BASE_X + rx * math.sin(a)),
                    round(cy + ry * math.cos(a)))

        for h, off in BAUBLES:  # baubles riding the surface
            a = self.phase + off
            z = math.cos(a)
            r, ry = BASE_RX * (1 - h), BASE_RY * (1 - h)
            cy = APEX_Y + HEIGHT * h
            x = round(BASE_X + r * math.sin(a))
            y = round(cy + ry * math.cos(a))
            if z > 0.25 or self.lights_ticks > 0:
                dot(x, y)
                dot(x + 1, y)
                dot(x, y + 1)
                dot(x + 1, y + 1)
            elif z < -0.25:
                dot(x, y)

        if self.lights_ticks > 0 or self.tick_count % 3 != 2:  # star
            for (sx, sy) in [(64, 8), (62, 8), (66, 8), (64, 6), (64, 10),
                             (63, 7), (65, 7), (63, 9), (65, 9)]:
                dot(sx, sy)


class FB:
    def __init__(self):
        self.px = [[False] * PW for _ in range(PH)]

    def set_pixel(self, x, y, on=True):
        if 0 <= x < PW and 0 <= y < PH:
            self.px[y][x] = on

    def fill_rect(self, x, y, w, h, on=True):
        for yy in range(max(0, y), min(PH, y + h)):
            for xx in range(max(0, x), min(PW, x + w)):
                self.px[yy][xx] = on


def render(img_px, scale=3):
    img = Image.new("L", (PW * scale, PH * scale), 0)
    d = ImageDraw.Draw(img)
    for y in range(PH):
        for x in range(PW):
            if img_px[y][x]:
                d.rectangle([x * scale, y * scale, (x + 1) * scale - 1,
                             (y + 1) * scale - 1], fill=255)
    return img


def main():
    anim = TreeAnim()
    fb = FB()
    frames, stats = [], []
    feed_at = 17  # short-press "lights on" moment
    rects = None
    for t in range(48):
        now = t * MOVE_MS
        anim.erase(fb)
        if t == feed_at:
            anim.feed(now)
        anim.tick(now)
        anim.draw(fb)
        stats.append((t, sum(row.count(True) for row in fb.px)))
        frames.append(render([row[:] for row in fb.px]))
    OUT.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUT / "tree_swim.gif", save_all=True, append_images=frames[1:],
                   duration=MOVE_MS, loop=0)

    sc, cols = 3, 8
    cell_w, cell_h = PW * sc, PH * sc
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("L", (cols * cell_w + (cols + 1) * 8,
                            rows * cell_h + rows * 16 + 8), 0)
    d = ImageDraw.Draw(sheet)
    for i, fr in enumerate(frames):
        cx = (i % cols) * (cell_w + 8) + 8
        cy = (i // cols) * (cell_h + 16) + 16
        sheet.paste(fr.resize((cell_w, cell_h)), (cx, cy))
        d.text((cx, cy - 12), "t={} lit={}".format(*stats[i]), fill=170)
    sheet.save(OUT / "tree_sheet.png")
    print("frames: {}, peak lit pixels = {}".format(len(frames),
                                                    max(s[1] for s in stats)))
    print("wrote {} and {}".format(OUT / "tree_swim.gif", OUT / "tree_sheet.png"))


if __name__ == "__main__":
    main()
