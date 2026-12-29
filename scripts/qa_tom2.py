# -*- coding: utf-8 -*-
"""QA ТОМ 2 «Исполнительные схемы».

Проверяет на синтетических данных:
  • перерисовку штампа (прозрачный RGBA, выравнивание наклона) и OCR реквизитов;
  • замену штампов в PDF: векторный синий, вставленный PNG, повёрнутая страница,
    чёрно-белая сетка 185×55, лист без штампа;
  • сборку тома: титул, содержание, сквозная нумерация 1–N, PDF и ZIP, «ДЕМО»;
  • API /api/tom2/stamp/analyze и /api/tom2/build, понятные ошибки;
  • UI: загрузка файлов, сборка, результат, скачивание, desktop/mobile, 0 ошибок консоли.

Запуск:  python scripts/qa_tom2.py [--keep]
Исходники и сборки после прогона удаляются (кроме docs/screens/tom2-*.png).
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
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
BASE = "http://127.0.0.1:8787"
QA_DIR = ROOT / "runtime" / "qa-tom2"
SHOTS = ROOT / "docs" / "screens"
SHOTS.mkdir(parents=True, exist_ok=True)
FONT_PATH = ROOT / "public" / "fonts" / "cambria-regular.ttf"
FF = fitz.Font(fontfile=str(FONT_PATH))
BLUE = (0.11, 0.23, 0.52)
BLUE_RGB = (28, 59, 133)
KEEP = "--keep" in sys.argv
CREATED_BUILDS: list[str] = []
REPORT: dict = {"steps": []}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


def norm(t: str) -> str:
    """Cambria в PDF отдаёт неразрывные пробелы/дефисы — для поиска нормализуем."""
    return (t or "").replace("\u00a0", " ").replace("\u2011", "-")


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
    parsed = None
    try:
        parsed = json.loads(body.decode("utf-8"))
    except Exception:
        pass
    if status not in expected:
        raise AssertionError(f"POST {path}: ожидался статус {expected}, получен {status}: {body[:300]!r}")
    return status, parsed


def api_get_bytes(path: str) -> bytes:
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        check(r.status == 200, f"GET {path}: {r.status}")
        return r.read()


# ─────────────────────────── синтетические данные ───────────────────────────

def pick_font(size: int, bold: bool = False):
    cands = [r"C:\Windows\Fonts\isocpeui.ttf", r"C:\Windows\Fonts\isocpeur.ttf",
             r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
             r"C:\Windows\Fonts\DejaVuSans.ttf"]
    for c in cands:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_stamp() -> tuple[Path, dict]:
    W, H = 1800, 560
    im = Image.new("RGB", (W, H), (250, 249, 244))
    rng = np.random.default_rng(3)
    arr = np.asarray(im).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    arr = np.clip(arr - (xx / W * 10 + yy / H * 8)[..., None] + rng.normal(0, 1.4, (H, W, 1)), 0, 255).astype(np.uint8)
    im = Image.fromarray(arr)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([40, 36, W - 40, H - 36], radius=22, outline=BLUE_RGB, width=9)
    d.rounded_rectangle([58, 54, W - 58, H - 54], radius=12, outline=BLUE_RGB, width=3)

    def center(y, text, f):
        w = d.textlength(text, font=f)
        d.text(((W - w) / 2, y), text, font=f, fill=BLUE_RGB)

    center(78, "ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ", pick_font(40))
    center(140, "«СтройПроект»", pick_font(104))
    center(272, "ИНН 3662123456    КПП 366201001", pick_font(52))
    center(342, "ОГРН 1153668012345", pick_font(52))
    center(412, "г. Воронеж, ул. Тестовая, д. 1, тел. +7 (473) 200-10-20", pick_font(42))
    center(478, "Для документов", pick_font(40))
    # Наклон 3.2° и «бумага» вокруг — как у реального скана.
    im = im.rotate(3.2, resample=Image.BICUBIC, expand=True, fillcolor=(250, 249, 244))
    path = QA_DIR / "stamp-source.jpg"
    im.save(path, "JPEG", quality=84)
    return path, {"inn": "3662123456", "kpp": "366201001", "ogrn": "1153668012345",
                  "phone": "+7 (473) 200-10-20"}


def _ptext(pg, x, y, s, size=10, color=(0.1, 0.1, 0.1)):
    pg.insert_text((x, y), s, fontname="Atlas", fontsize=size, color=color)


def _base_sheet(pg, title):
    w, h = pg.rect.width, pg.rect.height
    pg.draw_rect(fitz.Rect(20, 20, w - 20, h - 20), color=(0.25, 0.25, 0.25), width=0.8)
    _ptext(pg, 40, 48, title, 15)
    _ptext(pg, 40, 66, "СИСТЕМА АОВ · ПЛАН РАСПОЛОЖЕНИЯ ОБОРУДОВАНИЯ", 9, color=(0.3, 0.3, 0.3))
    for i in range(4):
        pg.draw_rect(fitz.Rect(50 + i * 120, 110, 140 + i * 120, 330), color=(0.15, 0.15, 0.15), width=1.0)
        _ptext(pg, 60 + i * 120, 126, f"Пом. {101 + i}", 8)
    pg.draw_line((50, 360), (700, 360), color=(0.15, 0.15, 0.15), width=0.7)
    _ptext(pg, 50, 380, "Условные обозначения: — кабель; ○ датчик; ▣ шкаф автоматизации.", 8.5, color=(0.25, 0.25, 0.25))
    tb = fitz.Rect(w - 330, h - 80, w - 22, h - 22)
    pg.draw_rect(tb, color=(0.2, 0.2, 0.2), width=0.8)
    pg.draw_line((tb.x0 + 140, tb.y0), (tb.x0 + 140, tb.y1), color=(0.2, 0.2, 0.2), width=0.6)
    pg.draw_line((tb.x0, tb.y0 + 24), (tb.x1, tb.y0 + 24), color=(0.2, 0.2, 0.2), width=0.6)
    _ptext(pg, tb.x0 + 6, tb.y0 + 16, "Схема ОВ. Лист 1", 8.5)
    _ptext(pg, tb.x0 + 148, tb.y0 + 16, "Стадия Р", 8.5)
    _ptext(pg, tb.x0 + 6, tb.y0 + 38, "ООО «СтарыйПроект»", 8.5)
    _ptext(pg, tb.x0 + 148, tb.y0 + 56, "Лист 1", 8.5)


def _new_page(doc, w=842, h=595):
    pg = doc.new_page(width=w, height=h)
    pg.insert_font(fontname="Atlas", fontfile=str(FONT_PATH))
    return pg


def _vector_stamp(pg, rect):
    pg.draw_rect(rect, color=BLUE, width=2.2)
    pg.draw_rect(fitz.Rect(rect.x0 + 5, rect.y0 + 5, rect.x1 - 5, rect.y1 - 5), color=BLUE, width=0.7)
    lines = [("ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ", 7.5), ("«СтарыйПодрядчик»", 19),
             ("ИНН 7700000000  КПП 770001001", 9.5), ("ОГРН 1027700000000", 9.5),
             ("г. Москва, ул. Старая, д. 5, тел. +7 (495) 000-00-00", 8.2), ("Для документов", 8.2)]
    yy = rect.y0 + 19
    for s, sz in lines:
        w = FF.text_length(s, fontsize=sz)
        pg.insert_text(((rect.x0 + rect.x1 - w) / 2, yy), s, fontname="Atlas", fontsize=sz, color=BLUE)
        yy += sz * 1.35 + 2.2


def make_pdfs(stamp_clean_png: Path) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    docs: list[tuple[str, fitz.Document]] = []

    doc = fitz.open()
    pg = _new_page(doc)
    _base_sheet(pg, "СХЕМА АВТОМАТИЗАЦИИ ОВ · ЛИСТ 1")
    _vector_stamp(pg, fitz.Rect(298, 330, 822, 486))
    docs.append(("01_Схема_АОВ.pdf", doc))

    doc = fitz.open()
    pg = _new_page(doc, 595, 842)
    _base_sheet(pg, "ПЛАН ВЕНТИЛЯЦИИ · ЛИСТ 2")
    pg.insert_image(fitz.Rect(330, 640, 560, 712), filename=str(stamp_clean_png), keep_proportion=True)
    docs.append(("02_План_Вентиляция.pdf", doc))

    doc = fitz.open()
    pg = _new_page(doc)
    _base_sheet(pg, "СХЕМА ЭЛЕКТРОСНАБЖЕНИЯ · ЛИСТ 3")
    pg.insert_image(fitz.Rect(298, 330, 822, 486), filename=str(stamp_clean_png), keep_proportion=True)
    pg.set_rotation(90)
    docs.append(("03_Схема_с_поворотом.pdf", doc))

    doc = fitz.open()
    # Специально без шрифта Atlas: проверяем, что колонтитул сам регистрирует
    # шрифт на исходной странице (реальный PDF так и устроен).
    pg = doc.new_page(width=842, height=595)
    pg.insert_text((40, 48), "SHEET WITHOUT STAMP", fontsize=15)
    pg.insert_text((40, 70), "No colour stamp on this page", fontsize=9)
    for i in range(3):
        pg.draw_rect(fitz.Rect(60 + i * 130, 120, 150 + i * 130, 330), color=(0.15, 0.15, 0.15), width=1.0)
    docs.append(("04_Без_штампа.pdf", doc))

    doc = fitz.open()
    pg = _new_page(doc)
    _base_sheet(pg, "СХЕМА С ЧЁРНО-БЕЛОЙ СЕТКОЙ (ФОРМА 3)")
    mm = 72 / 25.4
    x1, y1 = 842 - 22, 595 - 22
    x0, y0 = x1 - 185 * mm, y1 - 55 * mm
    for r in (0, 5.5, 11, 16.5, 22, 27.5, 33, 38.5, 44, 49.5, 55):
        pg.draw_line((x0, y0 + r * mm), (x1, y0 + r * mm), color=(0.12, 0.12, 0.12), width=1.0 if r in (0, 11, 22, 33, 55) else 0.5)
    for c in (0, 15, 30, 45, 60, 70, 95, 120, 150, 185):
        pg.draw_line((x0 + c * mm, y0), (x0 + c * mm, y1), color=(0.12, 0.12, 0.12), width=1.0 if c in (0, 60, 120, 185) else 0.5)
    _ptext(pg, x0 + 4 * mm, y0 + 9 * mm, "Изм.", 6.5)
    _ptext(pg, x0 + 18 * mm, y0 + 9 * mm, "Лист", 6.5)
    _ptext(pg, x0 + 34 * mm, y0 + 9 * mm, "№ докум.", 6.5)
    _ptext(pg, x0 + 64 * mm, y0 + 9 * mm, "Подп.", 6.5)
    _ptext(pg, x0 + 74 * mm, y0 + 9 * mm, "Дата", 6.5)
    _ptext(pg, x0 + 4 * mm, y0 + 20 * mm, "Разраб.", 6.5)
    _ptext(pg, x0 + 64 * mm, y0 + 20 * mm, "Иванов", 6.5)
    _ptext(pg, x0 + 4 * mm, y0 + 42 * mm, "Проверил", 6.5)
    _ptext(pg, x0 + 4 * mm, y0 + 53 * mm, "Н. контр.", 6.5)
    docs.append(("05_Схема_с_сеткой.pdf", doc))

    for name, doc in docs:
        path = QA_DIR / name
        path.write_bytes(doc.tobytes(garbage=3, deflate=True))
        doc.close()
        out.append((name, path))
    return out


def payload_of(pdfs):
    return [{"name": n, "data": base64.b64encode(p.read_bytes()).decode("ascii")} for n, p in pdfs]


# ─────────────────────────── проверки движка/API ───────────────────────────

def test_api(pdf_payload, stamp_path, source):
    # 0) Разбор подписантов со штампа: два независимых ФИО, без дублирования.
    from tom2_engine import parse_stamp_text
    f_both, _ = parse_stamp_text("ООО «Тест»\nРазраб. Иванов И.И.\nПроверил: Петров П.П.")
    check(f_both["made_by"] == "Иванов И.И." and f_both["checked_by"] == "Петров П.П.",
          f"подписанты со штампа: {f_both['made_by']!r} / {f_both['checked_by']!r}")
    f_one, _ = parse_stamp_text("ООО «Тест»\nСделал: Сидоров С.С.")
    check(f_one["made_by"] == "Сидоров С.С." and f_one["checked_by"] == "",
          f"один подписант не должен дублироваться: {f_one['made_by']!r} / {f_one['checked_by']!r}")
    log("signatory_parse", both=[f_both["made_by"], f_both["checked_by"]], one=[f_one["made_by"], f_one["checked_by"]])

    # 1) Штамп: очистка + OCR + прозрачность.
    st_status, st = api_post("/api/tom2/stamp/analyze", {"image": {"name": stamp_path.name, "data": base64.b64encode(stamp_path.read_bytes()).decode()}})
    check(st_status == 200 and st["image"].startswith("data:image/png;base64,"), "analyze: нет PNG data URL")
    png = base64.b64decode(st["image"].split(",", 1)[1])
    im = Image.open(io.BytesIO(png))
    check(im.mode == "RGBA", f"штамп должен быть RGBA: {im.mode}")
    a = np.asarray(im.getchannel("A"))
    transp = float((a < 8).mean() * 100)
    opaque = float((a > 200).mean() * 100)
    check(transp > 55, f"фон удалён недостаточно: прозрачных {transp:.0f}%")
    check(opaque > 2, f"исчезли чернила: плотных {opaque:.0f}%")
    check(abs(st["metrics"]["skewDeg"]) > 1.5, f"наклон не определён: {st['metrics']['skewDeg']}")
    f = st["fields"]
    for k, v in source.items():
        check(f.get(k) == v, f"OCR {k}: ожидалось {v!r}, получено {f.get(k)!r}")
    check("Воронеж" in f.get("address", ""), f"адрес не распознан: {f.get('address')}")
    check("проект" in f.get("organization", "").lower(), f"организация не распознана: {f.get('organization')}")
    check(st["metrics"]["transparentPct"] > 55, "metrics.transparentPct")
    (QA_DIR / "stamp-clean.png").write_bytes(png)
    # До/после — для просмотра.
    before = Image.open(stamp_path).convert("RGB")
    after = Image.open(io.BytesIO(png))
    bw = 900
    bh = int(before.height * bw / before.width)
    canvas = Image.new("RGB", (bw, bh + 300 + 30), (245, 242, 236))
    canvas.paste(before.resize((bw, bh), Image.LANCZOS), (0, 0))
    checker = Image.new("RGB", (bw, 300), (246, 244, 239))
    cd = ImageDraw.Draw(checker)
    for y in range(0, 300, 20):
        for x in range(0, bw, 20):
            if (x // 20 + y // 20) % 2 == 0:
                cd.rectangle([x, y, x + 19, y + 19], fill=(233, 228, 219))
    stack = after.copy()
    stack.thumbnail((bw - 40, 260), Image.LANCZOS)
    checker.paste(stack, ((bw - stack.width) // 2, (300 - stack.height) // 2), stack)
    canvas.paste(checker, (0, bh + 30))
    canvas.save(SHOTS / "tom2-stamp-before-after.png")
    log("stamp_analyze", size=st["metrics"]["size"], skew=st["metrics"]["skewDeg"], transparent=round(transp, 1),
        org=f["organization"], inn=f["inn"], engine=st["engine"])

    # 2) Ошибочные запросы.
    status, err = api_post("/api/tom2/stamp/analyze", {"image": {"name": "x.txt", "data": "aGVsbG8="}}, expected=(422,))
    detail = err.get("detail", "")
    check("Не удалось открыть" in detail or "Штамп поддержан" in detail, f"непонятная ошибка изображения: {err}")
    status, err = api_post("/api/tom2/build", {"files": [], "stamp": {}, "options": {}}, expected=(422,))
    check("проектный PDF" in err.get("detail", ""), f"нет понятной ошибки без PDF: {err}")
    status, err = api_post("/api/tom2/build", {"files": [{"name": "note.txt", "data": "aGVsbG8="}], "stamp": {"image": st["image"]}, "options": {}}, expected=(422,))
    check("не PDF" in err.get("detail", ""), f"нет понятной ошибки не-PDF: {err}")
    status, err = api_post("/api/tom2/build", {"files": [{"name": "bad.pdf", "data": base64.b64encode(b"not a pdf").decode()}], "stamp": {"image": st["image"]}, "options": {}}, expected=(422,))
    check("повреждён" in err.get("detail", ""), f"нет понятной ошибки битого PDF: {err}")
    log("api_errors", checked=3)

    # 3) Сборка со штампом и поиском по сетке.
    fields = dict(f)
    fields["organization"] = "ООО «СтройПроект»"
    fields["made_by"] = "Иванов Иван Иванович"
    fields["checked_by"] = "Петров Пётр Петрович"
    payload = {"files": pdf_payload, "stamp": {"image": st["image"], "fields": fields},
               "options": {"fields": fields, "object": "Школа на 2000 мест по ул. Острогожская в г. Воронеже",
                           "year": "2026", "fit": "contain", "gridFallback": True}}
    t0 = time.time()
    status, res = api_post("/api/tom2/build", payload)
    took = round(time.time() - t0, 2)
    CREATED_BUILDS.append(res["id"])
    s = res
    check(s["pages"] == 7 and s["tocPages"] == 1 and s["sourcePages"] == 5, f"страницы: {s['pages']}/{s['tocPages']}/{s['sourcePages']}")
    check(s["stamps"]["found"] == 4 and s["stamps"]["replaced"] == 4, f"штампы: {s['stamps']}")
    check(s["stamps"]["gridFallback"] is True, "поиск по сетке не зафиксирован")
    per = {x["name"]: (x["stampsFound"], x["stampsReplaced"], x["sources"]) for x in s["files"]}
    check(per["01_Схема_АОВ.pdf"] == (1, 1, ["colour"]), f"векторный штамп: {per['01_Схема_АОВ.pdf']}")
    check(per["02_План_Вентиляция.pdf"] == (1, 1, ["colour"]), f"PNG-штамп: {per['02_План_Вентиляция.pdf']}")
    check(per["03_Схема_с_поворотом.pdf"] == (1, 1, ["colour"]), f"повёрнутый лист: {per['03_Схема_с_поворотом.pdf']}")
    check(per["04_Без_штампа.pdf"] == (0, 0, []), f"лист без штампа: {per['04_Без_штампа.pdf']}")
    check(per["05_Схема_с_сеткой.pdf"] == (1, 1, ["grid"]), f"сетка: {per['05_Схема_с_сеткой.pdf']}")
    check(len(s["warnings"]) == 2, f"предупреждения: {s['warnings']}")
    check(s["quality"]["status"] == "ok" and s["quality"]["score"] == 100, f"качество: {s['quality']}")
    check([(c["start"], c["end"]) for c in s["contents"]] == [(i, i) for i in range(1, 8)], f"содержание: {s['contents']}")
    check(s["demo"] is True and s["requisites"]["inn"] == source["inn"], "реквизиты/демо в сводке")
    log("build_grid", seconds=took, pages=s["pages"], stamps=s["stamps"], warnings=len(s["warnings"]))

    pdf_bytes = api_get_bytes(s["pdf"])
    zip_bytes = api_get_bytes(s["zip"])
    (QA_DIR / "result.pdf").write_bytes(pdf_bytes)
    d = fitz.open(stream=pdf_bytes, filetype="pdf")
    check(d.page_count == 7, f"в PDF {d.page_count} стр., ожидалось 7")
    title_txt = norm(d[0].get_text())
    for needle in ("ТОМ 2", "ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ", "Школа на 2000 мест", "СтройПроект", "3662123456", "366201001", "1153668012345", "+7 (473) 200", "2026", "ДЕМО",
                   "СДЕЛАЛ", "Иванов Иван Иванович", "ПРОВЕРИЛ", "Петров Пётр Петрович"):
        check(needle in title_txt, f"на титуле нет «{needle}»: {title_txt[:300]!r}")
    check(title_txt.count("Иванов Иван Иванович") == 1 and title_txt.count("Петров Пётр Петрович") == 1,
          "ФИО подписантов на титуле должны встречаться по одному разу")
    # Подписей быть не должно: на титуле единственное изображение — сам штамп.
    check(len(d[0].get_images(full=True)) == 1, f"на титуле лишние изображения (подписи?): {len(d[0].get_images(full=True))}")
    check("подписи не добавлены, ставятся от руки" in s["quality"]["checks"][1]["detail"], "нет пометки, что подписи ставятся от руки")
    toc_txt = norm(d[1].get_text())
    for needle in ("СОДЕРЖАНИЕ", "Титульный лист", "Содержание", "01_Схема_АОВ", "05_Схема_с_сеткой", "1", "7"):
        check(needle in toc_txt, f"в содержании нет «{needle}»")
    # Сквозная нумерация и «ДЕМО» на каждой странице.
    for i, page in enumerate(d):
        t = norm(page.get_text())
        check("ДЕМО" in t, f"стр. {i + 1}: нет маркировки ДЕМО")
        check(str(i + 1) in t, f"стр. {i + 1}: нет номера страницы")
        check("ДЕМО-СБОРКА" in t or "ДЕМО‑СБОРКА" in t, f"стр. {i + 1}: нет колонтитула")
    # Повёрнутая страница: новый штамп должен быть горизонтальным (шире, чем выше).
    pix = d[4].get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    blue = (arr[:, :, 2].astype(int) - arr[:, :, 0].astype(int) > 40) & (arr[:, :, 2] > 90)
    ys, xs = np.where(blue)
    bw, bh = xs.max() - xs.min(), ys.max() - ys.min()
    check(bw / max(bh, 1) > 2.4, f"на повёрнутой странице штамп не горизонтален: {bw}×{bh}")
    check(d[4].rotation == 90, "поворот страницы не сохранён")
    # Старый текст штампа вырезан из текстового слоя (redaction), новый штамп — картинка.
    check("СтарыйПодрядчик" not in norm(d[2].get_text()), "старый текст штампа остался в текстовом слое")
    check("«СтарыйПодрядчик»" not in norm(d[2].get_text()), "старый текст штампа остался в текстовом слое (кавычки)")
    # ZIP: титул, содержание и 5 PDF.
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = z.namelist()
        check(len(names) == 7 and names[0] == "00_Титульный_лист.pdf" and names[1] == "01_Содержание.pdf", f"ZIP: {names}")
        check(any(n.startswith("06_05_Схема_с_сеткой") for n in names), f"ZIP без последнего PDF: {names}")
        check(z.testzip() is None, "ZIP повреждён")
    log("volume_pdf_zip", pdf_bytes=len(pdf_bytes), zip_bytes=len(zip_bytes), zip_entries=len(names))

    # 4) Второй режим: без поиска по сетке + растяжение; файл 4 и 5 без замен.
    fields2 = dict(fields)
    fields2["made_by"] = "Сидоров Сидор Сидорович"
    fields2["checked_by"] = ""
    payload2 = {"files": pdf_payload[:2], "stamp": {"image": st["image"], "fields": fields2},
                "options": {"fields": fields2, "object": "Тестовый объект", "year": "2026", "fit": "stretch", "gridFallback": False}}
    status, res2 = api_post("/api/tom2/build", payload2)
    CREATED_BUILDS.append(res2["id"])
    check(res2["stamps"]["found"] == 2 and res2["stamps"]["replaced"] == 2 and res2["stamps"]["fit"] == "stretch", f"режим stretch: {res2['stamps']}")
    check(res2["pages"] == 4, f"вторая сборка: {res2['pages']} стр.")
    # Один подписант: в паспорте только «Сделал», «Проверил» не печатается и ФИО не дублируется.
    d2 = fitz.open(stream=api_get_bytes(res2["pdf"]), filetype="pdf")
    t2 = norm(d2[0].get_text())
    check("СДЕЛАЛ" in t2 and "Сидоров Сидор Сидорович" in t2, f"один подписант не попал на титул: {t2[:300]!r}")
    check("ПРОВЕРИЛ" not in t2, "при одном подписанте строка «Проверил» не должна печататься")
    check(t2.count("Сидоров Сидор Сидорович") == 1, "один подписант продублирован в паспорте")
    check(len(d2[0].get_images(full=True)) == 1, "на титуле второй сборки лишние изображения (подписи?)")
    d2.close()
    log("build_stretch_one_signer", pages=res2["pages"], stamps=res2["stamps"], made_by=fields2["made_by"], checked_by="(пусто)")

    # 5) Визуальные материалы для отчёта.
    for idx, fname in ((0, "tom2-volume-title.png"), (1, "tom2-volume-contents.png"), (2, "tom2-volume-stamp-page.png"), (4, "tom2-volume-rotated-page.png")):
        d[idx].get_pixmap(matrix=fitz.Matrix(1.5, 1.5)).save(str(SHOTS / fname))
    d.close()
    return s, st


# ─────────────────────────── UI-проверка ───────────────────────────

def test_ui(pdf_paths, stamp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)

        # Навигация: главная → ТОМ 2, список объектов, плитка объекта.
        page.goto(BASE + "/", wait_until="networkidle"); page.wait_for_timeout(500)
        page.locator(".cmd-card--schemes").click(); page.wait_for_url("**/tom2")
        page.wait_for_selector(".tom2-page", timeout=20000)
        check(page.locator(".tom2-page").count() == 1, "главная: карточка «2 ТОМ» не открыла /tom2")
        check("Том 2" in page.title(), f"title: {page.title()}")
        check(page.locator(".tom2-caption").inner_text().replace("\n", " ").find("ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ") >= 0, "нет подписи сцены")
        log("ui_nav_home", url=page.url, title=page.title())

        page.goto(BASE + "/projects", wait_until="networkidle"); page.wait_for_timeout(300)
        page.locator(".pc-vol").nth(1).click(); page.wait_for_url("**/tom2")
        page.wait_for_selector(".tom2-page", timeout=20000)
        page.goto(BASE + "/projects/school", wait_until="networkidle"); page.wait_for_timeout(300)
        page.locator(".volume-tile--schemes .vt-actions a").first.click(); page.wait_for_url("**/tom2")
        page.wait_for_selector(".tom2-page", timeout=20000)
        log("ui_nav_object", url=page.url)

        # Страница пустая.
        page.goto(BASE + "/tom2", wait_until="networkidle"); page.wait_for_timeout(500)
        info = page.evaluate("""() => {
          const de = document.documentElement;
          const cards = [...document.querySelectorAll('.tom2-card')].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; });
          const bar = document.querySelector('.tom2-bar')?.getBoundingClientRect();
          const first = document.querySelector('.tom2-card');
          return { cards: cards.length, overflow: de.scrollWidth - innerWidth, height: de.scrollHeight,
                   cardsBox: cards, bar: bar ? [Math.round(bar.left), Math.round(bar.top), Math.round(bar.width)] : null,
                   cardOverflow: first ? first.scrollHeight - first.clientHeight : 0,
                   ready: document.querySelector('.tom2-stage')?.dataset.ready,
                   disabled: document.querySelector('.tom2-bar .btn')?.disabled };
        }""")
        check(info["cards"] == 4 and info["overflow"] == 0 and info["ready"] == "0" and info["disabled"], f"пустая страница: {info}")

        # Загрузка штампа.
        page.set_input_files('input[aria-label="Перетащите штамп или выберите"]', str(stamp_path))
        page.wait_for_selector(".tom2-stamp-panel", timeout=120000)
        page.wait_for_timeout(900)
        vals = page.evaluate("""() => ({ inn: document.querySelector('input[aria-label=ИНН]').value,
            kpp: document.querySelector('input[aria-label=КПП]').value, ogrn: document.querySelector('input[aria-label=ОГРН]').value,
            phone: document.querySelector('input[aria-label=Телефон]').value, org: document.querySelector('input[aria-label=Организация]').value,
            metrics: document.querySelector('.tom2-metrics')?.innerText || '', panelColumns: getComputedStyle(document.querySelector('.tom2-stamp-panel')).gridTemplateColumns,
            previews: document.querySelectorAll('.tom2-beforeafter img').length })""")
        check(vals["inn"] == "3662123456" and vals["kpp"] == "366201001" and vals["ogrn"] == "1153668012345", f"UI-поля: {vals}")
        check("+7 (473) 200-10-20" in vals["phone"] and "прозрач" in vals["metrics"], f"UI-метрики: {vals}")
        check(vals["previews"] == 2, "два превью (исходник/перерисован)")
        page.locator('.tom2-stamp-form input[aria-label="Организация"]').fill("ООО «СтройПроект»")
        page.locator('.tom2-stamp-form input[aria-label="Сделал (ФИО)"]').fill("Иванов Иван Иванович")
        page.locator('.tom2-stamp-form input[aria-label="Проверил (ФИО)"]').fill("Петров Пётр Петрович")
        page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom2-filled-1440.png"), full_page=False)

        # Загрузка PDF.
        page.set_input_files('input[aria-label="Перетащите PDF или выберите"]', [str(x) for x in pdf_paths])
        page.wait_for_timeout(400)
        after = page.evaluate("""() => ({ chips: document.querySelectorAll('.tom2-card--pdf .tom1-file').length,
            more: document.querySelector('.tom2-card--pdf .tom1-more')?.textContent || '',
            ready: document.querySelector('.tom2-stage')?.dataset.ready,
            disabled: document.querySelector('.tom2-bar .btn')?.disabled,
            status: document.querySelector('.tom2-bar .tom1-ai-status small')?.textContent || '',
            cardOverflow: [...document.querySelectorAll('.tom2-card')].map(e => e.scrollHeight - e.clientHeight) })""")
        check(after["chips"] == 3 and after["more"] == "+2" and after["ready"] == "1" and not after["disabled"], f"UI после PDF: {after}")
        check(all(v <= 1 for v in after["cardOverflow"]), f"контент карточек переполнен: {after['cardOverflow']}")
        page.locator(".tom2-option--check input[type=checkbox]").check()
        page.locator(".tom2-bar .btn").click()
        page.wait_for_selector(".tom2-result", timeout=240000)
        page.wait_for_timeout(700)
        result = page.evaluate("""() => ({
            h2: document.querySelector('.tom2-result h2')?.textContent || '',
            links: [...document.querySelectorAll('.tom2-result a[download]')].map(a => a.getAttribute('href')),
            quality: document.querySelector('.tom1-quality')?.innerText || '',
            contents: document.querySelectorAll('.tom2-result .tom2-contents ol li').length,
            files: document.querySelectorAll('.tom2-files-summary li').length,
            warnings: [...document.querySelectorAll('.tom2-result .tom1-warnings li')].map(e => e.textContent),
            status: document.querySelector('.tom2-bar .tom1-ai-status small')?.textContent || '' })""")
        check("7 стр." in result["h2"] and "заменено штампов: 4" in result["h2"], f"UI-результат: {result['h2']}")
        check(len(result["links"]) == 2 and result["links"][0].endswith(".pdf") and result["links"][1].endswith(".zip"), f"ссылки: {result['links']}")
        check("замечаний нет" in result["quality"] and "100%" in result["quality"], "UI-качество")
        check("Подписанты" in result["quality"] and "Иванов Иван Иванович" in result["quality"] and "Петров Пётр Петрович" in result["quality"] and "от руки" in result["quality"],
              f"UI: в проверке качества нет подписантов: {result['quality'][:300]}")
        check(result["contents"] == 7 and result["files"] == 5, f"UI содержание/файлы: {result['contents']}/{result['files']}")
        check(len(result["warnings"]) == 2, f"UI-предупреждения: {result['warnings']}")
        check("Готово" in result["status"], f"статус: {result['status']}")
        # Скачивание по ссылкам и манифест.
        pdf_dl = page.request.get(BASE + result["links"][0]); zipped = page.request.get(BASE + result["links"][1])
        check(pdf_dl.status == 200 and zipped.status == 200, f"скачивание: {pdf_dl.status}/{zipped.status}")
        pdf_data = pdf_dl.body()
        d = fitz.open(stream=pdf_data, filetype="pdf"); check(d.page_count == 7, "скачанный PDF")
        dt = norm(d[0].get_text())
        check("СДЕЛАЛ" in dt and "Иванов Иван Иванович" in dt and "ПРОВЕРИЛ" in dt and "Петров Пётр Петрович" in dt, "UI: ФИО подписантов не попали на титул скачанного PDF")
        check(dt.count("Иванов Иван Иванович") == 1 and dt.count("Петров Пётр Петрович") == 1, "UI: ФИО продублированы")
        d.close()
        with zipfile.ZipFile(io.BytesIO(zipped.body())) as z:
            check(len(z.namelist()) == 7, "скачанный ZIP")
        # id сборки — удалить в конце.
        m = re.match(r".*/api/tom2/download/(tom2-\d{8}-\d{6}-[a-f0-9]{5})\.pdf$", result["links"][0])
        if m:
            CREATED_BUILDS.append(m.group(1))
        page.evaluate("document.querySelector('.tom2-result').scrollIntoView({block:'start'})"); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "tom2-result-1440.png"), full_page=False)
        page.locator(".tom2-stamp-panel").scroll_into_view_if_needed(); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "tom2-stamp-1440.png"), full_page=False)
        page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom2-filled-1440.png"), full_page=True)
        log("ui_flow", result=result["h2"], quality=result["quality"].split("\n")[0], contents=result["contents"], files=result["files"])
        check(errors == [], f"ошибки консоли (desktop): {errors[:5]}")
        ctx.close()

        # Мобильная версия: загрузка штампа, панель, скриншот, переполнение.
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        page = ctx.new_page(); errs_m: list[str] = []
        page.on("pageerror", lambda e: errs_m.append(str(e)))
        page.on("console", lambda m: errs_m.append(m.text[:300]) if m.type == "error" else None)
        page.goto(BASE + "/tom2", wait_until="networkidle"); page.wait_for_timeout(500)
        mob = page.evaluate("""() => ({ overflow: document.documentElement.scrollWidth - innerWidth, compact: !!document.querySelector('.tom2-compact'),
            cards: [...document.querySelectorAll('.tom2-card,.tom2-bar')].map(e => Math.round(e.getBoundingClientRect().width)),
            smallTaps: [...document.querySelectorAll('.tom2-page button, .tom2-page a, .tom2-page summary')].filter(e => { const s = getComputedStyle(e); const r = e.getBoundingClientRect(); if (s.display === 'none' || s.visibility === 'hidden' || r.width === 0 || r.height === 0) return false; return r.height < 32 || r.width < 32; }).length })""")
        check(mob["overflow"] == 0 and mob["compact"] and max(mob["cards"]) <= 390, f"мобильная раскладка: {mob}")
        page.set_input_files('input[aria-label="Перетащите штамп или выберите"]', str(stamp_path))
        page.wait_for_selector(".tom2-stamp-panel", timeout=120000); page.wait_for_timeout(900)
        mob2 = page.evaluate("""() => ({ overflow: document.documentElement.scrollWidth - innerWidth,
            cols: getComputedStyle(document.querySelector('.tom2-form-grid')).gridTemplateColumns.split(' ').length,
            panelW: Math.round(document.querySelector('.tom2-stamp-panel').getBoundingClientRect().width),
            beforeAfter: getComputedStyle(document.querySelector('.tom2-beforeafter')).gridTemplateColumns.split(' ').length })""")
        check(mob2["overflow"] == 0 and mob2["cols"] == 2 and mob2["beforeAfter"] == 1 and mob2["panelW"] <= 390, f"мобильный штамп: {mob2}")
        page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom2-filled-390.png"), full_page=True)
        page.locator(".tom2-stamp-panel").scroll_into_view_if_needed(); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "tom2-stamp-390.png"), full_page=False)
        check(errs_m == [], f"ошибки консоли (mobile): {errs_m[:5]}")
        log("ui_mobile", overflow=mob["overflow"], smallTaps=mob["smallTaps"], formCols=mob2["cols"], baCols=mob2["beforeAfter"])
        ctx.close()

        # Планшет 1024: компактная раскладка, ничего не вылезает.
        ctx = browser.new_context(viewport={"width": 1024, "height": 800})
        page = ctx.new_page(); page.goto(BASE + "/tom2", wait_until="networkidle"); page.wait_for_timeout(500)
        tab = page.evaluate("""() => ({ overflow: document.documentElement.scrollWidth - innerWidth, compact: !!document.querySelector('.tom2-compact'),
            barW: Math.round(document.querySelector('.tom2-bar')?.getBoundingClientRect().width || 0), cards: [...document.querySelectorAll('.tom2-card')].map(e => Math.round(e.getBoundingClientRect().width)) })""")
        check(tab["overflow"] == 0 and tab["compact"] and tab["barW"] <= 1024 and max(tab["cards"]) <= 600, f"планшет 1024: {tab}")
        ctx.close()

        # 360 px — узкий телефон.
        ctx = browser.new_context(viewport={"width": 360, "height": 780})
        page = ctx.new_page(); page.goto(BASE + "/tom2", wait_until="networkidle"); page.wait_for_timeout(500)
        nar = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
        check(nar == 0, f"360 px: переполнение {nar}")
        ctx.close()
        browser.close()
        log("ui_tablet_360", tablet=tab, narrow360=nar)


def main():
    if QA_DIR.exists():
        shutil.rmtree(QA_DIR)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    # health
    with urllib.request.urlopen(BASE + "/api/health", timeout=10) as r:
        check(r.status == 200, "сервер недоступен")
    stamp_path, expected = make_stamp()
    # Сначала получаем очищенный штамп для вставки в синтетические PDF.
    t0 = time.time()
    st_status, st = api_post("/api/tom2/stamp/analyze", {"image": {"name": stamp_path.name, "data": base64.b64encode(stamp_path.read_bytes()).decode()}})
    check(st_status == 200, "analyze")
    (QA_DIR / "stamp-clean.png").write_bytes(base64.b64decode(st["image"].split(",", 1)[1]))
    pdfs = make_pdfs(QA_DIR / "stamp-clean.png")
    log("fixtures", stamp=stamp_path.name, pdfs=[n for n, _ in pdfs], seconds=round(time.time() - t0, 2))

    summary, _ = test_api(payload_of(pdfs), stamp_path, expected)
    test_ui([p for _, p in pdfs], stamp_path)

    REPORT["summary"] = {"pages": summary["pages"], "stamps": summary["stamps"], "quality": summary["quality"]["score"]}
    (ROOT / "docs" / "qa-tom2.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")

    # Уборка: только созданные этим прогоном сборки и временная папка.
    for bid in set(CREATED_BUILDS):
        for ext in ("pdf", "zip"):
            fp = ROOT / "runtime" / "tom2-builds" / f"{bid}.{ext}"
            try:
                fp.unlink(missing_ok=True)
            except Exception:
                pass
    if not KEEP:
        shutil.rmtree(QA_DIR, ignore_errors=True)
    print("\nTOM2_QA_OK")


if __name__ == "__main__":
    main()
