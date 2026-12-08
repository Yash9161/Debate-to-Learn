DLE.initShell("faculty").then(async () => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const list = await DLE.api("/api/students");
  if (!list.ok) { setAlert(page, "danger", list.data.error); return; }
  if (!list.data.items.length) { setAlert(page, "info", "No students yet."); return; }

  const sel = el("select", { class: "form-select", id: "rc-student" },
    list.data.items.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}${s.is_sample ? " (sample)" : ""}`)));
  const body = el("div", { class: "card-body" });
  page.append(el("div", { class: "row g-2 mb-3" }, el("div", { class: "col-md-6" },
    el("label", { class: "form-label", for: "rc-student" }, "Student"), sel)),
    el("section", { class: "card" }, body));

  const wanted = new URLSearchParams(window.location.search).get("student");
  if (wanted && [...sel.options].some((o) => o.value === wanted)) sel.value = wanted;

  function show(data) {
    DLE.renderRecommendations(body, data, { onRun: async () => {
      const r = await DLE.api(`/api/students/${sel.value}/recommendations/run`, { method: "POST" });
      if (!r.ok) { setAlert(body, "danger", r.data.error); return; }
      DLE.toast("Recommendations generated.");
      show(r.data);
    } });
  }
  async function load() {
    body.replaceChildren("Loading…");
    const r = await DLE.api(`/api/students/${sel.value}/recommendations`);
    if (!r.ok) { setAlert(body, "danger", r.data.error); return; }
    show(r.data);
  }
  sel.addEventListener("change", () => { history.replaceState(null, "", `?student=${sel.value}`); load(); });
  load();
});
