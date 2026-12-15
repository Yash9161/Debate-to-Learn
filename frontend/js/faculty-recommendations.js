// Faculty: one student's recommendations (with feedback), learning path and Minor Degree result, in tabs.
// The chosen student is kept in ?student=<id>; each tab loads when first opened.
DLE.initShell("faculty").then(async () => {
  const { el } = DLE;
  const page = document.getElementById("page");
  page.replaceChildren(DLE.skeleton(3));
  const list = await DLE.api("/api/students");
  if (!list.ok) { page.replaceChildren(DLE.errorState(list.data.error, () => location.reload())); return; }
  if (!list.data.items.length) {
    page.replaceChildren(DLE.emptyState("No students in your courses",
      "You see only students enrolled in a course you are assigned to teach. An administrator assigns courses and enrolments."));
    return;
  }

  const sel = el("select", { class: "form-select" },
    list.data.items.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}`)));
  const wanted = new URLSearchParams(window.location.search).get("student");
  if (wanted && [...sel.options].some((o) => o.value === wanted)) sel.value = wanted;
  const tabsBox = el("div");
  page.replaceChildren(
    el("div", { class: "row mb-3" }, el("div", { class: "col-md-6 col-lg-5" },
      DLE.field({ label: "Student", input: sel, cls: "mb-0",
      hint: `${DLE.plural(list.data.items.length, "student")} enrolled in your courses` }))),
    tabsBox);

  const sid = () => sel.value;
  let currentTab = "recs";
  let recsBox = null, pathLoad = null;

  // ---------------------------------------------------------------- recommendations
  async function feedbackOpts(onSaved) {
    const [fb, sum] = await Promise.all([DLE.api(`/api/students/${sid()}/recommendations/feedback`), DLE.api("/api/feedback/summary")]);
    if (!fb.ok || !sum.ok) return null;
    return { items: fb.data.items, mode: sum.data.mode, onSaved };
  }
  async function showRecs(box, data) {
    const feedback = data.run ? await feedbackOpts(() => showRecs(box, data)) : null;
    DLE.renderRecommendations(box, data, { feedback, whyNotUrl: (id) => `/api/students/${sid()}/why-not/${id}`, onRun: async () => {
      const r = await DLE.api(`/api/students/${sid()}/recommendations/run`, { method: "POST" });
      if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
      DLE.toast("Recommendations generated.");
      await showRecs(box, r.data);
      if (pathLoad) pathLoad();
    } });
  }
  async function loadRecs(box) {
    box.replaceChildren(DLE.skeleton(5));
    const r = await DLE.api(`/api/students/${sid()}/recommendations`);
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => loadRecs(box))); return; }
    await showRecs(box, r.data);
  }

  // ---------------------------------------------------------------- path and Minor Degree
  function loadPathInto(box) {
    pathLoad = async function load() {
      box.replaceChildren(DLE.skeleton(3));
      const r = await DLE.api(`/api/students/${sid()}/path`);
      if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, load)); return; }
      const show = (data) => DLE.renderPath(box, data, { onBuild: async () => {
        const b = await DLE.api(`/api/students/${sid()}/path/build`, { method: "POST" });
        if (!b.ok) { DLE.toast(b.data.error, "danger"); return; }
        DLE.toast("Learning path built.");
        show(b.data);
      } });
      show(r.data);
    };
    return pathLoad();
  }
  async function loadMinorDegree(box) {
    box.replaceChildren(DLE.skeleton(3));
    const r = await DLE.api(`/api/students/${sid()}/minor-degree`);
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => loadMinorDegree(box))); return; }
    DLE.renderMinorDegree(box, r.data);
  }

  const panel = (title, desc, fill) => (p) => {
    const box = el("div");
    p.append(...[el("h2", { class: "visually-hidden" }, title), desc ? el("p", { class: "small text-secondary" }, desc) : null, box].filter(Boolean));
    fill(box);
  };
  function buildTabs() {
    recsBox = null; pathLoad = null;
    const api = DLE.tabs([
      { id: "recs", label: "Recommendations", render: panel("Recommendations", null, (b) => { recsBox = b; loadRecs(b); }) },
      { id: "path", label: "Learning path", render: panel("Learning path", "Recommended courses in prerequisite order, placed on recorded runs.", loadPathInto) },
      { id: "minor-degree", label: "Minor Degree", render: panel("Minor Degree eligibility", null, loadMinorDegree) },
    ], { label: "Student details", initial: currentTab, onChange: (id) => { currentTab = id; } });
    tabsBox.replaceChildren(api.node);
  }
  sel.addEventListener("change", () => { history.replaceState(null, "", `?student=${sel.value}`); buildTabs(); });
  buildTabs();
});
