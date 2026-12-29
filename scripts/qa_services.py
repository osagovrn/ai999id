# -*- coding: utf-8 -*-
"""QA страницы услуг и приёма заявок: SEO, тексты, форма, API /api/leads, адаптив.
Запуск: python scripts\\qa_services.py (сервер на 127.0.0.1:8787)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8787"
LEADS = SITE / "runtime" / "leads.jsonl"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), str(detail)[:200]))
    print(("  OK  " if ok else " FAIL ") + name + ((" — " + str(detail)[:160]) if detail and not ok else ""))


def fetch(path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def post(path: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
        except Exception:
            body = {}
        return e.code, body


def cleanup_qa_leads() -> None:
    if not LEADS.exists():
        return
    kept = []
    for line in LEADS.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except Exception:
            continue
        if item.get("source") != "qa-services":
            kept.append(line)
    LEADS.write_text(("\n".join(kept) + "\n") if kept else "", encoding="utf-8")


def main() -> int:
    # SEO
    st, page = fetch("/services")
    check("/services 200", st == 200, str(st))
    check("/services title", "Услуги и стоимость исполнительной документации" in page)
    check("/services canonical", 'href="https://ai999id.ru/services"' in page)
    check("/services description", "50 000 ₽" in page)
    st, page = fetch("/privacy")
    check("/privacy 200", st == 200, str(st))
    check("/privacy title", "Политика обработки персональных данных" in page)
    st, sm = fetch("/sitemap.xml")
    check("sitemap: /services", "https://ai999id.ru/services" in sm)
    check("sitemap: /privacy", "https://ai999id.ru/privacy" in sm)

    # API заявок
    cleanup_qa_leads()
    before = LEADS.exists()
    st, res = post("/api/leads", {})
    check("leads: без имени/телефона — 422", st == 422, f"{st} {res}")
    st, res = post("/api/leads", {"name": "QA", "phone": "+70000000000", "consent": False})
    check("leads: без согласия — 422", st == 422, f"{st} {res}")
    st, res = post("/api/leads", {"name": "QA", "phone": "+70000000000", "consent": True, "website": "bot"})
    check("leads: honeypot не сохраняется", st == 200 and res.get("stored") is False, f"{st} {res}")
    st, res = post("/api/leads", {"name": "QA-Услуги", "phone": "+70000000000", "email": "qa@example.test",
                                  "company": "QA", "object": "QA-объект", "topic": "Бесплатная консультация",
                                  "message": "Проверка формы", "consent": True, "source": "qa-services"})
    check("leads: валидная заявка принимается", st == 200 and res.get("ok") is True and res.get("stored") is True, f"{st} {res}")
    check("leads: файл заявок создан", LEADS.exists(), str(LEADS))
    if LEADS.exists():
        lines = [json.loads(x) for x in LEADS.read_text(encoding="utf-8").splitlines() if x.strip()]
        found = any(x.get("source") == "qa-services" and x.get("name") == "QA-Услуги" for x in lines)
        check("leads: заявка записана", found)
        check("leads: пароль/секреты не пишутся", "password" not in LEADS.read_text(encoding="utf-8").lower())
    cleanup_qa_leads()

    # Браузер
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        for width, height, label in ((1440, 950, "desktop"), (390, 844, "mobile")):
            ctx = b.new_context(viewport={"width": width, "height": height})
            pg = ctx.new_page()
            errs: list[str] = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append(m.text[:200]) if m.type == "error" else None)
            pg.goto(BASE + "/services", wait_until="networkidle")
            pg.wait_for_selector(".services-page", timeout=20000)
            pg.wait_for_timeout(400)
            info = pg.evaluate("""() => ({
              h1: document.querySelector('h1')?.innerText || '',
              text: document.querySelector('.services-page')?.innerText || '',
              over: document.documentElement.scrollWidth - window.innerWidth,
              form: !!document.querySelector('.services-form'),
              fields: document.querySelectorAll('.services-form input:not([type=checkbox]), .services-form select, .services-form textarea').length,
              contacts: [...document.querySelectorAll('.services-contact')].map(a => a.getAttribute('href')),
            })""")
            check(f"UI {label}: h1", "Исполнительная документация" in info["h1"], info["h1"][:80])
            check(f"UI {label}: цена 50 000 ₽", "50 000 ₽" in info["text"])
            check(f"UI {label}: цена 1 000 ₽", "1 000 ₽" in info["text"])
            check(f"UI {label}: бесплатные консультация и аудит", "Бесплатная консультация" in info["text"] and "аудит" in info["text"].lower())
            check(f"UI {label}: требования к проектам/акту/материалам", "AutoCAD" in info["text"] and "Образец акта" in info["text"] and "Спецификациях" in info["text"] or "спецификации" in info["text"])
            check(f"UI {label}: email и телефон", "yvwvy@ya.ru" in info["text"] and "+7 950 767-85-75" in info["text"])
            check(f"UI {label}: ссылки WhatsApp/Telegram/tel", any("wa.me/79507678575" in h for h in info["contacts"]) and any("t.me/+79507678575" in h for h in info["contacts"]) and any(h == "tel:+79507678575" for h in info["contacts"]))
            check(f"UI {label}: форма с полями", info["form"] and info["fields"] >= 7, str(info["fields"]))
            check(f"UI {label}: нет горизонтального переполнения", info["over"] <= 1, str(info["over"]))
            check(f"UI {label}: 0 ошибок консоли", not errs, "; ".join(errs[:2]))
            # Валидация без согласия: mailto не должен открываться, показываем ошибку
            pg.locator('.services-form button[type="submit"]').click()
            pg.wait_for_timeout(300)
            err_text = pg.locator(".services-error").inner_text() if pg.locator(".services-error").count() else ""
            check(f"UI {label}: валидация пустой формы", bool(err_text), err_text)
            ctx.close()
        b.close()

    total = len(RESULTS)
    bad = [r for r in RESULTS if not r[1]]
    print(f"\nSERVICES QA: {total - len(bad)}/{total} проверок пройдено")
    (SITE / "docs" / "qa-services.json").write_text(
        json.dumps({"ok": not bad, "checks": [{"name": n, "ok": o, "detail": d} for n, o, d in RESULTS]},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print("SERVICES_QA_OK" if not bad else "SERVICES_QA_FAILED")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
