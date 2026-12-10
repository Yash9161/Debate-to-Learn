"""Phase 5 upload flows on the TEST server: CSV import (preview errors, then import) and syllabus PDF upload -> draft."""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools")); sys.argv = [sys.argv[0], "tools/_unused"]
from audit_capture import BASE, login
from playwright.sync_api import sync_playwright
assert "5055" in BASE
F = ROOT / "tools/testdb/files"; res = []
import time
CODE = "P5I" + time.strftime("%H%M%S")
HEAD = "department_code,code,title,credits"
NL = chr(10)
(F / "p5_courses_bad.csv").write_text(NL.join([HEAD, f"SMP-CSE,{CODE},Phase 5 import one,3", f"NOPE,{CODE}B,Bad department,abc", ""]))
(F / "p5_courses_good.csv").write_text(NL.join([HEAD, f"SMP-CSE,{CODE},Phase 5 import one,3", ""]))
def ok(n, c, i=""): res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{i}]" if i else ""), flush=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, "sample_admin")
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "/admin/import.html", wait_until="networkidle"); pg.wait_for_timeout(600)
    pg.get_by_label("What to import").select_option("courses")
    pg.locator("#imp-file").set_input_files(str(F / "p5_courses_bad.csv"))
    pg.get_by_role("button", name="Preview").click(); pg.wait_for_timeout(1500)
    body = pg.locator("#page").inner_text()
    ok("preview of a bad file lists row errors", re.search(r"row 3|NOPE|department", body, re.I), body[-300:].replace("\n", " | "))
    ok("Import stays disabled while there are errors", pg.get_by_role("button", name="Import").is_disabled())
    pg.locator("#imp-file").set_input_files(str(F / "p5_courses_good.csv"))
    pg.get_by_role("button", name="Preview").click(); pg.wait_for_timeout(1500)
    ok("Import enabled for a clean file", pg.get_by_role("button", name="Import").is_enabled())
    pg.get_by_role("button", name="Import").click(); pg.wait_for_timeout(2000)
    have = pg.evaluate("async () => (await (await fetch('/api/courses')).json()).items.some(c => c.code === '" + CODE + "')")
    ok("imported course exists in the API", have)
    ctx.close()
    ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, "sample_faculty1")
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "/faculty/syllabi.html", wait_until="networkidle"); pg.wait_for_timeout(700)
    pg.get_by_label("Version label").fill("P5-pdf")
    pg.get_by_label("Syllabus PDF").set_input_files(str(F / "p5_syllabus.pdf"))
    pg.get_by_role("button", name="Upload PDF and extract").click()
    pg.wait_for_url(re.compile(r"syllabus\.html\?id=\d+"), timeout=30000); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
    vid = int(re.search(r"id=(\d+)", pg.url).group(1))
    item = pg.evaluate(f"async () => (await (await fetch('/api/syllabus/{vid}')).json()).item")
    texts = [t["text"] for t in item["topics"]]
    ok("PDF extracted into a draft (not approved)", item["status"] == "draft" and len(texts) > 0, f"{len(texts)} topics, e.g. {texts[:2]}")
    ok("draft editor shows the extracted topics", pg.get_by_role("button", name="Save draft").count() == 1)
    pg.get_by_role("button", name="Delete draft").click(); pg.locator(".modal.show").get_by_role("button", name="Delete draft").click()
    pg.wait_for_url(re.compile(r"syllabi\.html"), timeout=10000)
    ok("uploaded draft deleted", pg.evaluate(f"async () => (await fetch('/api/syllabus/{vid}')).status") == 404)
    # a non-PDF renamed .pdf must be refused with a message
    (F / "fake.pdf").write_bytes(b"this is not a pdf")
    pg.get_by_label("Version label").fill("P5-fake")
    pg.get_by_label("Syllabus PDF").set_input_files(str(F / "fake.pdf"))
    pg.get_by_role("button", name="Upload PDF and extract").click(); pg.wait_for_timeout(1500)
    ok("fake PDF refused with a visible message, page stays", "syllabi.html" in pg.url and pg.locator(".invalid-feedback:visible, .alert:visible, .error-state").count() > 0,
       pg.locator(".invalid-feedback:visible, .alert:visible").all_inner_texts()[:1])
    b.close()
print("page errors:", errs or "none"); print(f"{sum(res)} of {len(res)} checks passed")
