// Student: the course chosen by faculty for each subject. Accept it (it is then locked; only an administrator can
// change it) or ask for a change with a reason. DLE.renderStudentSubjects(box) draws the list; DLE.promptNewRecommendation()
// opens a pop-up for the first recommendation still waiting for an answer.
(function () {
  const { el, icon } = DLE;
  const STATUS = { published: ["Waiting for your answer", "text-bg-primary"], accepted: ["Accepted · locked", "text-bg-success"],
    change_requested: ["Change requested", "text-bg-warning"] };
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  let onChanged = () => {};

  async function accept(rec, btn) {
    const ok = await DLE.confirmDialog({ title: `Accept ${rec.external_title}?`,
      message: `This becomes your course for ${rec.course_code}. After you accept, only an administrator can change it.`,
      confirmLabel: "Accept course" });
    if (!ok) return false;
    const r = await DLE.busy(btn, () => DLE.api(`/api/v2/student/me/recommendations/${rec.id}/accept`, { method: "POST", body: {} }));
    if (!r.ok) { DLE.toast(r.data.error, "danger"); return false; }
    DLE.toast("Course accepted."); onChanged(); return true;
  }

  function requestChange(rec) {
    return new Promise((resolve) => {
      const m = DLE.modal(`Ask for a different course for ${rec.course_code}`);
      const reason = el("textarea", { class: "form-control", name: "reason", rows: 3, maxlength: 1000, required: true, minlength: 3 });
      const err = el("div", { "aria-live": "assertive" });
      const form = el("form", { novalidate: true, id: DLE.nextId("change") },
        el("p", {}, `Your faculty will see your reason and propose another course. ${rec.external_title} will not be proposed again.`),
        DLE.field({ label: "Why do you want a different course?", input: reason }), err);
      const save = el("button", { class: "btn btn-primary", type: "submit", form: form.id }, "Send request");
      m.body.append(form);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
      let sent = false;
      form.addEventListener("submit", async (e) => {
        e.preventDefault(); DLE.setAlert(err, null);
        if (!DLE.validateForm(form)) return;
        const r = await DLE.busy(save, () => DLE.api(`/api/v2/student/me/recommendations/${rec.id}/request-change`,
          { method: "POST", body: { reason: reason.value } }));
        if (!r.ok) { DLE.showApiError(form, r, err); return; }
        sent = true; m.hide(); DLE.toast("Request sent to your faculty."); onChanged();
      });
      m.node.addEventListener("shown.bs.modal", () => reason.focus());
      m.node.addEventListener("hidden.bs.modal", () => { m.node.remove(); resolve(sent); });
      m.show();
    });
  }

  function card(rec) {
    const [label, cls] = STATUS[rec.status] || [rec.status, "text-bg-secondary"];
    const actions = el("div", { class: "d-flex flex-wrap gap-2 mt-3" });
    if (rec.status === "published") {
      const a = el("button", { class: "btn btn-primary btn-sm", type: "button" }, icon("check"), "Accept");
      const c = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button" }, "Request change");
      a.addEventListener("click", () => accept(rec, a));
      c.addEventListener("click", () => requestChange(rec));
      actions.append(a, c);
    }
    actions.append(el("a", { class: "btn btn-outline-primary btn-sm", href: `/student/course.html?rec=${rec.id}` }, "Course details", icon("chevron-right")));
    return el("div", { class: "card h-100" }, el("div", { class: "card-body" },
      el("div", { class: "d-flex flex-wrap justify-content-between gap-2 align-items-start" },
        el("div", {}, el("div", { class: "small text-secondary" }, `${rec.course_code} · ${rec.course_title}`),
          el("h3", { class: "h6 mt-1 mb-0" }, rec.external_title),
          el("div", { class: "small text-secondary" }, `${rec.provider} ${rec.external_id}${rec.faculty_names ? " · chosen by " + rec.faculty_names : ""}`)),
        el("span", { class: `badge ${cls}` }, label)),
      el("dl", { class: "row small mb-0 mt-2" },
        el("dt", { class: "col-5" }, "Confidence"), el("dd", { class: "col-7 mb-1" }, rec.evidence && rec.evidence.admin_set ? "Set by an administrator" : `${rec.confidence}/100 (how complete the data is; not a probability)`),
        el("dt", { class: "col-5" }, "Fit score"), el("dd", { class: "col-7 mb-1" }, pct(rec.score)),
        el("dt", { class: "col-5" }, "Gaps it closes"), el("dd", { class: "col-7 mb-1" }, rec.gaps_closed.length ? rec.gaps_closed.join(", ") : "None found in your assessed topics"),
        rec.status === "change_requested" ? [el("dt", { class: "col-5" }, "Your reason"), el("dd", { class: "col-7 mb-1" }, rec.reason || "—")] : null),
      rec.status === "accepted" ? el("p", { class: "small text-secondary mb-0 mt-2" }, icon("shield-check"), " Locked: only an administrator can change this course.") : null,
      rec.status === "change_requested" ? el("p", { class: "small text-secondary mb-0 mt-2" }, "Your faculty will propose another course.") : null,
      actions));
  }

  async function renderStudentSubjects(box) {
    onChanged = () => renderStudentSubjects(box);
    box.replaceChildren(DLE.skeleton(3));
    const r = await DLE.api("/api/v2/student/me/recommendations");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => renderStudentSubjects(box))); return; }
    if (!r.data.items.length) {
      box.replaceChildren(DLE.emptyState("No course chosen for you yet", "When your faculty publish a course for one of your subjects, it appears here for you to accept or change."));
      return;
    }
    box.replaceChildren(el("div", { class: "row g-3" }, r.data.items.map((rec) => el("div", { class: "col-lg-6" }, card(rec)))));
  }

  // Pop-up for the first recommendation that waits for an answer (once per page load).
  async function promptNewRecommendation(after) {
    const r = await DLE.api("/api/v2/student/me/recommendations");
    if (!r.ok) return;
    const rec = r.data.items.find((i) => i.status === "published");
    if (!rec) return;
    const m = DLE.modal(`Your recommended course for ${rec.course_code}`);
    m.body.append(el("p", { class: "mb-1" }, el("strong", {}, rec.external_title)),
      el("p", { class: "small text-secondary" }, `${rec.provider} ${rec.external_id}${rec.faculty_names ? " · chosen by " + rec.faculty_names : ""}`),
      el("p", { class: "small mb-0" }, rec.gaps_closed.length ? `It covers your gaps in: ${rec.gaps_closed.join(", ")}.` : "No gaps found in your assessed topics; it fits the subject."),
      ...(r.data.pending > 1 ? [el("p", { class: "small text-secondary mt-2 mb-0" }, `${r.data.pending - 1} more waiting on the Subjects tab.`)] : []));
    const later = el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Later");
    const change = el("button", { class: "btn btn-outline-secondary", type: "button" }, "Request change");
    const ok = el("button", { class: "btn btn-primary", type: "button" }, icon("check"), "Accept");
    let next = null;
    change.addEventListener("click", () => { next = () => requestChange(rec); m.hide(); });
    ok.addEventListener("click", () => { next = () => accept(rec, ok); m.hide(); });
    m.footer.append(later, change, ok);
    m.node.addEventListener("hidden.bs.modal", () => { m.node.remove(); if (next) next(); else if (after) after(); });
    m.show();
  }

  Object.assign(DLE, { renderStudentSubjects, promptNewRecommendation });
})();
