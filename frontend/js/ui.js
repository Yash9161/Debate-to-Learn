// Small DOM helpers shared by pages. All user data is inserted with textContent.
(function () {
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }

  function sampleBadge() {
    return el("span", { class: "badge badge-sample ms-2", title: "Fictional sample record from the seed script" }, "SAMPLE DATA");
  }

  function alertBox(kind, message) {
    return el("div", { class: `alert alert-${kind}`, role: "alert" }, message);
  }

  function setAlert(container, kind, message) {
    container.replaceChildren(message ? alertBox(kind, message) : "");
  }

  // Bootstrap modal built on demand. Returns {node, body, footer, title, show, hide}.
  function modal(titleText, { size = "", static: isStatic = false } = {}) {
    const title = el("h2", { class: "modal-title fs-5" }, titleText);
    const closeBtn = isStatic ? null : el("button", { type: "button", class: "btn-close", "data-bs-dismiss": "modal", "aria-label": "Close" });
    const body = el("div", { class: "modal-body" });
    const footer = el("div", { class: "modal-footer" });
    const node = el("div", { class: "modal fade", tabindex: "-1" },
      el("div", { class: `modal-dialog modal-dialog-scrollable ${size}` },
        el("div", { class: "modal-content" }, el("div", { class: "modal-header" }, title, closeBtn), body, footer)));
    document.body.append(node);
    const instance = new bootstrap.Modal(node, isStatic ? { backdrop: "static", keyboard: false } : {});
    return { node, body, footer, title, show: () => instance.show(), hide: () => instance.hide() };
  }

  // Shows generated passwords once, with a CSV download. Cells are escaped against spreadsheet formulas.
  function showSecrets(entries, intro) {
    const m = modal("Temporary passwords", { size: "modal-lg" });
    m.body.append(
      alertBox("warning", (intro || "") + " These passwords are shown only once. Each user must change it at first sign-in."),
      el("table", { class: "table table-sm" },
        el("thead", {}, el("tr", {}, el("th", {}, "Username"), el("th", {}, "Temporary password"))),
        el("tbody", {}, entries.map((e) => el("tr", {}, el("td", {}, e.username), el("td", { class: "font-monospace" }, e.temporary_password))))));
    const safe = (v) => { const s = String(v ?? ""); return /^[=+\-@]/.test(s) ? "'" + s : s; };
    const csv = "username,temporary_password\r\n" + entries.map((e) => [safe(e.username), safe(e.temporary_password)]
      .map((v) => `"${v.replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const download = el("button", { class: "btn btn-outline-primary", type: "button", onclick: () => {
      const a = el("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: "temporary-passwords.csv" });
      document.body.append(a); a.click(); a.remove();
    } }, "Download CSV");
    m.footer.append(download, el("button", { class: "btn btn-primary", type: "button", "data-bs-dismiss": "modal" }, "Done"));
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    m.show();
  }

  function fmt(value) {
    return value === null || value === undefined || value === "" ? "—" : String(value);
  }

  window.DLE = Object.assign(window.DLE || {}, { el, sampleBadge, alertBox, setAlert, modal, showSecrets, fmt });
})();
