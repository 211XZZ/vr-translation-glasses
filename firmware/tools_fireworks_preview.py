#!/usr/bin/env python3
"""Offline replay of IdleAnim (pure fireworks) for visual review.

Ports tick()/draw() from idle_anim.cpp one line at a time (same rand()
consumption order) so the frames match what the firmware will render on the
128x64 SSD1306 panel.  Writes a contact sheet PNG and a looping GIF to
docs/preview/fireworks_*.{png,gif}.
"""
import random
from pathlib import Path
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "preview"

PW, PH = 128, 64
MOVE_MS = 400
FLASH_TICKS = 2
BURST_TICKS = 4
SHELL_TICKS = 12

STREAK_W, STREAK_H = 24, 12
STREAK_FRAMES = 2
CX, CY = STREAK_W // 2, STREAK_H // 2
STREAKS = [
    [
        "........................",
        "..........#.............",
        "...........#............",
        "....#...............#...",
        "........................",
        ".................#......",
        ".....#..........#.......",
        "........................",
        "#...............#.......",
        "....................#...",
        "..........#.....#.......",
        "........................",
    ],
    [
        "........................",
        "..........#.........#...",
        "........................",
        "....#................#..",
        "........................",
        ".................#......",
        "......#.................",
        "............#.......#...",
        "#.......................",
        "....................#...",
        "........#...............",
        "...............#........",
    ],
]


def streak_pixel(f, x, y):
    return 0 <= x < STREAK_W and STREAKS[f][y][x] == "#"


class FB:
    def __init__(self):
        self.px = [[False] * PW for _ in range(PH)]

    def clear(self):
        self.px = [[False] * PW for _ in range(PH)]

    def set_pixel(self, x, y, on=True):
        if 0 <= x < PW and 0 <= y < PH:
            self.px[y][x] = on

    def fill_rect(self, x, y, w, h, on=True):
        for yy in range(max(0, y), min(PH, y + h)):
            for xx in range(max(0, x), min(PW, x + w)):
                self.px[yy][xx] = on


class Shell:
    def __init__(self):
        self.x = self.y = self.pattern = self.phase = 0
        self.max_phase = SHELL_TICKS
        self.alive = False


class IdleAnim:
    def __init__(self, rng):
        self.rng = rng
        self.shells = [Shell() for _ in range(2)]
        self.last_move_ms = 0
        self.rect_count = 0

    def reset(self):
        for s in self.shells:
            s.alive = False
        self.last_move_ms = 0
        self.rect_count = 0

    def rand_range(self, lo, hi):
        return lo + self.rng.randrange(hi - lo + 1)

    def launch(self, s):
        s.x = self.rand_range(9, 118)
        s.y = self.rand_range(12, 36)
        s.pattern = self.rng.randrange(256)
        s.phase = 0
        s.max_phase = SHELL_TICKS
        s.alive = True

    def feed(self, now_ms):
        for s in self.shells:
            if not s.alive:
                self.launch(s)
                return
        self.launch(self.shells[0])

    def tick(self, now_ms):
        if self.last_move_ms == 0:
            self.last_move_ms = now_ms
            if not self.shells[0].alive:
                self.launch(self.shells[0])
            return
        if now_ms - self.last_move_ms < MOVE_MS:
            return
        self.last_move_ms = now_ms
        for s in self.shells:
            if not s.alive:
                continue
            s.phase += 1
            if s.phase >= s.max_phase:
                s.alive = False
                continue
            if s.phase == BURST_TICKS + 1 and self.rng.randrange(3) != 0:
                for n in self.shells:
                    if not n.alive:
                        self.launch(n)
                        break
        if not self.shells[0].alive and not self.shells[1].alive:
            self.launch(self.shells[0])

    def erase(self, fb, rects):
        for (x, y, w, h) in rects:
            fb.fill_rect(x, y, w, h, False)

    def draw(self, fb):
        rects = []
        for s in self.shells:
            if not s.alive:
                continue
            min_x, max_x, min_y, max_y = PW, -1, PH, -1

            def dot(px, py):
                nonlocal min_x, max_x, min_y, max_y
                if px < 0 or px >= PW or py < 0 or py >= PH:
                    return
                fb.set_pixel(px, py)
                min_x, max_x = min(min_x, px), max(max_x, px)
                min_y, max_y = min(min_y, py), max(max_y, py)

            if s.phase < FLASH_TICKS:
                f = (s.phase + (s.pattern & 1)) % STREAK_FRAMES
                for row in range(STREAK_H):
                    for col in range(STREAK_W):
                        if streak_pixel(f, col, row):
                            dot(s.x - CX + col, s.y - CY + row)
                dot(s.x, s.y + 4 + (FLASH_TICKS - 1 - s.phase))
            elif s.phase < BURST_TICKS:
                p = s.phase - FLASH_TICKS
                r1 = 3 + 2 * p
                r2 = 4 + 2 * p
                for d in range(1, r1 + 1):
                    dot(s.x - d, s.y)
                    dot(s.x + d, s.y)
                    dot(s.x, s.y - d)
                    dot(s.x, s.y + d)
                for d in range(1, r2 + 1):
                    dv = d // 2 + 1
                    dot(s.x - d, s.y - dv)
                    dot(s.x + d, s.y - dv)
                    dot(s.x - d, s.y + dv)
                    dot(s.x + d, s.y + dv)
                for dx in range(-3, 4, 2):
                    dot(s.x + dx, s.y + 1 + p)
                dot(s.x, s.y - (r1 + 2))
            else:
                t = s.phase - BURST_TICKS
                rx = 5 + t * 2
                ry = 3 + t // 2
                fall = (t * t) // 4
                dot(s.x - rx, s.y + fall)
                dot(s.x + rx, s.y + fall)
                dot(s.x - (2 * rx) // 3, s.y + fall - 1)
                dot(s.x + (2 * rx) // 3, s.y + fall - 1)
                dot(s.x, s.y - ry)
                dot(s.x, s.y + ry + fall)
            if max_x >= min_x and max_y >= min_y:
                rects.append((min_x, min_y, max_x - min_x + 1, max_y - min_y + 1))
        self.rect_count = len(rects)
        return rects


def render(img_px, scale=3):
    img = Image.new("L", (PW * scale, PH * scale), 0)
    d = ImageDraw.Draw(img)
    for y in range(PH):
        for x in range(PW):
            if img_px[y][x]:
                d.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=255)
    return img


def main():
    rng = random.Random(7)
    anim = IdleAnim(rng)
    fb = FB()
    frames = []
    stats = []
    rects = []
    feed_at = 9  # simulate a short-press "pop one now" at t = 9 * 400 ms
    for t in range(40):
        now = t * MOVE_MS
        anim.erase(fb, rects)
        if t == feed_at:
            anim.feed(now)
        anim.tick(now)
        rects = anim.draw(fb)
        stats.append((t, anim.rect_count, sum(row.count(True) for row in fb.px)))
        frames.append(render([row[:] for row in fb.px]))
    OUT.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUT / "fireworks_swim.gif", save_all=True,
                   append_images=frames[1:], duration=MOVE_MS, loop=0)

    # Contact sheet: 8 columns x 5 rows of the first 40 frames.
    sc, cols = 3, 8
    cell_w, cell_h = PW * sc, PH * sc
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("L", (cols * cell_w + (cols + 1) * 8,
                            rows * cell_h + rows * 16 + 8), 0)
    d = ImageDraw.Draw(sheet)
    for i, fr in enumerate(frames):
        cx_ = (i % cols) * (cell_w + 8) + 8
        cy_ = (i // cols) * (cell_h + 16) + 16
        sheet.paste(fr.resize((cell_w, cell_h)), (cx_, cy_))
        d.text((cx_, cy_ - 12), "t={} rects={}".format(*stats[i][:2]), fill=170)
    sheet.save(OUT / "fireworks_sheet.png")

    peak = max(stats, key=lambda s: s[1])
    print("frames: {}, max rect_count = {} at t={}, peak lit pixels = {}".format(
        len(frames), peak[1], peak[0], max(s[2] for s in stats)))
    print("wrote {} and {}".format(OUT / "fireworks_swim.gif", OUT / "fireworks_sheet.png"))


if __name__ == "__main__":
    main()
