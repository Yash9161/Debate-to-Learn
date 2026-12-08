// Faculty: run semantic matching for an approved syllabus version and label matches.
DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const BAND = { strong: "text-bg-success", partial: "text-bg-primary", weak: "text-bg-warning", none: "text-bg-light border" };
  const LABELS = [["match", "Match", "btn-outline-success"], ["partial", "Partial", "btn-outline-primary"], ["no_match", "No match", "btn-outline-danger"]];

  const select = el("select", { class: "form-select", id: "mt-version" });
  const runBtn = el("button", { class: "btn btn-primary", type: "button" }, "Run matching");
  const onlyBand = el("select", { class: "form-select form-select-sm", "aria-label": "Show" },
    el("option", { value: "all" }, "Show all stored matches"), el("option", { value: "weak" }, "Hide below 'weak'"));
  const status = el("div");
  const results = el("div");

  page.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
    el("div", { class: "row g-2 align-items-end" },
      el("div", { class: "col-md-7" }, el("label", { class: "form-label", for: "mt-version" }, "Approved syllabus version"), select),
      el("div", { class: "col-md-5 d-flex gap-2" }, runBtn)),
    el("div", { class: "alert alert-info small mt-3 mb-0" },
      "A similarity score shows that two texts are about related things. It is evidence, not proof that an NPTEL module " +
      "covers the topic. Label the matches you are sure about; unlabelled matches are not used as ground truth."))),
    status, results);

  const vres = await DLE.api("/api/alignment/versions");
  if (!vres.ok) { setAlert(status, "danger", vres.data.error); return; }
  if (!vres.data.items.length) {
    setAlert(status, "info", "No approved syllabus versions yet. Approve a syllabus on the Syllabi page first.");
    runBtn.disabled = true;
    return;
  }
  for (const v of vres.data.items) {
    select.append(el("option", { value: v.id },
      `${v.course_code} – ${v.course_title} · ${v.version_label}${v.is_sample ? " (sample)" : ""} · ${v.last_run_at ? "matched " + v.last_run_at.slice(0, 10) : "not matched yet"}`));
  }
  const wanted = new URLSearchParams(window.location.search).get("version");
  if (wanted && [...select.options].some((o) => o.value === wanted)) select.value = wanted;

  let data = null;

  async function load() {
    setAlert(status, null, "");
    results.replaceChildren(el("p", { class: "text-secondary" }, "Loading…"));
    const res = await DLE.api(`/api/alignment?version_id=${select.value}`);
    if (!res.ok) { setAlert(status, "danger", res.data.error); results.replaceChildren(); return; }
    data = res.data;
    render();
  }

  function labelButtons(topic, m) {
    const group = el("div", { class: "btn-group btn-group-sm", role: "group", "aria-label": "Label this match" });
    for (const [value, text, cls] of LABELS) {
      const active = m.my_label === value;
      const b = el("button", { type: "button", class: `btn ${active ? cls.replace("outline-", "") : cls}`, "aria-pressed": String(active) }, text);
      b.addEventListener("click", async () => {
        const body = { topic_id: topic.topic_id, target_type: m.target_type, target_id: m.target_id };
        const res = active
          ? await DLE.api("/api/alignment/labels", { method: "DELETE", body })
          : await DLE.api("/api/alignment/labels", { method: "PUT", body: { ...body, label: value } });
        if (!res.ok) { DLE.toast(res.data.error, "danger"); return; }
        m.my_label = active ? null : value;
        group.replaceWith(labelButtons(topic, m));
      });
      group.append(b);
    }
    return group;
  }

  function matchRow(topic, m) {
    const sub = m.target_type === "nptel_module"
      ? `${m.course_title}${m.week_no ? " · week " + m.week_no : ""}${m.topics_text ? " · " + m.topics_text : ""}`
      : (m.external_id || "NPTEL course");
    const others = Object.entries(m.label_counts || {}).map(([k, n]) => `${k.replace("_", " ")}: ${n}`).join(", ");
    return el("li", { class: "list-group-item d-flex flex-wrap align-items-center gap-2" },
      el("span", { class: `badge badge-status ${BAND[m.band]}`, title: "Band from the thresholds used in this run" }, m.band),
      el("span", { class: "font-monospace small", title: "Cosine similarity" }, m.cosine.toFixed(2)),
      el("div", { class: "flex-grow-1" }, el("div", {}, m.title, m.is_sample ? sampleBadge() : null),
        el("div", { class: "small text-secondary" }, sub), others ? el("div", { class: "small text-secondary" }, "All labels: " + others) : null),
      labelButtons(topic, m));
  }

  function render() {
    results.replaceChildren();
    if (!data.run) {
      results.append(el("div", { class: "alert alert-secondary" }, "This version has not been matched yet. Click Run matching."));
      return;
    }
    const r = data.run;
    const thr = r.thresholds;
    results.append(el("div", { class: "small text-secondary mb-3" },
      `Run ${r.created_at.replace("T", " ").slice(0, 16)} UTC by ${r.created_by_name || "—"} · model ${r.model_name} · ` +
      `bands: strong ≥ ${thr.strong}, partial ≥ ${thr.partial}, weak ≥ ${thr.weak} (${thr.calibration === "evaluated" ? "evaluated" : "uncalibrated – not yet checked against labels"})`,
      data.version.is_sample ? el("div", {}, "This is a sample syllabus, so it is matched against sample NPTEL data too.") : null));
    const hideNone = onlyBand.value === "weak";
    results.append(el("div", { class: "d-flex justify-content-end mb-2" }, onlyBand));
    for (const t of data.topics) {
      const mods = t.matches.nptel_module.filter((m) => !hideNone || m.band !== "none");
      const courses = t.matches.nptel_course.filter((m) => !hideNone || m.band !== "none");
      results.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("div", { class: "small text-secondary" }, t.unit_no ? `Unit ${t.unit_no}${t.unit_title ? " – " + t.unit_title : ""}` : "No unit"),
        el("h2", { class: "h6 mb-2" }, t.text),
        el("div", { class: "small fw-semibold text-secondary text-uppercase mt-2" }, "Closest NPTEL modules"),
        mods.length ? el("ul", { class: "list-group list-group-flush" }, mods.map((m) => matchRow(t, m)))
          : el("p", { class: "small text-secondary mb-0" }, "No module at or above the weak threshold."),
        el("details", { class: "mt-2" }, el("summary", { class: "small" }, `Closest NPTEL courses (${courses.length})`),
          courses.length ? el("ul", { class: "list-group list-group-flush mt-1" }, courses.map((m) => matchRow(t, m)))
            : el("p", { class: "small text-secondary mb-0" }, "None.")))));
    }
  }

  runBtn.addEventListener("click", async () => {
    runBtn.disabled = true; runBtn.textContent = "Matching… (the first run loads the model, ~10 s)";
    const res = await DLE.api("/api/alignment/run", { method: "POST", body: { version_id: Number(select.value) } });
    runBtn.disabled = false; runBtn.textContent = "Run matching";
    if (!res.ok) {
      setAlert(status, "danger", res.data.error + (res.data.how_to_fix ? " " + res.data.how_to_fix : ""));
      return;
    }
    DLE.toast("Matching finished.");
    const opt = select.selectedOptions[0];
    opt.textContent = opt.textContent.replace(/ · (not matched yet|matched \d{4}-\d{2}-\d{2})$/, ` · matched ${res.data.run.created_at.slice(0, 10)}`);
    data = res.data; render();
  });
  select.addEventListener("change", () => {
    history.replaceState(null, "", `?version=${select.value}`);
    load();
  });
  onlyBand.addEventListener("change", render);
  load();
});
