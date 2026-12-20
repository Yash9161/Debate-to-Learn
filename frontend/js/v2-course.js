// Student course detail: everything recorded about the course chosen for a subject (description, weekly outline,
// runs, introduction video, official link), why it fits (six reasons and 2-hop paths), and Accept while it waits.
DLE.initShell("student").then(async () => {
  const { el, icon } = DLE;
  const page = document.getElementById("page");
  const id = Number(new URLSearchParams(location.search).get("rec"));
  const back = el("a", { class: "btn btn-link px-0 mb-2", href: "/student/index.html#subjects" }, "← Back to my subjects");
  if (!Number.isInteger(id) || id < 1) { page.replaceChildren(back, DLE.emptyState("No course chosen", "Open a course from the Subjects tab.")); return; }

  async function load() {
    page.replaceChildren(back, DLE.skeleton(5));
    const r = await DLE.api(`/api/v2/recommendations/${id}/detail`);
    if (!r.ok) { page.replaceChildren(back, DLE.errorState(r.data.error, load)); return; }
    render(r.data);
  }

  function render(d) {
    const c = d.course, rec = d.item;
    document.getElementById("course-h").textContent = c.title;
    document.getElementById("course-sub").textContent = `${rec.course_code} · ${rec.course_title}`;
    document.title = `${c.title} · DeepLearnEdu`;
    const STATUS = { published: "Waiting for your answer", accepted: "Accepted · locked (only an administrator can change it)",
      change_requested: "Change requested", superseded: "Replaced by a newer round" };
    const actions = el("div", { class: "d-flex flex-wrap gap-2" });
    if (rec.status === "published") {
      const a = el("button", { class: "btn btn-primary", type: "button" }, icon("check"), "Accept");
      a.addEventListener("click", async () => {
        const ok = await DLE.confirmDialog({ title: `Accept ${c.title}?`, confirmLabel: "Accept course",
          message: `This becomes your course for ${rec.course_code}. After you accept, only an administrator can change it.` });
        if (!ok) return;
        const x = await DLE.busy(a, () => DLE.api(`/api/v2/student/me/recommendations/${id}/accept`, { method: "POST", body: {} }));
        if (!x.ok) { DLE.toast(x.data.error, "danger"); return; }
        DLE.toast("Course accepted."); load();
      });
      const ch = el("a", { class: "btn btn-outline-secondary", href: "/student/index.html#subjects" }, "Request change on the Subjects tab");
      actions.append(a, ch);
    }
    if (c.url) actions.append(el("a", { class: "btn btn-outline-primary", href: c.url, target: "_blank", rel: "noopener noreferrer" },
      "Official course page", icon("external-link")));

    const facts = [["Provider", `${c.provider} ${c.external_id}`], ["Institute", c.institute], ["Instructor", c.instructor],
      ["Length", c.duration_weeks ? DLE.plural(c.duration_weeks, "week") : null], ["Level", c.level], ["Language", c.language],
      ["Prerequisites", c.prerequisites_text], ["Status", STATUS[rec.status] || rec.status],
      ["Gaps it closes", rec.gaps_closed.length ? rec.gaps_closed.join(", ") : "None found in your assessed topics"],
      ["Data", c.is_verified ? `Verified ${c.last_verified_date || ""}` : `Not yet verified by a person${c.collected_at ? "; collected " + DLE.when(c.collected_at, { time: false }) : ""}`]]
      .filter(([, v]) => v);
    const about = el("section", { class: "card", "aria-labelledby": "about-h" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "about-h" }, "About this course"),
      d.subject_image ? el("img", { src: `/api/v2/recommendations/${id}/image`, alt: `Picture for ${rec.course_title}`, class: "img-fluid rounded mb-3 cm-picture" }) : null,
      c.description ? el("p", {}, c.description) : el("p", { class: "text-secondary" }, "No description recorded."),
      el("dl", { class: "row small mb-3" }, facts.flatMap(([k, v]) => [el("dt", { class: "col-sm-4" }, k), el("dd", { class: "col-sm-8 mb-1" }, v)])),
      actions));

    const weeks = el("section", { class: "card", "aria-labelledby": "weeks-h" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "weeks-h" }, "Weekly outline"),
      d.weeks.length ? el("ol", { class: "list-unstyled mb-0" }, d.weeks.map((w) => el("li", { class: "mb-2" },
        el("strong", {}, w.week_no ? `Week ${w.week_no}: ` : ""), w.title,
        w.topics_text ? el("div", { class: "small text-secondary" }, w.topics_text) : null)))
        : el("p", { class: "text-secondary mb-0" }, "No weekly outline recorded for this course.")));

    const runs = el("section", { class: "card", "aria-labelledby": "runs-h" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "runs-h" }, "Runs and introduction video"),
      d.runs.length ? el("ul", { class: "mb-3" }, d.runs.map((x) => el("li", {}, `${x.run_period}: `,
        x.start_date ? `${DLE.when(x.start_date, { time: false })} to ${DLE.when(x.end_date, { time: false })}` : "dates not recorded",
        x.exam_date ? `, exam ${DLE.when(x.exam_date, { time: false })}` : "")))
        : el("p", { class: "text-secondary" }, "No run dates recorded."),
      d.videos.length ? el("ul", { class: "mb-0" }, d.videos.map((v) => el("li", {},
        el("a", { href: v.url, target: "_blank", rel: "noopener noreferrer" }, v.title, " ", icon("external-link")))))
        : el("p", { class: "text-secondary mb-0" }, "No introduction video recorded.")));

    const whyBox = el("div", {}, DLE.skeleton(3));
    const why = el("section", { class: "card", "aria-labelledby": "why-h" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "why-h" }, "Why this course fits me"), whyBox));
    page.replaceChildren(back, el("div", { class: "row g-3" },
      el("div", { class: "col-12" }, why),
      el("div", { class: "col-lg-7" }, about), el("div", { class: "col-lg-5 d-flex flex-column gap-3" }, runs, weeks)));
    loadWhy(whyBox);
  }

  async function loadWhy(box) {
    const r = await DLE.api(`/api/v2/recommendations/${id}/why`);
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => loadWhy(box))); return; }
    DLE.renderWhy(box, r.data);
  }

  load();
});
