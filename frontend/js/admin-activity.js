// Admin home: Overview and Activity log tabs. All log rows come from /api/admin/audit-log.
(function () {
  const PAGE = 25;
  const { el, plural } = DLE;

  // "key: value" pairs instead of raw JSON; nested values are shortened.
  function details(obj) {
    if (!obj) return "";
    const entries = Object.entries(obj);
    if (!entries.length) return "";
    return el("dl", { class: "small mb-0 d-grid gap-0" }, entries.slice(0, 8).map(([k, v]) => el("div", {},
      el("dt", { class: "d-inline fw-normal text-secondary" }, k.replace(/_/g, " ") + ": "),
      el("dd", { class: "d-inline mb-0" }, typeof v === "object" && v !== null ? JSON.stringify(v).slice(0, 120) : String(v)))),
      entries.length > 8 ? el("div", { class: "text-secondary" }, `+${entries.length - 8} more`) : null);
  }

  function renderActivity(panel) {
    let offset = 0, total = 0;
    const actionSelect = el("select", { class: "form-select form-select-sm" }, el("option", { value: "" }, "All actions"));
    const refresh = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button" }, DLE.icon("arrow-clockwise"), "Refresh");
    const rows = el("tbody", { id: "log-rows" });
    const table = el("table", { class: "table table-sm align-middle mb-2 table-stack" },
      el("thead", {}, el("tr", {}, ["Time", "Action", "User", "Details", "IP"].map((h) => el("th", { scope: "col" }, h)))), rows);
    const prev = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button" }, "Previous");
    const next = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button" }, "Next");
    const range = el("span", { class: "small text-secondary", "aria-live": "polite" });
    panel.append(el("h2", { class: "visually-hidden" }, "Activity log"),
      el("div", { class: "d-flex flex-wrap align-items-end gap-2 mb-3" },
        el("div", {}, DLE.field({ label: "Action", input: actionSelect, cls: "mb-0" })), refresh),
      DLE.scrollRegion(table, "Activity log"),
      el("div", { class: "d-flex align-items-center gap-2" }, prev, next, range));

    async function load() {
      DLE.skeletonRows(rows, 5, 5);
      const params = new URLSearchParams({ limit: PAGE, offset });
      if (actionSelect.value) params.set("action", actionSelect.value);
      const res = await DLE.api("/api/admin/audit-log?" + params.toString());
      if (!res.ok) { DLE.tableMessage(rows, 5, DLE.errorState(res.data.error || "Could not load the activity log.", load)); return; }
      const data = res.data;
      total = data.total;
      const current = actionSelect.value;
      actionSelect.replaceChildren(el("option", { value: "" }, "All actions"), ...data.actions.map((a) => el("option", { value: a }, a.replace(/_/g, " "))));
      actionSelect.value = data.actions.includes(current) ? current : "";
      if (!data.items.length) DLE.tableMessage(rows, 5, DLE.emptyState("No activity recorded"));
      else rows.replaceChildren(...data.items.map((item) => el("tr", {},
        el("td", { class: "text-nowrap" }, DLE.timeEl(item.created_at)),
        el("td", {}, item.action.replace(/_/g, " ")),
        el("td", {}, item.username ? `${item.username} (${item.role})` : "—"),
        el("td", {}, details(item.details)),
        el("td", { class: "small text-secondary" }, item.ip_address || "—"))));
      DLE.labelCells(table);
      const end = Math.min(offset + data.items.length, total);
      range.textContent = total ? `${offset + 1}–${end} of ${plural(total, "entry", "entries")}` : "No entries";
      prev.disabled = offset === 0;
      next.disabled = end >= total;
    }
    refresh.addEventListener("click", () => DLE.busy(refresh, load));
    actionSelect.addEventListener("change", () => { offset = 0; load(); });
    prev.addEventListener("click", () => { offset = Math.max(0, offset - PAGE); load(); });
    next.addEventListener("click", () => { if (offset + PAGE < total) { offset += PAGE; load(); } });
    load();
  }

  DLE.initShell("admin").then(() => {
    const page = document.getElementById("page");
    const tabsApi = DLE.tabs([
      { id: "overview", label: "Overview", render: (p) => { const b = el("div"); p.append(el("h2", { class: "visually-hidden" }, "Overview"), b); DLE.renderAdminOverview(b); } },
      { id: "activity", label: "Activity log", render: renderActivity },
    ], { label: "Overview sections", initial: location.hash.slice(1), onChange: (id) => history.replaceState(null, "", id === "overview" ? location.pathname : `#${id}`) });
    page.append(tabsApi.node);
  });
})();
