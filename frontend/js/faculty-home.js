DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge, fmt } = DLE;
  const page = document.getElementById("page");

  // ---------------------------------------------------------------- profile + courses
  const profileMsg = el("div");
  const profileBody = el("div");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "My profile"), profileMsg, profileBody)));

  async function loadProfile() {
    const res = await DLE.api("/api/faculty/me");
    if (!res.ok) { setAlert(profileMsg, "warning", res.data.error); return false; }
    const f = res.data.item;
    const designation = el("input", { class: "form-control", id: "pf-designation", maxlength: 100, value: f.designation || "" });
    const expertise = el("textarea", { class: "form-control", id: "pf-expertise", rows: 3, maxlength: 1000 });
    expertise.value = f.expertise || "";
    const save = el("button", { class: "btn btn-primary btn-sm mt-2", type: "button" }, "Save profile");
    save.addEventListener("click", async () => {
      const r = await DLE.api("/api/faculty/me", { method: "PATCH", body: { designation: designation.value, expertise: expertise.value } });
      setAlert(profileMsg, r.ok ? "success" : "danger", r.ok ? "Profile saved." : r.data.error);
    });
    profileBody.replaceChildren(
      el("p", { class: "small text-secondary" }, `Department: ${fmt(f.department_code)} · Employee code: ${fmt(f.employee_code)}`,
        f.is_sample ? sampleBadge() : null),
      el("div", { class: "row g-2" },
        el("div", { class: "col-md-4" }, el("label", { class: "form-label", for: "pf-designation" }, "Designation"), designation),
        el("div", { class: "col-md-8" }, el("label", { class: "form-label", for: "pf-expertise" }, "Expertise"), expertise)),
      save,
      el("h3", { class: "h6 mt-4" }, "Courses I teach"),
      f.courses.length
        ? el("ul", {}, f.courses.map((c) => el("li", {}, `${c.course_code} – ${c.course_title} (${c.period_code})`, c.is_sample ? sampleBadge() : null)))
        : el("p", { class: "text-secondary small" }, "No courses assigned yet. An admin assigns them."));
    return true;
  }

  if (!(await loadProfile())) return;

  // ---------------------------------------------------------------- teaching needs
  const needsMsg = el("div");
  const needsList = el("tbody");
  const course = el("select", { class: "form-select", id: "nd-course" });
  const topic = el("select", { class: "form-select", id: "nd-topic" });
  const priority = el("select", { class: "form-select", id: "nd-priority" },
    el("option", { value: 1 }, "Low"), el("option", { value: 2 }, "Medium"), el("option", { value: 3 }, "High"));
  const note = el("input", { class: "form-control", id: "nd-note", maxlength: 500 });
  const add = el("button", { class: "btn btn-primary", type: "button" }, "Add");

  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Topics where I want NPTEL support"),
    el("p", { class: "small text-secondary" }, "Only topics from approved syllabi can be chosen. Flagged topics add the faculty-priority factor to NPTEL recommendations for students with gaps in them (weight set by the admin)."),
    needsMsg,
    el("table", { class: "table table-sm" }, el("thead", {}, el("tr", {}, ["Course", "Topic", "Priority", "Note", ""].map((h) => el("th", {}, h)))), needsList),
    el("div", { class: "row g-2 align-items-end" },
      el("div", { class: "col-md-3" }, el("label", { class: "form-label", for: "nd-course" }, "Course"), course),
      el("div", { class: "col-md-4" }, el("label", { class: "form-label", for: "nd-topic" }, "Topic"), topic),
      el("div", { class: "col-md-2" }, el("label", { class: "form-label", for: "nd-priority" }, "Priority"), priority),
      el("div", { class: "col-md-2" }, el("label", { class: "form-label", for: "nd-note" }, "Note"), note),
      el("div", { class: "col-md-1" }, add)))));

  const topicsRes = await DLE.api("/api/topics/approved");
  const topics = topicsRes.ok ? topicsRes.data.items : [];
  const courses = [...new Map(topics.map((t) => [t.course_id, `${t.course_code} – ${t.course_title}`])).entries()];
  if (!courses.length) {
    setAlert(needsMsg, "info", "No approved syllabus topics yet. Syllabi are added and approved in Phase 4.");
    add.disabled = true;
  }
  for (const [id, label] of courses) course.append(el("option", { value: id }, label));

  function fillTopics() {
    topic.replaceChildren();
    for (const t of topics.filter((t) => String(t.course_id) === course.value)) {
      topic.append(el("option", { value: t.id }, `${t.unit_no ? "U" + t.unit_no + ": " : ""}${t.text}`));
    }
  }

  async function loadNeeds() {
    const res = await DLE.api("/api/faculty/me/needs");
    if (!res.ok) { setAlert(needsMsg, "danger", res.data.error); return; }
    needsList.replaceChildren();
    if (!res.data.items.length) needsList.append(el("tr", {}, el("td", { colspan: 5, class: "text-secondary" }, "None flagged.")));
    for (const n of res.data.items) {
      const remove = el("button", { class: "btn btn-outline-danger btn-sm", type: "button" }, "Remove");
      remove.addEventListener("click", async () => {
        const r = await DLE.api(`/api/faculty/me/needs/${n.id}`, { method: "DELETE" });
        if (!r.ok) { setAlert(needsMsg, "danger", r.data.error); return; }
        loadNeeds();
      });
      needsList.append(el("tr", {}, el("td", {}, n.course_code), el("td", {}, n.topic_text, n.is_sample ? sampleBadge() : null),
        el("td", {}, ["", "Low", "Medium", "High"][n.priority]), el("td", {}, fmt(n.note)), el("td", { class: "text-end" }, remove)));
    }
  }

  add.addEventListener("click", async () => {
    if (!topic.value) return;
    const r = await DLE.api("/api/faculty/me/needs", { method: "POST", body: { topic_id: topic.value, priority: priority.value, note: note.value } });
    if (!r.ok) { setAlert(needsMsg, "danger", r.data.error); return; }
    setAlert(needsMsg, null, ""); note.value = ""; loadNeeds();
  });
  course.addEventListener("change", fillTopics);
  fillTopics();
  loadNeeds();
});
