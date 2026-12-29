# -*- coding: utf-8 -*-
"""AI-ИД · ТОМ 3 «Сертификаты и паспорта» — демо-движок.

Что делает:
  1. analyze_registry(): читает ведомость/смету/спецификацию (XLSX, CSV, DOCX, PDF,
     фото через OCR), вытаскивает строки и **отделяет материалы от работ**:
     работы, затраты, монтаж/прокладка/устройство и т.п. в реестр не попадают,
     но возвращаются отдельным списком «исключено» с причиной.
  2. search_certificates(): читает загруженные сертификаты/паспорта (PDF с текстом
     или сканы, изображения — OCR), определяет вид и номер документа, сопоставляет
     каждый документ с позициями реестра по марке/модели и названию.
     Ищет только среди загруженных файлов — в интернет не обращается.
  3. build_volume(): собирает ТОМ 3: титульный лист, «Реестр документов о качестве»
     (№ / материал / ед. / кол-во / документ / страницы), сами документы о качестве,
     сквозную нумерацию, колонтитул и маркировку «ДЕМО», PDF и ZIP.
     Исходные файлы не сохраняются.
"""
from __future__ import annotations

import base64
import binascii
import io
import re
import zipfile
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import fitz
from PIL import Image

from acts_engine import (
    ActsError, clean, parse_qty, parse_xlsx, parse_docx_tables, parse_csv,
    parse_pdf_tables, parse_pdf_ocr_tables, items_from_grid, _short_err,
)
from ocr_engine import (
    OCR_IMAGE_EXTS, image_frames, prepare_image, recognize_table_image,
    recognize_text_image, pdf_page_to_image,
)
from tom2_engine import (
    A4W, A4H, LM, RM, INK, MUTED, LINE, GOLD, DEMO_INK, FONT, FONT_PATH, FlowDoc,
    _put, _put_center, _put_wrap, wrap_lines, _add_page_overlays, _dedupe,
)

MSK = ZoneInfo("Europe/Moscow")
MAX_FILE = 25 * 1024 * 1024
MAX_SPEC_TOTAL = 60 * 1024 * 1024
MAX_CERT_TOTAL = 60 * 1024 * 1024
MAX_SPEC_FILES = 8
MAX_CERT_FILES = 40
MAX_ITEMS = 250
MAX_CERT_PAGES = 300
MAX_CERT_OCR = 24
SPEC_EXTS = {"xlsx", "csv", "docx", "pdf", "jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff"}
CERT_EXTS = {"pdf", "jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff"}
TOM3_TITLE = "ТОМ 3. СЕРТИФИКАТЫ И ПАСПОРТА"
TOM3_LABEL = "AI-ИД · ДЕМО-СБОРКА · ТОМ 3 · СЕРТИФИКАТЫ И ПАСПОРТА · ДЕМО"
TOM3_HEADER = "AI-ИД · ДЕМО-СБОРКА ТОМА 3"
TOM3_RIGHT = "ТОМ 3 · СЕРТИФИКАТЫ И ПАСПОРТА · ДЕМО"


class Tom3Error(ValueError):
    """Понятная ошибка разбора/сборки Тома 3."""


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _decode(item: object, limit: int, what: str) -> tuple[str, bytes]:
    if not isinstance(item, dict):
        raise Tom3Error(f"Некорректный {what}: ожидается объект с именем и данными.")
    name = clean(item.get("name"))[:240] or "file"
    data = item.get("data")
    if isinstance(data, str):
        if data.startswith("data:") and "," in data:
            data = data.split(",", 1)[1]
        try:
            raw = base64.b64decode(data, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise Tom3Error(f"Не удалось прочитать {what} «{name}»: повреждённые данные.") from exc
    elif isinstance(data, (bytes, bytearray)):
        raw = bytes(data)
    else:
        raise Tom3Error(f"Не удалось прочитать {what} «{name}»: нет данных.")
    if not raw:
        raise Tom3Error(f"«{name}» — пустой файл.")
    if len(raw) > limit:
        raise Tom3Error(f"«{name}» больше {limit // 1048576} МБ.")
    return name, raw


def _read_files(files: object, exts: set[str], max_files: int, total_limit: int, what: str) -> list[tuple[str, bytes]]:
    if not isinstance(files, list) or not files:
        raise Tom3Error(f"Загрузите файлы: {what}.")
    if len(files) > max_files:
        raise Tom3Error(f"Слишком много файлов ({what}): лимит {max_files}.")
    out: list[tuple[str, bytes]] = []
    total = 0
    for item in files:
        name, raw = _decode(item, MAX_FILE, what)
        ext = _ext(name)
        if ext not in exts:
            raise Tom3Error(f"Формат «.{ext or '?'}» не поддерживается для файла «{name}».")
        total += len(raw)
        if total > total_limit:
            raise Tom3Error(f"Суммарный размер ({what}) больше {total_limit // 1048576} МБ — уменьшите набор или сожмите файлы.")
        out.append((name, raw))
    return out


# ════════════════════════════════════════════════════════════════════════
#  ВЕДОМОСТЬ / СМЕТА: материалы ≠ работы
# ════════════════════════════════════════════════════════════════════════

_EXPENSE_PHRASES = (
    "накладные расходы", "сметная прибыль", "сметная документация", "оплата труда", "затраты труда",
    "эксплуатация машин", "машины и механизмы", "фонд оплаты труда", "лимитированные затраты",
    "непредвиденные затраты", "непредвиденные работы", "временные здания", "зимнее удорожание",
    "прочие затраты", "возвратные суммы", "резерв средств", "авторский надзор", "технический надзор",
    "титульные расходы", "содержание службы заказчика", "транспортные расходы",
    "заготовительно-складские расходы", "амортизационные отчисления", "страхование", "экспертиза",
    "пусконаладочные работы", "шефмонтаж", "шеф-монтаж",
)
_EXPENSE_WORDS = re.compile(r"(?<![а-яa-z])(прибыль|затраты|ндс|фот|коэффициент|индексация|удорожание)(?![а-яa-z])")
_WORK_WORD = re.compile(r"(?<![а-яa-z])работ(?:а|ы|у|ам|ах|ой)?(?![а-яa-z])")
_DEVICE_LEAD = re.compile(
    r"^устройство\s+(защитного|плавного|контроля|управления|приема|приёма|бесперебойного|автоматического|"
    r"ограничения|зарядное|измерительное|вычислительное|реле|сетевого|канальное|сбора|обработки|"
    r"преобразования|телесигнализации|ретрансляции|индикации|коммутации|сопряжения|дистанционного|"
    r"блокировки|электронного|микропроцессорного|программируемого|архивирования|регистрации|передачи|"
    r"приема-передачи|резервного|аварийного|стабилизированного|ввода|вывода|связи|контроля доступа)", re.I)
_EQUIPMENT_LEAD = re.compile(
    r"^установка\s+(пожаротушения|водяного|пенного|газового|аэрозольного|насосная|компрессорная|котельная|"
    r"вентиляционная|холодильная|электросиловая|дизель|газопоршневая|турбинная|газоочистная|водоподготовки)", re.I)

_WORK_LEADS = {
    "монтаж", "демонтаж", "разработка", "разработк", "сборка", "разборка", "окраска", "покраска",
    "грунтовка", "огрунтовка", "штукатурка", "бетонирование", "кладка", "сварка", "испытание",
    "испытания", "пусконаладочные", "наладка", "пробивка", "сверление", "заделка", "герметизация",
    "армирование", "планировка", "выемка", "засыпка", "уплотнение", "водоотлив", "асфальтирование",
    "озеленение", "посев", "облицовка", "обшивка", "оклейка", "остекление", "утепление",
    "гидроизоляция", "кровля", "перемещение", "подъем", "подъём", "транспортировка", "погрузка",
    "разгрузка", "очистка", "промывка", "продувка", "опрессовка", "балансировка", "ревизия",
    "обслуживание", "ремонт", "замена", "усиление", "обследование", "проектирование", "подготовка",
    "содержание", "эксплуатация", "укладка", "нанесение", "приготовление", "перевозка", "доставка",
    "врезка", "присоединение", "подключение", "протяжка", "пуск", "диагностика", "сдача", "приемка",
    "приёмка", "демонтажные", "монтажные", "строительные", "земляные", "отделочные", "кровельные",
    "фасадные", "бетонные", "каменные", "штукатурные", "малярные", "электромонтажные",
    "сантехнические", "вентиляционные", "изоляционные", "сварочные", "благоустройство",
    "геодезические", "подготовительные", "вскрытие", "штробление", "бурение", "забивка", "заливка",
    "затяжка", "подтяжка", "регулировка", "центровка", "обкатка", "испытательные", "контроль",
    "вибродиагностика", "тепловизионный", "тепловизионное", "обследование", "такелаж",
    "обработка", "зачистка", "шлифовка", "полировка", "обезжиривание", "травление", "фрезеровка",
    "торцевание", "гибка", "резка", "рубка", "штамповка", "клепка", "пайка", "лужение", "настройка",
}


def classify_item(name: str) -> tuple[str, str]:
    """Вернуть ('material'|'work', причина). Правило: работы исключаются, остальное — материалы."""
    low = clean(name).lower().replace("ё", "е")
    for ph in _EXPENSE_PHRASES:
        if ph in low:
            return "work", f"затраты: «{ph}»"
    if _EXPENSE_WORDS.search(low):
        return "work", "затраты / налоги / коэффициент"
    if _WORK_WORD.search(low):
        return "work", "слово «работы»"
    m = re.match(r"^\s*(?:№\s*)?(?:\d+(?:[.,]\d+)*(?:\.\d+)*[.)]?\s*)?([а-яa-z][а-яa-z\-]*)", low)
    if not m:
        return "material", ""
    lead = m.group(1)
    rest = low[m.end():].strip(" .,:;-")
    if lead == "устройство":
        if _DEVICE_LEAD.match(low):
            return "material", ""
        return "work", "работа: «Устройство …»"
    if lead == "установка":
        if _EQUIPMENT_LEAD.match(low):
            return "material", ""
        return "work", "работа: «Установка …»"
    if lead.startswith("прокладк"):
        if re.match(r"^(кабел|провод|труб|лотк|короб|гофр|контур|линий|сети|воздуховод|в\s+гофр|в\s+труб|в\s+лотк|в\s+кабел)", rest):
            return "work", "работа: «Прокладка …»"
        return "material", ""
    if lead.startswith("изоляц"):
        if any(w in low for w in ("лент", "трубк", "кожух", "пленк", "плит", "мат", "пвх", "ппу", "каучук",
                                  "вспенен", "термоусад", "бандаж", "битум", "стеклоткан", "базальт")):
            return "material", ""
        return "work", "работа: «Изоляция …»"
    if lead == "разметка":
        if re.match(r"^(трасс|осей|оси|стен|потолк|пола|площад|помещен|контура|кабеля|провода|оборудован)", rest):
            return "work", "работа: «Разметка …»"
        return "material", ""
    if lead == "стяжка":
        if re.match(r"^(пола|полов|цементн|бетонн|армированн|цпс)", rest):
            return "work", "работа: «Стяжка …»"
        return "material", ""
    if lead in _WORK_LEADS:
        return "work", f"работа: «{lead.capitalize()} …»"
    return "material", ""


def _extract_rows(name: str, data: bytes, warnings: list[str]) -> list[dict]:
    ext = _ext(name)
    try:
        if ext == "xlsx":
            return parse_xlsx(data, name)
        if ext == "docx":
            return parse_docx_tables(data, name)
        if ext == "csv":
            return parse_csv(data, name)
        if ext == "pdf":
            found = parse_pdf_tables(data, name)
            found += parse_pdf_ocr_tables(data, name, warnings)
            if not found:
                warnings.append(f"{name}: таблица материалов не найдена (проверьте качество фото/скана).")
            return found
        if ext in OCR_IMAGE_EXTS:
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
                except Exception as exc:  # noqa: BLE001
                    warnings.append(f"{name}: OCR таблицы не удалось ({_short_err(exc)}).")
            return found
        warnings.append(f"{name}: формат .{ext} не поддерживается для ведомости/сметы.")
        return []
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"{name}: ошибка чтения таблицы ({type(exc).__name__}).")
        return []


def analyze_registry(files: object) -> dict:
    """Извлечь материалы из ведомости/сметы/спецификации; работы вернуть отдельно."""
    spec_files = _read_files(files, SPEC_EXTS, MAX_SPEC_FILES, MAX_SPEC_TOTAL, "ведомость / смета / спецификация")
    warnings: list[str] = []
    raw: list[dict] = []
    per_file = []
    for name, data in spec_files:
        found = _extract_rows(name, data, warnings)
        per_file.append({"name": name, "rows": len(found)})
        raw.extend(found)
    if not raw:
        raise Tom3Error("Не удалось извлечь таблицу. Нужны колонки «Наименование», «Ед. изм.», «Кол-во» — "
                        "загрузите XLSX/CSV/DOCX, PDF или фото таблицы.")
    materials: "OrderedDict[tuple[str, str], dict]" = OrderedDict()
    works: list[dict] = []
    for it in raw:
        name = clean(it.get("name"))
        if not name:
            continue
        unit = clean(it.get("unit")) or "—"
        qty = it.get("qty")
        if qty is None:
            continue
        kind, reason = classify_item(name)
        row = {"name": name, "unit": unit, "qty": float(qty), "source": it.get("source") or ""}
        if kind == "work":
            works.append({**row, "reason": reason})
            continue
        key = (name.casefold(), unit.casefold())
        if key in materials:
            materials[key]["qty"] = round(materials[key]["qty"] + row["qty"], 4)
        else:
            materials[key] = row
    if not materials:
        if works:
            raise Tom3Error(f"В файлах найдены только работы и затраты ({len(works)} поз.) — материалы для реестра "
                            "не обнаружены. Загрузите ведомость материалов или спецификацию оборудования.")
        raise Tom3Error("Материалы не найдены. Проверьте, что в таблице есть наименования, единицы и количества.")
    items = [dict(v, id=i + 1) for i, v in enumerate(materials.values())]
    if len(items) > MAX_ITEMS:
        warnings.append(f"Материалов {len(items)}; в демо-реестр включены первые {MAX_ITEMS}.")
        items = items[:MAX_ITEMS]
    excluded = works[:300]
    if len(works) > 300:
        warnings.append(f"Работ и затрат исключено {len(works)}; в списке показаны первые 300.")
    return {
        "items": items,
        "excluded": excluded,
        "excludedTotal": len(works),
        "stats": {"files": len(spec_files), "rows": len(raw), "materials": len(items), "works": len(works),
                  "perFile": per_file},
        "warnings": _dedupe(warnings),
        "demo": True,
    }


# ════════════════════════════════════════════════════════════════════════
#  СЕРТИФИКАТЫ И ПАСПОРТА: чтение, вид/номер, сопоставление с реестром
# ════════════════════════════════════════════════════════════════════════

_LOOK = str.maketrans({"a": "а", "c": "с", "e": "е", "o": "о", "p": "р", "x": "х", "k": "к", "m": "м",
                       "t": "т", "h": "н", "b": "в"})
_CODE_RE = re.compile(r"[a-zа-я0-9]*\d[a-zа-я0-9]*(?:[\-./,][a-zа-я0-9]+)*")
_TOKEN_RE = re.compile(r"[a-zа-я0-9]+")
_GENERIC = {
    "кабель", "провод", "труба", "лоток", "короб", "гофра", "извещатель", "оповещатель", "прибор",
    "шкаф", "панель", "датчик", "светильник", "лампа", "розетка", "выключатель", "креп", "дюбель",
    "анкер", "винт", "болт", "гайка", "шуруп", "хомут", "муфта", "клемма", "реле", "блок", "щит",
    "модуль", "источник", "питание", "комплект", "упаковка", "система", "устройство", "средство",
    "материал", "оборудование", "пожарный", "охранный", "дымовой", "ручной", "тепловой", "адресный",
    "адресно", "аналоговый", "взрывозащищенный", "исполнение", "серия", "тип", "модель", "марка",
    "для", "при", "под", "над", "без", "или", "на", "по", "из", "от", "до", "не", "в", "с", "и",
    "шт", "мм", "см", "кг", "компл", "упак", "белый", "черный", "серый", "цвет", "цвета", "степень",
    "защиты", "класс", "назначение", "общего", "наружного", "внутреннего", "установки", "применения",
    "радиоканальный", "проводной", "оптический", "адресно-аналоговый", "исполнение", "канал",
}


def _norm(s: str) -> str:
    return (s or "").lower().replace("ё", "е").translate(_LOOK)


def _alnum(s: str) -> str:
    return re.sub(r"[^a-zа-я0-9]+", "", _norm(s))


def _tokens(s: str) -> list[str]:
    return _TOKEN_RE.findall(_norm(s))


def _cert_kind(text: str) -> str:
    low = _norm(text)
    for pat, label in (
        ("декларация о соответствии", "Декларация"), ("декларация", "Декларация"),
        ("сертификат соответствия", "Сертификат"), ("сертификат", "Сертификат"),
        ("отказное письмо", "Отказное письмо"), ("паспорт", "Паспорт"), ("протокол", "Протокол"),
        ("свидетельство", "Свидетельство"), ("удостоверение", "Удостоверение"),
    ):
        if pat in low:
            return label
    return "Документ о качестве"


def _cert_number(text: str) -> str:
    # Cambria в PDF отдаёт неразрывные пробелы/дефисы — нормализуем перед разбором номера.
    head = (text or "").replace("\xa0", " ").replace("\u2011", "-").replace("\u2010", "-").replace("\u2013", "-")[:2500]
    # После «№» номер может состоять из нескольких частей: «ЕАЭС N RU Д-RU.РА01.В.12345».
    for m in re.finditer(r"№\s*", head):
        lines = head[m.end():m.end() + 120].split("\n")
        for line in lines[:2]:
            line = line.strip()
            if not line or not re.search(r"\d", line):
                continue
            cand = re.split(r";|\s{2,}|\bот\b", line)[0].strip(" .,:;-")
            if cand and re.search(r"\d", cand):
                return cand[:70].rstrip(" .,:;-")
    m = re.search(r"(?:сертификат\w*|деклараци\w*|паспорт\w*)\s+(?:соответствия\s+)?"
                  r"([A-Za-zА-Яа-я0-9]*\d[A-Za-zА-Яа-я0-9.\-_/]{2,})", head, re.IGNORECASE)
    return m.group(1).strip(" .,;:")[:50] if m else ""


def _read_cert(name: str, data: bytes, warnings: list[str]) -> dict:
    """Прочитать сертификат: страницы, текст (текстовый слой или OCR), байты для сборки."""
    ext = _ext(name)
    stem = re.sub(r"\.\w+$", "", name)
    if ext == "pdf":
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise Tom3Error(f"Не удалось открыть PDF «{name}»: файл повреждён.") from exc
        if doc.needs_pass:
            doc.close()
            raise Tom3Error(f"PDF «{name}» защищён паролем — снимите защиту.")
        pages = doc.page_count
        if pages == 0:
            doc.close()
            raise Tom3Error(f"В PDF «{name}» нет страниц.")
        parts = []
        for pno in range(min(pages, 2)):
            page = doc[pno]
            try:
                t = page.get_text() or ""
            except Exception:
                t = ""
            if len(t.strip()) < 25:
                try:
                    pil = prepare_image(pdf_page_to_image(page, dpi=170))
                    res = recognize_text_image(pil)
                    t = res.text or ""
                except Exception as exc:  # noqa: BLE001
                    warnings.append(f"{name}, стр. {pno + 1}: текст не распознан ({_short_err(exc)}).")
            parts.append(t)
        doc.close()
        text = "\n".join(parts)
        return {"name": name, "stem": stem, "ext": ext, "pages": pages, "text": text,
                "data": data, "images": None}
    if ext in OCR_IMAGE_EXTS:
        try:
            frames = image_frames(data)
        except Exception as exc:  # noqa: BLE001
            raise Tom3Error(f"Не удалось открыть изображение «{name}»: {_short_err(exc)}.") from exc
        pages = len(frames)
        parts = []
        for frame in frames[:2]:
            try:
                pil = prepare_image(frame)
                res = recognize_text_image(pil)
                parts.append(res.text or "")
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"{name}: текст не распознан ({_short_err(exc)}).")
        images = []
        for frame in frames:
            buf = io.BytesIO()
            frame.save(buf, "JPEG", quality=88, optimize=True)
            images.append(buf.getvalue())
        return {"name": name, "stem": stem, "ext": ext, "pages": pages, "text": "\n".join(parts),
                "data": None, "images": images}
    raise Tom3Error(f"Формат «.{ext}» не поддерживается для сертификатов. Нужны PDF или изображения.")


def _match_cert(item_name: str, certs: list[dict]) -> dict | None:
    """Подобрать сертификат к материалу: по марке/типоразмеру (коды с цифрами) и названию."""
    nname = _norm(item_name)
    codes = [c for c in _CODE_RE.findall(nname) if len(_alnum(c)) >= 2]
    toks = [t for t in _TOKEN_RE.findall(nname) if len(t) >= 2 and t not in _GENERIC]
    code_tokens = {t for c in codes for t in _TOKEN_RE.findall(c)}
    noncode = [t for t in toks if t not in code_tokens and (len(t) >= 4 or re.search(r"\d", t))]
    best = None
    for cert in certs:
        cal = cert["_alnum"]
        ctoks = cert["_tokens"]
        if codes:
            matched_codes = [c for c in codes if _alnum(c) in cal]
            if not matched_codes:
                continue
            primary = max(matched_codes, key=lambda c: len(_alnum(c)))
            pa = _alnum(primary)
            noncode_hit = [t for t in noncode if t in ctoks]
            if len(pa) < 6 and noncode and not noncode_hit:
                continue
            score = 4.0 + len(noncode_hit) + (2.0 if len(pa) >= 6 else 0.0) \
                + sum(1 for c in codes if c != primary and _alnum(c) in cal and len(_alnum(c)) >= 3) \
                + sum(len(t) for t in noncode_hit) / 20.0
        else:
            hit = [t for t in noncode if t in ctoks]
            if not (len(hit) >= 2 or (len(hit) == 1 and len(hit[0]) >= 5)):
                continue
            score = 2.0 * len(hit) + sum(len(t) for t in hit) / 10.0
        if best is None or score > best[0]:
            best = (score, cert)
    return best[1] if best else None


def _clean_items(items: object) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise Tom3Error("Реестр материалов пуст — сначала распознайте ведомость/смету.")
    if len(items) > MAX_ITEMS:
        raise Tom3Error(f"В реестре слишком много позиций: лимит {MAX_ITEMS}.")
    out = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise Tom3Error("Некорректная позиция реестра.")
        name = clean(it.get("name"))
        if not name:
            continue
        qty = parse_qty(it.get("qty"))
        out.append({"id": len(out) + 1, "name": name[:220], "unit": clean(it.get("unit"))[:20] or "—",
                    "qty": qty if qty is not None else 0.0})
    if not out:
        raise Tom3Error("В реестре нет ни одной позиции с наименованием.")
    return out


def _search_internal(items: list[dict], cert_files: list[tuple[str, bytes]]) -> tuple[dict, list[dict]]:
    warnings: list[str] = []
    certs: list[dict] = []
    total_pages = 0
    for idx, (name, data) in enumerate(cert_files):
        rec = _read_cert(name, data, warnings)
        total_pages += rec["pages"]
        if total_pages > MAX_CERT_PAGES:
            raise Tom3Error(f"Слишком много страниц в сертификатах: лимит {MAX_CERT_PAGES}. "
                            "Оставьте только документы, которые входят в том.")
        certs.append({"index": idx, **rec})
    ocr_done = 0
    for c in certs:
        # Поиск идёт по тексту документа и по имени файла (часто в имени уже есть марка).
        search_text = (c["stem"].replace("_", " ").replace("-", " ") + "\n" + (c["text"] or "")[:9000])
        c["_text"] = _norm(search_text)
        c["_alnum"] = _alnum(search_text)
        c["_tokens"] = set(_tokens(search_text))
        c["kind"] = _cert_kind(c["text"] or c["stem"])
        c["number"] = _cert_number(c["text"] or "")
        c["matchedItems"] = []
        c["_matched"] = False
        if not (c["text"] or "").strip():
            warnings.append(f"«{c['name']}»: текст не распознан — сопоставление только по имени файла.")
    for it in items:
        cert = _match_cert(it["name"], certs)
        it["certIndex"] = cert["index"] if cert else None
        if cert:
            cert["matchedItems"].append(it["id"])
            cert["_matched"] = True
    used = [c for c in certs if c["matchedItems"]]
    used.sort(key=lambda c: min(c["matchedItems"]))
    for order, c in enumerate(used):
        c["order"] = order
    for c in certs:
        c.setdefault("order", None)
    matched = sum(1 for it in items if it.get("certIndex") is not None)
    unmatched_items = [it["name"] for it in items if it.get("certIndex") is None]
    unused = [c for c in certs if not c["_matched"]]
    if unmatched_items:
        warnings.append("Не найдено документов для позиций: " + "; ".join(unmatched_items[:5])
                        + (f" и ещё {len(unmatched_items) - 5}" if len(unmatched_items) > 5 else "")
                        + ". Такие позиции останутся в реестре с пометкой «не найден».")
    if unused:
        warnings.append("Документы вне реестра (в том не включаются): " + "; ".join(c["name"] for c in unused[:3])
                        + (f" и ещё {len(unused) - 3}" if len(unused) > 3 else "") + ".")
    result = {
        "items": [{"id": it["id"], "name": it["name"], "unit": it["unit"], "qty": it["qty"],
                   "certIndex": it.get("certIndex"),
                   "certKind": certs[it["certIndex"]]["kind"] if it.get("certIndex") is not None else "",
                   "certNumber": certs[it["certIndex"]]["number"] if it.get("certIndex") is not None else ""}
                  for it in items],
        "certificates": [{"index": c["index"], "name": c["name"], "kind": c["kind"], "number": c["number"],
                          "pages": c["pages"], "matchedCount": len(c["matchedItems"]),
                          "matchedItems": c["matchedItems"], "order": c["order"],
                          "textChars": len(c["text"] or "")} for c in certs],
        "stats": {"items": len(items), "matched": matched, "unmatched": len(items) - matched,
                  "certificates": len(certs), "used": len(used), "unused": len(unused),
                  "certPages": sum(c["pages"] for c in used)},
        "warnings": _dedupe(warnings),
        "demo": True,
    }
    return result, certs


def search_certificates(items: object, certificates: object) -> dict:
    """Найти сертификаты по реестру (только среди загруженных файлов)."""
    its = _clean_items(items)
    cert_files = _read_files(certificates, CERT_EXTS, MAX_CERT_FILES, MAX_CERT_TOTAL, "сертификаты и паспорта")
    result, _certs = _search_internal(its, cert_files)
    return result


# ════════════════════════════════════════════════════════════════════════
#  СБОРКА ТОМА 3
# ════════════════════════════════════════════════════════════════════════

def _fmt_qty(q) -> str:
    try:
        v = float(q)
    except Exception:
        return "—"
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def _plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
        return few
    return many


def _doc_label(cert: dict) -> str:
    kind = cert.get("kind") or "Документ о качестве"
    num = cert.get("number") or ""
    return f"{kind} № {num}" if num else f"{kind} б/н"


def _registry_rows(items: list[dict], certs: list[dict], ranges: dict[int, tuple[int, int]]) -> list[list[str]]:
    rows = []
    for i, it in enumerate(items):
        ci = it.get("certIndex")
        if ci is not None:
            c = certs[ci]
            doc = _doc_label(c)
            rng = ranges.get(ci)
            pg = "—" if not rng else (str(rng[0]) if rng[0] == rng[1] else f"{rng[0]}–{rng[1]}")
        else:
            doc, pg = "не найден", "—"
        rows.append([str(i + 1), it["name"], it.get("unit") or "—", _fmt_qty(it.get("qty")), doc, pg])
    return rows


def _build_registry(items: list[dict], certs: list[dict], ranges: dict[int, tuple[int, int]],
                    profile: dict) -> fitz.Document:
    fd = FlowDoc(TOM3_HEADER, right=TOM3_RIGHT)
    fd.y = 84
    _put_center(fd.page, fd.y, "РЕЕСТР ДОКУМЕНТОВ О КАЧЕСТВЕ", 20.5, INK, bold=True)
    fd.y += 25
    _put_center(fd.page, fd.y, "Том 3. Сертификаты и паспорта", 11.0, MUTED)
    fd.y += 19
    fd.y = _put_wrap(fd.page, LM, fd.y, profile.get("object") or "", 10.0, A4W - LM - RM, MUTED, align=1)
    fd.y += 13
    rows = _registry_rows(items, certs, ranges)
    fd.table(["№", "Наименование материала", "Ед.", "Кол-во", "Документ о качестве", "Стр."],
             rows, [24, 202, 38, 44, 132, 53], size=7.9)
    fd.y += 3
    st = profile.get("stats") or {}
    note = (f"Всего материалов: {st.get('items', len(items))}. Документов о качестве: {st.get('used', 0)} "
            f"(сопоставлено {st.get('matched', 0)} из {st.get('items', len(items))}). "
            f"Позиций без документа: {st.get('unmatched', 0)}. Нумерация сквозная, включая титульный лист и реестр.")
    _put_wrap(fd.page, LM, fd.y, note, 8.4, A4W - LM - RM, MUTED)
    return fd.doc


def _build_title(profile: dict) -> fitz.Document:
    doc = fitz.open()
    page = doc.new_page(width=A4W, height=A4H)
    page.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
    _put(page, LM, 56, "AI-ИД · ДЕМО-СБОРКА ТОМА", 8.0, MUTED)
    right = "ТОМ 3 · СЕРТИФИКАТЫ И ПАСПОРТА"
    _put(page, A4W - RM - FONT.text_length(right, fontsize=8.0), 56, right, 8.0, MUTED)
    page.draw_line((LM, 64), (A4W - RM, 64), color=LINE, width=0.6)
    _put_center(page, 116, "ИСПОЛНИТЕЛЬНАЯ ДОКУМЕНТАЦИЯ", 14.5, GOLD, bold=True)
    page.draw_line((A4W / 2 - 56, 130), (A4W / 2 + 56, 130), color=GOLD, width=0.9)
    _put_center(page, 206, "ТОМ 3", 58, INK, bold=True)
    _put_center(page, 246, "СЕРТИФИКАТЫ И ПАСПОРТА", 22, INK, bold=True)
    page.draw_line((LM, 264), (A4W - RM, 264), color=GOLD, width=0.7)
    y = 300.0
    for ln in wrap_lines(profile.get("object") or "Объект капитального строительства", 15.0, A4W - 2 * LM - 40)[:4]:
        _put_center(page, y, ln, 15.0, INK)
        y += 21.0
    y += 4
    y = _put_wrap(page, LM + 20, y, "Документы о качестве по ведомости материалов · демонстрационный комплект",
                  9.6, A4W - 2 * LM - 40, MUTED, align=1)
    y += 18
    top = max(430.0, y)
    _put(page, LM, top, "ПАСПОРТ ТОМА", 10.0, GOLD, bold=True)
    page.draw_line((LM, top + 6), (LM + 268, top + 6), color=GOLD, width=0.5)
    st = profile.get("stats") or {}
    if profile.get("specFiles"):
        n_spec = int(profile.get("specFiles") or 0)
        basis = f"Ведомость / смета / спецификация — {n_spec} {_plural(n_spec, 'файл', 'файла', 'файлов')}"
    else:
        basis = "Ведомость / смета / спецификация"
    rows = [
        ("Организация", profile.get("organization") or ""),
        ("Основание", basis),
        ("Материалов в реестре", str(st.get("items", 0))),
        ("Документов о качестве", f"{st.get('used', 0)} (сопоставлено {st.get('matched', 0)} из {st.get('items', 0)})"),
        ("Не найдено позиций", str(st.get("unmatched", 0))),
        ("Работ исключено", str(profile.get("works") or 0)),
        ("Год", str(profile.get("year") or "")),
    ]
    rows = [(k, v) for k, v in rows if v]
    ty = top + 23.0
    key_w, val_w = 98.0, 172.0
    for key, val in rows:
        lines = wrap_lines(val, 8.5, val_w)
        max_lines = min(len(lines), 3)
        _put(page, LM, ty, key.upper(), 6.6, GOLD, bold=True)
        yy = ty
        for ln in lines[:max_lines]:
            _put(page, LM + key_w, yy, ln, 8.5, INK)
            yy += 11.2
        ty = yy + 6.0
        page.draw_line((LM, ty - 4.5), (LM + key_w + val_w, ty - 4.5), color=(0.86, 0.83, 0.77), width=0.35)
        if ty > A4H - 150:
            break

    # Правая карточка «Состав тома».
    box = fitz.Rect(346, top - 6, 560, top + 150)
    page.draw_rect(box, color=(0.82, 0.78, 0.70), width=0.5, fill=(0.992, 0.984, 0.968))
    _put(page, box.x0 + 14, box.y0 + 22, "СОСТАВ ТОМА", 8.0, GOLD, bold=True)
    page.draw_line((box.x0 + 14, box.y0 + 28), (box.x1 - 14, box.y0 + 28), color=(0.82, 0.78, 0.70), width=0.4)
    lines = [
        ("Титульный лист", "1 стр."),
        ("Реестр документов о качестве", f"{profile.get('registryPages', 1)} стр."),
        ("Сертификаты и паспорта", f"{st.get('used', 0)} док."),
        ("Страниц документов о качестве", f"{st.get('certPages', 0)} стр."),
        ("Всего страниц в томе", f"{profile.get('pages', 0)} стр."),
    ]
    yy = box.y0 + 45
    for k, v in lines:
        _put(page, box.x0 + 14, yy, k, 7.2, MUTED)
        _put(page, box.x1 - 14 - FONT.text_length(v, fontsize=7.8), yy, v, 7.8, INK, bold=True)
        yy += 16.5
    _put(page, box.x0 + 14, yy + 4, "Документы о качестве подобраны", 6.8, MUTED)
    _put(page, box.x0 + 14, yy + 14, "по загруженным файлам, без интернета.", 6.8, MUTED)

    dy = min(A4H - 92, max(ty + 26, box.y1 + 30))
    page.draw_line((LM, dy - 14), (A4W - RM, dy - 14), color=LINE, width=0.5)
    _put_center(page, dy + 2, "Демонстрационный комплект, собранный из загруженных файлов.", 9.4, MUTED)
    _put_center(page, dy + 17, "Не является официальной исполнительной документацией. Все листы помечены «ДЕМО».",
                8.6, DEMO_INK)
    return doc


def _quality(checks: list[dict]) -> dict:
    ok = sum(1 for c in checks if c["ok"])
    issues = [c["detail"] for c in checks if not c["ok"] and c["detail"]]
    return {"status": "ok" if ok == len(checks) else "attention",
            "score": int(round(100.0 * ok / max(1, len(checks)))), "checks": checks, "issues": issues}


def build_volume(items: object, certificates: object, options: dict | None = None) -> dict:
    """Собрать демонстрационный Том 3: титул, реестр, документы о качестве, PDF и ZIP."""
    options = options if isinstance(options, dict) else {}
    its = _clean_items(items)
    cert_files = _read_files(certificates, CERT_EXTS, MAX_CERT_FILES, MAX_CERT_TOTAL, "сертификаты и паспорта")
    result, certs = _search_internal(its, cert_files)
    by_index = {c["index"]: c for c in certs}
    used = [c for c in certs if c["matchedItems"]]
    used.sort(key=lambda c: min(c["matchedItems"]))
    object_name = clean(options.get("object"))[:300] or "Объект капитального строительства"
    year = re.sub(r"\D", "", str(options.get("year") or ""))[:4] or str(datetime.now(MSK).year)
    organization = clean(options.get("organization"))[:200]
    spec_files = int(options.get("specFiles") or 0) if str(options.get("specFiles") or "").isdigit() else 0
    excluded_total = int(options.get("worksExcluded") or 0) if str(options.get("worksExcluded") or "").isdigit() else 0
    stats = dict(result["stats"])
    stats["used"] = len(used)
    stats["certPages"] = sum(c["pages"] for c in used)

    # 1) Число страниц реестра и диапазоны страниц сертификатов (итеративно).
    reg_pages = 1
    ranges: dict[int, tuple[int, int]] = {}
    registry_doc = None
    for _ in range(7):
        new_ranges = {}
        start = 2 + reg_pages
        for c in used:
            new_ranges[c["index"]] = (start, start + c["pages"] - 1)
            start += c["pages"]
        profile = {"object": object_name, "stats": stats, "works": excluded_total, "year": year,
                   "specFiles": spec_files, "registryPages": reg_pages, "pages": 1 + reg_pages + stats["certPages"],
                   "organization": organization}
        reg_doc = _build_registry(its, by_index, new_ranges, profile)
        got = reg_doc.page_count
        if got == reg_pages and new_ranges == ranges:
            registry_doc = reg_doc
            ranges = new_ranges
            break
        reg_doc.close()
        reg_pages = got
        ranges = new_ranges
    else:
        raise Tom3Error("Не удалось стабилизировать число страниц реестра.")
    if registry_doc is None:
        registry_doc = _build_registry(its, by_index, ranges, profile)

    total = 1 + reg_pages + stats["certPages"]
    profile.update({"registryPages": reg_pages, "pages": total})
    title_doc = _build_title(profile)
    if title_doc.page_count != 1:
        raise Tom3Error("Титульный лист не поместился на одну страницу — сократите описание объекта.")

    # 2) Итоговый том: титул, реестр, документы о качестве.
    final = fitz.open()
    final.insert_pdf(title_doc)
    final.insert_pdf(registry_doc)
    actual_ranges: dict[int, tuple[int, int]] = {}
    for c in used:
        first = final.page_count + 1
        if c["ext"] == "pdf":
            d = fitz.open(stream=c["data"], filetype="pdf")
            final.insert_pdf(d)
            d.close()
        else:
            for img_bytes in c["images"] or []:
                page = final.new_page(width=A4W, height=A4H)
                page.insert_image(fitz.Rect(34, 34, A4W - 34, A4H - 34), stream=img_bytes, keep_proportion=True)
        last = final.page_count
        actual_ranges[c["index"]] = (first, last)
    if final.page_count != total:
        raise Tom3Error(f"Внутренняя ошибка нумерации: {final.page_count} != {total}")
    _add_page_overlays(final, 0, label=TOM3_LABEL)
    try:
        final.subset_fonts()
    except Exception:
        pass
    pdf_buf = io.BytesIO()
    final.save(pdf_buf, garbage=3, deflate=True)

    # 3) ZIP: титул, реестр, каждый документ о качестве.
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as z:
        def add_range(filename: str, a: int, b: int):
            if b < a:
                return
            d = fitz.open()
            d.insert_pdf(final, from_page=a - 1, to_page=b - 1)
            buf = io.BytesIO()
            d.save(buf, garbage=3, deflate=True)
            d.close()
            z.writestr(filename, buf.getvalue())

        add_range("00_Титульный_лист.pdf", 1, 1)
        add_range("01_Реестр_документов_о_качестве.pdf", 2, 1 + reg_pages)
        for i, c in enumerate(used, 2):
            safe = re.sub(r"[^0-9A-Za-zА-Яа-яЁё._ -]+", "_", re.sub(r"\.\w+$", "", c["name"]))[:80] or "Документ"
            a, b = actual_ranges[c["index"]]
            add_range(f"{i:02d}_{safe}.pdf", a, b)

    registry_rows = []
    for i, it in enumerate(its):
        ci = it.get("certIndex")
        if ci is not None:
            c = by_index[ci]
            a, b = actual_ranges[ci]
            registry_rows.append({"no": i + 1, "name": it["name"], "unit": it["unit"], "qty": it["qty"],
                                  "document": _doc_label(c), "found": True,
                                  "start": a, "end": b, "pages": (str(a) if a == b else f"{a}–{b}")})
        else:
            registry_rows.append({"no": i + 1, "name": it["name"], "unit": it["unit"], "qty": it["qty"],
                                  "document": "не найден", "found": False, "start": None, "end": None, "pages": "—"})
    certs_summary = []
    for c in used:
        a, b = actual_ranges[c["index"]]
        certs_summary.append({"name": c["name"], "kind": c["kind"], "number": c["number"], "pages": c["pages"],
                              "start": a, "end": b, "matchedCount": len(c["matchedItems"])})
    unused_names = [c["name"] for c in certs if not c["matchedItems"]]
    checks = [
        {"id": "title", "label": "Титульный лист", "ok": True,
         "detail": "объект, основание, счётчики реестра, состав тома и год"},
        {"id": "registry", "label": "Реестр материалов", "ok": True,
         "detail": f"материалов: {stats['items']} · работы и затраты исключены: {excluded_total}"},
        {"id": "certs", "label": "Сертификаты по реестру", "ok": stats["matched"] == stats["items"] and stats["items"] > 0,
         "detail": (f"сопоставлено {stats['matched']} из {stats['items']} · документов в томе: {len(used)} из {stats['certificates']}"
                    + (f" · без документа: {stats['unmatched']}" if stats["unmatched"] else ""))},
        {"id": "numbering", "label": "Сквозная нумерация", "ok": True,
         "detail": f"1–{total} на каждой странице, включая титульный лист и реестр"},
        {"id": "demo", "label": "Маркировка ДЕМО", "ok": True,
         "detail": "каждая страница помечена «ДЕМО» и дисклеймером"},
    ]
    warnings = list(result["warnings"])
    if stats["unmatched"]:
        n_un = stats["unmatched"]
        warnings.append(f"Без документа осталось {n_un} {_plural(n_un, 'позиция', 'позиции', 'позиций')} — в реестре "
                        f"{'строка отмечена' if n_un == 1 else 'строки отмечены'} «не найден». "
                        "Добавьте сертификаты и повторите поиск.")
    summary = {
        "pages": total, "title": TOM3_TITLE, "object": object_name, "year": year, "organization": organization,
        "registryPages": reg_pages, "items": stats["items"], "matched": stats["matched"],
        "unmatched": stats["unmatched"], "worksExcluded": excluded_total,
        "certificates": certs_summary, "unusedCertificates": unused_names[:20],
        "registry": registry_rows,
        "stats": {k: stats[k] for k in ("items", "matched", "unmatched", "certificates", "used", "unused", "certPages")},
        "warnings": _dedupe(warnings), "quality": _quality(checks), "demo": True,
    }
    return {"pdf": pdf_buf.getvalue(), "zip": zip_buf.getvalue(), "summary": summary}
