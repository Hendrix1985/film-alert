"""Generate site/icon-192.png and icon-512.png to match site/icon.svg.

Development-only helper (needs Pillow, which is not a runtime dependency):
    pip install pillow && python scripts/make_icons.py
The PNGs are committed, so the weekly job never runs this.
"""

from pathlib import Path

from PIL import Image, ImageDraw

SITE = Path(__file__).resolve().parent.parent / "site"
BG = "#14161a"
STRIP = "#23272f"
WINDOW = "#1c1f25"
ACCENT = "#f2c14e"
SCALE = 4  # supersample, then downscale for clean edges


def draw(size: int) -> Image.Image:
    s = size * SCALE
    u = s / 512  # SVG user units -> pixels
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(x, y, w, h):
        return [x * u, y * u, (x + w) * u, (y + h) * u]

    d.rounded_rectangle(box(0, 0, 512, 512), radius=104 * u, fill=BG)
    d.rounded_rectangle(box(128, 96, 256, 320), radius=20 * u, fill=STRIP)

    for y in (124, 182, 240, 298, 356):
        for x in (148, 334):
            d.rounded_rectangle(box(x, y, 30, 34), radius=7 * u, fill=BG)

    d.rounded_rectangle(box(196, 150, 120, 212), radius=12 * u, fill=WINDOW)
    d.ellipse(box(256 - 58, 256 - 58, 116, 116), fill=ACCENT)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    for size in (192, 512):
        out = SITE / f"icon-{size}.png"
        draw(size).save(out, "PNG", optimize=True)
        print(f"wrote {out.relative_to(SITE.parent)} ({size}x{size})")


if __name__ == "__main__":
    main()
