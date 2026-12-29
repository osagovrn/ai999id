# -*- coding: utf-8 -*-
"""Скачать модели EasyOCR (ru+en) в каталог EASYOCR_MODEL_DIR (по умолчанию
/models/easyocr). Нужны файлы craft_mlt_25k.pth и cyrillic_g2.pth — именно их
ищет server/ocr_engine.py. Запускается при сборке Docker-образа."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> int:
    target = Path(os.environ.get("EASYOCR_MODEL_DIR", "/models/easyocr"))
    target.mkdir(parents=True, exist_ok=True)
    needed = ["craft_mlt_25k.pth", "cyrillic_g2.pth"]
    if all((target / name).exists() for name in needed):
        print(f"[ocr-models] уже на месте: {target}")
        return 0
    print(f"[ocr-models] скачиваю модели EasyOCR (ru+en) в {target}…")
    import easyocr  # импорт torch — самый долгий шаг сборки

    easyocr.Reader(["ru", "en"], gpu=False, model_storage_directory=str(target),
                   download_enabled=True, verbose=True)
    missing = [name for name in needed if not (target / name).exists()]
    if missing:
        print("[ocr-models] не найдены после загрузки: " + ", ".join(missing), file=sys.stderr)
        return 1
    print("[ocr-models] готово: " + ", ".join(f"{n} ({round((target / n).stat().st_size / 1048576, 1)} МБ)" for n in needed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
