DLE.initShell(document.body.dataset.role).then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const refresh = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Refresh");
  const body = el("div");
  page.append(el("div", { class: "d-flex justify-content-end mb-2" }, refresh), body);
  const num = (v, digits = 2) => (v === null || v === undefined ? null : Number(v).toFixed(digits));
  const pct = (v) => (v === null || v === undefined ? null : Math.round(v * 100) + "%");

  // value === null -> "withheld" (insufficient data) or "—" (not defined), with the sample size beside it
  function metric(label, value, n, sufficient, note) {
    const shown = value !== null ? el("div", { class: "fs-4 fw-semibold" }, value)
      : el("div", { class: "fs-6 fw-semibold text-secondary" }, sufficient === false ? "Insufficient data" : "—");
    return el("div", { class: "col-6 col-md-3" }, el("div", { class: "border rounded p-2 h-100" },
      el("div", { class: "eyebrow" }, label), shown, el("div", { class: "small text-secondary" }, n), note ? el("div", { class: "small text-secondary" }, note) : null));
  }
  const section = (title, ...children) => el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, title), ...children));
  const defn = (t) => el("p", { class: "small text-secondary mt-2 mb-0" }, t);

  async function load() {
    body.replaceChildren(DLE.skeleton(5));
    const r = await DLE.api("/api/evaluation/report");
    if (!r.ok) { body.replaceChildren(DLE.errorState(r.data.error, load)); return; }
    const d = r.data;
    const rk = d.ranking, p = d.paths, ex = d.explanations, ag = d.agreement, al = d.alignment;
    const thr = al.threshold_set;
    body.replaceChildren(...[
      d.sample_data_present ? el("div", { class: "alert alert-warning small" }, "Sample data is loaded. Figures that include SAMPLE DATA records only show that the calculation works; they say nothing about real performance.") : null,
      el("p", { class: "small text-secondary" }, `${d.note} Minimum sample for a metric: ${d.min_samples}. Generated ${DLE.when(d.generated_at)}.`),
      section("NPTEL matching (precision / recall / F1)",
        el("div", { class: "row g-2" },
          metric("Labelled pairs", String(al.labelled_pairs), `${al.usable_pairs} usable (ties excluded), minimum ${al.min_pairs}`),
          metric("Thresholds", thr ? thr.calibration : null, thr ? `set #${thr.id}` : "no active set"),
          metric("F1 at 'partial'", thr && thr.f1_at_partial !== null ? num(thr.f1_at_partial, 3) : null,
            thr && thr.evaluated_on ? `on ${thr.evaluated_on} pairs` : "not evaluated yet", thr && thr.calibration === "evaluated")),
        defn(al.definition)),
      section(`Recommendation ranking (P@${rk.k}, NDCG@${rk.k})`,
        el("div", { class: "row g-2" },
          metric(`Precision@${rk.k}`, num(rk.precision_at_k, 3), `${rk.judged_items} judged in ${DLE.plural(rk.runs, "run")}`, rk.sufficient),
          metric(`NDCG@${rk.k}`, num(rk.ndcg_at_k, 3), `${DLE.plural(rk.runs_with_ndcg, "run")} with a relevant item`, rk.sufficient),
          metric("Unjudged", String(rk.unjudged_items), "recommended courses without feedback in those runs")),
        defn(rk.definition)),
      section("Learning-path feasibility",
        el("div", { class: "row g-2" },
          metric("Feasible", pct(p.feasible_share), `of ${DLE.plural(p.non_empty, "non-empty path")}`),
          metric("Feasible incl. unknowns", pct(p.feasible_or_unknown_share), `${p.by_status.feasible_with_unknowns || 0} with unknowns`),
          metric("Infeasible", pct(p.infeasible_share), `${DLE.plural(p.by_status.infeasible || 0, "path")}`),
          metric("Empty", String(p.by_status.empty || 0), "nothing recommended")),
        Object.keys(p.issues).length ? el("p", { class: "small mt-2 mb-0" }, el("strong", {}, "Issues (students affected): "),
          Object.entries(p.issues).map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`).join(" · ")) : null,
        defn(p.definition)),
      section("Explanation quality",
        el("div", { class: "row g-2" },
          metric("Mean rating (1–5)", num(ex.mean), `${DLE.plural(ex.ratings, "rating")}`, ex.sufficient),
          metric("Median", ex.median === null ? null : String(ex.median), `minimum ${ex.min_ratings}`, ex.sufficient),
          metric("Students", num(ex.by_role.student.mean), `${DLE.plural(ex.by_role.student.n, "rating")}`, ex.by_role.student.n >= d.min_samples),
          metric("Faculty", num(ex.by_role.faculty.mean), `${DLE.plural(ex.by_role.faculty.n, "rating")}`, ex.by_role.faculty.n >= d.min_samples)),
        el("p", { class: "small mt-2 mb-0" }, el("strong", {}, "Distribution: "),
          Object.entries(ex.distribution).map(([k, v]) => `rated ${k}: ${v}`).join(" · ")),
        defn(ex.definition)),
      section("Agreement with faculty",
        el("div", { class: "row g-2" },
          metric("Acceptance rate", pct(ag.system_vs_faculty.acceptance_rate),
            `${ag.system_vs_faculty.judged} judged, ${ag.system_vs_faculty.conflicting} conflicting`, ag.system_vs_faculty.sufficient),
          metric("Kappa: feedback", num(ag.faculty_feedback_kappa.kappa, 3), `${DLE.plural(ag.faculty_feedback_kappa.rater_pairs, "rater pair")}`, ag.faculty_feedback_kappa.sufficient),
          metric("Kappa: matching labels", num(ag.alignment_label_kappa.kappa, 3), `${DLE.plural(ag.alignment_label_kappa.rater_pairs, "rater pair")}`, ag.alignment_label_kappa.sufficient)),
        defn(ag.definition)),
    ].filter(Boolean));
  }
  refresh.addEventListener("click", load);
  load();
});
