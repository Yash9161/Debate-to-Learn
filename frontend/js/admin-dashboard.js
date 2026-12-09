// Admin overview from /api/dashboard/admin. DLE.renderAdminOverview(container)
(function () {
  const { el, statCard, chartCard, colors: C, plural } = DLE;
  const SYL = [["approved", "Approved"], ["draft", "Draft"], ["extraction_failed", "Extraction failed"], ["rejected", "Rejected"]];
  const FRESH = [["verified", "Verified", C.green], ["collected", "Collected", C.blue], ["stale", "Stale", C.amber], ["unverified", "Not verified", C.grey], ["sample", "Sample", "#e3c77a"]];
  const AVAIL = [["running", "Running", C.green], ["upcoming", "Upcoming", C.blue], ["self_paced", "Self-paced", C.cyan], ["ended", "Ended", C.body], ["unknown", "Unknown", C.grey]];
  const PATHS = [["feasible", "Feasible", C.green], ["feasible_with_unknowns", "With unknowns", C.amber], ["infeasible", "Not feasible", C.red], ["empty", "Empty", C.grey]];

  DLE.renderAdminOverview = async function (box) {
    box.replaceChildren(DLE.skeleton(6));
    const r = await DLE.api("/api/dashboard/admin");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => DLE.renderAdminOverview(box))); return; }
    const d = r.data;
    const users = Object.values(d.users).reduce((a, u) => a + u.active + u.inactive, 0);
    const inactive = Object.values(d.users).reduce((a, u) => a + u.inactive, 0);
    const th = d.matching.thresholds;
    const section = (title, ...children) => el("section", { class: "mb-4", "aria-label": title }, el("h2", { class: "h6 text-secondary mb-2" }, title), ...children);
    box.replaceChildren(
      section("People and records",
        el("div", { class: "row g-2 g-md-3" },
          statCard("Users", String(users), `${inactive} inactive · ${Object.entries(d.users).map(([k, v]) => `${v.active + v.inactive} ${k}`).join(" · ")}`),
          statCard("Courses", String(d.academic.courses), `${plural(d.academic.departments, "department")} · ${plural(d.academic.programs, "programme")} · ${plural(d.academic.enrolments, "enrolment")}`),
          statCard("Topic assessments", String(d.evidence.records), `for ${d.evidence.students_with_evidence} of ${plural(d.academic.students, "student")}`),
          statCard("Honours rules", d.honours ? d.honours.status.replace(/_/g, " ") : "None active",
            d.honours ? `${plural(d.honours.rules, "rule")} in "${d.honours.name}"` : "", { muted: true }))),
      section("Course catalogue",
        el("div", { class: "row g-3" },
          el("div", { class: "col-md-4" }, statCard("Courses", String(d.nptel.courses),
            `${plural(d.nptel.modules, "weekly module")} · ${d.nptel.freshness.verified || 0} verified by a person`, { col: "" }),
            el("a", { class: "small d-inline-flex align-items-center gap-1 mt-2", href: "/admin/catalog.html" }, "Course catalogue", DLE.icon("chevron-right"))),
          el("div", { class: "col-md-4" }, chartCard({ title: "Data freshness", type: "bar", horizontal: true, labels: FRESH.map((f) => f[1]),
            datasets: [{ label: "Courses", data: FRESH.map((f) => d.nptel.freshness[f[0]] || 0), colors: FRESH.map((f) => f[2]) }], emptyText: "No courses yet." })),
          el("div", { class: "col-md-4" }, chartCard({ title: "Availability", type: "bar", horizontal: true, labels: AVAIL.map((f) => f[1]),
            datasets: [{ label: "Courses", data: AVAIL.map((f) => d.nptel.availability[f[0]] || 0), colors: AVAIL.map((f) => f[2]) }], emptyText: "No courses yet." })))),
      section("Matching and recommendations",
        el("div", { class: "row g-2 g-md-3 mb-3" },
          statCard("Matching labels", String(d.matching.labels), th ? `${plural(d.matching.runs, "run")} · thresholds ${th.calibration}${th.eval_f1 !== null ? " · F1 " + th.eval_f1 : ""}` : "No thresholds"),
          statCard("Recommendation runs", String(d.recommendations.runs), `${plural(d.recommendations.students_with_runs, "student")} · ${d.recommendations.runs_last_30_days} in 30 days`),
          statCard("Path feasibility", d.paths.feasible_share === null ? "No paths" : Math.round(d.paths.feasible_share * 100) + "%",
            `feasible among ${plural(d.paths.judged, "non-empty latest path")}`, { muted: d.paths.feasible_share === null }),
          statCard("Embedding model", d.matching.model.state.replace("_", " "), "used for matching", { muted: true })),
        el("div", { class: "row g-3" },
          el("div", { class: "col-lg-4" }, chartCard({ title: "Syllabus versions", type: "bar", labels: SYL.map((s) => s[1]),
            datasets: [{ label: "Versions", data: SYL.map((s) => d.syllabi[s[0]] || 0), color: C.blue }], emptyText: "No syllabi yet." })),
          el("div", { class: "col-lg-4" }, chartCard({ title: "Latest learning path per student", type: "bar", horizontal: true, labels: PATHS.map((p) => p[1]),
            datasets: [{ label: "Students", data: PATHS.map((p) => d.paths.latest_by_status[p[0]] || 0), colors: PATHS.map((p) => p[2]) }], emptyText: "No learning paths yet." })),
          el("div", { class: "col-lg-4" }, chartCard({ title: "Activity, last 14 days", type: "line", labels: d.activity_14_days.map((a) => a.date.slice(5)),
            datasets: [{ label: "Logged events", data: d.activity_14_days.map((a) => a.events), color: C.blue }], emptyText: "No activity in the last 14 days." })))),
      d.sample_data_present ? el("p", { class: "small text-secondary mb-0" }, "Counts include SAMPLE DATA rows from the seed script.") : "");
  };
})();
