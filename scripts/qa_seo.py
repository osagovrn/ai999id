# -*- coding: utf-8 -*-
"""SEO-QA сайта AI-ИД: robots.txt, sitemap.xml, мета-теги по маршрутам,
canonical, OG/Twitter, JSON-LD, 404/noindex, X-Robots-Tag у API и заголовки
вкладки после гидратации React, а также статический fallback без JavaScript.

Запуск (сервер должен быть запущен на 127.0.0.1:8787; публичный домен для
canonical/sitemap — SITE_URL или https://ai999id.ru по умолчанию):
    python scripts\\qa_seo.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = (os.environ.get("QA_BASE") or "http://127.0.0.1:8787").rstrip("/")
SITE = (os.environ.get("SITE_URL") or "https://ai999id.ru").rstrip("/")
RESULTS: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})
    print(("  OK  " if ok else " FAIL ") + name + ((" — " + str(detail)[:160]) if detail and not ok else ""))
    return bool(ok)


def fetch(path: str) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(BASE + path, headers={"Accept-Encoding": "identity"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def text_of(html: str, pattern: str, flags: int = re.S) -> str:
    m = re.search(pattern, html, flags)
    return m.group(1) if m else ""


def has_meta(html: str, attr: str, name: str) -> bool:
    return bool(re.search(r'<meta\s+' + attr + r'="' + re.escape(name) + r'"', html))


def main() -> int:
    print(f"SEO QA: {BASE}")

    # ---- robots.txt ----
    st, hd, body = fetch("/robots.txt")
    robots = body.decode("utf-8", "replace")
    check("robots.txt 200", st == 200, f"status {st}")
    check("robots.txt text/plain", hd.get("content-type", "").startswith("text/plain"), hd.get("content-type", ""))
    check("robots: Allow / и Disallow /api/", "Allow: /" in robots and "Disallow: /api/" in robots)
    check("robots: Sitemap указан и ведёт на сайт", f"Sitemap: {SITE}/sitemap.xml" in robots, robots[-260:])
    for agent in ("Yandex", "Googlebot", "GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot"):
        check(f"robots: группа {agent} с Allow: /", bool(re.search(r"User-agent:\s*" + re.escape(agent) + r"\s*\nAllow:\s*/", robots)))

    # ---- sitemap.xml ----
    st, hd, body = fetch("/sitemap.xml")
    sm = body.decode("utf-8", "replace")
    check("sitemap.xml 200", st == 200, f"status {st}")
    check("sitemap.xml application/xml", "xml" in hd.get("content-type", ""), hd.get("content-type", ""))
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    for need in ("/", "/projects", "/tom1", "/tom2", "/tom3", "/audit", "/library", "/archive", "/services", "/privacy", "/projects/school"):
        check(f"sitemap содержит {need}", any(l.rstrip("/") == (SITE + need).rstrip("/") for l in locs), locs[:3])
    check("sitemap: loc абсолютные", all(l.startswith(("http://", "https://")) for l in locs) and bool(locs))

    # ---- SEO-страницы ----
    expected = {
        "/": "AI-ИД — исполнительная документация под ключ",
        "/tom1": "Том 1. Акты и ведомости — AI-сборка | AI-ИД",
        "/tom2": "Том 2. Исполнительные схемы — замена штампов | AI-ИД",
        "/tom3": "Том 3. Сертификаты и паспорта по реестру | AI-ИД",
        "/services": "Услуги и стоимость исполнительной документации — AI-ИД",
        "/privacy": "Политика обработки персональных данных — AI-ИД",
    }
    for path, title in expected.items():
        st, hd, body = fetch(path)
        page = body.decode("utf-8", "replace")
        check(f"{path}: 200", st == 200, f"status {st}")
        check(f"{path}: title серверный", f"<title>{title}</title>" in page or title in text_of(page, r"<title>(.*?)</title>"))
        check(f"{path}: description непустой", len(text_of(page, r'<meta name="description" content="([^"]*)"')) > 40)
        check(f"{path}: robots index, follow", "index, follow" in text_of(page, r'<meta name="robots" content="([^"]*)"'))
        canon = text_of(page, r'<link rel="canonical" href="([^"]*)"')
        check(f"{path}: canonical абсолютный на {path}", canon == SITE + path, canon)
        og = text_of(page, r'<meta property="og:image" content="([^"]*)"')
        check(f"{path}: og:image абсолютный", og == SITE + "/og-image.jpg", og)
        check(f"{path}: twitter large image", 'name="twitter:card" content="summary_large_image"' in page)
        check(f"{path}: JSON-LD WebSite/Organization/WebPage", '"@type": "WebSite"' in page and '"@type": "Organization"' in page and '"@type": "WebPage"' in page)
        ld = text_of(page, r'<script type="application/ld\+json">(.*?)</script>')
        try:
            data = json.loads(ld)
            check(f"{path}: JSON-LD — валидный JSON", isinstance(data.get("@graph"), list) and len(data["@graph"]) >= 3)
        except Exception as exc:  # noqa: BLE001
            check(f"{path}: JSON-LD — валидный JSON", False, str(exc))
        check(f"{path}: X-Robots-Tag отсутствует", "x-robots-tag" not in hd, hd.get("x-robots-tag", ""))

    # ---- OG-картинка ----
    st, hd, body = fetch("/og-image.jpg")
    check("og-image.jpg 200 image/jpeg", st == 200 and hd.get("content-type", "").startswith("image/jpeg"), f"{st} {hd.get('content-type')}")
    check("og-image.jpg непустая (>50 КБ)", len(body) > 50_000, f"{len(body)} байт")

    # ---- технический дубль тома ----
    st, hd, body = fetch("/projects/school/volumes/certificates")
    page = body.decode("utf-8", "replace")
    check("технический том: 200", st == 200, f"status {st}")
    check("технический том: noindex, follow", "noindex, follow" in text_of(page, r'<meta name="robots" content="([^"]*)"'))
    check("технический том: canonical на /tom3", text_of(page, r'<link rel="canonical" href="([^"]*)"') == SITE + "/tom3")

    # ---- объект ----
    st, hd, body = fetch("/projects/school")
    page = body.decode("utf-8", "replace")
    check("объект /projects/school: 200", st == 200, f"status {st}")
    check("объект: title с названием", "объект ИД" in text_of(page, r"<title>(.*?)</title>"))
    check("объект: canonical на /projects/school", text_of(page, r'<link rel="canonical" href="([^"]*)"') == SITE + "/projects/school")

    # ---- 404 ----
    st, hd, body = fetch("/eto-tochno-net")
    page = body.decode("utf-8", "replace")
    check("неизвестный URL: 404", st == 404, f"status {st}")
    check("неизвестный URL: title «Страница не найдена»", "Страница не найдена" in text_of(page, r"<title>(.*?)</title>"))
    check("неизвестный URL: noindex, follow", "noindex, follow" in text_of(page, r'<meta name="robots" content="([^"]*)"'))
    st, hd, body = fetch("/assets/does-not-exist-12345678.js")
    check("несуществующий ассет: 404", st == 404, f"status {st}")

    # ---- API noindex ----
    st, hd, body = fetch("/api/projects")
    check("/api/projects: 200 + X-Robots-Tag noindex", st == 200 and "noindex" in hd.get("x-robots-tag", ""), f"{st} {hd.get('x-robots-tag')}")
    check("/api/projects: JSON", hd.get("content-type", "").startswith("application/json"), hd.get("content-type", ""))

    # ---- без JavaScript (статический fallback) ----
    st, hd, body = fetch("/")
    page = body.decode("utf-8", "replace")
    check("index: статический h1 в #root", 'class="seo-fallback"' in page and "<h1>AI-ИД — исполнительная документация под ключ</h1>" in page)
    check("index: ссылки на разделы в fallback", all(href in page for href in ('href="/projects"', 'href="/tom1"', 'href="/tom2"', 'href="/tom3"')))

    # ---- браузер: заголовки вкладки после гидратации ----
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        check("Playwright доступен", False, str(exc))
    else:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1440, "height": 900})
            pg = ctx.new_page()
            errors: list[str] = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
            for path, needle in (("/", "исполнительная документация под ключ"),
                                 ("/tom3", "Том 3"), ("/projects/school", "объект ИД"),
                                 ("/projects/school/volumes/certificates", "Сертификаты и паспорта")):
                pg.goto(BASE + path, wait_until="networkidle")
                pg.wait_for_timeout(600)
                title = pg.title()
                check(f"React title {path}", needle in title, title)
            check("браузер: 0 ошибок консоли", not errors, "; ".join(errors[:3]))
            ctx.close()

            # без JS — статический fallback
            nojs = b.new_context(java_script_enabled=False, viewport={"width": 1280, "height": 900})
            pg2 = nojs.new_page()
            pg2.goto(BASE + "/", wait_until="load")
            h1 = pg2.locator("h1").first.inner_text(timeout=10000)
            links = pg2.locator(".seo-fallback a").count()
            check("без JS: виден h1 fallback", "AI-ИД" in h1, h1)
            check("без JS: ссылки fallback видны", links >= 6, f"{links} ссылок")
            nojs.close()
            b.close()

    total = len(RESULTS)
    bad = [r for r in RESULTS if not r["ok"]]
    print(f"\nSEO QA: {total - len(bad)}/{total} проверок пройдено")
    out = Path(__file__).resolve().parent.parent / "docs" / "qa-seo.json"
    out.write_text(json.dumps({"base": BASE, "site": SITE, "checks": RESULTS, "ok": not bad}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SEO_QA_OK" if not bad else "SEO_QA_FAILED")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
