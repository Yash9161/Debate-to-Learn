// Admin: embedding model status, similarity thresholds, evaluation against faculty labels.
DLE.initShell("admin").then(async () => {
  const { el, setAlert, fmt } = DLE;
  const page = document.getElementById("page");

  // ---------------------------------------------------------------- model
  const modelBody = el("div");
  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Embedding model"), modelBody)));

  function renderModel(s) {
    const cls = { ready: "text-bg-success", not_loaded: "text-bg-secondary", unavailable: "text-bg-danger" }[s.state];
    const load = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, s.state === "ready" ? "Loaded" : "Load now");
    load.disabled = s.state === "ready";
    load.addEventListener("click", async () => {
      load.disabled = true; load.textContent = "Loading… (about 10 seconds)";
      const r = await DLE.api("/api/system/model/load", { method: "POST" });
      renderModel(r.data);
    });
    modelBody.replaceChildren(
      el("div", { class: "d-flex flex-wrap align-items-center gap-2" },
        el("span", { class: `badge badge-status ${cls}` }, s.state.replace("_", " ")),
        el("span", {}, s.model_name), el("span", { class: "text-secondary small" }, `folder models/${s.model_dir} · files ${s.files_present ? "present" : "missing"} · download ${s.download_allowed ? "allowed" : "off"}`),
        el("span", { class: "ms-auto" }, load)),
      s.state === "not_loaded" ? el("p", { class: "small text-secondary mt-2 mb-0" }, "The model loads on first use (or click Load now). It runs locally on the CPU; no data leaves this computer.") : "",
      s.reason ? el("div", { class: "alert alert-danger small mt-2 mb-0" }, s.reason, el("br"), s.how_to_fix || "") : "");
  }
  const ms = await DLE.api("/api/system/model-status");
  if (ms.ok) renderModel(ms.data); else setAlert(modelBody, "danger", ms.data.error);

  // ---------------------------------------------------------------- thresholds
  const thrMsg = el("div");
  const thrTable = el("tbody");
  const inputs = Object.fromEntries(["strong", "partial", "weak"].map((k) => [k, el("input", {
    class: "form-control form-control-sm", type: "number", step: "0.01", min: 0, max: 1, id: `th-${k}` })]));
  const note = el("input", { class: "form-control form-control-sm", id: "th-note", maxlength: 500, placeholder: "Why the change (optional)" });
  const save = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Save as new active thresholds");
  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Similarity thresholds"),
    el("p", { class: "small text-secondary" }, "Cosine similarity cut-offs for the strong / partial / weak bands. Each change is kept as a new version; " +
      "existing matching runs keep the thresholds they used. Re-run matching to apply new ones."),
    thrMsg,
    el("div", { class: "row g-2 align-items-end mb-3" },
      ...["strong", "partial", "weak"].map((k) => el("div", { class: "col-4 col-md-2" }, el("label", { class: "form-label small", for: `th-${k}` }, k), inputs[k])),
      el("div", { class: "col-md-4" }, el("label", { class: "form-label small", for: "th-note" }, "Note"), note),
      el("div", { class: "col-md-2" }, save)),
    el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
      el("thead", {}, el("tr", {}, ["", "Strong", "Partial", "Weak", "Calibration", "F1 @ partial", "Labelled pairs", "Created", "Note"].map((h) => el("th", {}, h)))),
      thrTable)))));

  async function loadThresholds() {
    const r = await DLE.api("/api/config/thresholds");
    if (!r.ok) { setAlert(thrMsg, "danger", r.data.error); return; }
    thrTable.replaceChildren(...r.data.items.map((t) => el("tr", {},
      el("td", {}, t.active ? el("span", { class: "badge text-bg-success" }, "active") : ""),
      el("td", {}, String(t.strong)), el("td", {}, String(t.partial)), el("td", {}, String(t.weak)),
      el("td", {}, t.calibration === "evaluated" ? "evaluated" : el("span", { class: "text-warning-emphasis" }, "uncalibrated")),
      el("td", {}, t.eval_f1 === null ? "—" : String(t.eval_f1)), el("td", {}, fmt(t.eval_n)),
      el("td", { class: "small" }, `${String(t.created_at).slice(0, 10)} ${t.created_by_name ? "· " + t.created_by_name : ""}`),
      el("td", { class: "small" }, fmt(t.note)))));
    const active = r.data.items.find((t) => t.active);
    if (active) for (const k of ["strong", "partial", "weak"]) inputs[k].value = active[k];
  }
  save.addEventListener("click", async () => {
    const r = await DLE.api("/api/config/thresholds", { method: "POST", body: {
      strong: inputs.strong.value, partial: inputs.partial.value, weak: inputs.weak.value, note: note.value } });
    if (!r.ok) { setAlert(thrMsg, "danger", r.data.error); return; }
    setAlert(thrMsg, null, ""); note.value = "";
    DLE.toast("New thresholds are active.");
    loadThresholds();
  });
  loadThresholds();

  // ---------------------------------------------------------------- evaluation
  const evalBody = el("div");
  const evalBtn = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Evaluate active thresholds");
  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("div", { class: "d-flex align-items-center mb-2" }, el("h2", { class: "h5 me-auto mb-0" }, "Evaluation against faculty labels"), evalBtn),
    evalBody)));

  evalBtn.addEventListener("click", async () => {
    evalBtn.disabled = true;
    const r = await DLE.api("/api/evaluation/alignment");
    evalBtn.disabled = false;
    if (!r.ok) { setAlert(evalBody, "danger", r.data.error + (r.data.how_to_fix ? " " + r.data.how_to_fix : "")); return; }
    const d = r.data;
    const facts = el("p", { class: "small" },
      `${d.n_pairs} labelled pair(s) usable (${d.positives} relevant), ${d.excluded_ties} excluded for tied labels. Minimum for metrics: ${d.min_pairs}.`);
    if (!d.sufficient) {
      evalBody.replaceChildren(facts, el("div", { class: "alert alert-warning" },
        `Insufficient labels: precision, recall and F1 are not shown until faculty have labelled at least ${d.min_pairs} pairs. ` +
        "Faculty label matches on the NPTEL matching page."), el("p", { class: "small text-secondary" }, d.definition));
      return;
    }
    const pct = (x) => (x === null ? "undefined" : (x * 100).toFixed(1) + "%");
    evalBody.replaceChildren(facts,
      el("div", { class: "table-responsive" }, el("table", { class: "table table-sm" },
        el("thead", {}, el("tr", {}, ["Cut-off", "Cosine ≥", "Precision", "Recall", "F1", "TP", "FP", "FN", "TN"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ["strong", "partial", "weak"].map((k) => { const m = d.metrics[k]; return el("tr", {},
          el("td", {}, k), el("td", {}, String(m.cutoff)), el("td", {}, pct(m.precision)), el("td", {}, pct(m.recall)),
          el("td", {}, m.f1 === null ? "undefined" : m.f1.toFixed(3)), el("td", {}, String(m.tp)), el("td", {}, String(m.fp)),
          el("td", {}, String(m.fn)), el("td", {}, String(m.tn))); })))),
      el("p", { class: "small text-secondary" }, d.definition));
    loadThresholds();
  });

  // ---------------------------------------------------------------- recommendation weights
  const W = [["coverage", "Gap coverage"], ["prereq_fit", "Prerequisite fit"], ["availability", "Availability"],
    ["freshness", "Data freshness"], ["faculty_priority", "Faculty priority"], ["redundancy_penalty", "Redundancy penalty"]];
  const wMsg = el("div");
  const wInputs = Object.fromEntries(W.map(([k]) => [k, el("input", { class: "form-control form-control-sm", type: "number",
    step: "0.05", min: 0, max: 10, id: `w-${k}` })]));
  const wNote = el("input", { class: "form-control form-control-sm", id: "w-note", maxlength: 500, placeholder: "Why the change (optional)" });
  const wSave = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Save as new active weights");
  const wTable = el("tbody");
  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Recommendation weights"),
    el("p", { class: "small text-secondary" }, "Weights of the heuristic recommendation score. The score divides by the sum of the five positive weights, " +
      "so only their ratios matter; redundancy is subtracted. Each change is kept as a new version and each recommendation run records the set it used."),
    wMsg,
    el("div", { class: "row g-2 align-items-end mb-3" },
      ...W.map(([k, l]) => el("div", { class: "col-6 col-md-2" }, el("label", { class: "form-label small", for: `w-${k}` }, l), wInputs[k])),
      el("div", { class: "col-md-8" }, el("label", { class: "form-label small", for: "w-note" }, "Note"), wNote),
      el("div", { class: "col-md-4" }, wSave)),
    el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
      el("thead", {}, el("tr", {}, ["", "#", ...W.map(([, l]) => l), "Source", "Created", "Note", ""].map((h) => el("th", {}, h)))), wTable)))));

  async function loadWeights() {
    const r = await DLE.api("/api/config/weights");
    if (!r.ok) { setAlert(wMsg, "danger", r.data.error); return; }
    wTable.replaceChildren(...r.data.items.map((w) => el("tr", {},
      el("td", {}, w.active ? el("span", { class: "badge text-bg-success" }, "active") : ""), el("td", {}, String(w.id)),
      ...W.map(([k]) => el("td", {}, String(w[k]))), el("td", {}, w.source),
      el("td", { class: "small" }, `${String(w.created_at).slice(0, 10)} ${w.created_by_name ? "· " + w.created_by_name : ""}`),
      el("td", { class: "small" }, fmt(w.note)),
      el("td", {}, w.active ? "" : activateBtn(w)))));
    const active = r.data.items.find((w) => w.active);
    if (active) for (const [k] of W) wInputs[k].value = active[k];
  }
  wSave.addEventListener("click", async () => {
    const body = Object.fromEntries(W.map(([k]) => [k, wInputs[k].value]));
    body.note = wNote.value;
    const r = await DLE.api("/api/config/weights", { method: "POST", body });
    if (!r.ok) { setAlert(wMsg, "danger", r.data.error); return; }
    setAlert(wMsg, null, ""); wNote.value = "";
    DLE.toast("New weights are active. Regenerate recommendations to apply them.");
    loadWeights();
  });
  function activateBtn(w) {
    const b = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Activate");
    b.addEventListener("click", async () => {
      if (!(await DLE.confirmDialog({ title: `Activate weight set #${w.id}?`, confirmLabel: "Activate", message: "New recommendation runs will use these weights. The current set is kept and can be re-activated later." }))) return;
      const r = await DLE.api(`/api/config/weights/${w.id}/activate`, { method: "POST" });
      if (!r.ok) { setAlert(wMsg, "danger", r.data.error); return; }
      DLE.toast(`Weight set #${w.id} is active. Regenerate recommendations to apply it.`);
      loadWeights(); loadFeedback();
    });
    return b;
  }
  loadWeights();

  // ---------------------------------------------------------------- feedback learning
  const fMsg = el("div");
  const fBody = el("div");
  const fEnabled = el("input", { class: "form-check-input", type: "checkbox", id: "fb-enabled" });
  const fMin = el("input", { class: "form-control form-control-sm", type: "number", min: 10, step: 1, id: "fb-min" });
  const fSave = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Save settings");
  const fApply = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Create weight set from feedback");
  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Faculty feedback and weight updates"),
    el("p", { class: "small text-secondary" }, "Faculty accept, reject or correct recommendations. Feedback is always stored. " +
      "Weights change only when you create a new set here, and only if updates are switched on, enough validated feedback exists " +
      "and it contains both accepted and rejected recommendations. Each update is bounded, logged and can be reverted by " +
      "activating an earlier weight set above."),
    fMsg,
    el("div", { class: "row g-2 align-items-end mb-3" },
      el("div", { class: "col-md-4" }, el("div", { class: "form-check" }, fEnabled,
        el("label", { class: "form-check-label", for: "fb-enabled" }, "Allow feedback-based weight updates"))),
      el("div", { class: "col-6 col-md-3" }, el("label", { class: "form-label small", for: "fb-min" }, "Minimum validated feedback (≥ 10)"), fMin),
      el("div", { class: "col-6 col-md-2" }, fSave)),
    fBody)));

  async function loadFeedback() {
    const r = await DLE.api("/api/feedback/summary");
    if (!r.ok) { setAlert(fMsg, "danger", r.data.error); return; }
    const d = r.data;
    fEnabled.checked = d.settings.learning_enabled;
    fMin.value = d.settings.min_sample_size;
    const p = d.proposal;
    const rowsEl = (p.changes || []).map((c) => el("tr", {}, el("td", {}, c.factor), el("td", {}, c.mean_accepted.toFixed(2)),
      el("td", {}, c.mean_rejected.toFixed(2)), el("td", {}, c.multiplier.toFixed(2)), el("td", {}, String(c.old)), el("td", {}, String(c.new))));
    fApply.disabled = !d.can_apply;
    fBody.replaceChildren(...[
      el("div", { class: "row g-2 mb-2" }, ...[["Feedback records", d.total], ["Accepted", d.by_decision.accept],
        ["Rejected", d.by_decision.reject], ["Corrected", d.by_decision.correct], ["Conflicting", d.conflicting],
        ["Validated, not yet used", d.validated_unused]].map(([l, v]) => el("div", { class: "col-6 col-md-2" },
        el("div", { class: "eyebrow" }, l), el("div", { class: "fs-5 fw-semibold" }, String(v))))),
      el("div", { class: d.can_apply ? "alert alert-info small" : "alert alert-secondary small" }, d.mode),
      rowsEl.length ? el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle" },
        el("caption", { class: "small" }, "Proposed change (mean factor value on accepted vs rejected recommendations)"),
        el("thead", {}, el("tr", {}, ["Factor", "Mean accepted", "Mean rejected", "Multiplier", "Current", "Proposed"].map((h) => el("th", {}, h)))),
        el("tbody", {}, rowsEl))) : null,
      el("div", { class: "d-flex flex-wrap gap-2 align-items-center" }, fApply,
        el("span", { class: "small text-secondary" }, `${d.learned_sets} weight set(s) learned from feedback so far.`)),
      el("p", { class: "small text-secondary mt-2 mb-0" }, d.definition)].filter(Boolean));
  }
  fSave.addEventListener("click", async () => {
    const r = await DLE.api("/api/feedback/learning/settings", { method: "POST",
      body: { learning_enabled: fEnabled.checked, min_sample_size: fMin.value } });
    if (!r.ok) { setAlert(fMsg, "danger", r.data.error); return; }
    setAlert(fMsg, null, "");
    DLE.toast("Feedback settings saved.");
    loadFeedback();
  });
  fApply.addEventListener("click", async () => {
    if (!(await DLE.confirmDialog({ title: "Create weights from feedback?", confirmLabel: "Create and activate", message: "A new weight set is created from validated faculty feedback and becomes active. The current set is kept and can be re-activated." }))) return;
    const r = await DLE.api("/api/feedback/learning/apply", { method: "POST" });
    if (!r.ok) { setAlert(fMsg, "danger", r.data.error); return; }
    DLE.toast(`Weight set #${r.data.id} created from feedback and activated. Regenerate recommendations to apply it.`);
    loadWeights(); loadFeedback();
  });
  loadFeedback();
});
