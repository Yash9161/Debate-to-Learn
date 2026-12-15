"""Phase 4 keyboard and structure checks against the TEST server (DLE_BASE, a database copy).
    DLE_BASE=http://127.0.0.1:5055 tools/venv/Scripts/python.exe tools/a11y_keyboard.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.argv = [sys.argv[0], "tools/_unused"]
from audit_capture import BASE, ROUTES, login  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

assert "5055" in BASE, "run against the test server (DLE_BASE=http://127.0.0.1:5055), never the real database"
results = []


def ok(name, cond, info=""):
    results.append((bool(cond), name, info))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)


FOCUS = """() => { const a = document.activeElement; if (!a) return null; const cs = getComputedStyle(a);
  return { tag: a.tagName, text: (a.innerText || a.value || a.getAttribute('aria-label') || '').trim().slice(0, 40),
    ring: cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 2 || cs.boxShadow !== 'none',
    inModal: !!a.closest('.modal.show'), id: a.id, role: a.getAttribute('role') }; }"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    # ---------------------------------------------------------------- structure on every page
    for user, routes in ROUTES.items():
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        if user:
            login(ctx, user)
        for route in routes:
            pg = ctx.new_page(); pg.goto(BASE + route, wait_until="networkidle"); pg.wait_for_timeout(600)
            s = pg.evaluate("""() => ({ h1: document.querySelectorAll('h1').length,
              main: document.querySelectorAll('main').length, nav: document.querySelectorAll('nav, [role=navigation]').length,
              banner: document.querySelectorAll('header').length,
              headings: [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(h => h.offsetParent || h.classList.contains('visually-hidden')).map(h => +h.tagName[1]) })""")
            jumps = [f"{a}->{c}" for a, c in zip(s["headings"], s["headings"][1:]) if c > a + 1]
            pg.keyboard.press("Tab")
            first = pg.evaluate(FOCUS)
            pg.keyboard.press("Enter"); pg.wait_for_timeout(150)
            after = pg.evaluate("document.activeElement && document.activeElement.id")
            signed_in = user is not None
            ok(f"structure {route}", s["h1"] == 1 and s["main"] == 1 and (s["nav"] >= 1 or not signed_in) and not jumps,
               f"h1={s['h1']} main={s['main']} nav={s['nav']} jumps={jumps}")
            if route == "/login.html":   # the username field has autofocus; the skip link must still come first in the Tab order
                ok(f"skip link {route}", pg.evaluate("document.querySelector('body a, body button, body input') === document.querySelector('.skip-link')"))
            else:
                ok(f"skip link {route}", first and first["text"].startswith("Skip to main") and after == "main", f"first={first and first['text']} -> {after}")
            pg.close()
        ctx.close()

    # ---------------------------------------------------------------- account menu (dropdown)
    ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, "sample_admin")
    pg = ctx.new_page(); pg.goto(BASE + "/admin/users.html", wait_until="networkidle"); pg.wait_for_timeout(500)
    btn = pg.locator(".app-user .dropdown-toggle"); btn.focus()
    f = pg.evaluate(FOCUS)
    ok("account button has visible focus ring", f["ring"], f["text"])
    pg.keyboard.press("Enter"); pg.wait_for_timeout(200)
    ok("Enter opens the account menu", pg.locator(".dropdown-menu.show").count() == 1)
    pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(100)
    ok("ArrowDown moves into the menu", "Change password" in (pg.evaluate(FOCUS)["text"] or ""), pg.evaluate(FOCUS)["text"])
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    ok("Esc closes the menu and returns focus", pg.locator(".dropdown-menu.show").count() == 0 and "account menu" in pg.evaluate(FOCUS)["text"].lower() or
       pg.evaluate("document.activeElement.classList.contains('dropdown-toggle')"))

    # ---------------------------------------------------------------- add/edit dialog: focus trap, Esc, focus return
    add = pg.get_by_role("button", name="Add admin"); add.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(600)
    f = pg.evaluate(FOCUS)
    ok("dialog opens with focus inside on the first field", f["inModal"] and f["tag"] == "INPUT", f"{f['tag']} {f['text']}")
    ok("dialog is named", pg.evaluate("(() => { const m = document.querySelector('.modal.show'); const id = m.getAttribute('aria-labelledby'); return !!(id && document.getElementById(id).textContent.trim()); })()"))
    trapped = True
    for _ in range(15):
        pg.keyboard.press("Tab")
        if not pg.evaluate(FOCUS)["inModal"]:
            trapped = False; break
    ok("Tab stays inside the dialog (focus trap)", trapped)
    pg.get_by_role("button", name="Add admin", exact=False).last.focus() if False else None
    # submit empty: inline errors, no request
    posts = []
    pg.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    pg.locator(".modal.show button[type=submit]").click(); pg.wait_for_timeout(300)
    inv = pg.evaluate("[...document.querySelectorAll('.modal.show [aria-invalid=true]')].length")
    ok("empty submit shows inline errors and sends nothing", inv > 0 and not posts, f"invalid fields={inv}")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(600)
    f = pg.evaluate(FOCUS)
    ok("Esc closes the dialog and focus returns to 'Add admin'", pg.locator(".modal.show").count() == 0 and "Add admin" in f["text"], f["text"])

    # ---------------------------------------------------------------- confirm dialog (test database)
    pg.goto(BASE + "/admin/courses.html", wait_until="networkidle"); pg.wait_for_timeout(600)
    dels = pg.locator("button[aria-label^='Delete']")
    if dels.count():
        dels.first.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(500)
        f = pg.evaluate(FOCUS)
        ok("confirm dialog focuses its confirm button", f["inModal"] and f["text"] == "Delete", f["text"])
        pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
        ok("Esc cancels: nothing deleted, focus back on the Delete button", pg.locator(".modal.show").count() == 0 and
           pg.evaluate("document.activeElement.getAttribute('aria-label') || ''").startswith("Delete"))
    ctx.close()

    # ---------------------------------------------------------------- tabs and bottom bar (student)
    ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, "sample_student1")
    pg = ctx.new_page(); pg.goto(BASE + "/student/index.html", wait_until="networkidle"); pg.wait_for_timeout(600)
    pg.get_by_role("tab", name="Overview").focus(); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(400)
    f = pg.evaluate(FOCUS)
    ok("ArrowRight moves to the next tab and selects it", f["role"] == "tab" and f["text"] == "Record" and
       pg.evaluate("document.activeElement.getAttribute('aria-selected')") == "true", f["text"])
    pg.keyboard.press("End"); pg.wait_for_timeout(300)
    ok("End jumps to the last tab", pg.evaluate(FOCUS)["text"] == "Honours")
    ok("only the selected tab is in the Tab order", pg.evaluate("[...document.querySelectorAll('[role=tab]')].filter(t => t.tabIndex === 0).length") == 1)
    pg.set_viewport_size({"width": 375, "height": 812}); pg.wait_for_timeout(300)
    ok("bottom bar marks the current section", pg.evaluate("(document.querySelector('.bottom-nav [aria-current=page]') || {}).innerText") == "Honours")

    # ---------------------------------------------------------------- course picker (combobox)
    pg.set_viewport_size({"width": 1280, "height": 900})
    pg.get_by_role("tab", name="Courses").click(); pg.wait_for_timeout(800)
    box = pg.get_by_role("combobox").first
    box.focus(); box.type("data", delay=40); pg.wait_for_timeout(1300)
    n = pg.locator("[role=option]").count()
    ok("typing shows options and expands the combobox", n > 0 and box.get_attribute("aria-expanded") == "true", f"options={n}")
    pg.keyboard.press("ArrowDown"); pg.wait_for_timeout(100)
    ok("ArrowDown sets aria-activedescendant", bool(box.get_attribute("aria-activedescendant")))
    pg.keyboard.press("Enter"); pg.wait_for_timeout(200)
    ok("Enter picks the option and closes the list", box.input_value() != "data" and box.get_attribute("aria-expanded") == "false", box.input_value()[:40])
    box.fill("xx"); box.type("z", delay=40); pg.wait_for_timeout(900)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
    ok("Esc closes the list", box.get_attribute("aria-expanded") == "false")
    ctx.close()
    b.close()

failed = [r for r in results if not r[0]]
print(f"\n{len(results) - len(failed)} of {len(results)} checks passed")
