DLE.initShell("faculty").then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const list = await DLE.api("/api/students");
  if (!list.ok) { setAlert(page, "danger", list.data.error); return; }
  if (!list.data.items.length) { setAlert(page, "info", "No students yet."); return; }

  const sel = el("select", { class: "form-select", id: "rc-student" },
    list.data.items.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}${s.is_sample ? " (sample)" : ""}`)));
  const body = el("div", { class: "card-body" });
  const pathBody = el("div", { class: "card-body" });
  const honBody = el("div", { class: "card-body" });
  page.append(el("div", { class: "row g-2 mb-3" }, el("div", { class: "col-md-6" },
    el("label", { class: "form-label", for: "rc-student" }, "Student"), sel)),
    el("section", { class: "card mb-3" }, body),
    el("section", { class: "card mb-3" }, el("div", { class: "card-body pb-0" }, el("h2", { class: "h5 mb-0" }, "Learning path")), pathBody),
    el("section", { class: "card" }, el("div", { class: "card-body pb-0" }, el("h2", { class: "h5 mb-0" }, "B.E. Honours eligibility")), honBody));
  async function loadHonours() {
    const r = await DLE.api(`/api/students/${sel.value}/honours`);
    if (!r.ok) { setAlert(honBody, "danger", r.data.error); return; }
    DLE.renderHonours(honBody, r.data);
  }

  function showPath(data) {
    DLE.renderPath(pathBody, data, { onBuild: async () => {
      const r = await DLE.api(`/api/students/${sel.value}/path/build`, { method: "POST" });
      if (!r.ok) { setAlert(pathBody, "warning", r.data.error); return; }
      DLE.toast("Learning path built.");
      showPath(r.data);
    } });
  }
  async function loadPath() {
    const r = await DLE.api(`/api/students/${sel.value}/path`);
    if (!r.ok) { setAlert(pathBody, "danger", r.data.error); return; }
    showPath(r.data);
  }

  const wanted = new URLSearchParams(window.location.search).get("student");
  if (wanted && [...sel.options].some((o) => o.value === wanted)) sel.value = wanted;

  let nptelCourses = null;
  let lastData = null;
  async function feedbackOpts() {
    if (!nptelCourses) {
      const n = await DLE.api("/api/nptel/courses");
      nptelCourses = n.ok ? n.data.items : [];
    }
    const [fb, sum] = await Promise.all([DLE.api(`/api/students/${sel.value}/recommendations/feedback`), DLE.api("/api/feedback/summary")]);
    if (!fb.ok || !sum.ok) return null;
    return { items: fb.data.items, courses: nptelCourses, mode: sum.data.mode, onSaved: () => show(lastData) };
  }

  async function show(data) {
    lastData = data;
    const feedback = data.run ? await feedbackOpts() : null;
    DLE.renderRecommendations(body, data, { feedback, whyNotUrl: (id) => `/api/students/${sel.value}/why-not/${id}`, onRun: async () => {
      const r = await DLE.api(`/api/students/${sel.value}/recommendations/run`, { method: "POST" });
      if (!r.ok) { setAlert(body, "danger", r.data.error); return; }
      DLE.toast("Recommendations generated.");
      show(r.data);
      loadPath();
    } });
  }
  async function load() {
    body.replaceChildren("Loading…");
    const r = await DLE.api(`/api/students/${sel.value}/recommendations`);
    if (!r.ok) { setAlert(body, "danger", r.data.error); return; }
    show(r.data);
    loadPath();
    loadHonours();
  }
  sel.addEventListener("change", () => { history.replaceState(null, "", `?student=${sel.value}`); load(); });
  load();
});
