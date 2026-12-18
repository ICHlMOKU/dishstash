"""Draws the picture at the top of the README: five of the app's screens as phones on the app's night-kitchen green.

The Android build draws the screens (test/screenshots.dart) and runs this on them, so the picture always shows the
app as it is now. Usage: python3 hero.py <screenshots folder> <output.png>
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

WIDTH, HEIGHT = 2400, 1180
PAGE = (15, 30, 27)          # Palette.pageDark
GLOW = (36, 58, 53)          # Palette.sageDark, behind the middle phone
SAFFRON = (227, 155, 18)     # Palette.saffron, a thin line along the bottom
FRAME = (8, 14, 13)

# left to right; the middle one is the biggest and sits highest
SCREENS = [
    ("08_groceries.png", 0.74),
    ("01_recipes.png", 0.87),
    ("03_recipe.png", 1.0),
    ("05_cooking_mode.png", 0.87),
    ("04e_recipe_nutrition.png", 0.74),
]
PHONE_HEIGHT = 1040
GAP = 44
SCALE = 4  # masks are drawn this many times bigger, then shrunk, for smooth corners


def rounded_mask(size, radius):
    w, h = size
    big = Image.new("L", (w * SCALE, h * SCALE), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * SCALE - 1, h * SCALE - 1), radius * SCALE, fill=255)
    return big.resize(size, Image.LANCZOS)


def phone(screen, height):
    """The screen inside a thin dark frame with round corners."""
    border = max(8, height // 110)
    inner_h = height - 2 * border
    inner_w = round(screen.width * inner_h / screen.height)
    shot = screen.resize((inner_w, inner_h), Image.LANCZOS).convert("RGBA")
    outer = (inner_w + 2 * border, height)
    radius = height // 19
    body = Image.new("RGBA", outer, FRAME + (255,))
    body.putalpha(rounded_mask(outer, radius))
    shot.putalpha(rounded_mask(shot.size, radius - border))
    body.alpha_composite(shot, (border, border))
    return body


def background():
    page = Image.new("RGB", (WIDTH, HEIGHT), PAGE)
    # a soft lighter pool behind the middle phone
    glow = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(glow).ellipse((WIDTH * 0.22, HEIGHT * 0.05, WIDTH * 0.78, HEIGHT * 1.25), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    page.paste(Image.new("RGB", (WIDTH, HEIGHT), GLOW), (0, 0), glow)
    return page.convert("RGBA")


def main(folder, output):
    phones = []
    for name, size in SCREENS:
        screen = Image.open(Path(folder) / name).convert("RGB")
        phones.append(phone(screen, round(PHONE_HEIGHT * size)))
    canvas = background()
    total = sum(p.width for p in phones) + GAP * (len(phones) - 1)
    x = (WIDTH - total) // 2
    middle_top = (HEIGHT - PHONE_HEIGHT) // 2 + 10
    placed = []
    for p in phones:
        # smaller phones sit lower, so the row curves up to the middle one
        top = middle_top + (PHONE_HEIGHT - p.height) * 0.7
        placed.append((p, x, round(top)))
        x += p.width + GAP
    # shadows first, then the phones, outer ones before inner ones so the middle phone is on top
    shadow = Image.new("L", (WIDTH, HEIGHT), 0)
    for p, px, py in placed:
        shadow.paste(p.getchannel("A"), (px + 10, py + 28), p.getchannel("A"))
    shadow = shadow.filter(ImageFilter.GaussianBlur(34)).point(lambda v: v * 0.55)
    canvas.paste(Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 255)), (0, 0), shadow)
    for index in (0, 4, 1, 3, 2):
        p, px, py = placed[index]
        canvas.alpha_composite(p, (px, py))
    ImageDraw.Draw(canvas).rectangle((0, HEIGHT - 8, WIDTH, HEIGHT), fill=SAFFRON)
    canvas.convert("RGB").save(output)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
