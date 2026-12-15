// Student overview: the key figures and the next step, from /api/dashboard/student.
// DLE.renderStudentOverview(container, go) — go(sectionId) switches to another section of the page.
(function () {
  const { el, icon, statCard, chartCard, colors: C, plural } = DLE;
  const HON = { meets: "Meets criteria", does_not_meet: "Does not meet", insufficient_data: "Insufficient data",
    cannot_determine: "Not determined", not_configured: "Not configured" };
  const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 100) + "%");
  const link = (label, go, id) => el("button", { class: "btn btn-link btn-sm p-0 mt-1", type: "button", onclick: () => go(id) }, label,
    icon("chevron-right"));

  function nextStep(d, go) {
    const rec = d.recommendations;
    let title, text, action;
    if (rec.top && rec.top.status === "published") {
      title = `Answer: ${rec.top.title} for ${rec.top.course_code}`;
      text = "Your faculty chose this course for one of your subjects. Accept it, or ask for a different one with a reason.";
      action = el("button", { class: "btn btn-primary btn-sm", type: "button", onclick: () => go("subjects") }, "Open my subjects");
    } else if (rec.top) {
      title = `Keep going with ${rec.top.title}`;
      text = `You accepted it for ${rec.top.course_code}. Accepted courses are locked; only an administrator can change one.`;
      action = el("button", { class: "btn btn-outline-primary btn-sm", type: "button", onclick: () => go("subjects") }, "Open my subjects");
    } else if (d.competency.gap > 0) {
      title = `You have ${plural(d.competency.gap, "topic gap")}`;
      text = "Your faculty run the recommender for each subject and publish a course for you; it will appear under Subjects.";
      action = el("button", { class: "btn btn-primary btn-sm", type: "button", onclick: () => go("competency") }, "View topics");
    } else if (d.competency.met + d.competency.gap === 0) {
      title = "No topic assessments yet";
      text = "Gaps and recommendations appear once your faculty record topic-level assessments. CGPA alone is never used as evidence.";
      action = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button", onclick: () => go("record") }, "View my record");
    } else {
      title = "No gaps in assessed topics";
      text = `All ${plural(d.competency.met, "assessed topic")} are at or above the mastery threshold.`;
      action = el("button", { class: "btn btn-outline-secondary btn-sm", type: "button", onclick: () => go("competency") }, "View topics");
    }
    return el("section", { class: "card mb-3", "aria-labelledby": "next-step-title" }, el("div", { class: "card-body" },
      el("h2", { class: "h6 text-secondary mb-1" }, "Next step"),
      el("p", { class: "fw-semibold mb-1", id: "next-step-title" }, title),
      el("p", { class: "small text-secondary mb-3" }, text), action));
  }

  DLE.renderStudentOverview = async function (box, go) {
    box.replaceChildren(DLE.skeleton(4));
    const r = await DLE.api("/api/dashboard/student");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => DLE.renderStudentOverview(box, go))); return; }
    const d = r.data;
    const rec = d.recommendations;
    const figures = el("div", { class: "row g-2 g-md-3 mb-3" },
      statCard("CGPA", d.record.cgpa === null ? "Not available" : d.record.cgpa.toFixed(2),
        d.record.cgpa === null ? d.record.cgpa_reason : `${d.record.credits_earned} credits earned`, { muted: d.record.cgpa === null }),
      statCard("Topic gaps", String(d.competency.gap), `${d.competency.met} met · ${d.competency.insufficient} without evidence`),
      statCard("Accepted courses", String(rec.accepted), rec.waiting ? `${plural(rec.waiting, "course")} waiting for your answer` : "Nothing waiting"),
      statCard("Minor Degree", HON[d.minor_degree.status] + (d.minor_degree.provisional ? " (provisional)" : ""),
        d.minor_degree.headline, { muted: true }));
    // make each figure lead to its section
    const targets = ["record", "competency", "subjects", "minor-degree"];
    [...figures.children].forEach((col, i) => col.querySelector(".stat-card").append(link("Details", go, targets[i])));
    box.replaceChildren(
      nextStep(d, go),
      figures,
      el("div", { class: "row g-3 mb-2" },
        el("div", { class: "col-lg-6" }, chartCard({ title: "Topic competency", type: "doughnut", labels: ["Met", "Gap", "Insufficient evidence"],
          datasets: [{ label: "Topics", data: [d.competency.met, d.competency.gap, d.competency.insufficient], colors: [C.green, C.red, C.grey] }],
          emptyText: "No topics from approved syllabi yet." })),
        el("div", { class: "col-lg-6" }, chartCard({ title: "SGPA by period", type: "bar", labels: d.record.sgpa.map((s) => s.period_code),
          datasets: [{ label: "SGPA", data: d.record.sgpa.map((s) => s.sgpa ?? 0), color: C.blue }], emptyText: "No graded periods yet." }))),
      el("p", { class: "small text-secondary mb-0" }, `Assessments cover ${pct(d.competency.coverage)} of your topics. Every number here is calculated from your records.`));
  };
})();
