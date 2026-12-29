# -*- coding: utf-8 -*-
"""Светлая травертиновая фактура для сайта AI-ИД."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "public" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(28122026)
W, H = 1600, 1100

def field(w, h, blur=0, mode='bicubic'):
    a = rng.normal(0, 1, (h, w)).astype(np.float32)
    a -= a.mean()
    a /= a.std() + 1e-6
    im = Image.fromarray(np.clip(128 + a * 32, 0, 255).astype(np.uint8), 'L')
    im = im.resize((W, H), Image.Resampling.BICUBIC)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return (np.asarray(im).astype(np.float32) - 128) / 32.0

# медленные слоистые облака камня
broad = field(7, 5, blur=0)
mid = field(19, 13, blur=0)
# горизонтальная слоистость травертина
strata = field(5, 80, blur=0)
fine = rng.normal(0, 1, (H, W)).astype(np.float32) if False else rng.normal(0, 1, (H, W)).astype(np.float32)

lum = 2.4 * broad + 1.25 * mid + 1.7 * strata + 0.24 * fine
# мягкий диагональный свет сверху слева
yy, xx = np.mgrid[0:H, 0:W]
light = ((xx / W) * 3.0 - (yy / H) * 2.0) + rng.normal(0, .12, (H, W))
lum = lum + light

base = np.array([239, 234, 224], dtype=np.float32)
# лёгкое отличие оттенка по пятнам: тёплый/серо-бежевый
warm = np.clip((broad + 0.25), -1.2, 1.2)
rgb = np.empty((H, W, 3), dtype=np.float32)
rgb[..., 0] = base[0] + lum * 1.9 + warm * 1.4
rgb[..., 1] = base[1] + lum * 1.8 + warm * 0.7
rgb[..., 2] = base[2] + lum * 1.45 - warm * 0.6
rgb = np.clip(rgb, 0, 255).astype(np.uint8)
im = Image.fromarray(rgb, 'RGB')

# поры травертина: мелкие вытянутые пятна, очень деликатные
pores = Image.new('RGBA', (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(pores)
for _ in range(1600):
    x = int(rng.uniform(0, W)); y = int(rng.uniform(0, H))
    rx = rng.choice([1, 1, 1, 2, 2, 3, 4, 6])
    ry = max(1, int(rx * rng.uniform(.25, .75)))
    a = int(rng.uniform(6, 23))
    col = rng.choice([166, 178, 186, 190]) if rng.random() < .8 else 225
    d.ellipse((x-rx, y-ry, x+rx, y+ry), fill=(col, col-4, col-12, a))
pores = pores.filter(ImageFilter.GaussianBlur(0.45))
im = Image.alpha_composite(im.convert('RGBA'), pores).convert('RGB')

# тонкая диагональная жёлто-травертиновая вена
veins = Image.new('RGBA', (W, H), (0, 0, 0, 0))
dv = ImageDraw.Draw(veins)
for k in range(4):
    y0 = int(rng.uniform(0, H)); x = 0; pts = []
    while x < W + 30:
        pts.append((x, y0 + 18*np.sin(x/210 + k*1.7) + rng.uniform(-2, 2))); x += 20
    dv.line(pts, fill=(198, 184, 158, rng.integers(6, 13)), width=rng.choice([1, 1, 2]))
veins = veins.filter(ImageFilter.GaussianBlur(0.8))
im = Image.alpha_composite(im.convert('RGBA'), veins).convert('RGB')
im.save(OUT / "travertine.webp", "WEBP", quality=88, method=6)
# компактный вариант для CSS-фона карточек
im.resize((900, 619), Image.Resampling.LANCZOS).save(OUT / "travertine-card.webp", "WEBP", quality=86)
print('written', OUT)
