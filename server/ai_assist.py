# -*- coding: utf-8 -*-
"""Локальный ИИ-помощник ТОМ 1 через Ollama.

Подключается только как резерв для разбора свободного текста описания
(когда правиловый парсер не нашёл ключи «Ключ: значение»). Работает
локально на этой машине, документы наружу не отправляются.

Настройки окружения:
  TOM1_OLLAMA_URL   — адрес Ollama (по умолчанию http://127.0.0.1:11434)
  TOM1_OLLAMA_MODEL — модель (по умолчанию qwen2.5vl:3b)
  TOM1_AI_TIMEOUT   — таймаут запроса, секунд (по умолчанию 45)
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

OLLAMA_URL = os.environ.get("TOM1_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("TOM1_OLLAMA_MODEL", "qwen2.5vl:3b")
TIMEOUT = float(os.environ.get("TOM1_AI_TIMEOUT", "45"))
KEYS = ("object", "customer", "contractor", "designer", "director", "chief_engineer",
        "date", "contract", "systems")


def available() -> bool:
    """Проверить, запущена ли Ollama и есть ли нужная модель."""
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=1.5) as r:
            data = json.load(r)
        names = {str(m.get("name") or m.get("model") or "") for m in data.get("models", [])}
        return MODEL in names or (MODEL + ":latest") in names
    except Exception:
        return False


def _generate(prompt: str, num_predict: int = 320) -> str:
    body = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0, "num_predict": num_predict},
    }
    req = urllib.request.Request(OLLAMA_URL + "/api/generate", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.load(r)
    return str(data.get("response") or "")


def extract_requisites(text: str) -> tuple[dict, str]:
    """Извлечь реквизиты из свободного русского текста. Вернуть (данные, ошибка)."""
    text = re.sub(r"\s+", " ", text or "").strip()[:6000]
    if not text:
        return {}, "пустой текст"
    prompt = (
        "Ты — внимательный инженер ПТО. Извлеки из текста реквизиты исполнительной документации "
        "и верни СТРОГО JSON без markdown и пояснений. Ключи: object, customer, contractor, designer, "
        "director, chief_engineer, date, contract, systems. Значения — строки как в тексте; если поля "
        "нет — пустая строка. object — ТОЛЬКО наименование объекта (до первой точки), не весь текст; "
        "date — дата в виде ДД.ММ.ГГГГ; contract — номер договора с №; systems — коды систем через "
        "запятую. Пример: {\"object\":\"Школа на 2000 мест\",\"customer\":\"ООО «Заказчик»\","
        "\"contractor\":\"\",\"designer\":\"\",\"director\":\"Иванов Иван Иванович\",\"chief_engineer\":\"\","
        "\"date\":\"28.12.2026\",\"contract\":\"№ 1022-ТЕСТ\",\"systems\":\"АПС, СО\"}. Ничего не придумывай. "
        "Текст:\n" + text
    )
    try:
        raw = _generate(prompt).strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
        data = json.loads(raw)
    except Exception as exc:
        return {}, f"{type(exc).__name__}: {str(exc)[:120]}"
    if not isinstance(data, dict):
        return {}, "модель вернула не JSON-объект"
    out: dict[str, str] = {}
    for key in KEYS:
        val = data.get(key, "")
        if isinstance(val, list):
            val = ", ".join(str(x) for x in val)
        if not isinstance(val, str):
            continue
        val = val.strip()
        if not val or val.lower() in ("не указано", "нет", "—", "-", "null", "none"):
            continue
        out[key] = val[:400]
    return out, "" if out else "модель не нашла реквизитов"
