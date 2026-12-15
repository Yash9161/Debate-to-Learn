// Renders a stored learning path: DLE.renderPath(container, data, { onBuild })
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

  DLE.renderPath = function (container, d, opts = {}) {
    container.replaceChildren();
    const p = d.path;
    const btn = opts.onBuild ? el("button", { class: "btn btn-sm btn-primary", type: "button" }, p ? "Rebuild path" : "Build learning path") : null;
    if (btn) btn.addEventListener("click", () => DLE.busy(btn, () => opts.onBuild(), "Building…"));
    container.append(el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
      el("div", { class: "small text-secondary flex-grow-1" }, p
        ? `Built ${DLE.when(p.created_at)} by ${p.created_by_name || "—"} from recommendation run #${p.recommendation_run_id}`
        : "No learning path yet. It is built from the latest recommendations."), btn));
    if (!p) return;
    if (p.outdated) container.append(el("div", { class: "alert alert-warning small py-2" }, "Recommendations changed since this path was built. Rebuild it."));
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
              s.role === "recommended" ? `recommended #${s.rank}` : "prerequisite"),
            el("span", { class: `badge badge-status ${scls}` }, slabel)),
          el("div", { class: "small text-secondary" }, run),
          s.prerequisites.length ? el("div", { class: "small" }, "After: " + s.prerequisites.join(", ")) : null,
          s.notes.length ? el("ul", { class: "small mb-0 ps-3" }, s.notes.map((n) => el("li", {}, n))) : null)));
    }
    container.append(list);
  };
})();
