// Renders /api/.../competency: summary, gaps, and per-course topic mastery with evidence.
// DLE.renderCompetency(container, data, { onDeleteEvidence(e) })  (delete shown only where allowed)
(function () {
  const { el, sampleBadge, fmt, plural, icon } = DLE;
  const STATUS = {
    met: ["text-bg-success", "Met"],
    gap: ["text-bg-danger", "Gap"],
    insufficient_evidence: ["text-bg-secondary", "Insufficient evidence"],
  };
  const pct = (x) => Math.round(x * 100) + "%";

  function bar(value, threshold) {
    const cls = value < threshold ? "bg-danger" : "bg-success";
    return el("div", { class: "d-flex align-items-center gap-2" },
      el("div", { class: "progress flex-grow-1 mastery-bar", role: "progressbar", "aria-label": "Mastery",
        "aria-valuenow": String(Math.round(value * 100)), "aria-valuemin": "0", "aria-valuemax": "100" },
        el("div", { class: `progress-bar ${cls} w-pct-${Math.round(value * 20) * 5}` })),
      el("span", { class: "small fw-semibold" }, pct(value)));
  }

  function evidenceList(t, course, opts) {
    if (!t.evidence.length) return el("p", { class: "small text-secondary mb-0" }, t.reason || "No evidence.");
    return el("ul", { class: "small mb-0 ps-3" }, t.evidence.map((e) => el("li", {},
      `${e.assessment_name}: ${e.score} / ${e.max_score}`,
      e.outcome_code ? ` (via ${e.outcome_code})` : "",
      e.assessed_on ? ` · ${DLE.when(e.assessed_on, { time: false })}` : "",
      e.recorded_by ? ` · recorded by ${e.recorded_by}` : "",
      e.is_sample ? sampleBadge() : null,
      opts.onDeleteEvidence && course.can_record
        ? el("button", { class: "btn btn-link btn-sm text-danger p-0 ms-2", type: "button", "aria-label": `Delete ${e.assessment_name}`,
          onclick: async () => {
            const ok = await DLE.confirmDialog({ title: `Delete "${e.assessment_name}"?`, danger: true, confirmLabel: "Delete",
              message: "This assessment record is removed permanently and mastery is recalculated without it." });
            if (ok) opts.onDeleteEvidence(e, { confirmed: true });
          } }, "Delete")
        : null)));
  }

  DLE.renderCompetency = function (container, d, opts = {}) {
    const thr = d.settings.mastery_threshold;
    const tot = d.totals;
    const stat = (label, value, note) => el("div", { class: "col-6 col-md-3" }, el("div", { class: "stat-card" },
      el("div", { class: "stat-label" }, label), el("div", { class: "stat-value" }, value), el("div", { class: "stat-note" }, note)));
    container.replaceChildren(
      el("div", { class: "row g-3 mb-3" },
        stat("Topics", String(tot.topics), "in approved syllabi of enrolled courses"),
        stat("Met", String(tot.met), `mastery ≥ ${pct(thr)}`),
        stat("Gaps", String(tot.gap), `mastery < ${pct(thr)}`),
        stat("Insufficient evidence", String(tot.insufficient), `fewer than ${plural(d.settings.min_assessments, "assessment")}`)),
      el("p", { class: "small text-secondary" }, d.note,
        " Topics without enough evidence are not counted as gaps."));

    if (d.gaps.length) {
      container.append(el("div", { class: "alert alert-danger" }, el("strong", {}, `Gaps (${d.gaps.length}): `),
        d.gaps.map((g) => `${g.course_code} – ${g.text} (${pct(g.mastery)})`).join("; ")));
    }

    if (!d.courses.length) container.append(DLE.emptyState("No enrolments recorded", "Topic competency appears once the student is enrolled in a course with an approved syllabus."));
    for (const c of d.courses) {
      const head = el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
        el("h3", { class: "h6 mb-0" }, `${c.course_code} – ${c.course_title}`), c.is_sample ? sampleBadge() : null,
        c.version ? el("span", { class: "small text-secondary" }, `syllabus ${c.version.label}`) : null,
        el("span", { class: "small text-secondary ms-auto" },
          `${c.counts.met} met · ${c.counts.gap} gap · ${c.counts.insufficient} insufficient`));
      if (!c.version) {
        container.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" }, head,
          el("p", { class: "small text-secondary mb-0" }, c.note))));
        continue;
      }
      const body = el("tbody");
      for (const t of c.topics) {
        const [cls, label] = STATUS[t.status];
        body.append(el("tr", {},
          el("td", { class: "small text-secondary", "data-label": "Unit" }, t.unit_no ? `Unit ${t.unit_no}` : "—"),
          el("td", {}, t.text),
          el("td", {}, el("span", { class: `badge badge-status ${cls}` }, label)),
          el("td", { class: "mastery-cell" }, t.mastery === null ? el("span", { class: "small text-secondary" }, "—") : bar(t.mastery, thr)),
          el("td", {}, el("details", {}, el("summary", { class: "small" }, plural(t.n, "record")), evidenceList(t, c, opts)))));
      }
      container.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" }, head,
        (() => { const t = el("table", { class: "table table-sm align-middle mb-0 table-stack" },
          el("thead", {}, el("tr", {}, ["Unit", "Topic", "Status", "Mastery", "Evidence"].map((h) => el("th", { scope: "col" }, h)))), body);
          DLE.labelCells(t); return DLE.scrollRegion(t, `${c.course_code} topics`); })())));
    }
  };
})();
