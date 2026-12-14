// Background theme: Galaxy (default), Starry night, Moon (black) or Sky (white). The choice is kept in this browser only
// (localStorage), never sent to the server. Loaded in <head>, right after the stylesheets, so the saved theme is applied
// before the page is drawn (no flash). Sky is the light theme: it switches galaxy.css off and lets sky.css style the page.
// Pages call DLETheme.picker() to get the header control; entry pages (home, sign-in) get it added automatically.
(function () {
  const THEMES = [
    { id: "galaxy", label: "Galaxy", note: "Nebula, planets and shooting stars", icon: "sparkles", color: "#08051C", scheme: "dark" },
    { id: "starry", label: "Starry night", note: "Deep blue sky with golden stars", icon: "star", color: "#050B24", scheme: "dark" },
    { id: "moon", label: "Moon", note: "Pure black with a silver moon", icon: "moon", color: "#000000", scheme: "dark" },
    { id: "sky", label: "Sky", note: "Light theme with a clear daytime sky", icon: "sun", color: "#DCEBFF", scheme: "light" },
  ];
  const KEY = "dle-theme";
  const root = document.documentElement;
  const byId = (id) => THEMES.find((t) => t.id === id);

  function saved() {
    try { const v = localStorage.getItem(KEY); return byId(v) ? v : "galaxy"; } catch (e) { return "galaxy"; }
  }

  function apply(id) {
    const t = byId(id) || THEMES[0];
    root.dataset.theme = t.id;
    root.setAttribute("data-bs-theme", t.scheme);
    const galaxy = document.getElementById("theme-galaxy-css");
    if (galaxy) galaxy.disabled = t.id === "sky";
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", t.color);
    return t;
  }

  function set(id) {
    const t = apply(id);
    try { localStorage.setItem(KEY, t.id); } catch (e) { /* private mode: the theme still applies to this page */ }
    document.querySelectorAll(".theme-picker").forEach((p) => p.dispatchEvent(new CustomEvent("dle-theme", { detail: t })));
    // Charts and the graph read their colours once when drawn: redraw them by reloading the page.
    if (document.querySelector(".chart-box canvas, .kg-svg")) window.location.reload();
  }

  apply(saved());

  let seq = 0;
  const SPRITE = "/assets/vendor/lucide-1.89.0/icons.svg#";
  function svgIcon(name, cls) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "icon" + (cls ? " " + cls : ""));
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", SPRITE + name);
    svg.append(use);
    return svg;
  }
  function node(tag, attrs, ...children) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => { if (v !== null && v !== undefined) n.setAttribute(k, v); });
    children.flat().forEach((c) => c !== null && c !== undefined && n.append(c));
    return n;
  }

  // The header control: a button that opens a small panel of radio buttons (native radios, so arrow keys work).
  function picker() {
    const id = "theme-menu-" + (++seq);
    const current = byId(saved());
    const label = node("span", { class: "theme-picker-label" }, "Theme");
    const status = node("span", { class: "visually-hidden" }, ": " + current.label);
    const btn = node("button", { type: "button", class: "btn btn-link theme-picker-btn", "aria-expanded": "false", "aria-controls": id },
      svgIcon("palette"), label, status);
    const options = THEMES.map((t) => {
      const input = node("input", { type: "radio", name: id, value: t.id, class: "theme-option-input", id: id + "-" + t.id });
      if (t.id === current.id) input.checked = true;
      input.addEventListener("change", () => { if (input.checked) set(t.id); });
      return node("label", { class: "theme-option", for: id + "-" + t.id },
        input, node("span", { class: "theme-swatch", "data-swatch": t.id }, svgIcon(t.icon)),
        node("span", { class: "theme-option-text" }, node("span", { class: "theme-option-name" }, t.label),
          node("span", { class: "theme-option-note" }, t.note)));
    });
    const panel = node("div", { class: "theme-menu", id, hidden: "" },
      node("fieldset", {}, node("legend", { class: "theme-menu-title" }, "Background theme"), options),
      node("p", { class: "theme-menu-note" }, "Saved in this browser only."));
    const wrap = node("div", { class: "theme-picker" }, btn, panel);

    const open = (yes) => {
      panel.hidden = !yes;
      btn.setAttribute("aria-expanded", String(yes));
      if (yes) (panel.querySelector("input:checked") || panel.querySelector("input")).focus();
    };
    btn.addEventListener("click", () => open(panel.hidden));
    wrap.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { open(false); btn.focus(); } });
    document.addEventListener("click", (e) => { if (!panel.hidden && !wrap.contains(e.target)) open(false); });
    wrap.addEventListener("focusout", (e) => { if (!panel.hidden && e.relatedTarget && !wrap.contains(e.relatedTarget)) open(false); });
    wrap.addEventListener("dle-theme", (e) => {
      status.textContent = ": " + e.detail.label;
      panel.querySelectorAll("input").forEach((i) => { i.checked = i.value === e.detail.id; });
    });
    return wrap;
  }

  window.DLETheme = { THEMES, current: saved, set, picker };

  // Entry pages (home, sign-in) have a static header: add the control there.
  document.addEventListener("DOMContentLoaded", () => {
    const inner = document.querySelector(".site-header-inner");
    if (!inner || inner.querySelector(".theme-picker")) return;
    let actions = inner.querySelector(".app-header-actions");
    if (!actions) { actions = node("div", { class: "app-header-actions" }); inner.append(actions); }
    actions.prepend(picker());
  });
})();
