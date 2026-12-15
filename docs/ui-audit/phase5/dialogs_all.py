"""Open every distinct add/edit dialog on every page (test server only); empty submit must show errors and send nothing."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); sys.argv = [sys.argv[0], "tools/_unused"]
from audit_capture import BASE, ROUTES, login
from playwright.sync_api import sync_playwright
assert "5055" in BASE
OPEN = re.compile(r"^(Add|New|Edit|Change password)", re.I)
n = bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for user, routes in ROUTES.items():
        if not user: continue
        ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, user)
        for route in routes:
            pg = ctx.new_page(); sent = []
            pg.on("request", lambda r: sent.append(r.method + " " + r.url) if r.method != "GET" else None)
            pg.goto(BASE + route, wait_until="networkidle"); pg.wait_for_timeout(900)
            seen = set()
            btns = pg.get_by_role("button", name=OPEN)
            for i in range(btns.count()):
                bt = btns.nth(i)
                if not bt.is_visible() or not bt.is_enabled(): continue
                label = re.sub(r"\s+", " ", bt.inner_text().strip()); kind = label.split(" ")[0] + ("" if label.startswith("Edit") else label)
                if kind in seen: continue
                seen.add(kind); sent.clear()
                bt.click(); pg.wait_for_timeout(700)
                m = pg.locator(".modal.show")
                if not m.count(): continue          # opens inline, not a dialog
                n += 1
                named = m.evaluate("m => !!document.getElementById(m.getAttribute('aria-labelledby'))?.textContent.trim()")
                sub = m.locator("button[type=submit]")
                errs = None
                if sub.count() and not label.startswith("Edit"):
                    sub.first.click(); pg.wait_for_timeout(400)
                    errs = m.locator("[aria-invalid=true]").count()
                fine = named and not sent and (errs is None or errs > 0)
                bad += not fine
                print(("ok  " if fine else "BAD ") + f"{route:30} '{label[:40]}' named={named} invalid_on_empty={errs} sent={sent}", flush=True)
                pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
            pg.close()
        ctx.close()
    b.close()
print(f"\n{n - bad} of {n} dialogs fine")
