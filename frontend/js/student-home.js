DLE.initShell("student").then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");

  const recordBody = el("div", { class: "card-body" }, "Loading…");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body pb-0" },
    el("h2", { class: "h5 mb-0" }, "Academic record")), recordBody));
  const res = await DLE.api("/api/student/me/record");
  if (!res.ok) setAlert(recordBody, "warning", res.data.error); else DLE.renderRecord(recordBody, res.data);

  const compBody = el("div", { class: "card-body" }, "Loading…");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body pb-0" },
    el("h2", { class: "h5 mb-0" }, "Topic competency"),
    el("p", { class: "small text-secondary mb-0" }, "Based only on topic-level assessments recorded by your faculty.")), compBody));
  const comp = await DLE.api("/api/student/me/competency");
  if (!comp.ok) setAlert(compBody, "warning", comp.data.error); else DLE.renderCompetency(compBody, comp.data);

  const recBody = el("div", { class: "card-body" }, "Loading…");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body pb-0" },
    el("h2", { class: "h5 mb-0" }, "Recommended NPTEL courses")), recBody));
  async function showRecs(data) {
    DLE.renderRecommendations(recBody, data, { whyNotUrl: (id) => `/api/student/me/why-not/${id}`, onRun: async () => {
      const r = await DLE.api("/api/student/me/recommendations/run", { method: "POST" });
      if (!r.ok) { setAlert(recBody, "danger", r.data.error); return; }
      showRecs(r.data);
      if (typeof refreshPath === "function") refreshPath();
    } });
  }
  const recs = await DLE.api("/api/student/me/recommendations");
  if (!recs.ok) setAlert(recBody, "warning", recs.data.error); else showRecs(recs.data);

  const pathBody = el("div", { class: "card-body" }, "Loading…");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body pb-0" },
    el("h2", { class: "h5 mb-0" }, "Learning path"),
    el("p", { class: "small text-secondary mb-0" }, "The recommended courses in prerequisite order, placed on their recorded runs.")), pathBody));
  function showPath(data) {
    DLE.renderPath(pathBody, data, { onBuild: async () => {
      const r = await DLE.api("/api/student/me/path/build", { method: "POST" });
      if (!r.ok) { setAlert(pathBody, "warning", r.data.error); return; }
      showPath(r.data);
    } });
  }
  async function refreshPath() {
    const path = await DLE.api("/api/student/me/path");
    if (!path.ok) setAlert(pathBody, "warning", path.data.error); else showPath(path.data);
  }
  await refreshPath();

  const honBody = el("div", { class: "card-body" }, "Loading…");
  page.append(el("section", { class: "card shadow-sm mt-3" }, el("div", { class: "card-body pb-0" },
    el("h2", { class: "h5 mb-0" }, "B.E. Honours eligibility")), honBody));
  const hon = await DLE.api("/api/student/me/honours");
  if (!hon.ok) setAlert(honBody, "warning", hon.data.error); else DLE.renderHonours(honBody, hon.data);
});
