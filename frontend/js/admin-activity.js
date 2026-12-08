// Admin activity log viewer. All rows come from /api/admin/audit-log.
(function () {
  const PAGE = 25;
  let offset = 0;
  let total = 0;

  const rows = document.getElementById("log-rows");
  const errorBox = document.getElementById("log-error");
  const actionSelect = document.getElementById("log-action");
  const prev = document.getElementById("log-prev");
  const next = document.getElementById("log-next");
  const range = document.getElementById("log-range");

  function cell(text) {
    const td = document.createElement("td");
    td.textContent = text == null ? "" : String(text);
    return td;
  }

  function fillActions(actions) {
    const current = actionSelect.value;
    actionSelect.length = 1;
    for (const a of actions) {
      const opt = document.createElement("option");
      opt.value = a;
      opt.textContent = a;
      actionSelect.append(opt);
    }
    actionSelect.value = actions.includes(current) ? current : "";
  }

  async function load() {
    errorBox.classList.add("d-none");
    const params = new URLSearchParams({ limit: PAGE, offset });
    if (actionSelect.value) params.set("action", actionSelect.value);
    const res = await DLE.api("/api/admin/audit-log?" + params.toString());
    if (!res.ok) {
      errorBox.textContent = (res.data && res.data.error) || "Could not load the activity log.";
      errorBox.classList.remove("d-none");
      return;
    }
    const data = res.data;
    total = data.total;
    fillActions(data.actions);
    rows.replaceChildren();
    if (data.items.length === 0) {
      const tr = document.createElement("tr");
      const td = cell("No activity recorded.");
      td.colSpan = 5;
      td.className = "text-secondary";
      tr.append(td);
      rows.append(tr);
    }
    for (const item of data.items) {
      const tr = document.createElement("tr");
      const who = item.username ? item.username + " (" + item.role + ")" : "—";
      tr.append(cell(item.created_at), cell(item.action), cell(who),
        cell(item.details ? JSON.stringify(item.details) : ""), cell(item.ip_address));
      rows.append(tr);
    }
    const end = Math.min(offset + data.items.length, total);
    range.textContent = total ? `${offset + 1}–${end} of ${total}` : "0 entries";
    prev.disabled = offset === 0;
    next.disabled = end >= total;
  }

  DLE.initShell("admin").then(() => {
    document.getElementById("log-refresh").addEventListener("click", load);
    actionSelect.addEventListener("change", () => { offset = 0; load(); });
    prev.addEventListener("click", () => { offset = Math.max(0, offset - PAGE); load(); });
    next.addEventListener("click", () => { if (offset + PAGE < total) { offset += PAGE; load(); } });
    load();
  });
})();
