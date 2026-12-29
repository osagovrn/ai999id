# -*- coding: utf-8 -*-
"""Собрать демонстрационный школьный комплект для сайта AI-ИД.

Источник: папка «Школа 2026 1 квартал» (23 PDF рабочей документации, 473 стр.).
Том 2 — реальная рабочая документация; Том 1 и Том 3 — явно помеченные
демонстрационные разделы (опись/реестр), не официальная ИД.

Запуск: python scripts/build_school_demo.py
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import fitz

BASE = Path(__file__).resolve().parent.parent
SRC = Path(r"C:\Users\2020y\Desktop\Новая папка (3)\ШКОЛА 2026 1 квартал\ШКОЛА 2026 1 квартал")
OUT = BASE / "data" / "school"
OUT.mkdir(parents=True, exist_ok=True)
FONT = BASE / "public" / "fonts" / "cambria-regular.ttf"
F = fitz.Font(fontfile=str(FONT))

# цвета (0..1)
DARK = (0.075, 0.070, 0.055)
GOLD = (0.82, 0.65, 0.38)
GOLD_HI = (0.96, 0.85, 0.63)
CREAM = (0.95, 0.92, 0.86)
PAPER = (0.975, 0.955, 0.915)
INK = (0.14, 0.13, 0.11)
MUTED = (0.42, 0.38, 0.31)
LINE = (0.76, 0.68, 0.53)

PROJECT_TITLE = "Школа на 2000 мест по ул. Острогожская в г. Воронеже"
PROJECT_SUB = "включая ПИР · заказчик: АО «Специализированный застройщик „ДСК“» · проектировщик: ООО «Жилпроект»"
SOURCE_TOTAL = 473

# файл, обозначение, наименование комплекта, блок, система
SETS = [
    ("1022-1-АВК.А.pdf", "1022-1-АВК", "Автоматизация систем водоснабжения и водоотведения", "А", "АВК"),
    ("1022-1-АОВ1Б.pdf", "1022-1-АОВ1", "Автоматизация систем отопления и вентиляции", "Б", "АОВ"),
    ("1022-1-АОВ2А.pdf", "1022-1-АОВ2", "Автоматизация систем отопления и вентиляции", "А", "АОВ"),
    ("1022-1-АОВ3В.pdf", "1022-1-АОВ3", "Автоматизация систем отопления и вентиляции", "В", "АОВ"),
    ("1022-1-АПС1Б.pdf", "1022-1-АПС1", "Автоматическая пожарная сигнализация. Автоматизация систем противодымной вентиляции", "Б", "АПС"),
    ("1022-1-АПС2А.pdf", "1022-1-АПС2", "Автоматическая пожарная сигнализация. Автоматизация систем противодымной вентиляции", "А", "АПС"),
    ("1022-1-АПС3В.pdf", "1022-1-АПС3", "Автоматическая пожарная сигнализация. Автоматизация систем противодымной вентиляции", "В", "АПС"),
    ("1022-1-ОС1.Б.pdf", "1022-1-ОС1", "Система охранно-тревожной сигнализации. Система контроля и управления доступом", "Б", "ОС"),
    ("1022-1-ОС2.А.pdf", "1022-1-ОС2", "Система охранно-тревожной сигнализации. Система контроля и управления доступом", "А", "ОС"),
    ("1022-1-ОС3.В.pdf", "1022-1-ОС3", "Система охранно-тревожной сигнализации. Система контроля и управления доступом", "В", "ОС"),
    ("1022-1-СО1Б.pdf", "1022-1-СО1", "Система оповещения и управления эвакуацией людей при пожаре", "Б", "СО"),
    ("1022-1-СО2А.pdf", "1022-1-СО2", "Система оповещения и управления эвакуацией людей при пожаре", "А", "СО"),
    ("1022-1-СО3В.pdf", "1022-1-СО3", "Система оповещения и управления эвакуацией людей при пожаре", "В", "СО"),
    ("1022-1-СОТ1Б.pdf", "1022-1-СОТ1", "Система охранная телевизионная", "Б", "СОТ"),
    ("1022-1-СОТ2А.pdf", "1022-1-СОТ2", "Система охранная телевизионная", "А", "СОТ"),
    ("1022-1-СОТ3В.pdf", "1022-1-СОТ3", "Система охранная телевизионная", "В", "СОТ"),
    ("1022-1-СС1Б.pdf", "1022-1-СС1", "Системы связи. Локально-вычислительная сеть", "Б", "СС"),
    ("1022-1-СС2А.pdf", "1022-1-СС2", "Системы связи. Локально-вычислительная сеть", "А", "СС"),
    ("1022-1-СС3В.pdf", "1022-1-СС3", "Системы связи. Локально-вычислительная сеть", "В", "СС"),
    ("1022-2-АПС.pdf", "1022-2-АПС", "Автоматическая пожарная сигнализация. Оповещение о пожаре (КПП)", "КПП", "АПС"),
    ("1022-2-ОС.pdf", "1022-2-ОС", "Система охранно-тревожной сигнализации. Система контроля и управления доступом (КПП)", "КПП", "ОС"),
    ("1022-2-СС.pdf", "1022-2-СС", "Системы связи. Система охранная телевизионная (КПП)", "КПП", "СС"),
    ("1022-НСС.pdf", "1022-НСС", "Наружные сети связи", "НСС", "НСС"),
]


def add_font(page):
    page.insert_font(fontname="Atlas", fontfile=str(FONT))


def ctext(page, cx, y, s, size=11, color=INK):
    page.insert_text((cx - F.text_length(s, fontsize=size) / 2, y), s, fontname="Atlas", fontsize=size, color=color)


def ltext(page, x, y, s, size=11, color=INK):
    page.insert_text((x, y), s, fontname="Atlas", fontsize=size, color=color)


def para(page, x, y, w, h, s, size=10.5, color=INK, line=1.45, align=fitz.TEXT_ALIGN_LEFT):
    rc = page.insert_textbox(fitz.Rect(x, y, x + w, y + h), s, fontname="Atlas", fontsize=size, color=color,
                             lineheight=line, align=align)
    if rc < 0:
        raise RuntimeError(f"textbox overflow: {s[:60]!r} rc={rc}")


def dark_page(doc, top, title, subtitle, lines, bottom_note):
    page = doc.new_page(width=842, height=595)
    add_font(page)
    page.draw_rect(page.rect, fill=DARK, color=None)
    page.draw_rect(fitz.Rect(26, 26, 816, 569), color=GOLD, width=0.8)
    page.draw_rect(fitz.Rect(33, 33, 809, 562), color=(0.30, 0.25, 0.16), width=0.4)
    ctext(page, 421, 74, "AI-ИД  ·  ДЕМОНСТРАЦИОННЫЙ ПРИМЕР", 9, GOLD)
    page.draw_line((320, 88), (522, 88), color=(0.43, 0.35, 0.22), width=0.7)
    ctext(page, 421, 168, "Школа на 2000 мест", 30, CREAM)
    ctext(page, 421, 204, "по ул. Острогожская, г. Воронеж", 16, GOLD_HI)
    page.draw_line((250, 236), (592, 236), color=(0.42, 0.34, 0.20), width=0.6)
    ctext(page, 421, 300, title, 30, GOLD_HI)
    ctext(page, 421, 334, subtitle, 13, CREAM)
    y = 382
    for s in lines:
        ctext(page, 421, y, s, 10.5, (0.82, 0.78, 0.69))
        y += 20
    ctext(page, 421, 522, bottom_note, 8.5, GOLD)
    return page


def light_base(doc, heading, sub=None):
    page = doc.new_page(width=842, height=595)
    add_font(page)
    page.draw_rect(page.rect, fill=PAPER, color=None)
    ltext(page, 48, 36, "AI-ИД  ·  ДЕМОНСТРАЦИОННЫЙ ПРИМЕР", 8.5, (0.55, 0.42, 0.22))
    page.draw_line((48, 48), (794, 48), color=LINE, width=0.6)
    ltext(page, 48, 86, heading, 18, INK)
    if sub:
        ltext(page, 48, 106, sub, 9.5, MUTED)
    page.draw_line((48, 552), (794, 552), color=LINE, width=0.5)
    ltext(page, 48, 568, "Демонстрационный пример. Не является официальной исполнительной документацией.", 7.6, MUTED)
    ltext(page, 738, 568, f"стр. {doc.page_count}", 7.6, MUTED)
    return page


def register_page(doc, rows, part, total_parts, start_no):
    page = light_base(doc, "Ведомость комплектов рабочей документации",
                      f"Демонстрационная опись · часть {part} из {total_parts} · источник: 23 PDF, 473 стр.")
    cols = [48, 78, 208, 670, 726, 794]
    head_y = 128
    page.draw_rect(fitz.Rect(cols[0], head_y, cols[-1], head_y + 17), color=None, fill=(0.90, 0.85, 0.75))
    heads = ["№", "Обозначение", "Наименование комплекта", "Блок", "Стр."]
    for i, h in enumerate(heads):
        ltext(page, cols[i] + 4, head_y + 12, h, 8.4, INK)
    y = head_y + 17
    rh = 26.4
    for i, (no, code, name, block, pages) in enumerate(rows):
        if i % 2 == 0:
            page.draw_rect(fitz.Rect(cols[0], y, cols[-1], y + rh), color=None, fill=(0.955, 0.935, 0.895))
        for x in cols:
            page.draw_line((x, y), (x, y + rh), color=LINE, width=0.35)
        page.draw_line((cols[0], y), (cols[-1], y), color=LINE, width=0.35)
        ltext(page, cols[0] + 7, y + 17, str(no), 8.6, MUTED)
        ltext(page, cols[1] + 4, y + 17, code, 8.5, INK)
        rc = page.insert_textbox(fitz.Rect(cols[2] + 4, y + 5, cols[3] - 4, y + rh - 3), name, fontname="Atlas", fontsize=8.1, color=INK, lineheight=1.15)
        if rc < 0:
            raise RuntimeError(f"register row overflow: {code} {name!r} rc={rc}")
        ltext(page, cols[3] + 9, y + 17, block, 8.5, INK)
        ltext(page, cols[4] + 8, y + 17, str(pages), 8.5, INK)
        y += rh
    page.draw_rect(fitz.Rect(cols[0], head_y, cols[-1], y), color=LINE, width=0.5)
    return page


def build_certs_demo():
    doc = fitz.open()
    dark_page(doc, "Том 1", "ТОМ 3. СЕРТИФИКАТЫ И ПАСПОРТА", "Демонстрационный раздел · документы о качестве не приложены",
              ["В исходной папке рабочей документации сертификаты и паспорта отсутствуют.",
               "Раздел показывает структуру будущего реестра и честно фиксирует открытую позицию.",
               "Для официальной исполнительной документации потребуются документы поставщиков."],
              "ДЕМОНСТРАЦИОННЫЙ ПРИМЕР  ·  НЕ ЯВЛЯЕТСЯ ОФИЦИАЛЬНОЙ ИСПОЛНИТЕЛЬНОЙ ДОКУМЕНТАЦИЕЙ")
    page = light_base(doc, "Том 3. Реестр сертификатов (демонстрационный раздел)",
                      "Заполнение раздела отложено: в исходных материалах нет сертификатов и паспортов")
    para(page, 48, 132, 746, 100,
         "В демонстрационном примере том 3 содержит только настоящую пояснительную страницу и обложку. "
         "Сертификаты соответствия, декларации, паспорта изделий и отказные письма в него не включены: "
         "их нет в переданной рабочей документации. При подготовке официальной исполнительной документации "
         "раздел заполняется по ведомости материалов и оборудования с приложением подлинных документов поставщиков.", 10.5, INK)
    # маленькая пустая таблица реестра
    cols = [48, 78, 300, 600, 680, 794]
    y = 270
    page.draw_rect(fitz.Rect(cols[0], y, cols[-1], y + 20), color=None, fill=(0.90, 0.85, 0.75))
    for x in cols:
        page.draw_line((x, y), (x, y + 20), color=LINE, width=0.4)
    for x1, x2 in zip(cols, cols[1:]):
        pass
    page.draw_line((cols[0], y), (cols[-1], y), color=LINE, width=0.5)
    page.draw_line((cols[0], y + 20), (cols[-1], y + 20), color=LINE, width=0.5)
    for i, h in enumerate(["№", "Позиция ведомости / обозначение", "Документ", "Статус", "Стр."]):
        ltext(page, cols[i] + 5, y + 14, h, 8.2, INK)
    para(page, 48, 315, 746, 70,
         "Реестр не заполнен. Позиции, по которым документы не представлены, должны оставаться открытыми до получения "
         "оригиналов или согласованных аналогов.", 9.2, MUTED)
    out = OUT / "school-tom3-certificates-demo.pdf"
    doc.set_metadata({"title": "AI-ИД · Школа — Том 3 (демо-реестр)", "author": "AI-ИД", "subject": "Демонстрационный пример"})
    doc.set_toc([
        [1, "Том 3. Сертификаты и паспорта (демо)", 1],
        [2, "Реестр сертификатов — не заполнен", 2],
    ])
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out


def build_schemes():
    # обложка тома 2 + 23 исходных PDF
    cover = fitz.open()
    dark_page(cover, "Том 2", "ТОМ 2. СХЕМЫ И РАБОЧАЯ ДОКУМЕНТАЦИЯ", "23 комплекта · 473 страницы · рабочая документация 2025 года",
              ["АПС · АОВ · АВК · ОС · СО · СОТ · СС · НСС",
               "Блоки А, Б, В, КПП; наружные сети связи",
               "Исходные документы включены без изменений; штампы ИД не добавлялись"],
              "ДЕМОНСТРАЦИОННЫЙ ПРИМЕР  ·  НЕ ЯВЛЯЕТСЯ ОФИЦИАЛЬНОЙ ИСПОЛНИТЕЛЬНОЙ ДОКУМЕНТАЦИЕЙ")
    merged = fitz.open()
    merged.insert_pdf(cover)
    cover.close()
    for file, code, name, block, system in SETS:
        src = SRC / file
        with fitz.open(src) as d:
            merged.insert_pdf(d)
    out = OUT / "school-tom2-schemes.pdf"
    merged.set_metadata({"title": "AI-ИД · Школа — Том 2. Рабочая документация (демо-пример)", "author": "AI-ИД",
                         "subject": "Демонстрационный пример: исходная рабочая документация"})
    toc = [[1, "Том 2. Схемы и рабочая документация", 1]]
    start = 2
    for file, code, name, block, system in SETS:
        toc.append([2, f"{code} · {name} · блок {block} · {system}", start])
        with fitz.open(SRC / file) as d:
            start += d.page_count
    merged.set_toc(toc)
    merged.save(out, garbage=3, deflate=True)
    merged.close()
    return out


def build_acts(schemes_pages, cert_pages):
    doc = fitz.open()
    dark_page(doc, "Том 1", "ТОМ 1. АКТЫ И ВЕДОМОСТИ", "Демонстрационный том · опись комплектов",
              ["Опись 23 комплектов рабочей документации школы",
               "Пояснительная записка и границы демонстрационного примера",
               "Официальные акты, подписи и согласования не включены"],
              "ДЕМОНСТРАЦИОННЫЙ ПРИМЕР  ·  НЕ ЯВЛЯЕТСЯ ОФИЦИАЛЬНОЙ ИСПОЛНИТЕЛЬНОЙ ДОКУМЕНТАЦИЕЙ")
    page = light_base(doc, "Пояснительная записка", "Демонстрационный пример для сайта AI-ИД · декабрь 2026")
    para(page, 48, 130, 746, 80,
         "Том 1 сформирован как демонстрационная опись. Он показывает, как в комплекте учитываются исходные документы, "
         "но не заменяет акты освидетельствования работ, исполнительные схемы с подписями и сертификаты.", 10.5, INK)
    para(page, 48, 198, 746, 85,
         "Источник — рабочая документация ООО «Жилпроект» (шифр 1022, 2025 год): 23 комплекта, 473 страницы. "
         "В их числе автоматизация водоснабжения и отопления, пожарная сигнализация, охранная сигнализация и СКУД, "
         "оповещение, охранное телевидение, сети связи и наружные сети связи. Распределение по блокам: А, Б, В, КПП и НСС.", 10.5, INK)
    para(page, 48, 280, 746, 65,
         "Том 2 содержит рабочую документацию в исходном виде. Том 3 — демонстрационный реестр без сертификатов. "
         "В томе 1 нет подписанных актов: все данные носят учётный характер.", 10.5, INK)
    # паспорт демо-комплекта
    y = 366
    rows = [
        ("Том 1. Акты и ведомости (демо)", "5 стр."),
        ("Том 2. Схемы и рабочая документация", f"{schemes_pages} стр."),
        ("Том 3. Сертификаты и паспорта (демо)", f"{cert_pages} стр."),
        ("Исходные комплекты", "23 PDF · 473 стр. · 2025"),
    ]
    for i, (k, val) in enumerate(rows):
        if i == 0:
            page.draw_rect(fitz.Rect(48, y - 12, 794, y + 4), color=None, fill=(0.90, 0.85, 0.75))
        ltext(page, 58, y, k, 9.5, INK)
        ltext(page, 650, y, val, 9.5, INK)
        page.draw_line((48, y + 9), (794, y + 9), color=LINE, width=0.4)
        y += 25
    para(page, 48, 500, 746, 40,
         "Документ не является официальной исполнительной документацией и не предназначен для передачи в надзорные органы.", 8.7, MUTED)
    # ведомость комплектов: 15 + 8
    rows = []
    for no, (file, code, name, block, system) in enumerate(SETS, 1):
        with fitz.open(SRC / file) as d:
            n = d.page_count
        rows.append((no, code, name, block, n))
    register_page(doc, rows[:15], 1, 2, 1)
    register_page(doc, rows[15:], 2, 2, 16)
    page = light_base(doc, "Итоги демонстрационной описи", "Контрольные суммы по 23 комплектам")
    para(page, 48, 130, 746, 70,
         "Ведомость покрывает все 23 комплекта рабочей документации. Сумма страниц по комплектам — 473. "
         "Это исходный объём; страницы обложек и пояснительных разделов демонстрационного комплекта не входят в 473.", 10.5, INK)
    y = 226
    for i, (k, val) in enumerate([("Комплектов в описи", "23"), ("Блоки и части", "А, Б, В, КПП, НСС"), ("Систем", "8"), ("Страниц исходных документов", "473")]):
        ltext(page, 58, y, k, 10, MUTED)
        ltext(page, 650, y, val, 10, INK)
        page.draw_line((48, y + 9), (794, y + 9), color=LINE, width=0.4)
        y += 27
    para(page, 48, 390, 746, 65,
         "Границы примера: официальные акты, исполнительные штампы, подписи ответственных лиц, сертификаты и паспорта "
         "в комплект не включены. Для реальной ИД эти документы должны быть оформлены и подписаны участниками строительства.", 10.5, INK)
    out = OUT / "school-tom1-acts-demo.pdf"
    doc.set_metadata({"title": "AI-ИД · Школа — Том 1. Опись (демо-пример)", "author": "AI-ИД", "subject": "Демонстрационный пример"})
    doc.set_toc([
        [1, "Том 1. Акты и ведомости (демо-опись)", 1],
        [2, "Пояснительная записка", 2],
        [2, "Опись комплектов — часть 1", 3],
        [2, "Опись комплектов — часть 2", 4],
        [2, "Итоги демонстрационной описи", 5],
    ])
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out


def insert_pdf(doc, path):
    with fitz.open(path) as d:
        doc.insert_pdf(d)


def main():
    if not SRC.is_dir():
        raise SystemExit(f"Source folder not found: {SRC}")
    missing = [f for f, *_ in SETS if not (SRC / f).exists()]
    if missing:
        raise SystemExit("Missing source PDFs: " + ", ".join(missing))
    source_pages = {}
    for file, *_ in SETS:
        with fitz.open(SRC / file) as d:
            source_pages[file] = d.page_count
    if sum(source_pages.values()) != SOURCE_TOTAL:
        raise SystemExit(f"Source page total changed: {sum(source_pages.values())} != {SOURCE_TOTAL}")
    print("Building certificates demo...")
    cert_path = build_certs_demo()
    print("Building schemes volume...")
    schemes_path = build_schemes()
    with fitz.open(cert_path) as d:
        cert_pages = d.page_count
    with fitz.open(schemes_path) as d:
        schemes_pages = d.page_count
    print("Building acts demo...")
    acts_path = build_acts(schemes_pages, cert_pages)
    with fitz.open(acts_path) as d:
        acts_pages = d.page_count
    print("Building combined...")
    full = fitz.open()
    for p in [acts_path, schemes_path, cert_path]:
        insert_pdf(full, p)
    toc = []
    for path, offset in [(acts_path, 0), (schemes_path, acts_pages), (cert_path, acts_pages + schemes_pages)]:
        with fitz.open(path) as d:
            for level, title, page in d.get_toc():
                toc.append([level, title, page + offset])
    full.set_toc(toc)
    full.set_page_labels([{"startpage": 0, "style": "D", "firstpagenum": 1}])
    combined_path = OUT / "school-id-full.pdf"
    full.set_metadata({"title": "AI-ИД · Школа — демонстрационный комплект, Тома 1–3", "author": "AI-ИД",
                       "subject": "Демонстрационный пример; не официальная исполнительная документация"})
    full.save(combined_path, garbage=3, deflate=True)
    total_pages = full.page_count
    full.close()

    def sha(path):
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    manifest = {
        "generatedAt": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "source": "Школа 2026 1 квартал (23 PDF, 473 стр.)",
        "sourceTotal": SOURCE_TOTAL,
        "project": {
            "title": PROJECT_TITLE,
            "subtitle": PROJECT_SUB,
            "short": "Школа 2026",
            "code": "1022",
            "systemCodes": ["АВК", "АОВ", "АПС", "ОС", "СО", "СОТ", "СС", "НСС"],
            "blocks": ["А", "Б", "В", "КПП", "НСС"],
        },
        "sets": [{"file": f, "code": c, "name": n, "block": b, "system": s, "pages": source_pages[f],
                  "sha256": sha(SRC / f)} for f, c, n, b, s in SETS],
        "volumes": {
            "acts": {"file": acts_path.name, "pages": acts_pages, "sha256": sha(acts_path)},
            "schemes": {"file": schemes_path.name, "pages": schemes_pages, "sha256": sha(schemes_path)},
            "certificates": {"file": cert_path.name, "pages": cert_pages, "sha256": sha(cert_path)},
        },
        "combined": {"file": combined_path.name, "pages": total_pages, "sha256": sha(combined_path), "sizeMB": round(combined_path.stat().st_size / 1048576, 1)},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"actsPages": acts_pages, "schemesPages": schemes_pages, "certPages": cert_pages, "totalPages": total_pages,
                      "sizeMB": manifest["combined"]["sizeMB"], "manifest": str(OUT / "manifest.json")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
