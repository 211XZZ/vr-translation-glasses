#!/usr/bin/env python3
"""Generate the Verta app icon.

Concept: a pair of glasses over two subtitle bars — the product is "glasses that
show bilingual subtitles".  Drawn in code so it stays reproducible and can be
tuned without a designer.

    python3 ios/make_icon.py

Output:
    ios/VertaGlasses/Assets.xcassets/AppIcon.appiconset/icon-1024.png
    docs/icon.svg (preview)
"""

from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
OUT_DIR = os.path.join(os.path.dirname(__file__), "VertaGlasses",
                       "Assets.xcassets", "AppIcon.appiconset")

INK = (242, 246, 250, 255)
CYAN = (77, 208, 225, 255)
CYAN_SOFT = (77, 208, 225, 90)


def vertical_gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (SIZE, SIZE), top)
    draw = ImageDraw.Draw(image)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (SIZE, y)], fill=color)
    return image


def add_glow(image: Image.Image) -> Image.Image:
    """Soft cyan light behind the glasses: reads as 'translation' at small sizes."""
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    draw.ellipse([250, 170, 790, 700], fill=(77, 208, 225, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    return Image.alpha_composite(image.convert("RGBA"), glow)


def draw_glasses(draw: ImageDraw.ImageDraw) -> None:
    stroke = 30
    lens_w, lens_h, radius = 330, 250, 96
    left = [130, 330, 130 + lens_w, 330 + lens_h]
    right = [SIZE - 130 - lens_w, 330, SIZE - 130, 330 + lens_h]

    # lenses
    draw.rounded_rectangle(left, radius=radius, outline=INK, width=stroke)
    draw.rounded_rectangle(right, radius=radius, outline=INK, width=stroke)

    # a hint of light inside the right lens: the "translated" side
    draw.rounded_rectangle([right[0] + stroke, right[1] + stroke,
                            right[2] - stroke, right[3] - stroke],
                           radius=radius - stroke, fill=(77, 208, 225, 46))

    # bridge
    mid_y = 330 + lens_h // 2 - 20
    draw.line([left[2], mid_y, right[0], mid_y], fill=INK, width=stroke)
    draw.arc([left[2] - 40, mid_y - 60, right[0] + 40, mid_y + 40],
             start=20, end=160, fill=INK, width=stroke)

    # temples going outward and up
    draw.line([left[0], mid_y - 10, left[0] - 96, mid_y - 96], fill=INK, width=stroke)
    draw.line([right[2], mid_y - 10, right[2] + 96, mid_y - 96], fill=INK, width=stroke)


def draw_subtitles(draw: ImageDraw.ImageDraw) -> None:
    bar_h = 32
    # subtitle lines: the original in ink, the translation in accent colour,
    # both left aligned so they read as text, not as a mouth
    draw.rounded_rectangle([272, 706, 700, 706 + bar_h], radius=bar_h // 2, fill=INK)
    draw.rounded_rectangle([272, 762, 560, 762 + bar_h], radius=bar_h // 2, fill=CYAN)


def main() -> None:
    base = vertical_gradient((10, 16, 32), (22, 50, 76))
    image = add_glow(base)

    draw = ImageDraw.Draw(image)
    draw_glasses(draw)
    draw_subtitles(draw)

    os.makedirs(OUT_DIR, exist_ok=True)
    icon = image.convert("RGB")
    icon.save(os.path.join(OUT_DIR, "icon-1024.png"), "PNG")

    contents = """{
  "images" : [
    {
      "filename" : "icon-1024.png",
      "idiom" : "universal",
      "platform" : "ios",
      "size" : "1024x1024"
    }
  ],
  "info" : {
    "author" : "xcode",
    "version" : 1
  }
}
"""
    with open(os.path.join(OUT_DIR, "Contents.json"), "w") as handle:
        handle.write(contents)

    preview = os.path.join(os.path.dirname(__file__), "..", "docs", "icon-1024.png")
    icon.save(os.path.abspath(preview), "PNG")
    print("wrote", os.path.join(OUT_DIR, "icon-1024.png"))


if __name__ == "__main__":
    main()
