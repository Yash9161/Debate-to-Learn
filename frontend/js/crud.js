// Generic list + add/edit/delete section backed by a JSON API.
// DLE.crud({ mount, title, listUrl, createUrl, itemUrl(row), columns, fields, canEdit, canDelete,
//            actions: [{label, onClick(row, reload)}], onCreated(data, reload), emptyText, intro })
(function () {
  const { el, sampleBadge, setAlert, modal, fmt } = DLE;

  async function resolveOptions(field) {
    const opts = typeof field.options === "function" ? await field.options() : field.options || [];
    return opts.map((o) => (typeof o === "object" ? o : { value: o, label: o }));
  }

  async function buildInput(field, value) {
    const id = "f-" + field.name + "-" + Math.random().toString(36).slice(2, 7);
    let input;
    if (field.type === "select") {
      input = el("select", { class: "form-select", id, name: field.name });
      if (!field.required) input.append(el("option", { value: "" }, field.placeholder || "—"));
      for (const o of await resolveOptions(field)) {
        input.append(el("option", { value: o.value }, o.label));
      }
      input.value = value === null || value === undefined ? "" : String(value);
    } else if (field.type === "textarea") {
      input = el("textarea", { class: "form-control", id, name: field.name, rows: 3, maxlength: field.maxlength || null });
      input.value = value ?? "";
    } else if (field.type === "checkbox") {
      input = el("input", { class: "form-check-input", type: "checkbox", id, name: field.name });
      input.checked = !!value;
      return el("div", { class: "form-check mb-3" }, input, el("label", { class: "form-check-label", for: id }, field.label),
        field.help ? el("div", { class: "form-text" }, field.help) : null);
    } else {
      input = el("input", { class: "form-control", id, name: field.name, type: field.type || "text",
        step: field.step || null, min: field.min ?? null, max: field.max ?? null, maxlength: field.maxlength || null,
        autocomplete: field.type === "password" ? "new-password" : "off" });
      input.value = value ?? "";
    }
    if (field.required) input.required = true;
    return el("div", { class: "mb-3" },
      el("label", { class: "form-label", for: id }, field.label + (field.required ? " *" : "")),
      input, el("div", { class: "invalid-feedback" }),
      field.help ? el("div", { class: "form-text" }, field.help) : null);
  }

  function readForm(form, fields) {
    const data = {};
    for (const f of fields) {
      const input = form.elements[f.name];
      if (!input) continue;
      data[f.name] = f.type === "checkbox" ? input.checked : input.value;
    }
    return data;
  }

  function showFieldError(form, res) {
    form.querySelectorAll(".is-invalid").forEach((n) => n.classList.remove("is-invalid"));
    const field = res.data && res.data.field;
    const input = field && form.elements[field];
    if (input && input.classList) {
      input.classList.add("is-invalid");
      const fb = input.parentElement.querySelector(".invalid-feedback");
      if (fb) fb.textContent = res.data.error;
    }
  }

  DLE.crud = function (cfg) {
    const status = el("div");
    const tbody = el("tbody");
    const addBtn = cfg.createUrl ? el("button", { class: "btn btn-primary btn-sm", type: "button" }, "+ Add " + (cfg.singular || "")) : null;
    const section = el("section", { class: "card shadow-sm mb-4" },
      el("div", { class: "card-body" },
        el("div", { class: "d-flex align-items-center flex-wrap gap-2 mb-2" }, el("h2", { class: "h5 me-auto mb-0" }, cfg.title),
          el("span", { class: "badge rounded-pill text-bg-light border", "data-count": "" }, ""), addBtn),
        cfg.intro ? el("p", { class: "text-secondary small" }, cfg.intro) : null,
        status,
        el("div", { class: "table-responsive" },
          el("table", { class: "table table-sm table-hover align-middle mb-0" },
            el("thead", {}, el("tr", {}, cfg.columns.map((c) => el("th", {}, c.label)), el("th", { class: "text-end" }, ""))),
            tbody))));
    cfg.mount.append(section);

    let rowsCache = [];

    async function reload() {
      const res = await DLE.api(cfg.listUrl);
      if (!res.ok) { setAlert(status, "danger", res.data.error || "Could not load data."); return; }
      setAlert(status, null, "");
      rowsCache = res.data.items;
      const total = res.data.total;
      section.querySelector("[data-count]").textContent = total !== undefined && total > rowsCache.length
        ? `showing ${rowsCache.length} of ${total} records; search or filter to narrow`
        : rowsCache.length + (rowsCache.length === 1 ? " record" : " records");
      tbody.replaceChildren();
      if (!rowsCache.length) {
        tbody.append(el("tr", { class: "table-empty" }, el("td", { colspan: cfg.columns.length + 1 }, cfg.emptyText || "Nothing here yet.")));
      }
      for (const row of rowsCache) {
        const cells = cfg.columns.map((c, i) => {
          const v = c.render ? c.render(row) : fmt(row[c.key]);
          const td = el("td", {}, v instanceof Node ? v : fmt(v));
          if (i === 0 && row.is_sample) td.append(sampleBadge());
          return td;
        });
        const buttons = el("div", { class: "btn-group btn-group-sm" });
        if (cfg.canEdit !== false && cfg.itemUrl) buttons.append(el("button", { class: "btn btn-outline-secondary", type: "button", "aria-label": "Edit", onclick: () => openForm(row) }, "Edit"));
        for (const a of cfg.actions || []) {
          if (a.visible && !a.visible(row)) continue;
          buttons.append(el("button", { class: "btn btn-outline-secondary", type: "button", onclick: () => a.onClick(row, reload) }, a.label));
        }
        if (cfg.canDelete && cfg.itemUrl) buttons.append(el("button", { class: "btn btn-outline-danger", type: "button", onclick: () => remove(row) }, "Delete"));
        tbody.append(el("tr", {}, cells, el("td", { class: "text-end text-nowrap" }, buttons)));
      }
    }

    async function remove(row) {
      const name = row.code || row.name || row.username || row.roll_no || ("#" + row.id);
      if (!window.confirm(`Delete ${name}? This cannot be undone.`)) return;
      const res = await DLE.api(cfg.itemUrl(row), { method: "DELETE" });
      if (!res.ok) { DLE.toast(res.data.error || "Delete failed.", "danger"); return; }
      DLE.toast(`Deleted ${name}.`);
      reload();
    }

    async function openForm(row) {
      const editing = !!row;
      const fields = cfg.fields.filter((f) => !(editing && f.createOnly) && !(!editing && f.editOnly));
      const m = modal((editing ? "Edit " : "Add ") + (cfg.singular || "item"));
      const msg = el("div");
      const form = el("form", { novalidate: true });
      for (const f of fields) form.append(await buildInput(f, editing ? row[f.name] : f.default));
      m.body.append(msg, form);
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"),
        el("button", { class: "btn btn-primary", type: "button", onclick: () => form.requestSubmit() }, editing ? "Save" : "Add"));
      form.append(el("button", { type: "submit", class: "d-none" }));
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const data = readForm(form, fields);
        if (cfg.transform) Object.assign(data, cfg.transform(data, editing));
        const res = editing
          ? await DLE.api(cfg.itemUrl(row), { method: "PATCH", body: data })
          : await DLE.api(cfg.createUrl, { method: "POST", body: data });
        if (!res.ok) { setAlert(msg, "danger", res.data.error || "Save failed."); showFieldError(form, res); return; }
        m.hide();
        DLE.toast((editing ? "Saved " : "Added ") + (cfg.singular || "record") + ".");
        await reload();
        if (!editing && cfg.onCreated) cfg.onCreated(res.data, reload);
      });
      m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
      m.show();
    }

    if (addBtn) addBtn.addEventListener("click", () => openForm(null));
    reload();
    return { reload, rows: () => rowsCache };
  };

  // Option loaders shared by pages.
  DLE.options = {
    departments: async () => (await DLE.api("/api/departments")).data.items.map((d) => ({ value: d.id, label: `${d.code} – ${d.name}` })),
    programs: async () => (await DLE.api("/api/programs")).data.items.map((p) => ({ value: p.id, label: `${p.department_code} / ${p.code} – ${p.name}` })),
    periods: async () => (await DLE.api("/api/periods")).data.items.map((p) => ({ value: p.id, label: `${p.code} – ${p.label}` })),
    courses: async () => (await DLE.api("/api/courses")).data.items.map((c) => ({ value: c.id, label: `${c.code} – ${c.title}` })),
    gradeScales: async () => (await DLE.api("/api/grade-scales")).data.items.map((g) => ({ value: g.id, label: `${g.name} (${g.status.replace(/_/g, " ")})` })),
  };
})();
