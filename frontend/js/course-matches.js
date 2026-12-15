// Course matching, shared by faculty "My courses" and the admin Courses page (its "Course matching" tab).
// Describe a course (description, picture), then add the online courses (NPTEL / MIT) that fit it in one place:
// Auto match and press Keep, pick one from the list, or enter a new one by hand. Kept courses are saved at once and
// listed at the top with Remove. The server enforces access on every call.
//   DLE.renderCourseMatching(container, role)   – used by the admin Courses page
//   <body data-role="faculty" data-course-matching> – faculty My courses page (draws itself)
(function () {
  DLE.renderCourseMatching = async function (page, role) {
    const { el, icon } = DLE;
    const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");

    async function loadCourses() {
      if (role === "faculty") {
        const me = await DLE.api("/api/faculty/me");
        if (!me.ok) return { error: me.data.error };
        return { items: [...new Map(me.data.item.courses.map((c) => [c.course_id, `${c.course_code} – ${c.course_title}`])).entries()] };
      }
      const r = await DLE.api("/api/courses");
      if (!r.ok) return { error: r.data.error };
      return { items: r.data.items.map((c) => [c.id, `${c.code} – ${c.title}`]) };
    }

    page.replaceChildren(DLE.skeleton(3));
    const list = await loadCourses();
    if (list.error) { page.replaceChildren(DLE.errorState(list.error, () => location.reload())); return; }

    const addBtn = role === "faculty" ? el("button", { class: "btn btn-outline-primary", type: "button" }, icon("plus"), "Add course") : null;
    if (addBtn) addBtn.addEventListener("click", openAddCourse);
    if (!list.items.length) {
      page.replaceChildren(DLE.emptyState(role === "faculty" ? "You are not assigned to any course yet" : "No courses yet",
        role === "faculty" ? "Add a course you teach, or ask an administrator to assign one." : "Add courses on the Courses page first.", addBtn));
      return;
    }

    const sel = el("select", { class: "form-select", id: "course-select" }, list.items.map(([id, l]) => el("option", { value: id }, l)));
    const wanted = new URLSearchParams(location.search).get("course");
    if (wanted && list.items.some(([id]) => String(id) === wanted)) sel.value = wanted;
    const body = el("div", { "aria-live": "polite" });
    page.replaceChildren(
      el("div", { class: "row g-2 mb-3 align-items-end" },
        el("div", { class: "col-md-6" }, DLE.field({ label: "Course", input: sel, cls: "mb-0" })),
        addBtn ? el("div", { class: "col-md-auto" }, addBtn) : null),
      body);
    sel.addEventListener("change", () => { history.replaceState(null, "", `?course=${sel.value}${location.hash}`); load(); });

    // ---------------------------------------------------------------- one course
    async function load() {
      body.replaceChildren(DLE.skeleton(4));
      const r = await DLE.api(`/api/courses/${sel.value}/profile`);
      if (!r.ok) { body.replaceChildren(DLE.errorState(r.data.error, load)); return; }
      render(r.data.item);
    }

    function render(c) {
      body.replaceChildren(
        el("div", { class: "row g-3" },
          el("div", { class: "col-xl-4" }, aboutCard(c)),
          el("div", { class: "col-xl-8" }, matchCard(c)),
          el("div", { class: "col-12" }, fitCard(c))));
    }

    function aboutCard(c) {
      const msg = el("div", { "aria-live": "assertive" });
      const desc = el("textarea", { class: "form-control", name: "description", rows: 5, maxlength: 4000 }, c.description || "");
      desc.value = c.description || "";
      const save = el("button", { class: "btn btn-sm btn-primary", type: "submit" }, "Save description");
      const form = el("form", { novalidate: true }, DLE.field({ label: "Description", input: desc, optional: true,
        hint: "What the course covers. Auto match compares it with external course descriptions." }), msg, save);
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(msg, null);
        const r = await DLE.busy(save, () => DLE.api(`/api/courses/${c.id}/profile`, { method: "PATCH", body: { description: desc.value } }));
        if (!r.ok) { DLE.showApiError(form, r, msg); return; }
        DLE.toast("Description saved.");
      });

      // picture
      const picMsg = el("div", { "aria-live": "assertive" });
      const preview = c.has_image
        ? el("img", { src: `/api/courses/${c.id}/image?t=${Date.now()}`, alt: `Picture for ${c.title}`, class: "img-fluid rounded mb-2 cm-picture" })
        : el("p", { class: "small text-secondary mb-2" }, "No picture yet.");
      const file = el("input", { class: "form-control form-control-sm", type: "file", name: "file", accept: ".png,.jpg,.jpeg,.webp", required: true });
      const up = el("button", { class: "btn btn-sm btn-outline-primary", type: "submit" }, icon("upload"), c.has_image ? "Replace picture" : "Upload picture");
      const del = c.has_image ? el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, icon("trash-2"), "Remove picture") : null;
      const picForm = el("form", { novalidate: true }, DLE.field({ label: "Course picture", input: file, optional: true, cls: "mb-2",
        hint: "PNG, JPG or WebP, up to 5 MB. Used only when the image model is installed." }), picMsg,
        el("div", { class: "d-flex flex-wrap gap-2" }, up, del));
      picForm.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(picMsg, null);
        if (!DLE.validateForm(picForm)) return;
        const fd = new FormData(); fd.append("file", file.files[0]);
        await DLE.busy(up, async () => {
          const tok = (await DLE.me()).csrf_token;
          let res, data;
          try {
            res = await fetch(`/api/courses/${c.id}/image`, { method: "POST", body: fd, credentials: "same-origin",
              headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
            data = await res.json();
          } catch (err) { DLE.setAlert(picMsg, "danger", "Upload failed: the server did not respond."); return; }
          if (!res.ok) { DLE.showApiError(picForm, { data }, picMsg); return; }
          DLE.toast("Picture saved."); render(data.item);
        }, "Uploading…");
      });
      if (del) del.addEventListener("click", async () => {
        if (!(await DLE.confirmDialog({ title: "Remove the course picture?", danger: true, confirmLabel: "Remove",
          message: "The picture is deleted. Auto match will then compare text and the syllabus only." }))) return;
        const r = await DLE.busy(del, () => DLE.api(`/api/courses/${c.id}/image`, { method: "DELETE" }));
        if (!r.ok) { DLE.setAlert(picMsg, "danger", r.data.error); return; }
        DLE.toast("Picture removed."); render(r.data.item);
      });

      const syl = c.syllabus
        ? el("p", { class: "small mb-0" }, icon("circle-check"), ` Approved syllabus ${c.syllabus.label}: ${DLE.plural(c.syllabus.topics, "topic")}.`)
        : el("p", { class: "small mb-0 text-warning" }, icon("triangle-alert"), " No approved syllabus. Auto match will use the title and description only. ",
          role === "faculty" ? el("a", { href: "/faculty/syllabi.html" }, "Add or approve a syllabus") : null);
      return el("section", { class: "card h-100", "aria-labelledby": "about-h" }, el("div", { class: "card-body" },
        el("h2", { class: "h5", id: "about-h" }, "About this course"), syl, el("hr"), form, el("hr"), preview, picForm));
    }

    function matchCard(c) {
      let items = c.matches;
      const keptBox = el("div", { "aria-live": "polite" });
      const suggestBox = el("div", { "aria-live": "polite" });
      const draw = (next) => { items = next; drawKept(); drawSuggested(); };

      async function decide(m, status, btn) {
        const r = await DLE.busy(btn, () => DLE.api(`/api/course-matches/${m.id}`, { method: "PATCH", body: { status } }));
        if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
        DLE.toast(status === "kept" ? `Added to ${c.code}: ${m.external_title}.` : `Removed from ${c.code}: ${m.external_title}.`);
        draw(items.map((x) => (x.id === m.id ? r.data.item : x)));
      }
      function titleCell(m) {
        const cell = el("td", {}, m.url ? el("a", { href: m.url, target: "_blank", rel: "noopener" }, m.external_title) : m.external_title,
          el("div", { class: "small text-secondary" }, [m.provider, m.external_id, m.institute].filter(Boolean).join(" · ")));
        if (m.evidence && m.evidence.weeks && m.evidence.weeks.length) {
          cell.append(el("details", { class: "small mt-1" }, el("summary", {}, "Why it matches"),
            el("ul", { class: "mb-0" }, m.evidence.weeks.map((w) =>
              el("li", {}, `"${w.topic}" ↔ week ${w.week_no ?? "?"}: ${w.week} (${pct(w.cosine)})`)))));
        }
        return cell;
      }
      function table(caption, head, rows) {
        const t = el("table", { class: "table table-sm align-middle table-stack" }, el("caption", { class: "visually-hidden" }, caption),
          el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, rows));
        DLE.labelCells(t);
        return DLE.scrollRegion(t, caption);
      }

      function drawKept() {
        const kept = items.filter((m) => m.status === "kept");
        if (!kept.length) {
          keptBox.replaceChildren(el("p", { class: "text-secondary mb-0" }, "None yet. Use Auto match below and press Keep, or add one yourself."));
          return;
        }
        keptBox.replaceChildren(table("Online courses added to this subject", ["Online course", "How it was added", "Checked", ""], kept.map((m) => {
          const remove = el("button", { class: "btn btn-sm btn-outline-danger", type: "button", "aria-label": `Remove ${m.external_title}` },
            icon("trash-2"), "Remove");
          remove.addEventListener("click", () => decide(m, "removed", remove));
          let check = null;
          if (role === "admin" && !m.is_verified) {
            check = el("button", { class: "btn btn-sm btn-outline-success", type: "button", "aria-label": `Mark ${m.external_title} as checked` },
              icon("check"), "Mark checked");
            check.addEventListener("click", async () => {
              const r = await DLE.busy(check, () => DLE.api(`/api/nptel/courses/${m.nptel_course_id}/verification`, { method: "POST", body: { verified: true } }));
              if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
              DLE.toast("Marked as checked by a person today.");
              draw(items.map((x) => (x.nptel_course_id === m.nptel_course_id ? { ...x, is_verified: 1 } : x)));
            });
          }
          return el("tr", {}, titleCell(m),
            el("td", { class: "small" }, m.source === "manual" ? "Added by hand" : `Auto match, ${pct(m.score)} similar`),
            el("td", {}, m.is_verified ? el("span", { class: "badge text-bg-success" }, "Checked")
              : el("span", { class: "badge text-bg-secondary", title: "Details came from the course website or were typed in; no one has checked them yet." }, "Not checked")),
            el("td", {}, el("div", { class: "d-flex flex-wrap gap-1" }, check, remove)));
        })));
      }

      function drawSuggested() {
        const sug = items.filter((m) => m.status === "suggested");
        const removed = items.filter((m) => m.status === "removed");
        const parts = [];
        if (!sug.length) parts.push(el("p", { class: "text-secondary mb-0" }, items.length ? "No suggestions waiting. Press Auto match to look again."
          : "Press Auto match to get suggestions."));
        else parts.push(table("Suggestions from Auto match", ["Suggested online course", "Similarity", "Keep it?"], sug.map((m) => {
          const keep = el("button", { class: "btn btn-sm btn-success", type: "button", "aria-label": `Keep ${m.external_title}` }, icon("check"), "Keep");
          const remove = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", "aria-label": `Remove ${m.external_title}` }, "Remove");
          keep.addEventListener("click", () => decide(m, "kept", keep));
          remove.addEventListener("click", () => decide(m, "removed", remove));
          return el("tr", {}, titleCell(m),
            el("td", {}, el("strong", {}, pct(m.score)),
              el("div", { class: "small text-secondary text-nowrap" }, `outline ${pct(m.outline_score)} · text ${pct(m.text_score)}`)),
            el("td", {}, el("div", { class: "d-flex flex-wrap gap-1" }, keep, remove)));
        })));
        if (removed.length) {
          parts.push(el("details", { class: "small mt-2" }, el("summary", {}, `Removed (${removed.length})`),
            el("ul", { class: "list-unstyled mb-0 mt-1" }, removed.map((m) => {
              const back = el("button", { class: "btn btn-sm btn-link p-0 ms-2", type: "button" }, "Keep after all");
              back.addEventListener("click", () => decide(m, "kept", back));
              return el("li", { class: "py-1" }, m.external_title, ` (${m.external_id || m.provider})`, back);
            }))));
        }
        suggestBox.replaceChildren(...parts);
      }

      // ---- Auto match
      const notes = el("div", { "aria-live": "polite" });
      const run = el("button", { class: "btn btn-primary", type: "button" }, icon("sparkles"), "Auto match");
      run.addEventListener("click", async () => {
        notes.replaceChildren();
        const r = await DLE.busy(run, () => DLE.api(`/api/courses/${c.id}/auto-match`, { method: "POST", body: {} }), "Matching…");
        if (!r.ok) { notes.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
        const d = r.data;
        notes.replaceChildren(DLE.alertBox("info", `Compared ${d.compared} online courses and suggested ${d.suggested}. Press Keep on the ones that fit.` +
          (d.notes.length ? " " + d.notes.join(" ") : "")));
        draw(d.matches);
      });

      // ---- pick from the list
      const picker = DLE.coursePicker({ label: "Find an online course already in the list", hint: "Type at least 2 letters of the title, NPTEL ID or institute." });
      const add = el("button", { class: "btn btn-sm btn-primary mt-2", type: "button" }, icon("plus"), "Add to this subject");
      const addMsg = el("div", { "aria-live": "assertive" });
      add.addEventListener("click", async () => {
        DLE.setAlert(addMsg, null);
        const chosen = picker.value();
        if (!chosen) { DLE.setAlert(addMsg, "danger", "Choose a course from the list first."); return; }
        const r = await DLE.busy(add, () => DLE.api(`/api/courses/${c.id}/matches`, { method: "POST", body: { nptel_course_id: chosen.id } }));
        if (!r.ok) { DLE.setAlert(addMsg, "danger", r.data.error); return; }
        picker.clear(); DLE.toast(`Added to ${c.code}: ${chosen.title}.`); draw(r.data.items);
      });

      // ---- enter by hand
      const f = {
        title: el("input", { class: "form-control", name: "title", required: true, maxlength: 300 }),
        external_id: el("input", { class: "form-control", name: "external_id", maxlength: 60, placeholder: "e.g. noc25-cs01" }),
        institute: el("input", { class: "form-control", name: "institute", maxlength: 200 }),
        duration_weeks: el("input", { class: "form-control", name: "duration_weeks", type: "number", min: 1, max: 52 }),
        url: el("input", { class: "form-control", name: "url", type: "url", maxlength: 500, placeholder: "https://nptel.ac.in/courses/…" }),
        description: el("textarea", { class: "form-control", name: "description", rows: 3, maxlength: 4000 }),
      };
      const manMsg = el("div", { "aria-live": "assertive" });
      const manSave = el("button", { class: "btn btn-primary", type: "submit" }, icon("plus"), "Save and add to this subject");
      const manForm = el("form", { novalidate: true },
        el("p", { class: "small text-secondary" }, "For a course that is not in the list yet. Copy the details from the course's own website; it is saved as entered by hand and not checked yet."),
        el("div", { class: "row g-2" },
          el("div", { class: "col-md-8" }, DLE.field({ label: "Title", input: f.title })),
          el("div", { class: "col-md-4" }, DLE.field({ label: "NPTEL course ID", input: f.external_id, optional: true })),
          el("div", { class: "col-md-8" }, DLE.field({ label: "Institute", input: f.institute, optional: true })),
          el("div", { class: "col-md-4" }, DLE.field({ label: "Weeks", input: f.duration_weeks, optional: true })),
          el("div", { class: "col-12" }, DLE.field({ label: "Official web address", input: f.url, optional: true })),
          el("div", { class: "col-12" }, DLE.field({ label: "What it covers", input: f.description, optional: true }))),
        manMsg, manSave);
      manForm.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(manMsg, null);
        if (!DLE.validateForm(manForm)) return;
        const body = {};
        for (const [k, i] of Object.entries(f)) if (i.value.trim()) body[k] = k === "duration_weeks" ? Number(i.value) : i.value.trim();
        const r = await DLE.busy(manSave, () => DLE.api(`/api/courses/${c.id}/matches`, { method: "POST", body: { new_course: body } }));
        if (!r.ok) { DLE.showApiError(manForm, r, manMsg); return; }
        manForm.reset(); DLE.toast(`Saved and added to ${c.code}: ${body.title}.`); draw(r.data.items);
      });

      const ways = DLE.tabs([
        { id: "auto", label: "Auto match", render: (p) => p.append(el("p", { class: "small text-secondary mt-2" },
          "Compares this subject's syllabus topics with each online course's weekly outline and description. The percentage is how similar they look, not proof that they are the same. Press Keep and it is saved straight away."),
          el("div", { class: "mb-2" }, run), notes, suggestBox) },
        { id: "pick", label: "Pick from the list", render: (p) => p.append(el("div", { class: "mt-2" }, picker.node, addMsg, add)) },
        { id: "manual", label: "Enter by hand", render: (p) => p.append(el("div", { class: "mt-2" }, manForm)) },
      ], { label: "Ways to add an online course" });

      draw(items);
      return el("section", { class: "card h-100", "aria-labelledby": "match-h" }, el("div", { class: "card-body" },
        el("h2", { class: "h5", id: "match-h" }, `Online courses for ${c.code}`),
        el("h3", { class: "h6 mt-3" }, "Added to this subject"),
        el("p", { class: "small text-secondary" }, "Recommendations for students choose from these. Remove any that do not fit."),
        keptBox,
        el("h3", { class: "h6 mt-4" }, "Add more"),
        ways.node));
    }

    // ---------------------------------------------------------------- students x matched courses (six features)
    function fitCard(c) {
      const box = el("div", { "aria-live": "polite" });
      const msg = el("div", { "aria-live": "assertive" });
      const run = el("button", { class: "btn btn-outline-primary", type: "button" }, icon("rotate-cw"), "Compute features");
      const load = async () => {
        box.replaceChildren(DLE.skeleton(3));
        const r = await DLE.api(`/api/v2/courses/${c.id}/features`);
        if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, load)); return; }
        drawFit(box, r.data);
      };
      run.addEventListener("click", async () => {
        DLE.setAlert(msg, null);
        const r = await DLE.busy(run, () => DLE.api(`/api/v2/courses/${c.id}/features`, { method: "POST", body: {} }), "Computing…");
        if (!r.ok) { DLE.setAlert(msg, "danger", r.data.error); return; }
        DLE.toast(`Features computed for ${DLE.plural(r.data.students, "student")} and ${DLE.plural(r.data.candidates, "matched course")}.`);
        load();
      });
      load();
      return el("section", { class: "card", "aria-labelledby": "fit-h" }, el("div", { class: "card-body" },
        el("div", { class: "d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2" },
          el("h2", { class: "h5 mb-0", id: "fit-h" }, "Students and their best-fitting course"), run),
        el("p", { class: "small text-secondary" }, "For each enrolled student and each matched course (not removed): six reasons from 0 to 100 (topic match, gap coverage, prerequisite readiness, intro-video match, score-trend urgency, faculty priority). A dash means the data for that reason does not exist yet; it is left out, not guessed. The fit score is a weighted average of the reasons that exist, not a probability."),
        msg, box));
    }

    const SHORT = { topic_match: "Topic", gap_coverage: "Gaps", prereq_readiness: "Prereq.", video_match: "Video",
      trend_urgency: "Trend", faculty_priority: "Faculty" };

    function drawFit(box, d) {
      if (!d.students.length) { box.replaceChildren(DLE.emptyState("Not computed yet", "Keep at least one matched course, then press Compute features.", null, "chart-column")); return; }
      const head = el("tr", {}, el("th", { scope: "col" }, "Student"), el("th", { scope: "col" }, "Best course"),
        el("th", { scope: "col", class: "text-end" }, "Fit"), ...d.features.map((k) => el("th", { scope: "col", class: "text-end small", title: d.labels[k] },
          el("span", { "aria-hidden": "true" }, SHORT[k]), el("span", { class: "visually-hidden" }, d.labels[k]))),
        el("th", { scope: "col", class: "text-end" }, "Data"));
      const rows = d.students.map((s) => {
        const o = s.options[0];
        return el("tr", {}, el("td", {}, el("div", {}, s.full_name), el("div", { class: "small text-secondary" }, s.roll_no)),
          el("td", {}, el("div", {}, o.external_title), el("div", { class: "small text-secondary" }, `${o.provider} · ${o.external_id}`),
            s.options.length > 1 ? el("div", { class: "small text-secondary" }, `${s.options.length - 1} more option${s.options.length > 2 ? "s" : ""}`) : null),
          el("td", { class: "text-end" }, el("strong", {}, pct(o.score))),
          ...d.features.map((k) => el("td", { class: "text-end" }, pct(o.features[k]))),
          el("td", { class: "text-end small text-secondary" }, pct(o.completeness)));
      });
      const t = el("table", { class: "table table-sm align-middle" }, el("caption", { class: "visually-hidden" }, "Best-fitting matched course per student"),
        el("thead", {}, head), el("tbody", {}, rows));
      box.replaceChildren(el("p", { class: "small text-secondary mb-1" }, `Computed ${DLE.when(d.computed_at)}.`),
        DLE.scrollRegion(t, "Students and their best-fitting course"));
    }

    // ---------------------------------------------------------------- faculty adds a course
    async function openAddCourse() {
      const m = DLE.modal("Add a course you teach");
      const periods = await DLE.api("/api/periods");
      const msg = el("div", { "aria-live": "assertive" });
      const code = el("input", { class: "form-control", name: "code", required: true, maxlength: 20 });
      const title = el("input", { class: "form-control", name: "title", required: true, maxlength: 200 });
      const credits = el("input", { class: "form-control", name: "credits", type: "number", min: 0, max: 30, step: "0.5", value: 3, required: true });
      const period = el("select", { class: "form-select", name: "period_id", required: true },
        (periods.ok ? periods.data.items : []).map((p) => el("option", { value: p.id }, p.label || p.code)));
      const desc = el("textarea", { class: "form-control", name: "description", rows: 4, maxlength: 4000 });
      const save = el("button", { class: "btn btn-primary", type: "submit" }, "Add course");
      const form = el("form", { novalidate: true },
        DLE.field({ label: "Course code", input: code }), DLE.field({ label: "Title", input: title }),
        DLE.field({ label: "Credits", input: credits }), DLE.field({ label: "Academic period", input: period }),
        DLE.field({ label: "Description", input: desc, optional: true }), msg);
      m.body.append(form);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
      save.setAttribute("form", form.id = DLE.nextId("add-course"));
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(msg, null);
        if (!DLE.validateForm(form)) return;
        const r = await DLE.busy(save, () => DLE.api("/api/faculty/me/courses", { method: "POST", body: {
          code: code.value, title: title.value, credits: Number(credits.value), period_id: Number(period.value), description: desc.value } }));
        if (!r.ok) { DLE.showApiError(form, r, msg); return; }
        m.hide(); DLE.toast("Course added.");
        location.href = `?course=${r.data.id}`;
      });
      if (!periods.ok || !periods.data.items.length) DLE.setAlert(msg, "warning", "No academic period exists yet; ask an administrator to add one.");
      m.show();
    }

    load();
  };

  if (document.body.hasAttribute("data-course-matching")) {
    const role = document.body.dataset.role;
    DLE.initShell(role).then(() => DLE.renderCourseMatching(document.getElementById("page"), role));
  }
})();
