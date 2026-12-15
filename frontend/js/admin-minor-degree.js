DLE.initShell("admin").then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const msg = el("div");
  const list = el("div");
  const name = el("input", { class: "form-control form-control-sm", maxlength: 200, placeholder: "e.g. Minor Degree – Regulation 2025", "aria-label": "Rule set name" });
  const source = el("input", { class: "form-control form-control-sm", maxlength: 300, placeholder: "Official document (optional now, required to confirm)", "aria-label": "Source document" });
  const create = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Create rule set");
  page.append(msg, el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "New rule set"),
    el("p", { class: "small text-secondary" }, "Enter the rules exactly as your institution's official document states them. Nothing is pre-filled. A set stays 'awaiting confirmation' (results are provisional) until you confirm it with its source document; confirmed sets are locked."),
    el("div", { class: "row g-2" }, el("div", { class: "col-md-5" }, name), el("div", { class: "col-md-5" }, source), el("div", { class: "col-md-2" }, create)))), list);

  let meta = null;
  async function act(url, body, ok) {
    const r = await DLE.api(url, { method: body === "DELETE" ? "DELETE" : "POST", body: body === "DELETE" ? undefined : body });
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    setAlert(msg, null, ""); DLE.toast(ok); load();
  }
  create.addEventListener("click", () => act("/api/minor-degree/sets", { name: name.value, source_document: source.value }, "Rule set created."));

  function ruleForm(set) {
    const crit = el("select", { class: "form-select form-select-sm", "aria-label": "Criterion" }, Object.entries(meta.criteria).map(([k, c]) => el("option", { value: k }, c.label)));
    const op = el("select", { class: "form-select form-select-sm", "aria-label": "Operator" }, meta.operators.map((o) => el("option", { value: o }, o)));
    const val = el("input", { class: "form-control form-control-sm", type: "number", step: "0.01", min: 0, "aria-label": "Value" });
    const desc = el("input", { class: "form-control form-control-sm", maxlength: 500, placeholder: "Wording from the document (optional)", "aria-label": "Description" });
    const add = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Add rule");
    add.addEventListener("click", () => act(`/api/minor-degree/sets/${set.id}/rules`, { criterion: crit.value, operator: op.value, value: val.value, description: desc.value }, "Rule added."));
    return el("div", { class: "row g-2 mt-2" }, el("div", { class: "col-md-3" }, crit), el("div", { class: "col-md-1" }, op),
      el("div", { class: "col-md-2" }, val), el("div", { class: "col-md-4" }, desc), el("div", { class: "col-md-2" }, add));
  }

  async function load() {
    const r = await DLE.api("/api/minor-degree/sets");
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    meta = r.data;
    list.replaceChildren(...r.data.items.map((s) => {
      const editable = s.status === "awaiting_confirmation";
      const badge = { awaiting_confirmation: "text-bg-warning", confirmed: "text-bg-success", retired: "text-bg-secondary" }[s.status];
      const actions = el("div", { class: "d-flex flex-wrap gap-2" });
      if (!s.active && s.status !== "retired") actions.append(el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", onclick: () => act(`/api/minor-degree/sets/${s.id}/activate`, {}, "Set activated.") }, "Make active"));
      if (editable) actions.append(el("button", { class: "btn btn-sm btn-success", type: "button", onclick: () => {
        const doc = window.prompt("Official document these rules come from (regulation and clause):", s.source_document || "");
        if (doc !== null) act(`/api/minor-degree/sets/${s.id}/confirm`, { source_document: doc }, "Rule set confirmed and locked.");
      } }, "Confirm"));
      if (!s.active && s.status !== "retired") actions.append(el("button", { class: "btn btn-sm btn-outline-danger", type: "button", onclick: async () => {
        if (await DLE.confirmDialog({ title: "Retire this rule set?", danger: true, confirmLabel: "Retire", message: "A retired rule set can no longer be activated or edited." })) act(`/api/minor-degree/sets/${s.id}/retire`, {}, "Set retired.");
      } }, "Retire"));
      return el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" }, el("h2", { class: "h6 mb-0" }, s.name),
          el("span", { class: `badge badge-status ${badge}` }, s.status.replace(/_/g, " ")),
          s.active ? el("span", { class: "badge badge-status text-bg-primary" }, "active") : null, el("span", { class: "ms-auto" }, actions)),
        s.source_document ? el("div", { class: "small text-secondary" }, "Source: " + s.source_document) : null,
        s.note ? el("div", { class: "small text-secondary" }, s.note) : null,
        s.rules.length ? el("ul", { class: "small mt-2 mb-0" }, s.rules.map((ru) => el("li", {}, `${meta.criteria[ru.criterion].label} ${ru.operator} ${ru.value}`,
          ru.description ? ` — ${ru.description}` : "",
          editable ? el("button", { class: "btn btn-link btn-sm text-danger p-0 ms-2", type: "button", onclick: () => act(`/api/minor-degree/rules/${ru.id}`, "DELETE", "Rule removed.") }, "remove") : null)))
          : el("p", { class: "small text-secondary mt-2 mb-0" }, "No rules. Eligibility shows \"Awaiting institutional confirmation\" while this set is active."),
        editable ? ruleForm(s) : null));
    }));
  }
  load();
});
