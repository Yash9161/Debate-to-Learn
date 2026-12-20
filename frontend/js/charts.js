// Chart.js helper themed to DESIGN.md, with a text alternative for every chart.
// DLE.chartCard({ title, type, labels, datasets: [{label, data, color?}], stacked, emptyText, horizontal })
// A chart is drawn only when at least two categories have data; otherwise the figures are shown as text.
(function () {
  const { el } = DLE;
  // Palette from the design tokens (navy / blue / neutrals, state colours only for state). Keys kept for existing callers.
  const t = DLE.token;
  const C = { ink: t("--color-text-primary"), body: t("--color-text-secondary"), mute: t("--color-text-muted"), hairline: t("--color-border"),
    navy: t("--color-brand-navy"), blue: t("--color-action"), blueSoft: t("--color-brand-blue"), cyan: t("--color-brand-blue"),
    red: t("--color-danger"), amber: t("--color-warning"), green: t("--color-success"), grey: t("--color-text-muted"),
    surface: t("--color-surface") };
  DLE.colors = C;

  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.font.size = 12;   // --fs-caption
    Chart.defaults.color = C.body;
    Chart.defaults.borderColor = C.hairline;
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
    Chart.defaults.plugins.legend.labels.boxHeight = 10;
    // Tooltip: the solid surface with primary text, so it reads on both the light and the dark (Galaxy Crystal) tokens.
    Chart.defaults.plugins.tooltip.backgroundColor = C.surface;
    Chart.defaults.plugins.tooltip.titleColor = C.ink;
    Chart.defaults.plugins.tooltip.bodyColor = C.ink;
    Chart.defaults.plugins.tooltip.borderColor = C.hairline;
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.animation = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 300 };
  }

  DLE.chartCard = function (cfg) {
    const total = cfg.datasets.reduce((s, d) => s + d.data.reduce((a, b) => a + (Number(b) || 0), 0), 0);
    const summary = cfg.datasets.map((d) => `${d.label}: ` + cfg.labels.map((l, i) => `${l} ${d.data[i] ?? 0}`).join(", ")).join("; ");
    const titleId = DLE.nextId("chart");
    const body = el("div", { class: "card-body" }, el("h2", { class: "h6 mb-2", id: titleId }, cfg.title));
    const card = el("section", { class: "card h-100", "aria-labelledby": titleId }, body);
    if (!cfg.labels.length || total === 0) {
      body.append(el("p", { class: "small text-secondary mb-0" }, cfg.emptyText || "No data yet."));
      return card;
    }
    const nonZero = cfg.labels.filter((_, i) => cfg.datasets.some((d) => Number(d.data[i]) > 0)).length;
    const table = el("table", { class: "table table-sm mt-2 mb-0" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, DLE.visuallyHidden("Category")), ...cfg.datasets.map((d) => el("th", { scope: "col" }, d.label)))),
      el("tbody", {}, cfg.labels.map((l, i) => el("tr", {}, el("th", { scope: "row", class: "fw-normal" }, l), ...cfg.datasets.map((d) => el("td", {}, String(d.data[i] ?? 0)))))));
    if (nonZero < 2 && cfg.type !== "line") {
      // One category: a chart adds nothing. Show the figures.
      body.append(el("dl", { class: "status-list mb-0" }, cfg.labels.flatMap((l, i) => cfg.datasets
        .filter((d) => Number(d.data[i]) > 0)
        .map((d) => [el("dt", {}, cfg.datasets.length > 1 ? `${l} · ${d.label}` : l), el("dd", { class: "fw-semibold" }, String(d.data[i]))])).flat()));
      return card;
    }
    const canvas = el("canvas", { role: "img", "aria-label": `${cfg.title}. ${summary}` });
    body.append(el("div", { class: "chart-box" }, canvas),
      el("details", { class: "small mt-2" }, el("summary", {}, "Data table"), DLE.scrollRegion(table, `${cfg.title}: data`)));
    requestAnimationFrame(() => {
      if (!window.Chart) { canvas.replaceWith(el("p", { class: "small text-danger" }, "Chart library failed to load; see the numbers below.")); return; }
      const doughnut = cfg.type === "doughnut";
      const animate = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      new Chart(canvas, {
        type: cfg.type,
        data: { labels: cfg.labels, datasets: cfg.datasets.map((d) => ({
          label: d.label, data: d.data, backgroundColor: d.colors || d.color || C.blue, borderColor: doughnut ? C.surface : (d.border || d.color || C.blue),
          borderWidth: doughnut ? 2 : (cfg.type === "line" ? 2 : 0), borderRadius: cfg.type === "bar" ? 2 : 0, tension: 0,
          pointRadius: cfg.type === "line" ? 2 : 0, fill: false, maxBarThickness: 36 })) },
        options: {
          responsive: true, maintainAspectRatio: false, indexAxis: cfg.horizontal ? "y" : "x", animation: animate ? { duration: 150 } : false,
          cutout: doughnut ? "68%" : undefined,
          plugins: { legend: { display: doughnut || cfg.datasets.length > 1, position: "bottom" } },
          scales: doughnut ? {} : {
            x: { stacked: !!cfg.stacked, grid: { display: false } },
            y: { stacked: !!cfg.stacked, beginAtZero: true, ticks: { precision: 0 }, max: cfg.max },
          },
        },
      });
    });
    return card;
  };

  DLE.statCard = function (label, value, note, opts = {}) {
    return el("div", { class: "col" in opts ? opts.col : "col-6 col-lg-3" }, el("div", { class: "stat-card" },
      el("div", { class: "stat-label" }, label),
      el("div", { class: "stat-value" + (opts.muted ? " muted" : "") }, value),
      note ? el("div", { class: "stat-note" }, note) : null));
  };
})();
