# -*- coding: utf-8 -*-
"""QA распознавания фото и сканов в ТОМ 1.

Синтетические «фотографии» документов (наклон, неравномерный свет, шум JPEG):
  * образец акта  -> объект и тип акта (Tesseract);
  * описание      -> реквизиты, подписанты, дата, договор, системы (Tesseract);
  * ведомость     -> 8 позиций: наименование, ед. изм., кол-во (EasyOCR);
  * те же листы как скан-PDF (без текстового слоя) -> OCR через рендер страниц;
  * полный путь через API и через страницу /tom1.
Данные синтетические, папка 13 не используется.
"""
from __future__ import annotations

import base64
import io
import json
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8787"
TMP = SITE / "runtime" / "qa-tom1-ocr"
OUT = SITE / "docs"
SCREENS = OUT / "screens"
FONT_PATH = SITE / "public" / "fonts" / "cambria-regular.ttf"
sys.path.insert(0, str(SITE / "server"))
import acts_engine as E  # noqa: E402

TMP.mkdir(parents=True, exist_ok=True)
SCREENS.mkdir(parents=True, exist_ok=True)
report = []


def step(name, **kw):
    kw["step"] = name
    report.append(kw)
    print(name, {k: v for k, v in kw.items() if k != "step"})


def F(size):
    return ImageFont.truetype(str(FONT_PATH), size)


def paper():
    return Image.new("RGB", (1240, 1754), (250, 247, 240))


def photoify(im, name, angle, quality):
    rot = im.rotate(angle, expand=True, resample=Image.BICUBIC, fillcolor=(250, 247, 240))
    w, h = rot.size
    grad = Image.new("L", (w, h), 0)
    px = grad.load()
    for y in range(h):
        for x in range(0, w, 4):
            v = int(245 - 45 * (x / w) - 25 * (y / h))
            for k in range(4):
                if x + k < w:
                    px[x + k, y] = v
    rot = Image.composite(rot, Image.blend(rot, Image.new("RGB", (w, h), (206, 196, 180)), 0.35), grad)
    rot = rot.filter(ImageFilter.GaussianBlur(0.6))
    path = TMP / name
    rot.save(path, quality=quality)
    return path


def make_photos():
    # Образец акта
    im = paper()
    d = ImageDraw.Draw(im)
    d.text((80, 90), "АКТ МОНТАЖНЫХ РАБОТ", font=F(38), fill=(25, 25, 25))
    d.text((80, 170), "Объект капитального строительства:", font=F(28), fill=(35, 35, 35))
    d.text((80, 215), "«Школа на 2000 мест по ул. Острогожская", font=F(30), fill=(25, 25, 25))
    d.text((80, 258), "в г. Воронеже».", font=F(30), fill=(25, 25, 25))
    d.text((80, 340), "Системы: АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС", font=F(26), fill=(35, 35, 35))
    d.text((80, 400), "Договор: № 1022-ТЕСТ    Дата: 28.12.2026", font=F(26), fill=(35, 35, 35))
    d.text((80, 470), "Подписанты: директор Иванов Иван Иванович,", font=F(26), fill=(35, 35, 35))
    d.text((80, 512), "главный инженер Петров Пётр Петрович.", font=F(26), fill=(35, 35, 35))
    sample = photoify(im, "sample_photo.jpg", 2.3, 72)

    # Ведомость с таблицей
    im = paper()
    d = ImageDraw.Draw(im)
    d.text((70, 70), "ВЕДОМОСТЬ МАТЕРИАЛОВ И ОБОРУДОВАНИЯ", font=F(32), fill=(25, 25, 25))
    x = [70, 150, 640, 800, 960]
    y = 170
    rh = 64
    d.rectangle([x[0], y, x[-1] + 80, y + rh], outline=(40, 40, 40), width=3)
    for xx in (x[1], x[2], x[3]):
        d.line([(xx, y), (xx, y + rh * 9)], fill=(60, 60, 60), width=2)
    for j, t in enumerate(["№", "Наименование", "Ед. изм.", "Кол-во"]):
        d.text((x[j] + 12, y + 18), t, font=F(25), fill=(25, 25, 25))
    rows = [
        ("1", "Кабель КПСнг(А)-FRLS 2х2х0,5", "м", "120"),
        ("2", "Кабель КПСнг(А)-FRLS 1х2х0,75", "м", "85"),
        ("3", "Провод ПВСнг(А)-LS 3х1,0", "м", "40"),
        ("4", "Извещатель пожарный дымовой ИП 212-64-R3", "шт", "12"),
        ("5", "Прибор приемно-контрольный R3-Рубеж-2ОП", "шт", "1"),
        ("6", "Лоток перфорированный 80х200х3000", "м", "55"),
        ("7", "Труба ПВХ гибкая гофрированная Ø20", "м", "210"),
        ("8", "Оповещатель охранно-пожарный Маяк-24-КПМ", "шт", "4"),
    ]
    for i, (a, b, c, e) in enumerate(rows, 1):
        yy = y + rh * i
        d.line([(x[0], yy), (x[-1] + 80, yy)], fill=(70, 70, 70), width=2)
        d.text((x[0] + 14, yy + 18), a, font=F(24), fill=(25, 25, 25))
        d.text((x[1] + 12, yy + 16), b, font=F(22), fill=(25, 25, 25))
        d.text((x[2] + 14, yy + 18), c, font=F(24), fill=(25, 25, 25))
        d.text((x[3] + 14, yy + 18), e, font=F(24), fill=(25, 25, 25))
    d.line([(x[-1] + 80, y), (x[-1] + 80, y + rh * 9)], fill=(60, 60, 60), width=2)
    d.line([(x[0], y + rh * 9), (x[-1] + 80, y + rh * 9)], fill=(40, 40, 40), width=3)
    table = photoify(im, "table_photo.jpg", -1.8, 71)

    # Описание реквизитов
    im = paper()
    d = ImageDraw.Draw(im)
    d.text((80, 100), "ПРАВКИ И РЕКВИЗИТЫ", font=F(34), fill=(25, 25, 25))
    lines = [
        "Застройщик: ООО «Тест-Заказчик»",
        "Подрядчик: ООО «Тест-Подрядчик»",
        "Проектировщик: ООО «Тест-Проект»",
        "Директор: Иванов Иван Иванович",
        "Главный инженер: Петров Пётр Петрович",
        "Дата: 28.12.2026",
        "Договор: № 1022-ТЕСТ",
        "Системы: АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС",
    ]
    for i, line in enumerate(lines):
        d.text((80, 190 + i * 62), line, font=F(28), fill=(30, 30, 30))
    notes = photoify(im, "notes_photo.jpg", 1.4, 74)
    return sample, notes, table


def pdf_from_image(jpg_path: Path) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(20, 20, 575, 822), filename=str(jpg_path))
    data = doc.tobytes()
    doc.close()
    return data


def enc(name: str, data: bytes) -> dict:
    return {"name": name, "data": base64.b64encode(data).decode()}


def norm_pdf(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ").replace("\u2011", "-")).strip()


sample, notes, table = make_photos()
sb, nb, tb = sample.read_bytes(), notes.read_bytes(), table.read_bytes()

# 1. Прямой разбор фото движком
t0 = time.time()
obj, kinds, w_sample = E.parse_samples([(sample.name, sb)])
profile, roles, extra, w_notes = E.read_notes("", [(notes.name, nb)])
items, w_base = E.parse_base([(table.name, tb)])
elapsed_direct = round(time.time() - t0, 1)
step("direct_photos", elapsed_sec=elapsed_direct, object=obj, kinds=kinds, profile=profile, roles=roles, extra=extra,
     items=[{"name": i["name"], "unit": i["unit"], "qty": i["qty"]} for i in items],
     warnings=w_sample + w_notes + w_base)
assert obj == "Школа на 2000 мест по ул. Острогожская в г. Воронеже", obj
assert "акт монтажных работ" in kinds, kinds
assert profile.get("customer") == "ООО «Тест-Заказчик»", profile
assert profile.get("contractor") == "ООО «Тест-Подрядчик»", profile
assert profile.get("designer") == "ООО «Тест-Проект»", profile
assert profile.get("director") == "Иванов Иван Иванович", profile
assert profile.get("chief_engineer") == "Петров Пётр Петрович", profile
assert profile.get("date") == "28.12.2026" and profile.get("contract") == "№ 1022-ТЕСТ", profile
assert profile.get("systems") == "АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС", profile
assert not extra, extra
assert len(items) == 8, len(items)
assert [i["qty"] for i in items] == [120.0, 85.0, 40.0, 12.0, 1.0, 55.0, 210.0, 4.0], items
assert [i["unit"] for i in items] == ["м", "м", "м", "шт", "шт", "м", "м", "шт"], items
names = " | ".join(i["name"] for i in items)
for piece in ("Кабель КПСнг(А)-FRLS 2х2х0,5", "Извещатель пожарный дымовой ИП 212-64-R3",
              "Прибор приемно-контрольный R3-Рубеж-2ОП", "Лоток перфорированный 80х200х3000",
              "Оповещатель охранно-пожарный Маяк-24-КПМ"):
    assert piece in names, (piece, names)
assert any("OCR" in w for w in w_sample + w_notes + w_base), "должны быть предупреждения о проверке OCR"

# 1a. Свободный текст описания: локальный ИИ-помощник (Ollama), если запущен.
ai_ok = E.ai_assist.available()
if ai_ok:
    free_notes = ("Объект — школа на 2000 мест по улице Острогожская в Воронеже. Заказчик — ООО «Тест-Заказчик», "
                  "подрядчик — ООО «Тест-Подрядчик», проектировщик — ООО «Тест-Проект». Работы ведёт директор "
                  "Иванов Иван Иванович, главный инженер — Петров Пётр Петрович. Договор № 1022-ТЕСТ от 28.12.2026. "
                  "Системы: АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС.")
    prof_ai, roles_ai, extra_ai, w_ai = E.read_notes(free_notes, [])
    step("ai_freeform_notes", available=True, model=E.ai_assist.MODEL, profile=prof_ai, warnings=w_ai)
    assert prof_ai.get("customer") == "ООО «Тест-Заказчик»", prof_ai
    assert prof_ai.get("contractor") == "ООО «Тест-Подрядчик»", prof_ai
    assert prof_ai.get("designer") == "ООО «Тест-Проект»", prof_ai
    assert prof_ai.get("director") == "Иванов Иван Иванович", prof_ai
    assert prof_ai.get("chief_engineer") == "Петров Пётр Петрович", prof_ai
    assert prof_ai.get("date") == "28.12.2026" and prof_ai.get("contract") == "№ 1022-ТЕСТ", prof_ai
    assert prof_ai.get("systems") == "АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС", prof_ai
    assert prof_ai.get("object", "").startswith("Школа на 2000 мест") and len(prof_ai["object"]) < 120, prof_ai
    assert any("ИИ-моделью" in w for w in w_ai), w_ai
else:
    step("ai_freeform_notes", available=False, skipped=True)

# 1b. Фото, повёрнутое на 90°: авто-ориентация должна найти тот же объект.
rotated = TMP / "sample_rotated90.jpg"
Image.open(sample).rotate(90, expand=True).save(rotated, quality=90)
obj_rot, kinds_rot, w_rot = E.parse_samples([(rotated.name, rotated.read_bytes())])
step("rotated_photo", object=obj_rot, kinds=kinds_rot, warnings=w_rot)
assert obj_rot == obj and "акт монтажных работ" in kinds_rot, (obj_rot, kinds_rot)

# 2. Те же листы как сканы PDF без текстового слоя
sample_pdf, notes_pdf, table_pdf = pdf_from_image(sample), pdf_from_image(notes), pdf_from_image(table)
t0 = time.time()
obj_pdf, kinds_pdf, w_sp = E.parse_samples([("sample_scan.pdf", sample_pdf)])
prof_pdf, _, _, w_np = E.read_notes("", [("notes_scan.pdf", notes_pdf)])
items_pdf, w_bp = E.parse_base([("table_scan.pdf", table_pdf)])
step("scanned_pdfs", elapsed_sec=round(time.time() - t0, 1), object=obj_pdf, kinds=kinds_pdf, profile=prof_pdf,
     items=[{"name": i["name"], "unit": i["unit"], "qty": i["qty"]} for i in items_pdf], warnings=w_sp + w_np + w_bp)
assert obj_pdf == obj and "акт монтажных работ" in kinds_pdf, (obj_pdf, kinds_pdf)
assert prof_pdf.get("director") == "Иванов Иван Иванович" and prof_pdf.get("customer") == "ООО «Тест-Заказчик»", prof_pdf
assert len(items_pdf) == 8 and [i["qty"] for i in items_pdf] == [120.0, 85.0, 40.0, 12.0, 1.0, 55.0, 210.0, 4.0], items_pdf

# 3. API: полная сборка по фото
before_builds = len(list((SITE / "runtime" / "tom1-builds").glob("*.pdf")))
payload = {
    "sample": [enc(sample.name, sb)],
    "notes": {"text": "", "files": [enc(notes.name, nb)]},
    "base": [enc(table.name, tb)],
}
req = urllib.request.Request(BASE + "/api/tom1/build", data=json.dumps(payload).encode("utf-8"),
                             headers={"Content-Type": "application/json"}, method="POST")
t0 = time.time()
srv = {}
with urllib.request.urlopen(req, timeout=240) as r:
    srv = json.load(r)
api_elapsed = round(time.time() - t0, 1)
step("api_photo_build", elapsed_sec=api_elapsed, pages=srv.get("pages"), acts=len(srv.get("acts", [])),
     items=srv.get("items"), warnings=srv.get("warnings", []), pdf=srv.get("pdf"), zip=srv.get("zip"))
assert srv.get("pages", 0) >= 11 and len(srv.get("acts", [])) >= 9, srv
assert srv.get("items") == 8, srv
assert any("OCR" in w for w in srv.get("warnings", [])), srv.get("warnings")
with urllib.request.urlopen(BASE + srv["pdf"], timeout=60) as r:
    pdf_bytes = r.read()
with fitz.open(stream=pdf_bytes, filetype="pdf") as d:
    pages = d.page_count
    texts = [norm_pdf(p.get_text()) for p in d]
    alltext = " ".join(texts)
    watermarked = sum(1 for t in texts if "демо" in t.casefold())
step("api_pdf_text", pages=pages, watermarked=watermarked, first=texts[0][:160],
     has_object="Школа на 2000 мест по ул. Острогожская в г. Воронеже" in alltext,
     has_items=all(x in alltext for x in ("Извещатель пожарный дымовой ИП 212-64-R3", "Оповещатель охранно-пожарный Маяк-24-КПМ",
                                         "Лоток перфорированный 80х200х3000")))
assert pages >= 11 and watermarked == pages
for val in ("Школа на 2000 мест по ул. Острогожская в г. Воронеже", "Иванов Иван Иванович",
            "Петров Пётр Петрович", "ООО «Тест-Заказчик»", "ООО «Тест-Подрядчик»", "№ 1022-ТЕСТ",
            "Извещатель пожарный дымовой ИП 212-64-R3", "Лоток перфорированный 80х200х3000",
            "Оповещатель охранно-пожарный Маяк-24-КПМ"):
    assert val in alltext, f"Нет в PDF после OCR: {val}"

# 4. UI: загрузка трёх фото и сборка на /tom1
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)
    page.goto(BASE + "/tom1", wait_until="networkidle")
    page.wait_for_timeout(700)
    page.locator('input[aria-label="Загрузить образец акта"]').set_input_files(str(sample))
    page.locator('input[aria-label="Загрузить описание правок"]').set_input_files(str(notes))
    page.locator('input[aria-label="Загрузить ведомость, смету или спецификацию"]').set_input_files(str(table))
    page.wait_for_timeout(900)
    filled = page.evaluate("""() => ({
        files: [...document.querySelectorAll('.tom1-file')].map(e => e.innerText.replace(/\\n/g, ' ')),
        disabled: document.querySelector('.tom1-ai-bar .btn').disabled,
        status: document.querySelector('.tom1-ai-status small')?.innerText,
        dataLit: Number(document.querySelector('.tom1-scene')?.dataset.lit || 0),
        sceneTop: !!document.querySelector('.tom1-scene.is-top-on'),
        sceneBottom: !!document.querySelector('.tom1-scene.is-bottom-on'),
        hints: [...document.querySelectorAll('.tom1-drop-copy small')].map(e => e.innerText),
    })""")
    step("ui_photo_files", **filled)
    assert len(filled["files"]) == 3 and not filled["disabled"] and filled["dataLit"] == 8, filled
    assert filled["sceneTop"] and filled["sceneBottom"], filled
    assert all("OCR" in h for h in filled["hints"]), filled["hints"]
    page.screenshot(path=str(SCREENS / "tom1-1440-photo-filled.png"), full_page=True)
    t0 = time.time()
    page.locator(".tom1-ai-bar .btn").click()
    page.wait_for_selector(".tom1-result, .tom1-result--error", timeout=120000)
    page.wait_for_timeout(1800)
    ui = page.evaluate("""() => ({
        error: document.querySelector('.tom1-result--error')?.innerText.replace(/\\n/g, ' | ') || '',
        text: document.querySelector('.tom1-result')?.innerText.replace(/\\n/g, ' | '),
        status: document.querySelector('.tom1-ai-status small')?.innerText,
        pdf: [...document.querySelectorAll('.tom1-result a')].map(a => a.getAttribute('href')),
        dataLit: Number(document.querySelector('.tom1-scene')?.dataset.lit || 0),
        sceneTop: !!document.querySelector('.tom1-scene.is-top-on'),
        sceneBottom: !!document.querySelector('.tom1-scene.is-bottom-on'),
    })""")
    step("ui_photo_build", elapsed_sec=round(time.time() - t0, 1), **ui)
    assert not ui["error"], ui["error"]
    assert "11 стр." in ui["text"] and "9 документов" in ui["text"] and "Позиций ведомости: 8" in ui["text"], ui["text"]
    assert "OCR" in ui["text"], ui["text"]
    assert ui["dataLit"] == 8 and ui["sceneTop"] and ui["sceneBottom"], ui
    assert any(h and h.endswith(".pdf") for h in ui["pdf"]), ui
    details = page.evaluate("""() => ({
        details: !!document.querySelector('.tom1-recognized'),
        open: !!document.querySelector('.tom1-recognized')?.open,
        requisites: document.querySelectorAll('.tom1-req-list > div').length,
        items: document.querySelectorAll('.tom1-item-preview li').length,
        summary: document.querySelector('.tom1-recognized summary')?.innerText.replace(/\\s+/g, ' '),
    })""")
    step("ui_recognized_details", **details)
    assert details["details"] and details["open"] and details["requisites"] >= 5 and details["items"] == 8, details
    quality = page.evaluate("""() => ({
        box: !!document.querySelector('.tom1-quality'),
        text: document.querySelector('.tom1-quality')?.innerText.replace(/\\n/g, ' | '),
        checks: document.querySelectorAll('.tom1-quality-checks li').length,
        warn: document.querySelectorAll('.tom1-quality-checks li.is-warn').length,
    })""")
    step("ui_quality", **quality)
    assert quality["box"] and quality["checks"] >= 5 and quality["warn"] == 0, quality
    assert "замечаний нет" in quality["text"], quality["text"]
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(600)
    page.screenshot(path=str(SCREENS / "tom1-1440-photo-result.png"), full_page=True)
    step("ui_console_errors", errors=errors)
    assert not errors, errors
    browser.close()

# 5. Чистые исходники не сохраняются, лишние сборки не копятся
left = sorted(p.name for p in (SITE / "runtime" / "tom1-builds").glob("*"))
build_ids = {p.stem for p in (SITE / "runtime" / "tom1-builds").glob("*") if p.suffix in (".pdf", ".zip")}
step("runtime", builds=len(build_ids), build_files=left[:4])
assert len(build_ids) <= 12

(OUT / "qa-tom1-ocr.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
shutil.rmtree(TMP, ignore_errors=True)
print("TOM1_OCR_QA_OK")
