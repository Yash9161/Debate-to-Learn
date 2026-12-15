// Admin → Advanced: edit the v2 tuning values (grouped, validated on the server and logged) and open the
// model and evaluation tools. Faculty and students never see this page.
DLE.initShell("admin").then(async () => {
  const { el, icon } = DLE;
  const page = document.getElementById("page");
  const tools = [["Matching & model", "/admin/ai.html", "cpu", "Sentence model status, similarity thresholds."],
    ["Multimodal AI", "/admin/multimodal.html", "video", "Introduction videos, speech and image models."],
    ["Knowledge graph", "/admin/kg.html", "network", "Topics, prerequisites and courses as a graph."],
    ["Evaluation", "/admin/evaluation.html", "chart-column", "Thresholds and rankings against faculty-labelled examples."]];
  const toolCards = el("div", { class: "row g-3 mb-4" }, tools.map(([label, href, ic, text]) => el("div", { class: "col-sm-6 col-xl-3" },
    el("a", { class: "card h-100 text-decoration-none", href }, el("div", { class: "card-body" },
      el("div", { class: "d-flex align-items-center gap-2 mb-1" }, icon(ic), el("strong", {}, label)),
      el("p", { class: "small text-secondary mb-0" }, text))))));
  const box = el("div");
  page.replaceChildren(toolCards, box);

  async function load() {
    box.replaceChildren(DLE.skeleton(5));
    const r = await DLE.api("/api/admin/advanced-settings");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, load)); return; }
    render(r.data.items);
  }

  function render(items) {
    const msg = el("div", { "aria-live": "assertive" });
    const inputs = {};
    const groups = [...new Set(items.map((i) => i.group))];
    const save = el("button", { class: "btn btn-primary", type: "submit" }, "Save changes");
    const form = el("form", { novalidate: true },
      groups.map((g) => el("fieldset", { class: "card mb-3" }, el("div", { class: "card-body" },
        el("legend", { class: "h6" }, g),
        el("div", { class: "row g-3" }, items.filter((i) => i.group === g).map((i) => {
          const input = el("input", { class: "form-control", name: i.key, type: "number", required: true, min: i.min, max: i.max,
            step: i.type === "int" ? 1 : 0.01, value: i.value });
          inputs[i.key] = { input, item: i };
          return el("div", { class: "col-md-6 col-xl-4" }, DLE.field({ label: i.key.replace(/^v2\.|^course_match\./, "").replace(/[._]/g, " "),
            input, hint: `${i.description} (${i.min} to ${i.max})`, cls: "mb-0" }));
        }))))),
      msg, save);
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); DLE.setAlert(msg, null);
      if (!DLE.validateForm(form)) return;
      const values = {};
      for (const [k, { input, item }] of Object.entries(inputs)) if (Number(input.value) !== item.value) values[k] = Number(input.value);
      if (!Object.keys(values).length) { DLE.setAlert(msg, "info", "Nothing changed."); return; }
      const ok = await DLE.confirmDialog({ title: "Save advanced settings?",
        message: `${DLE.plural(Object.keys(values).length, "value")} will change. Rankings and Auto match use them from the next run; the change is logged.`,
        confirmLabel: "Save" });
      if (!ok) return;
      const x = await DLE.busy(save, () => DLE.api("/api/admin/advanced-settings", { method: "PATCH", body: { values } }));
      if (!x.ok) { DLE.showApiError(form, x, msg); return; }
      DLE.toast("Settings saved."); render(x.data.items);
    });
    box.replaceChildren(el("h2", { class: "h5" }, "Tuning values"),
      el("p", { class: "small text-secondary" }, "Starting values, not tuned. Ranking weights do not need to add up to 1; the score divides by the weights of the reasons that have data."),
      form);
  }

  load();
});
