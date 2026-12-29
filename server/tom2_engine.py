# -*- coding: utf-8 -*-
"""AI-ИД · ТОМ 2 «Исполнительные схемы» — демо-движок.

Что делает:
  1. analyze_stamp(): чистит и перерисовывает загруженный штамп — убирает бумажный
     фон, выравнивает наклон, обрезает по чернилам, увеличивает, повышает резкость,
     перекрашивает чернила в чистый цвет и отдаёт прозрачный RGBA PNG + OCR-данные.
  2. build_volume(): берёт проектные PDF, находит в них цветные штампы (синие,
     фиолетовые, красные) по рамке/чернилам и заменяет их очищенным штампом
     пользователя с подгоном масштаба; опционально ищет ч/б штамп по сетке
     185×55 / 185×40 мм в правом нижнем углу (форма 3).
     Собирает титульный лист, содержание, сквозную нумерацию, PDF и ZIP.

Исходные PDF и изображение штампа не сохраняются: всё обрабатывается в памяти.
Комплект помечается «ДЕМО» и не является официальной исполнительной документацией.
"""
from __future__ import annotations

import base64
import binascii
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import fitz
import numpy as np
from PIL import Image, ImageFilter, ImageOps

try:  # OpenCV есть на машине; без него движок отдаёт понятную ошибку.
    import cv2
except Exception:  # pragma: no cover
    cv2 = None

from ocr_engine import OcrError, recognize_text_image

BASE = Path(__file__).resolve().parent.parent
FONT_PATH = BASE / "public" / "fonts" / "cambria-regular.ttf"
FONT = fitz.Font(fontfile=str(FONT_PATH))

A4W, A4H = 595.28, 841.89
LM, RM, BOTTOM = 56.0, 46.0, 46.0
CONTENT_W = A4W - LM - RM
INK = (0.10, 0.10, 0.09)
MUTED = (0.42, 0.38, 0.32)
LINE = (0.72, 0.68, 0.61)
GOLD = (0.62, 0.47, 0.25)
DEMO_INK = (0.63, 0.20, 0.16)

MAX_FILE = 25 * 1024 * 1024
MAX_TOTAL = 60 * 1024 * 1024
MAX_STAMP = 12 * 1024 * 1024
MAX_FILES = 40
MAX_PAGES = 500
MSK = ZoneInfo("Europe/Moscow")

STAMP_EXTS = {"png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff"}
# Реквизиты штампа и подписанты. «Сделал» и «Проверил» — независимые поля:
# если заполнено одно, в паспорт попадает только оно; подписи не рисуются.
FIELDS = ("organization", "inn", "kpp", "ogrn", "okpo", "address", "phone", "email",
          "made_by", "checked_by", "text")


class Tom2Error(ValueError):
    """Понятная ошибка сборки Тома 2."""


def clean(s: object) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def ext_of(name: str) -> str:
    return (str(name).rsplit(".", 1)[-1] if "." in str(name) else "").lower()


def decode_b64(item: object, limit: int, what: str = "файл") -> tuple[str, bytes]:
    if not isinstance(item, dict):
        raise Tom2Error(f"Некорректный {what}: ожидается объект с именем и данными.")
    name = str(item.get("name") or "file").strip()[:240] or "file"
    data = item.get("data")
    if isinstance(data, str):
        if data.startswith("data:") and "," in data:
            data = data.split(",", 1)[1]
        try:
            raw = base64.b64decode(data, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise Tom2Error(f"Не удалось прочитать {what} «{name}»: повреждённые данные.") from exc
    elif isinstance(data, (bytes, bytearray)):
        raw = bytes(data)
    else:
        raise Tom2Error(f"Не удалось прочитать {what} «{name}»: нет данных.")
    if not raw:
        raise Tom2Error(f"{what.capitalize()} «{name}» пустой.")
    if len(raw) > limit:
        raise Tom2Error(f"{what.capitalize()} «{name}» слишком большой: {len(raw) / 1048576:.1f} МБ "
                        f"(лимит {limit / 1048576:.0f} МБ).")
    return name, raw


# ════════════════════════════════════════════════════════════════════════
#  ШТАМП: очистка, перерисовка, OCR
# ════════════════════════════════════════════════════════════════════════

def _open_image(data: bytes) -> Image.Image:
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
        if getattr(im, "n_frames", 1) > 1:
            im.seek(0)
        return im.convert("RGB")
    except Exception as exc:
        raise Tom2Error("Не удалось открыть изображение штампа. Загрузите PNG, JPG, WEBP, BMP или TIFF.") from exc


def _estimate_skew(alpha: np.ndarray) -> float:
    """Наклон по проекциям чернильной маски. Возвращает угол поворота (CCW, cv2)."""
    h, w = alpha.shape[:2]
    scale = min(1.0, 720.0 / max(h, w))
    if scale < 1.0:
        small = cv2.resize(alpha, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    else:
        small = alpha
    mask = (small > 0.35).astype(np.uint8)
    hh, ww = mask.shape

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D((ww / 2.0, hh / 2.0), angle, 1.0)
        r = cv2.warpAffine(mask, m, (ww, hh), flags=cv2.INTER_NEAREST, borderValue=0)
        return float(r.sum(axis=1).var() + r.sum(axis=0).var()) * (1.0 - 0.0015 * abs(angle))

    base = score(0.0)
    best_angle, best = 0.0, base
    for a in np.arange(-8.0, 8.01, 0.25):
        s = score(float(a))
        if s > best:
            best, best_angle = s, float(a)
    for a in np.arange(best_angle - 0.3, best_angle + 0.31, 0.05):
        s = score(float(a))
        if s > best:
            best, best_angle = s, float(a)
    # Слишком маленький выигрыш — не крутим (иначе круглый штамп «уедет»).
    if base > 0 and best < base * 1.02:
        return 0.0
    if abs(best_angle) < 0.12:
        return 0.0
    return best_angle


def _ink_palette(arr: np.ndarray, alpha: np.ndarray) -> list[np.ndarray]:
    """Один чистый цвет чернил вместо бумажного фона, теней и грязных краёв.

    Штампы ИД почти всегда одноцветные (синие, фиолетовые, красные). Светлые
    пиксели на краях штрихов — антиалиасинг, а не второй цвет, поэтому берём
    медиану самых плотных пикселей и слегка поднимаем насыщенность.
    """
    strong = alpha > 0.88
    pts = arr[strong]
    if len(pts) < 40:
        pts = arr[alpha > 0.4]
    if len(pts) == 0:
        return [np.array([35, 60, 130], dtype=np.float32)]
    step = max(1, len(pts) // 8000)
    sample = pts[::step].astype(np.float32)
    med = np.median(sample, axis=0).astype(np.float32)
    rgb = np.clip(med, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(np.uint8([[rgb]]), cv2.COLOR_RGB2HSV)[0, 0].astype(np.float32)
    hsv[1] = min(255.0, hsv[1] * 1.08)
    if hsv[1] < 40:
        hsv[2] = hsv[2] * 0.92
    return [cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2RGB)[0, 0].astype(np.float32)]


def analyze_stamp(image_item: dict) -> dict:
    """Очистить и перерисовать штамп, распознать его реквизиты.

    Возвращает: image (data URL RGBA PNG), fields, rawText, warnings, metrics.
    """
    if cv2 is None:
        raise Tom2Error("Для обработки штампа нужен OpenCV (cv2) — модуль не установлен.")
    name, data = decode_b64(image_item, MAX_STAMP, "изображение штампа")
    if ext_of(name) and ext_of(name) not in STAMP_EXTS:
        raise Tom2Error("Штамп поддержан в PNG, JPG, WEBP, BMP или TIFF.")
    pil = _open_image(data)
    src_w, src_h = pil.size
    if max(src_w, src_h) > 2000:
        k = 2000.0 / max(src_w, src_h)
        pil = pil.resize((max(1, int(src_w * k)), max(1, int(src_h * k))), Image.LANCZOS)
    arr = np.asarray(pil, dtype=np.uint8)
    h, w = arr.shape[:2]

    # 1) Фон: морфологическое закрытие по яркости. Бумага/тени/фактура уходят.
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    k = int(min(61, max(15, round(min(h, w) * 0.09)))) | 1
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(np.float32)
    bg = cv2.GaussianBlur(bg, (0, 0), 2.5)
    diff = np.clip(bg - gray.astype(np.float32), 0.0, None)
    # 2) Порог по разнице «бумага минус пиксель» (Otsu) + насыщенность для цветных чернил.
    d8 = np.clip(diff * 2.5, 0, 255).astype(np.uint8)
    t_otsu, _ = cv2.threshold(d8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thr = max(9.0, float(t_otsu) / 2.5 * 0.9)
    alpha = np.clip((diff - thr * 0.42) / (thr * 0.95), 0.0, 1.0)
    mx = arr.max(axis=2).astype(np.float32)
    mn = arr.min(axis=2).astype(np.float32)
    chroma = mx - mn
    alpha = np.maximum(alpha, np.clip((chroma - 26.0) / 55.0, 0, 1) * np.clip(diff / 22.0, 0, 1))
    if float((alpha > 0.5).sum()) < max(60, 0.0004 * h * w):
        # Совсем светлый/выцветший штамп: запасной порог по яркости.
        alt = np.clip((215.0 - gray.astype(np.float32)) / 90.0, 0, 1)
        alpha = np.maximum(alpha, alt)
    alpha = np.clip(alpha, 0, 1) ** 0.82
    alpha[alpha < 0.10] = 0.0
    if float((alpha > 0.5).sum()) < max(40, 0.0002 * h * w):
        raise Tom2Error("На изображении не найден штамп: лист пустой или чернила слишком светлые. "
                        "Загрузите более контрастный скан или фото.")

    # 3) Чистка от одиночных точек.
    binm = (alpha > 0.32).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binm, 8)
    min_area = max(3, int(0.000002 * h * w))
    if n > 1:
        small = np.where(stats[:, cv2.CC_STAT_AREA] < min_area)[0]
        for i in small:
            if i != 0:
                alpha[labels == i] = 0.0

    # 4) Выравнивание наклона.
    angle = _estimate_skew(alpha)

    # 5) Чистые чернила (1–2 цвета) вместо грязного сканированного цвета.
    palette = _ink_palette(arr, alpha)
    if len(palette) == 1:
        rgb = np.empty((h, w, 3), dtype=np.float32)
        rgb[:] = palette[0]
    else:
        af = arr.astype(np.float32)
        best_d = np.full((h, w), np.inf, dtype=np.float32)
        idx = np.zeros((h, w), dtype=np.uint8)
        for ci, c in enumerate(palette):
            d = ((af - c[None, None, :]) ** 2).sum(axis=2)
            m = d < best_d
            best_d[m] = d[m]
            idx[m] = ci
        rgb = np.empty((h, w, 3), dtype=np.float32)
        for ci, c in enumerate(palette):
            rgb[idx == ci] = c
    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.clip(alpha * 255.0, 0, 255).astype(np.uint8)])

    if abs(angle) > 0.01:
        hh, ww = rgba.shape[:2]
        m = cv2.getRotationMatrix2D((ww / 2.0, hh / 2.0), angle, 1.0)
        fill = tuple(int(v) for v in palette[0][:3]) + (0,)
        rgba = cv2.warpAffine(rgba, m, (ww, hh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(fill[2], fill[1], fill[0], 0))
        a2 = rgba[:, :, 3]
        a2[a2 < 8] = 0

    # 6) Обрезка по чернилам.
    ys, xs = np.where(rgba[:, :, 3] > 28)
    if len(xs) == 0:
        raise Tom2Error("Не удалось выделить штамп из фона.")
    pad = max(6, int(0.035 * max(xs.max() - xs.min(), ys.max() - ys.min())))
    x0, x1 = max(0, int(xs.min()) - pad), min(rgba.shape[1], int(xs.max()) + 1 + pad)
    y0, y1 = max(0, int(ys.min()) - pad), min(rgba.shape[0], int(ys.max()) + 1 + pad)
    rgba = rgba[y0:y1, x0:x1]
    out = Image.fromarray(rgba, "RGBA")
    cw, ch = out.size

    # 7) Увеличение (если мелко) и повышение резкости.
    long_side = max(cw, ch)
    scale = 1.0
    if long_side < 1400:
        scale = min(3.0, 1400.0 / long_side)
    elif long_side > 2100:
        scale = 2100.0 / long_side
    if abs(scale - 1.0) > 0.02:
        out = out.resize((max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))), Image.LANCZOS)
    rgb_im = out.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.5, percent=85, threshold=1))
    r, g, b = rgb_im.split()
    out = Image.merge("RGBA", (r, g, b, out.getchannel("A")))
    # Полупрозрачную грязь по краям — в ноль, ядро чернил — плотнее.
    a = np.asarray(out.getchannel("A"), dtype=np.float32)
    a = np.where(a < 14, 0, np.clip((a - 10) * 1.06, 0, 255))
    out.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    ow, oh = out.size
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    png = buf.getvalue()
    data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    transparent = float((a < 8).mean() * 100.0)
    ink_ratio = float((a > 64).mean() * 100.0)

    # 8) OCR: по очищенной картинке, на белом.
    warnings: list[str] = []
    text, engine, conf = "", "", 0.0
    try:
        white = Image.new("RGB", (ow + 96, oh + 96), (255, 255, 255))
        flat = Image.new("RGB", (ow, oh), (255, 255, 255))
        flat.paste(out, (0, 0), out)
        if max(flat.size) > 2000:
            kk = 2000.0 / max(flat.size)
            flat = flat.resize((int(flat.width * kk), int(flat.height * kk)), Image.LANCZOS)
        white.paste(flat, ((white.width - flat.width) // 2, (white.height - flat.height) // 2))
        ocr = recognize_text_image(white)
        text, engine, conf = ocr.text or "", ocr.engine or "", float(ocr.confidence or 0)
        warnings.extend(ocr.warnings or [])
        extra = _ocr_extra(white)
        if extra and _text_score(extra[0]) > _text_score(text) + 4:
            text, conf = extra[0], max(conf, extra[1])
            engine = "Tesseract (sparse)" if engine != "EasyOCR" else engine
    except (OcrError, Exception) as exc:  # noqa: BLE001 - OCR не должен ломать перерисовку
        warnings.append(f"Текст штампа не распознан ({type(exc).__name__}) — заполните данные вручную.")
    fields, parse_warn = parse_stamp_text(text)
    warnings.extend(parse_warn)
    if not text.strip():
        warnings.append("Текст на штампе не прочитан — проверьте и впишите реквизиты вручную.")
    else:
        warnings.append("OCR — черновик: сверьте ИНН, КПП, ОГРН, адрес и телефон с оригиналом штампа.")

    return {
        "name": name,
        "image": data_url,
        "fields": fields,
        "rawText": text,
        "engine": engine,
        "confidence": round(conf, 1),
        "warnings": _dedupe(warnings),
        "metrics": {
            "sourceSize": [src_w, src_h],
            "size": [ow, oh],
            "cleanBytes": len(png),
            "skewDeg": round(angle, 2),
            "transparentPct": round(transparent, 1),
            "inkPct": round(ink_ratio, 1),
            "scale": round(scale, 2),
            "colors": [("#%02x%02x%02x" % tuple(int(v) for v in c[:3])) for c in palette],
        },
        "demo": True,
    }


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    for s in items:
        s = clean(s)
        if s and s not in out:
            out.append(s)
    return out


def _ocr_extra(white: Image.Image):
    """Дополнительный проход Tesseract в разреженном режиме (psm 11)."""
    try:
        from ocr_engine import _tesseract_text
        txt, conf = _tesseract_text(white, psm=11)
        if txt and txt.strip():
            return txt, float(conf)
    except Exception:
        pass
    return None


def _text_score(text: str) -> float:
    fields, _ = parse_stamp_text(text or "")
    digits = len(re.findall(r"\d", text or ""))
    letters = len(re.findall(r"[А-Яа-яЁёA-Za-z]", text or ""))
    filled = sum(1 for k in ("organization", "inn", "kpp", "ogrn", "address", "phone", "email") if fields.get(k))
    return filled * 12.0 + min(digits, 40) * 0.5 + min(letters, 120) * 0.12


_LOOKALIKE = str.maketrans({"О": "0", "о": "0", "O": "0", "o": "0", "З": "3", "з": "3", "l": "1", "I": "1",
                            "|": "1", "б": "6", "Б": "6", "S": "5", "s": "5", "В": "8", "в": "8", "Ч": "4"})


def _take_digits(blob: str, lengths: tuple[int, ...]) -> str:
    """Взять первое число нужной длины из «хвоста» строки, терпимо к пробелам."""
    s = clean(blob).translate(_LOOKALIKE)
    s = re.sub(r"[^0-9]", "", s)
    for n in lengths:
        if len(s) >= n:
            return s[:n]
    return ""


def _after_label(text: str, labels: tuple[str, ...], window: int = 46) -> str:
    for label in labels:
        m = re.search(label + r"[^\n]{0,6}?", text, re.IGNORECASE)
        if m:
            tail = text[m.end():]
            nl = tail.find("\n")
            if nl >= 0:
                tail = tail[:nl]
            return tail[:window]
    return ""


def _norm_phone(raw: str) -> str:
    d = re.sub(r"\D", "", raw.translate(_LOOKALIKE))
    if not d:
        return ""
    if len(d) >= 11 and d[0] in "78":
        d = "7" + d[1:11]
        return f"+7 ({d[1:4]}) {d[4:7]}-{d[7:9]}-{d[9:11]}"
    if len(d) == 10:
        return f"+7 ({d[0:3]}) {d[3:6]}-{d[6:8]}-{d[8:10]}"
    return ""


def parse_stamp_text(raw: str) -> tuple[dict, list[str]]:
    """Разобрать сырой OCR-текст штампа в реквизиты. Ничего не выдумываем."""
    text = (raw or "").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    lines = [clean(x) for x in text.split("\n")]
    lines = [x for x in lines if x]
    warnings: list[str] = []
    fields: dict[str, str] = {k: "" for k in FIELDS}

    fields["inn"] = _take_digits(_after_label(text, ("ИНН",)) or "", (10, 12))
    if not fields["inn"]:
        m = re.search(r"ИНН\D{0,8}(\d[\d ]{9,13})", text)
        if m:
            fields["inn"] = _take_digits(m.group(1), (12, 10))
    fields["kpp"] = _take_digits(_after_label(text, ("КПП",)) or "", (9,))
    if not fields["kpp"]:
        m = re.search(r"КПП\D{0,8}(\d[\d ]{8,10})", text)
        if m:
            fields["kpp"] = _take_digits(m.group(1), (9,))
    fields["ogrn"] = _take_digits(_after_label(text, (r"ОГРНИП", r"ОГРН")) or "", (15, 13))
    fields["okpo"] = _take_digits(_after_label(text, ("ОКПО",)) or "", (10, 8))

    # Организация: строка с организационно-правовой формой (+ название в кавычках рядом).
    legal = r"(ООО|ОАО|ЗАО|ПАО|АО|ИП|ГУП|МУП|ГБУ|МБУ|ГАУ|ФГУП|ФГБУ|ФГАУ|АНО|НП|ТСЖ|СНТ|ФОНД|АССОЦИАЦИЯ)"
    org_line = ""
    for i, ln in enumerate(lines):
        low = ln.lower()
        if re.search(r"\b" + legal + r"\b", ln) or "общество с ограниченной ответственностью" in low \
                or "акционерное общество" in low or "индивидуальный предприниматель" in low:
            org_line = ln
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if ("«" not in ln and '"' not in ln) and (("«" in nxt and "»" in nxt) or ('"' in nxt) or
                                                   (nxt and len(nxt) < 60 and not re.search(r"ИНН|КПП|ОГРН|адрес|тел", nxt, re.I))
                                                   ):
                if not re.search(r"ИНН|КПП|ОГРН|ОКПО|адрес|тел\.|e-?mail", nxt, re.I):
                    org_line = f"{ln} {nxt}".strip()
            break
    if not org_line:
        for ln in lines:
            if re.search(r"[«»\"']", ln) and re.search(r"[А-Яа-яЁёA-Za-z]{3,}", ln) and \
                    not re.search(r"для\s+(документ|акт|копи|отчёт|отчет|справ|проект)|место|печат|подпис", ln, re.I):
                org_line = ln
                break
    fields["organization"] = clean(org_line)[:180]

    # Адрес.
    addr = ""
    for ln in lines:
        low = ln.lower()
        if re.search(r"\bадрес\b", low) or re.match(r"^(г\.|город\s|пос\.|пгт|село\s|дер\.)", low) or \
                (re.search(r"\b(ул\.|улица|пр-?т|проспект|шоссе|переулок|пер\.|д\.\s*\d|дом\s+\d|корп\.|стр\.\s*\d|офис|оф\.|кв\.)", low)
                 and re.search(r"\d", low) and ("@" not in low) and ("тел" not in low) and len(low) > 12):
            if re.search(r"ИНН|КПП|ОГРН|р/с|бик|банк", ln, re.I):
                continue
            addr = re.sub(r"^\s*адрес\s*[:\-]?\s*", "", ln, flags=re.I)
            break
    addr = re.split(r"\b(?:тел\.?|телефон|факс|e-?mail|сайт)\b", addr, maxsplit=1, flags=re.IGNORECASE)[0]
    addr = re.sub(r"\s*[,;]\s*$", "", addr).strip()
    fields["address"] = clean(addr)[:220]

    m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    fields["email"] = m.group(0).strip(".,;") if m else ""

    phone = ""
    m = re.search(r"(?:тел\.?|телефон|т\.)\s*[:№]?\s*([+\d][\d\s()\-]{8,24})", text, re.IGNORECASE)
    if m:
        phone = _norm_phone(m.group(1))
    if not phone:
        for m in re.finditer(r"(?:\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}", text):
            phone = _norm_phone(m.group(0))
            if phone:
                break
    fields["phone"] = phone

    # ФИО подписантов, если они есть на самом штампе (например, «Разраб. Иванов»,
    # «Проверил: Петров И. И.»). На чистом штампе организации этих строк нет —
    # тогда поля остаются пустыми и заполняются вручную в интерфейсе.
    fields["made_by"] = _find_person(lines, (
        "сделал", "выполнил", "разработал", r"разраб\.?", "подготовил"))
    fields["checked_by"] = _find_person(lines, (
        "проверил", r"провер\.?", "проверяющий"))

    fields["text"] = clean(" ".join(lines))[:700]

    missing = []
    if not fields["organization"]:
        missing.append("организация")
    if not fields["inn"]:
        missing.append("ИНН")
    if not fields["kpp"]:
        missing.append("КПП")
    if not fields["ogrn"]:
        missing.append("ОГРН")
    if missing:
        warnings.append("Не распознано: " + ", ".join(missing) + ". Впишите значения вручную.")
    return fields, warnings


def _find_person(lines: list[str], labels: tuple[str, ...]) -> str:
    """ФИО после метки «Сделал» / «Проверил». Без метки и имени — пусто."""
    pat = r"(?:" + "|".join(labels) + r")\s*[.:\-–—]?\s*" \
          r"([А-ЯЁA-Z][А-Яа-яЁёA-Za-z.\-]+(?:\s+[А-ЯЁA-Z][А-Яа-яЁёA-Za-z.\-]+){0,3})"
    for ln in lines:
        m = re.search(pat, ln, re.IGNORECASE)
        if not m:
            continue
        # Точку в конце инициалов («Иванов И.И.») сохраняем — это часть ФИО.
        name = clean(m.group(1)).strip(" ,;:")
        if not name or re.search(r"подп|дата|лист|изм|№", name, re.IGNORECASE):
            continue
        return name[:120]
    return ""


def normalize_fields(fields: object) -> dict:
    src = fields if isinstance(fields, dict) else {}
    out = {}
    for k in FIELDS:
        v = clean(src.get(k) or "")
        if k == "inn":
            v = _take_digits(v, (12, 10)) or clean(v)[:20]
        elif k == "kpp":
            v = _take_digits(v, (9,)) or clean(v)[:16]
        elif k == "ogrn":
            v = _take_digits(v, (15, 13)) or clean(v)[:20]
        elif k == "okpo":
            v = _take_digits(v, (10, 8)) or clean(v)[:14]
        elif k == "phone":
            v = _norm_phone(v) or clean(v)[:40]
        elif k == "organization":
            v = v[:200]
        elif k == "address":
            v = v[:240]
        elif k == "email":
            v = v[:120]
        elif k in ("made_by", "checked_by"):
            # Если пользователь вставил строку с меткой — оставляем только ФИО.
            v = re.sub(r"^\s*(?:сделал|выполнил|разработал|разраб\.?|проверил|провер\.?|подготовил)\s*[.:\-–—]?\s*",
                       "", v, flags=re.IGNORECASE)
            v = v[:120]
        elif k == "text":
            v = v[:900]
        out[k] = v
    return out


# ════════════════════════════════════════════════════════════════════════
#  ПОИСК И ЗАМЕНА ШТАМПОВ В PDF
# ════════════════════════════════════════════════════════════════════════

def _is_stamp_rgb(r: float, g: float, b: float) -> bool:
    mx, mn = max(r, g, b), min(r, g, b)
    chroma = mx - mn
    if chroma < 0.17 or mx < 0.16:
        return False
    if mx == r:
        hue = ((g - b) / chroma) % 6
    elif mx == g:
        hue = (b - r) / chroma + 2
    else:
        hue = (r - g) / chroma + 4
    hue *= 60.0
    hue %= 360.0
    return hue <= 18 or hue >= 185


def _int_rgb(v: int) -> tuple[float, float, float]:
    return (((v >> 16) & 255) / 255.0, ((v >> 8) & 255) / 255.0, (v & 255) / 255.0)


def _page_may_have_stamp(page: fitz.Page) -> bool:
    """Быстрый предфильтр: есть ли на странице цветные чернила или картинки."""
    try:
        if page.get_images(full=True):
            return True
    except Exception:
        pass
    try:
        d = page.get_text("dict")
        for block in d.get("blocks", []):
            if block.get("type") == 1:
                return True
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    c = span.get("color", 0)
                    if isinstance(c, int) and c > 0:
                        if _is_stamp_rgb(*_int_rgb(c)):
                            return True
    except Exception:
        pass
    try:
        for dr in page.get_drawings():
            for key in ("color", "fill"):
                c = dr.get(key)
                if isinstance(c, (tuple, list)) and len(c) >= 3:
                    if _is_stamp_rgb(float(c[0]), float(c[1]), float(c[2])):
                        return True
    except Exception:
        pass
    return False


def _render_rgb(page: fitz.Page, zoom: float) -> np.ndarray:
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].copy()


def _detect_colour_regions(arr: np.ndarray, zoom: float, page_w: float, page_h: float) -> list[dict]:
    """Цветные штампы: синие/фиолетовые/красные чернила + рамка/линейные штрихи."""
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
    hh, ss, vv = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    mask = ((ss >= 55) & (vv >= 45) &
            (((hh >= 90) & (hh <= 168)) | (hh <= 8) | (hh >= 172))).astype(np.uint8) * 255
    if not mask.any():
        return []
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    H, W = mask.shape
    k = max(5, int(round(min(H, W) * 0.014))) | 1
    merged = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(merged, 8)
    if n <= 1:
        return []
    px_per_mm = zoom * 72.0 / 25.4
    out: list[dict] = []
    page_area = page_w * page_h
    for i in range(1, n):
        x, y, w, h, _area = (int(v) for v in stats[i])
        if w < 12 or h < 8:
            continue
        comp = ((labels[y:y + h, x:x + w] == i) & (mask[y:y + h, x:x + w] > 0)).astype(np.uint8)
        ink = int(comp.sum())
        if ink < 180:
            continue
        w_mm, h_mm = w / px_per_mm, h / px_per_mm
        # Ориентация не важна: штамп может лежать на странице боком (повёрнутый лист).
        short_mm, long_mm = sorted((w_mm, h_mm))
        if short_mm < 18 or short_mm > 125 or long_mm < 30 or long_mm > 235 or \
                (long_mm / max(short_mm, 0.01)) > 9.0:
            continue
        density = ink / float(w * h)
        if not (0.015 <= density <= 0.72):
            continue
        rect_pdf = fitz.Rect(x / zoom, y / zoom, (x + w) / zoom, (y + h) / zoom)
        if (rect_pdf.width * rect_pdf.height) / page_area < 0.0009 or (rect_pdf.width * rect_pdf.height) / page_area > 0.24:
            continue
        # Рамка или длинные линейные штрихи: отсекает синие рукописные подписи и выноски.
        lh = max(6, int(w * 0.32))
        lv = max(6, int(h * 0.34))
        has_h = cv2.morphologyEx(comp, cv2.MORPH_OPEN, np.ones((1, lh), np.uint8)).sum() > 0
        has_v = cv2.morphologyEx(comp, cv2.MORPH_OPEN, np.ones((lv, 1), np.uint8)).sum() > 0
        if not (has_h or has_v):
            continue
        # Длинные штрихи должны быть именно линиями рамки (несколько), а не одной случайной чертой.
        if has_h and has_v:
            pass
        elif has_h:
            if comp.sum(axis=1).astype(np.float32).max() >= max(6, w * 0.55) and \
                    int((cv2.morphologyEx(comp, cv2.MORPH_OPEN, np.ones((1, lh), np.uint8)).sum(axis=1) > 0).sum()) < 2:
                continue
        elif has_v:
            if int((cv2.morphologyEx(comp, cv2.MORPH_OPEN, np.ones((lv, 1), np.uint8)).sum(axis=0) > 0).sum()) < 2:
                continue
        out.append({"rect": rect_pdf, "source": "colour", "inkPct": round(density * 100, 1),
                    "sizeMM": [round(w_mm, 1), round(h_mm, 1)]})
    # Убрать вложенные/сильно пересекающиеся области (оставить большую).
    out.sort(key=lambda r: r["rect"].width * r["rect"].height, reverse=True)
    kept: list[dict] = []
    for r in out:
        if any(_overlap_ratio(r["rect"], k["rect"]) > 0.35 for k in kept):
            continue
        kept.append(r)
    return kept


def _overlap_ratio(a: fitz.Rect, b: fitz.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    area = inter.width * inter.height
    small = min(a.width * a.height, b.width * b.height)
    return area / small if small > 0 else 0.0


def _detect_grid_region(arr: np.ndarray, zoom: float, page_w: float, page_h: float) -> dict | None:
    """Запасной детектор: сетка штампа 185×55 или 185×40 мм в правом нижнем углу."""
    H, W = arr.shape[:2]
    px_per_mm = zoom * 72.0 / 25.4
    cw_mm, ch_mm = min(260.0, page_w / 72.0 * 25.4), min(110.0, page_h / 72.0 * 25.4)
    cw, ch = min(W, int(cw_mm * px_per_mm)), min(H, int(ch_mm * px_per_mm))
    crop = arr[H - ch:H, W - cw:W]
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    ink = (gray < 170).astype(np.uint8)
    if ink.sum() < 0.002 * cw * ch:
        return None
    hh, ww = ink.shape

    def group(vals: list[int], gap: int = 3) -> list[int]:
        if not vals:
            return []
        res: list[float] = []
        start = prev = vals[0]
        for v in vals[1:]:
            if v - prev > gap:
                res.append((start + prev) / 2.0)
                start = v
            prev = v
        res.append((start + prev) / 2.0)
        return res

    rows = group([y for y in range(hh) if ink[y].mean() > 0.26 and (hh - y) > 2 * px_per_mm])
    cols = group([x for x in range(ww) if ink[:, x].mean() > 0.20 and x < ww - 2 * px_per_mm])
    if not rows or not cols:
        return None

    def near(vals: list[float], target: float, tol: float):
        best = min(vals, key=lambda v: abs(v - target))
        return best if abs(best - target) <= tol else None

    y_bot = max(rows)
    for x_right in sorted(cols, reverse=True):
        for h_mm in (55.0, 40.0):
            y_top = near(rows, y_bot - h_mm * px_per_mm, 3.5 * px_per_mm)
            if y_top is None:
                continue
            x_left = near(cols, x_right - 185.0 * px_per_mm, 4.0 * px_per_mm)
            if x_left is None:
                continue
            nr = len([y for y in rows if y_top - 3 <= y <= y_bot + 3])
            nc = len([x for x in cols if x_left - 3 <= x <= x_right + 3])
            if nr < 4 or nc < 4:
                continue
            rect = fitz.Rect((W - cw + x_left) / zoom, (H - ch + y_top) / zoom,
                             (W - cw + x_right) / zoom, (H - ch + y_bot) / zoom)
            return {"rect": rect, "source": "grid", "inkPct": round(float(ink.mean() * 100), 1),
                    "sizeMM": [round(rect.width / 72 * 25.4, 1), round(rect.height / 72 * 25.4, 1)]}
    return None


def _detect_page(page: fitz.Page, grid_fallback: bool) -> tuple[list[dict], bool]:
    """Найти штампы на странице (в координатах отображения). Возвращает (регионы, рендерили ли)."""
    pw, ph = page.rect.width, page.rect.height
    zoom = max(0.55, min(1.5, 1500.0 / max(pw, ph)))
    arr = None
    rendered = False
    regions: list[dict] = []
    if _page_may_have_stamp(page):
        arr = _render_rgb(page, zoom)
        rendered = True
        regions = _detect_colour_regions(arr, zoom, pw, ph)
    if not regions and grid_fallback:
        if arr is None:
            arr = _render_rgb(page, zoom)
            rendered = True
        g = _detect_grid_region(arr, zoom, pw, ph)
        if g:
            regions = [g]
    if regions:
        # Немного расширяем область, чтобы белая подложка закрыла края старого штампа.
        pad = 1.2 * 72.0 / 25.4
        for r in regions:
            r["cover"] = fitz.Rect(max(0, r["rect"].x0 - pad), max(0, r["rect"].y0 - pad),
                                   min(pw, r["rect"].x1 + pad), min(ph, r["rect"].y1 + pad))
    return regions, rendered


def _stamp_variants(stamp_pil: Image.Image) -> dict[int, bytes]:
    """PNG штампа для поворотов страницы (0/90/180/270)."""
    out: dict[int, bytes] = {}
    for rot in (0, 90, 180, 270):
        im = stamp_pil if rot == 0 else stamp_pil.rotate(rot, expand=True, resample=Image.BICUBIC)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        out[rot] = buf.getvalue()
    return out


def _replace_on_page(page: fitz.Page, regions: list[dict], variants: dict[int, bytes], fit_mode: str) -> None:
    """Закрыть старые штампы и вставить новый с подгоном масштаба."""
    rot = int(page.rotation or 0) % 360
    display_rects = [r["cover"] for r in regions]
    # 1) Текстовый слой старого штампа — в redaction (графика листа не трогается).
    for dr in display_rects:
        inner = dr * page.derotation_matrix
        try:
            page.add_redact_annot(inner, fill=(1, 1, 1))
        except Exception:
            pass
    try:
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    except Exception:
        pass
    # 2) Белая подложка + новый штамп.
    stream = variants.get(rot) or variants.get(0)
    for dr in display_rects:
        inner = dr * page.derotation_matrix
        try:
            page.draw_rect(inner, color=None, fill=(1, 1, 1), width=0, overlay=True)
        except Exception:
            pass
        try:
            page.insert_image(inner, stream=stream, keep_proportion=(fit_mode != "stretch"), overlay=True)
        except Exception as exc:  # noqa: BLE001
            raise Tom2Error(f"Не удалось вставить штамп на страницу: {exc}") from exc


# ════════════════════════════════════════════════════════════════════════
#  ТИТУЛ, СОДЕРЖАНИЕ, НУМЕРАЦИЯ
# ════════════════════════════════════════════════════════════════════════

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


def _put(page: fitz.Page, x: float, y: float, s: str, size: float = 10, color=INK,
         align: int = 0, width: float | None = None, bold: bool = False) -> None:
    if not s:
        return
    if align == 1 and width is not None:
        x = x + (width - FONT.text_length(s, fontsize=size)) / 2.0
    kw = {"fontname": "Atlas", "fontsize": size, "color": color}
    if bold:
        kw.update(render_mode=2, border_width=0.028)
    page.insert_text((x, y), s, **kw)


def _put_center(page: fitz.Page, y: float, s: str, size: float, color=INK, bold: bool = False) -> None:
    _put(page, LM, y, s, size, color, align=1, width=CONTENT_W, bold=bold)


def _put_wrap(page: fitz.Page, x: float, y: float, s: str, size: float, width: float, color=INK,
              align: int = 0, lineheight: float = 1.36, bold: bool = False) -> float:
    for ln in wrap_lines(s, size, width):
        _put(page, x, y, ln, size, color, align=align, width=width, bold=bold)
        y += size * lineheight
    return y


class FlowDoc:
    """Простой потоковый документ A4 для содержания."""

    def __init__(self, header: str, right: str = "ТОМ 2 · ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ · ДЕМО"):
        self.doc = fitz.open()
        self.header = header
        self.right = right
        self.page = None
        self.y = 0.0
        self.new_page()

    def new_page(self) -> None:
        page = self.doc.new_page(width=A4W, height=A4H)
        page.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
        _put(page, LM, 32, self.header, 7.4, MUTED)
        _put(page, A4W - RM - FONT.text_length(self.right, fontsize=7.4), 32, self.right, 7.4, MUTED)
        page.draw_line((LM, 39), (A4W - RM, 39), color=LINE, width=0.5)
        self.page, self.y = page, 56.0

    def ensure(self, h: float) -> None:
        if self.y + h > A4H - BOTTOM:
            self.new_page()

    def table(self, headers: list[str], rows: list[list[str]], widths: list[float],
              size: float = 8.6, header_fill=(0.90, 0.87, 0.80)) -> None:
        total = sum(widths)
        widths = [w * CONTENT_W / total for w in widths]
        pad = 3.4
        lh = size * 1.28

        def row_lines(row):
            return [wrap_lines(str(c), size, widths[j] - 2 * pad) for j, c in enumerate(row)]

        def row_height(lines):
            return max(17.0, max(len(x) for x in lines) * lh + 2 * pad)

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
        self.ensure(hh + 22)
        draw_row(head_lines, hh, fill=header_fill)
        for row in rows:
            lines = row_lines(row)
            rh = row_height(lines)
            if self.y + rh > A4H - BOTTOM:
                self.new_page()
                draw_row(head_lines, hh, fill=header_fill)
            draw_row(lines, rh)
        self.y += 10


def build_title_page(profile: dict, stamp_pil: Image.Image) -> fitz.Document:
    doc = fitz.open()
    page = doc.new_page(width=A4W, height=A4H)
    page.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
    # Крупная маркировка «ДЕМО» добавляется общим оверлеем вместе с колонтитулом.
    _put(page, LM, 56, "AI-ИД · ДЕМО-СБОРКА ТОМА", 8.0, MUTED)
    right = "ТОМ 2 · ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ"
    _put(page, A4W - RM - FONT.text_length(right, fontsize=8.0), 56, right, 8.0, MUTED)
    page.draw_line((LM, 64), (A4W - RM, 64), color=LINE, width=0.6)

    _put_center(page, 116, "ИСПОЛНИТЕЛЬНАЯ ДОКУМЕНТАЦИЯ", 14.5, GOLD, bold=True)
    page.draw_line((A4W / 2 - 56, 130), (A4W / 2 + 56, 130), color=GOLD, width=0.9)
    _put_center(page, 206, "ТОМ 2", 58, INK, bold=True)
    _put_center(page, 246, "ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ", 22, INK, bold=True)
    page.draw_line((LM, 264), (A4W - RM, 264), color=GOLD, width=0.7)

    y = 300.0
    obj_lines = wrap_lines(profile.get("object") or "Объект капитального строительства", 15.0, CONTENT_W - 40)
    for ln in obj_lines[:4]:
        _put_center(page, y, ln, 15.0, INK)
        y += 21.0
    y += 4
    sub = profile.get("subtitle") or "Проектная документация с заменой штампов · демонстрационный комплект"
    y = _put_wrap(page, LM + 20, y, sub, 9.6, CONTENT_W - 40, MUTED, align=1)
    y += 18

    # ── Паспорт тома: данные, перенесённые из перерисованного штампа ──
    top = max(430.0, y)
    _put(page, LM, top, "ПАСПОРТ ТОМА", 10.0, GOLD, bold=True)
    page.draw_line((LM, top + 6), (LM + 268, top + 6), color=GOLD, width=0.5)
    req = profile.get("requisites") or {}
    inn, kpp = req.get("inn") or "", req.get("kpp") or ""
    inn_kpp = " / ".join(x for x in (inn, kpp) if x)
    rows = [
        ("Организация", req.get("organization") or "не указана"),
        ("ИНН / КПП", inn_kpp or "не указаны"),
        ("ОГРН", req.get("ogrn") or ""),
        ("Адрес", req.get("address") or ""),
        ("Телефон", req.get("phone") or ""),
        ("E-mail", req.get("email") or ""),
        ("Сделал", req.get("made_by") or ""),
        ("Проверил", req.get("checked_by") or ""),
        ("Исходные материалы", f"{profile.get('files') or 0} PDF · {profile.get('sourcePages') or 0} стр."),
        ("Год", str(profile.get("year") or "")),
    ]
    rows = [(k, v) for k, v in rows if v]
    ty = top + 24.0
    key_w = 84.0
    val_w = 184.0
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
    rows_end = ty

    # ── Штамп: очищенный, прозрачный, вписан по пропорциям ────────────
    box = fitz.Rect(346, top - 6, 560, top + 168)
    page.draw_rect(box, color=(0.82, 0.78, 0.70), width=0.5, fill=(0.992, 0.984, 0.968))
    iw, ih = stamp_pil.size
    max_w, max_h = 196.0, 104.0
    sw = min(max_w, max_h * iw / max(ih, 1))
    sh = sw * ih / max(iw, 1)
    if sh > max_h:
        sh = max_h
        sw = sh * iw / max(ih, 1)
    sx = box.x0 + (box.width - sw) / 2.0
    sy = box.y0 + 12.0 + (max_h - sh) / 2.0
    sbuf = io.BytesIO()
    stamp_pil.save(sbuf, "PNG", optimize=True)
    page.insert_image(fitz.Rect(sx, sy, sx + sw, sy + sh), stream=sbuf.getvalue(), keep_proportion=True)
    cap = "Штамп ИД · перерисован с загруженного оригинала"
    _put(page, box.x0, box.y1 - 22, cap[:56], 6.4, MUTED, align=1, width=box.width)
    _put(page, box.x0, box.y1 - 12, "данные перенесены в паспорт тома", 6.4, MUTED, align=1, width=box.width)

    dy = min(A4H - 92, max(rows_end + 26, box.y1 + 30))
    page.draw_line((LM, dy - 14), (A4W - RM, dy - 14), color=LINE, width=0.5)
    _put_center(page, dy + 2, "Демонстрационный комплект, собранный из загруженных PDF.", 9.4, MUTED)
    _put_center(page, dy + 17, "Не является официальной исполнительной документацией. Все листы помечены «ДЕМО».",
                8.6, DEMO_INK)
    return doc


def build_toc(entries: list[tuple[str, int, int]], profile: dict, toc_pages: int) -> fitz.Document:
    fd = FlowDoc("AI-ИД · ДЕМО-СБОРКА ТОМА 2")
    fd.y = 92
    _put_center(fd.page, fd.y, "СОДЕРЖАНИЕ", 25, INK, bold=True)
    fd.y += 26
    _put_center(fd.page, fd.y, "Том 2. Исполнительные схемы", 11.0, MUTED)
    fd.y += 20
    fd.y = _put_wrap(fd.page, LM, fd.y, profile.get("object") or "", 10.0, CONTENT_W, MUTED, align=1)
    fd.y += 16
    rows = [[str(i + 1), name, (str(a) if a == b else f"{a}–{b}")] for i, (name, a, b) in enumerate(entries)]
    fd.table(["№", "Наименование", "Страницы"], rows, [30, 408, 62], size=9.0)
    fd.y += 4
    total = entries[-1][2] if entries else 0
    note = (f"Всего страниц в томе: {total}. Нумерация сквозная, включая титульный лист и содержание "
            f"({toc_pages} стр.).")
    fd.y = _put_wrap(fd.page, LM, fd.y, note, 8.6, CONTENT_W, MUTED)
    return fd.doc


def _add_page_overlays(final: fitz.Document, start: int = 0,
                       label: str = "AI-ИД · ДЕМО-СБОРКА · ТОМ 2 · ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ · ДЕМО") -> None:
    """Колонтитул с «ДЕМО» и сквозной номер на каждой странице тома."""
    for i in range(start, final.page_count):
        page = final[i]
        # Исходные страницы не знают шрифт «Atlas» — регистрируем его на каждой
        # странице перед колонтитулом (для сгенерированных титула/содержания
        # вызов безвреден: шрифт уже есть).
        try:
            page.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
        except Exception:
            pass
        w, h = page.rect.width, page.rect.height
        rot = int(page.rotation or 0) % 360
        # Координаты ниже — в системе отображения (как видит читатель). Для
        # страниц с /Rotate переводим их в неповёрнутую систему листа, а текст
        # разворачиваем на угол поворота, чтобы он остался горизонтальным.
        def pt(x: float, y: float) -> fitz.Point:
            p = fitz.Point(x, y)
            return p * page.derotation_matrix if rot else p

        def rc(r: fitz.Rect) -> fitz.Rect:
            return r * page.derotation_matrix if rot else r

        def text(p, s: str, size: float, color, opacity: float | None = None) -> None:
            kw = {"fontname": "Atlas", "fontsize": size, "color": color, "rotate": rot, "overlay": True}
            if opacity is not None:
                kw["fill_opacity"] = opacity
            page.insert_text(p, s, **kw)

        fs = max(5.2, min(8.6, min(w, h) * 0.0095))
        x = max(10.0, w * 0.02)
        y = h - max(9.0, fs * 1.4)
        num = str(i + 1)
        nw = FONT.text_length(num, fontsize=fs + 1.0)
        page.draw_rect(rc(fitz.Rect(x - 3, y - fs - 2.5, w - x + 3, y + 4)), color=None, fill=(1, 1, 1),
                       fill_opacity=0.78, overlay=True)
        text(pt(x, y), label, fs, DEMO_INK)
        text(pt(w - x - nw, y - 0.3), num, fs + 1.0, INK)
        # Крупная полупрозрачная маркировка «ДЕМО» по центру (поверх содержимого, очень светлая).
        wm = "ДЕМО"
        fs2 = min(w, h) * 0.17
        tw = FONT.text_length(wm, fontsize=fs2)
        try:
            text(pt((w - tw) / 2.0, h / 2.0 + fs2 * 0.28), wm, fs2, (0.80, 0.76, 0.70), 0.22)
        except Exception:
            text(pt((w - tw) / 2.0, h / 2.0 + fs2 * 0.28), wm, fs2, (0.90, 0.88, 0.84))


def _quality(checks: list[dict]) -> dict:
    ok = sum(1 for c in checks if c["ok"])
    issues = [c["detail"] for c in checks if not c["ok"] and c["detail"]]
    return {"status": "ok" if ok == len(checks) else "attention",
            "score": int(round(100.0 * ok / max(1, len(checks)))), "checks": checks, "issues": issues}


# ════════════════════════════════════════════════════════════════════════
#  СБОРКА ТОМА
# ════════════════════════════════════════════════════════════════════════

def _safe_name(name: str) -> str:
    base = re.sub(r"\.pdf$", "", name, flags=re.I)
    base = re.sub(r"[^0-9A-Za-zА-Яа-яЁё._ -]+", "_", base).strip(" ._")
    return (base or "Лист")[:80]


def build_volume(files: list[dict], stamp: dict, options: dict | None = None) -> dict:
    """Собрать демонстрационный Том 2. Возвращает pdf, zip и summary."""
    if cv2 is None:
        raise Tom2Error("Для обработки штампов нужен OpenCV (cv2) — модуль не установлен.")
    options = options if isinstance(options, dict) else {}

    # 1) Входные PDF: проверяем формат, размеры, страницы, шифрование.
    if not isinstance(files, list) or not files:
        raise Tom2Error("Загрузите хотя бы один проектный PDF. Можно несколько файлов.")
    if len(files) > MAX_FILES:
        raise Tom2Error(f"Слишком много файлов: {len(files)} (лимит {MAX_FILES}).")
    pdf_items: list[tuple[str, bytes]] = []
    total_bytes = 0
    for item in files:
        name, raw = decode_b64(item, MAX_FILE, "PDF")
        if ext_of(name) != "pdf":
            raise Tom2Error(f"Файл «{name}» не PDF. Загрузите проектные PDF-файлы.")
        total_bytes += len(raw)
        if total_bytes > MAX_TOTAL:
            raise Tom2Error("Суммарный размер PDF больше 60 МБ — уменьшите набор или сожмите файлы.")
        if not raw.lstrip().startswith(b"%PDF"):
            raise Tom2Error(f"Файл «{name}» повреждён или не является PDF.")
        pdf_items.append((name, raw))

    # 2) Штамп: очищенный RGBA PNG + отредактированные поля.
    if not isinstance(stamp, dict) or not stamp.get("image"):
        raise Tom2Error("Загрузите штамп ИД: без него нельзя заменить старые штампы и заполнить титул.")
    n, png_bytes = decode_b64({"name": "stamp.png", "data": stamp.get("image")}, MAX_STAMP, "штамп")
    try:
        stamp_pil = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    except Exception as exc:
        raise Tom2Error("Очищенное изображение штампа повреждено — загрузите штамп заново.") from exc
    if stamp_pil.width < 40 or stamp_pil.height < 20:
        raise Tom2Error("Изображение штампа слишком маленькое.")
    fields = normalize_fields(options.get("fields") or stamp.get("fields") or {})
    organization = clean(options.get("organization")) or fields.get("organization") or ""
    fields["organization"] = organization
    stamp_pil.thumbnail((1800, 1200), Image.LANCZOS)

    fit_mode = "stretch" if str(options.get("fit") or "").lower() == "stretch" else "contain"
    grid_fallback = bool(options.get("gridFallback"))
    object_name = clean(options.get("object"))[:300] or "Объект капитального строительства"
    year = re.sub(r"\D", "", str(options.get("year") or ""))[:4] or str(datetime.now(MSK).year)
    subtitle = clean(options.get("subtitle"))[:240] or \
        "Проектная документация с заменой штампов · демонстрационный комплект"
    title = clean(options.get("title"))[:160] or "ТОМ 2. ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ"

    # 3) Обработка PDF: ищем и заменяем штампы постранично.
    variants = _stamp_variants(stamp_pil)
    warnings: list[str] = []
    processed: list[dict] = []
    total_pages = 0
    total_found = 0
    total_replaced = 0
    grid_used = False
    for name, raw in pdf_items:
        try:
            doc = fitz.open(stream=raw, filetype="pdf")
        except Exception as exc:
            raise Tom2Error(f"Не удалось открыть PDF «{name}»: файл повреждён.") from exc
        if doc.needs_pass:
            doc.close()
            raise Tom2Error(f"PDF «{name}» защищён паролем — снимите защиту и загрузите снова.")
        if doc.page_count == 0:
            doc.close()
            raise Tom2Error(f"В PDF «{name}» нет страниц.")
        if total_pages + doc.page_count > MAX_PAGES:
            doc.close()
            raise Tom2Error(f"Слишком много страниц: лимит {MAX_PAGES} на том. "
                            f"Разделите комплект на части или уменьшите число файлов.")
        stamp_pages: list[int] = []
        found_here = 0
        replaced_here = 0
        sources_here: list[str] = []
        for pno in range(doc.page_count):
            page = doc[pno]
            try:
                regions, _rendered = _detect_page(page, grid_fallback)
            except Exception:
                regions = []
            if not regions:
                continue
            _replace_on_page(page, regions, variants, fit_mode)
            stamp_pages.append(pno + 1)
            found_here += len(regions)
            replaced_here += len(regions)
            sources_here.extend(r.get("source", "") for r in regions)
            if any(r.get("source") == "grid" for r in regions):
                grid_used = True
        total_pages += doc.page_count
        total_found += found_here
        total_replaced += replaced_here
        processed.append({"name": name, "doc": doc, "pages": doc.page_count, "found": found_here,
                          "replaced": replaced_here, "stampPages": stamp_pages,
                          "sources": sorted(set(sources_here))})
        if found_here == 0:
            warnings.append(f"«{name}»: цветные штампы не найдены — листы включены без замены. Проверьте вручную.")
        elif any(s == "grid" for s in sources_here):
            warnings.append(f"«{name}»: часть штампов найдена по сетке — проверьте, что заменён именно штамп, "
                            f"а не основная надпись листа.")
    if total_pages == 0:
        raise Tom2Error("В загруженных PDF нет страниц.")
    if total_found == 0:
        warnings.append("Штампы в PDF не найдены: проверьте, что они цветные (синие/фиолетовые/красные) "
                        "или включите поиск чёрно-белых штампов по сетке 185×55 / 185×40 мм.")

    # 4) Титул и содержание: считаем страницы содержания до стабилизации.
    file_infos = [{"name": p["name"], "pages": p["pages"]} for p in processed]
    toc_pages = 1
    entries: list[tuple[str, int, int]] = []
    for _ in range(5):
        total_guess = 1 + toc_pages + total_pages
        entries = [("Титульный лист", 1, 1), ("Содержание", 2, 1 + toc_pages)]
        start = 2 + toc_pages
        for p in processed:
            entries.append((_safe_name(p["name"]), start, start + p["pages"] - 1))
            start += p["pages"]
        profile_toc = {"object": object_name}
        toc_doc = build_toc(entries, profile_toc, toc_pages)
        got = toc_doc.page_count
        toc_doc.close()
        if got == toc_pages:
            break
        toc_pages = got
    total_guess = 1 + toc_pages + total_pages
    entries = [("Титульный лист", 1, 1), ("Содержание", 2, 1 + toc_pages)]
    start = 2 + toc_pages
    for p in processed:
        entries.append((_safe_name(p["name"]), start, start + p["pages"] - 1))
        start += p["pages"]

    profile = {
        "object": object_name, "subtitle": subtitle, "year": year,
        "requisites": {k: fields.get(k, "") for k in ("organization", "inn", "kpp", "ogrn", "okpo",
                                                      "address", "phone", "email", "made_by", "checked_by")},
        "files": len(processed), "sourcePages": total_pages, "title": title,
    }
    title_doc = build_title_page(profile, stamp_pil)
    toc_doc = build_toc(entries, {"object": object_name}, toc_pages)
    if title_doc.page_count != 1:
        raise Tom2Error("Титульный лист не поместился на одну страницу — сократите описание объекта.")
    if toc_doc.page_count != toc_pages:
        raise Tom2Error("Не удалось стабилизировать число страниц содержания.")
    if 1 + toc_pages + total_pages != total_guess:
        raise Tom2Error("Внутренняя ошибка нумерации тома.")

    # 5) Сборка: титул + содержание + обработанные PDF.
    final = fitz.open()
    final.insert_pdf(title_doc)
    final.insert_pdf(toc_doc)
    for p in processed:
        final.insert_pdf(p["doc"])
    if final.page_count != total_guess:
        raise Tom2Error(f"Внутренняя ошибка нумерации: {final.page_count} != {total_guess}")
    _add_page_overlays(final, 0)
    try:
        final.subset_fonts()
    except Exception:
        pass
    pdf_buf = io.BytesIO()
    final.save(pdf_buf, garbage=3, deflate=True)
    pdf_bytes = pdf_buf.getvalue()

    # 6) ZIP: титул, содержание, каждый обработанный PDF (страницы из итогового документа).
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
        add_range("01_Содержание.pdf", 2, 1 + toc_pages)
        for i, (p, e) in enumerate(zip(processed, entries[2:]), 2):
            add_range(f"{i:02d}_{_safe_name(p['name'])}.pdf", e[1], e[2])

    # 7) Сводка для интерфейса.
    files_summary = []
    for p, e in zip(processed, entries[2:]):
        files_summary.append({
            "name": p["name"], "pages": p["pages"], "start": e[1], "end": e[2],
            "stampsFound": p["found"], "stampsReplaced": p["replaced"],
            "stampPages": p["stampPages"][:120], "sources": p["sources"],
        })
    contents = [{"no": i + 1, "name": n, "start": a, "end": b}
                for i, (n, a, b) in enumerate(entries)]
    checks = [
        {"id": "title", "label": "Титульный лист", "ok": True,
         "detail": "объект, организация, реквизиты штампа и год"},
        {"id": "signatories", "label": "Подписанты", "ok": True,
         "detail": _signatories_detail(fields)},
        {"id": "toc", "label": "Содержание", "ok": True,
         "detail": f"{len(entries)} записей · {toc_pages} стр. · диапазоны сверены со страницами"},
        {"id": "numbering", "label": "Сквозная нумерация", "ok": True,
         "detail": f"1–{total_guess} на каждой странице, включая титул и содержание"},
        {"id": "stamps", "label": "Замена штампов", "ok": total_replaced > 0,
         "detail": (f"заменено {total_replaced} из {total_found} найденных"
                    + (" · есть поиск по сетке" if grid_used else "")) if total_found else
                   "штампы не найдены — листы включены без замены"},
        {"id": "demo", "label": "Маркировка ДЕМО", "ok": True,
         "detail": "каждая страница помечена «ДЕМО» и дисклеймером"},
    ]
    quality = _quality(checks)
    for p in processed:
        p["doc"].close()
    final.close()

    summary = {
        "pages": total_guess,
        "title": title,
        "object": object_name,
        "organization": organization,
        "year": year,
        "tocPages": toc_pages,
        "sourcePages": total_pages,
        "files": files_summary,
        "contents": contents,
        "stamps": {"found": total_found, "replaced": total_replaced, "gridFallback": grid_used,
                   "fit": fit_mode, "pages": sum(len(f["stampPages"]) for f in files_summary)},
        "requisites": fields,
        "warnings": _dedupe(warnings),
        "quality": quality,
        "demo": True,
    }
    return {"pdf": pdf_bytes, "zip": zip_buf.getvalue(), "summary": summary}


def _signatories_detail(fields: dict) -> str:
    """Строка для проверки качества: только ФИО, без подписей и дублирования."""
    parts = []
    if fields.get("made_by"):
        parts.append(f"Сделал: {fields['made_by']}")
    if fields.get("checked_by"):
        parts.append(f"Проверил: {fields['checked_by']}")
    if not parts:
        return "не указаны — ФИО можно вписать, подписи ставятся от руки после печати"
    return " · ".join(parts) + " · подписи не добавлены, ставятся от руки"
