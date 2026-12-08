DLE.initShell("student").then(async () => {
  const page = document.getElementById("page");
  const card = DLE.el("section", { class: "card shadow-sm mt-3" }, DLE.el("div", { class: "card-body" }, "Loading…"));
  page.append(card);
  const body = card.firstChild;
  const res = await DLE.api("/api/student/me/record");
  if (!res.ok) { DLE.setAlert(body, "warning", res.data.error); return; }
  DLE.renderRecord(body, res.data);
  page.append(DLE.el("p", { class: "text-secondary small" },
    "Recommendations and Honours eligibility appear here in later phases."));
});
