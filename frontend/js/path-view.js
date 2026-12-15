// Renders a learning path worked out from the v2 recommendations: DLE.renderPath(container, data)
(function () {
  const { el } = DLE;
  const STATUS = {
    feasible: ["text-bg-success", "Feasible"],
    feasible_with_unknowns: ["text-bg-warning", "Feasible with unknowns"],
    infeasible: ["text-bg-danger", "Not feasible as recorded"],
    empty: ["text-bg-secondary", "Empty"],
  };
  const STEP = {
    scheduled: ["text-bg-success", "scheduled"], date_unknown: ["text-bg-warning", "date unknown"],
    no_run: ["text-bg-danger", "no usable run"], blocked: ["text-bg-danger", "blocked"], unordered: ["text-bg-secondary", "unordered"],
    self_paced: ["text-bg-info", "self-paced"],
  };

  DLE.renderPath = function (container, d) {
    container.replaceChildren();
    const p = d.path;
    const [cls, label] = STATUS[p.status];
    container.append(el("div", { class: "d-flex align-items-center gap-2 mb-2" },
      el("span", { class: `badge badge-status ${cls}` }, label), el("span", { class: "small text-secondary" }, p.status_text)));
    for (const i of p.issues) {
      container.append(el("div", { class: `alert ${i.severity === "blocking" ? "alert-danger" : "alert-secondary"} small py-2` }, i.message));
    }
    if (!p.steps.length) return;
    const list = el("ol", { class: "list-unstyled mb-0 path-steps" });
    for (const s of p.steps) {
      const [scls, slabel] = STEP[s.state] || ["text-bg-secondary", s.state];
      const d0 = (x) => (x ? DLE.when(x, { time: false }) : "date not recorded");
      const run = s.run ? `${s.run.run_period}: ${d0(s.run.start_date)} to ${d0(s.run.end_date)}${s.run.exam_date ? " · exam " + d0(s.run.exam_date) : ""}`
        : s.state === "self_paced" ? "Self-paced: start any time" : "No run assigned";
      list.append(el("li", { class: "path-step" },
        el("div", { class: "path-step-no" }, s.order ? String(s.order) : "–"),
        el("div", { class: "flex-grow-1" },
          el("div", { class: "d-flex flex-wrap align-items-center gap-2" },
            el("strong", {}, s.title),
            el("span", { class: `badge badge-status ${s.role === "recommended" ? "text-bg-primary" : "text-bg-info"}` },
              s.role !== "recommended" ? "prerequisite" : `${s.subject || "course"} · ${s.recommendation_status === "accepted" ? "accepted" : "waiting for your answer"}`),
            el("span", { class: `badge badge-status ${scls}` }, slabel)),
          el("div", { class: "small text-secondary" }, run),
          s.prerequisites.length ? el("div", { class: "small" }, "After: " + s.prerequisites.join(", ")) : null,
          s.notes.length ? el("ul", { class: "small mb-0 ps-3" }, s.notes.map((n) => el("li", {}, n))) : null)));
    }
    container.append(list);
  };
})();
