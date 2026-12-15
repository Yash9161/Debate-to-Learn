// Admin "Recommendations": three tabs.
//   Single student  – type a USN; the name, branch and faculty fill in; run and publish per subject.
//   Class           – pick year, semester and branch, tick students, run, then publish per row or all ticked.
//   By subject      – the per-subject list with change requests, decline and history (v2-run.js).
// Every number comes from the server; the server checks access on every call.
(function () {
  const STATUS = {
    proposed: ["Proposed (student cannot see it yet)", "text-bg-secondary"], published: ["Published, waiting for the student", "text-bg-primary"],
    accepted: ["Accepted by the student", "text-bg-success"], change_requested: ["Student asked for another course", "text-bg-warning"],
  };
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");

  DLE.initShell("admin").then(() => {
    const { el, icon } = DLE;
    const page = document.getElementById("page");

    page.append(el("section", { class: "card mb-3", "aria-labelledby": "how-h" }, el("div", { class: "card-body" },
      el("h2", { class: "h6", id: "how-h" }, "How it works, in short"),
      el("ol", { class: "small mb-2 ps-3" },
        el("li", {}, el("strong", {}, "Run recommendation: "), "for each student and subject, the app compares the student's weak topics with the online courses kept for that subject (on Courses → Course matching) and picks the best fit. Nothing is shown to the student yet."),
        el("li", {}, el("strong", {}, "Publish: "), "the student now sees the course on their page and in their notifications, and can accept it or ask for a different one."),
        el("li", {}, el("strong", {}, "Run again: "), "works everything out again from the latest marks and kept courses. A course the student already accepted is never changed, and a course they turned down is not suggested again. Nothing is learned or trained; the same data always gives the same answer.")),
      el("p", { class: "small text-secondary mb-0" }, "The fit score is a weighted score from six reasons, not a probability."))));

    // links to a subject's list or its change requests (?course=…, #req-h) open the By subject tab
    function initialTab() {
      const h = (location.hash || "").slice(1);
      if (["single", "class", "subject"].includes(h)) return h;
      return h === "req-h" || new URLSearchParams(location.search).has("course") ? "subject" : "single";
    }
    const tabsApi = DLE.tabs([
      { id: "single", label: "Single student", render: renderSingle },
      { id: "class", label: "Class", render: renderClass },
      { id: "subject", label: "By subject", render: (panel) => {
        panel.append(el("p", { class: "small text-secondary" }, "Every recommendation of one subject, with students' change requests."));
        const box = el("div"); panel.append(box); DLE.renderSubjectRuns(box, "admin");
      } },
    ], { label: "Ways to recommend", initial: initialTab(),
      onChange: (id) => { if (!(id === "subject" && location.hash === "#req-h")) history.replaceState(null, "", location.pathname + location.search + "#" + id); } });
    page.append(tabsApi.node);

    // ---------------------------------------------------------------- shared bits
    function statusBadge(rec) {
      if (!rec) return el("span", { class: "text-secondary" }, "Not run yet");
      const [l, c] = STATUS[rec.status] || [rec.status, "text-bg-secondary"];
      return el("span", { class: `badge ${c} text-wrap text-start` }, l);
    }
    function courseCell(rec) {
      if (!rec) return el("span", { class: "text-secondary" }, "—");
      return el("div", {}, rec.url ? el("a", { href: rec.url, target: "_blank", rel: "noopener noreferrer" }, rec.external_title) : rec.external_title,
        el("div", { class: "small text-secondary" }, `${rec.provider} ${rec.external_id} · fit ${pct(rec.score)}`));
    }
    async function openWhy(rec) {
      const m = DLE.modal(`Why ${rec.external_title} for ${rec.student_name}`, { size: "modal-lg" });
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
      const box = el("div", {}, DLE.skeleton(3));
      m.body.append(box);
      m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
      m.show();
      const r = await DLE.api(`/api/v2/recommendations/${rec.id}/why`);
      if (!r.ok) { box.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
      DLE.renderWhy(box, r.data, { chart: false });
    }
    async function publish(ids, btn, after) {
      const ok = await DLE.confirmDialog({ title: ids.length > 1 ? `Publish ${ids.length} recommendations?` : "Publish this recommendation?",
        message: "Each student will see the course and a notification, and can accept it or ask for another course.", confirmLabel: "Publish" });
      if (!ok) return;
      const r = await DLE.busy(btn, () => DLE.api("/api/v2/cohort/publish", { method: "POST", body: { ids } }));
      if (!r.ok) { DLE.toast(r.data.error, "danger"); after(); return; }
      DLE.toast(`${DLE.plural(r.data.published, "recommendation", "recommendations")} published.`);
      after();
    }
    function runSummary(d) {
      return `${d.proposed} proposed` + (d.locked ? `, ${d.locked} already accepted (left alone)` : "") +
        (d.no_option ? `, ${d.no_option} with no kept online course to suggest` : "") + ` across ${DLE.plural(d.subjects, "subject")}.` +
        (d.not_taking ? ` ${DLE.plural(d.not_taking, "ticked student does", "ticked students do")} not take this subject.` : "") +
        (d.skipped && d.skipped.length ? " Not run: " + d.skipped.map((x) => `${x.code} (${x.reason})`).join("; ") : "");
    }

    // ---------------------------------------------------------------- single student
    function renderSingle(panel) {
      const usn = el("input", { class: "form-control text-uppercase", name: "usn", maxlength: 40, autocomplete: "off", required: true,
        placeholder: "e.g. 1DL23CS001" });
      const find = el("button", { class: "btn btn-primary", type: "submit" }, icon("search"), "Find");
      const name = el("input", { class: "form-control", readonly: true, tabindex: "-1", "aria-readonly": "true" });
      const branch = el("input", { class: "form-control", readonly: true, tabindex: "-1", "aria-readonly": "true" });
      const faculty = el("input", { class: "form-control", readonly: true, tabindex: "-1", "aria-readonly": "true" });
      const msg = el("div", { "aria-live": "assertive" });
      const body = el("div", { "aria-live": "polite" });
      const form = el("form", { novalidate: true, role: "search", "aria-label": "Find a student by USN", class: "row g-2 align-items-end mb-3" },
        el("div", { class: "col-sm-6 col-lg-3" }, DLE.field({ label: "USN", input: usn, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-auto" }, find),
        el("div", { class: "col-sm-6 col-lg-3" }, DLE.field({ label: "Student name (fills in)", input: name, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-2" }, DLE.field({ label: "Branch and semester", input: branch, cls: "mb-0" })),
        el("div", { class: "col-lg" }, DLE.field({ label: "Faculty (fills in)", input: faculty, cls: "mb-0" })));
      panel.append(form, msg, body);
      let current = null, timer = null;

      async function lookup() {
        DLE.setAlert(msg, null);
        const v = usn.value.trim();
        if (!v) { DLE.setAlert(msg, "danger", "Type the student's USN."); return; }
        const r = await DLE.busy(find, () => DLE.api(`/api/v2/students/lookup?usn=${encodeURIComponent(v)}`), "Finding…");
        if (!r.ok) {
          current = null; name.value = branch.value = faculty.value = ""; body.replaceChildren();
          DLE.setAlert(msg, r.status === 404 ? "warning" : "danger", r.data.error); return;
        }
        current = r.data;
        const s = r.data.student;
        name.value = s.full_name; usn.value = s.roll_no;
        branch.value = [s.branch, s.semester ? `semester ${s.semester}` : null].filter(Boolean).join(" · ");
        faculty.value = r.data.faculty.join(", ") || "No faculty assigned";
        draw();
      }
      form.addEventListener("submit", (e) => { e.preventDefault(); lookup(); });
      usn.addEventListener("input", () => { clearTimeout(timer); if (usn.value.trim().length >= 6) timer = setTimeout(lookup, 600); });

      function draw() {
        const s = current.student;
        if (!current.subjects.length) { body.replaceChildren(DLE.emptyState("No subjects", `${s.full_name} is not enrolled in any subject yet.`)); return; }
        const runAll = el("button", { class: "btn btn-primary", type: "button" }, icon("sparkles"), "Run recommendation for all subjects");
        const proposed = current.subjects.filter((x) => x.recommendation && x.recommendation.status === "proposed").map((x) => x.recommendation.id);
        const pubAll = el("button", { class: "btn btn-outline-primary", type: "button", disabled: proposed.length ? null : true },
          icon("upload"), proposed.length ? `Publish all proposed (${proposed.length})` : "Publish all proposed");
        runAll.addEventListener("click", async () => {
          const r = await DLE.busy(runAll, () => DLE.api("/api/v2/cohort/run", { method: "POST", body: { student_ids: [s.id] } }), "Running…");
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          DLE.toast(runSummary(r.data)); lookup();
        });
        pubAll.addEventListener("click", () => publish(proposed, pubAll, lookup));
        const rows = current.subjects.map((sub) => {
          const rec = sub.recommendation;
          const run = el("button", { class: "btn btn-sm btn-outline-primary", type: "button", disabled: rec && rec.status === "accepted" ? true : null },
            icon("sparkles"), rec ? "Run again" : "Run");
          run.addEventListener("click", async () => {
            const r = await DLE.busy(run, () => DLE.api("/api/v2/cohort/run", { method: "POST", body: { student_ids: [s.id], course_id: sub.course_id } }));
            if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
            DLE.toast(runSummary(r.data), r.data.proposed ? "success" : "warning"); lookup();
          });
          const pub = rec && rec.status === "proposed" ? el("button", { class: "btn btn-sm btn-primary", type: "button" }, icon("upload"), "Publish") : null;
          if (pub) pub.addEventListener("click", () => publish([rec.id], pub, lookup));
          const why = rec ? el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Why") : null;
          if (why) why.addEventListener("click", () => openWhy(rec));
          return el("tr", {},
            el("td", {}, el("strong", {}, sub.code), el("div", { class: "small text-secondary" }, sub.title)),
            el("td", {}, sub.faculty_names || el("span", { class: "text-secondary" }, "None assigned")),
            el("td", {}, courseCell(rec)),
            el("td", {}, statusBadge(rec)),
            el("td", {}, el("div", { class: "d-flex flex-wrap gap-1" }, run, pub, why)));
        });
        const t = el("table", { class: "table table-sm align-middle table-stack" },
          el("caption", { class: "visually-hidden" }, `Subjects and recommended courses for ${s.full_name}`),
          el("thead", {}, el("tr", {}, ...["Subject", "Faculty", "Recommended course", "Status", "Actions"].map((h) => el("th", { scope: "col" }, h)))),
          el("tbody", {}, rows));
        DLE.labelCells(t);
        body.replaceChildren(el("div", { class: "d-flex flex-wrap gap-2 mb-2" }, runAll, pubAll), DLE.scrollRegion(t, "Subjects"));
      }
    }

    // ---------------------------------------------------------------- a class
    async function renderClass(panel) {
      panel.append(DLE.skeleton(2));
      const o = await DLE.api("/api/v2/cohort/options");
      if (!o.ok) { panel.replaceChildren(DLE.errorState(o.data.error, () => renderClass(panel.replaceChildren() || panel))); return; }
      if (!o.data.students) { panel.replaceChildren(DLE.emptyState("No students yet", "Add students on the Students page first.")); return; }
      const year = el("select", { class: "form-select", name: "year" }, el("option", { value: "" }, "Any year"),
        o.data.years.map((y) => el("option", { value: y }, `Year ${y}`)));
      const sem = el("select", { class: "form-select", name: "semester" });
      const branch = el("select", { class: "form-select", name: "branch" }, el("option", { value: "" }, "Every branch"),
        o.data.branches.map((b) => el("option", { value: b.id }, `${b.code} – ${b.name}`)));
      const subject = el("select", { class: "form-select", name: "course_id" }, el("option", { value: "" }, "Every subject they take"));
      function fillSem() {
        const y = Number(year.value);
        const list = o.data.semesters.filter((s) => !y || Math.ceil(s / 2) === y);
        sem.replaceChildren(el("option", { value: "" }, "Any semester"), ...list.map((s) => el("option", { value: s }, `Semester ${s}`)));
      }
      fillSem();
      const filters = el("form", { class: "row g-2 align-items-end mb-3", "aria-label": "Choose a class" },
        el("div", { class: "col-sm-6 col-lg-2" }, DLE.field({ label: "Year", input: year, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-2" }, DLE.field({ label: "Semester", input: sem, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-4" }, DLE.field({ label: "Branch", input: branch, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-4" }, DLE.field({ label: "Subject", input: subject, cls: "mb-0" })));
      const listBox = el("div", { "aria-live": "polite" });
      const runBtn = el("button", { class: "btn btn-primary", type: "button", disabled: true }, icon("sparkles"), "Run recommendation");
      const msg = el("div", { "aria-live": "assertive" });
      const resultsTitle = el("h2", { class: "h6 mt-4", id: "class-results-h", tabindex: "-1" }, "Results");
      const resultsBox = el("div", { "aria-live": "polite" });
      panel.replaceChildren(filters, listBox, el("div", { class: "d-flex flex-wrap gap-2 align-items-center my-2" }, runBtn), msg,
        el("section", { "aria-labelledby": "class-results-h" }, resultsTitle, resultsBox));
      resultsBox.append(el("p", { class: "small text-secondary mb-0" }, "Tick students above and press Run recommendation. The results appear here."));

      let students = [], lastIds = [];
      year.addEventListener("change", () => { fillSem(); loadStudents(); });
      for (const s of [sem, branch]) s.addEventListener("change", loadStudents);
      subject.addEventListener("change", () => { if (lastIds.length) loadResults(); });
      filters.addEventListener("submit", (e) => { e.preventDefault(); loadStudents(); });

      const picked = () => [...listBox.querySelectorAll("input[name=stu]:checked")].map((c) => Number(c.value));
      function updateRun() {
        const n = picked().length;
        runBtn.disabled = !n;
        runBtn.lastChild.textContent = n ? `Run recommendation (${n} ticked)` : "Run recommendation";
        const all = listBox.querySelector("input[name=stu-all]");
        if (all) { all.checked = n > 0 && n === students.length; all.indeterminate = n > 0 && n < students.length; }
      }

      async function loadStudents() {
        listBox.replaceChildren(DLE.skeleton(3));
        const p = new URLSearchParams();
        if (year.value) p.set("year", year.value);
        if (sem.value) p.set("semester", sem.value);
        if (branch.value) p.set("branch", branch.value);
        const r = await DLE.api(`/api/v2/cohort/students?${p}`);
        if (!r.ok) { listBox.replaceChildren(DLE.errorState(r.data.error, loadStudents)); return; }
        students = r.data.items;
        const subs = new Map();
        students.forEach((s) => s.subjects.forEach((x) => subs.set(x.course_id, `${x.code} – ${x.title}`)));
        const keep = subject.value;
        subject.replaceChildren(el("option", { value: "" }, "Every subject they take"),
          ...[...subs.entries()].sort((a, b) => a[1].localeCompare(b[1])).map(([id, l]) => el("option", { value: id }, l)));
        if (subs.has(Number(keep))) subject.value = keep;
        if (!students.length) { listBox.replaceChildren(DLE.emptyState("No students in this class", "Change the year, semester or branch.")); updateRun(); return; }
        const all = el("input", { class: "form-check-input", type: "checkbox", name: "stu-all", "aria-label": "Select all students" });
        all.addEventListener("change", () => { listBox.querySelectorAll("input[name=stu]").forEach((c) => { c.checked = all.checked; }); updateRun(); });
        const rows = students.map((s) => {
          const cb = el("input", { class: "form-check-input", type: "checkbox", name: "stu", value: s.id, "aria-label": `Select ${s.full_name}` });
          cb.addEventListener("change", updateRun);
          return el("tr", {}, el("td", {}, cb), el("td", {}, s.full_name), el("td", {}, s.roll_no),
            el("td", {}, s.semester ? `Year ${s.year} · sem ${s.semester}` : "—"), el("td", {}, s.branch),
            el("td", {}, String(s.subjects.length)));
        });
        const t = el("table", { class: "table table-sm align-middle table-stack" },
          el("caption", { class: "visually-hidden" }, "Students in the chosen class"),
          el("thead", {}, el("tr", {}, el("th", { scope: "col" }, el("label", { class: "d-flex gap-1 align-items-center" }, all, el("span", { class: "small" }, "All"))),
            ...["Student name", "USN", "Year and semester", "Branch", "Subjects"].map((h) => el("th", { scope: "col" }, h)))),
          el("tbody", {}, rows));
        DLE.labelCells(t);
        listBox.replaceChildren(el("p", { class: "small text-secondary mb-1" }, `${DLE.plural(students.length, "student")} in this class.`),
          DLE.scrollRegion(t, "Students"));
        updateRun();
      }

      runBtn.addEventListener("click", async () => {
        DLE.setAlert(msg, null);
        const ids = picked();
        if (!ids.length) return;
        const body = { student_ids: ids };
        if (subject.value) body.course_id = Number(subject.value);
        const r = await DLE.busy(runBtn, () => DLE.api("/api/v2/cohort/run", { method: "POST", body }), "Running…");
        if (!r.ok) { DLE.setAlert(msg, "danger", r.data.error); return; }
        lastIds = ids;
        DLE.setAlert(msg, r.data.no_option ? "warning" : "success", runSummary(r.data));
        drawResults(r.data.items);
        resultsTitle.focus();
      });

      async function loadResults() {
        resultsBox.replaceChildren(DLE.skeleton(3));
        const p = new URLSearchParams({ student_ids: lastIds.join(",") });
        if (subject.value) p.set("course_id", subject.value);
        const r = await DLE.api(`/api/v2/cohort/results?${p}`);
        if (!r.ok) { resultsBox.replaceChildren(DLE.errorState(r.data.error, loadResults)); return; }
        drawResults(r.data.items);
      }

      function drawResults(items) {
        if (!items.length) { resultsBox.replaceChildren(DLE.emptyState("No results", "The ticked students take no subject to recommend for.")); return; }
        const pubSel = el("button", { class: "btn btn-primary", type: "button", disabled: true }, icon("upload"), "Publish selected");
        const all = el("input", { class: "form-check-input", type: "checkbox", "aria-label": "Select every proposed recommendation" });
        const boxes = [];
        const sync = () => {
          const n = boxes.filter((b) => b.checked).length;
          pubSel.disabled = !n; pubSel.lastChild.textContent = n ? `Publish selected (${n})` : "Publish selected";
          all.checked = n > 0 && n === boxes.length; all.indeterminate = n > 0 && n < boxes.length;
        };
        all.addEventListener("change", () => { boxes.forEach((b) => { b.checked = all.checked; }); sync(); });
        const rows = items.map((it) => {
          const rec = it.recommendation;
          let cb = null, pub = null, why = null;
          if (rec && rec.status === "proposed") {
            cb = el("input", { class: "form-check-input", type: "checkbox", value: rec.id, "aria-label": `Select ${it.student.full_name}, ${it.subject.code}` });
            cb.addEventListener("change", sync); boxes.push(cb);
            pub = el("button", { class: "btn btn-sm btn-primary", type: "button" }, icon("upload"), "Publish");
            pub.addEventListener("click", () => publish([rec.id], pub, loadResults));
          }
          if (rec) { why = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Why"); why.addEventListener("click", () => openWhy(rec)); }
          return el("tr", {}, el("td", {}, cb), el("td", {}, it.student.full_name), el("td", {}, it.student.roll_no),
            el("td", {}, el("span", { title: it.subject.title }, it.subject.code)), el("td", {}, courseCell(rec)), el("td", {}, statusBadge(rec)),
            el("td", {}, el("div", { class: "d-flex flex-wrap gap-1" }, pub, why)));
        });
        pubSel.addEventListener("click", () => publish(boxes.filter((b) => b.checked).map((b) => Number(b.value)), pubSel, loadResults));
        all.disabled = !boxes.length;
        const t = el("table", { class: "table table-sm align-middle table-stack" },
          el("caption", { class: "visually-hidden" }, "Recommended course per student"),
          el("thead", {}, el("tr", {}, el("th", { scope: "col" }, el("label", { class: "d-flex gap-1 align-items-center" }, all, el("span", { class: "small" }, "All"))),
            ...["Student name", "USN", "Subject", "Recommended course", "Status", "Publish"].map((h) => el("th", { scope: "col" }, h)))),
          el("tbody", {}, rows));
        DLE.labelCells(t);
        resultsBox.replaceChildren(el("div", { class: "d-flex flex-wrap gap-2 mb-2" }, pubSel), DLE.scrollRegion(t, "Results"));
      }

      loadStudents();
    }
  });
})();
