# -*- coding: utf-8 -*-
"""Обновить парадные превью школьного демо-сайта.

Создаёт:
  docs/screens/home-reference-1344.png   — главная 1344×756 (как референс)
  docs/screens/home-390-view.png         — мобильная главная 390×844 без прокрутки
  docs/screens/home-reference-compare.png — референс / текущая версия
  docs/screens/home-live-preview.gif     — анимация ламп и тока по линиям
  docs/screens/menu-1440.png             — открытое меню
  docs/screens/home-layers-1440.png      — открытые слои карты

Запуск: python scripts/make_previews.py
Требуется запущенный сервер на http://127.0.0.1:8787 и пакет Pillow.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent
SCREENS = SITE / "docs" / "screens"
REFERENCE = SITE / "docs" / "reference" / "city-reference.png"
BASE = "http://127.0.0.1:8787"
SCREENS.mkdir(parents=True, exist_ok=True)


def main():
    frames = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1344, "height": 756})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.screenshot(path=str(SCREENS / "home-reference-1344.png"))

        # 20 кадров с шагом 0.3 с: видно пульсацию ламп и бегущий по линиям ток
        for _ in range(20):
            png = page.screenshot()
            frames.append(Image.open(io.BytesIO(png)).convert("RGB").resize((1008, 567), Image.LANCZOS))
            page.wait_for_timeout(300)

        # Открытое меню
        page.locator(".menu-btn").click()
        page.wait_for_selector(".drawer", timeout=10000)
        page.wait_for_timeout(500)
        page.screenshot(path=str(SCREENS / "menu-1440.png"))
        page.keyboard.press("Escape")
        page.wait_for_selector(".drawer", state="detached")

        # Открытые слои карты
        page.locator(".cmd-layers").click()
        page.wait_for_timeout(500)
        page.screenshot(path=str(SCREENS / "home-layers-1440.png"))
        page.close()

        # Мобильная главная без прокрутки
        mp = browser.new_page(viewport={"width": 390, "height": 844})
        mp.goto(BASE + "/", wait_until="networkidle")
        mp.wait_for_timeout(900)
        mp.screenshot(path=str(SCREENS / "home-390-view.png"))
        mp.close()
        browser.close()

    # GIF
    frames[0].save(
        SCREENS / "home-live-preview.gif",
        save_all=True,
        append_images=frames[1:],
        duration=120,
        loop=0,
        optimize=True,
    )

    # Сравнение с референсом
    ref = Image.open(REFERENCE).convert("RGB")
    ours = Image.open(SCREENS / "home-reference-1344.png").convert("RGB")
    H = 756
    canvas = Image.new("RGB", (1344, 30 + H + 30 + H + 20), (16, 15, 12))
    d = ImageDraw.Draw(canvas)
    canvas.paste(ref, (0, 30))
    canvas.paste(ours, (0, 30 + H + 30))
    d.text((14, 8), "REFERENCE 1344x756", fill=(230, 210, 165))
    d.text((14, 30 + H + 8), "AI-ID - school demo: Cambria, gold text, glass, plaque above the tower", fill=(230, 210, 165))
    canvas.save(SCREENS / "home-reference-compare.png")
    print("previews updated; errors:", errors, "frames:", len(frames))


if __name__ == "__main__":
    main()
