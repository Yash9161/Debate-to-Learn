// Shared UI layer for signed-in pages: DOM helper, icons, formatting, and the base components
// (button busy state, form fields with inline validation, table states, scroll regions, modal,
// confirm dialog, tabs, course picker, empty/error/skeleton states). All user data is inserted
// with textContent; nothing uses innerHTML except fixed markup without data.
(function () {
  // ---------------------------------------------------------------- DOM
  function el(tag, attrs = {}, ...children) {
    const svg = tag === "svg" || tag === "use";
    const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.setAttribute("class", v);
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

  const ICONS = "/assets/vendor/lucide-1.89.0/icons.svg";
  // Decorative by default; pass a label to make the icon meaningful on its own.
  function icon(name, { label = null, cls = "" } = {}) {
    const s = el("svg", { class: ("icon " + cls).trim(), "aria-hidden": label ? null : "true", role: label ? "img" : null,
      "aria-label": label, focusable: "false" }, el("use", { href: `${ICONS}#${name}` }));
    return s;
  }

  let uid = 0;
  const nextId = (p = "dle") => `${p}-${++uid}`;

  // ---------------------------------------------------------------- formatting
  function fmt(value) {
    return value === null || value === undefined || value === "" ? "—" : String(value);
  }
  // plural(1, "student") -> "1 student"; plural(3, "match", "matches") -> "3 matches"
  function plural(n, one, many) {
    return `${n} ${n === 1 ? one : (many || one + "s")}`;
  }
  // when("2026-12-09T16:49:09Z") -> "9 Dec 2026, 22:19" (local time). Dates without time stay dates.
  function when(value, { time = true } = {}) {
    if (!value) return "—";
    const s = String(value);
    const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(s) ? s + "T00:00:00" : s);
    if (Number.isNaN(d.getTime())) return s;
    const opts = { day: "numeric", month: "short", year: "numeric" };
    if (time && s.length > 10) Object.assign(opts, { hour: "2-digit", minute: "2-digit", hour12: false });
    return d.toLocaleString("en-IN", opts);
  }
  function timeEl(value, opts) {
    return el("time", { datetime: value || null, title: value || null }, when(value, opts));
  }

  // ---------------------------------------------------------------- feedback
  function alertBox(kind, message) {
    return el("div", { class: `alert alert-${kind}`, role: kind === "danger" ? "alert" : "status" }, message);
  }
  function setAlert(container, kind, message) {
    container.replaceChildren(message ? alertBox(kind, message) : "");
  }
  function emptyState(title, text = null, action = null, iconName = "inbox") {
    return el("div", { class: "empty-state" }, icon(iconName), el("div", { class: "empty-state-title" }, title),
      text ? el("p", {}, text) : null, action);
  }
  function errorState(message, onRetry = null) {
    // An account without a student or faculty profile is not a failure and retrying cannot help: say what is missing.
    const missing = /^(Student|Faculty) profile \(ask an admin to create it\)/.exec(message || "");
    if (missing) {
      return emptyState(`Your ${missing[1].toLowerCase()} profile has not been set up yet`,
        "An administrator adds it from the People pages. Nothing can be shown until it exists.", null, "user");
    }
    const retry = onRetry ? el("button", { class: "btn btn-sm btn-outline-secondary ms-auto", type: "button", onclick: onRetry },
      icon("rotate-cw"), "Try again") : null;
    return el("div", { class: "error-state", role: "alert" }, icon("triangle-alert"),
      el("div", { class: "flex-grow-1" }, message || "Something went wrong."), retry);
  }
  function skeleton(lines = 3) {
    return el("div", { "aria-busy": "true", "aria-label": "Loading" },
      Array.from({ length: lines }, (_, i) => el("span", { class: `skeleton ${i === lines - 1 ? "w-50" : ""}` })));
  }

  // Runs an async action on a button: disables it, shows progress, restores it. Returns the action's result.
  async function busy(button, action, busyLabel = null) {
    if (!button) return action();
    const label = button.textContent;
    button.disabled = true;
    button.classList.add("is-busy");
    button.setAttribute("aria-busy", "true");
    if (busyLabel) button.textContent = busyLabel;
    try {
      return await action();
    } finally {
      button.disabled = false;
      button.classList.remove("is-busy");
      button.removeAttribute("aria-busy");
      if (busyLabel) button.textContent = label;
    }
  }

  // ---------------------------------------------------------------- form fields
  // field({label, input, hint, optional}) wraps any input with a label, hint and an error slot.
  function field({ label, input, hint = null, optional = false, cls = "mb-3" }) {
    const id = input.id || nextId("f");
    input.id = id;
    const hintId = hint ? id + "-hint" : null;
    const errId = id + "-err";
    input.setAttribute("aria-describedby", [hintId, errId].filter(Boolean).join(" "));
    const isCheck = input.type === "checkbox";
    const lab = el("label", { class: isCheck ? "form-check-label" : "form-label", for: id }, label,
      optional ? el("span", { class: "optional" }, " (optional)") : null);
    const err = el("div", { class: "invalid-feedback", id: errId });
    const help = hint ? el("div", { class: "form-text", id: hintId }, hint) : null;
    return isCheck ? el("div", { class: `form-check ${cls}` }, input, lab, help, err) : el("div", { class: cls }, lab, input, help, err);
  }

  function setFieldError(input, message) {
    if (!input) return;
    const err = document.getElementById(input.id + "-err") || (input.parentElement && input.parentElement.querySelector(".invalid-feedback"));
    if (message) {
      input.classList.add("is-invalid");
      input.setAttribute("aria-invalid", "true");
      if (err) { err.textContent = message; err.classList.add("d-block"); }
    } else {
      input.classList.remove("is-invalid");
      input.removeAttribute("aria-invalid");
      if (err) { err.textContent = ""; err.classList.remove("d-block"); }
    }
  }

  // Client-side checks from the inputs' own attributes (required, min, max, maxlength, type).
  // Shows every problem inline, focuses the first one, and returns true when the form is valid.
  function validateForm(form) {
    let first = null;
    for (const input of form.querySelectorAll("input, select, textarea")) {
      if (input.type === "hidden" || input.type === "submit" || input.disabled) continue;
      const v = input.type === "checkbox" ? input.checked : String(input.value || "").trim();
      const name = (form.querySelector(`label[for="${input.id}"]`) || {}).textContent || "This field";
      let msg = null;
      if (input.required && (input.type === "checkbox" ? !v : v === "")) msg = `${name.replace(/ \(optional\)$/, "").replace(/\s*\*$/, "")} is required.`;
      else if (v !== "" && input.type === "number") {
        const n = Number(v);
        if (Number.isNaN(n)) msg = "Enter a number.";
        else if (input.min !== "" && n < Number(input.min)) msg = `Must be at least ${input.min}.`;
        else if (input.max !== "" && n > Number(input.max)) msg = `Must be at most ${input.max}.`;
      } else if (v !== "" && input.type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) msg = "Enter a valid email address.";
      else if (v !== "" && input.type === "url" && !/^https?:\/\/\S+$/.test(v)) msg = "Enter a full web address starting with https://";
      else if (v !== "" && input.maxLength > 0 && v.length > input.maxLength) msg = `At most ${input.maxLength} characters.`;
      setFieldError(input, msg);
      if (msg && !first) first = input;
    }
    if (first) first.focus();
    return !first;
  }

  // Shows an API error on the matching field (res.data.field) or, failing that, in the given box.
  function showApiError(form, res, box) {
    const name = res && res.data && res.data.field;
    const input = name && form && form.elements[name];
    const msg = (res && res.data && res.data.error) || "Something went wrong.";
    if (input && input.classList) { setFieldError(input, msg); input.focus(); if (box) box.replaceChildren(); }
    else if (box) box.replaceChildren(alertBox("danger", msg));
  }

  // ---------------------------------------------------------------- tables
  // Keyboard-reachable scroll container for wide content (WCAG 2.1.1).
  function scrollRegion(content, label) {
    // Named "<label> (table)" so it never repeats the name of the section around it.
    const name = (t) => (/table\)?$/i.test(t) ? t : `${t} (table)`);
    const wrap = el("div", { class: "table-responsive", tabindex: "0", role: "region", "aria-label": name(label || "Data") }, content);
    if (!label) {
      // Name it after its section heading once it is in the page, so several tables stay distinguishable.
      requestAnimationFrame(() => {
        const h = wrap.closest("section, .card, [role=tabpanel]");
        const head = h && h.querySelector("h2, h3, h4");
        if (head) wrap.setAttribute("aria-label", name(head.textContent.trim()));
      });
    }
    return wrap;
  }
  // Fills a <tbody> with placeholder rows while data loads.
  function skeletonRows(tbody, cols, rows = 4) {
    tbody.replaceChildren(...Array.from({ length: rows }, () => el("tr", { class: "skeleton-row", "aria-hidden": "true" },
      Array.from({ length: cols }, () => el("td", {}, el("span", { class: "skeleton" }))))));
    tbody.closest("table") && tbody.closest("table").setAttribute("aria-busy", "true");
  }
  function tableMessage(tbody, cols, node) {
    tbody.replaceChildren(el("tr", { class: "table-empty" }, el("td", { colspan: cols }, node)));
    tbody.closest("table") && tbody.closest("table").removeAttribute("aria-busy");
  }
  // Adds data-label to every cell from the header row, for the stacked phone layout (.table-stack).
  function labelCells(table) {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    for (const tr of table.querySelectorAll("tbody tr")) {
      [...tr.children].forEach((td, i) => { if (!td.hasAttribute("data-label")) td.setAttribute("data-label", heads[i] || ""); });
    }
    table.removeAttribute("aria-busy");
  }
  const visuallyHidden = (text) => el("span", { class: "visually-hidden" }, text);

  // ---------------------------------------------------------------- modal and confirm
  // Bootstrap modal built on demand: named by its title, focus returns to the opener on close.
  function modal(titleText, { size = "", static: isStatic = false } = {}) {
    const titleId = nextId("modal-title");
    const opener = document.activeElement;
    const title = el("h2", { class: "modal-title", id: titleId }, titleText);
    const closeBtn = isStatic ? null : el("button", { type: "button", class: "btn-close", "data-bs-dismiss": "modal", "aria-label": "Close" });
    const body = el("div", { class: "modal-body" });
    const footer = el("div", { class: "modal-footer" });
    const node = el("div", { class: "modal fade", tabindex: "-1", role: "dialog", "aria-modal": "true", "aria-labelledby": titleId },
      el("div", { class: `modal-dialog modal-dialog-scrollable modal-fullscreen-sm-down ${size}` },
        el("div", { class: "modal-content" }, el("div", { class: "modal-header" }, title, closeBtn), body, footer)));
    document.body.append(node);
    const instance = new bootstrap.Modal(node, isStatic ? { backdrop: "static", keyboard: false } : {});
    node.addEventListener("hidden.bs.modal", () => { if (opener && document.contains(opener)) opener.focus(); });
    // Tab and Shift+Tab wrap inside the dialog instead of leaving for the browser's own controls.
    node.addEventListener("keydown", (e) => {
      if (e.key !== "Tab") return;
      const items = [...node.querySelectorAll("a[href], button:not([disabled]), input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])")]
        .filter((x) => x.offsetParent !== null);
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    });
    return { node, body, footer, title, show: () => instance.show(), hide: () => instance.hide() };
  }

  // confirmDialog({title, message, confirmLabel, danger}) -> Promise<boolean>. Replaces window.confirm.
  function confirmDialog({ title, message, confirmLabel = "Confirm", danger = false }) {
    return new Promise((resolve) => {
      const m = modal(title);
      let answer = false;
      m.body.append(el("p", { class: "mb-0" }, message));
      const ok = el("button", { class: `btn ${danger ? "btn-danger" : "btn-primary"}`, type: "button" }, confirmLabel);
      ok.addEventListener("click", () => { answer = true; m.hide(); });
      m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), ok);
      m.node.addEventListener("shown.bs.modal", () => ok.focus());
      m.node.addEventListener("hidden.bs.modal", () => { m.node.remove(); resolve(answer); });
      m.show();
    });
  }

  // Shows generated passwords once, with a CSV download. Cells are escaped against spreadsheet formulas.
  function showSecrets(entries, intro) {
    const m = modal("Temporary passwords", { size: "modal-lg" });
    m.body.append(
      alertBox("warning", (intro || "") + " These passwords are shown only once. Each user must change it at first sign-in."),
      scrollRegion(el("table", { class: "table table-sm" },
        el("thead", {}, el("tr", {}, el("th", {}, "Username"), el("th", {}, "Temporary password"))),
        el("tbody", {}, entries.map((e) => el("tr", {}, el("td", {}, e.username), el("td", { class: "font-monospace" }, e.temporary_password))))),
      "Temporary passwords"));
    const safe = (v) => { const s = String(v ?? ""); return /^[=+\-@\t\r]/.test(s) ? "'" + s : s; };
    const csv = "username,temporary_password\r\n" + entries.map((e) => [safe(e.username), safe(e.temporary_password)]
      .map((v) => `"${v.replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const download = el("button", { class: "btn btn-outline-secondary", type: "button", onclick: () => {
      const a = el("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: "temporary-passwords.csv" });
      document.body.append(a); a.click(); a.remove();
    } }, "Download CSV");
    m.footer.append(download, el("button", { class: "btn btn-primary", type: "button", "data-bs-dismiss": "modal" }, "Done"));
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    m.show();
  }

  // ---------------------------------------------------------------- tabs
  // tabs([{id, label, render(panel)}], {onChange}) -> {node, select(id)}. Arrow keys move between tabs.
  function tabs(items, { label = "Sections", onChange = null, initial = null } = {}) {
    const list = el("div", { class: "dle-tabs", role: "tablist", "aria-label": label });
    const panels = el("div");
    const rendered = new Set();
    const entries = items.map((it) => {
      const tabId = nextId("tab"), panelId = nextId("panel");
      const tab = el("button", { class: "dle-tab", type: "button", role: "tab", id: tabId, "aria-controls": panelId,
        "aria-selected": "false", tabindex: "-1" }, it.label);
      const panel = el("div", { role: "tabpanel", id: panelId, "aria-labelledby": tabId, tabindex: "0", hidden: true });
      list.append(tab); panels.append(panel);
      return { ...it, tab, panel };
    });
    function select(id, focus = false) {
      for (const e of entries) {
        const on = e.id === id;
        e.tab.setAttribute("aria-selected", on ? "true" : "false");
        e.tab.tabIndex = on ? 0 : -1;
        e.panel.hidden = !on;
        if (on && !rendered.has(e.id)) { rendered.add(e.id); e.render && e.render(e.panel); }
        if (on && focus) e.tab.focus();
      }
      if (onChange) onChange(id);
    }
    entries.forEach((e, i) => {
      e.tab.addEventListener("click", () => select(e.id));
      e.tab.addEventListener("keydown", (ev) => {
        const k = ev.key;
        if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(k)) return;
        ev.preventDefault();
        const j = k === "Home" ? 0 : k === "End" ? entries.length - 1 : (i + (k === "ArrowRight" ? 1 : -1) + entries.length) % entries.length;
        select(entries[j].id, true);
      });
    });
    select(initial && entries.some((e) => e.id === initial) ? initial : entries[0].id);
    return { node: el("div", {}, list, panels), select, entries };
  }

  // ---------------------------------------------------------------- course picker (typeahead)
  // Searches /api/nptel/courses?q=…&limit=… as the user types; nothing is downloaded up front.
  // coursePicker({label, onPick(course), exclude: id}) -> {node, value(), clear()}
  function coursePicker({ label = "Course", hint = "Type at least 2 letters of the title, NPTEL ID or institute.", onPick = null,
    exclude = null, required = false, id = null } = {}) {
    const listId = nextId("picker-list");
    const input = el("input", { class: "form-control", type: "search", id: id || nextId("picker"), autocomplete: "off",
      role: "combobox", "aria-autocomplete": "list", "aria-expanded": "false", "aria-controls": listId, required: required || null,
      placeholder: "Search courses" });
    const list = el("ul", { class: "picker-list", id: listId, role: "listbox", hidden: true });
    let chosen = null, timer = null, seq = 0, options = [], active = -1;
    const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); active = -1; };
    function highlight(i) {
      options.forEach((o, j) => o.setAttribute("aria-selected", j === i ? "true" : "false"));
      active = i;
      if (options[i]) { input.setAttribute("aria-activedescendant", options[i].id); options[i].scrollIntoView({ block: "nearest" }); }
    }
    function pick(c) {
      chosen = c; input.value = c.title; close(); setFieldError(input, null);
      if (onPick) onPick(c);
    }
    async function search() {
      const q = input.value.trim();
      chosen = null;
      if (q.length < 2) { close(); return; }
      const mine = ++seq;
      list.hidden = false; input.setAttribute("aria-expanded", "true");
      list.replaceChildren(el("li", { class: "picker-status", role: "presentation" }, "Searching…"));
      const r = await DLE.api(`/api/nptel/courses?q=${encodeURIComponent(q)}&limit=20`);
      if (mine !== seq) return;
      if (!r.ok) { list.replaceChildren(el("li", { class: "picker-status", role: "presentation" }, r.data.error)); return; }
      const items = r.data.items.filter((c) => c.id !== exclude);
      options = items.map((c) => {
        const o = el("li", { class: "picker-option", role: "option", id: nextId("opt"), "aria-selected": "false" }, c.title,
          el("small", {}, [c.provider, c.external_id, c.institute].filter(Boolean).join(" · ")));
        o.addEventListener("mousedown", (e) => { e.preventDefault(); pick(c); });
        return o;
      });
      list.replaceChildren(...(options.length ? options : [el("li", { class: "picker-status", role: "presentation" }, "No matching course.")]),
        ...(r.data.total > items.length ? [el("li", { class: "picker-status", role: "presentation" },
          `Showing ${items.length} of ${r.data.total}; type more to narrow.`)] : []));
      active = -1;
    }
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });
    input.addEventListener("keydown", (e) => {
      if (list.hidden) return;
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (!options.length) return;
      if (e.key === "ArrowDown") { e.preventDefault(); highlight(Math.min(active + 1, options.length - 1)); }
      else if (e.key === "ArrowUp") { e.preventDefault(); highlight(Math.max(active - 1, 0)); }
      else if (e.key === "Enter" && active >= 0) { e.preventDefault(); options[active].dispatchEvent(new MouseEvent("mousedown")); }
    });
    input.addEventListener("blur", () => setTimeout(close, 100));
    const node = field({ label, input, hint, cls: "mb-0" });
    node.classList.add("picker");
    node.append(list);
    return { node, input, value: () => chosen, clear: () => { chosen = null; input.value = ""; } };
  }

  // Resolves a design token (CSS custom property) to a concrete colour, e.g. token("--color-action") -> "rgb(6, 105, 216)".
  // Used where a library needs real colour values (Chart.js, the graph SVG). Tokens stay the single source of truth.
  let probe = null;
  function token(name) {
    if (!probe) { probe = el("span", { "aria-hidden": "true", hidden: true }); document.body.append(probe); }
    probe.style.setProperty("color", `var(${name})`);
    return getComputedStyle(probe).color;
  }

  // Show/hide toggle for a password input (spec 8.6). Wraps the input; the button keeps a clear name and state.
  function passwordToggle(input) {
    const btn = el("button", { type: "button", class: "pw-toggle", "aria-label": "Show password", "aria-pressed": "false",
      "aria-controls": input.id || (input.id = nextId("pw")) }, icon("eye"));
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", String(show));
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.replaceChildren(icon(show ? "eye-off" : "eye"));
    });
    const wrap = el("div", { class: "pw-field" });
    input.replaceWith(wrap);
    wrap.append(input, btn);
    return wrap;
  }

  window.DLE = Object.assign(window.DLE || {}, {
    el, icon, fmt, plural, when, timeEl, alertBox, setAlert, emptyState, errorState, skeleton, busy,
    field, setFieldError, validateForm, showApiError, scrollRegion, skeletonRows, tableMessage, labelCells, visuallyHidden,
    modal, confirmDialog, showSecrets, tabs, coursePicker, nextId, passwordToggle, token,
  });
})();
