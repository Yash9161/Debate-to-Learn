// Faculty "Run & publish" and admin "Recommendations (v2)": run recommendations for a subject, see each student's
// proposed course with its two alternatives, confidence and the gaps it closes, then publish or decline them.
// The Requests card lists students who asked for a change; admins can also change an accepted (locked) course.
// The page's <body data-role="faculty|admin"> decides where the subject list comes from; the server enforces access.
(function () {
  const role = document.body.dataset.role;
  const STATUS = {
    proposed: ["Proposed", "text-bg-secondary"], published: ["Published", "text-bg-primary"],
    accepted: ["Accepted", "text-bg-success"], change_requested: ["Change requested", "text-bg-warning"],
    declined: ["Declined", "text-bg-danger"], superseded: ["Older round", "text-bg-dark"],
  };
  const EVENT = { admin_changed: "Changed by an administrator", change_requested: "Student asked for a change", superseded: "Replaced by a newer round" };
  DLE.initShell(role).then(async () => {
    const { el, icon } = DLE;
    const page = document.getElementById("page");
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
    if (!list.items.length) {
      page.replaceChildren(DLE.emptyState(role === "faculty" ? "You are not assigned to any subject yet" : "No subjects yet",
        role === "faculty" ? "Add a course on My courses, or ask an administrator to assign one." : "Add courses on the Courses page first."));
      return;
    }

    // ---------------------------------------------------------------- filters
    const course = el("select", { class: "form-select", name: "course_id", id: "v2-course" },
      list.items.map(([id, l]) => el("option", { value: id }, l)));
    const wanted = new URLSearchParams(location.search).get("course");
    if (wanted && list.items.some(([id]) => String(id) === wanted)) course.value = wanted;
    const student = el("input", { class: "form-control", name: "student", type: "search", maxlength: 100, autocomplete: "off" });
    const usn = el("input", { class: "form-control", name: "usn", type: "search", maxlength: 100, autocomplete: "off" });
    const faculty = el("input", { class: "form-control", name: "faculty", type: "search", maxlength: 100, autocomplete: "off" });
    const status = el("select", { class: "form-select", name: "status" }, el("option", { value: "" }, "Current (all but older rounds)"),
      Object.entries(STATUS).map(([k, [l]]) => el("option", { value: k }, l)));
    const filters = el("form", { class: "row g-2 align-items-end mb-3", role: "search", "aria-label": "Filter recommendations" },
      el("div", { class: "col-md-6 col-xl-4" }, DLE.field({ label: "Subject", input: course, cls: "mb-0" })),
      el("div", { class: "col-sm-6 col-xl-2" }, DLE.field({ label: "Student name", input: student, cls: "mb-0" })),
      el("div", { class: "col-sm-6 col-xl-2" }, DLE.field({ label: "USN", input: usn, cls: "mb-0" })),
      role === "admin" ? el("div", { class: "col-sm-6 col-xl-2" }, DLE.field({ label: "Faculty name", input: faculty, cls: "mb-0" })) : null,
      el("div", { class: "col-sm-6 col-xl-2" }, DLE.field({ label: "Status", input: status, cls: "mb-0" })));
    filters.addEventListener("submit", (e) => { e.preventDefault(); load(); });
    let timer = null;
    for (const i of [student, usn, faculty]) i.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 300); });
    status.addEventListener("change", load);
    course.addEventListener("change", () => { history.replaceState(null, "", `?course=${course.value}`); load(); });

    // ---------------------------------------------------------------- actions
    const msg = el("div", { "aria-live": "assertive" });
    const runBtn = el("button", { class: "btn btn-primary", type: "button" }, icon("sparkles"), "Run recommendations");
    const pubSel = el("button", { class: "btn btn-outline-primary", type: "button", disabled: true }, icon("upload"), "Publish selected");
    const pubAll = el("button", { class: "btn btn-outline-primary", type: "button" }, icon("badge-check"), "Publish all proposed");
    const summary = el("p", { class: "small text-secondary mb-2", "aria-live": "polite" });
    const rankBox = el("div", { class: "small mb-3", "aria-live": "polite" });
    const box = el("div");
    const reqBox = el("div");
    const reqTitle = el("h2", { class: "h6", id: "req-h" }, "Requests");
    const requests = el("section", { class: "card mb-3", "aria-labelledby": "req-h" }, el("div", { class: "card-body" }, reqTitle,
      el("p", { class: "small text-secondary" }, "Students who asked for a different course, with their reason. Rerun for the student leaves out every course they turned down; then publish again."),
      reqBox));
    page.replaceChildren(filters,
      el("div", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("p", { class: "small text-secondary" },
          "Run proposes, for every student of the subject, the best matched course and two alternatives from the six features. ",
          "Running again keeps decisions: accepted students are left alone, and a course the student asked to change away from or that you declined is not proposed again. ",
          "Confidence says how complete the data is and how clearly the best course beats the next one; it is not a probability."),
        rankBox,
        el("div", { class: "d-flex flex-wrap gap-2" }, runBtn, pubSel, pubAll), msg)),
      requests, summary, box);

    runBtn.addEventListener("click", async () => {
      DLE.setAlert(msg, null);
      const r = await DLE.busy(runBtn, () => DLE.api(`/api/v2/courses/${course.value}/run`, { method: "POST", body: {} }), "Running…");
      if (!r.ok) { DLE.setAlert(msg, "danger", r.data.error); return; }
      const d = r.data;
      DLE.toast(`${d.proposed} proposed` + (d.superseded ? `, ${d.superseded} older proposals replaced` : "") +
        (d.locked ? `, ${d.locked} accepted left alone` : "") + (d.no_option ? `, ${d.no_option} with no course left to propose` : "") + ".");
      load();
    });
    async function publish(body, btn, count) {
      const ok = await DLE.confirmDialog({ title: "Publish recommendations?",
        message: `${DLE.plural(count, "student", "students")} will see the recommended course and can accept it or ask for a change.`,
        confirmLabel: "Publish" });
      if (!ok) return;
      DLE.setAlert(msg, null);
      const r = await DLE.busy(btn, () => DLE.api(`/api/v2/courses/${course.value}/publish`, { method: "POST", body }));
      if (!r.ok) { DLE.setAlert(msg, "danger", r.data.error); load(); return; }
      DLE.toast(`${DLE.plural(r.data.published, "recommendation", "recommendations")} published.`);
      load();
    }
    pubSel.addEventListener("click", () => {
      const ids = [...box.querySelectorAll("input[name=pick]:checked")].map((c) => Number(c.value));
      if (ids.length) publish({ ids }, pubSel, ids.length);
    });
    pubAll.addEventListener("click", () => {
      const n = Number(pubAll.dataset.count || 0);
      if (!n) { DLE.setAlert(msg, "info", "There are no proposed recommendations to publish. Run recommendations first."); return; }
      publish({ all: true }, pubAll, n);
    });

    function openDecline(rec) {
      const m = DLE.modal(`Decline for ${rec.student_name}`);
      const reason = el("textarea", { class: "form-control", name: "reason", rows: 3, maxlength: 1000 });
      const err = el("div", { "aria-live": "assertive" });
      const save = el("button", { class: "btn btn-danger", type: "submit" }, "Decline");
      const form = el("form", { novalidate: true, id: DLE.nextId("decline") },
        el("p", {}, `${rec.external_title} will not be proposed to this student again for ${rec.course_code}.`),
        DLE.field({ label: "Reason", input: reason, optional: true, hint: "Kept with the recommendation's history." }), err);
      save.setAttribute("form", form.id);
      m.body.append(form);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(err, null);
        const r = await DLE.busy(save, () => DLE.api(`/api/v2/recommendations/${rec.id}/decline`, { method: "POST", body: { reason: reason.value } }));
        if (!r.ok) { DLE.showApiError(form, r, err); return; }
        m.hide(); DLE.toast("Recommendation declined."); load();
      });
      m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
      m.show();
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

    // ranking method: fixed weights until enough real decisions; admins train or switch off the learned ranker
    async function loadRanker() {
      const r = await DLE.api("/api/v2/ranker");
      if (!r.ok) { rankBox.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
      const d = r.data;
      const parts = [el("p", { class: "mb-2" }, el("strong", {}, d.method === "learned" ? "Learned ranking is on. " : "Fixed weights. "), d.message)];
      if (d.active && d.active.metrics) {
        const mt = d.active.metrics;
        parts.push(el("p", { class: "text-secondary mb-2" }, `Pairs ranked the student's way on the training decisions: learned ${mt.pairwise_accuracy_training ?? "—"}, fixed weights ${mt.pairwise_accuracy_fixed_weights ?? "—"}. ${mt.note}`));
      }
      if (role === "admin") {
        const act = el("div", { class: "d-flex flex-wrap gap-2" });
        if (d.ready) {
          const t = el("button", { class: "btn btn-sm btn-primary", type: "button" }, icon("brain"), d.active ? "Retrain" : "Train learned ranker");
          t.addEventListener("click", async () => {
            const x = await DLE.busy(t, () => DLE.api("/api/v2/ranker/train", { method: "POST", body: {} }), "Training…");
            if (!x.ok) { DLE.toast(x.data.error, "danger"); return; }
            DLE.toast("Learned ranker trained. The next run uses it."); loadRanker();
          });
          act.append(t);
        }
        if (d.active) {
          const off = el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, "Switch off");
          off.addEventListener("click", async () => {
            const ok = await DLE.confirmDialog({ title: "Switch off the learned ranker?", message: "The next runs go back to the fixed weights. The trained model is kept as history.", confirmLabel: "Switch off", danger: true });
            if (!ok) return;
            const x = await DLE.busy(off, () => DLE.api("/api/v2/ranker/retire", { method: "POST", body: {} }));
            if (!x.ok) { DLE.toast(x.data.error, "danger"); return; }
            DLE.toast("Back to fixed weights."); loadRanker();
          });
          act.append(off);
        }
        if (act.childElementCount) parts.push(act);
      }
      rankBox.replaceChildren(...parts);
    }

    async function openHistory(rec) {
      const m = DLE.modal(`History: ${rec.student_name}, ${rec.course_code}`);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
      m.body.append(DLE.skeleton(2));
      m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
      m.show();
      const r = await DLE.api(`/api/v2/recommendations/${rec.id}/events`);
      if (!r.ok) { m.body.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
      m.body.replaceChildren(el("ol", { class: "list-unstyled mb-0" }, r.data.items.map((e) =>
        el("li", { class: "mb-2" }, el("strong", {}, EVENT[e.event] || (STATUS[e.event] || [e.event.replace(/_/g, " ")])[0]),
          " · ", DLE.timeEl(e.created_at), e.actor_name ? ` · ${e.actor_name}` : "",
          e.reason ? el("div", { class: "small text-secondary" }, e.reason) : null))));
    }

    // ---------------------------------------------------------------- table
    function updatePicked() {
      const n = box.querySelectorAll("input[name=pick]:checked").length;
      pubSel.disabled = !n;
      pubSel.lastChild.textContent = n ? `Publish selected (${n})` : "Publish selected";
    }

    async function loadRequests() {
      reqBox.replaceChildren(DLE.skeleton(2));
      const r = await DLE.api(`/api/v2/recommendations?course_id=${course.value}&requests=1`);
      if (!r.ok) { reqBox.replaceChildren(DLE.errorState(r.data.error, loadRequests)); return; }
      reqTitle.textContent = `Requests (${r.data.total})`;
      if (location.hash === "#req-h") { reqTitle.scrollIntoView({ block: "start" }); history.replaceState(null, "", location.pathname + location.search); }
      if (!r.data.items.length) { reqBox.replaceChildren(el("p", { class: "text-secondary mb-0" }, "No open change requests for this subject.")); return; }
      reqBox.replaceChildren(el("ul", { class: "list-unstyled mb-0" }, r.data.items.map((rec) => {
        const btn = el("button", { class: "btn btn-sm btn-primary", type: "button" }, icon("rotate-cw"), "Rerun for this student");
        btn.addEventListener("click", async () => {
          const x = await DLE.busy(btn, () => DLE.api(`/api/v2/courses/${course.value}/run`, { method: "POST", body: { student_ids: [rec.student_id] } }));
          if (!x.ok) { DLE.toast(x.data.error, "danger"); return; }
          DLE.toast(x.data.proposed ? `New course proposed for ${rec.student_name}. Publish it when ready.` : `No other matched course is left for ${rec.student_name}; add or keep more matches on My courses.`,
            x.data.proposed ? "success" : "warning");
          load();
        });
        return el("li", { class: "d-flex flex-wrap justify-content-between align-items-center gap-2 py-2 border-bottom" },
          el("div", {}, el("strong", {}, rec.student_name), ` (${rec.roll_no}) turned down `, el("em", {}, rec.external_title),
            el("div", { class: "small text-secondary" }, `Reason: ${rec.reason || "—"}`)), btn);
      })));
    }

    function openAdminChange(rec) {
      const m = DLE.modal(`Change the accepted course for ${rec.student_name}`);
      const sel = el("select", { class: "form-select", name: "nptel_course_id", required: true }, el("option", { value: "" }, "Loading…"));
      const reason = el("textarea", { class: "form-control", name: "reason", rows: 3, maxlength: 1000, required: true, minlength: 3 });
      const err = el("div", { "aria-live": "assertive" });
      const form = el("form", { novalidate: true, id: DLE.nextId("admin-change") },
        el("p", {}, `${rec.student_name} accepted ${rec.external_title} for ${rec.course_code}. The new course is locked as accepted, and the change and your reason are logged.`),
        DLE.field({ label: "New course", input: sel }), DLE.field({ label: "Reason", input: reason }), err);
      const save = el("button", { class: "btn btn-danger", type: "submit", form: form.id }, "Change course");
      m.body.append(form);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
      DLE.api(`/api/courses/${rec.course_id}/matches`).then((r) => {
        const items = r.ok ? r.data.items.filter((x) => x.status !== "removed" && x.nptel_course_id !== rec.nptel_course_id) : [];
        sel.replaceChildren(el("option", { value: "" }, items.length ? "Choose a matched course" : "No other matched course"),
          ...items.map((x) => el("option", { value: x.nptel_course_id }, `${x.external_title} (${x.external_id})`)));
        if (!r.ok) DLE.setAlert(err, "danger", r.data.error);
      });
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(err, null);
        if (!DLE.validateForm(form)) return;
        const r = await DLE.busy(save, () => DLE.api(`/api/v2/recommendations/${rec.id}/admin-change`,
          { method: "POST", body: { nptel_course_id: Number(sel.value), reason: reason.value } }));
        if (!r.ok) { DLE.showApiError(form, r, err); return; }
        m.hide(); DLE.toast("Accepted course changed."); load();
      });
      m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
      m.show();
    }

    async function load() {
      loadRequests();
      box.replaceChildren(DLE.skeleton(4));
      const p = new URLSearchParams({ course_id: course.value });
      if (student.value.trim()) p.set("student", student.value.trim());
      if (usn.value.trim()) p.set("usn", usn.value.trim());
      if (role === "admin" && faculty.value.trim()) p.set("faculty", faculty.value.trim());
      if (status.value) p.set("status", status.value);
      if (status.value === "superseded") p.set("history", "1");
      const r = await DLE.api(`/api/v2/recommendations?${p}`);
      if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, load)); summary.textContent = ""; return; }
      const d = r.data;
      const proposed = (d.by_status && d.by_status.proposed) || 0;
      pubAll.dataset.count = String(proposed);
      summary.textContent = d.total ? Object.entries(d.by_status).map(([k, n]) => `${(STATUS[k] || [k])[0]}: ${n}`).join(" · ") : "";
      updatePicked();
      if (!d.items.length) {
        const filtered = student.value || usn.value || faculty.value || status.value;
        box.replaceChildren(DLE.emptyState(filtered ? "No recommendations match these filters" : "No recommendations yet",
          filtered ? "Clear a filter to see more." : "Run Auto match on My courses first, then press Run recommendations."));
        return;
      }
      const rows = d.items.map((rec) => {
        const [label, cls] = STATUS[rec.status] || [rec.status, "text-bg-secondary"];
        const pick = rec.status === "proposed"
          ? el("input", { class: "form-check-input", type: "checkbox", name: "pick", value: rec.id, "aria-label": `Select ${rec.student_name}` })
          : null;
        if (pick) pick.addEventListener("change", updatePicked);
        const decline = ["proposed", "published"].includes(rec.status)
          ? el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, icon("circle-x"), "Decline") : null;
        if (decline) decline.addEventListener("click", () => openDecline(rec));
        const change = role === "admin" && rec.status === "accepted"
          ? el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, icon("pencil"), "Change course") : null;
        if (change) change.addEventListener("click", () => openAdminChange(rec));
        const whyBtn = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Why");
        whyBtn.addEventListener("click", () => openWhy(rec));
        const hist = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "History");
        hist.addEventListener("click", () => openHistory(rec));
        return el("tr", {},
          el("td", {}, pick),
          el("td", {}, el("div", {}, el("strong", {}, rec.student_name), el("div", { class: "small text-secondary" }, rec.roll_no),
            role === "admin" ? el("div", { class: "small text-secondary" }, `${rec.course_code}${rec.faculty_names ? " · " + rec.faculty_names : ""}`) : null)),
          el("td", {}, el("div", {}, rec.url ? el("a", { href: rec.url, target: "_blank", rel: "noopener noreferrer" }, rec.external_title) : rec.external_title,
            el("div", { class: "small text-secondary" }, `${rec.provider} ${rec.external_id} · score ${pct(rec.score)} · round ${rec.round}`),
            rec.alternatives.length ? el("div", { class: "small text-secondary" }, "Alternatives: " +
              rec.alternatives.map((a) => `${a.title} (${pct(a.score)})`).join("; ")) : null)),
          el("td", { class: "text-end" }, el("strong", {}, `${rec.confidence}%`)),
          el("td", {}, rec.gaps_closed.length ? rec.gaps_closed.join(", ") : el("span", { class: "text-secondary" }, "None found")),
          el("td", {}, el("div", {}, el("span", { class: `badge ${cls}` }, label),
            rec.reason ? el("div", { class: "small text-secondary" }, rec.reason) : null,
            el("div", { class: "d-flex flex-wrap gap-1 mt-2" }, decline, change, whyBtn, hist))));
      });
      const t = el("table", { class: "table table-sm align-middle table-stack" },
        el("caption", { class: "visually-hidden" }, "Recommendations for the chosen subject"),
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, el("span", { class: "visually-hidden" }, "Select")),
          el("th", { scope: "col" }, "Student"), el("th", { scope: "col" }, "Recommended course"),
          el("th", { scope: "col", class: "text-end" }, "Confidence"), el("th", { scope: "col" }, "Gaps closed"),
          el("th", { scope: "col" }, "Status"))),
        el("tbody", {}, rows));
      DLE.labelCells(t);
      box.replaceChildren(DLE.scrollRegion(t, "Recommendations"));
    }

    loadRanker();
    load();
  });
})();
