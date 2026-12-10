// Knowledge-graph explorer (faculty and admin). Plain SVG; no graph library.
DLE.initShell(document.body.dataset.role).then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const SVGNS = "http://www.w3.org/2000/svg";
  const TYPE = {
    department: [DLE.token("--color-brand-navy"), "Department"], program: [DLE.token("--color-text-secondary"), "Program"],
    course: [DLE.token("--color-brand-navy"), "Course"], syllabus_version: [DLE.token("--color-text-muted"), "Syllabus version"],
    topic: [DLE.token("--color-action"), "Topic"], outcome: [DLE.token("--color-brand-blue"), "Outcome"],
    faculty: [DLE.token("--color-warning"), "Faculty"], student: [DLE.token("--color-success"), "Student"],
    nptel_course: [DLE.token("--color-danger"), "NPTEL course"], nptel_module: [DLE.token("--edge-danger"), "NPTEL module"],
  };

  // ---------------------------------------------------------------- summary
  const summaryBox = el("div", { class: "card-body" }, DLE.skeleton(3));
  page.append(el("section", { class: "card mb-3" }, summaryBox));
  const s = await DLE.api("/api/kg/summary");
  if (!s.ok) { setAlert(summaryBox, "danger", s.data.error); return; }
  const sum = s.data;
  const typeRows = Object.entries(sum.nodes).map(([t, n]) => el("tr", {}, el("td", {}, el("span", { class: "kg-dot", "data-type": t }), TYPE[t][1]), el("td", {}, String(n))));
  const edgeRows = Object.entries(sum.edges).map(([t, n]) => el("tr", {}, el("td", { class: "font-monospace small" }, t), el("td", {}, String(n))));
  const h = sum.health;
  summaryBox.replaceChildren(
    el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" }, el("h2", { class: "h5 mb-0 me-auto" }, "Academic Knowledge Graph"),
      el("span", { class: `badge badge-status ${sum.consistent_with_database ? "text-bg-success" : "text-bg-danger"}` },
        sum.consistent_with_database ? "Counts match the database" : "Counts differ from the database")),
    el("p", { class: "small text-secondary" }, `${sum.total_nodes} nodes · ${sum.total_edges} edges. ${sum.note}`),
    sum.mismatches.length ? el("div", { class: "alert alert-danger small" }, sum.mismatches.join("; ")) : "",
    el("div", { class: "row g-3" },
      el("div", { class: "col-md-4" }, el("table", { class: "table table-sm mb-0" }, el("thead", {}, el("tr", {}, el("th", {}, "Node type"), el("th", {}, "Count"))), el("tbody", {}, typeRows))),
      el("div", { class: "col-md-4" }, el("table", { class: "table table-sm mb-0" }, el("thead", {}, el("tr", {}, el("th", {}, "Edge type"), el("th", {}, "Count"))), el("tbody", {}, edgeRows))),
      el("div", { class: "col-md-4" }, el("div", { class: "eyebrow mb-2" }, "Health"),
        el("ul", { class: "small ps-3" },
          el("li", {}, `Prerequisite cycles: ${h.prerequisite_cycles.length}`),
          el("li", {}, `Approved syllabi not matched with NPTEL: ${h.approved_versions_not_matched}`),
          el("li", {}, `Topics with no NPTEL match (≥ weak): ${h.topics_without_match}`),
          el("li", {}, `NPTEL courses without modules: ${h.nptel_courses_without_modules}`),
          el("li", {}, `Isolated nodes: ${h.isolated_nodes}`)),
        h.prerequisite_cycles.length ? el("div", { class: "alert alert-danger small" }, h.prerequisite_cycles.map((c) => c.join(" → ")).join(" | ")) : "")));

  // ---------------------------------------------------------------- explorer
  const q = el("input", { class: "form-control", type: "search", placeholder: "Find a course, topic, NPTEL course, person…", "aria-label": "Find a node" });
  const results = el("div", { class: "list-group mt-2" });
  const depth = el("select", { class: "form-select form-select-sm w-auto", "aria-label": "Depth" },
    el("option", { value: "1" }, "Direct links"), el("option", { value: "2" }, "Two steps"));
  const svgWrap = el("div", { class: "kg-canvas" });
  const detail = el("div", { class: "small" });
  page.append(el("section", { class: "card" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Explore"),
    el("div", { class: "row g-3" },
      el("div", { class: "col-lg-4" }, q, results, el("div", { class: "mt-3" }, detail)),
      el("div", { class: "col-lg-8" }, el("div", { class: "d-flex align-items-center gap-2 mb-2" }, el("span", { class: "small text-secondary me-auto" }, "Click a node to centre on it."), depth), svgWrap)),
    el("div", { class: "d-flex flex-wrap gap-3 mt-2 small" }, Object.entries(TYPE).map(([t, [, l]]) => el("span", {}, el("span", { class: "kg-dot", "data-type": t }), l))))));

  let timer, focus = null;
  q.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      results.replaceChildren();
      if (q.value.trim().length < 2) return;
      const r = await DLE.api(`/api/kg/search?q=${encodeURIComponent(q.value.trim())}`);
      if (!r.ok) return;
      for (const n of r.data.items) {
        const b = el("button", { type: "button", class: "list-group-item list-group-item-action small" },
          el("span", { class: "kg-dot", "data-type": n.type }), `${TYPE[n.type][1]}: ${n.label}`, n.is_sample ? sampleBadge() : null);
        b.addEventListener("click", () => show(n.key));
        results.append(b);
      }
      if (!r.data.items.length) results.append(el("div", { class: "list-group-item small text-secondary" }, "No matches."));
    }, 250);
  });
  depth.addEventListener("change", () => focus && show(focus));

  function svg(tag, attrs, text) {
    const n = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    return n;
  }

  async function show(key) {
    focus = key;
    const [gr, nd] = await Promise.all([DLE.api(`/api/kg/graph?focus=${encodeURIComponent(key)}&depth=${depth.value}`),
      DLE.api(`/api/kg/node?key=${encodeURIComponent(key)}`)]);
    if (!gr.ok) { setAlert(svgWrap, "danger", gr.data.error); return; }
    draw(gr.data);
    if (nd.ok) {
      const n = nd.data.node;
      detail.replaceChildren(el("div", { class: "eyebrow mb-1" }, TYPE[n.type][1]), el("div", { class: "fw-semibold mb-2" }, n.label, n.is_sample ? sampleBadge() : null),
        el("ul", { class: "ps-3 mb-0" }, nd.data.edges.slice(0, 40).map((e) => el("li", {},
          `${e.direction === "out" ? "→" : "←"} ${e.type} ${e.node.label}`,
          e.cosine !== undefined ? ` (${e.cosine.toFixed(2)}, ${e.band})` : "", e.verified === 0 ? " (unverified)" : ""))),
        nd.data.edges.length > 40 ? el("div", { class: "text-secondary" }, `…and ${nd.data.edges.length - 40} more`) : "");
    }
  }

  function draw(g) {
    const W = 720, H = 520, cx = W / 2, cy = H / 2;
    const pos = {};
    const ring1 = new Set(g.edges.flatMap((e) => (e.src === g.focus ? [e.dst] : e.dst === g.focus ? [e.src] : [])));
    const first = g.nodes.filter((n) => n.key !== g.focus && ring1.has(n.key));
    const second = g.nodes.filter((n) => n.key !== g.focus && !ring1.has(n.key));
    pos[g.focus] = [cx, cy];
    const place = (list, r) => list.forEach((n, i) => {
      const a = (2 * Math.PI * i) / Math.max(list.length, 1) - Math.PI / 2;
      pos[n.key] = [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    });
    place(first, second.length ? 140 : 200);
    place(second, 235);
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Graph neighbourhood", class: "kg-svg" });
    for (const e of g.edges) {
      const [x1, y1] = pos[e.src] || [cx, cy];
      const [x2, y2] = pos[e.dst] || [cx, cy];
      const line = svg("line", { x1, y1, x2, y2, stroke: DLE.token("--color-border"), "stroke-width": 1 });
      line.append(svg("title", {}, e.type));
      root.append(line);
    }
    for (const n of g.nodes) {
      const [x, y] = pos[n.key];
      const isFocus = n.key === g.focus;
      const grp = svg("g", { class: "kg-node", tabindex: 0, role: "button", "aria-label": `${TYPE[n.type][1]}: ${n.label}` });
      grp.append(svg("circle", { cx: x, cy: y, r: isFocus ? 11 : 7, fill: TYPE[n.type][0], stroke: "#fff", "stroke-width": 2 }));
      const label = n.label.length > 26 ? n.label.slice(0, 25) + "…" : n.label;
      grp.append(svg("text", { x, y: y + (isFocus ? 26 : 19), "text-anchor": "middle", "font-size": isFocus ? 12 : 10,
        fill: DLE.token("--color-text-primary"), "font-weight": isFocus ? 600 : 400 }, label));
      grp.append(svg("title", {}, `${TYPE[n.type][1]}: ${n.label}`));
      grp.addEventListener("click", () => show(n.key));
      grp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") show(n.key); });
      root.append(grp);
    }
    svgWrap.replaceChildren(root, g.truncated ? el("div", { class: "small text-secondary" }, "Showing the first 150 nodes.") : "");
  }
});
