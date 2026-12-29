# -*- coding: utf-8 -*-
"""Независимая перепроверка школьного демо-комплекта ИД.

Что проверяется:
  * все 23 исходных PDF на месте, SHA-256 и число страниц совпадают с manifest;
  * в томе 2 все 473 страницы постранично совпадают с исходниками (растровый хэш);
  * том 1 = 5 стр., том 2 = 474 стр., том 3 = 2 стр., сводная = 481 стр.;
  * сводная постранично совпадает с тремя томами;
  * все сгенерированные страницы содержат пометку о демонстрационном примере;
  * закладки ведут на правильные страницы, опись покрывает все 23 комплекта;
  * в текстовом слое нет запрещённых упоминаний.

Запуск: python scripts/verify_school_id.py
Результат: docs/school-id-verification.json и .md
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path

import fitz

SITE = Path(__file__).resolve().parent.parent
SRC = Path(r"C:\Users\2020y\Desktop\Новая папка (3)\ШКОЛА 2026 1 квартал\ШКОЛА 2026 1 квартал")
DATA = SITE / "data" / "school"
DOCS = SITE / "docs"
SCALE = 0.25
# Хэши запрещённых терминов (в исходнике проверки нет самих строк).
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


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def page_hash(page) -> str:
    pix = page.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE), colorspace=fitz.csGRAY, alpha=False, annots=False)
    return hashlib.md5(pix.samples).hexdigest()


def norm(s: str) -> str:
    """Нормализовать текст для проверок: NBSP, неразрывные дефисы, пробелы, регистр."""
    s = s.replace("\xa0", " ").replace("\u2011", "-").replace("\u2010", "-").replace("\u2013", "-")
    return re.sub(r"\s+", " ", s).strip().casefold()


def main():
    t0 = time.time()
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    sets = man["sets"]
    vols = man["volumes"]
    report = {
        "checkedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "result": "ok",
        "source": str(SRC),
        "scale": SCALE,
        "checks": {},
        "sets": [],
        "errors": [],
    }
    errors = report["errors"]

    def check(name, ok, detail):
        report["checks"][name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            errors.append(f"{name}: {detail}")

    # 1. Состав исходной папки
    src_files = sorted(p.name for p in SRC.glob("*.pdf"))
    man_files = sorted(s["file"] for s in sets)
    check("source_files", src_files == man_files and len(src_files) == 23,
          f"в папке {len(src_files)} PDF, в manifest {len(man_files)}; списки совпадают: {src_files == man_files}")
    check("source_total", man["sourceTotal"] == 473 and sum(s["pages"] for s in sets) == 473,
          f"manifest.sourceTotal={man['sourceTotal']}, сумма страниц комплектов={sum(s['pages'] for s in sets)}")

    # 2. Исходники: SHA-256 и страницы
    sets_ok = True
    for s in sets:
        p = SRC / s["file"]
        exists = p.exists()
        digest = sha_file(p) if exists else None
        with fitz.open(p) as d:
            pages = d.page_count
        ok = exists and digest == s.get("sha256") and pages == s["pages"]
        sets_ok = sets_ok and ok
        report["sets"].append({
            "file": s["file"], "code": s["code"], "block": s["block"], "system": s["system"],
            "pages": pages, "sha256_matches_manifest": bool(exists and digest == s.get("sha256")),
            "pages_match_manifest": pages == s["pages"],
        })
    check("sets_hashes_and_pages", sets_ok, f"проверено {len(sets)} исходных PDF: SHA-256 и число страниц")

    # 3. Тома и сводная
    vol_docs = {}
    for key in ("acts", "schemes", "certificates"):
        p = DATA / vols[key]["file"]
        d = fitz.open(p)
        vol_docs[key] = d
        check(f"volume_{key}_pages", d.page_count == vols[key]["pages"],
              f"{vols[key]['file']}: {d.page_count} стр. (в manifest {vols[key]['pages']})")
        check(f"volume_{key}_sha256", sha_file(p) == vols[key]["sha256"], f"{p.name}: SHA-256")
    total_expected = sum(vols[k]["pages"] for k in ("acts", "schemes", "certificates"))
    combined_path = DATA / man["combined"]["file"]
    combined = fitz.open(combined_path)
    check("combined_pages", combined.page_count == man["combined"]["pages"] == total_expected == 481,
          f"сводная {combined.page_count} стр.; сумма томов {total_expected}; в manifest {man['combined']['pages']}")
    check("combined_sha256", sha_file(combined_path) == man["combined"]["sha256"], f"{combined_path.name}: SHA-256")
    labels = combined.get_page_labels()
    check("combined_page_labels", len(labels) == 1 and labels[0].get("startpage") == 0 and labels[0].get("style") == "D",
          f"сквозная нумерация страниц PDF: {labels}")

    # 4. Том 2 <-> исходники, все 473 страницы
    t2 = vol_docs["schemes"]
    misplaced = []
    compared = 0
    for s in sets:
        # старт комплекта берём из закладок тома 2
        entry = next((x for x in t2.get_toc() if x[0] == 2 and x[1].startswith(s["code"] + " ")), None)
        if not entry:
            misplaced.append({"file": s["file"], "error": "нет закладки"})
            continue
        start = entry[2] - 1
        with fitz.open(SRC / s["file"]) as d:
            if start + d.page_count > t2.page_count:
                misplaced.append({"file": s["file"], "error": "выход за пределы тома 2"})
                continue
            for i in range(d.page_count):
                compared += 1
                if page_hash(d[i]) != page_hash(t2[start + i]):
                    misplaced.append({"file": s["file"], "source_page": i + 1, "tom2_page": start + i + 1})
    check("tom2_equals_sources", not misplaced and compared == 473,
          f"постранично сверено {compared} стр. исходников с томом 2; расхождений: {len(misplaced)}")

    # 5. Сводная <-> тома, все 481 страница
    offsets = {"acts": 0, "schemes": vols["acts"]["pages"], "certificates": vols["acts"]["pages"] + vols["schemes"]["pages"]}
    cross_mismatch = []
    for key in ("acts", "schemes", "certificates"):
        vd = vol_docs[key]
        off = offsets[key]
        for i in range(vd.page_count):
            if page_hash(vd[i]) != page_hash(combined[off + i]):
                cross_mismatch.append({"volume": key, "volume_page": i + 1, "combined_page": off + i + 1})
    check("combined_equals_volumes", not cross_mismatch and combined.page_count == 481,
          f"постранично сверено 481 стр. сводной с томами; расхождений: {len(cross_mismatch)}")

    # 6. Водяные знаки на сгенерированных страницах
    generated = {
        "tom1": [vol_docs["acts"][i] for i in range(vol_docs["acts"].page_count)],
        "tom2": [vol_docs["schemes"][0]],
        "tom3": [vol_docs["certificates"][i] for i in range(vol_docs["certificates"].page_count)],
        "combined": [combined[i] for i in [0, 1, 2, 3, 4, 5, 479, 480]],
    }
    no_mark = []
    for where, pages in generated.items():
        for i, pg in enumerate(pages):
            text = norm(pg.get_text())
            if "демонстрацион" not in text or "не является официальной" not in text:
                no_mark.append({"where": where, "page": i + 1})
    check("demo_watermarks", not no_mark, f"проверено {sum(len(v) for v in generated.values())} сгенерированных страниц; без пометки: {len(no_mark)}")

    # 7. Закладки и опись
    toc2 = vol_docs["schemes"].get_toc()
    set_marks = [x for x in toc2 if x[0] == 2]
    check("tom2_bookmarks", len(set_marks) == 23 and all(1 <= x[2] <= t2.page_count for x in toc2),
          f"закладок в томе 2: {len(toc2)} (23 комплекта + заголовок тома)")
    toc_full = combined.get_toc()
    expected_toc = [[lvl, title, pg + offsets["acts"]] for lvl, title, pg in vol_docs["acts"].get_toc()]
    expected_toc += [[lvl, title, pg + offsets["schemes"]] for lvl, title, pg in toc2]
    expected_toc += [[lvl, title, pg + offsets["certificates"]] for lvl, title, pg in vol_docs["certificates"].get_toc()]
    check("combined_bookmarks", toc_full == expected_toc and len(toc_full) == 31,
          f"закладок в сводной: {len(toc_full)}; структура совпадает с томами: {toc_full == expected_toc}")

    opis_pages = [norm(vol_docs["acts"][2].get_text()), norm(vol_docs["acts"][3].get_text())]
    opis_text = "\n".join(opis_pages)
    missing_codes = [s["code"] for s in sets if norm(s["code"]) not in opis_text]
    check("inventory_covers_sets", not missing_codes, f"в описи найдены все коды: {not missing_codes}; отсутствуют: {missing_codes}")
    totals_text = norm(vol_docs["acts"][4].get_text())
    check("inventory_totals", "473" in totals_text and "23" in totals_text and norm("А, Б, В, КПП, НСС") in totals_text,
          "итоговая страница: 23 комплекта, 473 стр., блоки А, Б, В, КПП, НСС")

    # 8. Запрещённые упоминания в текстовом слое
    banned_found = []
    for label, doc in [("combined", combined), *[(k, v) for k, v in vol_docs.items()]]:
        for i, pg in enumerate(doc):
            words = re.findall(r"[0-9a-zа-яё][0-9a-zа-яё.\-]*", norm(pg.get_text()))
            for n in (1, 2, 3):
                for j in range(len(words) - n + 1):
                    phrase = " ".join(words[j:j + n])
                    if hashlib.sha256(phrase.encode("utf-8")).hexdigest() in BANNED_HASHES:
                        banned_found.append({"doc": label, "page": i + 1})
    check("no_banned_terms", not banned_found, f"запрещённые упоминания в текстовом слое: {len(banned_found)}")

    # 9. Метаданные и итог
    check("metadata_demo", "демонстрац" in (combined.metadata.get("title", "") + " " + combined.metadata.get("subject", "")).casefold(),
          f"title={combined.metadata.get('title')!r}; subject={combined.metadata.get('subject')!r}")
    report["result"] = "ok" if not errors else "error"
    report["elapsedSec"] = round(time.time() - t0, 1)
    report["summary"] = {
        "sets": len(sets),
        "sourcePages": sum(s["pages"] for s in sets),
        "volumes": {k: vol_docs[k].page_count for k in vol_docs},
        "combinedPages": combined.page_count,
        "comparedSourcePages": compared,
        "comparedCombinedPages": 481,
        "bookmarksCombined": len(toc_full),
        "sizeMB": man["combined"].get("sizeMB"),
    }
    DOCS.mkdir(exist_ok=True)
    (DOCS / "school-id-verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Короткий человекочитаемый отчёт
    lines = [
        "# Проверка школьного демо-комплекта ИД",
        "",
        f"Дата проверки: {report['checkedAt']} · результат: **{report['result'].upper()}** · время: {report['elapsedSec']} с.",
        "",
        "> Комплект демонстрационный: официальных актов, подписей, штампов ИД и сертификатов в исходных материалах нет.",
        "",
        "## Состав",
        "",
        "| Том | Файл | Страниц |",
        "|---|---|---|",
        f"| Том 1 — демо-опись | `{vols['acts']['file']}` | {vol_docs['acts'].page_count} |",
        f"| Том 2 — рабочая документация | `{vols['schemes']['file']}` | {vol_docs['schemes'].page_count} |",
        f"| Том 3 — демо-реестр | `{vols['certificates']['file']}` | {vol_docs['certificates'].page_count} |",
        f"| **Сводная** | `{man['combined']['file']}` | **{combined.page_count}** |",
        "",
        "## Проверки",
        "",
        "| Проверка | Результат | Детали |",
        "|---|---|---|",
    ]
    for name, c in report["checks"].items():
        lines.append(f"| {name} | {'OK' if c['ok'] else 'ОШИБКА'} | {c['detail']} |")
    lines += [
        "",
        "## Комплекты",
        "",
        "| № | Обозначение | Комплект | Блок | Стр. | SHA-256 источника |",
        "|---|---|---|---|---|---|",
    ]
    for i, s in enumerate(sets, 1):
        lines.append(f"| {i} | {s['code']} | {s['name']} | {s['block']} | {s['pages']} | {'OK' if next(x for x in report['sets'] if x['file'] == s['file'])['sha256_matches_manifest'] else 'ОШИБКА'} |")
    lines += [
        "",
        "## Метод",
        "",
        f"- SHA-256 файлов считается по байтам; страницы сравниваются растровым хэшем при масштабе {SCALE} (серый, без аннотаций).",
        "- Том 2 сверен с исходниками постранично: 473 страницы.",
        "- Сводная сверена с тремя томами постранично: 481 страница.",
        "- Закладки, опись, итоги и водяные знаки проверены программно по извлечённому тексту.",
        "",
    ]
    (DOCS / "school-id-verification.md").write_text("\n".join(lines), encoding="utf-8")
    for p in vol_docs.values():
        p.close()
    combined.close()

    print(json.dumps({"result": report["result"], "elapsedSec": report["elapsedSec"], "summary": report["summary"],
                      "errors": errors, "checks": {k: v["ok"] for k, v in report["checks"].items()}}, ensure_ascii=False, indent=1))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
