// Admin dashboard from /api/dashboard/admin.
(async function () {
  await DLE.shellReady;
  const { el, statCard, chartCard, colors: C } = DLE;
  const box = document.getElementById("dashboard");
  const r = await DLE.api("/api/dashboard/admin");
  if (!r.ok) { DLE.setAlert(box, "warning", r.data.error); return; }
  const d = r.data;
  const sum = (o) => Object.values(o || {}).reduce((a, b) => a + b, 0);
  const users = Object.values(d.users).reduce((a, u) => a + u.active + u.inactive, 0);
  const inactive = Object.values(d.users).reduce((a, u) => a + u.inactive, 0);
  const SYL = ["approved", "draft", "extraction_failed", "rejected"];
  const FRESH = [["verified", "Verified", C.blue], ["collected", "Collected", C.cyan], ["stale", "Stale", C.amber], ["unverified", "Not verified", "#d4d4d4"], ["sample", "Sample", "#f3d9a6"]];
  const AVAIL = [["running", "Running", C.blue], ["upcoming", "Upcoming", C.cyan], ["self_paced", "Self-paced", "#7dd3fc"], ["ended", "Ended", C.grey], ["unknown", "Unknown", "#d4d4d4"]];
  const PATHS = [["feasible", "Feasible", C.blue], ["feasible_with_unknowns", "With unknowns", C.amber], ["infeasible", "Not feasible", C.red], ["empty", "Empty", "#d4d4d4"]];
  const th = d.matching.thresholds;
  box.replaceChildren(
    el("div", { class: "row g-3 mb-3" },
      statCard("Users", String(users), `${inactive} inactive · ${Object.entries(d.users).map(([k, v]) => `${v.active + v.inactive} ${k}`).join(" · ")}`),
      statCard("Courses", String(d.academic.courses), `${d.academic.departments} dept · ${d.academic.programs} programs · ${d.academic.enrolments} enrolments`),
      statCard("NPTEL courses", String(d.nptel.courses), `${d.nptel.modules} modules · ${d.nptel.freshness.verified || 0} verified`),
      statCard("Topic evidence", String(d.evidence.records), `${d.evidence.students_with_evidence} of ${d.academic.students} students`)),
    el("div", { class: "row g-3 mb-3" },
      el("div", { class: "col-lg-4" }, chartCard({ title: "Syllabus versions", type: "bar", labels: SYL.map((s) => s.replace("_", " ")),
        datasets: [{ label: "Versions", data: SYL.map((s) => d.syllabi[s] || 0), color: C.ink }], emptyText: "No syllabi yet." })),
      el("div", { class: "col-lg-4" }, chartCard({ title: "NPTEL verification", type: "doughnut", labels: FRESH.map((f) => f[1]),
        datasets: [{ label: "Courses", data: FRESH.map((f) => d.nptel.freshness[f[0]] || 0), colors: FRESH.map((f) => f[2]) }], emptyText: "No NPTEL courses yet." })),
      el("div", { class: "col-lg-4" }, chartCard({ title: "NPTEL availability", type: "doughnut", labels: AVAIL.map((f) => f[1]),
        datasets: [{ label: "Courses", data: AVAIL.map((f) => d.nptel.availability[f[0]] || 0), colors: AVAIL.map((f) => f[2]) }], emptyText: "No NPTEL courses yet." }))),
    el("div", { class: "row g-3 mb-3" },
      el("div", { class: "col-lg-8" }, chartCard({ title: "Activity, last 14 days", type: "line", labels: d.activity_14_days.map((a) => a.date.slice(5)),
        datasets: [{ label: "Logged events", data: d.activity_14_days.map((a) => a.events), color: C.blue }], emptyText: "No activity in the last 14 days." })),
      el("div", { class: "col-lg-4" }, chartCard({ title: "Latest learning path per student", type: "doughnut", labels: PATHS.map((p) => p[1]),
        datasets: [{ label: "Students", data: PATHS.map((p) => d.paths.latest_by_status[p[0]] || 0), colors: PATHS.map((p) => p[2]) }], emptyText: "No learning paths yet." }))),
    el("div", { class: "row g-3 mb-3" },
      statCard("Recommendation runs", String(d.recommendations.runs), `${d.recommendations.students_with_runs} student(s) · ${d.recommendations.runs_last_30_days} in 30 days`, { col: "col-6 col-lg-3" }),
      statCard("Path feasibility", d.paths.feasible_share === null ? "No paths" : Math.round(d.paths.feasible_share * 100) + "%", `feasible among ${d.paths.judged} non-empty latest path(s)`, { col: "col-6 col-lg-3", muted: d.paths.feasible_share === null }),
      statCard("Matching", `${d.matching.labels} labels`, th ? `${d.matching.runs} run(s) · thresholds ${th.calibration}${th.eval_f1 !== null ? " · F1 " + th.eval_f1 : ""} · model ${d.matching.model.state.replace("_", " ")}` : "No thresholds", { col: "col-6 col-lg-3" }),
      statCard("Honours rules", d.honours ? d.honours.status.replace(/_/g, " ") : "None active", d.honours ? `${d.honours.rules} rule(s) in "${d.honours.name}"` : "", { col: "col-6 col-lg-3", muted: true })),
    d.sample_data_present ? el("p", { class: "small text-secondary" }, "Counts include SAMPLE DATA rows from the seed script.") : "");
})();
