// Renders a Minor Degree eligibility result: DLE.renderMinorDegree(container, data)
(function () {
  const { el } = DLE;
  const STATUS = {
    meets: ["text-bg-success", "Recommended: meets criteria"], does_not_meet: ["text-bg-danger", "Does not meet criteria"],
    insufficient_data: ["text-bg-warning", "Insufficient data"], cannot_determine: ["text-bg-secondary", "Cannot be determined"],
    not_configured: ["text-bg-secondary", "Not configured"],
  };
  const OUT = { pass: ["text-bg-success", "met"], fail: ["text-bg-danger", "not met"], unknown: ["text-bg-warning", "unknown"] };
  // Text with official source links (https://...) turned into links that open in a new tab. Text stays textContent.
  DLE.linkifySources = function (text) {
    return String(text).split(/(https:\/\/\S+)/).filter(Boolean).map((part) => /^https:\/\//.test(part)
      ? el("a", { href: part, target: "_blank", rel: "noopener noreferrer" }, part.replace(/^https:\/\/([^/]+)\/(?:.*\/)?/, "$1 · "))
      : part);
  };
  DLE.renderMinorDegree = function (container, d) {
    const [cls, label] = STATUS[d.status];
    container.replaceChildren(
      el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
        el("span", { class: `badge badge-status ${cls}` }, label),
        d.provisional ? el("span", { class: "badge badge-status text-bg-warning" }, "Provisional") : null,
        d.rule_set ? el("span", { class: "small text-secondary" }, `${d.rule_set.name} · ${d.rule_set.status.replace(/_/g, " ")}`
          + (d.rule_set.source_document ? ` · source: ${d.rule_set.source_document}` : "")) : null),
      el("p", { class: "mb-2" }, d.headline));
    if (d.rules.length) {
      const t = el("table", { class: "table table-sm align-middle table-stack" },
        el("thead", {}, el("tr", {}, ["Criterion", "Required", "Actual", "Result"].map((h) => el("th", { scope: "col" }, h)))),
        el("tbody", {}, d.rules.map((r) => { const [oc, ol] = OUT[r.outcome]; return el("tr", {},
          el("td", {}, r.label), el("td", {}, `${r.operator} ${r.required}`), el("td", {}, r.actual === null ? "—" : String(r.actual)),
          el("td", {}, el("span", { class: `badge badge-status ${oc}` }, ol))); })));
      DLE.labelCells(t);
      container.append(DLE.scrollRegion(t, "Minor Degree criteria"));
    }
    if (d.rule_set && d.rule_set.note) container.append(el("p", { class: "small text-secondary mb-1" }, DLE.linkifySources(d.rule_set.note)));
    (d.notes || []).forEach((n) => container.append(el("p", { class: "small text-secondary mb-1" }, n)));
    container.append(el("p", { class: "small text-secondary mb-0" }, d.advisory));
  };
})();
