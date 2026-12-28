"""Generate the 叁拾英语 brand mark and every distribution format from one vector-like master."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "1.0.0"
ASSETS = SOURCE / "assets"
STATIC = SOURCE / "static"
FONT = Path(r"C:\Windows\Fonts\STXINGKA.TTF")
SIZE = 1024


def master() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((48, 48, SIZE - 48, SIZE - 48), radius=208, fill=255)
    backdrop = Image.new("RGBA", (SIZE, SIZE))
    paint = ImageDraw.Draw(backdrop)
    for y in range(SIZE):
        t = y / SIZE
        paint.line((0, y, SIZE, y), fill=(int(22 + 10 * t), int(82 + 22 * t), int(68 + 20 * t), 255))
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((640, -240, 1180, 300), fill=(234, 155, 86, 66))
    backdrop = Image.alpha_composite(backdrop, glow.filter(ImageFilter.GaussianBlur(95)))
    image.paste(backdrop, (0, 0), mask)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((82, 82, SIZE - 82, SIZE - 82), radius=184, outline=(246, 218, 168, 56), width=6)
    font = ImageFont.truetype(str(FONT), 650)
    bounds = draw.textbbox((0, 0), "叁", font=font, stroke_width=14)
    width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    x, y = (SIZE - width) // 2 - bounds[0], (SIZE - height) // 2 - bounds[1] - 18
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x + 8, y + 16), "叁", font=font, fill=(4, 30, 27, 185), stroke_width=14, stroke_fill=(4, 30, 27, 185))
    image = Image.alpha_composite(image, shadow.filter(ImageFilter.GaussianBlur(10)))
    draw = ImageDraw.Draw(image)
    draw.text((x, y), "叁", font=font, fill=(255, 241, 207, 255), stroke_width=14, stroke_fill=(255, 241, 207, 255))
    accent = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(accent)
    pen.rounded_rectangle((162, 808, 430, 838), radius=15, fill=(224, 121, 65, 245))
    pen.rounded_rectangle((522, 808, 862, 838), radius=15, fill=(224, 121, 65, 245))
    return Image.alpha_composite(image, accent)


def resized(base: Image.Image, size: int) -> Image.Image:
    return base.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    icons = ASSETS / "icons"
    web = STATIC / "icons"
    icons.mkdir(parents=True, exist_ok=True)
    web.mkdir(parents=True, exist_ok=True)
    base = master()
    base.save(ASSETS / "sanshi-master.png", optimize=True)
    for size in (16, 32, 48, 64, 128, 256, 512):
        icon = resized(base, size)
        icon.save(icons / f"sanshi-{size}.png", optimize=True)
        if size in (48, 64, 128, 256, 512):
            icon.save(web / f"sanshi-{size}.png", optimize=True)
    icon = resized(base, 256)
    icon.save(ASSETS / "sanshi.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    icon.save(STATIC / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    resized(base, 32).save(STATIC / "favicon-32x32.png", optimize=True)
    resized(base, 16).save(STATIC / "favicon-16x16.png", optimize=True)
    resized(base, 180).save(STATIC / "apple-touch-icon.png", optimize=True)
    resized(base, 192).save(STATIC / "icon-192.png", optimize=True)
    resized(base, 512).save(STATIC / "icon-512.png", optimize=True)
    resized(base, 512).save(ASSETS / "sanshi.webp", format="WEBP", quality=95, method=6)
    resized(base, 1024).save(ASSETS / "sanshi.icns", format="ICNS")
    shutil.copyfile(ASSETS / "sanshi.ico", ASSETS / "icons" / "sanshi.ico")
    shutil.copyfile(ASSETS / "sanshi.webp", web / "sanshi.webp")


if __name__ == "__main__":
    main()
