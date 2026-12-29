# -*- coding: utf-8 -*-
"""Демонстрационный движок сборки актов Тома 1 для AI-ИД.

Работает по правилам, повторяющим логику прежних объектов:
  * из образца акта берутся объект и (если получится) отдельные реквизиты;
  * из описания — заказчик, подрядчик, подписанты, дата, системы;
  * из ведомости/сметы/спецификации — перечень материалов;
  * формируются титул, общий реестр, акты и приложения;
  * документ помечается «ДЕМО» и не является официальной ИД.

Данные папки 13 не используются: движок читает только переданные пользователем
файлы и не сохраняет исходники. Результат — PDF-комплект и ZIP с отдельными PDF.
"""
from __future__ import annotations

import base64
import csv
import io
import re
import zipfile
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import fitz
from docx import Document
from openpyxl import load_workbook

from ocr_engine import (
    OCR_IMAGE_EXTS, OcrError, image_frames, pdf_page_to_image, prepare_image,
    recognize_table_image, recognize_text_image,
)
import ai_assist

BASE = Path(__file__).resolve().parent.parent
FONT_PATH = BASE / "public" / "fonts" / "cambria-regular.ttf"
FONT = fitz.Font(fontfile=str(FONT_PATH))
A4W, A4H = 595.0, 842.0
LM, RM, TOP, BOTTOM = 46.0, 46.0, 42.0, 54.0
CONTENT_W = A4W - LM - RM
INK = (0.10, 0.10, 0.09)
MUTED = (0.42, 0.38, 0.32)
LINE = (0.72, 0.68, 0.61)
GOLD = (0.62, 0.47, 0.25)
DEFAULT_OBJECT = "Школа на 2000 мест по ул. Острогожская в г. Воронеже"
DEFAULT_SYSTEMS = "АПС, АОВ, АВК, ОС, СО, СОТ, СС, НСС"
MAX_FILE = 25 * 1024 * 1024
MAX_TOTAL = 60 * 1024 * 1024
MAX_ITEMS = 150
MAX_OCR_PAGES = 12


class ActsError(ValueError):
    """Понятная пользователю ошибка разбора/сборки."""


# ────────────────────────────── утилиты ──────────────────────────────
def clean(s: object) -> str:
    if s is None:
        return ""
    s = str(s).replace("\xa0", " ").replace("\u2011", "-").replace("\u2010", "-").replace("\u2013", "-").replace("\u2014", "—")
    return re.sub(r"\s+", " ", s).strip()


def norm_key(s: str) -> str:
    return re.sub(r"\s+", " ", clean(s).casefold()).strip(" .:")


def parse_qty(v: object):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = clean(v).replace(" ", "").replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def ext_of(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def decode_b64(item: dict, limit: int) -> tuple[str, bytes]:
    name = clean(item.get("name")) or "file"
    raw = item.get("data") or ""
    try:
        data = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise ActsError(f"Не удалось прочитать файл {name}: повреждённые данные") from exc
    if len(data) > limit:
        raise ActsError(f"Файл {name} больше допустимого размера {limit // 1048576} МБ")
    if not data:
        raise ActsError(f"Пустой файл {name}")
    return name, data


def read_file_bytes(files: list[dict], total_limit: int) -> list[tuple[str, bytes]]:
    out = []
    total = 0
    for item in files or []:
        name, data = decode_b64(item, MAX_FILE)
        total += len(data)
        if total > total_limit:
            raise ActsError("Суммарный размер файлов превышает 60 МБ")
        out.append((name, data))
    return out


# ────────────────────────────── разбор DOCX/PDF ──────────────────────────────
def docx_text(data: bytes) -> str:
    d = Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                parts.extend(p.text for p in cell.paragraphs if p.text.strip())
    return "\n".join(parts)


def pdf_text(data: bytes) -> str:
    with fitz.open(stream=data, filetype="pdf") as d:
        return "\n".join(p.get_text() for p in d)


def _short_err(exc: Exception) -> str:
    return clean(str(exc))[:120]


_SYS_LOOK = str.maketrans({
    "A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М",
    "O": "О", "P": "Р", "T": "Т", "X": "Х", "Y": "У",
    "a": "а", "c": "с", "e": "е", "k": "к", "m": "м", "o": "о", "p": "р",
    "t": "т", "x": "х", "y": "у",
})
_KNOWN_SYSTEMS = {"АПС", "АОВ", "АВК", "ОС", "СО", "СОТ", "СС", "НСС"}


def normalize_ocr_text(text: str) -> str:
    """Типичные ошибки OCR: 000→ООО, No/Ng→№, угловые кавычки, пробелы у знаков."""
    t = (text or "").replace("：", ":").replace("꞉", ":")
    t = t.replace("<", "«").replace(">", "»")
    t = re.sub(r"(?<![А-Яа-яЁёA-Za-z0-9])[0OО]{3}(?![А-Яа-яЁёA-Za-z0-9])", "ООО", t)
    t = re.sub(r"(?i)(?<![А-Яа-яЁёA-Za-z])(No|Ng|Ne|Nº|N°)[.:]?\s*(?=\d)", "№ ", t)
    t = re.sub(r"[ \t]+([,.;:!?])", r"\1", t)
    return t


def normalize_systems(value: str) -> str:
    """Привести коды систем к каноническим (OCR путает CO/СО, HCC/НСС и т. п.)."""
    original = clean(value)
    recognized: list[str] = []
    for part in re.split(r"[,;/]", original):
        for token in part.split():
            token = token.strip(" .;:")
            if not token:
                continue
            conv = token.translate(_SYS_LOOK).upper()
            if conv in _KNOWN_SYSTEMS:
                if conv not in recognized:
                    recognized.append(conv)
            elif token.upper() in _KNOWN_SYSTEMS and token.upper() not in recognized:
                recognized.append(token.upper())
    return ", ".join(recognized) if recognized else original


def normalize_company(value: str) -> str:
    v = normalize_ocr_text(clean(value))
    v = re.sub(r"\s+([»,.;])", r"\1", v)
    return clean(v)


def normalize_contract(value: str) -> str:
    v = normalize_ocr_text(clean(value))
    v = re.sub(r"(?i)^(?:No|Ng|Ne|Nº|N°)\s*", "№ ", v)
    if re.search(r"\d", v) and "№" not in v:
        v = "№ " + v.lstrip("# ")
    return clean(v)


def sanitize_object(value: str) -> str:
    """Оставить только наименование объекта; отрезать попавшие следом реквизиты."""
    v = normalize_ocr_text(clean(value))
    v = re.sub(r"^[«\"„](.*?)[»\"“”]$", r"\1", v).strip(' .;:"«»')
    cut = re.search(r"\s+(?:Заказчик|Застройщик|Подрядчик|Проектировщик|Директор|Главный инженер|"
                    r"Начальник|Дата|Договор|Системы)\s*[—:\-–]", v, flags=re.I)
    if cut:
        v = v[:cut.start()].strip(" .;:")
    if len(v) > 300:
        v = v[:300].rstrip(" .;:")
    bad = any(marker in v.casefold() for marker in
              ("заказчик", "подрядчик", "директор", "главный инженер", "договор", "системы"))
    if not v or bad or len(v) < 3:
        return ""
    return v[0].upper() + v[1:]


def text_from_pdf_with_ocr(data: bytes, name: str, warnings: list[str]) -> str:
    """Текст PDF: страницы с текстовым слоем как есть, сканы — через OCR."""
    parts: list[str] = []
    with fitz.open(stream=data, filetype="pdf") as d:
        total = d.page_count
        for pno in range(min(total, MAX_OCR_PAGES)):
            page = d[pno]
            raw = page.get_text()
            if raw.strip():
                parts.append(raw)
                continue
            try:
                pil = prepare_image(pdf_page_to_image(page))
                res = recognize_text_image(pil)
                if res.text.strip():
                    parts.append(res.text)
                conf = f", уверенность {res.confidence:.0f}%" if res.confidence else ""
                warnings.append(f"{name}, стр. {pno + 1}: распознано OCR ({res.engine}{conf}). "
                                "Проверьте ФИО, даты и номера.")
            except Exception as exc:
                warnings.append(f"{name}, стр. {pno + 1}: OCR не удалось ({_short_err(exc)}).")
        if total > MAX_OCR_PAGES:
            warnings.append(f"{name}: OCR обработано первых {MAX_OCR_PAGES} страниц.")
    return "\n".join(parts)


def extract_object_from_text(text: str) -> str:
    lines = (text or "").splitlines()
    for i, raw in enumerate(lines):
        m = re.search(r"Объект(?:\s+капитального\s+строительства)?\s*[:\-—]\s*(.*)$", raw, flags=re.I)
        if not m:
            continue
        val = m.group(1).strip()
        extend = (not val) or (not re.search(r"[.»)]\s*$", val) and "наименование" not in val.casefold())
        if extend:
            j = i + 1
            while j < len(lines) and j - i <= 4:
                nxt = lines[j].strip()
                j += 1
                if not nxt:
                    if val:
                        break
                    continue
                if re.match(r"^[А-ЯЁA-Z][^:\n]{2,60}:\s*", nxt) and not re.match(r"^(?:г\.|ул\.)", nxt):
                    break
                val = (val + " " + nxt).strip()
                if re.search(r"[»\"].?\s*[.,;]?$", nxt) or nxt.endswith("."):
                    break
        val = re.sub(r"\s*\(наименование.*$", "", val, flags=re.I | re.S)
        val = clean(val).strip(" .;:")
        val = re.sub(r"\bвг\s+", "в г. ", val)
        val = re.sub(r"\bг\s*:\s*", "г. ", val)
        val = re.sub(r"^[«\"„](.*?)[»\"“”]$", r"\1", val).strip(" .;:")
        return val[:300]
    return ""


def parse_samples(sample_files: list[tuple[str, bytes]]) -> tuple[str, list[str], list[str]]:
    """Вернуть (объект из образца, распознанные типы образцов, предупреждения)."""
    obj = ""
    kinds = []
    warnings = []
    for name, data in sample_files:
        ext = ext_of(name)
        text = ""
        try:
            if ext == "docx":
                text = docx_text(data)
            elif ext == "pdf":
                text = text_from_pdf_with_ocr(data, f"Образец {name}", warnings)
            elif ext in ("txt", "md"):
                text = data.decode("utf-8-sig", errors="ignore")
            elif ext in OCR_IMAGE_EXTS:
                parts = []
                for frame in image_frames(data):
                    pil = prepare_image(frame)
                    res = recognize_text_image(pil)
                    if res.text.strip():
                        parts.append(res.text)
                    conf = f", уверенность {res.confidence:.0f}%" if res.confidence else ""
                    warnings.append(f"Образец {name}: распознан OCR ({res.engine}{conf}). "
                                    "Проверьте реквизиты и номера.")
                text = "\n".join(parts)
            else:
                warnings.append(f"Образец {name}: чтение вёрстки для .{ext} не поддерживается, реквизиты берутся из описания.")
                continue
        except Exception as exc:
            warnings.append(f"Образец {name}: не удалось прочитать ({_short_err(exc)}).")
            continue
        if not text.strip():
            warnings.append(f"Образец {name}: текст не распознан, реквизиты берутся из описания.")
            continue
        normalized = normalize_ocr_text(text)
        obj = obj or extract_object_from_text(normalized)
        low = (name + " " + normalized[:5000]).casefold()
        for kw, label in [("монтаж", "акт монтажных работ"), ("измер", "акт измерений"),
                          ("входн", "акт входного контроля"), ("оборуд", "акт оборудования"),
                          ("пусконалад", "акт пусконаладочных работ"), ("приёмк", "акт приёмки"),
                          ("приемк", "акт приёмки"), ("скрыт", "акт скрытых работ")]:
            if kw in low and label not in kinds:
                kinds.append(label)
                break
    return obj, kinds, warnings


# ────────────────────────────── описание / реквизиты ──────────────────────────────
KEY_MAP = {
    "объект": "object", "объект капитального строительства": "object",
    "заказчик": "customer", "застройщик": "customer", "технический заказчик": "customer",
    "представитель застройщика": "customer_rep", "представитель технического заказчика": "customer_rep",
    "лицо, осуществляющее строительство": "contractor", "подрядчик": "contractor",
    "лицо, выполнившее работы": "works", "подрядная организация": "contractor",
    "представитель подрядчика": "contractor_rep", "представитель лица, осуществляющего строительство": "contractor_rep",
    "производитель работ": "works_rep", "ответственный за производство работ": "works_rep",
    "представитель лица, выполнившего работы": "works_rep",
    "проектировщик": "designer", "генеральный проектировщик": "designer",
    "проектная документация": "project_docs", "проект": "project_docs", "рабочая документация": "project_docs",
    "договор": "contract", "дата": "date", "система": "systems", "системы": "systems",
    "директор": "director", "главный инженер": "chief_engineer",
    "начальник отдела контроля качества": "quality_rep", "начальник окк": "quality_rep",
    "мастер": "works_rep", "прораб": "works_rep",
}


def parse_description(text: str) -> tuple[dict, dict, list[str]]:
    profile, roles, extra = {}, {}, []
    for raw in (text or "").splitlines():
        line = clean(raw)
        if not line:
            continue
        m = re.match(r"^\s*([^:—–-]{2,90}?)\s*[:\-—–]\s*(.+)$", line)
        if not m:
            extra.append(line)
            continue
        key = norm_key(m.group(1))
        val = clean(m.group(2))
        if key in KEY_MAP:
            profile[KEY_MAP[key]] = val
        elif any(w in key for w in ("директор", "инженер", "начальник", "мастер", "прораб", "представитель")):
            roles[clean(m.group(1))] = val
        else:
            extra.append(line)
    for key in ("customer", "customer_rep", "contractor", "contractor_rep", "works", "works_rep", "designer"):
        if profile.get(key):
            profile[key] = normalize_company(profile[key])
    if profile.get("systems"):
        profile["systems"] = normalize_systems(profile["systems"])
    if profile.get("contract"):
        profile["contract"] = normalize_contract(profile["contract"])
    return profile, roles, extra


def read_notes(notes_text: str, note_files: list[tuple[str, bytes]]) -> tuple[dict, dict, list[str], list[str]]:
    text = notes_text or ""
    warnings = []
    for name, data in note_files:
        ext = ext_of(name)
        try:
            if ext == "docx":
                text += "\n" + docx_text(data)
            elif ext == "pdf":
                text += "\n" + text_from_pdf_with_ocr(data, f"Описание {name}", warnings)
            elif ext in ("txt", "md", "csv"):
                text += "\n" + data.decode("utf-8-sig", errors="ignore")
            elif ext in OCR_IMAGE_EXTS:
                parts = []
                for frame in image_frames(data):
                    pil = prepare_image(frame)
                    res = recognize_text_image(pil)
                    if res.text.strip():
                        parts.append(res.text)
                    conf = f", уверенность {res.confidence:.0f}%" if res.confidence else ""
                    warnings.append(f"Описание {name}: распознано OCR ({res.engine}{conf}). "
                                    "Проверьте реквизиты, ФИО и должности.")
                text += "\n" + "\n".join(parts)
            else:
                warnings.append(f"Описание {name}: формат .{ext} не разобран.")
        except Exception as exc:
            warnings.append(f"Описание {name}: не удалось прочитать ({_short_err(exc)}).")
    text = normalize_ocr_text(text)
    profile, roles, extra = parse_description(text)
    if profile.get("object"):
        fixed_object = sanitize_object(profile["object"])
        if fixed_object:
            profile["object"] = fixed_object
        else:
            profile.pop("object", None)
    extra = [line for line in extra if not re.fullmatch(
        r"(?i)(правки\s+и\s+реквизиты|описание(?:\s+правок)?|реквизиты|образец(?:\s+акта)?|акт(?:\s+[а-яё]+){0,4})[\s:.]*",
        line)]
    # Локальный ИИ-помощник: только если правиловый разбор не нашёл ключи
    # (свободный текст / фото описания без строк «Ключ: значение»).
    core_keys = ("object", "customer", "contractor", "director", "chief_engineer", "date", "contract", "systems")
    missing = [k for k in core_keys if not profile.get(k)]
    has_extra = any(len(clean(line)) >= 18 for line in extra)
    if missing and clean(text) and (has_extra or len(missing) >= 4):
        try:
            if ai_assist.available():
                ai_data, _ai_err = ai_assist.extract_requisites(text)
                filled = []
                for key, val in ai_data.items():
                    if profile.get(key) or not val:
                        continue
                    if key in ("customer", "contractor", "designer"):
                        val = normalize_company(val)
                    elif key == "systems":
                        val = normalize_systems(val)
                    elif key == "contract":
                        val = normalize_contract(val)
                    elif key == "object":
                        val = sanitize_object(val)
                    else:
                        val = normalize_ocr_text(clean(val))
                    if val:
                        profile[key] = val
                        filled.append(key)
                if filled:
                    warnings.append(f"Часть реквизитов извлечена локальной ИИ-моделью {ai_assist.MODEL} (Ollama) "
                                    "из свободного текста — проверьте ФИО, даты и номера.")
                    extra = []
        except Exception:
            pass  # ИИ-помощник необязателен; правиловый разбор и предупреждения остаются
    return profile, roles, extra, warnings


# ────────────────────────────── ведомость / смета ──────────────────────────────
UNIT_WORDS = {"шт", "шт.", "м", "м.", "м2", "м²", "м3", "м³", "кг", "т", "л", "компл", "компл.", "упак",
              "рул", "рул.", "пог.м", "пог. м", "лист", "ед", "ед.", "пар", "кат", "уп."}
STOP_WORDS = ("итого", "всего", "раздел", "подраздел", "наименован", "материал", "оборудован", "ведомост",
              "смет", "локальн", "позици", "количество", "ед. изм", "примечание", "шифр", "основание")


def _clean_name(s: str) -> str:
    s = clean(s)
    s = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*", "", s)
    s = re.sub(r"\s+", " ", s).strip(" ;,.")
    return s[:220]


def _looks_item(s: str) -> bool:
    low = s.casefold()
    if len(s) < 3 or re.fullmatch(r"[\d\s.,;:()\-]+", s):
        return False
    if any(w in low for w in STOP_WORDS) and len(s) < 60:
        return False
    return bool(re.search(r"[А-Яа-яЁёA-Za-z]{3}", s))


def items_from_grid(grid: list[list[object]], source: str) -> list[dict]:
    rows = [[clean(c) for c in row] for row in grid if row is not None]
    rows = [r for r in rows if any(r)]
    if not rows:
        return []
    header_idx = None
    name_col = unit_col = qty_col = None
    for i, row in enumerate(rows[:35]):
        low = [c.casefold() for c in row]
        if any("наименован" in c for c in low) and any("кол" in c for c in low):
            header_idx = i
            for j, c in enumerate(low):
                if name_col is None and ("наименован" in c or "материал" in c or "оборудован" in c):
                    name_col = j
                if unit_col is None and (c in ("ед", "ед.", "ед. изм", "ед.изм", "единица") or "ед. изм" in c or "ед.изм" in c):
                    unit_col = j
                if qty_col is None and "кол" in c:
                    qty_col = j
            if qty_col is None:
                for j, c in enumerate(low):
                    if ("кол" in c or "колич" in c) and j != name_col:
                        qty_col = j; break
            break
    items = []
    data_rows = rows[header_idx + 1:] if header_idx is not None else rows
    for row in data_rows:
        cells = [clean(c) for c in row]
        if header_idx is not None and name_col is not None and name_col < len(cells):
            name = _clean_name(cells[name_col])
            qty = parse_qty(cells[qty_col]) if qty_col is not None and qty_col < len(cells) else None
            unit = clean(cells[unit_col]) if unit_col is not None and unit_col < len(cells) else ""
            if not _looks_item(name) or qty is None:
                continue
            # единица может стоять в соседней колонке, если заголовок не распознан
            if not unit:
                for c in cells:
                    cl = c.casefold()
                    if cl in UNIT_WORDS or cl.startswith("шт") or cl.startswith("м") or cl.startswith("компл"):
                        if c != name:
                            unit = c
                            break
        else:
            vals = [c for c in cells if c]
            if len(vals) < 2:
                continue
            cand = [v for v in vals if _looks_item(v)]
            if not cand:
                continue
            name = _clean_name(max(cand, key=len))
            qty = None
            unit = ""
            for v in vals:
                if v == name:
                    continue
                n = parse_qty(v)
                if n is not None and qty is None and not re.fullmatch(r"\d{1,2}[./-]\d{1,4}[./-]\d{2,4}", v):
                    qty = n
                elif v.casefold() in UNIT_WORDS and not unit:
                    unit = v
            if qty is None:
                continue
        items.append({"name": name, "unit": unit or "—", "qty": qty, "source": source})
    return items


def parse_xlsx(data: bytes, name: str) -> list[dict]:
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row))
            if len(rows) > 4000:
                break
        out.extend(items_from_grid(rows, f"{name} / {ws.title}"))
    wb.close()
    return out


def parse_docx_tables(data: bytes, name: str) -> list[dict]:
    d = Document(io.BytesIO(data))
    out = []
    for i, t in enumerate(d.tables):
        grid = [[c.text for c in row.cells] for row in t.rows]
        out.extend(items_from_grid(grid, f"{name} / таблица {i + 1}"))
    return out


def parse_csv(data: bytes, name: str) -> list[dict]:
    text = data.decode("utf-8-sig", errors="ignore")
    if "\ufffd" in text:
        text = data.decode("cp1251", errors="ignore")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t|")
    except Exception:
        dialect = csv.excel
    return items_from_grid([row for row in csv.reader(io.StringIO(text), dialect)], name)


def parse_pdf_tables(data: bytes, name: str) -> list[dict]:
    out = []
    with fitz.open(stream=data, filetype="pdf") as d:
        for pno in range(min(d.page_count, 40)):
            page = d[pno]
            if not page.get_text().strip():
                continue
            try:
                tabs = page.find_tables()
            except Exception:
                tabs = None
            if not tabs:
                continue
            for t in tabs.tables:
                grid = t.extract()
                out.extend(items_from_grid(grid, f"{name} / стр. {pno + 1}"))
    return out


def parse_pdf_ocr_tables(data: bytes, name: str, warnings: list[str]) -> list[dict]:
    """OCR-таблицы на страницах PDF без текстового слоя (сканы/фото в PDF)."""
    out: list[dict] = []
    with fitz.open(stream=data, filetype="pdf") as d:
        total = d.page_count
        for pno in range(min(total, MAX_OCR_PAGES)):
            page = d[pno]
            if page.get_text().strip():
                continue  # страницы с текстом уже разобраны parse_pdf_tables
            try:
                pil = prepare_image(pdf_page_to_image(page))
                res = recognize_table_image(pil)
                if not res.rows:
                    warnings.append(f"{name}, стр. {pno + 1}: таблица на скане не распознана.")
                    continue
                grid = [["Наименование", "Ед. изм", "Кол-во"]] + res.rows
                items = items_from_grid(grid, f"{name} / стр. {pno + 1} (OCR)")
                if not items:
                    warnings.append(f"{name}, стр. {pno + 1}: позиции таблицы не распознаны.")
                    continue
                out.extend(items)
                conf = f", уверенность {res.confidence:.0f}%" if res.confidence else ""
                warnings.append(f"{name}, стр. {pno + 1}: таблица распознана OCR ({res.engine}{conf}); "
                                f"позиций: {len(items)}. Проверьте наименования, единицы и количества.")
            except Exception as exc:
                warnings.append(f"{name}, стр. {pno + 1}: OCR таблицы не удалось ({_short_err(exc)}).")
        if total > MAX_OCR_PAGES:
            warnings.append(f"{name}: OCR обработано первых {MAX_OCR_PAGES} страниц.")
    return out


def parse_base(base_files: list[tuple[str, bytes]]) -> tuple[list[dict], list[str]]:
    warnings = []
    all_items = []
    for name, data in base_files:
        ext = ext_of(name)
        try:
            if ext == "xlsx":
                found = parse_xlsx(data, name)
            elif ext == "docx":
                found = parse_docx_tables(data, name)
            elif ext == "csv":
                found = parse_csv(data, name)
            elif ext == "pdf":
                found = parse_pdf_tables(data, name)
                found = found + parse_pdf_ocr_tables(data, name, warnings)
                if not found:
                    warnings.append(f"{name}: таблица материалов не найдена (проверьте качество фото/скана).")
            elif ext in OCR_IMAGE_EXTS:
                found = []
                for frame in image_frames(data):
                    try:
                        pil = prepare_image(frame)
                        res = recognize_table_image(pil)
                        if not res.rows:
                            warnings.append(f"{name}: таблица на фото не распознана.")
                            continue
                        grid = [["Наименование", "Ед. изм", "Кол-во"]] + res.rows
                        items = items_from_grid(grid, f"{name} / фото (OCR {res.engine})")
                        if not items:
                            warnings.append(f"{name}: OCR прочитал таблицу, но позиции не распознаны.")
                            continue
                        found.extend(items)
                        conf = f", уверенность {res.confidence:.0f}%" if res.confidence else ""
                        warnings.append(f"{name}: таблица распознана OCR ({res.engine}{conf}); позиций: {len(items)}. "
                                        "Проверьте наименования, единицы и количества.")
                    except Exception as exc:
                        warnings.append(f"{name}: OCR таблицы не удалось ({_short_err(exc)}).")
            else:
                found = []
                warnings.append(f"{name}: формат .{ext} не поддерживается для разбора ведомости.")
        except Exception as exc:
            warnings.append(f"{name}: ошибка чтения таблицы ({type(exc).__name__}).")
            found = []
        if not found:
            warnings.append(f"{name}: позиции материалов не найдены.")
        all_items.extend(found)

    merged: "OrderedDict[str, dict]" = OrderedDict()
    for it in all_items:
        key = it["name"].casefold()
        if key in merged:
            old = merged[key]
            if old["unit"].casefold() == it["unit"].casefold() and old["qty"] is not None and it["qty"] is not None:
                old["qty"] = old["qty"] + it["qty"]
            continue
        merged[key] = dict(it)
    items = list(merged.values())
    if len(items) > MAX_ITEMS:
        warnings.append(f"В ведомости {len(items)} позиций; в демо-сборку включены первые {MAX_ITEMS}.")
        items = items[:MAX_ITEMS]
    if not items:
        raise ActsError("Не удалось извлечь таблицу материалов. Загрузите XLSX/CSV/DOCX, PDF или фото "
                        "с колонками «Наименование», «Ед. изм.», «Кол-во».")
    return items, warnings


# ────────────────────────────── профиль и акты ──────────────────────────────
def build_profile(sample_files, notes_text, note_files):
    sample_object, sample_kinds, sample_warn = parse_samples(sample_files)
    desc, roles, extra, desc_warn = read_notes(notes_text, note_files)
    object_name = desc.get("object") or sample_object or DEFAULT_OBJECT
    object_found = bool(desc.get("object") or sample_object)
    systems = desc.get("systems") or DEFAULT_SYSTEMS
    project_docs = desc.get("project_docs") or "Рабочая документация 1022 (23 комплекта, 2025 г.)"
    date = desc.get("date") or datetime.now().strftime("%d.%m.%Y")
    profile = {
        "object": object_name,
        "systems": systems,
        "project_docs": project_docs,
        "customer": desc.get("customer", ""),
        "customer_rep": desc.get("customer_rep", ""),
        "contractor": desc.get("contractor", ""),
        "contractor_rep": desc.get("contractor_rep", ""),
        "works": desc.get("works", ""),
        "works_rep": desc.get("works_rep", ""),
        "designer": desc.get("designer", ""),
        "contract": desc.get("contract", ""),
        "date": date,
        "director": desc.get("director", ""),
        "chief_engineer": desc.get("chief_engineer", ""),
        "quality_rep": desc.get("quality_rep", ""),
        "roles": roles,
        "_object_found": object_found,
    }
    warnings = sample_warn + desc_warn
    if extra:
        warnings.append("Часть текста описания не распознана как реквизиты. Используйте строки «Ключ: значение» "
                        "(например, «Директор: Иванов И. И.»).")
    return profile, extra, sample_kinds, warnings


def assess_quality(profile: dict, items: list[dict], warnings: list[str]) -> dict:
    """Детерминированная проверка распознанного перед выдачей комплекта."""
    checks: list[dict] = []
    issues: list[str] = []

    obj = clean(profile.get("object", ""))
    if profile.get("_object_found"):
        checks.append({"id": "object", "label": "Объект", "ok": True, "detail": obj[:140]})
    else:
        checks.append({"id": "object", "label": "Объект", "ok": False,
                       "detail": "не найден в файлах — использован демо-объект"})
        issues.append("Объект не найден в загруженных файлах — использован демо-объект.")

    core = [("customer", "застройщик"), ("contractor", "подрядчик"),
            ("director", "директор"), ("chief_engineer", "главный инженер")]
    missing = [label for key, label in core if not clean(profile.get(key, ""))]
    if not missing:
        checks.append({"id": "requisites", "label": "Реквизиты", "ok": True,
                       "detail": "застройщик, подрядчик, директор, главный инженер заполнены"})
    else:
        checks.append({"id": "requisites", "label": "Реквизиты", "ok": False,
                       "detail": "не заполнены: " + ", ".join(missing)})
        issues.append("Не заполнены реквизиты: " + ", ".join(missing) + ".")

    date = clean(profile.get("date", ""))
    contract = clean(profile.get("contract", ""))
    date_ok = bool(re.search(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{1,2}\s+[А-Яа-яЁё]+\s+\d{4}", date))
    contract_ok = (not contract) or bool(re.search(r"\d", contract))
    if date_ok and contract_ok:
        checks.append({"id": "date", "label": "Дата и договор", "ok": True,
                       "detail": f"{date or '—'} · {contract or 'договор не указан'}"})
    else:
        reasons = []
        if not date_ok:
            reasons.append("дата не распознана")
        if not contract_ok:
            reasons.append("в договоре нет номера")
        checks.append({"id": "date", "label": "Дата и договор", "ok": False,
                       "detail": f"{date or '—'} · {contract or '—'}: " + ", ".join(reasons)})
        issues.append("Проверьте дату/договор: " + ", ".join(reasons) + ".")

    systems = clean(profile.get("systems", ""))
    tokens = [clean(t).upper() for t in re.split(r"[,;/]", systems) if clean(t)]
    unknown = [t for t in tokens if t not in _KNOWN_SYSTEMS]
    if tokens and not unknown:
        checks.append({"id": "systems", "label": "Системы", "ok": True,
                       "detail": f"{len(tokens)} кодов: {systems}"})
    else:
        detail = "коды не указаны" if not tokens else "неизвестные коды: " + ", ".join(unknown)
        checks.append({"id": "systems", "label": "Системы", "ok": False, "detail": detail})
        issues.append("Системы: " + detail + ".")

    bad_items: list[str] = []
    for i, it in enumerate(items, 1):
        name = clean(it.get("name", ""))
        qty = it.get("qty")
        unit = clean(it.get("unit", ""))
        reasons = []
        if not isinstance(qty, (int, float)) or not qty > 0:
            reasons.append("количество")
        if unit in ("", "—", "?"):
            reasons.append("ед. изм.")
        if len(name) < 3 or "?" in name or "\ufffd" in name:
            reasons.append("наименование")
        if reasons:
            bad_items.append(f"поз. {i} ({name[:40] or '—'}): " + ", ".join(reasons))
    if items and not bad_items:
        checks.append({"id": "items", "label": "Ведомость", "ok": True,
                       "detail": f"{len(items)} позиций — единицы и количества заполнены"})
    else:
        checks.append({"id": "items", "label": "Ведомость", "ok": bool(items and not bad_items),
                       "detail": "позиции не найдены" if not items else f"{len(items)} позиций, замечаний: {len(bad_items)}"})
        issues.extend(bad_items[:6])

    ocr_used = any("OCR" in w for w in warnings)
    if ocr_used:
        checks.append({"id": "ocr", "label": "OCR", "ok": True,
                       "detail": "распознавание выполнено — сверьте данные в блоке ниже"})
    ai_used = any("ИИ-моделью" in w for w in warnings)
    if ai_used:
        checks.append({"id": "ai", "label": "ИИ-помощник", "ok": True,
                       "detail": "свободный текст разобран локальной моделью — проверьте реквизиты"})
    score = max(0, 100 - 15 * sum(1 for c in checks if not c["ok"]))
    return {"status": "ok" if not issues else "attention", "score": score,
            "checks": checks, "issues": issues[:12], "ocr": ocr_used, "ai": ai_used}


@dataclass
class ActSpec:
    id: str
    kind: str          # act / appendix
    num: int
    title: str
    table: str = ""    # items / cables / ""
    intro: str = ""
    short: str = ""


ACT_SPECS = [
    ActSpec("montazh", "act", 1, "Акт монтажных работ", "",
            "Работы выполнены по проектной документации: {project_docs}. Системы: {systems}. "
            "Монтаж выполнен в соответствии с рабочей документацией; состав материалов и оборудования — по ведомости."),
    ActSpec("measure", "act", 2, "Акт измерений сопротивления изоляции и целостности кабельных систем", "cables",
            "Проведены измерения сопротивления изоляции и целостности кабельных жил систем: {systems}. "
            "Результаты измерений приведены в таблице; значения являются демонстрационными."),
    ActSpec("measure_app", "appendix", 1, "Протокол измерений сопротивления изоляции и целостности кабельных систем", "cables",
            "Результаты измерений по кабельным линиям, включённым в ведомость. Для официальной ИД нужны подписанные "
            "протоколы испытаний и поверенные приборы."),
    ActSpec("input", "act", 3, "Акт входного контроля материалов и оборудования", "items",
            "Проведён входной контроль материалов и оборудования, поступивших на объект. Результаты — в таблице."),
    ActSpec("journal", "appendix", 2, "Журнал входного контроля материалов и оборудования", "items",
            "Записи входного контроля сформированы по загруженной ведомости. Документы о качестве в демо-комплект не приложены."),
    ActSpec("equipment", "act", 4, "Акт монтажа приборов и оборудования", "items",
            "Выполнен монтаж приборов и оборудования в соответствии с проектной документацией. Состав — по ведомости."),
    ActSpec("vedomost", "appendix", 3, "Ведомость материалов и оборудования", "items",
            "Ведомость сформирована движком AI-ИД из загруженных пользователем файлов."),
    ActSpec("pnr", "act", 5, "Акт пусконаладочных работ", "",
            "Проведены пусконаладочные работы систем: {systems}. Работы выполнены в соответствии с требованиями технической документации."),
    ActSpec("accept", "act", 6, "Акт приёмки выполненных работ", "",
            "Работы по монтажу и пусконаладке систем {systems} предъявлены к приёмке. Замечания не выявлены (демо-проверка)."),
]


def is_cable(name: str) -> bool:
    low = name.casefold()
    return any(w in low for w in ("кабель", "провод", "витая пара", "f/utp", "ftp", "utp", "ксп", "ввг", "пвс",
                                  "frls", "frlsltx", "нг(а)", "квв", "кпс"))


def cable_section(name: str) -> str:
    m = re.search(r"(\d+\s*[хx]\s*\d+(?:\s*[хx]\s*\d+)?(?:[.,]\d+)?)", name)
    if m:
        return clean(m.group(1)).replace(" ", "")
    m = re.search(r"(?:сеч\.?|сечение)\s*([^,;]+)", name, flags=re.I)
    return clean(m.group(1))[:30] if m else "—"


def wrap_lines(text: str, size: float, width: float) -> list[str]:
    text = clean(text)
    if not text:
        return [""]
    lines, cur = [], ""
    for word in text.split(" "):
        trial = (cur + " " + word).strip()
        if not cur or FONT.text_length(trial, fontsize=size) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
        while FONT.text_length(cur, fontsize=size) > width and len(cur) > 1:
            cut = len(cur) - 1
            while cut > 1 and FONT.text_length(cur[:cut], fontsize=size) > width:
                cut -= 1
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        lines.append(cur)
    return lines


class FlowDoc:
    def __init__(self, header: str):
        self.doc = fitz.open()
        self.header = header
        self.page = None
        self.y = 0
        self.new_page()

    def new_page(self):
        page = self.doc.new_page(width=A4W, height=A4H)
        page.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
        page.insert_text((LM, 34), self.header, fontname="Atlas", fontsize=7.6, color=MUTED)
        right = "ТОМ 1 · АКТЫ · ДЕМО"
        page.insert_text((A4W - RM - FONT.text_length(right, 7.6), 34), right, fontname="Atlas", fontsize=7.6, color=MUTED)
        page.draw_line((LM, 41), (A4W - RM, 41), color=LINE, width=0.5)
        # Фоновая надпись «ДЕМО» рисуется до содержимого, чтобы не закрывать текст.
        page.insert_text((150, 480), "ДЕМО", fontname="Atlas", fontsize=96, color=(0.955, 0.935, 0.895))
        self.page = page
        self.y = 58.0

    def ensure(self, h: float):
        if self.y + h > A4H - BOTTOM:
            self.new_page()

    def text(self, s: str, size: float = 10, width: float | None = None, x: float = LM, align: int = 0,
             color=INK, gap: float = 5, lineheight: float = 1.36):
        w = width if width is not None else (A4W - LM - RM - (x - LM))
        for line in wrap_lines(s, size, w):
            lh = size * lineheight
            if self.y + lh > A4H - BOTTOM:
                self.new_page()
            xx = x
            if align == 1:
                xx = x + (w - FONT.text_length(line, fontsize=size)) / 2
            elif align == 2:
                xx = x + w - FONT.text_length(line, fontsize=size)
            self.page.insert_text((xx, self.y + size), line, fontname="Atlas", fontsize=size, color=color)
            self.y += lh
        self.y += gap

    def table(self, headers: list[str], rows: list[list[object]], widths: list[float],
              size: float = 8.2, header_fill=(0.90, 0.87, 0.80)):
        total = sum(widths)
        if abs(total - CONTENT_W) > 1:
            widths = [w * CONTENT_W / total for w in widths]
        pad = 3.2
        lh = size * 1.24
        def row_lines(row):
            return [wrap_lines(str(c), size, widths[j] - 2 * pad) for j, c in enumerate(row)]
        def row_height(lines):
            return max(16.0, max(len(x) for x in lines) * lh + 2 * pad)
        def draw_row(lines, height, fill=None):
            x = LM
            for j, lines_j in enumerate(lines):
                rect = fitz.Rect(x, self.y, x + widths[j], self.y + height)
                if fill:
                    self.page.draw_rect(rect, color=None, fill=fill)
                self.page.draw_rect(rect, color=LINE, width=0.4)
                yy = self.y + pad + size * 0.86
                for ln in lines_j:
                    self.page.insert_text((x + pad, yy), ln, fontname="Atlas", fontsize=size, color=INK)
                    yy += lh
                x += widths[j]
            self.y += height
        head_lines = row_lines(headers)
        hh = row_height(head_lines) + 2
        self.ensure(hh + row_height(row_lines(rows[0] if rows else headers)) + 6)
        draw_row(head_lines, hh, fill=header_fill)
        for row in rows:
            lines = row_lines(row)
            rh = row_height(lines)
            if self.y + rh > A4H - BOTTOM:
                self.new_page()
                draw_row(head_lines, hh, fill=header_fill)
            draw_row(lines, rh)
        self.y += 8

    def signatures(self, profile: dict):
        self.ensure(70)
        self.text("Подписанты:", size=9.6, gap=3, color=INK)
        pairs = [
            ("Директор", profile.get("director")),
            ("Главный инженер", profile.get("chief_engineer")),
            ("Начальник отдела контроля качества", profile.get("quality_rep")),
            ("Представитель застройщика (технического заказчика)", profile.get("customer_rep")),
            ("Представитель лица, осуществляющего строительство", profile.get("contractor_rep")),
            ("Представитель лица, выполнившего работы", profile.get("works_rep")),
        ]
        for role, value in pairs:
            name = value or "________________"
            self.text(f"{role}: {name}    / ______________________", size=9, gap=3)
        for role, value in (profile.get("roles") or {}).items():
            self.text(f"{role}: {value or '________________'}    / ______________________", size=9, gap=3)
        self.text("Дата: «____» __________ 20___ г.    (подписи и печати в демо-комплект не включены)", size=8.4, gap=2, color=MUTED)


def add_footer(final: fitz.Document):
    for i, page in enumerate(final):
        page.insert_text((LM, 821), "Демонстрационный пример. Не является официальной исполнительной документацией.",
                         fontname="Atlas", fontsize=7.2, color=MUTED)
        num = str(i + 1)
        page.insert_text((A4W - RM - FONT.text_length(num, 7.6), 821), num, fontname="Atlas", fontsize=7.6, color=MUTED)


def build_title(profile: dict) -> FlowDoc:
    fd = FlowDoc("AI-ИД · ДЕМО-СБОРКА АКТОВ")
    fd.y = 86
    fd.text("ИСПОЛНИТЕЛЬНАЯ ДОКУМЕНТАЦИЯ", size=23, align=1, gap=12)
    fd.text("ТОМ 1. АКТЫ", size=34, align=1, gap=22, color=INK)
    fd.text(profile["object"], size=16, align=1, gap=8)
    fd.text("Системы: " + profile["systems"], size=10.6, align=1, gap=20, color=MUTED)
    fd.text("Демонстрационный комплект, собранный по загруженным файлам", size=11, align=1, gap=4, color=GOLD)
    fd.text("Титульный лист · общий реестр · акты и приложения", size=10, align=1, gap=30, color=MUTED)
    fd.text(f"Заказчик: {profile.get('customer') or '________________________________'}", size=10.2, align=1, gap=5)
    fd.text(f"Лицо, осуществляющее строительство: {profile.get('contractor') or '________________________________'}", size=10.2, align=1, gap=5)
    if profile.get("designer"):
        fd.text(f"Проектировщик: {profile['designer']}", size=10.2, align=1, gap=5)
    if profile.get("contract"):
        fd.text(f"Договор: {profile['contract']}", size=10.2, align=1, gap=5)
    fd.text(f"Дата: {profile.get('date', '')}", size=10.2, align=1, gap=28)
    fd.text("Не является официальной исполнительной документацией. Все документы помечены «ДЕМО».",
            size=10, align=1, gap=4, color=GOLD)
    return fd


def build_registry(entries: list[tuple[str, int, int]], total: int, profile: dict) -> FlowDoc:
    fd = FlowDoc("AI-ИД · ДЕМО-СБОРКА АКТОВ")
    fd.y = 64
    fd.text("ОБЩИЙ РЕЕСТР ИСПОЛНИТЕЛЬНОЙ ДОКУМЕНТАЦИИ", size=17, align=1, gap=8)
    fd.text("Том 1. Акты", size=11, align=1, gap=16, color=MUTED)
    rows = [[str(i + 1), name, (str(a) if a == b else f"{a}–{b}")] for i, (name, a, b) in enumerate(entries)]
    fd.table(["№", "Наименование", "Стр."], rows, [32, 405, 60], size=8.6)
    fd.text(f"Объект: {profile['object']}", size=9.4, gap=4, color=MUTED)
    fd.text(f"Всего страниц в томе: {total}. Нумерация сквозная, включая титульный лист и общий реестр.", size=8.8, color=MUTED)
    return fd


def items_rows(items: list[dict], with_result: bool = False) -> list[list[str]]:
    rows = []
    for i, it in enumerate(items, 1):
        row = [str(i), it["name"], it["unit"], (f"{it['qty']:g}" if it["qty"] is not None else "—")]
        if with_result:
            row.append("демо-проверка")
        rows.append(row)
    return rows


def cables_rows(items: list[dict]) -> list[list[str]]:
    rows = []
    for it in items:
        if is_cable(it["name"]):
            rows.append([it["name"], cable_section(it["name"]), f"{it['qty']:g}" if it["qty"] is not None else "—",
                         it["unit"], "НОРМА (демо)"])
    if not rows:
        rows = [["Кабельные линии", "—", "—", "—", "нет данных в ведомости"]]
    return rows


def build_act(spec: ActSpec, profile: dict, items: list[dict]) -> FlowDoc:
    fd = FlowDoc("AI-ИД · ДЕМО-СБОРКА АКТОВ")
    fd.y = 66
    if spec.kind == "act":
        fd.text(f"АКТ № {spec.num}", size=13, align=1, gap=4, color=MUTED)
    else:
        fd.text(f"ПРИЛОЖЕНИЕ № {spec.num}", size=13, align=1, gap=4, color=MUTED)
    fd.text(spec.title.upper(), size=17, align=1, gap=12)
    fd.text(f"Объект капитального строительства: {profile['object']}", size=9.6, gap=4)
    fd.text(f"Системы: {profile['systems']}", size=9.6, gap=4)
    if spec.id != "accept":
        intro = spec.intro.format(project_docs=profile.get("project_docs") or "—", systems=profile["systems"])
        fd.text(intro, size=9.6, gap=8)
    if spec.id == "accept":
        fd.text(spec.intro.format(systems=profile["systems"]), size=9.6, gap=8)
    if spec.table == "cables":
        fd.table(["Марка кабеля / провода", "Сечение", "Кол-во", "Ед.", "Результат"],
                 cables_rows(items), [230, 70, 45, 45, 113], size=8.1)
    elif spec.table == "items":
        if spec.id in ("input", "journal"):
            fd.table(["№", "Наименование", "Ед.", "Кол-во", "Результат"],
                     items_rows(items, True), [28, 290, 40, 48, 97], size=8.1)
        elif spec.id == "vedomost":
            fd.table(["№", "Наименование", "Ед.", "Кол-во"], items_rows(items), [30, 360, 50, 63], size=8.2)
        else:
            fd.table(["№", "Наименование", "Ед.", "Кол-во"], items_rows(items), [30, 360, 50, 63], size=8.2)
    if spec.id in ("input", "journal"):
        fd.text("Документы о качестве в демо-комплект не приложены; результат является демонстрационным.", size=8.6, gap=4, color=MUTED)
    if spec.id == "measure_app":
        fd.text("Примечание: значения носят демонстрационный характер и не заменяют протоколы испытаний.", size=8.6, gap=4, color=MUTED)
    if spec.id == "montazh":
        fd.text(f"Договор: {profile.get('contract') or '________________'}; проектная документация: {profile.get('project_docs') or '________________'}.",
                size=9.2, gap=6, color=MUTED)
    fd.signatures(profile)
    return fd


def build_acts(sample_files: list[dict], notes_text: str, note_files: list[dict], base_files: list[dict]) -> dict:
    """Собрать демонстрационный том 1.

    Возвращает словарь с pdf_bytes, zip_bytes и summary. Исходные файлы не сохраняются.
    """
    sample = read_file_bytes(sample_files, MAX_TOTAL)
    notes = read_file_bytes(note_files, MAX_TOTAL)
    base = read_file_bytes(base_files, MAX_TOTAL)
    if not sample:
        raise ActsError("Загрузите хотя бы один образец акта (DOCX, PDF, TXT или фото документа).")
    if not base:
        raise ActsError("Загрузите ведомость, смету или спецификацию с таблицей материалов.")
    profile, extra_notes, sample_kinds, warnings = build_profile(sample, notes_text, notes)
    items, base_warn = parse_base(base)
    warnings.extend(base_warn)

    builds = []
    specs = []
    for spec in ACT_SPECS:
        fd = build_act(spec, profile, items)
        builds.append(fd)
        specs.append(spec)

    title = build_title(profile)
    total_guess = 1 + 1 + sum(fd.doc.page_count for fd in builds)
    entries = [("Титульный лист", 1, 1), ("Общий реестр исполнительной документации", 2, 2)]
    start = 3
    act_summary = []
    for spec, fd in zip(specs, builds):
        n = fd.doc.page_count
        entries.append((f"{'Приложение' if spec.kind == 'appendix' else 'Акт'} № {spec.num}. {spec.title}", start, start + n - 1))
        act_summary.append({"id": spec.id, "title": spec.title, "page": start, "pages": n,
                            "kind": spec.kind, "num": spec.num})
        start += n
    registry = build_registry(entries, total_guess, profile)
    if title.doc.page_count != 1:
        raise ActsError("Титульный лист не поместился на одну страницу — сократите описание объекта.")
    if registry.doc.page_count != 1:
        raise ActsError("Общий реестр не поместился на одну страницу.")

    final = fitz.open()
    final.insert_pdf(title.doc)
    final.insert_pdf(registry.doc)
    for fd in builds:
        final.insert_pdf(fd.doc)
    if final.page_count != total_guess:
        raise ActsError(f"Внутренняя ошибка нумерации: {final.page_count} != {total_guess}")
    add_footer(final)
    final.subset_fonts()
    total = final.page_count

    pdf_buf = io.BytesIO()
    final.save(pdf_buf, garbage=3, deflate=True)
    pdf_bytes = pdf_buf.getvalue()

    # Отдельные PDF и ZIP: страницы нарезаются из уже размеченного итогового документа.
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as z:
        def add_range(filename: str, a: int, b: int):
            d = fitz.open()
            d.insert_pdf(final, from_page=a - 1, to_page=b - 1)
            buf = io.BytesIO()
            d.save(buf, garbage=3, deflate=True)
            d.close()
            z.writestr(filename, buf.getvalue())
        add_range("00_Титульный_лист.pdf", 1, 1)
        add_range("01_Общий_реестр.pdf", 2, 2)
        for i, s in enumerate(act_summary, 2):
            prefix = "Приложение" if s["kind"] == "appendix" else "Акт"
            safe = re.sub(r"[^0-9A-Za-zА-Яа-яЁё._ -]+", "_", s["title"]).replace(" ", "_")[:90]
            add_range(f"{i:02d}_{prefix}_{s['num']}_{safe}.pdf", s["page"], s["page"] + s["pages"] - 1)

    summary = {
        "pages": total,
        "acts": act_summary,
        "items": len(items),
        "object": profile["object"],
        "systems": profile["systems"],
        "requisites": {k: profile.get(k, "") for k in (
            "customer", "contractor", "designer", "director", "chief_engineer", "date", "contract")},
        "sampleKinds": sample_kinds,
        "warnings": warnings,
        "quality": assess_quality(profile, items, warnings),
        "demo": True,
        "itemsPreview": [{"name": it["name"], "unit": it["unit"], "qty": it["qty"]} for it in items[:8]],
    }
    return {"pdf": pdf_bytes, "zip": zip_buf.getvalue(), "summary": summary}


if __name__ == "__main__":
    # Простая самопроверка разбора без запуска сервера.
    test_notes = "Застройщик: ООО Тест\nПодрядчик: ООО Пример\nДиректор: Иванов И. И.\nГлавный инженер: Петров П. П."
    print(parse_description(test_notes))
