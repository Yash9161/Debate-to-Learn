// Generic list + add/edit/delete section backed by a JSON API.
// DLE.crud({ mount, title, listUrl, createUrl, itemUrl(row), columns, fields, canEdit, canDelete,
//            actions: [{label, onClick(row, reload), visible(row)}], onCreated(data, reload), emptyText, intro })
// Lists show loading rows, an error state with retry and an empty state; on phones rows stack as labelled cards.
// Forms validate inline before sending and show server field errors next to the field.
(function () {
  const { el, icon, modal, fmt, plural } = DLE;

  async function resolveOptions(field) {
    const opts = typeof field.options === "function" ? await field.options() : field.options || [];
    return opts.map((o) => (typeof o === "object" ? o : { value: o, label: o }));
  }

  async function buildInput(field, value) {
    let input;
    if (field.type === "select") {
      input = el("select", { class: "form-select", name: field.name });
      if (!field.required) input.append(el("option", { value: "" }, field.placeholder || "—"));
      for (const o of await resolveOptions(field)) input.append(el("option", { value: o.value }, o.label));
      input.value = value === null || value === undefined ? "" : String(value);
    } else if (field.type === "textarea") {
      input = el("textarea", { class: "form-control", name: field.name, rows: 3, maxlength: field.maxlength || null });
      input.value = value ?? "";
    } else if (field.type === "checkbox") {
      input = el("input", { class: "form-check-input", type: "checkbox", name: field.name });
      input.checked = !!value;
    } else {
      input = el("input", { class: "form-control", name: field.name, type: field.type || "text",
        step: field.step || null, min: field.min ?? null, max: field.max ?? null, maxlength: field.maxlength || null,
        autocomplete: field.type === "password" ? "new-password" : "off" });
      input.value = value ?? "";
    }
    if (field.required) input.required = true;
    return DLE.field({ label: field.label, input, hint: field.help || null, optional: !field.required && field.type !== "checkbox" });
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

  DLE.crud = function (cfg) {
    const status = el("div");
    const tbody = el("tbody");
    const cols = cfg.columns.length + 1;
    const singular = cfg.singular || "item";
    const addBtn = cfg.createUrl ? el("button", { class: "btn btn-primary btn-sm", type: "button" }, icon("plus"), "Add " + singular) : null;
    const count = el("span", { class: "small text-secondary", "data-count": "", "aria-live": "polite" });
    const table = el("table", { class: "table table-hover align-middle table-stack" },
      el("thead", {}, el("tr", {}, cfg.columns.map((c) => el("th", { scope: "col" }, c.label)),
        el("th", { scope: "col", class: "text-end" }, DLE.visuallyHidden("Actions")))),
      tbody);
    const section = el("section", { class: "card mb-4" },
      el("div", { class: "card-body" },
        el("div", { class: "d-flex align-items-center flex-wrap gap-2 mb-2" },
          el("h2", { class: "h5 mb-0 me-2" }, cfg.title), count, el("div", { class: "ms-auto" }, addBtn)),
        cfg.intro ? el("p", { class: "text-secondary small" }, cfg.intro) : null,
        status,
        DLE.scrollRegion(table, cfg.title)));
    cfg.mount.append(section);

    let rowsCache = [];

    async function reload() {
      DLE.skeletonRows(tbody, cols, 3);
      const res = await DLE.api(cfg.listUrl);
      if (!res.ok) {
        status.replaceChildren();
        DLE.tableMessage(tbody, cols, DLE.errorState(res.data.error || "Could not load the list.", reload));
        count.textContent = "";
        return;
      }
      status.replaceChildren();
      rowsCache = res.data.items;
      const total = res.data.total;
      count.textContent = total !== undefined && total > rowsCache.length
        ? `Showing ${rowsCache.length} of ${total}; search or filter to narrow`
        : plural(rowsCache.length, "record");
      tbody.replaceChildren();
      if (!rowsCache.length) {
        DLE.tableMessage(tbody, cols, DLE.emptyState(cfg.emptyTitle || `No ${cfg.title.toLowerCase()} yet`, cfg.emptyText || null,
          addBtn ? el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", onclick: () => openForm(null) }, icon("plus"), "Add " + singular) : null));
        return;
      }
      for (const row of rowsCache) {
        const cells = cfg.columns.map((c, i) => {
          const v = c.render ? c.render(row) : fmt(row[c.key]);
          const td = el("td", { "data-label": c.label }, v instanceof Node ? v : fmt(v));
          return td;
        });
        const name = row.code || row.title || row.name || row.full_name || row.username || row.roll_no || ("#" + row.id);
        const buttons = el("div", { class: "d-flex flex-wrap gap-1 justify-content-end" });
        if (cfg.canEdit !== false && cfg.itemUrl) {
          buttons.append(el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", "aria-label": `Edit ${name}`, onclick: () => openForm(row) },
            icon("pencil"), "Edit"));
        }
        for (const a of cfg.actions || []) {
          if (a.visible && !a.visible(row)) continue;
          const b = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", "aria-label": `${a.label}: ${name}` }, a.label);
          b.addEventListener("click", () => DLE.busy(b, () => a.onClick(row, reload)));
          buttons.append(b);
        }
        if (cfg.canDelete && cfg.itemUrl) {
          buttons.append(el("button", { class: "btn btn-sm btn-outline-danger", type: "button", "aria-label": `Delete ${name}`, onclick: () => remove(row, name) },
            icon("trash-2"), "Delete"));
        }
        tbody.append(el("tr", {}, cells, el("td", { class: "text-end", "data-label": "" }, buttons)));
      }
    }

    async function remove(row, name) {
      const ok = await DLE.confirmDialog({ title: `Delete ${name}?`, danger: true, confirmLabel: "Delete",
        message: cfg.deleteMessage ? cfg.deleteMessage(row) : "This removes the record permanently. It cannot be undone." });
      if (!ok) return;
      const res = await DLE.api(cfg.itemUrl(row), { method: "DELETE" });
      if (!res.ok) {
        if (res.status === 409) {   // refused because the record has history: explain in a dialog, a toast disappears too fast
          const m = modal(`Cannot delete ${name}`);
          m.body.append(el("p", { class: "mb-0" }, res.data.error));
          m.footer.append(el("button", { class: "btn btn-primary", type: "button", "data-bs-dismiss": "modal" }, "OK"));
          m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
          m.show();
          return;
        }
        DLE.toast(res.data.error || "Delete failed.", "danger");
        return;
      }
      DLE.toast(`Deleted ${name}.`);
      reload();
    }

    async function openForm(row) {
      const editing = !!row;
      const fields = cfg.fields.filter((f) => !(editing && f.createOnly) && !(!editing && f.editOnly));
      const m = modal((editing ? "Edit " : "Add ") + singular);
      const msg = el("div", { class: "form-error-summary", "aria-live": "assertive" });
      const form = el("form", { novalidate: true });
      for (const f of fields) form.append(await buildInput(f, editing ? row[f.name] : f.default));
      m.body.append(msg, form);
      const save = el("button", { class: "btn btn-primary", type: "submit" }, editing ? "Save changes" : "Add " + singular);
      save.setAttribute("form", form.id = DLE.nextId("form"));
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        msg.replaceChildren();
        if (!DLE.validateForm(form)) return;
        const data = readForm(form, fields);
        if (cfg.transform) Object.assign(data, cfg.transform(data, editing));
        const res = await DLE.busy(save, () => (editing
          ? DLE.api(cfg.itemUrl(row), { method: "PATCH", body: data })
          : DLE.api(cfg.createUrl, { method: "POST", body: data })));
        if (!res.ok) { DLE.showApiError(form, res, msg); return; }
        m.hide();
        DLE.toast((editing ? "Saved " : "Added ") + singular + ".");
        await reload();
        if (!editing && cfg.onCreated) cfg.onCreated(res.data, reload);
      });
      m.node.addEventListener("shown.bs.modal", () => { const f = form.querySelector("input, select, textarea"); if (f) f.focus(); });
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
