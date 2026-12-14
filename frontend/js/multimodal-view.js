// Multimodal AI views shared by the student, faculty and admin pages.
//   DLE.multimodalExplainer({compact})  - plain-language "how the AI reads each kind of input" diagram
//   DLE.modalitiesPanel(modalities)      - "How the AI decided" for one recommendation
// Every value shown comes from the API; nothing is computed or filled in here.
(function () {
  const { el } = DLE;

  const MODES = {
    text: { icon: "file-text", short: "Syllabus text", how: "Reads your syllabus topics and the course outline, and measures how close their meanings are (text model)." },
    speech: { icon: "mic", short: "What the video says", how: "Listens to the first minutes of the course's introduction video and turns speech into text (speech model), then compares it with your weak topics." },
    visual: { icon: "image", short: "What the video shows", how: "Looks at key frames and the thumbnail (image model): slides, equations, code, diagrams, and how close they look to your weak topics." },
    history: { icon: "chart-column", short: "Your score history", how: "Follows your dated marks per topic. If a topic is getting worse, it counts more." },
    records: { icon: "database", short: "Course records", how: "Uses prerequisites, run dates and how recently the course data was checked." },
    faculty: { icon: "users", short: "Faculty input", how: "Uses topics your teachers flagged as needing support." },
  };
  const ORDER = ["text", "speech", "visual", "history", "records", "faculty"];
  const STATUS = {
    used: ["Used", "text-bg-success"],
    not_available: ["Not available", "text-bg-warning"],
    no_data: ["No data yet", "text-bg-light border"],
  };

  function meter(value, label) {
    if (value === null || value === undefined) return null;
    const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
    return el("div", { class: "d-flex align-items-center gap-2 mm-meter-row" },
      el("div", { class: "progress flex-grow-1 mm-meter", role: "progressbar", "aria-label": label,
        "aria-valuenow": String(pct), "aria-valuemin": "0", "aria-valuemax": "100" },
        el("div", { class: `progress-bar w-pct-${Math.round(pct / 5) * 5}` })),
      el("span", { class: "small fw-semibold mm-meter-value" }, value.toFixed(2)));
  }

  DLE.multimodalExplainer = function ({ compact = false } = {}) {
    const steps = ORDER.map((k) => el("li", { class: "mm-step" },
      el("span", { class: "mm-step-icon" }, DLE.icon(MODES[k].icon)),
      el("span", { class: "mm-step-text" }, el("strong", {}, MODES[k].short),
        compact ? null : el("span", { class: "d-block small text-secondary" }, MODES[k].how))));
    return el("div", { class: "mm-explainer" },
      el("ol", { class: "mm-steps", "aria-label": "Kinds of input the AI reads" }, steps),
      el("div", { class: "mm-fuse", "aria-hidden": "true" }, DLE.icon("arrow-right")),
      el("div", { class: "mm-result" },
        el("span", { class: "mm-step-icon" }, DLE.icon("brain")),
        el("span", {}, el("strong", {}, "One ranked list, with reasons"),
          el("span", { class: "d-block small text-secondary" },
            "Each input becomes a number between 0 and 1. The numbers are weighted and added up into a ranking score "
            + "(a heuristic, not a probability). Anything missing is left out and named, never guessed."))));
  };

  function trendList(trends) {
    return el("ul", { class: "small mb-0 ps-3 mt-1" }, trends.map((t) => el("li", {},
      DLE.icon(t.direction === "falling" ? "trending-down" : t.direction === "rising" ? "trending-up" : "minus",
        { cls: t.direction === "falling" ? "text-danger me-1" : "me-1" }),
      `${t.text}: ${Math.round(t.first * 100)}% → ${Math.round(t.last * 100)}% over ${t.n} dated assessments (${t.from} to ${t.to}), ${t.direction}`)));
  }

  DLE.modalitiesPanel = function (modalities) {
    if (!modalities || !modalities.length) {
      return el("p", { class: "small text-secondary mb-0" },
        "This recommendation was made before the multimodal step existed. Refresh recommendations to see how each input was used.");
    }
    const byKey = Object.fromEntries(modalities.map((m) => [m.key, m]));
    const used = modalities.filter((m) => m.status === "used").length;
    const rows = ORDER.filter((k) => byKey[k]).map((k) => {
      const m = byKey[k];
      const [label, cls] = STATUS[m.status] || [m.status, "text-bg-light border"];
      return el("li", { class: `mm-mode mm-${m.status}` },
        el("span", { class: "mm-step-icon" }, DLE.icon(MODES[k].icon)),
        el("div", { class: "flex-grow-1 min-w-0" },
          el("div", { class: "d-flex flex-wrap align-items-center gap-2" },
            el("span", { class: "fw-semibold small" }, m.label),
            el("span", { class: `badge badge-status ${cls}` }, label)),
          meter(m.value, m.label),
          el("p", { class: "small mb-0 mt-1" }, m.summary),
          m.moment ? el("blockquote", { class: "mm-quote small mb-0 mt-1" },
            el("span", { class: "visually-hidden" }, "From the video: "),
            `“${m.moment.text}”`, m.moment.start !== null && m.moment.start !== undefined
              ? el("span", { class: "text-secondary" }, ` (at ${Math.floor(m.moment.start / 60)}:${String(Math.round(m.moment.start % 60)).padStart(2, "0")})`) : null) : null,
          m.trends ? trendList(m.trends) : null));
    });
    return el("div", { class: "mm-panel" },
      el("p", { class: "small mb-2" }, `The AI combined ${used} of ${modalities.length} kinds of input for this course. `,
        el("span", { class: "text-secondary" }, "Grey ones had no data, so they were left out instead of guessed.")),
      el("ul", { class: "mm-modes list-unstyled mb-0" }, rows));
  };
})();
