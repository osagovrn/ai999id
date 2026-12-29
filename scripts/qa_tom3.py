# -*- coding: utf-8 -*-
"""QA ТОМ 3 «Сертификаты и паспорта».

Проверяет на синтетических данных:
  • разбор ведомости/сметы/спецификации (XLSX, CSV) и отделение материалов от работ;
  • реестр материалов, поиск сертификатов по реестру (PDF + скан-JPG через OCR),
    виды и номера документов, сопоставление по марке, неиспользованные документы;
  • сборку тома: титул, реестр с диапазонами страниц, документы о качестве,
    сквозную нумерацию 1–N, «ДЕМО», PDF и ZIP;
  • API /api/tom3/registry, /api/tom3/search, /api/tom3/build и понятные ошибки;
  • UI: кнопка загрузки ведомости, реестр, отдельное окно поиска сертификатов,
    сборка, скачивание, desktop/mobile, 0 ошибок консоли.

Запуск: python scripts/qa_tom3.py [--keep]
Исходники и сборки после прогона удаляются (кроме docs/screens/tom3-*.png и docs/qa-tom3.json).
"""
from __future__ import annotations

import base64
import io
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import fitz
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
BASE = "http://127.0.0.1:8787"
QA_DIR = ROOT / "runtime" / "qa-tom3"
SHOTS = ROOT / "docs" / "screens"
SHOTS.mkdir(parents=True, exist_ok=True)
FONT_PATH = ROOT / "public" / "fonts" / "cambria-regular.ttf"
KEEP = "--keep" in sys.argv
CREATED_BUILDS: list[str] = []
REPORT: dict = {"steps": []}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def norm(t: str) -> str:
    return (t or "").replace("\u00a0", " ").replace("\u2011", "-").replace("\u2010", "-")


def flat(t: str) -> str:
    """Текст PDF без переносов строк: ячейки таблицы могут переноситься."""
    return re.sub(r"\s+", " ", norm(t)).strip()


def log(name, **data):
    REPORT["steps"].append({"name": name, **data})
    print(f"[ok] {name}: {json.dumps(data, ensure_ascii=False)[:300]}")


def api_post(path: str, payload: dict, expected=(200,)):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read()
    try:
        parsed = json.loads(body.decode("utf-8"))
    except Exception:
        parsed = None
    if status not in expected:
        raise AssertionError(f"POST {path}: ожидался статус {expected}, получен {status}: {body[:300]!r}")
    return status, parsed


def api_get_bytes(path: str) -> bytes:
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        check(r.status == 200, f"GET {path}: {r.status}")
        return r.read()


# ─────────────────────────── синтетические данные ───────────────────────────

def make_xlsx(name: str, rows: list[tuple], headers=("№", "Наименование", "Ед. изм.", "Кол-во", "Примечание")) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ведомость"
    ws.append(list(headers))
    for i, r in enumerate(rows, 1):
        ws.append([i, *r])
    path = QA_DIR / name
    wb.save(path)
    return path


MATERIALS = [
    ("Кабель КПСнг(А)-FRLS 2х2х0,5", "м", 120, ""),
    ("Кабель КПСнг(А)-FRLS 1х2х0,75", "м", 85, ""),
    ("Извещатель пожарный дымовой ИП 212-64-R3", "шт", 12, ""),
    ("Оповещатель охранно-пожарный Маяк-24-КПМ", "шт", 4, ""),
    ("Труба ПВХ гибкая гофрированная 020", "м", 210, ""),
    ("Лоток перфорированный 80х200х3000", "м", 55, ""),
    ("Изоляционная лента ПВХ 19 мм х 20 м", "шт", 5, ""),
    ("Устройство защитного отключения УЗО-2 40А", "шт", 2, ""),
    ("Прокладка резиновая ДУ50", "шт", 10, ""),
]
WORKS = [
    ("Монтаж кабеля КПСнг(А)-FRLS 2х2х0,5", "м", 120, ""),
    ("Прокладка кабеля в гофре", "м", 210, ""),
    ("Установка извещателя пожарного", "шт", 12, ""),
    ("Устройство основания под лоток", "м2", 20, ""),
    ("Пусконаладочные работы", "компл", 1, ""),
    ("Демонтаж старого шкафа", "шт", 1, ""),
    ("Окраска стен", "м2", 30, ""),
    ("Изоляция труб", "м", 15, ""),
    ("Обработка древесины", "м2", 10, ""),
]


def make_estimate() -> Path:
    return make_xlsx("Ведомость_материалов.xlsx", MATERIALS + WORKS)


def make_cert_pdf(fname: str, pages: list[list[tuple[str, float]]]) -> Path:
    d = fitz.open()
    for lines in pages:
        p = d.new_page(width=595, height=842)
        p.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
        y = 70.0
        for txt, size in lines:
            p.insert_text((50, y), txt, fontname="Atlas", fontsize=size)
            y += size * 1.5 + 8
        p.insert_text((50, 800), "Документ о качестве. Копия для демонстрации.", fontname="Atlas", fontsize=8, color=(0.4, 0.4, 0.4))
    b = d.tobytes(garbage=3, deflate=True)
    d.close()
    path = QA_DIR / fname
    path.write_bytes(b)
    return path


def make_image_cert(fname: str, title: str, lines: list[str]) -> Path:
    W, H = 1400, 1000
    im = Image.new("RGB", (W, H), (250, 249, 244))
    d = ImageDraw.Draw(im)

    def font(sz, bold=False):
        cands = ([r"C:\Windows\Fonts\arialbd.ttf"] if bold else []) + [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\DejaVuSans.ttf"]
        for c in cands:
            if Path(c).exists():
                try:
                    return ImageFont.truetype(c, sz)
                except Exception:
                    pass
        return ImageFont.load_default()

    d.text((60, 70), title, font=font(64, True), fill=(20, 20, 20))
    y = 200
    for ln in lines:
        d.text((60, y), ln, font=font(56), fill=(25, 25, 25))
        y += 110
    d.text((60, 340), "Изготовитель: ООО «Тест». Партия 5. Срок службы 10 лет.", font=font(34), fill=(60, 60, 60))
    path = QA_DIR / fname
    im.save(path, "JPEG", quality=88)
    return path


def make_certs() -> list[Path]:
    certs = [
        make_cert_pdf("01_Сертификат_кабели.pdf", [[
            ("СЕРТИФИКАТ СООТВЕТСТВИЯ", 20), ("№ СС-RU.АБ12.В.00123", 16), ("Кабельная продукция:", 12),
            ("Кабель КПСнг(А)-FRLS 2х2х0,5", 12), ("Кабель КПСнг(А)-FRLS 1х2х0,75", 12), ("Срок действия: 08.04.2027", 11)],
            [("Приложение к сертификату", 14), ("Перечень кабельной продукции", 11)]]),
        make_cert_pdf("02_Паспорт_извещатель.pdf", [[
            ("ПАСПОРТ", 20), ("№ ПС-2002", 16), ("Извещатель пожарный дымовой", 12), ("ИП 212-64-R3", 12)]]),
        make_cert_pdf("03_Декларация_оповещатель.pdf", [[
            ("ДЕКЛАРАЦИЯ О СООТВЕТСТВИИ", 18), ("№ ЕАЭС N RU Д-RU.РА01.В.12345", 13),
            ("Оповещатель охранно-пожарный", 12), ("Маяк-24-КПМ", 12)]]),
        make_cert_pdf("04_Сертификат_трубы_лотки.pdf", [[
            ("СЕРТИФИКАТ СООТВЕТСТВИЯ", 20), ("№ СС-4404", 16), ("Труба ПВХ гибкая гофрированная 020", 12),
            ("Лоток перфорированный 80х200х3000", 12), ("Лента изоляционная ПВХ", 11)],
            [("Приложение", 14), ("Труба ПВХ гибкая гофрированная 020 - 1 лист", 11)]]),
        make_cert_pdf("05_Сертификат_кирпич.pdf", [[
            ("СЕРТИФИКАТ СООТВЕТСТВИЯ", 20), ("№ СС-0000", 16), ("Кирпич керамический рядовой", 12)]]),
        make_image_cert("06_Паспорт_прокладка.jpg", "ПАСПОРТ № ПС-555", ["Прокладка резиновая ДУ50"]),
    ]
    return certs


def payload_of(paths: list[Path]):
    return [{"name": p.name, "data": base64.b64encode(p.read_bytes()).decode("ascii")} for p in paths]


# ─────────────────────────── проверки API/движка ───────────────────────────

def test_api(estimate: Path, certs: list[Path]):
    # 1) Разбор ведомости: материалы ≠ работы.
    status, reg = api_post("/api/tom3/registry", {"files": payload_of([estimate])})
    check(len(reg["items"]) == 9 and reg["excludedTotal"] == 9, f"реестр: материалов {len(reg['items'])}, работ {reg['excludedTotal']}")
    names = [x["name"] for x in reg["items"]]
    excluded = [x["name"] for x in reg["excluded"]]
    check("Устройство защитного отключения УЗО-2 40А" in names, "«Устройство защитного отключения» ошибочно принято за работу")
    check("Прокладка резиновая ДУ50" in names, "«Прокладка резиновая» ошибочно принято за работу")
    check("Изоляционная лента ПВХ 19 мм х 20 м" in names, "изоляционная лента должна остаться материалом")
    for w in ("Монтаж кабеля", "Прокладка кабеля в гофре", "Устройство основания под лоток", "Пусконаладочные работы",
              "Установка извещателя", "Демонтаж старого шкафа", "Окраска стен", "Изоляция труб", "Обработка древесины"):
        check(any(w in x for x in excluded), f"работа не исключена: {w}")
        check(not any(w in x for x in names), f"работа попала в материалы: {w}")
    row = next(x for x in reg["items"] if x["name"].startswith("Кабель КПСнг(А)-FRLS 2"))
    check(row["unit"] == "м" and abs(row["qty"] - 120) < 1e-6, f"единица/количество: {row}")
    check(reg["stats"]["rows"] == 18 and reg["stats"]["files"] == 1, f"stats: {reg['stats']}")
    check(all(w.get("reason") for w in reg["excluded"]), "у исключённых работ нет причины")
    log("registry_xlsx", items=len(reg["items"]), works=reg["excludedTotal"], rows=reg["stats"]["rows"],
        excluded=[x["name"] for x in reg["excluded"]][:3])

    # 2) CSV-смета: короткий формат, проверяем и его.
    csv_text = "Наименование;Ед. изм.;Кол-во\nКабель ВВГнг 3х1,5;м;100\nМонтаж кабеля ВВГнг;м;100\nЛоток перфорированный 100х50;м;20\n"
    status, reg_csv = api_post("/api/tom3/registry", {"files": [{"name": "смета.csv", "data": base64.b64encode(csv_text.encode("utf-8")).decode()}]})
    check(len(reg_csv["items"]) == 2 and reg_csv["excludedTotal"] == 1, f"CSV: {len(reg_csv['items'])}/{reg_csv['excludedTotal']}")
    log("registry_csv", items=[x["name"] for x in reg_csv["items"]], works=reg_csv["excludedTotal"])

    # 3) Понятные ошибки.
    status, err = api_post("/api/tom3/registry", {"files": []}, expected=(422,))
    check("Загрузите файлы" in err.get("detail", ""), f"нет ошибки без файлов: {err}")
    status, err = api_post("/api/tom3/registry", {"files": [{"name": "note.txt", "data": "aGVsbG8="}]}, expected=(422,))
    check("не поддерживается" in err.get("detail", ""), f"нет ошибки формата: {err}")
    works_only = make_xlsx("Только_работы.xlsx", WORKS[:3])
    status, err = api_post("/api/tom3/registry", {"files": payload_of([works_only])}, expected=(422,))
    check("только работы" in err.get("detail", ""), f"нет ошибки «только работы»: {err}")
    status, err = api_post("/api/tom3/search", {"items": reg["items"], "certificates": []}, expected=(422,))
    check("Загрузите файлы" in err.get("detail", ""), f"нет ошибки поиска без сертификатов: {err}")
    status, err = api_post("/api/tom3/search", {"items": [], "certificates": payload_of(certs[:1])}, expected=(422,))
    check("Реестр материалов пуст" in err.get("detail", ""), f"нет ошибки пустого реестра: {err}")
    status, err = api_post("/api/tom3/search", {"items": reg["items"], "certificates": [{"name": "bad.pdf", "data": base64.b64encode(b"broken").decode()}]}, expected=(422,))
    check("Не удалось открыть PDF" in err.get("detail", ""), f"нет ошибки битого PDF: {err}")
    log("api_errors", checked=6)

    # 4) Поиск сертификатов по реестру.
    cert_payload = payload_of(certs)
    t0 = time.time()
    status, sr = api_post("/api/tom3/search", {"items": reg["items"], "certificates": cert_payload})
    took = round(time.time() - t0, 2)
    st = sr["stats"]
    check(st == {"items": 9, "matched": 8, "unmatched": 1, "certificates": 6, "used": 5, "unused": 1, "certPages": 7}, f"stats поиска: {st}")
    certs_by_name = {c["name"]: c for c in sr["certificates"]}
    check(certs_by_name["01_Сертификат_кабели.pdf"]["kind"] == "Сертификат" and certs_by_name["01_Сертификат_кабели.pdf"]["number"] == "СС-RU.АБ12.В.00123",
          f"кабельный сертификат: {certs_by_name['01_Сертификат_кабели.pdf']}")
    check(certs_by_name["02_Паспорт_извещатель.pdf"]["kind"] == "Паспорт" and certs_by_name["02_Паспорт_извещатель.pdf"]["number"] == "ПС-2002",
          f"паспорт извещателя: {certs_by_name['02_Паспорт_извещатель.pdf']}")
    dec = certs_by_name["03_Декларация_оповещатель.pdf"]
    check(dec["kind"] == "Декларация" and "12345" in dec["number"], f"декларация: {dec}")
    check(certs_by_name["04_Сертификат_трубы_лотки.pdf"]["matchedCount"] == 3, "один сертификат должен закрывать 3 позиции")
    check(certs_by_name["05_Сертификат_кирпич.pdf"]["matchedCount"] == 0, "кирпич не должен попасть в реестр")
    img = certs_by_name["06_Паспорт_прокладка.jpg"]
    check(img["kind"] == "Паспорт" and img["number"] == "ПС-555" and img["matchedCount"] == 1, f"скан-паспорт (OCR): {img}")
    unmatched = [i["name"] for i in sr["items"] if i["certIndex"] is None]
    check(unmatched == ["Устройство защитного отключения УЗО-2 40А"], f"не найдено: {unmatched}")
    check(len(sr["warnings"]) == 2, f"предупреждения поиска: {sr['warnings']}")
    log("search_certificates", seconds=took, stats=st, numbers=[(c["kind"], c["number"], c["matchedCount"]) for c in sr["certificates"]])

    # 5) Сборка тома.
    options = {"object": "Школа на 2000 мест по ул. Острогожская в г. Воронеже", "year": "2026",
               "organization": "ООО «СтройПроект»", "specFiles": 1, "worksExcluded": 9}
    t0 = time.time()
    status, res = api_post("/api/tom3/build", {"items": reg["items"], "certificates": cert_payload, "options": options})
    took = round(time.time() - t0, 2)
    CREATED_BUILDS.append(res["id"])
    check(res["pages"] == 9 and res["registryPages"] == 1, f"страницы: {res['pages']}/{res['registryPages']}")
    check(res["items"] == 9 and res["matched"] == 8 and res["unmatched"] == 1 and res["worksExcluded"] == 9, "счётчики тома")
    check(res["stats"] == {"items": 9, "matched": 8, "unmatched": 1, "certificates": 6, "used": 5, "unused": 1, "certPages": 7}, f"stats тома: {res['stats']}")
    ranges = {c["name"]: (c["start"], c["end"]) for c in res["certificates"]}
    check(ranges["01_Сертификат_кабели.pdf"] == (3, 4) and ranges["02_Паспорт_извещатель.pdf"] == (5, 5)
          and ranges["03_Декларация_оповещатель.pdf"] == (6, 6) and ranges["04_Сертификат_трубы_лотки.pdf"] == (7, 8)
          and ranges["06_Паспорт_прокладка.jpg"] == (9, 9), f"диапазоны документов: {ranges}")
    rmap = {r["no"]: r for r in res["registry"]}
    check(rmap[1]["document"] == "Сертификат № СС-RU.АБ12.В.00123" and rmap[1]["pages"] == "3–4", f"строка 1: {rmap[1]}")
    check(rmap[5]["pages"] == "7–8" and rmap[6]["pages"] == "7–8" and rmap[7]["pages"] == "7–8", "труба/лоток/лента должны ссылаться на 7–8")
    check(rmap[8]["found"] is False and rmap[8]["pages"] == "—" and rmap[8]["document"] == "не найден", f"открытая позиция: {rmap[8]}")
    check(rmap[9]["document"] == "Паспорт № ПС-555" and rmap[9]["pages"] == "9", f"строка 9: {rmap[9]}")
    check(res["unusedCertificates"] == ["05_Сертификат_кирпич.pdf"], f"вне реестра: {res['unusedCertificates']}")
    check(res["quality"]["status"] == "attention" and res["quality"]["score"] == 80, f"качество: {res['quality']}")
    check(any("без документа" in w.lower() for w in res["warnings"]), f"нет предупреждения об открытой позиции: {res['warnings']}")
    log("build", seconds=took, pages=res["pages"], registryPages=res["registryPages"], quality=res["quality"]["score"],
        ranges=list(ranges.values()), unused=res["unusedCertificates"])

    # 6) PDF и ZIP: тексты, нумерация, «ДЕМО», отсутствие работ в реестре.
    pdf_bytes = api_get_bytes(res["pdf"])
    zip_bytes = api_get_bytes(res["zip"])
    d = fitz.open(stream=pdf_bytes, filetype="pdf")
    check(d.page_count == 9, f"в PDF {d.page_count} стр.")
    title = flat(d[0].get_text())
    for needle in ("ТОМ 3", "СЕРТИФИКАТЫ И ПАСПОРТА", "ДЕМО", "Школа на 2000 мест", "ООО «СтройПроект»",
                   "МАТЕРИАЛОВ В РЕЕСТРЕ", "ДОКУМЕНТОВ О КАЧЕСТВЕ", "РАБОТ ИСКЛЮЧЕНО", "СОСТАВ ТОМА", "9 стр."):
        check(needle in title, f"на титуле нет «{needle}»: {title[:260]!r}")
    reg_text = flat(d[1].get_text())
    for needle in ("РЕЕСТР ДОКУМЕНТОВ О КАЧЕСТВЕ", "Наименование материала", "Кабель КПСнг(А)-FRLS 2х2х0,5",
                   "Сертификат № СС-RU.АБ12.В.00123", "3–4", "Паспорт № ПС-555", "не найден", "Устройство защитного отключения УЗО-2 40А",
                   "Изоляционная лента ПВХ 19 мм х 20 м"):
        check(needle in reg_text, f"в реестре нет «{needle}»: {reg_text[:400]!r}")
    for bad in ("Монтаж кабеля", "Прокладка кабеля в гофре", "Устройство основания под лоток", "Пусконаладочные работы",
                "Окраска стен", "Изоляция труб", "Обработка древесины", "Демонтаж старого шкафа"):
        check(bad not in reg_text, f"работа попала в реестр тома: {bad}")
    for i, page in enumerate(d):
        t = norm(page.get_text())
        check("ДЕМО" in t, f"стр. {i + 1}: нет маркировки ДЕМО")
        check(str(i + 1) in t, f"стр. {i + 1}: нет номера страницы")
        check("ДЕМО-СБОРКА" in t, f"стр. {i + 1}: нет колонтитула")
    # Страницы документов: текст сертификатов и скан-изображение.
    check("СС-RU.АБ12.В.00123" in norm(d[2].get_text()), "на стр. 3 нет текста сертификата кабелей")
    check("ПС-2002" in norm(d[4].get_text()), "на стр. 5 нет паспорта извещателя")
    check("12345" in norm(d[5].get_text()), "на стр. 6 нет номера декларации")
    check("СС-4404" in norm(d[6].get_text()), "на стр. 7 нет сертификата трубы/лотка")
    check(len(d[8].get_images(full=True)) >= 1, "стр. 9 должна быть сканом паспорта (изображением)")
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = z.namelist()
        check(len(names) == 7 and names[0] == "00_Титульный_лист.pdf" and names[1] == "01_Реестр_документов_о_качестве.pdf", f"ZIP: {names}")
        check(any("06_06_Паспорт_прокладка" in n for n in names), f"в ZIP нет скана паспорта: {names}")
        check(not any("кирпич" in n for n in names), "документ вне реестра попал в ZIP")
        check(z.testzip() is None, "ZIP повреждён")
    log("pdf_zip", pdf_bytes=len(pdf_bytes), zip_bytes=len(zip_bytes), zip_entries=len(names))

    # 7) Полное совпадение: все материалы закрыты → качество 100%.
    full_items = [x for x in reg["items"] if not x["name"].startswith("Устройство защитного отключения")]
    small_certs = payload_of([p for p in certs if p.name in ("01_Сертификат_кабели.pdf", "02_Паспорт_извещатель.pdf",
                                                        "03_Декларация_оповещатель.pdf", "04_Сертификат_трубы_лотки.pdf", "06_Паспорт_прокладка.jpg")])
    status, res_ok = api_post("/api/tom3/build", {"items": full_items, "certificates": small_certs, "options": {**options, "worksExcluded": 9}})
    CREATED_BUILDS.append(res_ok["id"])
    check(res_ok["matched"] == res_ok["items"] == 8 and res_ok["unmatched"] == 0, f"полное совпадение: {res_ok['matched']}/{res_ok['items']}")
    check(res_ok["quality"]["status"] == "ok" and res_ok["quality"]["score"] == 100, f"качество полного совпадения: {res_ok['quality']}")
    log("build_all_matched", pages=res_ok["pages"], quality=res_ok["quality"]["score"])

    # 8) Визуальные материалы для отчёта.
    for idx, fname in ((0, "tom3-volume-title.png"), (1, "tom3-volume-registry.png"), (2, "tom3-volume-certificate.png")):
        d[idx].get_pixmap(matrix=fitz.Matrix(1.5, 1.5)).save(str(SHOTS / fname))
    d.close()
    return res


# ─────────────────────────── UI-проверка ───────────────────────────

def test_ui(estimate: Path, certs: list[Path]):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)

        # Навигация: главная → ТОМ 3.
        page.goto(BASE + "/", wait_until="networkidle"); page.wait_for_timeout(500)
        page.locator(".cmd-card--certificates").click(); page.wait_for_url("**/tom3")
        page.wait_for_selector(".tom3-page", timeout=20000)
        check(page.locator(".tom3-page").count() == 1, "карточка 3 ТОМ на главной не открыла /tom3")
        check("Том 3" in page.title(), f"title: {page.title()}")
        page.goto(BASE + "/projects/school", wait_until="networkidle"); page.wait_for_timeout(300)
        page.locator(".volume-tile--certificates .vt-actions a").first.click(); page.wait_for_url("**/tom3")
        page.wait_for_selector(".tom3-page", timeout=20000)
        log("ui_nav", url=page.url, title=page.title())

        # Пустая страница.
        page.goto(BASE + "/tom3", wait_until="networkidle"); page.wait_for_timeout(500)
        info = page.evaluate("""() => {
          const de = document.documentElement;
          const cards = [...document.querySelectorAll('.tom3-card')].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; });
          const btn = [...document.querySelectorAll('.tom1-drop-btn')].map(b => b.innerText.replace(/\\n/g, ' | '));
          return { cards: cards.length, cardsBox: cards, overflow: de.scrollWidth - innerWidth,
                   drop: btn, bar: document.querySelector('.tom3-bar .btn')?.innerText || '', barDisabled: document.querySelector('.tom3-bar .btn')?.disabled,
                   registry: document.querySelectorAll('.tom3-registry').length };
        }""")
        check(info["cards"] == 4 and info["overflow"] == 0 and info["registry"] == 0 and info["barDisabled"], f"пустая страница: {info}")
        check(any("Загрузить ведомость, смету или спецификацию" in b for b in info["drop"]), f"нет кнопки загрузки ведомости: {info['drop']}")
        log("ui_empty", cards=info["cards"], buttons=[b.split(" | ")[0] for b in info["drop"]])

        # Ведомость → реестр.
        page.set_input_files('input[aria-label="Загрузить ведомость, смету или спецификацию"]', str(estimate))
        page.wait_for_selector(".tom3-registry", timeout=120000); page.wait_for_timeout(900)
        reg = page.evaluate("""() => {
          const r = document.querySelector('.tom3-registry');
          const rows = [...r.querySelectorAll('.tom3-table tbody tr')].map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.trim()));
          return { rows: rows.length, names: rows.map(x => x[1]), stats: [...r.querySelectorAll('.tom3-stats b')].map(e => e.innerText),
                   excludedSummary: r.querySelector('.tom3-excluded summary')?.innerText || '',
                   excluded: [...r.querySelectorAll('.tom3-excluded li')].map(li => li.textContent.replace(/\\s+/g, ' ').trim()),
                   barStatus: document.querySelector('.tom3-bar .tom1-ai-status small')?.innerText || '',
                   barBtn: document.querySelector('.tom3-bar .btn')?.innerText || '', overflow: document.documentElement.scrollWidth - innerWidth,
                   tableScroll: r.querySelector('.tom3-table-wrap').scrollWidth - r.querySelector('.tom3-table-wrap').clientWidth };
        }""")
        check(reg["rows"] == 9 and reg["stats"][:2] == ["9", "9"], f"UI-реестр: {reg['rows']} / {reg['stats']}")
        check(reg["overflow"] == 0, f"переполнение после реестра: {reg['overflow']}")
        check(any("Устройство защитного отключения" in n for n in reg["names"]), "UI: «Устройство защитного отключения» не в реестре")
        check(not any("Монтаж кабеля" in n for n in reg["names"]), "UI: работа попала в реестр")
        check("9" in reg["excludedSummary"] and any("Монтаж кабеля" in x for x in reg["excluded"]), "UI: нет списка исключённых работ")
        check(any("Устройство основания под лоток" in x for x in reg["excluded"]), "UI: «Устройство основания» должно быть исключено")
        check(not any("Устройство защитного отключения" in x for x in reg["excluded"]), "UI: «Устройство защитного отключения» ошибочно исключено")
        page.locator(".tom3-excluded summary").click(); page.wait_for_timeout(250)
        page.evaluate("document.querySelector('.tom3-registry').scrollIntoView({block:'start'})"); page.wait_for_timeout(350)
        page.screenshot(path=str(SHOTS / "tom3-registry-1440.png"), full_page=False)
        log("ui_registry", rows=reg["rows"], stats=reg["stats"], excluded=reg["excludedSummary"], tableScroll=reg["tableScroll"])

        # Отдельное окно поиска.
        page.locator(".tom3-registry-actions .btn", has_text="Поиск сертификатов по реестру").click()
        page.wait_for_selector(".tom3-modal", timeout=8000); page.wait_for_timeout(350)
        modal = page.evaluate("""() => { const m = document.querySelector('.tom3-modal'); const c = m.querySelector('.tom3-modal-card'); const r = c.getBoundingClientRect(); return { title: c.querySelector('h2')?.innerText || '', lead: c.querySelector('.tom3-modal-lead')?.innerText || '', w: Math.round(r.width), h: Math.round(r.height), btn: m.querySelector('.btn')?.innerText || '', inputs: m.querySelectorAll('input[type=file]').length, aria: m.getAttribute('role'), modal: m.getAttribute('aria-modal') }; }""")
        check("Поиск сертификатов" in modal["title"] and "по реестру" in modal["title"], f"заголовок окна: {modal['title']}")
        check("только по загруженным файлам" in modal["lead"] and "в интернет" in modal["lead"], "в окне нет честной пометки про локальный поиск")
        check(modal["aria"] == "dialog" and modal["modal"] == "true" and modal["inputs"] == 1, "окно поиска не является диалогом")
        page.set_input_files('input[aria-label="Добавьте сертификаты и паспорта в окно поиска"]', [str(c) for c in certs])
        page.wait_for_timeout(350)
        chip = page.evaluate("() => ({ files: document.querySelectorAll('.tom3-modal .tom1-file').length, more: document.querySelector('.tom3-modal .tom1-more')?.innerText || '' })")
        check(chip["files"] == 3 and chip["more"] == "+3", f"чипсы сертификатов в окне: {chip}")
        page.screenshot(path=str(SHOTS / "tom3-modal-before-1440.png"), full_page=False)
        page.locator(".tom3-modal .btn", has_text="Найти сертификаты по реестру").click()
        page.wait_for_selector(".tom3-modal-result", timeout=180000); page.wait_for_timeout(600)
        sr = page.evaluate("""() => { const m = document.querySelector('.tom3-modal-result'); return { stats: m.querySelector('.tom3-search-stats')?.innerText.replace(/\\n/g, ' | ') || '',
            found: [...m.querySelectorAll('.tom3-found li')].map(li => li.innerText.replace(/\\n/g, ' | ')),
            warnings: [...m.querySelectorAll('.tom3-warnings li')].map(e => e.innerText), buttons: [...m.querySelectorAll('.btn')].map(b => b.innerText) }; }""")
        check("8 из 9" in sr["stats"] and "5" in sr["stats"] and "1" in sr["stats"], f"статистика поиска в окне: {sr['stats']}")
        check(len(sr["found"]) == 6 and any("вне реестра" in x for x in sr["found"]), "список найденных документов в окне")
        check(any("кирпич" in x for x in sr["warnings"]), "нет предупреждения о документе вне реестра")
        check(any("СОБРАТЬ ТОМ 3" in b.upper() for b in sr["buttons"]), f"в окне нет кнопки сборки тома: {sr['buttons']}")
        page.evaluate("document.querySelector('.tom3-modal-card').scrollTop = 0"); page.wait_for_timeout(250)
        page.screenshot(path=str(SHOTS / "tom3-modal-result-1440.png"), full_page=False)
        log("ui_modal_search", stats=sr["stats"], found=len(sr["found"]), warnings=len(sr["warnings"]))

        # Сборка из окна.
        page.locator(".tom3-modal-result .btn", has_text="Собрать ТОМ 3").click()
        page.wait_for_selector(".tom3-result", timeout=240000); page.wait_for_timeout(900)
        check(page.locator(".tom3-modal").count() == 0, "окно поиска не закрылось после сборки")
        res = page.evaluate("""() => { const r = document.querySelector('.tom3-result');
            const reg = document.querySelector('.tom3-registry');
            return { h2: r.querySelector('h2')?.innerText || '', meta: r.querySelector('.tom1-result-copy p')?.innerText || '',
              links: [...r.querySelectorAll('a[download]')].map(a => a.getAttribute('href')),
              quality: r.querySelector('.tom1-quality')?.innerText.replace(/\\n/g, ' | ') || '',
              regRows: r.querySelectorAll('.tom3-result-registry tbody tr').length, docs: r.querySelectorAll('.tom3-files-summary li').length,
              warnings: [...r.querySelectorAll('.tom1-warnings li')].map(e => e.innerText),
              regStats: [...reg.querySelectorAll('.tom3-stats b')].map(e => e.innerText),
              regNone: reg.querySelectorAll('.tom3-table .tom3-none').length, regDoc: reg.querySelectorAll('.tom3-table .tom3-doc').length,
              tableCells: [...r.querySelectorAll('.tom3-result-registry tbody tr')].map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.trim())) }; }""")
        check("9 стр." in res["h2"] and "материалов: 9" in res["h2"] and "документов: 5" in res["h2"] and "не найдено: 1" in res["h2"], f"UI-результат: {res['h2']}")
        check(len(res["links"]) == 2 and res["links"][0].endswith(".pdf") and res["links"][1].endswith(".zip"), f"ссылки: {res['links']}")
        check("есть замечания" in res["quality"] and "80%" in res["quality"] and "сопоставлено 8 из 9" in res["quality"], f"UI-качество: {res['quality'][:200]}")
        check(res["regRows"] == 9 and res["docs"] == 5, f"UI: строк реестра {res['regRows']}, документов {res['docs']}")
        check(res["regStats"] == ["9", "9", "8/9", "5"] and res["regNone"] == 1 and res["regDoc"] == 8, f"UI-реестр после поиска: {res['regStats']} / {res['regNone']} / {res['regDoc']}")
        row1 = res["tableCells"][0]
        check(row1[4] == "Сертификат № СС-RU.АБ12.В.00123" and row1[5] == "3–4", f"UI-строка 1 реестра: {row1}")
        check(any("кирпич" in w for w in res["warnings"]) or any("вне реестра" in w for w in res["warnings"]), "UI: нет предупреждения о документе вне реестра")
        # Скачивание и проверка.
        pdf_r = page.request.get(BASE + res["links"][0]); zip_r = page.request.get(BASE + res["links"][1])
        check(pdf_r.status == 200 and zip_r.status == 200, f"скачивание: {pdf_r.status}/{zip_r.status}")
        d = fitz.open(stream=pdf_r.body(), filetype="pdf"); check(d.page_count == 9, "скачанный PDF: страницы")
        tt = norm(d[0].get_text())
        check("ТОМ 3" in tt and "СЕРТИФИКАТЫ И ПАСПОРТА" in tt and "ДЕМО" in tt, "скачанный PDF: титул")
        d.close()
        with zipfile.ZipFile(io.BytesIO(zip_r.body())) as z:
            check(len(z.namelist()) == 7, "скачанный ZIP")
        m = re.match(r".*/api/tom3/download/(tom3-\d{8}-\d{6}-[a-f0-9]{5})\.pdf$", res["links"][0])
        if m:
            CREATED_BUILDS.append(m.group(1))
        page.evaluate("document.querySelector('.tom3-result-registry').scrollIntoView({block:'start'})"); page.wait_for_timeout(350)
        page.screenshot(path=str(SHOTS / "tom3-result-1440.png"), full_page=False)
        page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom3-filled-1440.png"), full_page=True)
        log("ui_build", h2=res["h2"], regStats=res["regStats"], links=res["links"])
        check(errors == [], f"ошибки консоли (desktop): {errors[:5]}")
        ctx.close()

        # Мобильная версия.
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        page = ctx.new_page(); errs_m: list[str] = []
        page.on("pageerror", lambda e: errs_m.append(str(e)))
        page.on("console", lambda m: errs_m.append(m.text[:300]) if m.type == "error" else None)
        page.goto(BASE + "/tom3", wait_until="networkidle"); page.wait_for_timeout(500)
        mob = page.evaluate("""() => ({ overflow: document.documentElement.scrollWidth - innerWidth, compact: !!document.querySelector('.tom2-compact'),
            cards: [...document.querySelectorAll('.tom3-card,.tom3-bar')].map(e => Math.round(e.getBoundingClientRect().width)), h: document.documentElement.scrollHeight })""")
        check(mob["overflow"] == 0 and mob["compact"] and max(mob["cards"]) <= 390, f"мобильная раскладка: {mob}")
        page.set_input_files('input[aria-label="Загрузить ведомость, смету или спецификацию"]', str(estimate))
        page.wait_for_selector(".tom3-registry", timeout=120000); page.wait_for_timeout(800)
        mob2 = page.evaluate("""() => ({ overflow: document.documentElement.scrollWidth - innerWidth, rows: document.querySelectorAll('.tom3-registry .tom3-table tbody tr').length,
            tableWrap: Math.round(document.querySelector('.tom3-table-wrap').getBoundingClientRect().width), panel: Math.round(document.querySelector('.tom3-registry').getBoundingClientRect().width),
            cardOverflow: [...document.querySelectorAll('.tom3-card')].map(e => e.scrollHeight - e.clientHeight) })""")
        check(mob2["overflow"] == 0 and mob2["rows"] == 9 and mob2["panel"] <= 390 and all(v <= 1 for v in mob2["cardOverflow"]), f"мобильный реестр: {mob2}")
        page.evaluate("document.querySelector('.tom3-registry').scrollIntoView({block:'start'})"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom3-registry-390.png"), full_page=False)
        page.locator(".tom3-registry-actions .btn", has_text="Поиск сертификатов по реестру").click()
        page.wait_for_selector(".tom3-modal", timeout=8000); page.wait_for_timeout(300)
        mm = page.evaluate("""() => { const c = document.querySelector('.tom3-modal-card'); const r = c.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), overflow: c.scrollWidth - c.clientWidth, cols: getComputedStyle(document.querySelector('.tom3-modal-grid')).gridTemplateColumns.split(' ').length, vw: innerWidth, vh: innerHeight }; }""")
        check(mm["w"] == 390 and mm["h"] == 844 and mm["cols"] == 1 and mm["overflow"] == 0, f"мобильное окно поиска: {mm}")
        page.set_input_files('input[aria-label="Добавьте сертификаты и паспорта в окно поиска"]', [str(c) for c in certs])
        page.wait_for_timeout(300)
        page.locator(".tom3-modal .btn", has_text="Найти сертификаты по реестру").click()
        page.wait_for_selector(".tom3-modal-result", timeout=180000); page.wait_for_timeout(500)
        page.screenshot(path=str(SHOTS / "tom3-modal-result-390.png"), full_page=False)
        page.locator(".tom3-modal-result .btn", has_text="Собрать ТОМ 3").click()
        page.wait_for_selector(".tom3-result", timeout=240000); page.wait_for_timeout(800)
        mres = page.evaluate("""() => ({ h2: document.querySelector('.tom3-result h2')?.innerText || '', overflow: document.documentElement.scrollWidth - innerWidth,
            tableScroll: document.querySelector('.tom3-result-registry .tom3-table-wrap').scrollWidth - document.querySelector('.tom3-result-registry .tom3-table-wrap').clientWidth,
            mobileModal: document.querySelectorAll('.tom3-modal').length })""")
        check("9 стр." in mres["h2"] and mres["overflow"] == 0 and mres["mobileModal"] == 0, f"мобильный результат: {mres}")
        rr = page.request.get(BASE + page.locator(".tom3-result a[download]").first.get_attribute("href")); check(rr.status == 200, "мобильное скачивание")
        mid = re.match(r".*/api/tom3/download/(tom3-\d{8}-\d{6}-[a-f0-9]{5})\.pdf$", page.locator(".tom3-result a[download]").first.get_attribute("href"))
        if mid:
            CREATED_BUILDS.append(mid.group(1))
        page.evaluate("document.querySelector('.tom3-result').scrollIntoView({block:'start'})"); page.wait_for_timeout(350)
        page.screenshot(path=str(SHOTS / "tom3-result-390.png"), full_page=False)
        page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom3-filled-390.png"), full_page=True)
        check(errs_m == [], f"ошибки консоли (mobile): {errs_m[:5]}")
        log("ui_mobile", overflow=mob["overflow"], rows=mob2["rows"], modal=mm, result=mres["h2"])
        ctx.close()

        # Планшет 1024 и узкий 360 — переполнение.
        ctx = browser.new_context(viewport={"width": 1024, "height": 800})
        page = ctx.new_page(); page.goto(BASE + "/tom3", wait_until="networkidle"); page.wait_for_timeout(400)
        tab = page.evaluate("() => ({ overflow: document.documentElement.scrollWidth - innerWidth, compact: !!document.querySelector('.tom2-compact'), barW: Math.round(document.querySelector('.tom3-bar')?.getBoundingClientRect().width || 0) })")
        check(tab["overflow"] == 0 and tab["compact"] and tab["barW"] <= 1024, f"планшет 1024: {tab}")
        ctx.close()
        ctx = browser.new_context(viewport={"width": 360, "height": 780})
        page = ctx.new_page(); page.goto(BASE + "/tom3", wait_until="networkidle"); page.wait_for_timeout(400)
        narrow = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
        check(narrow == 0, f"360 px: переполнение {narrow}")
        ctx.close()
        browser.close()
        log("ui_tablet_360", tablet=tab, narrow360=narrow)


def main():
    if QA_DIR.exists():
        shutil.rmtree(QA_DIR)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(BASE + "/api/health", timeout=10) as r:
        check(r.status == 200, "сервер недоступен")
    estimate = make_estimate()
    certs = make_certs()
    log("fixtures", estimate=estimate.name, certs=[c.name for c in certs])
    result = test_api(estimate, certs)
    test_ui(estimate, certs)

    REPORT["summary"] = {"pages": result["pages"], "items": result["items"], "matched": result["matched"],
                         "unmatched": result["unmatched"], "quality": result["quality"]["score"]}
    (ROOT / "docs" / "qa-tom3.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")

    for bid in set(CREATED_BUILDS):
        for ext in ("pdf", "zip"):
            (ROOT / "runtime" / "tom3-builds" / f"{bid}.{ext}").unlink(missing_ok=True)
    if not KEEP:
        shutil.rmtree(QA_DIR, ignore_errors=True)
    print("\nTOM3_QA_OK")


if __name__ == "__main__":
    main()
