# -*- coding: utf-8 -*-
"""OCR для фото и сканов ТОМ 1.

Два взаимодополняющих движка:
  * Tesseract (rus+eng) — текст и реквизиты (после выравнивания и кропа);
  * EasyOCR (ru+en, CPU) — таблицы ведомостей: боксы слов позволяют
    восстановить строки и колонки «Наименование / Ед. изм. / Кол-во».

Перед распознаванием изображение поворачивается по EXIF, выравнивается
по наклону, обрезается по содержимому и масштабируется до читаемого
размера. Если основной движок недоступен или дал пустой результат,
используется резервный. Исходные файлы не сохраняются.
"""
from __future__ import annotations

import io
import hashlib
import os
import re
import shutil
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

BASE_DIR = Path(__file__).resolve().parent
TESSDATA_DIR = BASE_DIR / "tessdata"
OCR_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "tif", "tiff", "bmp"}

_INIT_LOCK = threading.Lock()
_READ_LOCK = threading.Lock()
_EASY_READER = None
_EASY_TRIED = False
_EASY_ERROR = ""
_PYTESSERACT = None

# Кэш результатов OCR в памяти (только тексты/строки, без исходных файлов):
# повторное распознавание того же изображения (повторная сборка, поиск → сборка
# в ТОМ 3) занимает миллисекунды. Ключ — контрольная сумма пикселей.
_RESULT_CACHE_LOCK = threading.Lock()
_RESULT_CACHE: "OrderedDict[str, OcrResult]" = OrderedDict()
_RESULT_CACHE_MAX = 48


class OcrError(RuntimeError):
    """Понятная ошибка OCR."""


@dataclass
class OcrResult:
    text: str = ""
    rows: list[list[str]] = field(default_factory=list)
    engine: str = ""
    confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)


# ───────────────────────────── изображения ─────────────────────────────
def image_frames(data: bytes) -> list[Image.Image]:
    """Кадры изображения (для TIFF — все разумные страницы), RGB, с EXIF."""
    try:
        im = Image.open(io.BytesIO(data))
    except Exception as exc:
        raise OcrError("не удалось открыть изображение") from exc
    frames: list[Image.Image] = []
    n = min(int(getattr(im, "n_frames", 1) or 1), 8)
    for i in range(n):
        try:
            im.seek(i)
        except Exception:
            break
        frame = ImageOps.exif_transpose(im.copy())
        frames.append(frame.convert("RGB"))
    if not frames:
        raise OcrError("в изображении нет кадров")
    return frames


def prepare_image(im: Image.Image) -> Image.Image:
    """Выровнять и кадрировать документ, увеличить мелкий кадр до читаемого."""
    import cv2

    arr = np.asarray(im.convert("RGB"))
    h, w = arr.shape[:2]
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)

    # 1) Оценка наклона по тёмным пикселям (текст и линии таблицы).
    small_scale = min(1.0, 1400.0 / max(h, w))
    small = cv2.resize(gray, (max(1, int(w * small_scale)), max(1, int(h * small_scale)))) if small_scale < 1 else gray
    blur = cv2.GaussianBlur(small, (3, 3), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ys, xs = np.where(mask > 0)
    angle = 0.0
    if len(xs) >= 200:
        pts = np.column_stack([xs, ys]).astype(np.float32)
        angle = float(cv2.minAreaRect(pts)[-1])
        while angle <= -45:
            angle += 90
        while angle > 45:
            angle -= 90
        # Большие углы — уже не «наклон фото», а поворот листа; не трогаем.
        if not (0.2 <= abs(angle) <= 12.0):
            angle = 0.0
    if angle:
        m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        arr = cv2.warpAffine(arr, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)

    # 2) Обрезка пустых полей вокруг содержимого.
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ys, xs = np.where(mask > 0)
    if len(xs) > 200:
        pad = max(16, int(0.015 * max(w, h)))
        x0, x1 = max(0, int(xs.min()) - pad), min(w, int(xs.max()) + pad)
        y0, y1 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + pad)
        if x1 - x0 >= 60 and y1 - y0 >= 40:
            arr = arr[y0:y1, x0:x1]

    pil = Image.fromarray(arr)
    nw, nh = pil.size
    mx = max(nw, nh)
    if mx > 2200:
        scale = 2200.0 / mx
    elif mx < 1600:
        scale = min(1600.0 / mx, 2.2)
    else:
        scale = 1.0
    if abs(scale - 1.0) > 0.02:
        pil = pil.resize((max(1, int(nw * scale)), max(1, int(nh * scale))), Image.LANCZOS)
    return pil


# ───────────────────────────── Tesseract ─────────────────────────────
def _tess_lang() -> str:
    have_ru = (TESSDATA_DIR / "rus.traineddata").exists()
    have_en = (TESSDATA_DIR / "eng.traineddata").exists()
    if have_ru and have_en:
        return "rus+eng"
    if have_ru:
        return "rus"
    if have_en:
        return "eng"
    raise OcrError("не найдены языковые данные Tesseract (rus/eng)")


def _pytesseract():
    global _PYTESSERACT
    if _PYTESSERACT is not None:
        return _PYTESSERACT
    try:
        import pytesseract
    except Exception as exc:
        raise OcrError("модуль pytesseract не установлен") from exc
    cmd = os.environ.get("TESSERACT_CMD", "").strip()
    candidates = [cmd] if cmd else []
    candidates += [shutil.which("tesseract") or "", r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                   r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
    for cand in candidates:
        if cand and Path(cand).exists():
            pytesseract.pytesseract.tesseract_cmd = cand
            _PYTESSERACT = pytesseract
            return pytesseract
    raise OcrError("Tesseract не найден")


def _tess_image(pil: Image.Image) -> Image.Image:
    g = ImageOps.grayscale(pil)
    return ImageOps.autocontrast(g, cutoff=1)


def _tess_config(psm: int) -> str:
    return f"--tessdata-dir {TESSDATA_DIR} --psm {psm}"


def _tesseract_text(pil: Image.Image, psm: int = 6) -> tuple[str, float]:
    pyt = _pytesseract()
    img = _tess_image(pil)
    lang = _tess_lang()
    cfg = _tess_config(psm)
    data = pyt.image_to_data(img, lang=lang, config=cfg, output_type=pyt.Output.DICT, timeout=120)
    # Текст собираем из того же image_to_data: второй запуск Tesseract
    # (image_to_string) на то же изображение больше не нужен — это вдвое
    # быстрее при том же результате (слова по строкам в порядке чтения).
    lines: list[str] = []
    cur_words: list[str] = []
    cur_key = None
    pairs = []
    texts = data.get("text", [])
    confs = data.get("conf", [])
    blocks = data.get("block_num", [])
    pars = data.get("par_num", [])
    lns = data.get("line_num", [])
    for i in range(len(texts)):
        word = str(texts[i]).strip()
        if not word:
            continue
        key = (blocks[i] if i < len(blocks) else 0, pars[i] if i < len(pars) else 0, lns[i] if i < len(lns) else 0)
        if cur_key is not None and key != cur_key:
            if cur_words:
                lines.append(" ".join(cur_words))
            cur_words = []
        cur_key = key
        cur_words.append(word)
        try:
            c = float(confs[i])
        except Exception:
            continue
        if c >= 0:
            pairs.append((c, word))
    if cur_words:
        lines.append(" ".join(cur_words))
    text = "\n".join(lines)
    if pairs:
        total = sum(len(w) for _, w in pairs)
        confidence = sum(c * len(w) for c, w in pairs) / max(1, total)
    else:
        confidence = 0.0
    return text, confidence


# ───────────────────────────── EasyOCR ─────────────────────────────
def _easy_reader():
    global _EASY_READER, _EASY_TRIED, _EASY_ERROR
    with _INIT_LOCK:
        if _EASY_TRIED:
            if _EASY_READER is None:
                raise OcrError(_EASY_ERROR or "EasyOCR недоступен")
            return _EASY_READER
        _EASY_TRIED = True
        try:
            # Бюджетные хостинги (например, Render Free: 512 МБ RAM) не тянут
            # torch+EasyOCR. Флаг переводит таблицы/штампы на резервный
            # Tesseract и снижает потребление памяти; по умолчанию EasyOCR включён.
            if os.environ.get("OCR_DISABLE_EASYOCR", "").strip().lower() in ("1", "true", "yes", "on"):
                raise OcrError("EasyOCR отключён переменной OCR_DISABLE_EASYOCR")
            import easyocr
            candidates: list[Path] = []
            env_dir = os.environ.get("EASYOCR_MODEL_DIR", "").strip()
            if env_dir:
                candidates.append(Path(env_dir))
            candidates += [BASE_DIR / "ocr-models", Path.home() / ".EasyOCR" / "model"]
            model_dir = None
            for cand in candidates:
                if (cand / "craft_mlt_25k.pth").exists() and (cand / "cyrillic_g2.pth").exists():
                    model_dir = cand
                    break
            if model_dir is None:
                raise OcrError("модели EasyOCR не найдены (~/.EasyOCR/model)")
            _EASY_READER = easyocr.Reader(["ru", "en"], gpu=False, model_storage_directory=str(model_dir),
                                          download_enabled=False, verbose=False)
            return _EASY_READER
        except Exception as exc:
            _EASY_ERROR = f"EasyOCR: {type(exc).__name__}: {exc}"
            raise OcrError(_EASY_ERROR) from exc


def _easy_boxes(pil: Image.Image) -> list[dict]:
    reader = _easy_reader()
    arr = np.asarray(pil.convert("RGB"))
    with _READ_LOCK:
        res = reader.readtext(arr, detail=1, paragraph=False, text_threshold=0.5, low_text=0.3, width_ths=0.6)
    boxes: list[dict] = []
    for box, text, conf in res:
        text = str(text).strip()
        if not text:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        boxes.append({
            "text": text, "conf": float(conf),
            "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
            "xc": (min(xs) + max(xs)) / 2.0, "yc": (min(ys) + max(ys)) / 2.0,
            "h": max(1.0, max(ys) - min(ys)),
        })
    return boxes


def _weighted_conf(boxes: list[dict]) -> float:
    if not boxes:
        return 0.0
    total = sum(len(b["text"]) for b in boxes)
    return 100.0 * sum(b["conf"] * len(b["text"]) for b in boxes) / max(1, total)


def _text_quality(text: str, confidence: float = 0.0) -> float:
    cyr = len(re.findall(r"[А-Яа-яЁё]", text or ""))
    lat = len(re.findall(r"[A-Za-z]", text or ""))
    words = len(re.findall(r"[А-Яа-яЁёA-Za-z]{2,}", text or ""))
    return cyr * 2.0 + lat * 0.4 + words * 1.2 + (confidence or 0.0) * 0.12


# ───────────────────────────── строки / таблицы ─────────────────────────────
def _group_rows(boxes: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for b in sorted(boxes, key=lambda x: (x["yc"], x["x0"])):
        best = None
        best_d = 1e9
        for r in rows:
            rh = max(1.0, r["y1"] - r["y0"])
            d = abs(b["yc"] - r["yc"])
            if d <= 0.58 * max(b["h"], rh) and d < best_d:
                best, best_d = r, d
        if best is not None:
            best["boxes"].append(b)
            best["y0"] = min(best["y0"], b["y0"])
            best["y1"] = max(best["y1"], b["y1"])
            best["yc"] = (best["y0"] + best["y1"]) / 2.0
        else:
            rows.append({"boxes": [b], "y0": b["y0"], "y1": b["y1"], "yc": b["yc"]})
    rows.sort(key=lambda r: r["yc"])
    for r in rows:
        r["boxes"].sort(key=lambda b: b["x0"])
    return rows


def _line_text(row: dict) -> str:
    return " ".join(b["text"] for b in row["boxes"])


def _norm_qty(s: str) -> str:
    t = re.sub(r"\s+", "", s or "")
    t = re.sub(r"[OОoо]", "0", t)
    t = re.sub(r"[Зз]", "3", t)
    t = re.sub(r"[lI|]", "1", t)
    return t


def _norm_unit(s: str) -> str:
    t = (s or "").strip().lower().strip(" .,:;")
    t = re.sub(r"^m$", "м", t)
    t = re.sub(r"^m2$", "м2", t)
    t = re.sub(r"^m3$", "м3", t)
    if t in ("ш", "шт", "шт."):
        return "шт"
    if t in ("m", "м", "м."):
        return "м"
    if t in ("компл", "компл.", "комплект"):
        return "компл"
    return t


_DIM_RE = re.compile(r"[0-9OОoоlI|Зз]+")


def _fix_dimensions(text: str) -> str:
    """В размерах 2ООх3ООО заменить буквенные двойники цифр на цифры."""
    out = []
    for token in text.split():
        parts = re.split(r"([хx×])", token)
        fixed = []
        for part in parts:
            if part in ("х", "x", "×"):
                fixed.append("х")
                continue
            if len(part) >= 2 and _DIM_RE.fullmatch(part) and any(ch.isdigit() for ch in part):
                part = part.translate(str.maketrans({"O": "0", "О": "0", "o": "0", "о": "0",
                                                     "l": "1", "I": "1", "|": "1", "З": "3", "з": "3"}))
            fixed.append(part)
        out.append("".join(fixed))
    return " ".join(out)


def _clean_ocr_name(s: str) -> str:
    t = re.sub(r"\s+", " ", s or "").strip()
    t = t.strip("|]};,")
    # RЗ-Рубеж → R3-Рубеж (З рядом с латиницей/цифрой)
    t = re.sub(r"(?<=[A-Za-z0-9])[Зз](?=[-A-Za-z0-9])", "3", t)
    t = _fix_dimensions(t)
    return t.strip(" .,;:")


def _header_columns(row: dict) -> dict | None:
    """Найти x-начала колонок «Наименование / Ед. изм / Кол-во» в строке заголовка."""
    cols: dict[str, float] = {}
    for b in row["boxes"]:
        low = b["text"].casefold().strip(" .:")
        if "наименован" in low or "материал" in low or "оборудован" in low:
            cols["name"] = min(cols.get("name", b["x0"]), b["x0"])
        elif ("ед" in low and "изм" in low) or low in ("ед", "ед.изм", "ед изм", "единица"):
            cols["unit"] = min(cols.get("unit", b["x0"]), b["x0"])
        elif "кол" in low:
            cols["qty"] = min(cols.get("qty", b["x0"]), b["x0"])
    if all(k in cols for k in ("name", "unit", "qty")):
        if cols["name"] < cols["unit"] < cols["qty"]:
            return cols
    return None


def _rows_from_boxes(boxes: list[dict], img_w: int) -> list[list[str]]:
    rows = _group_rows(boxes)
    header_idx = None
    cols = None
    for i, row in enumerate(rows):
        low = " ".join(b["text"] for b in row["boxes"]).casefold()
        if "наименован" in low and ("кол" in low or "колич" in low):
            c = _header_columns(row)
            if c:
                header_idx, cols = i, c
                break
    data_rows: list[list[str]] = []
    if header_idx is not None and cols is not None:
        b1 = (cols["name"] + cols["unit"]) / 2.0
        b2 = (cols["unit"] + cols["qty"]) / 2.0
        for row in rows[header_idx + 1:]:
            cells = {"name": [], "unit": [], "qty": []}
            for b in row["boxes"]:
                text = b["text"].strip()
                if not text:
                    continue
                # Номер строки левее колонки «Наименование» — не часть наименования.
                if b["x0"] < cols["name"] - max(12.0, 0.02 * img_w) and re.fullmatch(r"\d{1,4}[.)]?", text):
                    continue
                if b["x0"] < b1:
                    cells["name"].append(b)
                elif b["x0"] < b2:
                    cells["unit"].append(b)
                else:
                    cells["qty"].append(b)
            name = _clean_ocr_name(" ".join(x["text"] for x in cells["name"]))
            unit = _norm_unit(" ".join(x["text"] for x in cells["unit"]))
            qty = _norm_qty(" ".join(x["text"] for x in cells["qty"]))
            if not qty and name:
                # Перенос наименования на следующую строку — приклеиваем к предыдущей.
                if data_rows:
                    data_rows[-1][0] = _clean_ocr_name(data_rows[-1][0] + " " + name)
                continue
            if not name or not re.search(r"\d", qty):
                continue
            data_rows.append([name, unit, qty])
        return data_rows

    # Без уверенно распознанного заголовка: эвристика по самой широкой ячейке.
    unit_words = {"м", "шт", "кг", "т", "л", "компл", "упак", "рул", "лист", "ед", "пар", "м2", "м3", "m"}
    for row in rows:
        vals = [b["text"].strip() for b in row["boxes"] if b["text"].strip()]
        if len(vals) < 2:
            continue
        low = " ".join(vals).casefold()
        if "ведомост" in low or ("наименован" in low and "кол" in low) or "итого" in low or "всего" in low:
            continue
        qty = ""
        unit = ""
        rest = []
        for v in vals:
            vv = _norm_qty(v)
            if not qty and re.fullmatch(r"\d+(?:[.,]\d+)?", vv):
                qty = vv
            elif not unit and _norm_unit(v) in unit_words:
                unit = _norm_unit(v)
            else:
                rest.append(v)
        name = _clean_ocr_name(" ".join(rest))
        if name and len(name) >= 3 and qty and len(rest) >= 1:
            data_rows.append([name, unit, qty])
    return data_rows


def _rows_from_tesseract(pil: Image.Image) -> list[list[str]]:
    text, _ = _tesseract_text(pil, psm=4)
    rows: list[list[str]] = []
    unit_pat = r"шт\.?|ш|м2|м²|м3|м³|м|кг|т|л|компл\.?|упак\.?|рул\.?|лист|ед\.?|пар"
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).replace("|", " ").strip()
        if not line or len(line) < 6:
            continue
        low = line.casefold()
        if any(k in low for k in ("ведомост", "наименован", "кол-во", "кол во", "ед. изм", "ед.изм", "итого", "всего")):
            continue
        m = re.search(rf"^(?P<body>.+?)\s+(?P<unit>{unit_pat})\s+(?P<qty>\d[\d\s.,OОЗ]*)$", line, flags=re.I)
        if m:
            name, unit, qty = m.group("body"), _norm_unit(m.group("unit")), _norm_qty(m.group("qty"))
        else:
            m2 = re.search(r"^(?P<body>.+?)\s+(?P<qty>\d[\d\s.,OОЗ]*)$", line)
            if not m2:
                continue
            name, unit, qty = m2.group("body"), "", _norm_qty(m2.group("qty"))
        # Убрать номер строки (число/короткий идентификатор) в начале.
        name = re.sub(r"^(?:\d{1,4}[.)]?|[A-Za-zА-Яа-я]{1,3}[.)]?)\s+", "", name).strip()
        name = _clean_ocr_name(name)
        if not name or len(name) < 3 or not re.search(r"\d", qty):
            continue
        rows.append([name, unit, qty])
    return rows


# ───────────────────────────── публичный API ─────────────────────────────
def _recognize_text_image_uncached(pil: Image.Image) -> OcrResult:
    """Текст с фото/скана: Tesseract, при слабом качестве — EasyOCR."""
    tess_text, tess_conf = "", 0.0
    tess_err = ""
    try:
        tess_text, tess_conf = _tesseract_text(pil, psm=6)
    except Exception as exc:
        tess_err = str(exc)
    cyr = len(re.findall(r"[А-Яа-яЁё]", tess_text))
    if tess_text.strip() and tess_conf >= 72 and cyr >= 20:
        chosen = OcrResult(text=tess_text, engine="Tesseract", confidence=tess_conf)
        return _try_text_orientations(pil, chosen)

    easy_text, easy_conf = "", 0.0
    easy_err = ""
    try:
        boxes = _easy_boxes(pil)
        rows = _group_rows(boxes)
        easy_text = "\n".join(t for t in (_line_text(r) for r in rows) if t.strip())
        easy_conf = _weighted_conf(boxes)
    except Exception as exc:
        easy_err = str(exc)

    if easy_text.strip() and (not tess_text.strip() or tess_conf < 60 or cyr < 20):
        chosen = OcrResult(text=easy_text, engine="EasyOCR", confidence=easy_conf)
    elif tess_text.strip():
        chosen = OcrResult(text=tess_text, engine="Tesseract", confidence=tess_conf)
    elif easy_text.strip():
        chosen = OcrResult(text=easy_text, engine="EasyOCR", confidence=easy_conf)
    else:
        raise OcrError("не удалось распознать текст" + (f" ({tess_err}; {easy_err})" if tess_err or easy_err else ""))
    return _try_text_orientations(pil, chosen)


def _ocr_copy(res: OcrResult) -> OcrResult:
    return OcrResult(text=res.text, rows=[list(r) for r in res.rows], engine=res.engine,
                     confidence=res.confidence, warnings=list(res.warnings))


def _ocr_cache_key(kind: str, pil: Image.Image) -> str:
    h = hashlib.sha1()
    h.update(f"{kind}|{pil.mode}|{pil.width}x{pil.height}|".encode("ascii"))
    h.update(pil.tobytes())
    return h.hexdigest()


def _cached_ocr(kind: str, pil: Image.Image, fn) -> OcrResult:
    key = _ocr_cache_key(kind, pil)
    with _RESULT_CACHE_LOCK:
        hit = _RESULT_CACHE.get(key)
        if hit is not None:
            _RESULT_CACHE.move_to_end(key)
            return _ocr_copy(hit)
    res = fn(pil)
    with _RESULT_CACHE_LOCK:
        _RESULT_CACHE[key] = _ocr_copy(res)
        _RESULT_CACHE.move_to_end(key)
        while len(_RESULT_CACHE) > _RESULT_CACHE_MAX:
            _RESULT_CACHE.popitem(last=False)
    return res


def recognize_text_image(pil: Image.Image) -> OcrResult:
    """Текст с фото/скана: Tesseract, при слабом качестве — EasyOCR.

    Результат кэшируется в памяти по пикселям изображения (повторная сборка
    с теми же фото не запускает OCR заново; на диск ничего не пишется).
    """
    return _cached_ocr("text", pil, _recognize_text_image_uncached)


def _try_text_orientations(pil: Image.Image, chosen: OcrResult) -> OcrResult:
    """Если текста мало — проверить повороты 90/180/270 (фото, снятое боком)."""
    letters = len(re.findall(r"[А-Яа-яЁёA-Za-z]", chosen.text))
    if letters >= 40:
        return chosen
    best = chosen
    best_q = _text_quality(chosen.text, chosen.confidence)
    for angle in (90, 180, 270):
        try:
            rot = pil.rotate(angle, expand=True, fillcolor=(255, 255, 255))
            text, conf = _tesseract_text(rot, psm=6)
        except Exception:
            continue
        cyr = len(re.findall(r"[А-Яа-яЁё]", text))
        q = _text_quality(text, conf)
        if cyr >= 10 and q > best_q + 5.0:
            best = OcrResult(text=text, engine=f"Tesseract (поворот {angle}°)", confidence=conf)
            best_q = q
    return best


def _recognize_table_image_uncached(pil: Image.Image) -> OcrResult:
    """Таблица ведомости с фото/скана: строки [Наименование, Ед. изм., Кол-во]."""
    easy_err = ""
    easy_ok = False
    try:
        boxes = _easy_boxes(pil)
        rows = _rows_from_boxes(boxes, pil.width)
        easy_ok = True
        if rows and any(re.search(r"\d", r[2]) for r in rows):
            return OcrResult(rows=rows, engine="EasyOCR", confidence=_weighted_conf(boxes),
                             text="\n".join(" | ".join(r) for r in rows))
    except Exception as exc:
        easy_err = str(exc)

    # Фото таблицы, снятое боком (портретный кадр), — пробуем повернуть на 90/270°.
    if easy_ok and pil.height > pil.width * 1.15:
        for angle in (90, 270):
            try:
                rot = pil.rotate(angle, expand=True, fillcolor=(255, 255, 255))
                boxes = _easy_boxes(rot)
                rows = _rows_from_boxes(boxes, rot.width)
                if rows and any(re.search(r"\d", r[2]) for r in rows):
                    return OcrResult(rows=rows, engine=f"EasyOCR (поворот {angle}°)",
                                     confidence=_weighted_conf(boxes),
                                     text="\n".join(" | ".join(r) for r in rows))
            except Exception:
                continue

    tess_err = ""
    try:
        rows = _rows_from_tesseract(pil)
        if rows:
            return OcrResult(rows=rows, engine="Tesseract", confidence=0.0,
                             text="\n".join(" | ".join(r) for r in rows))
    except Exception as exc:
        tess_err = str(exc)

    details = "; ".join(x for x in (easy_err, tess_err) if x)
    raise OcrError("таблица не распознана" + (f" ({details})" if details else ""))


def recognize_table_image(pil: Image.Image) -> OcrResult:
    """Таблица ведомости с фото/скана: строки [Наименование, Ед. изм., Кол-во].

    Кэшируется в памяти по пикселям (как и recognize_text_image).
    """
    return _cached_ocr("table", pil, _recognize_table_image_uncached)


def pdf_page_to_image(page, dpi: int = 300) -> Image.Image:
    """Отрендерить страницу PDF как изображение для OCR (без сохранения на диск)."""
    import fitz

    pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
