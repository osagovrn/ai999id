# -*- coding: utf-8 -*-
"""Проверка движка актов на большой ведомости (60 позиций): разбивка таблиц,
реестр, номера страниц, водяные знаки, ZIP. Данные папки 13 не используются."""
from __future__ import annotations

import base64
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import fitz
from docx import Document
from openpyxl import Workbook

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE / "server"))
import acts_engine as E  # noqa: E402

TMP = SITE / "runtime" / "qa-acts-engine"
TMP.mkdir(parents=True, exist_ok=True)
report = {}


def norm(s):
    return re.sub(r"\s+", " ", s.replace("\xa0", " ").replace("\u2011", "-").replace("\u2010", "-")).strip()


def enc(name, data):
    return {"name": name, "data": base64.b64encode(data).decode()}


d = Document()
d.add_paragraph("Объект капитального строительства: «Школа на 2000 мест по ул. Острогожская в г. Воронеже».")
sb = io.BytesIO(); d.save(sb)

wb = Workbook(); sh = wb.active; sh.append(["№", "Наименование", "Ед. изм.", "Кол-во"])
for i in range(1, 61):
    name = ("Кабель КПСнг(А)-FRLS 2х2х0,5" if i % 3 == 0 else
            "Провод ПВСнг(А)-LS 3х1,0" if i % 3 == 1 else "Извещатель пожарный дымовой ИП 212-64-R3")
    sh.append([str(i), f"{name} поз.{i}", "м" if i % 3 != 2 else "шт", i * 2])
bb = io.BytesIO(); wb.save(bb)

notes = ("Застройщик: ООО «Тест-Заказчик»\nПодрядчик: ООО «Тест-Подрядчик»\n"
         "Директор: Иванов Иван Иванович\nГлавный инженер: Петров Пётр Петрович\nДата: 28.12.2026")
res = E.build_acts([enc("sample.docx", sb.getvalue())], notes, [], [enc("base.xlsx", bb.getvalue())])
sm = res["summary"]
pdf = fitz.open(stream=res["pdf"], filetype="pdf")
texts = [norm(p.get_text()) for p in pdf]
report["pages"] = pdf.page_count
report["acts"] = sm["acts"]
report["items"] = sm["items"]
report["pdfBytes"] = len(res["pdf"])
report["zipBytes"] = len(res["zip"])
report["watermarkedPages"] = sum(1 for t in texts if "ДЕМО" in t)

# Реестр и заголовки актов
reg = texts[1]
headings = []
for a in sm["acts"]:
    prefix = "Приложение" if a["kind"] == "appendix" else "Акт"
    headings.append({"id": a["id"], "start": a["page"], "heading": texts[a["page"] - 1][:160], "ok": False})
    if a["kind"] == "act":
        expected = f"АКТ № {a['num']}"
    else:
        expected = f"ПРИЛОЖЕНИЕ № {a['num']}"
    headings[-1]["ok"] = expected in texts[a["page"] - 1]
report["headings"] = headings
report["registryHasRanges"] = all(str(a["page"]) in reg for a in sm["acts"])

# ZIP
with zipfile.ZipFile(io.BytesIO(res["zip"])) as z:
    names = z.namelist()
    report["zipFiles"] = len(names)
    report["zipBad"] = z.testzip()
    report["zipOpenable"] = 0
    for n in names:
        if n.endswith(".pdf"):
            with fitz.open(stream=z.read(n), filetype="pdf") as x:
                report["zipOpenable"] += 1 if x.page_count > 0 else 0

# Проверки
assert sm["items"] == 60
assert all(h["ok"] for h in headings), headings
assert report["registryHasRanges"], reg[:500]
assert report["watermarkedPages"] == report["pages"]
assert report["pdfBytes"] < 5 * 1024 * 1024
assert report["zipFiles"] == 11 and report["zipBad"] is None and report["zipOpenable"] == 11
assert "Иванов Иван Иванович" in " ".join(texts)
assert "поз.60" in " ".join(texts)

(SITE / "docs" / "qa-acts-engine.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
pdf.close()
print(json.dumps({"ok": True, "pages": report["pages"], "items": report["items"],
                  "pdfMB": round(report["pdfBytes"] / 1048576, 2), "zipFiles": report["zipFiles"],
                  "watermarkedPages": report["watermarkedPages"]}, ensure_ascii=False))
