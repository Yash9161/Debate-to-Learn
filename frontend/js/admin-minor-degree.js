// Minor Degree rules (admin): automatic mode. The active rule set is VTU's published Minor Degree criteria,
// added by migration 026 with their sources. There is no manual criteria form; rules are shown read-only.
DLE.initShell("admin").then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const msg = el("div");
  const list = el("div", { "aria-live": "polite" }, el("p", { class: "text-secondary" }, "Loading rules…"));
  // notifications: qualifying students are told in their Notifications tab (once per rule set)
  const notifyBtn = el("button", { class: "btn btn-primary", type: "button" }, DLE.icon("bell"), "Notify qualifying students now");
  const notifyMsg = el("div", { "aria-live": "polite" });
  notifyBtn.addEventListener("click", async () => {
    const r = await DLE.busy(notifyBtn, () => DLE.api("/api/minor-degree/notify", { method: "POST", body: {} }), "Checking…");
    if (!r.ok) { setAlert(notifyMsg, "danger", r.data.error); return; }
    const d = r.data;
    setAlert(notifyMsg, "success", d.rule_set === null ? "No rule set is active, so no one was checked."
      : `Checked ${DLE.plural(d.checked, "student")}: ${d.qualify} qualify. ${DLE.plural(d.sent, "new notification")} sent` +
        (d.qualify > d.sent ? ` (${d.qualify - d.sent} had already been told).` : "."));
  });
  page.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h6" }, "Telling students who qualify"),
    el("p", { class: "small text-secondary" }, "A student who meets every rule of the active set gets a notification in their Notifications tab. ",
      "It is sent by itself the next time they open the app, and only once per rule set. Press the button to check every student now."),
    notifyBtn, notifyMsg)), msg, list);

  let meta = null;
  async function act(url, ok) {
    const r = await DLE.api(url, { method: "POST", body: {} });
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    setAlert(msg, null, ""); DLE.toast(ok); load();
  }

  function card(s) {
    const badge = { awaiting_confirmation: "text-bg-warning", confirmed: "text-bg-success", retired: "text-bg-secondary" }[s.status];
    const actions = el("div", { class: "d-flex flex-wrap gap-2" });
    // Only sets with official, confirmed rules can be made active (automatic mode, no manual criteria).
    if (!s.active && s.status === "confirmed") actions.append(el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", onclick: () => act(`/api/minor-degree/sets/${s.id}/activate`, "Set activated.") }, "Make active"));
    if (!s.active && s.status !== "retired") actions.append(el("button", { class: "btn btn-sm btn-outline-danger", type: "button", onclick: async () => {
      if (await DLE.confirmDialog({ title: "Retire this rule set?", danger: true, confirmLabel: "Retire", message: "A retired rule set can no longer be activated." })) act(`/api/minor-degree/sets/${s.id}/retire`, "Set retired.");
    } }, "Retire"));
    return el("section", { class: "card mb-3" + (s.active ? " border-primary" : "") }, el("div", { class: "card-body" },
      el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" }, el("h2", { class: s.active ? "h5 mb-0" : "h6 mb-0" }, s.name),
        el("span", { class: `badge badge-status ${badge}` }, s.status.replace(/_/g, " ")),
        s.active ? el("span", { class: "badge badge-status text-bg-primary" }, "active · automatic") : null, el("span", { class: "ms-auto" }, actions)),
      s.source_document ? el("div", { class: "small text-secondary" }, "Source: " + s.source_document) : null,
      s.note ? el("div", { class: "small text-secondary" }, DLE.linkifySources(s.note)) : null,
      s.rules.length ? el("ul", { class: "small mt-2 mb-0" }, s.rules.map((ru) => el("li", {},
        el("strong", {}, `${meta.criteria[ru.criterion].label} ${ru.operator} ${ru.value}`), ru.description ? ` — ${ru.description}` : "")))
        : el("p", { class: "small text-secondary mt-2 mb-0" }, "No rules in this set.")));
  }

  async function load() {
    const r = await DLE.api("/api/minor-degree/sets");
    if (!r.ok) { list.replaceChildren(); setAlert(msg, "danger", r.data.error); return; }
    meta = r.data;
    const active = r.data.items.filter((s) => s.active);
    const others = r.data.items.filter((s) => !s.active);
    list.replaceChildren(
      ...(active.length ? active.map(card) : [el("p", { class: "text-secondary" }, "No rule set is active, so eligibility cannot be shown.")]),
      others.length ? el("details", { class: "mt-3" }, el("summary", { class: "small text-secondary" }, `Earlier rule sets (${others.length})`),
        el("div", { class: "mt-2" }, others.map(card))) : null);
  }
  load();
});
