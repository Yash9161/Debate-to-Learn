// Renders the latest recommendation run: DLE.renderRecommendations(container, data, { onRun })
(function () {
  const { el, sampleBadge } = DLE;
  const FACTORS = [["coverage", "Gap coverage"], ["prereq_fit", "Prerequisite fit"], ["availability", "Availability"],
    ["freshness", "Data freshness"], ["faculty_priority", "Faculty priority"], ["redundancy", "Redundancy (penalty)"]];
  const WEIGHT_KEY = { redundancy: "redundancy_penalty" };
  const AVAIL = { running: "text-bg-success", upcoming: "text-bg-info", ended: "text-bg-secondary", unknown: "text-bg-light border" };
  const FRESH = { verified: "text-bg-success", stale: "text-bg-warning", unverified: "text-bg-secondary", sample: "badge-sample" };
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  const CONF = { high: "text-bg-success", medium: "text-bg-warning", low: "text-bg-danger" };

  async function explain(item, box, btn) {
    btn.disabled = true;
    const r = await DLE.api(`/api/recommendations/${item.id}/explanation`);
    btn.disabled = false;
    if (!r.ok) { box.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
    const x = r.data;
    const c = x.confidence;
    const fresh = x.data_freshness;
    box.replaceChildren(
      el("div", { class: "explain-box" },
        el("div", { class: "eyebrow mb-2" }, "Why this course"),
        ...x.explanation.sentences.map((s) => el("p", { class: "small mb-2" }, s)),
        el("div", { class: "eyebrow mt-3 mb-1" }, "Weight breakdown"),
        el("ul", { class: "small mb-2" }, x.explanation.breakdown.map((b) => el("li", {},
          `${b.name}: value ${b.value.toFixed(2)} × weight ${b.weight} → ${b.contribution >= 0 ? "+" : ""}${b.contribution.toFixed(3)}`
          + (b.share !== null ? ` (${Math.round(b.share * 100)}% of the positive part)` : "")))),
        el("div", { class: "eyebrow mt-3 mb-1" }, `Confidence ${Math.round(c.value * 100)}/100 · ${c.level}`),
        el("p", { class: "small text-secondary mb-1" }, c.note),
        el("ul", { class: "small mb-2" }, c.components.map((k) => el("li", {}, `${k.label}: ${Math.round(k.value * 100)}/100`))),
        c.to_raise.length ? el("p", { class: "small mb-2" }, el("strong", {}, "To raise confidence: "), c.to_raise.join(" ")) : null,
        x.explanation.uncertainty.length ? el("p", { class: "small mb-2" }, el("strong", {}, "Uncertainty: "), [...new Set(x.explanation.uncertainty)].join(" ")) : null,
        el("div", { class: "eyebrow mt-3 mb-1" }, "Data used"),
        el("ul", { class: "small mb-0" },
          el("li", {}, `Recommendation generated ${String(fresh.recommendation_generated_at).replace("T", " ").slice(0, 16)} UTC`),
          el("li", {}, `NPTEL matching run ${fresh.matching_run_at ? String(fresh.matching_run_at).replace("T", " ").slice(0, 16) + " UTC" : "—"}`),
          el("li", {}, `Latest topic assessment ${fresh.latest_evidence_on || "—"}`),
          el("li", {}, `NPTEL record last verified ${fresh.nptel_last_verified || "never"}`))));
  }

  function factorTable(item, weights) {
    return el("table", { class: "table table-sm small mb-0" },
      el("thead", {}, el("tr", {}, ["Factor", "Value (0–1)", "Weight", "Contribution"].map((h) => el("th", {}, h)))),
      el("tbody", {}, FACTORS.map(([k, label]) => {
        const c = item.contributions[k];
        return el("tr", {}, el("td", {}, label), el("td", {}, item.factors[k].toFixed(2)),
          el("td", {}, String(weights[WEIGHT_KEY[k] || k])),
          el("td", { class: c < 0 ? "text-danger" : "" }, (c >= 0 ? "+" : "") + c.toFixed(3)));
      }),
      el("tr", { class: "fw-semibold" }, el("td", { colspan: 3 }, "Score (limited to 0–1)"), el("td", {}, item.score.toFixed(3)))));
  }

  function explainRow(item) {
    const box = el("div", { class: "mt-2" });
    const btn = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Explain this recommendation");
    btn.addEventListener("click", () => explain(item, box, btn));
    return el("div", { class: "mb-2" }, btn, box);
  }

  function card(item, run) {
    const gaps = item.matched_gaps.map((g) => el("li", {},
      `${g.course_code}: ${g.text} — your mastery ${pct(g.mastery)}; matched `,
      el("em", {}, g.module_title || "course title"), g.week_no ? ` (week ${g.week_no})` : "",
      `, similarity ${g.similarity.toFixed(2)} (${g.band})`));
    const flags = item.flags.length ? el("div", { class: "alert alert-warning small py-2 mb-2" }, el("strong", {}, "Uncertainty: "),
      el("ul", { class: "mb-0 ps-3" }, [...new Map(item.flags.map((f) => [f.message, f])).values()].map((f) => el("li", {}, f.message)))) : null;
    return el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
      el("div", { class: "d-flex flex-wrap align-items-start gap-2" },
        el("span", { class: "badge text-bg-dark" }, "#" + item.rank),
        el("div", { class: "flex-grow-1" },
          el("h3", { class: "h6 mb-1" }, item.title, item.is_sample ? sampleBadge() : null),
          el("div", { class: "small text-secondary" }, [item.external_id, item.institute, item.duration_weeks && `${item.duration_weeks} weeks`].filter(Boolean).join(" · "))),
        el("div", { class: "text-end" },
          el("span", { class: "badge text-bg-primary fs-6", title: "Heuristic ranking score, not a probability" }, `Score ${item.score.toFixed(2)}`),
          el("div", { class: "mt-1" }, el("span", { class: `badge badge-status ${CONF[item.confidence_level]}`, title: "Heuristic confidence in the data behind this recommendation, not a probability" },
            `Confidence ${Math.round(item.confidence * 100)}/100 · ${item.confidence_level}`)))),
      el("div", { class: "d-flex flex-wrap gap-2 my-2" },
        el("span", { class: `badge badge-status ${AVAIL[item.availability.status]}` }, item.availability.label),
        el("span", { class: `badge badge-status ${FRESH[item.freshness.status]}` }, item.freshness.label),
        item.url ? el("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", class: "small ms-auto" }, "Official page ↗") : null),
      el("div", { class: "small fw-semibold mt-2" }, `Addresses ${item.matched_gaps.length} of your ${item.matched_gaps.length + item.unmatched_gaps.length} gap topic(s):`),
      el("ul", { class: "small mb-2" }, gaps),
      flags,
      explainRow(item),
      el("details", {}, el("summary", { class: "small" }, "How this score was calculated"),
        el("div", { class: "table-responsive mt-2" }, factorTable(item, run.weights)),
        item.prerequisites.length ? el("div", { class: "small mt-2" }, el("strong", {}, "Prerequisites: "),
          item.prerequisites.map((p) => `${p.label} (${p.state})`).join("; ")) : null)));
  }

  function whyNotBox(urlFor) {
    const sel = el("select", { class: "form-select form-select-sm", "aria-label": "NPTEL course" });
    const btn = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Why not?");
    const out = el("div", { class: "mt-2" });
    DLE.api("/api/nptel/courses").then((r) => {
      if (r.ok) r.data.items.forEach((n) => sel.append(el("option", { value: n.id }, n.title)));
    });
    btn.addEventListener("click", async () => {
      if (!sel.value) return;
      const r = await DLE.api(urlFor(sel.value));
      if (!r.ok) { out.replaceChildren(DLE.alertBox("warning", r.data.error)); return; }
      out.replaceChildren(el("div", { class: "explain-box" }, ...r.data.reasons.map((s) => el("p", { class: "small mb-1" }, s))));
    });
    return el("section", { class: "mt-3" }, el("div", { class: "eyebrow mb-2" }, "Why was a course not recommended?"),
      el("div", { class: "d-flex gap-2" }, el("div", { class: "flex-grow-1" }, sel), btn), out);
  }

  DLE.renderRecommendations = function (container, d, opts = {}) {
    container.replaceChildren();
    const runBtn = opts.onRun ? el("button", { class: "btn btn-primary btn-sm", type: "button" },
      d.run ? "Refresh recommendations" : "Generate recommendations") : null;
    if (runBtn) runBtn.addEventListener("click", async () => {
      runBtn.disabled = true; runBtn.textContent = "Working…";
      await opts.onRun();
    });
    container.append(el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
      el("div", { class: "small text-secondary flex-grow-1" },
        d.run ? `Generated ${d.run.created_at.replace("T", " ").slice(0, 16)} UTC by ${d.run.created_by_name || "—"} · weights set #${d.run.weight_set_id}`
          : "No recommendations have been generated yet."), runBtn));
    if (!d.run) return;
    container.append(el("p", { class: "small text-secondary" }, d.run.score_note,
      " Recommendations are built only from topic-level gaps, NPTEL matches, prerequisites, run dates and data freshness."));
    if (d.run.reason) {
      container.append(el("div", { class: "alert alert-info" }, d.run.reason_text));
      return;
    }
    d.recommended.forEach((it) => container.append(card(it, d.run)));
    if (opts.whyNotUrl) container.append(whyNotBox(opts.whyNotUrl));
    if (d.other_candidates.length) {
      container.append(el("details", { class: "mt-2" }, el("summary", { class: "small" }, `Other candidates (${d.other_candidates.length})`),
        el("ul", { class: "small mt-2" }, d.other_candidates.map((c) => el("li", {},
          `#${c.rank} ${c.title} — score ${c.score.toFixed(2)}, covers ${c.matched_gaps.length} gap(s)`)))));
    }
  };
})();
