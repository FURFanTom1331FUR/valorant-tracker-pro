"""Rasterize the Valorant V mark into a multi-size .ico (Pillow)."""
import os

from PIL import Image, ImageDraw, ImageFilter

def render(size: int) -> Image.Image:
    s = size * 4  # supersample
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    def P(pts):
        return [(x / 100 * s, y / 100 * s) for x, y in pts]
    shield = [(16, 3), (84, 3), (97, 16), (97, 70), (74, 97), (26, 97), (3, 70), (3, 16)]
    d.polygon(P(shield), fill=(14, 22, 32, 255))
    d.line(P(shield + [shield[0]]), fill=(255, 70, 85, 255), width=max(2, int(s * 0.032)), joint="curve")
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    left = [(14, 22), (34, 22), (64, 84), (42, 84)]
    right = [(68, 22), (90, 22), (68, 56), (46, 56)]
    gd.polygon(P(left), fill=(255, 70, 85, 220))
    gd.polygon(P(right), fill=(255, 70, 85, 220))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=s * 0.025))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    d.polygon(P(left), fill=(255, 70, 85, 255))
    d.polygon(P(right), fill=(255, 70, 85, 255))
    return img.resize((size, size), Image.Resampling.LANCZOS)

sizes = [16, 24, 32, 48, 64, 128, 256]
imgs = [render(n) for n in sizes]
imgs[-1].save(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "icon.ico"),
    format="ICO",
    sizes=[(n, n) for n in sizes],
    append_images=imgs[:-1],
)
print("ico ok")
