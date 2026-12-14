// Renders the latest recommendation run: DLE.renderRecommendations(container, data, { onRun })
(function () {
  const { el } = DLE;
  const FACTORS = [["coverage", "Gap coverage"], ["prereq_fit", "Prerequisite fit"], ["availability", "Availability"],
    ["freshness", "Data freshness"], ["faculty_priority", "Faculty priority"], ["redundancy", "Redundancy (penalty)"]];
  const WEIGHT_KEY = { redundancy: "redundancy_penalty" };
  const AVAIL = { running: "text-bg-success", upcoming: "text-bg-info", ended: "text-bg-secondary", unknown: "text-bg-light border", self_paced: "text-bg-success" };
  const FRESH = { verified: "text-bg-success", collected: "text-bg-info", stale: "text-bg-warning", unverified: "text-bg-secondary" };
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  const CONF = { high: "text-bg-success", medium: "text-bg-warning", low: "text-bg-danger" };

  async function explain(item, box, btn) {
    const r = await DLE.busy(btn, () => DLE.api(`/api/recommendations/${item.id}/explanation`));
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
          el("li", {}, `Recommendation generated ${DLE.when(fresh.recommendation_generated_at)}`),
          el("li", {}, `NPTEL matching run ${fresh.matching_run_at ? DLE.when(fresh.matching_run_at) : "—"}`),
          el("li", {}, `Latest topic assessment ${fresh.latest_evidence_on || "—"}`),
          el("li", {}, `NPTEL record last verified ${fresh.nptel_last_verified || "never"}`)),
        x.can_rate ? ratingBox(item.id, x.my_rating) : null));
  }

  // Explanation-quality rating (1-5), used only for the evaluation report.
  function ratingBox(recId, mine) {
    const id = "rate-" + recId;
    const sel = el("select", { class: "form-select form-select-sm", id },
      el("option", { value: "" }, "Choose…"),
      ...[[5, "5 – very useful"], [4, "4"], [3, "3"], [2, "2"], [1, "1 – not useful"]].map(([v, l]) => el("option", { value: v }, l)));
    sel.value = mine ? String(mine.rating) : "";
    const comment = el("input", { class: "form-control form-control-sm", id: id + "-c", maxlength: 1000,
      placeholder: "What was unclear or missing? (optional)" });
    comment.value = (mine && mine.comment) || "";
    const save = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, mine ? "Update rating" : "Save rating");
    const msg = el("div", { class: "small mt-1" });
    save.addEventListener("click", async () => {
      save.disabled = true;
      const r = await DLE.api(`/api/recommendations/${recId}/explanation-rating`, { method: "PUT",
        body: { rating: sel.value, comment: comment.value } });
      save.disabled = false;
      if (!r.ok) { DLE.setAlert(msg, "danger", r.data.error); return; }
      DLE.setAlert(msg, null, ""); save.textContent = "Update rating";
      DLE.toast("Thanks — your rating was saved.");
    });
    return el("div", { class: "mt-3 pt-2 border-top" },
      el("div", { class: "eyebrow mb-1" }, "How useful was this explanation?"),
      el("div", { class: "row g-2 align-items-end" },
        el("div", { class: "col-md-3" }, el("label", { class: "form-label small visually-hidden", for: id }, "Rating"), sel),
        el("div", { class: "col-md-6" }, el("label", { class: "form-label small visually-hidden", for: id + "-c" }, "Comment"), comment),
        el("div", { class: "col-md-3" }, save)),
      msg, el("p", { class: "small text-secondary mb-0 mt-1" }, "Ratings are used only to evaluate explanation quality; they do not change recommendations."));
  }

  function factorTable(item, run) {
    const weights = { ...run.weights, multimodal: run.multimodal ? run.multimodal.weight : null };
    const rows = FACTORS.slice();
    if (item.contributions.multimodal !== undefined) rows.splice(5, 0, ["multimodal", "Intro video match (multimodal)"]);
    return el("table", { class: "table table-sm small mb-0" },
      el("thead", {}, el("tr", {}, ["Factor", "Value (0–1)", "Weight", "Contribution"].map((h) => el("th", {}, h)))),
      el("tbody", {}, rows.map(([k, label]) => {
        const c = item.contributions[k];
        return el("tr", {}, el("td", {}, label), el("td", {}, item.factors[k].toFixed(2)),
          el("td", {}, String(weights[WEIGHT_KEY[k] || k])),
          el("td", { class: c < 0 ? "text-danger" : "" }, (c >= 0 ? "+" : "") + c.toFixed(3)));
      }),
      el("tr", { class: "fw-semibold" }, el("td", { colspan: 3 }, "Score (limited to 0–1)"), el("td", {}, item.score.toFixed(3)))));
  }

  function explainRow(item) {
    const box = el("div", { class: "mt-2" });
    const btn = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Why this course?");
    btn.addEventListener("click", () => explain(item, box, btn));
    return el("div", { class: "mt-3" }, btn, box);
  }

  // Faculty feedback (accept / reject / correct with a reason) on one recommended course.
  const DECISION = { accept: "Accept", reject: "Reject", correct: "Correct (suggest another course)" };
  const CONSENSUS = { accepted: "text-bg-success", rejected: "text-bg-danger", conflicting: "text-bg-warning" };
  function feedbackBox(item, fb) {
    const entry = fb.items[item.id] || { all: [], mine: null, consensus: null };
    const mine = entry.mine || {};
    const decision = el("select", { class: "form-select form-select-sm", required: true },
      el("option", { value: "" }, "Choose…"), ...Object.entries(DECISION).map(([k, l]) => el("option", { value: k }, l)));
    decision.value = mine.decision || "";
    // Better course: searched as you type (the catalogue has thousands of courses).
    const picker = DLE.coursePicker({ label: "Better course", exclude: item.nptel_course_id,
      hint: mine.corrected_title ? `Currently: ${mine.corrected_title}. Search to change it.` : "Type at least 2 letters to search." });
    const courseWrap = el("div", { class: "col-md-6" }, picker.node);
    const reason = el("textarea", { class: "form-control form-control-sm", rows: 2, maxlength: 1000 });
    reason.value = mine.reason || "";
    const save = el("button", { class: "btn btn-sm btn-primary", type: "submit" }, entry.mine ? "Update my feedback" : "Save feedback");
    const msg = el("div", { "aria-live": "assertive" });
    const form = el("form", { novalidate: true });
    const sync = () => courseWrap.classList.toggle("d-none", decision.value !== "correct");
    decision.addEventListener("change", () => { sync(); DLE.setFieldError(reason, null); });
    sync();
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.replaceChildren();
      if (!DLE.validateForm(form)) return;
      const needsReason = decision.value === "reject" || decision.value === "correct";
      if (needsReason && !reason.value.trim()) { DLE.setFieldError(reason, "Give a reason when rejecting or correcting."); reason.focus(); return; }
      const body = { decision: decision.value, reason: reason.value };
      if (decision.value === "correct") {
        const chosen = picker.value();
        const id = chosen ? chosen.id : mine.corrected_nptel_course_id;
        if (!id) { DLE.setFieldError(picker.input, "Choose the course that should have been recommended."); picker.input.focus(); return; }
        body.corrected_nptel_course_id = id;
      }
      const r = await DLE.busy(save, () => DLE.api(`/api/recommendations/${item.id}/feedback`, { method: "PUT", body }));
      if (!r.ok) { DLE.showApiError(form, r, msg); return; }
      DLE.toast("Feedback saved.");
      if (fb.onSaved) fb.onSaved();
    });
    const others = entry.all.length ? el("ul", { class: "small mb-2 ps-3" }, entry.all.map((x) => el("li", {},
      el("strong", {}, x.by + (x.mine ? " (you)" : "")), `: ${x.decision}`,
      x.corrected_title ? `, suggests ${x.corrected_title}` : "", x.reason ? ` — “${x.reason}”` : ""))) : null;
    form.append(el("div", { class: "row g-2 align-items-start" },
      el("div", { class: "col-md-6" }, DLE.field({ label: "Your decision", input: decision, cls: "mb-0" })),
      courseWrap,
      el("div", { class: "col-12" }, DLE.field({ label: "Reason", input: reason, hint: "Required when rejecting or correcting.", optional: true, cls: "mb-0" })),
      el("div", { class: "col-12" }, msg, save)));
    return el("details", { class: "mt-2 feedback-box" }, el("summary", { class: "small" }, "Faculty feedback ",
      entry.consensus ? el("span", { class: `badge badge-status ${CONSENSUS[entry.consensus]}` }, entry.consensus)
        : el("span", { class: "text-secondary" }, "(none yet)")),
      el("div", { class: "mt-2" }, others, form,
        el("p", { class: "small text-secondary mt-2 mb-0" }, fb.mode)));
  }

  function card(item, run, opts = {}) {
    const total = item.matched_gaps.length + item.unmatched_gaps.length;
    const gaps = item.matched_gaps.map((g) => el("li", {},
      el("span", { class: "fw-semibold" }, g.text), ` (${g.course_code}, mastery ${pct(g.mastery)})`,
      el("div", { class: "text-secondary" }, "Matched ", el("em", {}, g.module_title || "the course description"),
        g.week_no ? ` (week ${g.week_no})` : "", `, similarity ${g.similarity.toFixed(2)}, ${g.band}`)));
    const notes = [...new Map(item.flags.map((f) => [f.message, f])).values()];
    const titleId = DLE.nextId("rec");
    return el("article", { class: "card mb-3", "aria-labelledby": titleId }, el("div", { class: "card-body" },
      el("div", { class: "small text-secondary mb-1" }, [`#${item.rank}`, item.provider, item.institute,
        item.duration_weeks && `${item.duration_weeks} weeks`].filter(Boolean).join(" · ")),
      el("h3", { class: "h5 mb-1", id: titleId }, item.title),
      el("p", { class: "mb-2" }, `Covers ${item.matched_gaps.length} of ${DLE.plural(total, "gap topic")}. `,
        el("span", { class: "text-secondary small", title: "Heuristic ranking score and confidence, not probabilities" },
          `Score ${item.score.toFixed(2)} · confidence ${Math.round(item.confidence * 100)}/100 (${item.confidence_level})`)),
      el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-3" },
        el("span", { class: `badge badge-status ${AVAIL[item.availability.status]}` }, item.availability.label),
        el("span", { class: `badge badge-status ${FRESH[item.freshness.status]}` }, item.freshness.label),
        item.url ? el("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", class: "small d-inline-flex align-items-center gap-1" },
          "Official page", DLE.icon("external-link"), DLE.visuallyHidden(" (opens in a new tab)")) : null),
      el("details", { class: "mb-2", open: true }, el("summary", { class: "small fw-semibold" }, "Gap topics it covers"),
        el("ul", { class: "small mt-2 mb-0 ps-3 d-grid gap-1" }, gaps),
        item.unmatched_gaps.length ? el("p", { class: "small text-secondary mt-2 mb-0" },
          "Not covered: " + item.unmatched_gaps.map((g) => g.text).join(", ")) : null),
      notes.length ? el("details", { class: "mb-2" }, el("summary", { class: "small" },
          DLE.icon("triangle-alert", { cls: "text-warning me-1" }), `${DLE.plural(notes.length, "thing")} to be aware of`),
        el("ul", { class: "small mt-2 mb-0 ps-3" }, notes.map((f) => el("li", {}, f.message)))) : null,
      el("details", { class: "mb-2 mm-details", open: item.rank === 1 ? true : null },
        el("summary", { class: "small fw-semibold" }, DLE.icon("brain", { cls: "me-1" }), "How the AI decided (multimodal)"),
        el("div", { class: "mt-2" }, DLE.modalitiesPanel(item.modalities))),
      el("details", { class: "mb-2" }, el("summary", { class: "small" }, "How the score was calculated"),
        el("div", { class: "mt-2" }, DLE.scrollRegion(factorTable(item, run), "Score calculation")),
        item.prerequisites.length ? el("div", { class: "small mt-2" }, el("strong", {}, "Prerequisites: "),
          item.prerequisites.map((p) => `${p.label} (${p.state})`).join("; ")) : null),
      explainRow(item),
      opts.feedback ? feedbackBox(item, opts.feedback) : null));
  }

  function whyNotBox(urlFor) {
    const out = el("div", { class: "mt-2", "aria-live": "polite" });
    const picker = DLE.coursePicker({ label: "Course", hint: "Search any course to see why it was not recommended." });
    const btn = el("button", { class: "btn btn-outline-secondary", type: "button" }, "Explain");
    btn.addEventListener("click", async () => {
      const c = picker.value();
      if (!c) { DLE.setFieldError(picker.input, "Choose a course from the list first."); picker.input.focus(); return; }
      const r = await DLE.busy(btn, () => DLE.api(urlFor(c.id)));
      if (!r.ok) { out.replaceChildren(DLE.alertBox("warning", r.data.error)); return; }
      out.replaceChildren(el("div", { class: "explain-box" }, el("div", { class: "small fw-semibold mb-1" }, c.title),
        ...r.data.reasons.map((s) => el("p", { class: "small mb-1" }, s))));
    });
    return el("section", { class: "mt-4 pt-3 border-top", "aria-label": "Why was a course not recommended?" },
      el("h3", { class: "h6 mb-2" }, "Why was a course not recommended?"),
      el("div", { class: "row g-2 align-items-start" }, el("div", { class: "col-md-8" }, picker.node),
        el("div", { class: "col-md-4 pt-md-4 mt-md-1" }, btn)), out);
  }

  DLE.renderRecommendations = function (container, d, opts = {}) {
    container.replaceChildren();
    const runBtn = opts.onRun ? el("button", { class: "btn btn-primary btn-sm", type: "button" },
      d.run ? "Refresh recommendations" : "Generate recommendations") : null;
    if (runBtn) runBtn.addEventListener("click", () => DLE.busy(runBtn, () => opts.onRun(), "Working…"));
    container.append(el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
      el("div", { class: "small text-secondary flex-grow-1" },
        d.run ? `Generated ${DLE.when(d.run.created_at)} by ${d.run.created_by_name || "—"} · weights set #${d.run.weight_set_id}`
          : "No recommendations have been generated yet."), runBtn));
    if (!d.run) return;
    container.append(el("p", { class: "small text-secondary" }, d.run.score_note,
      " Recommendations are built from topic-level gaps, course matches, prerequisites, run dates and data freshness, plus, "
      + "where available, the course's analysed introduction video and your score history (multimodal AI)."));
    const mmNotes = (d.run.multimodal && d.run.multimodal.notes) || [];
    if (mmNotes.length) container.append(el("div", { class: "alert alert-warning small" },
      el("strong", {}, "Multimodal step: "), mmNotes.join(" ")));
    if (d.run.reason) {
      container.append(el("div", { class: "alert alert-info" }, d.run.reason_text));
      return;
    }
    d.recommended.forEach((it) => container.append(card(it, d.run, opts)));
    if (opts.whyNotUrl) container.append(whyNotBox(opts.whyNotUrl));
    if (d.other_candidates.length) {
      container.append(el("details", { class: "mt-2" }, el("summary", { class: "small" }, `Other candidates (${d.other_candidates.length})`),
        el("ul", { class: "small mt-2" }, d.other_candidates.map((c) => el("li", {},
          `#${c.rank} ${c.title} — score ${c.score.toFixed(2)}, covers ${DLE.plural(c.matched_gaps.length, "gap")}`)))));
    }
  };
})();
