# -*- coding: utf-8 -*-
"""QA-скриншоты AI-ИД: маршруты × брейкпоинты, ошибки консоли, горизонтальный overflow."""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("ATLAS_URL", "http://127.0.0.1:8787")
OUT = Path(__file__).resolve().parent.parent / "docs" / "screens"
OUT.mkdir(parents=True, exist_ok=True)
ROUTES = [
    ("home", "/"),
    ("projects", "/projects"),
    ("project", "/projects/school"),
    ("volume-acts", "/projects/school/volumes/acts"),
    ("volume-schemes", "/projects/school/volumes/schemes"),
    ("volume-certs", "/projects/school/volumes/certificates"),
    ("audit", "/audit"),
    ("library", "/library"),
    ("archive", "/archive"),
    ("tom1", "/tom1"),
    ("tom2", "/tom2"),
    ("tom3", "/tom3"),
]
VIEWPORTS = [
    (1440, 1000, "1440"), (1280, 900, "1280"), (1024, 800, "1024"), (900, 900, "900"),
    (768, 1024, "768"), (600, 900, "600"), (430, 900, "430"), (390, 844, "390"), (360, 780, "360"),
]
only = set(sys.argv[1:])
report = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    for w, h, tag in VIEWPORTS:
        if only and tag not in only:
            continue
        ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(f"{m.type}: {m.text[:300]}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {str(e)[:300]}"))
        for name, path in ROUTES:
            errors.clear()
            page.goto(BASE + path, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(700)
            m = page.evaluate("""() => {
                const de = document.documentElement;
                const over = [];
                for (const el of document.querySelectorAll('body *')) {
                    const cs = getComputedStyle(el);
                    if (cs.position === 'fixed') continue;
                    if (cs.pointerEvents === 'none') continue;
                    const r = el.getBoundingClientRect();
                    if (r.width > 0 && (r.right > innerWidth + 2 || r.left < -2)) {
                        over.push((el.tagName + '.' + (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className || '')).slice(0, 80) + ' ' + Math.round(r.left) + '..' + Math.round(r.right));
                    }
                }
                return { scroll: [de.scrollWidth, de.clientWidth], h: de.scrollHeight, over: over.slice(0, 8), overCount: over.length,
                         h1: document.querySelectorAll('h1').length, body: document.body.innerText.length };
            }""")
            row = {"viewport": tag, "name": name, "path": path, **m, "errors": list(errors)}
            report.append(row)
            print(tag, name, "scroll", m["scroll"], "h", m["h"], "h1", m["h1"], "over", m["overCount"], "err", len(errors))
            if m["over"]:
                print("    overflow:", "; ".join(m["over"]))
            for e in errors:
                print("    ERR:", e)
            page.screenshot(path=str(OUT / f"{name}-{tag}.png"), full_page=True)
        ctx.close()
    browser.close()
Path(OUT.parent / "qa-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
bad = [r for r in report if r["errors"] or r["scroll"][0] > r["scroll"][1] + 1 or r["h1"] != 1]
print("\nISSUES:", len(bad))
for r in bad:
    print(" ", r["viewport"], r["name"], "scroll", r["scroll"], "h1", r["h1"], "errors", r["errors"][:1])
