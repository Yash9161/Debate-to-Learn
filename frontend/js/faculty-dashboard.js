// Faculty overview from /api/dashboard/faculty: figures, where students have gaps, and my courses.
// DLE.renderFacultyOverview(container)
(function () {
  const { el, icon, statCard, chartCard, sampleBadge, colors: C, plural } = DLE;
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");

  DLE.renderFacultyOverview = async function (box) {
    box.replaceChildren(DLE.skeleton(5));
    const r = await DLE.api("/api/dashboard/faculty");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => DLE.renderFacultyOverview(box))); return; }
    const d = r.data;
    const students = d.courses.reduce((s, c) => s + c.students, 0);
    const gaps = d.courses.reduce((s, c) => s + c.competency.gap, 0);

    const gapsPanel = el("section", { class: "card h-100", "aria-labelledby": "gaps-title" }, el("div", { class: "card-body" },
      el("h2", { class: "h6", id: "gaps-title" }, "Most common gaps"),
      d.top_gap_topics.length
        ? el("ol", { class: "small mb-3 ps-3 d-grid gap-1" }, d.top_gap_topics.map((g) => el("li", {},
          el("span", { class: "fw-semibold" }, g.text), ` (${g.course_code}): ${plural(g.students_with_gap, "student")}, mean mastery ${pct(g.mean_mastery)}`)))
        : el("p", { class: "small text-secondary" }, "No gaps recorded yet. Gaps appear when topic-level scores are recorded."),
      el("a", { href: "/faculty/competency.html", class: "small d-inline-flex align-items-center gap-1" }, "Open competency", icon("chevron-right"))));

    const t = el("table", { class: "table table-sm align-middle mb-0 table-stack" },
      el("thead", {}, el("tr", {}, ["Course", "Students", "Approved syllabi", "Drafts", "NPTEL matching"].map((h) => el("th", { scope: "col" }, h)),
        el("th", { scope: "col" }, DLE.visuallyHidden("Actions")))),
      el("tbody", {}, d.courses.map((c) => el("tr", {},
        el("td", {}, `${c.code} – ${c.title}`, c.is_sample ? sampleBadge() : null), el("td", {}, String(c.students)),
        el("td", {}, String(c.approved_versions)), el("td", {}, String(c.draft_versions)),
        el("td", {}, c.matched ? el("span", { class: "badge badge-status text-bg-success" }, "matched")
          : el("span", { class: "badge badge-status text-bg-secondary" }, c.approved_versions ? "not matched" : "no approved syllabus")),
        el("td", { class: "text-end", "data-label": "" }, el("a", { href: "/faculty/syllabi.html", class: "small", "aria-label": `Syllabi for ${c.code}` }, "Syllabi"))))));
    DLE.labelCells(t);

    box.replaceChildren(
      el("div", { class: "row g-2 g-md-3 mb-3" },
        statCard("Courses I teach", String(d.courses.length), plural(students, "enrolment")),
        statCard("Student-topic gaps", String(gaps), "across my courses' approved syllabi"),
        statCard("Matches I labelled", String(d.labels_by_me), "ground truth for threshold evaluation"),
        statCard("Topics flagged", String(d.needs_flagged), `${plural(d.prerequisite_edges, "prerequisite link")} recorded`)),
      el("div", { class: "row g-3 mb-3" },
        el("div", { class: "col-lg-5" }, gapsPanel),
        el("div", { class: "col-lg-7" }, chartCard({ title: "Class competency by course", type: "bar", stacked: true,
          labels: d.courses.map((c) => c.code),
          datasets: [{ label: "Met", data: d.courses.map((c) => c.competency.met), color: C.green },
            { label: "Gap", data: d.courses.map((c) => c.competency.gap), color: C.red },
            { label: "Insufficient evidence", data: d.courses.map((c) => c.competency.insufficient), color: C.grey }],
          emptyText: "No approved syllabus topics with enrolled students yet." }))),
      el("section", { class: "card", "aria-labelledby": "courses-title" }, el("div", { class: "card-body" },
        el("h2", { class: "h6", id: "courses-title" }, "My courses"),
        d.courses.length ? DLE.scrollRegion(t, "My courses")
          : DLE.emptyState("You are not assigned to any course yet", "An administrator assigns courses on the Faculty page."))));
  };
})();
