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

  page.append(el("p", { class: "text-secondary small mt-3" }, "Recommendations and Honours eligibility appear here in later phases."));
});
