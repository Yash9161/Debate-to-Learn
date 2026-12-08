// Faculty dashboard from /api/dashboard/faculty.
(async function () {
  await DLE.shellReady;
  const { el, statCard, chartCard, sampleBadge, colors: C } = DLE;
  const box = document.getElementById("dashboard");
  const r = await DLE.api("/api/dashboard/faculty");
  if (!r.ok) { DLE.setAlert(box, "warning", r.data.error); return; }
  const d = r.data;
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  const students = d.courses.reduce((s, c) => s + c.students, 0);
  const gaps = d.courses.reduce((s, c) => s + c.competency.gap, 0);
  box.replaceChildren(
    el("div", { class: "row g-3 mb-3" },
      statCard("Courses I teach", String(d.courses.length), `${students} enrolment(s)`),
      statCard("Student-topic gaps", String(gaps), "across my courses' approved syllabi"),
      statCard("Matches I labelled", String(d.labels_by_me), "ground truth for threshold evaluation"),
      statCard("Topics flagged", String(d.needs_flagged), `${d.prerequisite_edges} prerequisite link(s) recorded`)),
    el("div", { class: "row g-3 mb-3" },
      el("div", { class: "col-lg-7" }, chartCard({ title: "Class competency by course", type: "bar", stacked: true,
        labels: d.courses.map((c) => c.code),
        datasets: [{ label: "Met", data: d.courses.map((c) => c.competency.met), color: C.blue },
          { label: "Gap", data: d.courses.map((c) => c.competency.gap), color: C.red },
          { label: "Insufficient evidence", data: d.courses.map((c) => c.competency.insufficient), color: "#d4d4d4" }],
        emptyText: "No approved syllabus topics with enrolled students yet." })),
      el("div", { class: "col-lg-5" }, el("section", { class: "card h-100" }, el("div", { class: "card-body" },
        el("div", { class: "eyebrow mb-2" }, "Most common gaps"),
        d.top_gap_topics.length ? el("ul", { class: "small mb-2 ps-3" }, d.top_gap_topics.map((g) => el("li", {},
          `${g.course_code}: ${g.text} — ${g.students_with_gap} student(s), mean mastery ${pct(g.mean_mastery)}`)))
          : el("p", { class: "small text-secondary" }, "No gaps recorded yet."),
        el("a", { href: "/faculty/competency.html", class: "small" }, "Open competency →"))))),
    el("section", { class: "card mb-3" }, el("div", { class: "card-body" }, el("div", { class: "eyebrow mb-2" }, "My courses"),
      d.courses.length ? el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
        el("thead", {}, el("tr", {}, ["Course", "Students", "Approved syllabi", "Drafts", "NPTEL matching", ""].map((h) => el("th", {}, h)))),
        el("tbody", {}, d.courses.map((c) => el("tr", {},
          el("td", {}, `${c.code} – ${c.title}`, c.is_sample ? sampleBadge() : null), el("td", {}, String(c.students)),
          el("td", {}, String(c.approved_versions)), el("td", {}, String(c.draft_versions)),
          el("td", {}, c.matched ? el("span", { class: "badge badge-status text-bg-success" }, "matched")
            : el("span", { class: "badge badge-status text-bg-secondary" }, c.approved_versions ? "not matched" : "no approved syllabus")),
          el("td", { class: "text-end" }, el("a", { href: "/faculty/syllabi.html", class: "small" }, "Syllabi"))))))) 
        : el("p", { class: "small text-secondary mb-0" }, "You are not assigned to any course yet. An admin assigns courses."))));
})();
