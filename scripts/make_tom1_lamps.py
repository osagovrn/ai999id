# -*- coding: utf-8 -*-
"""Сборка ассетов для «живых» ламп сцены ТОМ 1.

Из двух присланных кадров (documents/reference/tom1-lamps-off.jpg и
tom1-lamps-on.jpg, 1344×756) script делает:
  * public/assets/tom1-ai-bg.webp — база «лампы не горят» (кроп 1344×704);
  * public/assets/tom1-lamps/<id>.webp — 8 спрайтов ламп из кадра «горят»
    с мягкой альфой и выравниванием тона под базу.

Тон «горящего» кадра темнее по краям, поэтому перед вырезкой яркость
выравнивается медленным полем (отношение размытых копий). Альфа лампы —
радиальный ореол, взвешенный по Вороному между соседними лампами: так
одна зажжённая лампа не «зажигает» соседнюю. Координаты — в системе
кадра 1344×756 (как в исходниках), в сцене используется y-52.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

SITE = Path(__file__).resolve().parent.parent
REF = SITE / "docs" / "reference"
ASSETS = SITE / "public" / "assets"
LAMPS_DIR = ASSETS / "tom1-lamps"

CROP_TOP = 52
STAGE_W, STAGE_H = 1344, 704
SPRITE = 64
R0, R1 = 13.0, 26.0

# (id, x, y) в координатах исходного кадра 1344×756.
LAMPS = [
    ("left-top", 460, 230),
    ("left-mid", 430, 257),
    ("left-bot", 409, 292),
    ("right", 910, 257),
    ("bottom-l1", 508, 570),
    ("bottom-l2", 541, 582),
    ("bottom-r1", 799, 583),
    ("bottom-r2", 832, 568),
]


def smoothstep(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def main() -> None:
    off = Image.open(REF / "tom1-lamps-off.jpg").convert("RGB")
    on = Image.open(REF / "tom1-lamps-on.jpg").convert("RGB")
    assert off.size == (1344, 756) and on.size == (1344, 756), (off.size, on.size)
    a = np.asarray(off).astype(np.float32)
    b = np.asarray(on).astype(np.float32)

    # База сцены — кадр «не горят» без верхней 52-пиксельной полосы.
    base = off.crop((0, CROP_TOP, STAGE_W, CROP_TOP + STAGE_H))
    LAMPS_DIR.mkdir(parents=True, exist_ok=True)
    base.save(ASSETS / "tom1-ai-bg.webp", "WEBP", quality=92, method=6)

    # Выравнивание общего тона «горящего» кадра под «холодный».
    a_bl = np.stack([ndi.gaussian_filter(a[:, :, c], 30) for c in range(3)], axis=2)
    b_bl = np.stack([ndi.gaussian_filter(b[:, :, c], 30) for c in range(3)], axis=2)
    gain = np.clip(a_bl / np.maximum(b_bl, 1.0), 0.8, 1.3)
    b_corr = np.clip(b * gain, 0, 255)

    centers = [(x, y) for _, x, y in LAMPS]
    yy, xx = np.mgrid[0:SPRITE, 0:SPRITE]
    for i, (lid, cx, cy) in enumerate(LAMPS):
        x0, y0 = cx - SPRITE // 2, cy - SPRITE // 2
        crop = b_corr[y0:y0 + SPRITE, x0:x0 + SPRITE]
        gx, gy = xx + x0, yy + y0
        d_i = np.sqrt((gx - cx) ** 2 + (gy - cy) ** 2)
        inv = [1.0 / ((gx - c[0]) ** 2 + (gy - c[1]) ** 2 + 1e-6) for c in centers]
        w = inv[i] / sum(inv)  # Вороной: у соседней лампы вес этой → 0
        alpha = smoothstep((R1 - d_i) / (R1 - R0)) * w
        rgba = np.dstack([crop, np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
        Image.fromarray(rgba, "RGBA").save(LAMPS_DIR / f"{lid}.webp", "WEBP", quality=92, method=6)
        print(f"{lid}: x={cx} y={cy} (сцена y={cy - CROP_TOP})")

    # Световые слои «верх» и «низ»: свечение здания и линий кольца + лампы
    # из кадра «горят». Половина сцены зажигается после окон 01/02 (верх)
    # и 03 (низ). Альфа — только по реально изменившимся светящимся местам.
    base_arr = np.asarray(base).astype(np.float32)
    on_stage = b_corr[CROP_TOP:CROP_TOP + STAGE_H, :STAGE_W]
    diff = np.abs(on_stage - base_arr).mean(axis=2)
    light_alpha = smoothstep((diff - 8.0) / 20.0)
    y = np.arange(STAGE_H, dtype=np.float32)[:, None]
    top_mask = smoothstep((382.0 - y) / 60.0)   # 1 выше ~322, 0 ниже ~382
    bottom_mask = 1.0 - top_mask
    for name, mask in (("top", top_mask), ("bottom", bottom_mask)):
        alpha = np.clip(light_alpha * mask, 0.0, 1.0)
        rgba = np.dstack([on_stage, alpha * 255.0]).astype(np.uint8)
        Image.fromarray(rgba, "RGBA").save(ASSETS / f"tom1-lights-{name}.webp", "WEBP", quality=88, method=6)
        print(f"tom1-lights-{name}.webp:", (ASSETS / f"tom1-lights-{name}.webp").stat().st_size, "bytes")

    print("base:", ASSETS / "tom1-ai-bg.webp")
    print("lamps:", len(LAMPS), "->", LAMPS_DIR)


if __name__ == "__main__":
    main()
