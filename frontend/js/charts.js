// Chart.js helper themed to DESIGN.md, with a text alternative for every chart.
// DLE.chartCard({ title, type, labels, datasets: [{label, data, color?}], stacked, emptyText, horizontal })
(function () {
  const { el } = DLE;
  const C = { ink: "#171717", body: "#4d4d4d", mute: "#6b6b6b", hairline: "#ebebeb", blue: "#0070f3",
    blueSoft: "#d3e5ff", red: "#ee0000", amber: "#f5a623", grey: "#a1a1a1", cyan: "#00dfd8" };
  DLE.colors = C;

  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.font.size = 12;
    Chart.defaults.color = C.body;
    Chart.defaults.borderColor = C.hairline;
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
    Chart.defaults.plugins.legend.labels.boxHeight = 10;
    Chart.defaults.plugins.tooltip.backgroundColor = C.ink;
    Chart.defaults.animation = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 300 };
  }

  DLE.chartCard = function (cfg) {
    const total = cfg.datasets.reduce((s, d) => s + d.data.reduce((a, b) => a + (Number(b) || 0), 0), 0);
    const summary = cfg.datasets.map((d) => `${d.label}: ` + cfg.labels.map((l, i) => `${l} ${d.data[i] ?? 0}`).join(", ")).join("; ");
    const body = el("div", { class: "card-body" }, el("div", { class: "eyebrow mb-2" }, cfg.title));
    const card = el("section", { class: "card h-100" }, body);
    if (!cfg.labels.length || total === 0) {
      body.append(el("p", { class: "small text-secondary mb-0" }, cfg.emptyText || "No data yet."));
      return card;
    }
    const canvas = el("canvas", { role: "img", "aria-label": `${cfg.title}. ${summary}` });
    body.append(el("div", { class: "chart-box" }, canvas),
      el("details", { class: "small mt-2" }, el("summary", {}, "Show the numbers"),
        el("table", { class: "table table-sm mt-2 mb-0" },
          el("thead", {}, el("tr", {}, el("th", {}, ""), ...cfg.datasets.map((d) => el("th", {}, d.label)))),
          el("tbody", {}, cfg.labels.map((l, i) => el("tr", {}, el("td", {}, l), ...cfg.datasets.map((d) => el("td", {}, String(d.data[i] ?? 0)))))))));
    requestAnimationFrame(() => {
      if (!window.Chart) { canvas.replaceWith(el("p", { class: "small text-danger" }, "Chart library failed to load; see the numbers below.")); return; }
      const doughnut = cfg.type === "doughnut";
      new Chart(canvas, {
        type: cfg.type,
        data: { labels: cfg.labels, datasets: cfg.datasets.map((d) => ({
          label: d.label, data: d.data, backgroundColor: d.colors || d.color || C.blue, borderColor: doughnut ? "#fff" : (d.border || d.color || C.blue),
          borderWidth: doughnut ? 2 : (cfg.type === "line" ? 2 : 0), borderRadius: cfg.type === "bar" ? 4 : 0, tension: 0.3,
          pointRadius: cfg.type === "line" ? 2 : 0, fill: false, maxBarThickness: 36 })) },
        options: {
          responsive: true, maintainAspectRatio: false, indexAxis: cfg.horizontal ? "y" : "x",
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
    return el("div", { class: opts.col || "col-6 col-lg-3" }, el("div", { class: "stat-card" },
      el("div", { class: "stat-label" }, label),
      el("div", { class: "stat-value" + (opts.muted ? " muted" : "") }, value),
      note ? el("div", { class: "stat-note" }, note) : null));
  };
})();
