// Faculty home: Overview, Teaching needs and Profile as tabs (open tab kept in the URL hash).
DLE.initShell("faculty").then(() => {
  const { el, sampleBadge, fmt, plural } = DLE;
  const page = document.getElementById("page");

  // ---------------------------------------------------------------- profile
  async function renderProfile(panel) {
    panel.append(el("h2", { class: "visually-hidden" }, "Profile"));
    const box = el("div");
    panel.append(box);
    box.replaceChildren(DLE.skeleton(4));
    const res = await DLE.api("/api/faculty/me");
    if (!res.ok) { box.replaceChildren(DLE.errorState(res.data.error, () => { panel.replaceChildren(); renderProfile(panel); })); return; }
    const f = res.data.item;
    const designation = el("input", { class: "form-control", name: "designation", maxlength: 100, value: f.designation || "" });
    const expertise = el("textarea", { class: "form-control", name: "expertise", rows: 3, maxlength: 1000 });
    expertise.value = f.expertise || "";
    const msg = el("div", { "aria-live": "assertive" });
    const save = el("button", { class: "btn btn-primary", type: "submit" }, "Save profile");
    const form = el("form", { novalidate: true },
      el("div", { class: "row g-3" },
        el("div", { class: "col-md-5" }, DLE.field({ label: "Designation", input: designation, optional: true, cls: "mb-0" })),
        el("div", { class: "col-md-7" }, DLE.field({ label: "Expertise", input: expertise, optional: true, cls: "mb-0" })),
        el("div", { class: "col-12" }, msg, save)));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.replaceChildren();
      if (!DLE.validateForm(form)) return;
      const r = await DLE.busy(save, () => DLE.api("/api/faculty/me", { method: "PATCH", body: { designation: designation.value, expertise: expertise.value } }));
      if (!r.ok) { DLE.showApiError(form, r, msg); return; }
      DLE.toast("Profile saved.");
    });
    box.replaceChildren(
      el("p", { class: "small text-secondary" }, `Department ${fmt(f.department_code)} · employee code ${fmt(f.employee_code)}`, f.is_sample ? sampleBadge() : null),
      el("section", { class: "card mb-3", "aria-labelledby": "pf-title" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "pf-title" }, "About me"), form)),
      el("section", { class: "card", "aria-labelledby": "pc-title" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "pc-title" }, "Courses I teach"),
        f.courses.length
          ? el("ul", { class: "mb-0 ps-3" }, f.courses.map((c) => el("li", {}, `${c.course_code} – ${c.course_title} (${c.period_code})`, c.is_sample ? sampleBadge() : null)))
          : DLE.emptyState("No courses assigned yet", "An administrator assigns courses on the Faculty page."))));
  }

  // ---------------------------------------------------------------- teaching needs
  async function renderNeeds(panel) {
    panel.append(el("h2", { class: "visually-hidden" }, "Teaching needs"),
      el("p", { class: "small text-secondary" }, "Topics where you want NPTEL support. Flagged topics add the faculty-priority factor "
        + "to recommendations for students with gaps in them (its weight is set by an administrator). Only topics from approved syllabi can be chosen."));
    const listBody = el("tbody");
    const table = el("table", { class: "table table-sm align-middle table-stack" },
      el("thead", {}, el("tr", {}, ["Course", "Topic", "Priority", "Note"].map((h) => el("th", { scope: "col" }, h)),
        el("th", { scope: "col" }, DLE.visuallyHidden("Actions")))), listBody);
    const course = el("select", { class: "form-select", name: "course", required: true });
    const topic = el("select", { class: "form-select", name: "topic_id", required: true });
    const priority = el("select", { class: "form-select", name: "priority" },
      el("option", { value: 1 }, "Low"), el("option", { value: 2 }, "Medium"), el("option", { value: 3 }, "High"));
    const note = el("input", { class: "form-control", name: "note", maxlength: 500 });
    const add = el("button", { class: "btn btn-primary", type: "submit" }, DLE.icon("plus-lg"), "Flag topic");
    const msg = el("div", { "aria-live": "assertive" });
    const form = el("form", { novalidate: true },
      el("div", { class: "row g-3 align-items-start" },
        el("div", { class: "col-md-6" }, DLE.field({ label: "Course", input: course, cls: "mb-0" })),
        el("div", { class: "col-md-6" }, DLE.field({ label: "Topic", input: topic, cls: "mb-0" })),
        el("div", { class: "col-md-3" }, DLE.field({ label: "Priority", input: priority, cls: "mb-0" })),
        el("div", { class: "col-md-9" }, DLE.field({ label: "Note", input: note, optional: true, cls: "mb-0" })),
        el("div", { class: "col-12" }, msg, add)));
    panel.append(
      el("section", { class: "card mb-3", "aria-labelledby": "nd-list" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "nd-list" }, "Flagged topics"), DLE.scrollRegion(table, "Flagged topics"))),
      el("section", { class: "card", "aria-labelledby": "nd-add" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "nd-add" }, "Flag a topic"), form)));

    const topicsRes = await DLE.api("/api/topics/approved");
    const topics = topicsRes.ok ? topicsRes.data.items : [];
    const courses = [...new Map(topics.map((t) => [t.course_id, `${t.course_code} – ${t.course_title}`])).entries()];
    if (!courses.length) {
      form.replaceWith(DLE.emptyState("No approved syllabus topics yet", "Approve a syllabus on the Syllabi page; its topics can then be flagged here.",
        el("a", { class: "btn btn-sm btn-outline-secondary", href: "/faculty/syllabi.html" }, "Go to Syllabi")));
    }
    for (const [id, label] of courses) course.append(el("option", { value: id }, label));
    function fillTopics() {
      topic.replaceChildren(...topics.filter((t) => String(t.course_id) === course.value)
        .map((t) => el("option", { value: t.id }, `${t.unit_no ? "U" + t.unit_no + ": " : ""}${t.text}`)));
    }
    async function loadNeeds() {
      DLE.skeletonRows(listBody, 5, 2);
      const res = await DLE.api("/api/faculty/me/needs");
      if (!res.ok) { DLE.tableMessage(listBody, 5, DLE.errorState(res.data.error, loadNeeds)); return; }
      if (!res.data.items.length) { DLE.tableMessage(listBody, 5, DLE.emptyState("No topics flagged yet")); return; }
      listBody.replaceChildren(...res.data.items.map((n) => {
        const remove = el("button", { class: "btn btn-outline-danger btn-sm", type: "button", "aria-label": `Remove ${n.topic_text}` }, "Remove");
        remove.addEventListener("click", async () => {
          const ok = await DLE.confirmDialog({ title: `Remove "${n.topic_text}"?`, confirmLabel: "Remove", danger: true,
            message: "The topic is no longer flagged; recommendations generated after this no longer use it for faculty priority." });
          if (!ok) return;
          const r = await DLE.api(`/api/faculty/me/needs/${n.id}`, { method: "DELETE" });
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          DLE.toast("Topic removed.");
          loadNeeds();
        });
        return el("tr", {}, el("td", {}, n.course_code), el("td", {}, n.topic_text, n.is_sample ? sampleBadge() : null),
          el("td", {}, ["", "Low", "Medium", "High"][n.priority]), el("td", {}, fmt(n.note)), el("td", { class: "text-end", "data-label": "" }, remove));
      }));
      DLE.labelCells(table);
    }
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.replaceChildren();
      if (!DLE.validateForm(form)) return;
      const r = await DLE.busy(add, () => DLE.api("/api/faculty/me/needs", { method: "POST", body: { topic_id: topic.value, priority: priority.value, note: note.value } }));
      if (!r.ok) { DLE.showApiError(form, r, msg); return; }
      note.value = "";
      DLE.toast("Topic flagged.");
      loadNeeds();
    });
    course.addEventListener("change", fillTopics);
    fillTopics();
    loadNeeds();
  }

  const initial = location.hash.slice(1);
  const tabsApi = DLE.tabs([
    { id: "overview", label: "Overview", render: (p) => { const b = el("div"); p.append(el("h2", { class: "visually-hidden" }, "Overview"), b); DLE.renderFacultyOverview(b); } },
    { id: "needs", label: "Teaching needs", render: renderNeeds },
    { id: "profile", label: "Profile", render: renderProfile },
  ], { label: "Overview sections", initial, onChange: (id) => history.replaceState(null, "", id === "overview" ? location.pathname : `#${id}`) });
  page.append(tabsApi.node);
});
