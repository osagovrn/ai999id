# -*- coding: utf-8 -*-
"""AI-ИД — локальный API: реальные объёмы, независимая сборка и сведение в сводную."""
from __future__ import annotations
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import smtplib
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import List, Optional
from zoneinfo import ZoneInfo

import fitz
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from acts_engine import ActsError, build_acts
from tom2_engine import Tom2Error, analyze_stamp as tom2_analyze_stamp, build_volume as tom2_build_volume
from tom3_engine import (
    Tom3Error, analyze_registry as tom3_analyze_registry,
    search_certificates as tom3_search_certificates, build_volume as tom3_build_volume,
)

# Windows-реестр mimetypes не всегда знает современные форматы — задаём явно,
# иначе StaticFiles/FileResponse отдают .webp и .woff2 как text/plain.
for _ext, _mime in (
    (".webp", "image/webp"), (".avif", "image/avif"), (".svg", "image/svg+xml"),
    (".woff2", "font/woff2"), (".woff", "font/woff"), (".ttf", "font/ttf"),
    (".js", "text/javascript"), (".mjs", "text/javascript"), (".css", "text/css"),
    (".json", "application/json"), (".webmanifest", "application/manifest+json"),
):
    mimetypes.add_type(_mime, _ext)


class SelectiveGZip:
    """gzip только для текстовых ответов: HTML, JS, CSS, JSON, SVG, robots.txt.

    Уже сжатые форматы (.webp, .woff2, .pdf, .zip и т.п.) не трогаем — это
    экономит процессор и не портит потоковые ответы. Уровень 6 — почти тот же
    размер, что у 9, но заметно быстрее."""

    SKIP_EXT = (".webp", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf",
                ".pdf", ".zip", ".mp4", ".webm", ".avif")

    def __init__(self, app, minimum_size: int = 1024, compresslevel: int = 6):
        self.app = app
        self.gz = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=compresslevel)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            path = str(scope.get("path") or "").lower()
            if not path.endswith(self.SKIP_EXT) and "/download/" not in path:
                await self.gz(scope, receive, send)
                return
        await self.app(scope, receive, send)

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "server" / "data" / "projects.json").read_text(encoding="utf-8"))
RUNTIME = BASE / "runtime"
BUILDS = RUNTIME / "builds"
TOM1_BUILDS = RUNTIME / "tom1-builds"
TOM2_BUILDS = RUNTIME / "tom2-builds"
TOM3_BUILDS = RUNTIME / "tom3-builds"
STATE_FILE = RUNTIME / "state.json"
DIST = BASE / "dist"
MSK = ZoneInfo("Europe/Moscow")
BUILDS.mkdir(parents=True, exist_ok=True)
TOM1_BUILDS.mkdir(parents=True, exist_ok=True)
TOM2_BUILDS.mkdir(parents=True, exist_ok=True)
TOM3_BUILDS.mkdir(parents=True, exist_ok=True)
BY_ID = {p["id"]: p for p in DATA}
VOL_ORDER = ["acts", "schemes", "certificates"]
MAX_KEEP = 12
LEADS_FILE = RUNTIME / "leads.jsonl"

def now_msk():
    return datetime.now(MSK)

def now_human():
    return now_msk().strftime("%d.%m.%Y · %H:%M МСК")

def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"builds": [], "lastVolumeBuild": {}}

def save_state(state):
    RUNTIME.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

normalize_state = lambda s: save_state(s)


def _lead_clean(value, limit: int = 500) -> str:
    """Строка заявки без управляющих символов и с ограничением длины."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value or "")).strip()
    return text[:limit]


def _lead_text(lead: dict) -> str:
    return "\n".join([
        "Заявка с сайта AI-ИД",
        f"Дата: {lead['createdAt']}",
        f"Услуга: {lead['topic']}",
        f"Имя: {lead['name']}",
        f"Телефон: {lead['phone']}",
        f"Email: {lead['email'] or '—'}",
        f"Компания: {lead['company'] or '—'}",
        f"Объект: {lead['object'] or '—'}",
        "",
        "Задача:",
        lead["message"] or "—",
    ])


def _notify_lead(lead: dict, text: str) -> bool:
    """Отправить заявку в Telegram и/или на email, если заданы переменные окружения.

    Каналы независимы: ошибка одного не мешает другому. Без настроек заявка
    всё равно сохраняется в runtime/leads.jsonl, а посетитель отправляет письмо
    из своего почтового клиента (mailto на yvwvy@ya.ru).
    """
    sent = False
    token = (os.environ.get("LEAD_TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("LEAD_TELEGRAM_CHAT_ID") or "").strip()
    if token and chat_id:
        try:
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=json.dumps({"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=12) as resp:
                sent = 200 <= resp.status < 300 or sent
        except Exception as exc:  # noqa: BLE001
            print(f"[leads] Telegram не отправлен: {type(exc).__name__}: {exc}")

    user = (os.environ.get("LEAD_SMTP_USER") or "").strip()
    password = (os.environ.get("LEAD_SMTP_PASSWORD") or "").strip()
    if user and password:
        host = (os.environ.get("LEAD_SMTP_HOST") or "smtp.yandex.ru").strip()
        try:
            port = int(os.environ.get("LEAD_SMTP_PORT") or "465")
        except ValueError:
            port = 465
        to = (os.environ.get("LEAD_EMAIL_TO") or "yvwvy@ya.ru").strip()
        try:
            msg = EmailMessage()
            msg["Subject"] = f"Заявка AI-ИД — {lead['topic']} — {lead['name']}"
            msg["From"] = user
            msg["To"] = to
            if lead["email"]:
                msg["Reply-To"] = lead["email"]
            msg.set_content(text)
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
                    smtp.login(user, password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=20) as smtp:
                    smtp.starttls()
                    smtp.login(user, password)
                    smtp.send_message(msg)
            sent = True
        except Exception as exc:  # noqa: BLE001
            print(f"[leads] email не отправлен: {type(exc).__name__}: {exc}")
    return sent

app = FastAPI(title="AI-ИД", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(SelectiveGZip, minimum_size=1024, compresslevel=6)


@app.middleware("http")
async def protect_site(request, call_next):
    """Заголовки безопасности + SEO: страницы открыты для индексации (Яндекс, Google,
    ИИ-поиск), API — noindex; сайт не встраивается чужими страницами и не отдаёт
    ресурсы для горячей привязки с других доменов."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    # Статика: хешированные JS/CSS можно кэшировать навсегда, картинки и шрифты — на сутки.
    # index.html и API получают свои заголовки (no-cache / без кэша) и сюда не попадают.
    if response.status_code == 200 and request.method in ("GET", "HEAD"):
        path = request.url.path
        if path.startswith(("/assets/", "/fonts/", "/icons/")):
            if re.search(r"-[A-Za-z0-9_-]{8,}\.(?:js|css)$", path):
                response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
            else:
                response.headers.setdefault("Cache-Control", "public, max-age=86400")
    return response


def public_project(p):
    """Данные без серверных абсолютных путей."""
    q = {k: v for k, v in p.items() if k not in ("combinedFile", "volumes")}
    q["volumes"] = [{k: v for k, v in vol.items() if k != "file"} for vol in p["volumes"]]
    return q


def asset_path(value: str) -> Path:
    """Путь к демо-PDF из projects.json: относительный — от корня сайта,
    абсолютный — как есть (совместимость со старыми данными)."""
    p = Path(str(value))
    return p if p.is_absolute() else (BASE / p)


@app.get("/api/health")
def health():
    return {"ok": True, "name": "AI-ИД", "time": now_msk().isoformat(timespec="seconds")}


@app.post("/api/leads")
def create_lead(payload: dict):
    """Заявка со страницы услуг. Сохраняется на сервере и, если настроены
    Telegram/SMTP, сразу отправляется владельцу. Исходные документы не принимаются."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    # Honeypot: скрытое поле заполняют только боты.
    if str(payload.get("website") or "").strip():
        return {"ok": True, "stored": False, "notified": False}
    name = _lead_clean(payload.get("name"), 120)
    phone = _lead_clean(payload.get("phone"), 80)
    if not name or not phone:
        raise HTTPException(422, "Укажите имя и телефон")
    if payload.get("consent") is not True:
        raise HTTPException(422, "Нужно согласие на обработку персональных данных")
    lead = {
        "createdAt": now_msk().isoformat(timespec="seconds"),
        "name": name,
        "phone": phone,
        "email": _lead_clean(payload.get("email"), 160),
        "company": _lead_clean(payload.get("company"), 200),
        "object": _lead_clean(payload.get("object"), 300),
        "topic": _lead_clean(payload.get("topic"), 120) or "Заявка",
        "message": _lead_clean(payload.get("message"), 4000),
        "source": _lead_clean(payload.get("source"), 80) or "services-page",
    }
    text = _lead_text(lead)
    stored = False
    try:
        RUNTIME.mkdir(exist_ok=True)
        with LEADS_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(lead, ensure_ascii=False) + "\n")
        stored = True
    except Exception as exc:  # noqa: BLE001
        print(f"[leads] не удалось сохранить: {type(exc).__name__}: {exc}")
    notified = _notify_lead(lead, text)
    return {"ok": True, "stored": stored, "notified": notified,
            "message": "Заявка принята. Свяжемся с вами в рабочее время."}


@app.get("/api/projects")
def list_projects():
    return {"projects": [public_project(p) for p in DATA]}


@app.get("/api/projects/{pid}")
def project(pid: str):
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    return public_project(p)


@app.get("/api/projects/{pid}/volumes/{vid}/download")
def download_volume(pid: str, vid: str):
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    v = next((x for x in p["volumes"] if x["id"] == vid), None)
    if not v:
        raise HTTPException(404, "Том не найден")
    path = asset_path(v["file"])
    if not path.exists():
        raise HTTPException(404, "Файл тома недоступен на диске")
    name = f"AI-ИД · {p['short']} · {v['name'].lower()} · {v['pages']} стр.pdf"
    return FileResponse(path, media_type="application/pdf", filename=name)


@app.get("/api/projects/{pid}/download")
def download_combined(pid: str):
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    path = asset_path(p["combinedFile"])
    if not path.exists():
        raise HTTPException(404, "Финальный файл недоступен на диске")
    return FileResponse(path, media_type="application/pdf", filename=f"AI-ИД · {p['short']} · ТОМ 1-3.pdf")


@app.post("/api/projects/{pid}/volumes/{vid}/build")
def build_volume(pid: str, vid: str):
    """Собрать отдельный том. В демо-ядре проверяет и фиксирует готовый артефакт."""
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    v = next((x for x in p["volumes"] if x["id"] == vid), None)
    if not v:
        raise HTTPException(404, "Том не найден")
    path = asset_path(v["file"])
    if not path.exists():
        raise HTTPException(404, "Исходные страницы тома не найдены")
    state = load_state()
    state.setdefault("lastVolumeBuild", {}).setdefault(pid, {})[vid] = now_human()
    save_state(state)
    return {"ok": True, "projectId": pid, "volumeId": vid, "pages": v["pages"],
            "builtAt": now_human(), "download": f"/api/projects/{pid}/volumes/{vid}/download",
            "message": f"Том {v['name']} собран отдельно: {v['pages']} стр."}


@app.post("/api/projects/{pid}/assemble")
def assemble(pid: str, payload: dict):
    """Свести выбранные независимые тома в один PDF. Это реальное слияние файлов через PyMuPDF."""
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    selected = payload.get("volumes") or VOL_ORDER
    selected = [v for v in VOL_ORDER if v in selected]
    if not selected:
        raise HTTPException(400, "Выберите хотя бы один том")
    vols = {v["id"]: v for v in p["volumes"]}
    build_id = "build-" + now_msk().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    out_path = BUILDS / f"{build_id}.pdf"
    tmp_path = BUILDS / f".{build_id}.tmp.pdf"
    t0 = time.perf_counter()
    try:
        doc = fitz.open()
        for vid in selected:
            with fitz.open(asset_path(vols[vid]["file"])) as src:
                doc.insert_pdf(src)
        doc.set_metadata({"title": f"AI-ИД · {p['short']} — сводная", "author": "AI-ИД",
                          "subject": "Исполнительная документация", "creator": "AI-ИД"})
        doc.save(tmp_path, garbage=1, deflate=True)
        doc.close()
        os.replace(tmp_path, out_path)
        pages = len(fitz.open(out_path))
        total_seconds = round(time.perf_counter() - t0, 2)
        sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
        entry = {
            "id": build_id, "projectId": pid, "projectShort": p["short"], "createdAt": now_human(),
            "volumes": selected, "volumesLabels": [vols[v]["name"] for v in selected],
            "pages": pages, "sizeMB": round(out_path.stat().st_size / 1048576, 1),
            "sha256": sha, "durationSec": total_seconds, "file": f"{build_id}.pdf",
            "url": f"/api/downloads/{build_id}",
            "kind": "full" if selected == VOL_ORDER else ("single" if len(selected) == 1 else "partial"),
        }
        state = load_state(); state.setdefault("builds", []).insert(0, entry)
        # держим последние сборки, чтобы не копить гигабайты
        for old in state["builds"][MAX_KEEP:]:
            try: (BUILDS / old["file"]).unlink(missing_ok=True)
            except Exception: pass
        state["builds"] = state["builds"][:MAX_KEEP]
        save_state(state)
        return {"ok": True, "build": entry}
    except HTTPException:
        raise
    except Exception as e:
        try: tmp_path.unlink(missing_ok=True)
        except Exception: pass
        raise HTTPException(500, f"Не удалось собрать сводную: {e}")


@app.get("/api/downloads/{build_id}")
def download_build(build_id: str):
    if not re.fullmatch(r"build-\d{8}-\d{6}-[a-f0-9]{5}", build_id):
        raise HTTPException(400, "Некорректный идентификатор сборки")
    state = load_state()
    e = next((b for b in state.get("builds", []) if b["id"] == build_id), None)
    if not e:
        raise HTTPException(404, "Сборка не найдена")
    path = BUILDS / e["file"]
    if not path.exists():
        raise HTTPException(404, "Файл сборки удалён")
    names = {"full": "ТОМ 1-3", "single": e["volumesLabels"][0], "partial": " · ".join(e["volumesLabels"])}
    fn = f"AI-ИД · {e['projectShort']} · {names[e['kind']]} · {e['pages']} стр.pdf"
    return FileResponse(path, media_type="application/pdf", filename=fn)


@app.get("/api/archive")
def archive():
    state = load_state()
    seed = []
    for p in DATA:
        v = p["volumes"]
        seed.append({"id": "seed-"+p["id"], "seed": True, "projectId": p["id"], "projectShort": p["short"],
                     "createdAt": p["updated"], "pages": p["checkedPages"],
                     "volumesLabels": [x["name"] for x in v],
                     "kind": "full", "sizeMB": None, "url": f"/api/projects/{p['id']}/download"})
    return {"builds": state.get("builds", []), "seed": seed}


@app.post("/api/projects/{pid}/audit/run")
def audit_run(pid: str):
    p = BY_ID.get(pid)
    if not p:
        raise HTTPException(404, "Проект не найден")
    a = dict(p["audit"]); a["generatedAt"] = now_human()
    state = load_state(); state.setdefault("auditRuns", {})[pid] = a["generatedAt"]; save_state(state)
    return {"ok": True, "audit": a}


@app.get("/api/library")
def library():
    return {
        "norms": [
          {"code":"ГОСТ Р 51872-2019","name":"Документация исполнительная геодезическая. Правила выполнения","kind":"геодезия"},
          {"code":"СП 48.13330.2019","name":"Организация строительства","kind":"организация"},
          {"code":"СП 70.13330.2012","name":"Несущие и ограждающие конструкции","kind":"конструктив"},
          {"code":"РД 11-02-2006","name":"Состав и порядок ведения исполнительной документации","kind":"состав и порядок"},
          {"code":"ГОСТ 34428-2018","name":"Системы эвакуационные фотолюминесцентные","kind":"эвакуация"},
        ],
        "rules": [
          {"n":"01","title":"Содержание = страницы","text":"Каждая запись реестра сверяется с фактическим PDF, а не с шаблоном: изменилась вёрстка — пересчитываются все ссылки."},
          {"n":"02","title":"Один номер — одно место","text":"Сквозные номера — справа внизу; дробные k/N — по центру. Однолистные документы без дроби."},
          {"n":"03","title":"Сертификат — до последней страницы","text":"Реестр Т3 покрывает свод без пропусков; аналоги и открытые позиции маркируются отдельно."},
          {"n":"04","title":"Тома независимы, свод производен","text":"Т1, Т2 и Т3 собираются отдельно и в любом порядке сводятся в один PDF."},
        ],
        "colors": []
    }


@app.post("/api/tom1/build")
def tom1_build(payload: dict):
    """Демо-сборка актов по загруженным файлам (base64 JSON). Исходники не сохраняются."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    notes = payload.get("notes") or {}
    if isinstance(notes, str):
        notes = {"text": notes, "files": []}
    try:
        result = build_acts(
            payload.get("sample") or [],
            str(notes.get("text") or ""),
            notes.get("files") or [],
            payload.get("base") or [],
        )
    except ActsError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001 - показываем понятную ошибку локального API
        raise HTTPException(500, f"Не удалось собрать акты: {type(exc).__name__}: {exc}")

    build_id = "tom1-" + now_msk().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    (TOM1_BUILDS / f"{build_id}.pdf").write_bytes(result["pdf"])
    (TOM1_BUILDS / f"{build_id}.zip").write_bytes(result["zip"])

    # Держим последние 12 сборок (24 файла); старые удаляем.
    files = sorted(TOM1_BUILDS.glob("tom1-*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[24:]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass

    summary = dict(result["summary"])
    summary.update({
        "id": build_id,
        "pdf": f"/api/tom1/download/{build_id}.pdf",
        "zip": f"/api/tom1/download/{build_id}.zip",
        "createdAt": now_human(),
    })
    return summary


@app.get("/api/tom1/download/{filename}")
def tom1_download(filename: str):
    if not re.fullmatch(r"tom1-\d{8}-\d{6}-[a-f0-9]{5}\.(pdf|zip)", filename):
        raise HTTPException(400, "Некорректный идентификатор сборки")
    path = TOM1_BUILDS / filename
    if not path.is_file():
        raise HTTPException(404, "Сборка не найдена")
    if filename.endswith(".zip"):
        return FileResponse(path, media_type="application/zip",
                            filename=f"AI-ИД · Школа · Акты (ДЕМО) · {filename[len('tom1-'):len('tom1-') + 15]}.zip")
    return FileResponse(path, media_type="application/pdf",
                        filename=f"AI-ИД · Школа · Акты (ДЕМО) · {filename[len('tom1-'):len('tom1-') + 15]}.pdf")


# ─────────────────────────── ТОМ 2 · ИСПОЛНИТЕЛЬНЫЕ СХЕМЫ ───────────────────────────
@app.post("/api/tom2/stamp/analyze")
def tom2_stamp_analyze(payload: dict):
    """Перерисовать штамп ИД и распознать его реквизиты. Изображение не сохраняется."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    image = payload.get("image") if isinstance(payload.get("image"), dict) else payload
    if not isinstance(image, dict) or not image.get("data"):
        raise HTTPException(422, "Загрузите изображение штампа (PNG, JPG, WEBP, BMP или TIFF).")
    try:
        return tom2_analyze_stamp(image)
    except Tom2Error as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001 - понятная ошибка локального API
        raise HTTPException(500, f"Не удалось обработать штамп: {type(exc).__name__}: {exc}")


@app.post("/api/tom2/build")
def tom2_build(payload: dict):
    """Демо-сборка Тома 2: титул, содержание, нумерация и замена штампов в PDF."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    files = payload.get("files") or []
    stamp = payload.get("stamp") or {}
    options = payload.get("options") or {}
    if not isinstance(files, list) or not isinstance(stamp, dict) or not isinstance(options, dict):
        raise HTTPException(400, "Некорректные данные сборки")
    try:
        result = tom2_build_volume(files, stamp, options)
    except Tom2Error as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось собрать Том 2: {type(exc).__name__}: {exc}")

    build_id = "tom2-" + now_msk().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    (TOM2_BUILDS / f"{build_id}.pdf").write_bytes(result["pdf"])
    (TOM2_BUILDS / f"{build_id}.zip").write_bytes(result["zip"])
    # Держим последние 12 сборок (24 файла).
    old_files = sorted(TOM2_BUILDS.glob("tom2-*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in old_files[24:]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass

    summary = dict(result["summary"])
    summary.update({
        "id": build_id,
        "pdf": f"/api/tom2/download/{build_id}.pdf",
        "zip": f"/api/tom2/download/{build_id}.zip",
        "createdAt": now_human(),
    })
    return summary


@app.get("/api/tom2/download/{filename}")
def tom2_download(filename: str):
    if not re.fullmatch(r"tom2-\d{8}-\d{6}-[a-f0-9]{5}\.(pdf|zip)", filename):
        raise HTTPException(400, "Некорректный идентификатор сборки")
    path = TOM2_BUILDS / filename
    if not path.is_file():
        raise HTTPException(404, "Сборка не найдена")
    ts = filename[len("tom2-"):len("tom2-") + 15]
    if filename.endswith(".zip"):
        return FileResponse(path, media_type="application/zip",
                            filename=f"AI-ИД · Том 2 · Схемы (ДЕМО) · {ts}.zip")
    return FileResponse(path, media_type="application/pdf",
                        filename=f"AI-ИД · Том 2 · Схемы (ДЕМО) · {ts}.pdf")


# ─────────────────────────── ТОМ 3 · СЕРТИФИКАТЫ И ПАСПОРТА ───────────────────────────
@app.post("/api/tom3/registry")
def tom3_registry(payload: dict):
    """Разобрать ведомость/смету/спецификацию: материалы — в реестр, работы — отдельно."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    try:
        return tom3_analyze_registry(payload.get("files") or [])
    except Tom3Error as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось разобрать ведомость: {type(exc).__name__}: {exc}")


@app.post("/api/tom3/search")
def tom3_search(payload: dict):
    """Найти сертификаты по реестру среди загруженных файлов (PDF/сканы)."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    try:
        return tom3_search_certificates(payload.get("items") or [], payload.get("certificates") or [])
    except Tom3Error as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось выполнить поиск сертификатов: {type(exc).__name__}: {exc}")


@app.post("/api/tom3/build")
def tom3_build(payload: dict):
    """Демо-сборка Тома 3: титул, реестр, сертификаты, нумерация; PDF и ZIP."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Некорректный запрос")
    options = payload.get("options") or {}
    if not isinstance(options, dict):
        raise HTTPException(400, "Некорректные параметры сборки")
    try:
        result = tom3_build_volume(payload.get("items") or [], payload.get("certificates") or [], options)
    except Tom3Error as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось собрать Том 3: {type(exc).__name__}: {exc}")

    build_id = "tom3-" + now_msk().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    (TOM3_BUILDS / f"{build_id}.pdf").write_bytes(result["pdf"])
    (TOM3_BUILDS / f"{build_id}.zip").write_bytes(result["zip"])
    old_files = sorted(TOM3_BUILDS.glob("tom3-*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in old_files[24:]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass
    summary = dict(result["summary"])
    summary.update({
        "id": build_id,
        "pdf": f"/api/tom3/download/{build_id}.pdf",
        "zip": f"/api/tom3/download/{build_id}.zip",
        "createdAt": now_human(),
    })
    return summary


@app.get("/api/tom3/download/{filename}")
def tom3_download(filename: str):
    if not re.fullmatch(r"tom3-\d{8}-\d{6}-[a-f0-9]{5}\.(pdf|zip)", filename):
        raise HTTPException(400, "Некорректный идентификатор сборки")
    path = TOM3_BUILDS / filename
    if not path.is_file():
        raise HTTPException(404, "Сборка не найдена")
    ts = filename[len("tom3-"):len("tom3-") + 15]
    if filename.endswith(".zip"):
        return FileResponse(path, media_type="application/zip",
                            filename=f"AI-ИД · Том 3 · Сертификаты и паспорта (ДЕМО) · {ts}.zip")
    return FileResponse(path, media_type="application/pdf",
                        filename=f"AI-ИД · Том 3 · Сертификаты и паспорта (ДЕМО) · {ts}.pdf")


# --- SEO: robots.txt, sitemap.xml, мета-теги по маршрутам, статика ---
# Публичный домен сайта. Переопределяется переменной окружения SITE_URL
# (например, при локальной проверке SEO: SITE_URL=http://127.0.0.1:8787).
DEFAULT_SITE_URL = "https://ai999id.ru"
SEO_DEFAULT_ROBOTS = "index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"
SEO_PAGES = {
    "/": ("AI-ИД — исполнительная документация под ключ",
          "AI-ИД — командный центр исполнительной документации: акты скрытых работ, исполнительные схемы, "
          "сертификаты и паспорта, ИИ-аудит и сборка томов. Демо-комплект школы в Воронеже."),
    "/projects": ("Объекты и тома исполнительной документации — AI-ИД",
                  "Объекты AI-ИД: школа на 2000 мест в Воронеже — тома 1–3, демо-акты, исполнительные схемы, "
                  "сертификаты и паспорта, ИИ-аудит и сборка сводной ИД."),
    "/tom1": ("Том 1. Акты и ведомости — AI-сборка | AI-ИД",
              "Загрузите образец акта, реквизиты и ведомость — AI-ИД соберёт акты скрытых работ, акты измерений, "
              "протоколы и ведомость материалов в PDF и ZIP. OCR фото и сканов, проверка качества."),
    "/tom2": ("Том 2. Исполнительные схемы — замена штампов | AI-ИД",
              "Загрузите проектные PDF и штамп ИД: AI-ИД очистит и распознает штамп, заменит старые штампы, "
              "сделает титульный лист, содержание и сквозную нумерацию. Демо-сборка."),
    "/tom3": ("Том 3. Сертификаты и паспорта по реестру | AI-ИД",
              "Ведомость, смета или спецификация → материалы без работ → реестр документов о качестве → "
              "поиск сертификатов и паспортов среди загруженных файлов, титул, нумерация и том PDF/ZIP."),
    "/audit": ("ИИ-аудит исполнительной документации — AI-ИД",
               "Демо-аудит комплекта ИД: комплектность томов и страниц, реестры, сертификаты и открытые позиции. "
               "Индекс доверия, шесть проверок и отчёт по объекту."),
    "/library": ("Методика и нормативы исполнительной документации — AI-ИД",
                 "Нормативы и правила ведения ИД: ГОСТ Р 51872-2019, СП 48.13330.2019, СП 70.13330.2012, "
                 "РД 11-02-2006, ГОСТ 34428-2018 и правила реестров."),
    "/archive": ("Архив сборок исполнительной документации — AI-ИД",
                 "История собранных комплектов ИД: независимые тома 1–3, сводные PDF, скачивание и проверка "
                 "состава. Демо-архив AI-ИД."),
    "/services": ("Услуги и стоимость исполнительной документации — AI-ИД",
                  "Исполнительная документация под ключ — 50 000 ₽ за объект. Бесплатная консультация и аудит "
                  "документов. Исправления по вине заказчика — 1 000 ₽ за каждое. Требования к исходным данным "
                  "и заявка на сайте."),
    "/privacy": ("Политика обработки персональных данных — AI-ИД",
                 "Политика обработки персональных данных сайта AI-ИД: какие данные собираются через форму "
                 "заявки, цели обработки, срок хранения и отзыв согласия."),
}
VOLUME_META = {
    "acts": ("Акты и ведомости", "/tom1"),
    "schemes": ("Исполнительные схемы", "/tom2"),
    "certificates": ("Сертификаты и паспорта", "/tom3"),
}


def _site_base(request: Request) -> str:
    """Публичный адрес сайта: SITE_URL из окружения или из Host/прокси-заголовков."""
    env = (os.environ.get("SITE_URL") or "").strip().rstrip("/")
    if env:
        return env
    return DEFAULT_SITE_URL


def _short_text(text: str, limit: int = 170) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    if " " in cut:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip(" ,.;:") + "…"


def _seo_meta(path: str) -> dict:
    """SEO-данные маршрута: title, description, robots, canonical, признак 200/404."""
    p = "/" + str(path or "").strip("/")
    p = p.rstrip("/") or "/"
    if p in SEO_PAGES:
        title, desc = SEO_PAGES[p]
        return {"ok": True, "title": title, "desc": desc, "robots": SEO_DEFAULT_ROBOTS, "canonical": p}
    m = re.fullmatch(r"/projects/([^/]+)", p)
    if m and m.group(1) in BY_ID:
        pr = BY_ID[m.group(1)]
        title = f"{pr.get('short') or pr.get('title') or 'Объект'} — объект ИД | AI-ИД"
        desc = _short_text(pr.get("description") or f"Объект {pr.get('title', '')}: тома 1–3, аудит и сборка ИД.")
        return {"ok": True, "title": title, "desc": desc, "robots": SEO_DEFAULT_ROBOTS, "canonical": p}
    m = re.fullmatch(r"/projects/([^/]+)/volumes/(acts|schemes|certificates)", p)
    if m and m.group(1) in BY_ID:
        name, ai_path = VOLUME_META[m.group(2)]
        pr = BY_ID[m.group(1)]
        num = VOL_ORDER.index(m.group(2)) + 1
        return {"ok": True, "title": f"{name} — Том {num} · {pr.get('short', '')} | AI-ИД",
                "desc": f"Техническая страница тома {num} «{name}» объекта {pr.get('title', '')}. "
                        f"Основная AI-страница тома — {ai_path}.",
                "robots": "noindex, follow", "canonical": ai_path}
    return {"ok": False, "title": "Страница не найдена — AI-ИД",
            "desc": "Запрошенная страница не найдена на сайте AI-ИД. Откройте главную или один из разделов: "
                    "объекты, тома 1–3, ИИ-аудит, методика, архив.",
            "robots": "noindex, follow", "canonical": p}


_INDEX_CACHE = {"mtime": -1.0, "text": ""}


def _index_template() -> str:
    p = DIST / "index.html"
    m = p.stat().st_mtime
    if _INDEX_CACHE["mtime"] != m or not _INDEX_CACHE["text"]:
        _INDEX_CACHE["text"] = p.read_text(encoding="utf-8")
        _INDEX_CACHE["mtime"] = m
    return _INDEX_CACHE["text"]


def _render_index(path: str, base: str, meta: dict, status: int) -> str:
    """Подставить в index.html уникальные title/description/canonical/OG и JSON-LD."""
    t = _index_template()
    esc = lambda v: html.escape(str(v), quote=True)
    title, desc, robots = esc(meta["title"]), esc(meta["desc"]), esc(meta["robots"])
    canon = esc(base + (meta.get("canonical") or path))
    url = esc(base + path)
    img = esc(base + "/og-image.jpg")
    replacements = [
        (r"<title>[^<]*</title>", f"<title>{title}</title>"),
        (r'<meta name="description" content="[^"]*"\s*/?>', f'<meta name="description" content="{desc}" />'),
        (r'<meta name="robots" content="[^"]*"\s*/?>', f'<meta name="robots" content="{robots}" />'),
        (r'<meta property="og:title" content="[^"]*"\s*/?>', f'<meta property="og:title" content="{title}" />'),
        (r'<meta property="og:description" content="[^"]*"\s*/?>', f'<meta property="og:description" content="{desc}" />'),
        (r'<meta property="og:url" content="[^"]*"\s*/?>', f'<meta property="og:url" content="{url}" />'),
        (r'<meta property="og:image" content="[^"]*"\s*/?>', f'<meta property="og:image" content="{img}" />'),
        (r'<meta name="twitter:title" content="[^"]*"\s*/?>', f'<meta name="twitter:title" content="{title}" />'),
        (r'<meta name="twitter:description" content="[^"]*"\s*/?>', f'<meta name="twitter:description" content="{desc}" />'),
        (r'<meta name="twitter:image" content="[^"]*"\s*/?>', f'<meta name="twitter:image" content="{img}" />'),
    ]
    for pattern, replacement in replacements:
        t = re.sub(pattern, lambda _m, r=replacement: r, t, count=1, flags=re.S)

    # canonical в шаблоне не задан (Vite пытается собрать относительный href как
    # ассет) — вставляем абсолютный URL маршрута сразу после meta robots.
    canon_tag = f'<link rel="canonical" href="{canon}" />'
    if re.search(r'<link rel="canonical" href="[^"]*"\s*/?>', t):
        t = re.sub(r'<link rel="canonical" href="[^"]*"\s*/?>', lambda _m: canon_tag, t, count=1)
    else:
        t = re.sub(r'(<meta name="robots" content="[^"]*"\s*/?>)', lambda m: m.group(1) + "\n    " + canon_tag, t, count=1)

    # Структурированные данные schema.org: сайт, организация, страница.
    site_url = base + "/"
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": base + "/#website", "url": site_url, "name": "AI-ИД",
             "alternateName": "AI-ИД — исполнительная документация", "description": SEO_PAGES["/"][1],
             "inLanguage": "ru-RU", "publisher": {"@id": base + "/#org"}},
            {"@type": "Organization", "@id": base + "/#org", "name": "AI-ИД", "url": site_url,
             "logo": {"@type": "ImageObject", "url": base + "/icons/icon-512.png", "width": 512, "height": 512},
             "contactPoint": [{"@type": "ContactPoint", "telephone": "+7-950-767-85-75",
                               "contactType": "customer service", "areaServed": "RU", "availableLanguage": "Russian"}]},
            {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": meta["title"],
             "description": meta["desc"], "isPartOf": {"@id": base + "/#website"},
             "about": {"@id": base + "/#org"}, "inLanguage": "ru-RU"},
        ],
    }
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    extra = [f'    <script type="application/ld+json">{ld_json}</script>']
    yv = (os.environ.get("YANDEX_VERIFICATION") or "").strip()
    gv = (os.environ.get("GOOGLE_VERIFICATION") or "").strip()
    if yv:
        extra.append(f'    <meta name="yandex-verification" content="{esc(yv)}" />')
    if gv:
        extra.append(f'    <meta name="google-site-verification" content="{esc(gv)}" />')
    t = t.replace("</head>", "\n".join(extra) + "\n  </head>", 1)
    return t


@app.get("/robots.txt", include_in_schema=False)
def robots_txt(request: Request):
    """Индексация открыта для Яндекса, Google, ИИ-поиска и ассистентов; API закрыт."""
    base = _site_base(request)
    agents = ["Yandex", "YandexBot", "YandexImages", "Googlebot", "Googlebot-Image", "Google-Extended",
              "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot",
              "PerplexityBot", "Perplexity-User", "CCBot", "Bytespider", "Amazonbot", "Applebot",
              "Applebot-Extended", "meta-externalagent", "cohere-ai", "Scrapy", "DataForSeoBot", "PetalBot"]
    lines = ["# AI-ИД — сайт открыт для индексации: Яндекс, Google, ИИ-поиск и ассистенты.",
             "# Разрешено индексирование и цитирование со ссылкой на сайт; API закрыт от обхода.",
             "# Индексация и ИИ-краулеры включены по решению владельца (29.12.2026).", "",
             "User-agent: *", "Allow: /", "Disallow: /api/", ""]
    for agent in agents:
        lines += [f"User-agent: {agent}", "Allow: /", "Disallow: /api/", ""]
    lines += [f"Sitemap: {base}/sitemap.xml", ""]
    return Response("\n".join(lines), media_type="text/plain; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=3600"})


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(request: Request):
    base = _site_base(request)
    today = now_msk().strftime("%Y-%m-%d")
    entries = [("/", "1.0", "weekly"), ("/projects", "0.9", "weekly"),
               ("/tom1", "0.9", "weekly"), ("/tom2", "0.9", "weekly"), ("/tom3", "0.9", "weekly"),
               ("/audit", "0.7", "monthly"), ("/library", "0.7", "monthly"), ("/archive", "0.6", "weekly"),
               ("/services", "1.0", "weekly"), ("/privacy", "0.2", "yearly")]
    for pr in DATA:
        entries.append((f"/projects/{pr['id']}", "0.8", "weekly"))
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, prio, freq in entries:
        parts.append(f"  <url><loc>{html.escape(base + path, quote=False)}</loc><lastmod>{today}</lastmod>"
                     f"<changefreq>{freq}</changefreq><priority>{prio}</priority></url>")
    parts.append("</urlset>")
    return Response("\n".join(parts), media_type="application/xml; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=3600"})


# --- Статика собранного Vite-приложения ---
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

NO_CACHE_HTML = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    return FileResponse(DIST / "favicon.svg", headers=NO_CACHE_HTML)


@app.get("/{full_path:path}", include_in_schema=False)
def spa(full_path: str, request: Request):
    if full_path.startswith("api/"):
        raise HTTPException(404)
    target = (DIST / full_path).resolve()
    if full_path and target.is_file() and str(target).startswith(str(DIST.resolve())):
        return FileResponse(target)
    # Отсутствующий файл с расширением (картинка, скрипт и т.п.) — честный 404,
    # а не HTML-страница приложения.
    if full_path and "." in full_path.rsplit("/", 1)[-1]:
        raise HTTPException(404)
    index = DIST / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "Сначала выполните npm run build"}, status_code=503)
    path = "/" + full_path.strip("/")
    meta = _seo_meta(path)
    base = _site_base(request)
    try:
        html_text = _render_index(path, base, meta, 200 if meta["ok"] else 404)
    except Exception:
        html_text = index.read_text(encoding="utf-8")
    return Response(content=html_text, media_type="text/html; charset=utf-8",
                    status_code=200 if meta["ok"] else 404, headers=NO_CACHE_HTML)


if __name__ == "__main__":
    # В Docker задаётся HOST=0.0.0.0; локально по умолчанию слушаем только 127.0.0.1.
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8787")), log_level="info")
