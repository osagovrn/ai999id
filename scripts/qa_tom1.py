# -*- coding: utf-8 -*-
"""QA страницы «Том 1 · AI-сборка» и серверного движка актов.

Проверяет полный путь: загрузка образца DOCX, описания, ведомости XLSX →
POST /api/tom1/build → PDF + ZIP → проверка содержимого PDF.
Исходные файлы синтетические, данные папки 13 не используются.
"""
from __future__ import annotations

import io
import hashlib
import json
import re
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

import fitz
from docx import Document
from openpyxl import Workbook
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8787"
TMP = SITE / "runtime" / "qa-tom1"
OUT = SITE / "docs"
SCREENS = OUT / "screens"
TMP.mkdir(parents=True, exist_ok=True)
SCREENS.mkdir(parents=True, exist_ok=True)
results = []

# Хэши запрещённых терминов: в исходнике проверки нет самих строк.
BANNED_HASHES = {
    "dcfcdeb804c0ab82ba298325abb4a8d592c9881afe02c3fde26df48538994918",
    "db7022f937e8fd6316445879042d292bb340dfa9170e8c7141bd3eb958a4119b",
    "f850f4f6274e9ef735b09f8535bcab2bab9a50089ddde3aab091e0b0eae7bb09",
    "58427f639d619e8fcf1c10634c2ac6e6494af3ed78c357425fa7f2cd9745034a",
    "aa2e5fcb175edc9f3df30eb56927845364ca328f47fade2bf24c9b6a8dba8dda",
    "03e06b635973fa0591897be1f657f363ec7448f778a8f57a8d92f647374cf0f6",
    "5d6204724db72ecf4373ee94607a9d01fbec0f9c96666aaa7804d3f9fd0bf6d6",
    "c9c6ee22e5c5905d256a7b0278828eacf3b579c9bbc8f5ceb3082afbfd73956a",
}


def step(name, **kw):
    kw["step"] = name
    results.append(kw)
    print(name, {k: v for k, v in kw.items() if k != "step"})


def make_docx(name: str) -> str:
    d = Document()
    d.add_paragraph("Объект капитального строительства: «Школа на 2000 мест по ул. Острогожская в г. Воронеже». "
                    "(наименование проектной документации)")
    d.add_paragraph("Образец акта монтажных работ. Демонстрационный файл для проверки сборки.")
    p = TMP / name
    d.save(str(p))
    return str(p)


def make_xlsx(name: str) -> str:
    wb = Workbook()
    sh = wb.active
    sh.title = "Ведомость"
    sh.append(["№", "Наименование", "Ед. изм.", "Кол-во"])
    rows = [
        ["1", "Кабель КПСнг(А)-FRLS 2х2х0,5", "м", 120],
        ["2", "Кабель КПСнг(А)-FRLS 1х2х0,75", "м", 85],
        ["3", "Провод ПВСнг(А)-LS 3х1,0", "м", 40],
        ["4", "Извещатель пожарный дымовой ИП 212-64-R3", "шт", 12],
        ["5", "Прибор приемно-контрольный R3-Рубеж-2ОП", "шт", 1],
        ["6", "Лоток перфорированный 80х200х3000", "м", 55],
        ["7", "Труба ПВХ гибкая гофрированная Ø20", "м", 210],
        ["8", "Оповещатель охранно-пожарный Маяк-24-КПМ", "шт", 4],
    ]
    for row in rows:
        sh.append(row)
    p = TMP / name
    wb.save(str(p))
    return str(p)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ").replace("\u2011", "-").replace("\u2010", "-")).strip()


def lamp_on(page):
    """id горящих ламп сцены в порядке DOM."""
    return page.evaluate("""() => [...document.querySelectorAll('.tom1-lamp.is-on')]
        .map(e => e.className.match(/tom1-lamp--([a-z0-9-]+)/)[1])""")


def scene_on(page):
    """Состояние половин сцены и локальных ламп."""
    return page.evaluate("""() => {
        const sc = document.querySelector('.tom1-scene');
        return {
            top: !!sc?.classList.contains('is-top-on'),
            bottom: !!sc?.classList.contains('is-bottom-on'),
            building: !!sc?.classList.contains('is-building'),
            dataLit: Number(sc?.dataset.lit || 0),
            topLayer: !!document.querySelector('.tom1-lights--top.is-on'),
            bottomLayer: !!document.querySelector('.tom1-lights--bottom.is-on'),
            local: [...document.querySelectorAll('.tom1-lamp.is-on')].map(e => e.className.match(/tom1-lamp--([a-z0-9-]+)/)[1]),
        };
    }""")


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)

    page.goto(BASE + "/tom1", wait_until="networkidle")
    page.wait_for_timeout(800)
    initial = page.evaluate("""() => ({
        h1: document.querySelectorAll('h1').length,
        overflow: document.documentElement.scrollWidth - window.innerWidth,
        cards: document.querySelectorAll('.tom1-card').length,
        uploads: document.querySelectorAll('.tom1-card input[type=file]').length,
        disabled: document.querySelector('.tom1-ai-bar .btn').disabled,
        lamps: document.querySelectorAll('.tom1-lamp').length,
        lit: [...document.querySelectorAll('.tom1-lamp.is-on')].length,
        lights: document.querySelectorAll('.tom1-lights').length,
        dataLit: Number(document.querySelector('.tom1-scene')?.dataset.lit || 0),
        title: document.title,
        brandMark: !!document.querySelector('.site-header .brand-name .brand-mark'),
        brandCentered: (() => {
            const n = document.querySelector('.site-header .brand-name')?.getBoundingClientRect();
            const s = document.querySelector('.site-header .brand-sub')?.getBoundingClientRect();
            return !!n && !!s && Math.abs((n.left + n.width / 2) - (s.left + s.width / 2)) < 1.5;
        })(),
        cursorPage: getComputedStyle(document.querySelector('.tom1-page')).cursor,
        cursorCard: getComputedStyle(document.querySelector('.tom1-card')).cursor,
        cursorDrop: getComputedStyle(document.querySelector('.tom1-drop-btn')).cursor,
        cursorTextarea: getComputedStyle(document.querySelector('#tom1-notes')).cursor,
    })""")
    step("initial", **initial)
    assert initial["h1"] == 1 and initial["overflow"] == 0
    assert initial["cards"] == 4 and initial["uploads"] == 3 and initial["disabled"]
    assert initial["lamps"] == 8 and initial["lit"] == 0, "Сцена должна начинаться с погашенных ламп"
    assert initial["lights"] == 2 and initial["dataLit"] == 0, initial
    assert initial["title"].endswith("AI-ИД") and initial["brandMark"] and initial["brandCentered"], initial
    assert initial["cursorPage"] == "pointer" and initial["cursorCard"] == "pointer", initial
    assert initial["cursorDrop"] == "pointer" and initial["cursorTextarea"] == "text", initial

    # Наведение мыши на форму зажигает её лампы, уход — гасит.
    hover_cases = [
        (".tom1-card--sample", ["left-top", "bottom-l1"]),
        (".tom1-card--notes", ["right", "bottom-l2"]),
        (".tom1-card--base", ["left-bot", "bottom-r1"]),
    ]
    for selector, expected in hover_cases:
        page.locator(selector).hover()
        page.wait_for_timeout(450)
        assert lamp_on(page) == expected, (selector, lamp_on(page))
        assert scene_on(page)["dataLit"] == 0, selector
        page.mouse.move(720, 80)
        page.wait_for_timeout(450)
        assert lamp_on(page) == [], (selector, lamp_on(page))
    step("lamps_hover_on_leave", ok=True)

    # Клик по «Перетащите файл…» зажигает лампу рядом с формой; отмена выбора гасит её.
    with page.expect_file_chooser() as fc_info:
        page.locator(".tom1-card--sample .tom1-drop-btn").click()
    page.wait_for_timeout(150)
    step("lamps_after_click_sample", on=lamp_on(page))
    assert lamp_on(page) == ["left-top", "bottom-l1"], lamp_on(page)
    page.screenshot(path=str(SCREENS / "tom1-1440-lamps-click.png"), full_page=True)
    fc_info.value.set_files([])
    page.wait_for_timeout(900)
    assert lamp_on(page) == [], lamp_on(page)

    with page.expect_file_chooser() as fc_info:
        page.locator(".tom1-card--base .tom1-drop-btn").click()
    page.wait_for_timeout(150)
    assert lamp_on(page) == ["left-bot", "bottom-r1"], lamp_on(page)
    fc_info.value.set_files([])
    page.wait_for_timeout(900)
    assert lamp_on(page) == [], lamp_on(page)

    # Фокус в поле реквизитов тоже зажигает лампы справа, пустое поле при уходе — гасит.
    page.locator("#tom1-notes").click()
    page.wait_for_timeout(500)
    assert lamp_on(page) == ["right", "bottom-l2"], lamp_on(page)
    page.locator("#tom1-notes").blur()
    page.wait_for_timeout(500)
    assert lamp_on(page) == [], lamp_on(page)
    step("lamps_armed_and_cancel", ok=True)

    sample = make_docx("Образец_акта.docx")
    base = make_xlsx("Ведомость_материалов.xlsx")
    desc = TMP / "Описание_правок.txt"
    desc.write_text("Директор: Иванов Иван Иванович\nГлавный инженер: Петров Пётр Петрович\n"
                    "Начальник отдела контроля качества: Сидоров Сергей Сергеевич\n", encoding="utf-8")

    page.locator('input[aria-label="Загрузить образец акта"]').set_input_files(sample)
    page.wait_for_timeout(800)
    scene = scene_on(page)
    step("lamps_after_sample", **scene)
    # 01 (образец) зажигает верхнюю половину сцены: 4 лампы + верхний рисунок.
    assert scene["top"] and not scene["bottom"] and scene["dataLit"] == 4 and scene["local"] == [], scene
    assert scene["topLayer"] and not scene["bottomLayer"], scene
    # Заполненная форма держит свою половину после ухода мыши с другой формы.
    page.locator(".tom1-card--base").hover()
    page.wait_for_timeout(300)
    page.mouse.move(720, 80)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    step("lamps_filled_stay_on", **scene)
    assert scene["top"] and not scene["bottom"] and scene["dataLit"] == 4 and scene["local"] == [], scene
    page.screenshot(path=str(SCREENS / "tom1-1440-lamps-progress.png"), full_page=True)

    page.locator("#tom1-notes").fill("Застройщик: ООО «Тест-Заказчик»\nПодрядчик: ООО «Тест-Подрядчик»\n"
                                     "Проектировщик: ООО «Тест-Проект»\nДоговор: № 1022-ТЕСТ\nДата: 28.12.2026\n"
                                     "Системы: АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС")
    page.wait_for_timeout(800)
    scene = scene_on(page)
    step("lamps_after_notes", **scene)
    # Заполнены 01 и 02 (любые два шага) — горит весь рисунок и все 8 ламп.
    assert scene["top"] and scene["bottom"] and scene["dataLit"] == 8 and scene["local"] == [], scene

    page.locator('input[aria-label="Загрузить ведомость, смету или спецификацию"]').set_input_files(base)
    page.wait_for_timeout(1000)
    scene = scene_on(page)
    step("lamps_after_base", **scene)
    # 03 (основа) добавляет нижнюю половину — вместе все 8 ламп и весь рисунок.
    assert scene["top"] and scene["bottom"] and scene["dataLit"] == 8 and scene["local"] == [], scene
    assert scene["topLayer"] and scene["bottomLayer"], scene

    page.locator('input[aria-label="Загрузить описание правок"]').set_input_files(str(desc))
    page.wait_for_timeout(500)
    uploaded = page.evaluate("""() => ({
        files: [...document.querySelectorAll('.tom1-file')].map(e => e.innerText.replace(/\\n/g, ' ')),
        status: document.querySelector('.tom1-ai-status small')?.innerText,
        disabled: document.querySelector('.tom1-ai-bar .btn').disabled,
        cards: [...document.querySelectorAll('.tom1-card')].map(e => ({ sh: e.scrollHeight, ch: e.clientHeight })),
        lamps: [...document.querySelectorAll('.tom1-outputs li')].map(e => e.className),
    })""")
    step("files_uploaded", **uploaded)
    assert len(uploaded["files"]) == 3 and uploaded["status"].startswith("Файлов: 3")
    assert not uploaded["disabled"] and all(c["sh"] <= c["ch"] + 1 for c in uploaded["cards"])
    assert all("is-ready" in x for x in uploaded["lamps"])
    assert scene_on(page)["dataLit"] == 8
    page.screenshot(path=str(SCREENS / "tom1-1440-filled.png"), full_page=True)

    t0 = time.time()
    page.locator(".tom1-ai-bar .btn").click()
    page.wait_for_selector(".tom1-result, .tom1-result--error", timeout=60000)
    elapsed = round(time.time() - t0, 1)
    page.wait_for_timeout(500)
    result = page.evaluate("""() => ({
        text: document.querySelector('.tom1-result')?.innerText.replace(/\\n/g, ' | '),
        error: document.querySelector('.tom1-result--error')?.innerText.replace(/\\n/g, ' | ') || '',
        pdf: [...document.querySelectorAll('.tom1-result a')].map(a => ({ text: a.innerText.trim(), href: a.getAttribute('href') })),
        status: document.querySelector('.tom1-ai-status small')?.innerText,
        button: document.querySelector('.tom1-ai-bar .btn')?.innerText.trim(),
    })""")
    step("build_result", elapsed_sec=elapsed, **result)
    assert not result["error"], result["error"]
    assert "комплект собран" in result["text"].casefold() or "комплект собран" in result["text"].lower()
    assert len(result["pdf"]) >= 2, result["pdf"]
    done_state = scene_on(page)
    step("lamps_after_done", **done_state)
    assert done_state["dataLit"] == 8 and not done_state["building"], done_state
    recognized = page.evaluate("""() => ({
        details: !!document.querySelector('.tom1-recognized'),
        requisites: document.querySelectorAll('.tom1-req-list > div').length,
        items: document.querySelectorAll('.tom1-item-preview li').length,
        open: !!document.querySelector('.tom1-recognized')?.open,
        summary: document.querySelector('.tom1-recognized summary')?.innerText.replace(/\\s+/g, ' '),
    })""")
    step("recognized_preview", **recognized)
    assert recognized["details"] and recognized["requisites"] >= 5 and recognized["items"] == 8, recognized
    assert "Проверить распознанные данные" in recognized["summary"], recognized["summary"]
    quality = page.evaluate("""() => ({
        box: !!document.querySelector('.tom1-quality'),
        text: document.querySelector('.tom1-quality')?.innerText.replace(/\\n/g, ' | '),
        checks: document.querySelectorAll('.tom1-quality-checks li').length,
        warn: document.querySelectorAll('.tom1-quality-checks li.is-warn').length,
    })""")
    step("quality_check", **quality)
    assert quality["box"] and quality["checks"] >= 5 and quality["warn"] == 0, quality
    assert "замечаний нет" in quality["text"], quality["text"]
    # После запуска сборки все лампы горят и не тухнут при уходе мыши.
    page.locator(".tom1-card--notes").hover()
    page.wait_for_timeout(250)
    page.mouse.move(720, 80)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    assert scene["top"] and scene["bottom"] and scene["dataLit"] == 8 and not scene["building"], scene
    step("lamps_after_build_stay_on", dataLit=scene["dataLit"])
    page.screenshot(path=str(SCREENS / "tom1-1440-result.png"), full_page=True)

    # Скачиваем PDF и проверяем содержимое
    pdf_href = next(x["href"] for x in result["pdf"] if x["href"].endswith(".pdf"))
    zip_href = next(x["href"] for x in result["pdf"] if x["href"].endswith(".zip"))
    with urllib.request.urlopen(BASE + pdf_href, timeout=60) as r:
        pdf_bytes = r.read()
    pdf_path = TMP / "acts-result.pdf"
    pdf_path.write_bytes(pdf_bytes)
    with fitz.open(str(pdf_path)) as d:
        pages = d.page_count
        texts = [norm(pg.get_text()) for pg in d]
        first = texts[0]
        second = texts[1]
        alltext = " ".join(texts)
        watermarked = sum(1 for t in texts if "демо" in t.casefold())
        pdf_check = {
            "pages": pages,
            "watermarked_pages": watermarked,
            "first": first[:220],
            "registry": second[:400],
            "acts": [t for t in texts if "АКТ № 1" in t or "АКТ № 2" in t][:2],
        }
    step("pdf_download_check", **pdf_check)
    assert pages >= 11, pages
    assert watermarked == pages, (watermarked, pages)
    assert "ТОМ 1" in first and "АКТЫ" in first and "ДЕМО" in first
    assert "ОБЩИЙ РЕЕСТР" in second and "Акт монтажных работ" in second
    for item in ["Кабель КПСнг", "Извещатель пожарный", "Лоток перфорированный", "Оповещатель охранно-пожарный"]:
        assert item in alltext, f"Нет позиции в PDF: {item}"
    for val in ["Иванов Иван Иванович", "Петров Пётр Петрович", "Сидоров Сергей Сергеевич", "ООО «Тест-Заказчик»", "ООО «Тест-Подрядчик»"]:
        assert val in alltext, f"Нет реквизита в PDF: {val}"
    tokens = re.findall(r"[0-9a-zа-яё][0-9a-zа-яё.\-]*", alltext.casefold())
    for n in (1, 2, 3):
        for i in range(len(tokens) - n + 1):
            phrase = " ".join(tokens[i:i + n])
            assert hashlib.sha256(phrase.encode("utf-8")).hexdigest() not in BANNED_HASHES, "Запрещённое упоминание в PDF"
    assert "НОРМА (демо)" in alltext

    # ZIP с отдельными PDF
    with urllib.request.urlopen(BASE + zip_href, timeout=60) as r:
        zip_bytes = r.read()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = z.namelist()
        bad = z.testzip()
        assert bad is None
        assert len(names) >= 11, names
        sample_name = next(n for n in names if "Акт_1" in n or "Акт_2" in n)
        with fitz.open(stream=z.read(sample_name), filetype="pdf") as d:
            zip_pdf_pages = d.page_count
    step("zip_check", files=len(names), sample=sample_name, sample_pages=zip_pdf_pages)

    # Ответственность/устойчивость: страница не должна ломаться при ресайзах
    responsive = []
    for w, h in [(1440, 1000), (1280, 900), (1180, 900), (1024, 800), (768, 1024), (600, 900), (430, 900), (390, 844), (360, 780)]:
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(300)
        m = page.evaluate("""() => ({
            scroll: [document.documentElement.scrollWidth, document.documentElement.clientWidth],
            h1: document.querySelectorAll('h1').length,
            compact: !!document.querySelector('.tom1-compact'),
            cards: document.querySelectorAll('.tom1-card').length,
            result: !!document.querySelector('.tom1-result'),
            lamps: document.querySelectorAll('.tom1-lamp').length,
            lights: document.querySelectorAll('.tom1-lights').length,
            dataLit: Number(document.querySelector('.tom1-scene')?.dataset.lit || 0),
        })""")
        responsive.append({"viewport": f"{w}x{h}", **m})
    step("responsive", cases=responsive)
    assert all(x["scroll"][0] <= x["scroll"][1] + 1 and x["h1"] == 1 and x["cards"] == 4 for x in responsive)
    assert all(x["result"] for x in responsive)
    assert all(x["lamps"] == 8 for x in responsive)
    assert all(x["lights"] == 2 and x["dataLit"] == 8 for x in responsive)

    # Гашение ламп: снять описание, очистить текст, убрать образец и основу.
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.wait_for_timeout(300)
    page.locator(".tom1-card--notes .tom1-file button").first.click()
    page.mouse.move(720, 500)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    assert scene["top"] and scene["bottom"] and scene["dataLit"] == 8 and scene["local"] == [], scene
    page.locator("#tom1-notes").fill("")
    page.locator("#tom1-notes").blur()
    page.mouse.move(720, 500)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    assert scene["top"] and scene["bottom"] and scene["dataLit"] == 8 and scene["local"] == [], scene
    page.locator(".tom1-card--sample .tom1-file button").first.click()
    page.mouse.move(720, 500)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    # Осталась только основа (03) — горит нижняя половина.
    assert not scene["top"] and scene["bottom"] and scene["dataLit"] == 4 and scene["local"] == [], scene
    page.locator(".tom1-card--base .tom1-file button").first.click()
    page.mouse.move(720, 500)
    page.wait_for_timeout(500)
    scene = scene_on(page)
    assert not scene["top"] and not scene["bottom"] and scene["dataLit"] == 0 and scene["local"] == [], scene
    step("lamps_after_clear", **scene, files=page.locator(".tom1-file").count())

    step("console_errors", errors=errors)
    assert not errors, f"console errors: {errors}"
    browser.close()

(OUT / "qa-tom1.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
shutil.rmtree(TMP, ignore_errors=True)
print("TOM1_QA_OK")
