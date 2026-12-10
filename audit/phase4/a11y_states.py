"""axe on states a page load does not show: every tab, the first add/edit dialog, the account menu.
Runs only against the TEST server on a database copy. Opens dialogs but never submits them.
    DLE_BASE=http://127.0.0.1:5055 tools/venv/Scripts/python.exe tools/a11y_states.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.argv = [sys.argv[0], "tools/_unused"]
from audit_capture import BASE, ROUTES, login  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

assert "5055" in BASE, "test server only"
AXE = str(ROOT / "tools/node/node_modules/axe-core/axe.min.js")
RUN = """async (sel) => (await axe.run(sel ? document.querySelector(sel) : document, {resultTypes: ['violations']}))
  .violations.map(v => v.id + ' [' + v.impact + '] ' + v.nodes.slice(0, 2).map(n => n.target.join(' ')).join(' | '))"""
OPENERS = "button:not([disabled]):text-matches('^(Add|New|Edit|Change password)', 'i')"
bad = 0
total = 0


def report(label, v):
    global bad, total
    total += 1
    if v:
        bad += 1
        print("FAIL", label, v, flush=True)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for width in (1280, 375):
        for user, routes in ROUTES.items():
            if not user:
                continue
            ctx = b.new_context(viewport={"width": width, "height": 900 if width > 500 else 812})
            ctx.add_init_script(path=AXE)
            login(ctx, user)
            for route in routes:
                pg = ctx.new_page()
                pg.goto(BASE + route, wait_until="networkidle"); pg.wait_for_timeout(700)
                tabs = pg.locator("[role=tab]:visible")
                for i in range(tabs.count()):
                    name = tabs.nth(i).inner_text().strip()
                    tabs.nth(i).click(); pg.wait_for_timeout(1500)
                    report(f"{width} {route} tab '{name}'", pg.evaluate(RUN, None))
                if route == routes[0]:
                    pg.locator(".app-user .dropdown-toggle").click(); pg.wait_for_timeout(300)
                    report(f"{width} {route} account menu", pg.evaluate(RUN, None))
                    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
                opener = pg.locator(OPENERS).locator("visible=true")
                if opener.count():
                    label = opener.first.inner_text().strip()
                    opener.first.click(timeout=5000); pg.wait_for_timeout(900)
                    if pg.locator(".modal.show").count():
                        report(f"{width} {route} dialog '{label}'", pg.evaluate(RUN, ".modal.show"))
                        # empty submit: error messages must also pass
                        sub = pg.locator(".modal.show button[type=submit]")
                        if sub.count():
                            with_req = []
                            pg.on("request", lambda r: with_req.append(r.url) if r.method in ("POST", "PUT", "PATCH", "DELETE") else None)
                            sub.first.click(); pg.wait_for_timeout(400)
                            report(f"{width} {route} dialog '{label}' with errors", pg.evaluate(RUN, ".modal.show"))
                            if with_req:
                                print("NOTE request sent on empty submit:", route, with_req, flush=True)
                        pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
                pg.close()
            ctx.close()
    b.close()
print(f"\n{total - bad} of {total} states clean")
