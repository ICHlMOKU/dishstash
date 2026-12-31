"""Makes the pictures for the README and the guide from the app's own screens.

The Android build draws the screens (test/screenshots.dart) and runs this on them, so the pictures always show the app as
it is now. Usage: python3 pictures.py <screenshots folder> <output folder>

- hero.png: the top of the README
- show/<name>.png: one thing the app does, with one phone and a headline
- framed/<name>.png: every screen as a phone with room around it, for the guide
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parents[2]
FONTS = REPO / "app/assets/fonts"
DISHES = REPO / "app/test/pictures"

NIGHT, INK, CREAM, MUTED_DARK = (15, 30, 27), (22, 32, 28), (243, 238, 228), (169, 184, 176)  # the app's own colours
SAGE, MUTED_LIGHT, SAFFRON, HONEY = (226, 233, 218), (78, 92, 85), (240, 168, 36), (250, 226, 178)
FRAME, EDGE = (8, 14, 13), (72, 92, 86)  # the phone, and the thin light line around it

# name, screen, headline, the line under it, page colour, phone on the right
SHOWS = [
    ("save", "03_recipe", "Share a post,\nget a recipe", "From Instagram, TikTok, YouTube or\na website. The video comes along.", NIGHT, True),
    ("language", "04q_language", "Any language,\nin yours", "One tap turns a German recipe into\nEnglish. 18 languages, subtitles too.", HONEY, False),
    ("sorted", "06d_folders_diets", "It sorts\nitself", "By kind of dish and by diet, next to\nthe folders you make yourself.", SAGE, True),
    ("cook", "05b_cooking_timer", "Cook with your\nhands full", "Steps are read aloud. Say next, back\nor timer, and keep stirring.", NIGHT, False),
    ("shop", "08_groceries", "One list for\neveryone", "Sorted by aisle, shared with family,\nand it works without signal.", HONEY, True),
    ("nutrition", "04n_nutrition", "Know what's\non your plate", "Calories, protein, carbs and fat,\nfor the servings you cook.", SAGE, False),
    ("server", "11_smart_import", "Your server,\nyour AI", "Free Gemini, ChatGPT, Claude, or one\nthat runs at home.", NIGHT, True),
]


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def rounded(size, radius):
    big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, size[0] * 4 - 1, size[1] * 4 - 1), radius * 4, fill=255)
    return big.resize(size, Image.LANCZOS)


def phone(folder, name, height):
    """The screen inside a thin dark frame with round corners."""
    screen = Image.open(Path(folder) / f"{name}.png").convert("RGB")
    border = max(8, height // 95)
    inner = (round(screen.width * (height - 2 * border) / screen.height), height - 2 * border)
    shot = screen.resize(inner, Image.LANCZOS).convert("RGBA")
    outer = (inner[0] + 2 * border, height)
    body = Image.new("RGBA", outer, EDGE + (255,))
    edge = max(2, height // 500)
    inside = (outer[0] - 2 * edge, outer[1] - 2 * edge)
    body.paste(Image.new("RGBA", inside, FRAME + (255,)), (edge, edge), rounded(inside, height // 17 - edge))
    body.putalpha(rounded(outer, height // 17))
    shot.putalpha(rounded(inner, height // 17 - border))
    body.alpha_composite(shot, (border, border))
    return body


def put(canvas, body, x, y, strength=0.42):
    """The phone with a soft shadow under it."""
    shade = Image.new("L", canvas.size, 0)
    shade.paste(body.getchannel("A"), (x + 8, y + body.height // 32))
    shade = shade.filter(ImageFilter.GaussianBlur(body.height // 28)).point(lambda v: round(v * strength))
    canvas.paste(Image.new("RGBA", canvas.size, (0, 0, 0, 255)), (0, 0), Image.composite(shade, Image.new("L", canvas.size, 0), canvas.getchannel("A")))
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(body, (x, y))
    canvas.alpha_composite(layer)


def words(canvas, x, middle, headline, line, size, dark):
    draw = ImageDraw.Draw(canvas)
    big, small = font("BricolageGrotesque-ExtraBold.ttf", size), font("PlusJakartaSans-Medium.ttf", round(size * 0.36))
    head = draw.multiline_textbbox((0, 0), headline, font=big, spacing=size * 0.04)
    under = draw.multiline_textbbox((0, 0), line, font=small, spacing=size * 0.16)
    gap = size * 0.42
    top = middle - (head[3] + gap + under[3]) / 2
    draw.multiline_text((x, top), headline, font=big, fill=CREAM if dark else INK, spacing=size * 0.04)
    draw.multiline_text((x + 3, top + head[3] + gap), line, font=small, fill=MUTED_DARK if dark else MUTED_LIGHT, spacing=size * 0.16)


def corners(canvas, radius):
    canvas.putalpha(rounded(canvas.size, radius))
    return canvas


def show(folder, screen, headline, line, page, right):
    width, height = 2000, 1040
    canvas = Image.new("RGBA", (width, height), page + (255,))
    body = phone(folder, screen, 1500)  # taller than the picture: it runs off the bottom
    x = width - body.width - 190 if right else 190
    put(canvas, body, x, 110)
    words(canvas, 150 if right else x + body.width + 150, height / 2, headline, line, 124, page == NIGHT)
    return corners(canvas, 56)


def hero(folder):
    width, height = 2400, 1280
    canvas = Image.new("RGBA", (width, height), NIGHT + (255,))
    # a dish on the right, fading into the page
    dish = Image.open(DISHES / "hero.jpg").convert("RGB")
    dish = dish.resize((2040, 1360), Image.LANCZOS).crop((150, 80, 1490, 80 + height))
    fade = Image.linear_gradient("L").rotate(90, expand=True).resize((700, height))
    mask = Image.new("L", dish.size, 255)
    mask.paste(fade, (0, 0))
    canvas.paste(dish, (width - 1340, 0), mask)
    body = phone(folder, "01_recipes", 1560)
    put(canvas, body, 1420, 130, 0.6)
    words(canvas, 160, height / 2, "Every recipe\nyou love,\nin one place", "Saved from anywhere.\nKept on your own server.", 158, True)
    return corners(canvas, 56)


def framed(folder, name):
    body = phone(folder, name, 1400)
    canvas = Image.new("RGBA", (body.width + 200, body.height + 200), SAGE + (255,))
    put(canvas, body, 100, 92, 0.3)
    return corners(canvas, 56).resize((canvas.width * 3 // 4, canvas.height * 3 // 4), Image.LANCZOS)


def main(folder, output):
    out = Path(output)
    (out / "show").mkdir(parents=True, exist_ok=True)
    (out / "framed").mkdir(exist_ok=True)
    hero(folder).save(out / "hero.png")
    for name, *rest in SHOWS:
        show(folder, *rest).save(out / "show" / f"{name}.png")
    for screen in sorted(Path(folder).glob("*.png")):
        framed(folder, screen.stem).save(out / "framed" / screen.name)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
