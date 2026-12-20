// "Why this course fits me": the six reasons as a radar chart (0-100 each; a reason without data is left out, never
// drawn as 0), one plain sentence per reason with what it added, and up to three short paths
// you -> weak topic -> week of the course. DLE.renderWhy(box, data, { chart }) with data from /api/v2/recommendations/<id>/why.
(function () {
  const { el, icon } = DLE;

  function contribution(a, unit) {
    if (a.contribution === null || a.contribution === undefined) return "not used";
    if (unit === "shap") return `${a.contribution >= 0 ? "+" : ""}${a.contribution.toFixed(2)} (learned)`;
    return `+${a.contribution} points`;
  }

  function radar(d) {
    const labels = d.axes.map((a) => a.label);
    const values = d.axes.map((a) => a.value);
    const summary = d.axes.map((a) => `${a.label} ${a.value === null ? "no data" : a.value}`).join(", ");
    const canvas = el("canvas", { role: "img", "aria-label": `Six reasons, each 0 to 100: ${summary}` });
    const box = el("div", { class: "chart-box why-radar" }, canvas);
    requestAnimationFrame(() => {
      if (!window.Chart) { box.replaceWith(el("p", { class: "small text-secondary" }, "Chart library failed to load; see the list.")); return; }
      const C = DLE.colors || {};
      const fill = /^#[0-9a-f]{6}$/i.test(C.blue || "") ? `${C.blue}2E` : "transparent";   // ~18% of the action colour
      new Chart(canvas, {
        type: "radar",
        data: { labels, datasets: [{ label: "This course", data: values, spanGaps: false, borderColor: C.blue, backgroundColor: fill,
          pointBackgroundColor: C.blue, borderWidth: 2, pointRadius: 3 }] },
        options: { responsive: true, maintainAspectRatio: false, animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 150 },
          plugins: { legend: { display: false } },
          scales: { r: { min: 0, max: 100, ticks: { stepSize: 25, display: false }, pointLabels: { font: { size: 11 } } } } },
      });
    });
    return box;
  }

  function paths(d) {
    if (!d.paths.length) return el("p", { class: "small text-secondary mb-0" }, "No path found: none of your weak topics is covered by a week of this course, or no weak topics are recorded.");
    return el("ul", { class: "list-unstyled mb-0 why-paths" }, d.paths.map((p) => el("li", { class: "why-path" },
      p.map((n, i) => [i ? el("span", { class: "why-arrow", "aria-hidden": "true" }, icon("arrow-right")) : null,
        i ? DLE.visuallyHidden(i === 1 ? ": weak topic " : ", covered in ") : null,
        el("span", { class: `why-node why-${n.type}` }, n.label, n.detail ? el("span", { class: "why-detail" }, n.detail) : null)]).flat())));
  }

  DLE.renderWhy = function (box, d, { chart = true } = {}) {
    const list = el("ul", { class: "list-unstyled mb-0" }, d.axes.map((a) => el("li", { class: "mb-2" },
      el("div", { class: "d-flex justify-content-between gap-2" }, el("strong", {}, a.label),
        el("span", { class: "small text-secondary text-nowrap" }, a.value === null ? "no data" : `${a.value}/100 · ${contribution(a, d.contribution_unit)}`)),
      el("div", { class: "small" }, a.sentence))));
    box.replaceChildren(
      el("div", { class: "row g-3" },
        chart ? el("div", { class: "col-md-5" }, radar(d)) : null,
        el("div", { class: chart ? "col-md-7" : "col-12" }, list)),
      el("h3", { class: "h6 mt-3" }, "How it connects to you"),
      paths(d),
      el("p", { class: "small text-secondary mt-3 mb-0" }, d.note,
        d.missing && d.missing.length ? ` ${d.missing.length} of 6 reasons have no data and were left out.` : "",
        " Scores are heuristics, not probabilities."));
  };
})();
