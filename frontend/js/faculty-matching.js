// Faculty: run semantic matching for an approved syllabus version and label matches.
DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const BAND = { strong: "text-bg-success", partial: "text-bg-info", weak: "text-bg-warning", none: "text-bg-secondary" };
  const SHOW = 3;   // matches shown per topic before "more"
  const LABELS = [["match", "Match", "btn-outline-success"], ["partial", "Partial", "btn-outline-primary"], ["no_match", "No match", "btn-outline-danger"]];

  const select = el("select", { class: "form-select", id: "mt-version" });
  const runBtn = el("button", { class: "btn btn-primary", type: "button" }, "Run matching");
  const onlyBand = el("select", { class: "form-select form-select-sm" },
    el("option", { value: "weak" }, "At or above 'weak'"), el("option", { value: "all" }, "All stored matches"));
  const status = el("div");
  const results = el("div");

  page.append(el("div", { class: "row g-2 align-items-end mb-2" },
      el("div", { class: "col-md-7" }, DLE.field({ label: "Approved syllabus version", input: select, cls: "mb-0" })),
      el("div", { class: "col-md-5" }, runBtn)),
    el("p", { class: "small text-secondary mb-3" },
      "Similarity is evidence that two texts are about related things, not proof that a module covers the topic. " +
      "Label the matches you are sure about; only labelled matches are used as ground truth."),
    status, results);

  const vres = await DLE.api("/api/alignment/versions");
  if (!vres.ok) { status.replaceChildren(DLE.errorState(vres.data.error, () => location.reload())); return; }
  if (!vres.data.items.length) {
    results.replaceChildren(DLE.emptyState("No approved syllabus versions yet", "Approve a syllabus on the Syllabi page first.",
      el("a", { class: "btn btn-sm btn-outline-secondary", href: "/faculty/syllabi.html" }, "Go to Syllabi")));
    runBtn.disabled = true;
    return;
  }
  for (const v of vres.data.items) {
    select.append(el("option", { value: v.id },
      `${v.course_code} – ${v.course_title} · ${v.version_label}${v.is_sample ? " (sample)" : ""} · ${v.last_run_at ? "matched " + DLE.when(v.last_run_at, { time: false }) : "not matched yet"}`));
  }
  const wanted = new URLSearchParams(window.location.search).get("version");
  if (wanted && [...select.options].some((o) => o.value === wanted)) select.value = wanted;

  let data = null;

  async function load() {
    setAlert(status, null, "");
    results.replaceChildren(DLE.skeleton(6));
    const res = await DLE.api(`/api/alignment?version_id=${select.value}`);
    if (!res.ok) { results.replaceChildren(DLE.errorState(res.data.error, load)); return; }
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
      ? `${m.course_title}${m.week_no ? " · week " + m.week_no : ""}`
      : (m.external_id || "Course description");
    const others = Object.entries(m.label_counts || {}).map(([k, n]) => `${k.replace("_", " ")}: ${n}`).join(", ");
    return el("li", { class: "d-flex flex-wrap align-items-start gap-2 py-2 border-top" },
      el("div", { class: "d-flex align-items-center gap-2", style: null },
        el("span", { class: `badge badge-status ${BAND[m.band]}`, title: "Band from this run's thresholds" }, m.band),
        el("span", { class: "small text-secondary", title: "Cosine similarity" }, m.cosine.toFixed(2))),
      el("div", { class: "flex-grow-1 min-w-0" }, el("div", {}, m.title, m.is_sample ? sampleBadge() : null),
        el("div", { class: "small text-secondary" }, sub), others ? el("div", { class: "small text-secondary" }, "Labels so far: " + others) : null),
      labelButtons(topic, m));
  }

  function matchList(topic, items) {
    if (!items.length) return el("p", { class: "small text-secondary mb-0" }, "Nothing at or above the weak threshold.");
    const first = el("ul", { class: "list-unstyled mb-0" }, items.slice(0, SHOW).map((m) => matchRow(topic, m)));
    if (items.length <= SHOW) return first;
    return el("div", {}, first, el("details", {}, el("summary", { class: "small py-1" }, `${DLE.plural(items.length - SHOW, "more match", "more matches")}`),
      el("ul", { class: "list-unstyled mb-0" }, items.slice(SHOW).map((m) => matchRow(topic, m)))));
  }

  function render() {
    results.replaceChildren();
    if (!data.run) {
      results.append(DLE.emptyState("This version has not been matched yet", "Run matching to find the closest NPTEL modules and courses for each topic."));
      return;
    }
    const r = data.run;
    const thr = r.thresholds;
    const all = onlyBand.value === "all";
    const keep = (m) => all || m.band !== "none";
    results.append(
      el("div", { class: "d-flex flex-wrap align-items-end gap-2 mb-3" },
        el("p", { class: "small text-secondary mb-0 flex-grow-1" },
          `Run ${DLE.when(r.created_at)} by ${r.created_by_name || "—"} · model ${r.model_name} · bands: strong ≥ ${thr.strong}, partial ≥ ${thr.partial}, weak ≥ ${thr.weak} `,
          el("span", { class: `badge badge-status ${thr.calibration === "evaluated" ? "text-bg-success" : "text-bg-warning"}` },
            thr.calibration === "evaluated" ? "evaluated" : "uncalibrated"),
          data.version.is_sample ? " · sample syllabus, so sample NPTEL data is included" : ""),
        el("div", {}, DLE.field({ label: "Show", input: onlyBand, cls: "mb-0" }))));
    const panel = el("div", { class: "card" });
    data.topics.forEach((t, i) => {
      const mods = t.matches.nptel_module.filter(keep);
      const courses = t.matches.nptel_course.filter(keep);
      panel.append(el("section", { class: `card-body ${i ? "border-top" : ""}`, "aria-label": t.text },
        el("div", { class: "small text-secondary" }, t.unit_no ? `Unit ${t.unit_no}${t.unit_title ? " – " + t.unit_title : ""}` : "No unit"),
        el("h2", { class: "h6 mb-1" }, t.text),
        el("h3", { class: "small fw-semibold text-secondary mt-2 mb-0" }, "Closest weekly modules"),
        matchList(t, mods),
        courses.length ? el("details", { class: "mt-1" }, el("summary", { class: "small py-1" }, `Course-level matches (${courses.length})`),
          el("ul", { class: "list-unstyled mb-0" }, courses.map((m) => matchRow(t, m)))) : null));
    });
    results.append(panel);
  }

  runBtn.addEventListener("click", async () => {
    setAlert(status, null, "");
    const res = await DLE.busy(runBtn, () => DLE.api("/api/alignment/run", { method: "POST", body: { version_id: Number(select.value) } }),
      "Matching… (can take a few minutes)");
    if (!res.ok) {
      status.replaceChildren(DLE.errorState(res.data.error + (res.data.how_to_fix ? " " + res.data.how_to_fix : "")));
      return;
    }
    DLE.toast("Matching finished.");
    const opt = select.selectedOptions[0];
    opt.textContent = opt.textContent.replace(/ · (not matched yet|matched .+)$/, ` · matched ${DLE.when(res.data.run.created_at, { time: false })}`);
    data = res.data; render();
  });
  select.addEventListener("change", () => {
    history.replaceState(null, "", `?version=${select.value}`);
    load();
  });
  onlyBand.addEventListener("change", render);
  load();
});
