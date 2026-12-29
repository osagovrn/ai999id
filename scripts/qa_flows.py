# -*- coding: utf-8 -*-
"""Функциональный прогон AI-ИД в Chromium по демо-комплекту школы.

Проверяет: навигацию, переключатель объекта, мобильную плашку над башней,
фильтры, сборку/скачивание тома, аудит, полную сводную (481 стр.) с проверкой
SHA-256, подмножество (479 стр.) и архив. Скачанные PDF сохраняются в
runtime/qa-downloads; после прогона их и добавленные сборки можно удалить.
"""
from __future__ import annotations
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright
import fitz

SITE = Path(__file__).resolve().parent.parent
BASE = os.environ.get("ATLAS_URL", "http://127.0.0.1:8787")
OUT = SITE / "runtime" / "qa-downloads"
OUT.mkdir(parents=True, exist_ok=True)
SCREENS = SITE / "docs" / "screens"
SCREENS.mkdir(parents=True, exist_ok=True)
results = []


def step(name, **kw):
    kw["step"] = name
    results.append(kw)
    print(name, {k: v for k, v in kw.items() if k != "step"})


def archive_json():
    with urllib.request.urlopen(BASE + "/api/archive", timeout=20) as r:
        return json.load(r)


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" else None)

    # --- 1. Главная: карточки томов, клик и клавиатура ---
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(400)
    page.locator(".cmd-card--acts").click()
    page.wait_for_url("**/tom1")
    page.wait_for_selector(".tom1-page", timeout=20000)
    light_h1 = page.locator("h1").first.inner_text()
    assert "AI-сборка" in light_h1, f"карточка Тома 1 должна открывать светлую страницу: {page.url} / {light_h1}"
    step("home_card_click", url=page.url, h1=light_h1)

    # Том 1 из списка объектов и с карточки объекта тоже открывает светлую страницу.
    page.goto(BASE + "/projects", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".pc-vol").first.click()
    page.wait_for_url("**/tom1")
    page.wait_for_selector(".tom1-page", timeout=20000)
    step("projects_list_acts", url=page.url, light=page.locator(".tom1-page").count())
    page.goto(BASE + "/projects/school", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".volume-tile--acts .vt-actions a").first.click()
    page.wait_for_url("**/tom1")
    page.wait_for_selector(".tom1-page", timeout=20000)
    step("project_tile_acts", url=page.url, light=page.locator(".tom1-page").count())
    page.goto(BASE + "/", wait_until="networkidle")
    page.locator(".cmd-card--schemes").focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/tom2")
    page.wait_for_selector(".tom2-page", timeout=20000)
    step("home_card_keyboard", url=page.url, h1=page.locator("h1").first.inner_text(),
         tom2=page.locator(".tom2-page").count())
    assert page.locator(".tom2-page").count() == 1, "карточка Тома 2 с клавиатуры должна открывать светлую страницу /tom2"

    # Том 2 из списка объектов, с плитки объекта и по «Следующий том» с тома 1 — на /tom2.
    page.goto(BASE + "/projects", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".pc-vol").nth(1).click()
    page.wait_for_url("**/tom2")
    page.wait_for_selector(".tom2-page", timeout=20000)
    step("projects_list_schemes", url=page.url, tom2=page.locator(".tom2-page").count())
    page.goto(BASE + "/projects/school", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".volume-tile--schemes .vt-actions a").first.click()
    page.wait_for_url("**/tom2")
    page.wait_for_selector(".tom2-page", timeout=20000)
    step("project_tile_schemes", url=page.url, tom2=page.locator(".tom2-page").count())
    page.goto(BASE + "/projects/school/volumes/acts", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".next-pair .btn").click()
    page.wait_for_url("**/tom2")
    page.wait_for_selector(".tom2-page", timeout=20000)
    step("volume_next_schemes", url=page.url, tom2=page.locator(".tom2-page").count())
    assert "Том 2" in page.title(), f"после «Следующий том» должен открыться Том 2: {page.title()}"

    # Том 3: главная, список объектов, плитка объекта и «Следующий том».
    page.goto(BASE + "/", wait_until="networkidle")
    page.locator(".cmd-card--certificates").click()
    page.wait_for_url("**/tom3")
    page.wait_for_selector(".tom3-page", timeout=20000)
    step("home_card_certificates", url=page.url, tom3=page.locator(".tom3-page").count())
    assert page.locator(".tom3-page").count() == 1, "карточка Тома 3 на главной должна открывать /tom3"
    page.goto(BASE + "/projects", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".pc-vol").nth(2).click()
    page.wait_for_url("**/tom3")
    page.wait_for_selector(".tom3-page", timeout=20000)
    step("projects_list_certificates", url=page.url, tom3=page.locator(".tom3-page").count())
    page.goto(BASE + "/projects/school", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".volume-tile--certificates .vt-actions a").first.click()
    page.wait_for_url("**/tom3")
    page.wait_for_selector(".tom3-page", timeout=20000)
    step("project_tile_certificates", url=page.url, tom3=page.locator(".tom3-page").count())
    page.goto(BASE + "/projects/school/volumes/schemes", wait_until="networkidle")
    page.wait_for_timeout(300)
    page.locator(".next-pair .btn").click()
    page.wait_for_url("**/tom3")
    page.wait_for_selector(".tom3-page", timeout=20000)
    step("volume_next_certificates", url=page.url, tom3=page.locator(".tom3-page").count())
    assert "Том 3" in page.title(), f"после «Следующий том» должен открыться Том 3: {page.title()}"

    # --- 2. Меню: единственный объект контура ---
    page.goto(BASE + "/", wait_until="networkidle")
    page.locator(".menu-btn").click()
    page.wait_for_selector(".drawer", timeout=10000)
    drawer_projects = page.locator(".drawer-projects button")
    drawer_count = drawer_projects.count()
    drawer_projects.first.click()
    page.wait_for_timeout(300)
    obj = page.locator(".cmd-object").inner_text()
    meta = page.locator(".cmd-audit-lines").inner_text().replace("\n", " | ")
    page.keyboard.press("Escape")
    page.wait_for_selector(".drawer", state="detached")
    step("drawer_object_select", objects=drawer_count, object=obj, audit_lines=meta)
    assert drawer_count == 1 and "ШКОЛА 2026" in obj, f"в меню должен быть один школьный объект: {drawer_count}, {obj}"

    # --- 2b. Мобильная версия 390×844: одна вкладка объекта, плашка над башней ---
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    before_active = page.locator(".compact-objects button.is-active").inner_text().replace("\n", " ").strip()
    tabs_count = page.locator(".compact-objects button").count()
    page.locator(".compact-objects button").first.click()
    page.wait_for_timeout(350)
    after_active = page.locator(".compact-objects button.is-active").inner_text().replace("\n", " ").strip()
    mobile_h1 = page.locator("h1").first.inner_text().replace("\n", " ").strip()
    toolbar = page.locator(".compact-toolbar").count()
    geom = page.evaluate("""() => {
        const c = document.querySelector('.compact-city').getBoundingClientRect();
        const q = document.querySelector('.compact-plaque').getBoundingClientRect();
        return { plaqueTop: (q.top - c.top) / c.height, plaqueBottom: (q.bottom - c.top) / c.height };
    }""")
    step("mobile_object_switcher", active=after_active, tabs=tabs_count, h1=mobile_h1,
         toolbar=toolbar, viewport="390x844", plaque_top_ratio=round(geom["plaqueTop"], 3),
         plaque_bottom_ratio=round(geom["plaqueBottom"], 3))
    assert "ШКОЛА 2026" in before_active and tabs_count == 1 and toolbar == 1
    assert geom["plaqueBottom"] < 0.2, f"плашка должна быть над башней: {geom}"
    page.locator(".compact-vols button").first.click()
    page.wait_for_url("**/tom1")
    page.wait_for_selector(".tom1-page", timeout=20000)
    step("mobile_home_acts", url=page.url, light=page.locator(".tom1-page").count())
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.wait_for_timeout(350)

    # --- 3. Фильтры и поиск объектов ---
    page.goto(BASE + "/projects", wait_until="networkidle")
    before = page.locator(".project-card").count()
    page.locator(".search-box input").fill("Школа")
    page.wait_for_timeout(250)
    found = page.locator(".project-card").count()
    page.locator(".search-box input").fill("1022")
    page.wait_for_timeout(250)
    found_code = page.locator(".project-card").count()
    page.locator(".search-box input").fill("несуществующий-объект")
    page.wait_for_timeout(250)
    not_found = page.locator(".project-card").count()
    page.locator(".search-box input").fill("")
    page.locator(".filter-pills button").nth(1).click()
    page.wait_for_timeout(250)
    ready = page.locator(".project-card").count()
    page.locator(".filter-pills button").nth(2).click()
    page.wait_for_timeout(250)
    attention = page.locator(".project-card").count()
    page.locator(".filter-pills button").nth(0).click()
    page.wait_for_timeout(250)
    allc = page.locator(".project-card").count()
    step("projects_filter_search", all=allc, before=before, search_school=found,
         search_code=found_code, not_found=not_found, ready=ready, attention=attention)
    assert (before, found, found_code, not_found, ready, attention, allc) == (1, 1, 1, 0, 0, 1, 1), \
        "фильтры/поиск дали неверный результат"

    # --- 4. Отдельный том: собрать и скачать, проверить PDF (5 стр.) ---
    # Старый маршрут оставлен как технический (не основной пользовательский переход).
    page.goto(BASE + "/projects/school/volumes/acts", wait_until="networkidle")
    page.get_by_role("button", name="Собрать том отдельно").click()
    page.wait_for_selector(".inline-note--ok", timeout=30000)
    success = page.locator(".inline-note--ok").inner_text()
    gold_link = page.locator(".volume-actions a.btn-gold")
    gold_text = gold_link.inner_text()
    href = gold_link.get_attribute("href")
    with page.expect_download(timeout=120000) as dl:
        gold_link.click()
    d = dl.value
    vol_saved = OUT / "volume-acts-download.pdf"
    d.save_as(str(vol_saved))
    vdoc = fitz.open(str(vol_saved))
    vpages = vdoc.page_count
    vfirst = vdoc[0].get_text()[:120].replace("\n", " | ")
    vdoc.close()
    step("volume_build_download", success=success.replace("\n", " | "), action=gold_text,
         href=href, bytes=vol_saved.stat().st_size, pages=vpages, first=vfirst)
    assert vpages == 5, f"скачанный том: {vpages} стр. вместо 5"

    # --- 5. Аудит: школа, индекс 72, повторный запуск ---
    page.goto(BASE + "/audit", wait_until="networkidle")
    score0 = page.locator(".gauge b").first.inner_text()
    title0 = page.locator(".audit-score h2").inner_text()
    audit_tabs = page.locator(".audit-tabs button").count()
    before_run = page.locator(".audit-actions small").inner_text()
    page.locator(".audit-actions .btn-gold").click()
    page.wait_for_function("document.querySelector('.audit-actions .btn-gold')?.innerText.toLowerCase().includes('аудит завершён')", timeout=20000)
    after_run = page.locator(".audit-actions small").inner_text()
    checks = page.locator(".check").count()
    step("audit_rerun", score=score0, title=title0, tabs=audit_tabs, checks=checks,
         before=before_run, after=after_run)
    assert score0 == "72" and "Школа" in title0 and audit_tabs == 1 and checks == 6
    assert "МСК" in after_run

    # --- 6. Полная сводная школы (481 стр.) ---
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(300)
    baseline_builds = len(archive_json().get("builds", []))
    t0 = time.time()
    page.locator(".cmd-plaque").click()
    page.wait_for_selector(".asm-select", timeout=10000)
    page.wait_for_timeout(250)
    picks_all = page.locator(".asm-pick").count()
    total_all = page.locator(".asm-total b").inner_text()
    page.screenshot(path=str(SCREENS / "assemble-select-1440.png"), full_page=False)
    # выключаем том II и проверяем пересчёт; затем возвращаем
    page.locator(".asm-pick").nth(1).click()
    page.wait_for_timeout(200)
    total_two = page.locator(".asm-total b").inner_text()
    page.locator(".asm-pick").nth(1).click()
    page.wait_for_timeout(200)
    total_back = page.locator(".asm-total b").inner_text()
    step("assemble_select", picks=picks_all, total_all=total_all, without_schemes=total_two, restored=total_back)
    assert picks_all == 3 and "481" in total_all and "7" in total_two and "481" in total_back
    page.locator(".asm-select .ov-actions .btn-gold").click()
    page.wait_for_selector(".asm-done, .asm-error", timeout=600000)
    elapsed = round(time.time() - t0, 1)
    if page.locator(".asm-error").count():
        step("assemble_summary", error=page.locator(".asm-error").inner_text().replace("\n", " | "))
        raise AssertionError("сводная не собралась")
    page.wait_for_timeout(300)
    page.screenshot(path=str(SCREENS / "assemble-done-1440.png"), full_page=False)
    done_text = page.locator(".asm-done").inner_text()
    hash_text = page.locator(".asm-hash code").inner_text()
    result_grid = page.locator(".asm-grid").inner_text().replace("\n", " | ")
    dl_href = page.locator(".asm-done .ov-actions a.btn-gold").get_attribute("href")
    step("assemble_summary", elapsed_sec=elapsed, grid=result_grid, hash=hash_text, url=dl_href)
    assert "481" in result_grid, f"ожидалось 481 страниц: {result_grid}"

    with page.expect_download(timeout=600000) as dl:
        page.locator(".asm-done .ov-actions a.btn-gold").click()
    d = dl.value
    sum_saved = OUT / "summary-school-download.pdf"
    d.save_as(str(sum_saved))
    sdoc = fitz.open(str(sum_saved))
    spages = sdoc.page_count
    first = sdoc[0].get_text()[:120].replace("\n", " | ")
    last = sdoc[-1].get_text()[:120].replace("\n", " | ")
    sdoc.close()
    sha = hashlib.sha256(sum_saved.read_bytes()).hexdigest()
    builds_now = archive_json().get("builds", [])
    full_entry = next((b for b in builds_now if b.get("kind") == "full" and b.get("pages") == 481), None)
    sha_archive = full_entry.get("sha256") if full_entry else None
    step("summary_download_verify", bytes=sum_saved.stat().st_size, pages=spages, sha256=sha,
         sha_matches_archive=(sha == sha_archive), first=first, last=last)
    assert spages == 481, f"скачанная сводная: {spages} стр."
    assert sha_archive == sha, "SHA-256 скачанной сводной не совпал с записью архива"

    # --- 7. Архив показывает новую сборку ---
    page.locator(".asm-done .ov-actions button.btn-ghost").click()
    page.wait_for_url("**/archive")
    page.wait_for_timeout(900)
    rows = page.locator(".ar-row").count()
    first_row = page.locator(".ar-row").first.inner_text().replace("\n", " | ")
    new_builds = page.locator(".summary-strip--archive b").first.inner_text()
    page.screenshot(path=str(SCREENS / "archive-after-build-1440.png"), full_page=True)
    step("archive_after_build", rows=rows, new_builds=new_builds, first_row=first_row)
    assert int(new_builds) == baseline_builds + 1, "новая сборка не появилась в архиве"
    assert rows == baseline_builds + 2, f"ожидалось {baseline_builds + 2} строк (сборки + база), получено {rows}"

    # --- 7b. Подмножество: только АКТЫ + СХЕМЫ (479 стр.) ---
    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(250)
    page.locator(".cmd-plaque").click()
    page.wait_for_selector(".asm-select", timeout=10000)
    page.locator(".asm-pick").nth(2).click()   # снимаем СЕРТИФИКАТЫ
    page.wait_for_timeout(200)
    total_subset = page.locator(".asm-total b").inner_text()
    page.locator(".asm-select .ov-actions .btn-gold").click()
    page.wait_for_selector(".asm-done, .asm-error", timeout=300000)
    subset_grid = page.locator(".asm-grid").inner_text().replace("\n", " | ")
    step("assemble_subset_acts_schemes", total=total_subset, result=subset_grid)
    assert "479" in subset_grid, f"подмножество: {subset_grid}"
    page.locator(".asm-done .ov-close").click()
    page.wait_for_selector(".ov", state="detached")
    page.goto(BASE + "/archive", wait_until="networkidle")
    page.wait_for_timeout(700)
    rows2 = page.locator(".ar-row").count()
    new2 = page.locator(".summary-strip--archive b").first.inner_text()
    first_two = [page.locator(".ar-row").nth(i).inner_text().replace("\n", " | ") for i in range(2)]
    page.screenshot(path=str(SCREENS / "archive-after-build-1440.png"), full_page=True)
    step("archive_after_subset", rows=rows2, new_builds=new2, first_rows=first_two)
    assert int(new2) == baseline_builds + 2, "подмножество не добавилось в архив"
    assert rows2 == baseline_builds + 3, f"ожидалось {baseline_builds + 3} строк, получено {rows2}"

    # --- 8. Консоль ---
    step("console_errors", errors=errors)
    print("\nBUILD_STATE_MARKER")
    browser.close()

(SITE / "docs" / "qa-flows.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print("FLOW_OK")
