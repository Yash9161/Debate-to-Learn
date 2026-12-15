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
    DLE.scrollRegion(el("table", { class: "table table-sm align-middle mb-0" },
      el("thead", {}, el("tr", {}, ["Active", "Strong", "Partial", "Weak", "Calibration", "F1 @ partial", "Labelled pairs", "Created", "Note"].map((h) => el("th", {}, h)))),
      thrTable)))));

  async function loadThresholds() {
    const r = await DLE.api("/api/config/thresholds");
    if (!r.ok) { setAlert(thrMsg, "danger", r.data.error); return; }
    thrTable.replaceChildren(...r.data.items.map((t) => el("tr", {},
      el("td", {}, t.active ? el("span", { class: "badge text-bg-success" }, "active") : ""),
      el("td", {}, String(t.strong)), el("td", {}, String(t.partial)), el("td", {}, String(t.weak)),
      el("td", {}, t.calibration === "evaluated" ? "evaluated" : el("span", { class: "text-warning-emphasis" }, "uncalibrated")),
      el("td", {}, t.eval_f1 === null ? "—" : String(t.eval_f1)), el("td", {}, fmt(t.eval_n)),
      el("td", { class: "small" }, `${DLE.when(t.created_at, { time: false })} ${t.created_by_name ? "· " + t.created_by_name : ""}`),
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
      `${DLE.plural(d.n_pairs, "labelled pair")} usable (${d.positives} relevant), ${d.excluded_ties} excluded for tied labels. Minimum for metrics: ${d.min_pairs}.`);
    if (!d.sufficient) {
      evalBody.replaceChildren(facts, el("div", { class: "alert alert-warning" },
        `Insufficient labels: precision, recall and F1 are not shown until faculty have labelled at least ${d.min_pairs} pairs. ` +
        "Faculty label matches on the NPTEL matching page."), el("p", { class: "small text-secondary" }, d.definition));
      return;
    }
    const pct = (x) => (x === null ? "undefined" : (x * 100).toFixed(1) + "%");
    evalBody.replaceChildren(facts,
      DLE.scrollRegion(el("table", { class: "table table-sm" },
        el("thead", {}, el("tr", {}, ["Cut-off", "Cosine ≥", "Precision", "Recall", "F1", "TP", "FP", "FN", "TN"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ["strong", "partial", "weak"].map((k) => { const m = d.metrics[k]; return el("tr", {},
          el("td", {}, k), el("td", {}, String(m.cutoff)), el("td", {}, pct(m.precision)), el("td", {}, pct(m.recall)),
          el("td", {}, m.f1 === null ? "undefined" : m.f1.toFixed(3)), el("td", {}, String(m.tp)), el("td", {}, String(m.fp)),
          el("td", {}, String(m.fn)), el("td", {}, String(m.tn))); })))),
      el("p", { class: "small text-secondary" }, d.definition));
    loadThresholds();
  });

  // The v1 weight sets and v1 feedback-based weight updates were removed with the v1 engine (migration 026).
  // The six v2 ranking weights are edited under Advanced → Settings.
  page.append(el("p", { class: "small text-secondary" }, "Ranking weights for the six reasons are under ",
    el("a", { href: "/admin/advanced.html" }, "Advanced settings"), "."));
});
