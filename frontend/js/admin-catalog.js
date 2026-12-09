DLE.initShell("admin").then(() => {
  const { el, setAlert, fmt } = DLE;
  const page = document.getElementById("page");
  const msg = el("div");
  const sourcesBox = el("div", { class: "row g-3 mb-4" });
  const runsBody = el("tbody");
  const RUN = { running: "text-bg-info", completed: "text-bg-success", partial: "text-bg-warning", failed: "text-bg-danger" };
  const when = (t) => (t ? String(t).replace("T", " ").slice(0, 16) + " UTC" : "—");

  // settings form
  const S = {
    refresh_days: el("input", { class: "form-control form-control-sm", type: "number", min: 0, max: 365, id: "cs-refresh" }),
    request_delay_seconds: el("input", { class: "form-control form-control-sm", type: "number", min: 1, max: 60, step: "0.5", id: "cs-delay" }),
    details_max_age_days: el("input", { class: "form-control form-control-sm", type: "number", min: 1, max: 365, id: "cs-age" }),
    max_detail_pages_per_run: el("input", { class: "form-control form-control-sm", type: "number", min: 0, id: "cs-max" }),
  };
  const srcChecks = {};
  const saveBtn = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Save settings");
  const excludedList = el("ul", { class: "small mb-0" });
  const note = el("p", { class: "small text-secondary" });

  page.append(msg, note, sourcesBox,
    el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
      el("h2", { class: "h5" }, "Settings"),
      el("div", { class: "row g-2 align-items-end" },
        el("div", { class: "col-6 col-md-3" }, el("label", { class: "form-label small", for: "cs-refresh" }, "Collect again every (days, 0 = only by hand)"), S.refresh_days),
        el("div", { class: "col-6 col-md-3" }, el("label", { class: "form-label small", for: "cs-delay" }, "Pause between requests (s, ≥ 1)"), S.request_delay_seconds),
        el("div", { class: "col-6 col-md-3" }, el("label", { class: "form-label small", for: "cs-age" }, "Re-read course pages after (days)"), S.details_max_age_days),
        el("div", { class: "col-6 col-md-3" }, el("label", { class: "form-label small", for: "cs-max" }, "Course pages per collection (0 = all)"), S.max_detail_pages_per_run)),
      el("div", { class: "d-flex flex-wrap gap-3 align-items-center mt-3" }, el("span", { class: "small fw-semibold" }, "Sources:"),
        ...["nptel", "ocw"].map((k) => {
          srcChecks[k] = el("input", { class: "form-check-input", type: "checkbox", id: `cs-src-${k}` });
          return el("div", { class: "form-check" }, srcChecks[k], el("label", { class: "form-check-label", for: `cs-src-${k}` }, k === "nptel" ? "NPTEL" : "MIT OpenCourseWare"));
        }), saveBtn),
      el("p", { class: "small text-secondary mt-2 mb-0" }, "Scheduled collection runs only while the app is running (it checks once an hour). Set CATALOG_SCHEDULER=0 in .env to switch the schedule off completely."))),
    el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
      el("h2", { class: "h5" }, "Recent collections"),
      el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
        el("thead", {}, el("tr", {}, ["#", "Source", "Started", "Status", "Courses (new / updated)", "Pages", "Message"].map((h) => el("th", {}, h)))),
        runsBody)))),
    el("section", { class: "card" }, el("div", { class: "card-body" },
      el("h2", { class: "h5" }, "Sites not collected, and why"), excludedList)));

  function sourceCard(s) {
    const r = s.last_run;
    const running = r && r.status === "running";
    const go = el("button", { class: "btn btn-sm btn-primary", type: "button", disabled: running || !s.enabled }, running ? "Collecting…" : "Collect now");
    go.addEventListener("click", async () => {
      go.disabled = true;
      const res = await DLE.api("/api/catalog/collect", { method: "POST", body: { source: s.key } });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); go.disabled = false; return; }
      DLE.toast(`${s.label}: collection started. It continues in the background; this page updates by itself.`);
      render(res.data.status);
    });
    const stop = running ? el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, "Stop") : null;
    if (stop) stop.addEventListener("click", async () => {
      const res = await DLE.api(`/api/catalog/runs/${r.id}/stop`, { method: "POST" });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      DLE.toast("Stopping after the current page…");
      render(res.data);
    });
    return el("div", { class: "col-md-6" }, el("section", { class: "card h-100" }, el("div", { class: "card-body" },
      el("div", { class: "d-flex align-items-start gap-2" },
        el("div", { class: "flex-grow-1" }, el("h2", { class: "h5 mb-0" }, s.label),
          el("a", { href: `https://${s.site}`, target: "_blank", rel: "noopener noreferrer", class: "small" }, s.site + " ↗")),
        s.enabled ? el("span", { class: "badge text-bg-success" }, "enabled") : el("span", { class: "badge text-bg-secondary" }, "disabled")),
      el("div", { class: "row g-2 my-2" }, ...[["Courses", s.courses], ["Course pages read", s.with_details],
        [s.has_outline ? "Weekly modules" : "Hidden", s.has_outline ? s.modules : s.hidden]].map(([l, v]) =>
        el("div", { class: "col-4" }, el("div", { class: "eyebrow" }, l), el("div", { class: "fs-5 fw-semibold" }, String(v ?? 0))))),
      el("p", { class: "small mb-1" }, r ? [`Last collection: `, el("span", { class: `badge badge-status ${RUN[r.status]}` }, r.status),
        ` ${when(r.finished_at || r.started_at)}`, r.status === "running" ? ` · ${r.pages_fetched} pages so far` : ""] : "Not collected yet."),
      r && r.message ? el("p", { class: "small text-secondary mb-1" }, r.message) : null,
      el("p", { class: "small text-secondary mb-2" }, `Licence: ${s.licence}. Why it may be collected: ${s.basis}`),
      el("div", { class: "d-flex gap-2" }, go, stop))));
  }

  let poll = null;
  function render(d) {
    note.textContent = d.note;
    sourcesBox.replaceChildren(...d.sources.map(sourceCard));
    for (const [k, inp] of Object.entries(S)) inp.value = d.settings[k];
    for (const k of Object.keys(srcChecks)) srcChecks[k].checked = d.settings.sources_enabled.includes(k);
    excludedList.replaceChildren(...d.excluded.map((e) => el("li", {}, el("strong", {}, e.name + ": "), e.reason)));
    runsBody.replaceChildren(...(d.runs.length ? d.runs.map((r) => el("tr", {},
      el("td", {}, String(r.id)), el("td", {}, r.source), el("td", { class: "small" }, `${when(r.started_at)} · ${r.trigger}${r.started_by_name ? " · " + r.started_by_name : ""}`),
      el("td", {}, el("span", { class: `badge badge-status ${RUN[r.status]}` }, r.status)),
      el("td", {}, `${r.courses_added} / ${r.courses_updated}`), el("td", {}, String(r.pages_fetched)),
      el("td", { class: "small" }, fmt(r.message), r.errors.length ? el("details", {}, el("summary", {}, `${r.errors.length} error(s)`),
        el("ul", { class: "mb-0" }, r.errors.map((e) => el("li", {}, `${e.url}: ${e.reason}`)))) : null)))
      : [el("tr", {}, el("td", { colspan: 7, class: "text-secondary" }, "No collections yet."))]));
    const anyRunning = d.sources.some((s) => s.last_run && s.last_run.status === "running");
    clearTimeout(poll);
    if (anyRunning) poll = setTimeout(load, 5000);
  }
  async function load() {
    const r = await DLE.api("/api/catalog/status");
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    render(r.data);
  }
  saveBtn.addEventListener("click", async () => {
    const body = Object.fromEntries(Object.entries(S).map(([k, i]) => [k, i.value]));
    body.sources_enabled = Object.keys(srcChecks).filter((k) => srcChecks[k].checked);
    const r = await DLE.api("/api/catalog/settings", { method: "POST", body });
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    setAlert(msg, null, "");
    DLE.toast("Catalogue settings saved.");
    render(r.data);
  });
  load();
});
