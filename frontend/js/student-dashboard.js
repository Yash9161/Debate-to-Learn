// Student dashboard: summary numbers and charts from /api/dashboard/student.
(async function () {
  await DLE.shellReady;
  const { el, statCard, chartCard, colors: C } = DLE;
  const box = document.getElementById("dashboard");
  const r = await DLE.api("/api/dashboard/student");
  if (!r.ok) { DLE.setAlert(box, "warning", r.data.error); return; }
  const d = r.data;
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  const rec = d.recommendations;
  const HON = { meets: "Meets criteria", does_not_meet: "Does not meet", insufficient_data: "Insufficient data",
    cannot_determine: "Not determined", not_configured: "Not configured" };
  const PATH = { feasible: "Feasible", feasible_with_unknowns: "Feasible with unknowns", infeasible: "Not feasible", empty: "Empty" };
  box.replaceChildren(
    el("div", { class: "row g-3 mb-3" },
      statCard("CGPA", d.record.cgpa === null ? "Not available" : d.record.cgpa.toFixed(2), d.record.cgpa === null ? d.record.cgpa_reason : `${d.record.credits_earned} credits earned`, { muted: d.record.cgpa === null }),
      statCard("Topic gaps", String(d.competency.gap), `${d.competency.met} met · ${d.competency.insufficient} without evidence`),
      statCard("Recommended courses", String(rec.recommended), rec.top ? `Top: ${rec.top.title} (confidence ${Math.round(rec.top.confidence * 100)}/100)` : (rec.reason_text || "Not generated yet")),
      statCard("Honours", HON[d.honours.status] + (d.honours.provisional ? " (provisional)" : ""), d.path ? `Learning path: ${PATH[d.path.status]}${d.path.outdated ? " (outdated)" : ""}` : "No learning path yet", { muted: true })),
    el("div", { class: "row g-3 mb-2" },
      el("div", { class: "col-lg-6" }, chartCard({ title: "SGPA by period", type: "bar", labels: d.record.sgpa.map((s) => s.period_code),
        datasets: [{ label: "SGPA", data: d.record.sgpa.map((s) => s.sgpa ?? 0), color: C.ink }], emptyText: "No graded periods yet." })),
      el("div", { class: "col-lg-6" }, chartCard({ title: "Topic competency", type: "doughnut", labels: ["Met", "Gap", "Insufficient evidence"],
        datasets: [{ label: "Topics", data: [d.competency.met, d.competency.gap, d.competency.insufficient], colors: [C.blue, C.red, "#d4d4d4"] }],
        emptyText: "No topics from approved syllabi yet." }))),
    el("p", { class: "small text-secondary mb-0" }, `Evidence covers ${pct(d.competency.coverage)} of your topics. Every number here is calculated from your records; recommendation scores and confidence are heuristic, not probabilities.`));
})();
