"""Phase 5: drive real save flows through the UI on the TEST server (database copy) and confirm each via the API.
    DLE_BASE=http://127.0.0.1:5055 tools/venv/Scripts/python.exe tools/click_tests.py"""
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.argv = [sys.argv[0], "tools/_unused"]
from audit_capture import BASE, PW, login  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

assert "5055" in BASE, "test server on the database copy only"
SHOTS = ROOT / "tools" / "click"; SHOTS.mkdir(exist_ok=True)
TAG = "P5-" + time.strftime("%H%M%S")
results, writes, problems = [], [], []


def ok(name, cond, info=""):
    results.append((bool(cond), name))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)


def page_for(ctx):
    pg = ctx.new_page()
    pg.on("console", lambda m: problems.append(f"console {m.text[:150]}") if m.type == "error" else None)
    pg.on("pageerror", lambda e: problems.append(f"pageerror {e}"))
    pg.on("response", lambda r: writes.append((r.request.method, r.url.replace(BASE, ""), r.status)) if r.request.method != "GET" else None)
    return pg


def api(pg, url):
    return pg.evaluate("async (u) => (await fetch(u)).json()", url)


def toast(pg, text, timeout=8000):
    try:
        pg.locator(".toast", has_text=re.compile(text, re.I)).first.wait_for(timeout=timeout)
        return True
    except Exception:
        return False


def flow(name):
    def deco(fn):
        def run(*a):
            try:
                fn(*a)
            except Exception as e:  # report and carry on with the next flow
                ok(f"{name}: completed without error", False, str(e).splitlines()[0][:200])
                try:
                    a[-1].screenshot(path=str(SHOTS / f"fail_{name.replace(' ', '_')}.png"), full_page=True)
                except Exception:
                    pass
        run.__name__ = fn.__name__
        return run
    return deco


@flow("admin course add/edit/delete")
def admin_courses(pg):
    pg.goto(BASE + "/admin/courses.html", wait_until="networkidle")
    pg.get_by_role("button", name=re.compile("^Add course")).click()
    m = pg.locator(".modal.show"); m.wait_for()
    m.get_by_label("Department").select_option(index=1 if m.get_by_label("Department").locator("option").count() > 1 else 0)
    m.get_by_label("Course code").fill(TAG)
    m.get_by_label("Title").fill("Phase 5 test course")
    m.get_by_label("Credits").fill("3")
    m.locator("button[type=submit]").click()
    ok("course created (toast)", toast(pg, "added|created|saved"))
    found = [c for c in api(pg, "/api/courses")["items"] if c["code"] == TAG]
    ok("course exists in the API", len(found) == 1)
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name=re.compile(f"Edit.*{TAG}|Edit.*Phase 5")).first.click()
    m = pg.locator(".modal.show"); m.wait_for()
    m.get_by_label("Title").fill("Phase 5 test course (edited)")
    m.locator("button[type=submit]").click()
    ok("course edited (toast)", toast(pg, "saved|updated"))
    ok("edit visible in the API", any(c["title"].endswith("(edited)") for c in api(pg, "/api/courses")["items"] if c["code"] == TAG))
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name=re.compile(f"Delete.*({TAG}|Phase 5)")).first.click()
    pg.locator(".modal.show").get_by_role("button", name=re.compile("^Delete")).click()
    ok("course deleted (toast)", toast(pg, "deleted|removed"))
    ok("course gone from the API", not [c for c in api(pg, "/api/courses")["items"] if c["code"] == TAG])


@flow("faculty profile and teaching needs")
def faculty_home(pg):
    pg.goto(BASE + "/faculty/index.html#profile", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.get_by_role("tab", name="Profile").click(); pg.wait_for_timeout(600)
    pg.get_by_role("button", name="Save profile").click()
    ok("profile saved (toast)", toast(pg, "saved"))
    pg.get_by_role("tab", name="Teaching needs").click(); pg.wait_for_timeout(1000)
    pg.evaluate("""async () => { const d = await DLE.api('/api/faculty/me/needs');   // leftovers of earlier runs (copy only)
      for (const n of d.data.items) if ((n.note || '').startsWith('P5-')) await DLE.api('/api/faculty/me/needs/' + n.id, { method: 'DELETE' }); }""")
    pg.reload(wait_until="networkidle"); pg.get_by_role("tab", name="Teaching needs").click(); pg.wait_for_timeout(1000)
    before = len(api(pg, "/api/faculty/me/needs")["items"])
    topic = pg.get_by_label("Topic", exact=True)
    pg.wait_for_function("(s) => document.querySelector(s) && document.querySelector(s).options.length > 1", arg="select[name=topic_id], #" + (topic.get_attribute("id") or "x"), timeout=8000)
    topic.select_option(index=1)
    pg.get_by_label("Note").fill(TAG)
    pg.get_by_role("button", name="Flag topic").click()
    ok("teaching need added (toast)", toast(pg, "flagged|topic added"))
    items = api(pg, "/api/faculty/me/needs")["items"]
    ok("need exists in the API", len(items) == before + 1)
    pg.wait_for_timeout(500)
    row = pg.locator("tr", has_text=TAG)
    row.get_by_role("button", name=re.compile("Remove")).click()
    pg.locator(".modal.show").wait_for(timeout=5000)
    if True:
        pg.locator(".modal.show").get_by_role("button", name=re.compile("^Remove")).click()
    ok("need removed (toast)", toast(pg, "removed"))
    ok("need gone from the API", len(api(pg, "/api/faculty/me/needs")["items"]) == before)


@flow("faculty record and delete a topic score")
def competency(pg):
    pg.goto(BASE + "/faculty/competency.html", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.get_by_role("tab", name="Record scores").click(); pg.wait_for_timeout(1200)
    tgt = pg.get_by_label("Topic or course outcome")
    pg.wait_for_function("() => [...document.querySelectorAll('select[name=target] option')].some(o => o.value.startsWith('t:'))", timeout=8000)
    tgt.select_option(value=pg.locator("select[name=target] option[value^='t:']").first.get_attribute("value"))
    pg.get_by_label("Assessment").fill(TAG)
    pg.get_by_label("Score", exact=True).fill("7"); pg.get_by_label("Out of", exact=True).fill("10")
    pg.get_by_role("button", name="Save score").click()
    ok("score saved (toast)", toast(pg, "saved"))
    sid = pg.locator("select[name=student_id]").input_value()
    ev = [e for e in api(pg, f"/api/students/{sid}/competency").get("evidence", []) if e.get("assessment_name") == TAG] \
        if "evidence" in api(pg, f"/api/students/{sid}/competency") else None
    pg.get_by_role("tab", name="Student detail").click(); pg.wait_for_timeout(1500)
    if pg.locator("select[name=student_id], #detail-student").count():
        pass
    pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    btn = pg.get_by_role("button", name=re.compile(f"Delete.*{TAG}"))
    if not btn.count():
        btn = pg.locator("tr", has_text=TAG).get_by_role("button", name=re.compile("Delete|Remove"))
    ok("new score visible in Student detail", btn.count() >= 1, f"api evidence={ev}")
    btn.first.click()
    pg.locator(".modal.show").wait_for(timeout=5000)
    pg.locator(".modal.show").get_by_role("button", name=re.compile("^(Delete|Remove)")).click()
    ok("score deleted (toast)", toast(pg, "deleted|removed"))
    pg.wait_for_timeout(800)
    ok("score gone from the page", pg.locator("tr", has_text=TAG).count() == 0)


@flow("faculty prerequisite add/remove")
def prerequisites(pg):
    pg.goto(BASE + "/faculty/prerequisites.html", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.evaluate("""async () => { const d = await DLE.api('/api/prerequisites');   // leftovers of earlier runs (copy only)
      for (const e of d.data.items) if ((e.note || '').startsWith('P5-')) await DLE.api('/api/prerequisites/' + e.id, { method: 'DELETE' }); }""")
    before = api(pg, "/api/prerequisites")
    before_n = len(before.get("items", before.get("edges", [])))
    form = pg.locator("form", has=pg.get_by_role("button", name="Add prerequisite"))
    selects = form.locator("select")
    if selects.count():
        selects.first.select_option(index=1 if selects.first.locator("option").count() > 1 else 0)
    combo = form.get_by_role("combobox").last
    combo.click(); combo.type("data struct", delay=40)
    pg.locator("[role=option]").first.wait_for(timeout=8000); pg.locator("[role=option]").first.dispatch_event("mousedown")
    form.get_by_label("Source of this information").fill(TAG)
    pg.get_by_role("button", name="Add prerequisite").click()
    added = toast(pg, "added")
    after = api(pg, "/api/prerequisites"); after_items = after.get("items", after.get("edges", []))
    ok("prerequisite added (toast + API)", added and len(after_items) == before_n + 1,
       pg.locator("form [aria-live]").last.inner_text()[:150] if not added else "")
    if added:
        old = {e["id"] for e in before.get("items", [])}
        e = [x for x in after_items if x["id"] not in old][0]
        pg.get_by_role("button", name=f"Remove {e['src_label']} before {e['dst_label']}").click()
        pg.locator(".modal.show").wait_for(timeout=5000)
        if True:
            pg.locator(".modal.show").get_by_role("button", name=re.compile("^Remove")).click()
        ok("prerequisite removed", toast(pg, "removed") and len((lambda d: d.get("items", d.get("edges", [])))(api(pg, "/api/prerequisites"))) == before_n)


@flow("faculty draft syllabus create/edit/delete")
def syllabus_draft(pg):
    pg.goto(BASE + "/faculty/syllabi.html", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.get_by_label("Version label").fill(TAG)
    pg.get_by_role("button", name="Create empty draft").click()
    pg.wait_for_url(re.compile(r"syllabus\.html\?id=\d+"), timeout=10000); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
    vid = int(re.search(r"id=(\d+)", pg.url).group(1))
    ok("empty draft created, editor opened", pg.get_by_role("button", name="Save draft").count() == 1, f"version {vid}")
    pg.get_by_role("button", name="+ Add topic").click()
    pg.get_by_label("Topic", exact=True).last.fill("Phase 5 test topic")
    pg.get_by_label("Unit title").last.fill("Unit A")
    pg.get_by_role("button", name="Save draft").click()
    ok("draft saved (toast)", toast(pg, "saved"))
    item = api(pg, f"/api/syllabus/{vid}")["item"]
    ok("topic stored in the API", any(t["text"] == "Phase 5 test topic" for t in item["topics"]), item["status"])
    pg.get_by_role("button", name="Delete draft").click()
    pg.locator(".modal.show").get_by_role("button", name="Delete draft").click()
    pg.wait_for_url(re.compile(r"syllabi\.html"), timeout=10000)
    ok("draft deleted (back on the list, API 404)", pg.evaluate(f"async () => (await fetch('/api/syllabus/{vid}')).status") == 404)


@flow("faculty recommendations, feedback and learning path")
def faculty_recs(pg):
    pg.goto(BASE + "/faculty/recommendations.html", wait_until="networkidle"); pg.wait_for_timeout(1500)
    pg.get_by_role("button", name=re.compile("(Refresh|Generate) recommendations")).click()
    ok("recommendations run (toast)", toast(pg, "updated|generated|recommendations", 60000))
    pg.wait_for_timeout(800)
    fb = pg.locator("details.feedback-box").first
    if not fb.count():
        ok("a recommendation to give feedback on", False, "no recommendation cards"); return
    fb.locator("summary").click()
    fb.locator("select").first.select_option("accept")
    fb.get_by_role("button", name=re.compile("feedback")).click()
    ok("feedback saved (toast)", toast(pg, "Feedback saved"))
    pg.get_by_role("tab", name="Learning path").click(); pg.wait_for_timeout(1200)
    pg.get_by_role("button", name=re.compile("(Re)?[Bb]uild( learning)? path")).click()
    ok("learning path built (toast)", toast(pg, "path built", 30000))


@flow("student run recommendations, rate explanation, build path")
def student(pg):
    pg.goto(BASE + "/student/index.html#courses", wait_until="networkidle"); pg.wait_for_timeout(1500)
    pg.get_by_role("tab", name="Courses").click(); pg.wait_for_timeout(1200)
    pg.get_by_role("button", name=re.compile("(Refresh|Generate) recommendations")).click()
    ok("student recommendations run (toast)", toast(pg, "updated", 60000))
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Why this course?").first.click()
    rate = pg.get_by_role("button", name=re.compile("(Save|Update) rating")).first
    rate.wait_for(timeout=15000)
    if True:
        sel = pg.locator("select[id^=rate-]").first
        if not sel.is_visible():
            pg.locator("details", has=sel).first.locator("summary").first.click()
        sel.select_option("4")
        rate.click()
        ok("explanation rating saved (toast)", toast(pg, "rating was saved"))
    pg.get_by_role("tab", name="Path").click(); pg.wait_for_timeout(1200)
    pg.get_by_role("button", name=re.compile("(Re)?[Bb]uild( learning)? path")).click()
    ok("student path built (toast)", toast(pg, "path built", 30000))


@flow("admin matching thresholds save")
def admin_ai(pg):
    pg.goto(BASE + "/admin/ai.html", wait_until="networkidle"); pg.wait_for_timeout(1000)
    before = api(pg, "/api/config/thresholds")
    pg.locator("#th-note").fill(TAG)
    pg.locator("#th-note").locator("xpath=ancestor::div[contains(@class,'row')][1]").get_by_role("button").first.click()
    ok("threshold set saved (toast)", toast(pg, "thresholds are active"))
    after = api(pg, "/api/config/thresholds")
    ok("new threshold set in the API", len(after.get("items", [])) == len(before.get("items", [])) + 1)


@flow("change password and sign out")
def password(pg):
    pg.goto(BASE + "/student/index.html", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.locator(".app-user .dropdown-toggle").click()
    pg.get_by_role("button", name="Change password").or_(pg.get_by_role("menuitem", name="Change password")).first.click()
    m = pg.locator(".modal.show"); m.wait_for()
    m.get_by_label("Current password").fill("wrong-password-x")
    pws = m.locator("input[type=password]")
    new = PW + "-p5"
    for i in range(1, pws.count()):
        pws.nth(i).fill(new)
    m.locator("button[type=submit]").click(); pg.wait_for_timeout(800)
    ok("wrong current password is refused with a message", m.is_visible() and len(m.inner_text()) > 0 and
       any(w[1] == "/api/auth/change-password" and w[2] >= 400 for w in writes))
    m.get_by_label("Current password").fill(PW)
    m.locator("button[type=submit]").click()
    ok("password changed (toast)", toast(pg, "changed|updated"))
    pg.wait_for_timeout(1500)
    back = pg.evaluate("""async ([o, n]) => (await DLE.api('/api/auth/change-password', { method: 'POST',
      body: { current_password: o, new_password: n } })).status""", [new, PW])
    ok("password changed back for later runs (API)", back == 200, str(back))
    pg.locator(".app-user .dropdown-toggle").click()
    pg.get_by_role("button", name=re.compile("Sign out")).or_(pg.get_by_role("menuitem", name=re.compile("Sign out"))).first.click()
    pg.wait_for_url(re.compile(r"login\.html"), timeout=10000)
    ok("signed out to the sign-in page", "/login.html" in pg.url)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    plan = [("sample_admin", [admin_courses, admin_ai]),
            ("sample_faculty1", [faculty_home, competency, prerequisites, syllabus_draft, faculty_recs]),
            ("sample_student1", [student, password])]
    only = __import__("os").environ.get("ONLY")
    if only:
        plan = [(u, [f for f in fs if f.__name__ in only.split(",")]) for u, fs in plan]
    for user, flows in plan:
        if not flows:
            continue
        ctx = b.new_context(viewport={"width": 1280, "height": 900}); login(ctx, user)
        for f in flows:
            pg = page_for(ctx); f(pg); pg.close()
        ctx.close()
    b.close()

bad_writes = [w for w in writes if w[2] >= 500]
print("\nwrite requests:", len(writes), "| server errors (5xx):", bad_writes or "none")
print("console/page errors:", problems or "none")
failed = [r for r in results if not r[0]]
print(f"{len(results) - len(failed)} of {len(results)} checks passed")
