DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const list = await DLE.api("/api/syllabus");
  if (!list.ok) { setAlert(page, "danger", list.data.error); return; }
  const byCourse = new Map();
  for (const v of list.data.items) {
    if (!byCourse.has(v.course_id)) byCourse.set(v.course_id, { code: v.course_code, title: v.course_title, versions: [] });
    byCourse.get(v.course_id).versions.push(v);
  }
  if (!byCourse.size) { setAlert(page, "info", "No syllabus versions exist yet, so there is nothing to compare."); return; }

  const course = el("select", { class: "form-select", id: "cmp-course" },
    [...byCourse].map(([id, c]) => el("option", { value: id }, `${c.code} – ${c.title} (${c.versions.length} version${c.versions.length === 1 ? "" : "s"})`)));
  const selA = el("select", { class: "form-select", id: "cmp-a" });
  const selB = el("select", { class: "form-select", id: "cmp-b" });
  const go = el("button", { class: "btn btn-primary", type: "button" }, "Compare");
  const out = el("div", { class: "mt-3", "aria-live": "polite" });
  page.append(el("section", { class: "card" }, el("div", { class: "card-body" },
    el("div", { class: "row g-2 align-items-end" },
      el("div", { class: "col-md-4" }, el("label", { class: "form-label", for: "cmp-course" }, "Course"), course),
      el("div", { class: "col-md-3" }, el("label", { class: "form-label", for: "cmp-a" }, "From version (A)"), selA),
      el("div", { class: "col-md-3" }, el("label", { class: "form-label", for: "cmp-b" }, "To version (B)"), selB),
      el("div", { class: "col-md-2" }, go)))), out);

  const label = (v) => `${v.version_label} · ${v.status}${v.period_code ? " · " + v.period_code : ""}${v.is_sample ? " · sample" : ""}`;
  function fillVersions() {
    const vs = [...byCourse.get(Number(course.value)).versions].reverse();     // oldest first
    for (const s of [selA, selB]) s.replaceChildren(...vs.map((v) => el("option", { value: v.id }, label(v))));
    selA.value = String(vs[0].id);
    selB.value = String(vs[vs.length - 1].id);
    out.replaceChildren(vs.length < 2 ? DLE.alertBox("info", "This course has only one version. Revise an approved version to create another one to compare.") : "");
  }
  course.addEventListener("change", fillVersions);
  fillVersions();

  const KIND = { unchanged: "text-bg-light border", moved: "text-bg-info", reworded: "text-bg-warning",
    added: "text-bg-success", removed: "text-bg-danger", changed: "text-bg-warning" };
  const badge = (k) => el("span", { class: `badge badge-status ${KIND[k]}` }, k);
  const tp = (x) => x ? `U${x.unit_no ?? "?"}: ${x.text}` : "—";
  const mapText = (m) => `${m.title}${m.course_title && m.course_title !== m.title ? " (" + m.course_title + ")" : ""} · ${m.band}`;

  function mappingCell(item) {
    const m = item.mappings;
    if (m === null) return el("span", { class: "text-secondary" }, "not available");
    const parts = [];
    if (m.added.length) parts.push(el("div", {}, el("strong", {}, "+ "), m.added.map(mapText).join("; ")));
    if (m.removed.length) parts.push(el("div", {}, el("strong", {}, "− "), m.removed.map(mapText).join("; ")));
    if (m.band_changed.length) parts.push(el("div", {}, el("strong", {}, "± "),
      m.band_changed.map((c) => `${c.title}: ${c.band_a} → ${c.band_b}`).join("; ")));
    if (!parts.length) parts.push(el("span", { class: "text-secondary" }, m.kept ? `${m.kept} kept, no change` : "none"));
    return el("div", {}, ...parts);
  }

  go.addEventListener("click", async () => {
    out.replaceChildren("Comparing…");
    const r = await DLE.api(`/api/curriculum/compare?a=${encodeURIComponent(selA.value)}&b=${encodeURIComponent(selB.value)}`);
    if (!r.ok) { setAlert(out, "danger", r.data.error); return; }
    const d = r.data;
    const s = d.summary;
    const head = (v) => el("div", { class: "col-md-6" }, el("div", { class: "eyebrow" }, v === d.a ? "Version A" : "Version B"),
      el("div", { class: "fw-semibold" }, v.version_label, v.is_sample ? sampleBadge() : null),
      el("div", { class: "small text-secondary" }, [v.status, v.period_label, v.regulation,
        v.matching_run ? `matched ${v.matching_run.created_at.slice(0, 10)}` : "not matched"].filter(Boolean).join(" · ")));
    const stats = [["Unchanged", s.unchanged], ["Moved unit", s.moved], ["Reworded", s.reworded], ["Added", s.added],
      ["Removed", s.removed], ["Outcomes +/−/changed", `${s.outcomes_added}/${s.outcomes_removed}/${s.outcomes_changed}`]];
    out.replaceChildren(
      el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("div", { class: "row g-2 mb-3" }, head(d.a), head(d.b)),
        el("div", { class: "row g-2" }, ...stats.map(([l, v]) => el("div", { class: "col-6 col-md-2" },
          el("div", { class: "eyebrow" }, l), el("div", { class: "fs-5 fw-semibold" }, String(v))))),
        d.notes.length ? el("div", { class: "alert alert-warning small mt-3 mb-0" }, el("ul", { class: "mb-0 ps-3" }, d.notes.map((n) => el("li", {}, n)))) : null)),
      el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("h2", { class: "h5" }, `Topics (A: ${s.topics_a}, B: ${s.topics_b})`),
        el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
          el("thead", {}, el("tr", {}, ["Change", "In A", "In B", "Outcome links", "NPTEL mappings (A → B)"].map((h) => el("th", {}, h)))),
          el("tbody", {}, d.topics.map((x) => el("tr", {},
            el("td", {}, badge(x.kind), x.text_ratio !== null && x.kind === "reworded" ? el("div", { class: "small text-secondary" }, `text ratio ${x.text_ratio.toFixed(2)}`) : null),
            el("td", { class: "small" }, tp(x.a)), el("td", { class: "small" }, tp(x.b)),
            el("td", { class: "small" }, [x.outcomes_added.length ? "+ " + x.outcomes_added.join(", ") : "",
              x.outcomes_removed.length ? "− " + x.outcomes_removed.join(", ") : ""].filter(Boolean).join(" ") || "—"),
            el("td", { class: "small" }, mappingCell(x))))))))),
      el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("h2", { class: "h5" }, "Course outcomes"),
        d.outcomes.length ? el("div", { class: "table-responsive" }, el("table", { class: "table table-sm mb-0" },
          el("thead", {}, el("tr", {}, ["Code", "Change", "In A", "In B"].map((h) => el("th", {}, h)))),
          el("tbody", {}, d.outcomes.map((o) => el("tr", {}, el("td", {}, o.code), el("td", {}, badge(o.kind)),
            el("td", { class: "small" }, o.a || "—"), el("td", { class: "small" }, o.b || "—"))))))
          : el("p", { class: "small text-secondary mb-0" }, "Neither version has course outcomes."))),
      el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("h2", { class: "h5" }, "NPTEL courses matched"),
        d.nptel_courses ? el("div", { class: "row small" }, ...[["Only in A", d.nptel_courses.only_a], ["In both", d.nptel_courses.both],
          ["Only in B", d.nptel_courses.only_b]].map(([l, xs]) => el("div", { class: "col-md-4" }, el("div", { class: "eyebrow" }, l),
          xs.length ? el("ul", { class: "ps-3 mb-0" }, xs.map((t) => el("li", {}, t))) : el("div", { class: "text-secondary" }, "none"))))
          : el("p", { class: "small text-secondary mb-0" }, "Both versions must be matched with NPTEL before course-level changes can be shown."))),
      el("p", { class: "small text-secondary" }, d.method));
  });
});
