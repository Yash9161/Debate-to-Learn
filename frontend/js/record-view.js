// Renders an academic record from /api/students/<id>/record or /api/student/me/record.
// DLE.renderRecord(container, record, { onEditEnrolment(enrolment), onDeleteEnrolment(enrolment) })
(function () {
  const { el, fmt, sampleBadge, plural, icon } = DLE;

  DLE.renderRecord = function (container, rec, opts = {}) {
    const s = rec.student;
    const sum = rec.summary;
    container.replaceChildren();

    const scaleNote = s.grade_scale_id === null
      ? el("div", { class: "alert alert-warning" }, "No grade scale is assigned, so grades cannot be recorded and CGPA cannot be computed.")
      : rec.grade_scale_status !== "confirmed"
        ? el("div", { class: "alert alert-info small" }, `Grade scale "${s.grade_scale_name}" is awaiting institutional confirmation; CGPA uses it as entered.`)
        : null;

    const stat = (label, value, note, muted) => el("div", { class: "col-sm-4" }, el("div", { class: "stat-card" },
      el("div", { class: "stat-label" }, label), el("div", { class: "stat-value" + (muted ? " muted" : "") }, value),
      note ? el("div", { class: "stat-note" }, note) : null));

    container.append(
      el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-1" },
        el("h2", { class: "h5 mb-0" }, `${s.full_name}`), el("span", { class: "text-secondary" }, s.roll_no), s.is_sample ? sampleBadge() : null),
      el("p", { class: "text-secondary small mb-3" },
        `${s.program_name} · ${s.department_code} · semester ${fmt(s.current_semester)} · admitted ${fmt(s.admission_year)}`),
      scaleNote || "",
      el("div", { class: "row g-3 mb-3" },
        sum.cgpa === null ? stat("CGPA", "Not available", sum.cgpa_reason, true) : stat("CGPA", sum.cgpa.toFixed(2), "Credit-weighted over cleared courses"),
        stat("Credits earned", String(sum.credits_earned), `${plural(sum.courses_cleared, "course")} cleared`),
        stat("Backlogs", String(sum.backlogs.length), sum.backlogs.map((b) => b.course_code).join(", ") || "None")),
      el("details", { class: "small text-secondary mb-3" }, el("summary", {}, "How CGPA is calculated"), el("p", { class: "mt-1" }, sum.formula),
        el("p", {}, rec.mastery_note)),
    );

    if (sum.unknown_grades.length) {
      container.append(el("div", { class: "alert alert-warning" }, "Grades not found in the scale: " + sum.unknown_grades.join(", ")));
    }

    const tbody = el("tbody");
    if (!rec.enrolments.length) tbody.append(el("tr", { class: "table-empty" }, el("td", { colspan: 7 }, DLE.emptyState("No enrolments recorded yet"))));
    for (const e of rec.enrolments) {
      const actions = el("td", { class: "text-end text-nowrap", "data-label": "" });
      if (opts.onEditEnrolment) {
        actions.append(el("button", { class: "btn btn-outline-secondary btn-sm me-1", type: "button", "aria-label": `Grade ${e.course_code}`, onclick: () => opts.onEditEnrolment(e) }, icon("pencil"), "Grade"),
          el("button", { class: "btn btn-outline-danger btn-sm", type: "button", "aria-label": `Delete enrolment in ${e.course_code}`, onclick: () => opts.onDeleteEnrolment(e) }, icon("trash-2"), "Delete"));
      }
      tbody.append(el("tr", {},
        el("td", {}, e.period_code), el("td", {}, `${e.course_code} – ${e.course_title}`, e.is_sample ? sampleBadge() : null),
        el("td", {}, String(e.credits)), el("td", {}, String(e.attempt_no)), el("td", {}, fmt(e.grade)),
        el("td", {}, e.status), actions));
    }
    const table = el("table", { class: "table table-sm align-middle table-stack" },
      el("thead", {}, el("tr", {}, ["Period", "Course", "Credits", "Attempt", "Grade", "Status"].map((h) => el("th", { scope: "col" }, h)),
        el("th", { scope: "col" }, DLE.visuallyHidden("Actions")))), tbody);
    DLE.labelCells(table);
    container.append(DLE.scrollRegion(table, "Enrolments and grades"));

    if (sum.sgpa.length) {
      container.append(el("h3", { class: "h6 mt-3" }, "SGPA by period"),
        el("ul", { class: "small" }, sum.sgpa.map((p) => el("li", {}, `${p.period_code}: ${p.sgpa === null ? "not available" : p.sgpa.toFixed(2)} (${p.credits} credits)`))));
    }
  };
})();
