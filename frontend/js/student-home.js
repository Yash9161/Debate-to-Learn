// Student page: one page in sections (Overview, Subjects, Record, Topics, Courses, Path, Minor Degree).
// Phones get a fixed bottom tab bar; wider screens a tab strip. Each section loads when first opened,
// and the open section is kept in the URL hash (#courses) so reloads and links land on it.
DLE.initShell("student").then(() => {
  const { el, icon } = DLE;
  const page = document.getElementById("page");

  function loader(box, url, render) {
    return async function load() {
      box.replaceChildren(DLE.skeleton(4));
      const r = await DLE.api(url);
      if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, load)); return; }
      render(r.data);
    };
  }

  let pathReload = null;
  const SECTIONS = [
    { id: "overview", label: "Overview", icon: "house", title: "Overview",
      render: (box) => DLE.renderStudentOverview(box, (id) => tabsApi.select(id)) },
    { id: "subjects", label: "Subjects", icon: "badge-check", title: "Courses chosen for your subjects",
      desc: "Your faculty choose one course per subject from your topic results. Accept it, or ask for a different one with a reason.",
      render: (box) => DLE.renderStudentSubjects(box) },
    { id: "record", label: "Record", icon: "book-marked", title: "Academic record",
      render: (box) => loader(box, "/api/student/me/record", (d) => DLE.renderRecord(box, d))() },
    { id: "competency", label: "Topics", icon: "clipboard-list", title: "Topic competency",
      desc: "Based only on topic-level assessments recorded by your faculty; grades and CGPA are never used as evidence.",
      render: (box) => loader(box, "/api/student/me/competency", (d) => DLE.renderCompetency(box, d))() },
    { id: "courses", label: "Courses", icon: "lightbulb", title: "Recommended NPTEL courses",
      render: (box) => {
        const show = (data) => DLE.renderRecommendations(box, data, { whyNotUrl: (id) => `/api/student/me/why-not/${id}`, onRun: async () => {
          const r = await DLE.api("/api/student/me/recommendations/run", { method: "POST" });
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          DLE.toast("Recommendations updated.");
          show(r.data);
          if (pathReload) pathReload();
        } });
        return loader(box, "/api/student/me/recommendations", show)();
      } },
    { id: "path", label: "Path", icon: "signpost", title: "Learning path",
      desc: "Your recommended courses in prerequisite order, placed on their recorded runs.",
      render: (box) => {
        const show = (data) => DLE.renderPath(box, data, { onBuild: async () => {
          const r = await DLE.api("/api/student/me/path/build", { method: "POST" });
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          DLE.toast("Learning path built.");
          show(r.data);
        } });
        pathReload = loader(box, "/api/student/me/path", show);
        return pathReload();
      } },
    { id: "minor-degree", label: "Minor Degree", icon: "graduation-cap", title: "Minor Degree eligibility",
      render: (box) => loader(box, "/api/student/me/minor-degree", (d) => DLE.renderMinorDegree(box, d))() },
  ];

  // bottom tab bar (phones)
  const bottom = el("nav", { class: "bottom-nav", "aria-label": "Sections" });
  const bottomBtns = {};
  for (const s of SECTIONS) {
    bottomBtns[s.id] = el("button", { type: "button", onclick: () => { tabsApi.select(s.id); window.scrollTo({ top: 0 }); } },
      icon(s.icon), el("span", {}, s.label));
    bottom.append(bottomBtns[s.id]);
  }

  const initial = (location.hash || "").slice(1);
  const tabsApi = DLE.tabs(SECTIONS.map((s) => ({ id: s.id, label: s.label, render: (panel) => {
    const box = el("div");
    panel.append(el("h2", { class: "h5 mb-1" }, s.title), s.desc ? el("p", { class: "small text-secondary mb-3" }, s.desc) : el("div", { class: "mb-2" }), box);
    s.render(box);
  } })), { label: "Sections", initial, onChange: (id) => {
    for (const [k, b] of Object.entries(bottomBtns)) { if (k === id) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }
    if (location.hash.slice(1) !== id) history.replaceState(null, "", id === "overview" ? location.pathname : `#${id}`);
  } });
  // the tab strip is for wider screens; phones use the bottom bar
  tabsApi.node.firstChild.classList.add("d-none", "d-md-flex");
  page.append(homeCards(), tabsApi.node);
  document.body.append(bottom);
  document.body.classList.add("has-bottom-nav");
  DLE.promptNewRecommendation();

  // the three big cards (v2): accepted courses, a recommendation waiting for an answer, why the course fits
  function homeCards() {
    const fig = (id) => el("p", { class: "home-card-figure mb-1", id }, el("span", { class: "skeleton" }));
    const mk = (title, ic, id, text, action) => el("div", { class: "col-md-4" }, el("div", { class: "card h-100 home-card" },
      el("div", { class: "card-body d-flex flex-column" },
        el("div", { class: "d-flex align-items-center gap-2 mb-2" }, icon(ic), el("h2", { class: "h5 mb-0" }, title)),
        fig(id), el("p", { class: "small text-secondary" }, text), el("div", { class: "mt-auto" }, action))));
    const mine = el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => tabsApi.select("subjects") }, "Open my subjects");
    const answer = el("button", { class: "btn btn-sm btn-primary", type: "button", disabled: true, onclick: () => DLE.promptNewRecommendation() }, "Answer now");
    const why = el("a", { class: "btn btn-sm btn-outline-primary disabled", href: "#", "aria-disabled": "true" }, "See why");
    const row = el("div", { class: "row g-3 mb-4" },
      mk("My courses", "badge-check", "hc-mine", "Courses you accepted. They are locked; only an administrator can change one.", mine),
      mk("New recommendation", "sparkles", "hc-new", "A course your faculty chose for you, waiting for your answer.", answer),
      mk("Why this course", "lightbulb", "hc-why", "The six reasons and how the course connects to your weak topics.", why));
    (async () => {
      const r = await DLE.api("/api/v2/student/me/recommendations");
      const set = (id, t) => { row.querySelector(`#${id}`).textContent = t; };
      if (!r.ok) { ["hc-mine", "hc-new", "hc-why"].forEach((i) => set(i, "—")); return; }
      const items = r.data.items;
      const accepted = items.filter((i) => i.status === "accepted");
      set("hc-mine", DLE.plural(accepted.length, "course"));
      set("hc-new", r.data.pending ? `${r.data.pending} waiting` : "Nothing waiting");
      answer.disabled = !r.data.pending;
      const latest = items.find((i) => i.status === "published") || accepted[0];
      if (latest) {
        set("hc-why", latest.external_title);
        why.href = `/student/course.html?rec=${latest.id}`; why.classList.remove("disabled"); why.removeAttribute("aria-disabled");
      } else set("hc-why", "No course yet");
    })();
    return row;
  }
  window.addEventListener("hashchange", () => { const id = location.hash.slice(1); if (SECTIONS.some((s) => s.id === id)) tabsApi.select(id); });
});
