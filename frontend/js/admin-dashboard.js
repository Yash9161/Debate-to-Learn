// Admin overview from /api/dashboard/admin. DLE.renderAdminOverview(container)
// Every card says, in plain words, what its number means. Every number comes from the database.
(function () {
  const { el, statCard, chartCard, colors: C, plural } = DLE;
  const AVAIL = [["running", "Running now", C.green], ["upcoming", "Starting soon", C.blue], ["self_paced", "Any time (self-paced)", C.cyan], ["ended", "Finished", C.body], ["unknown", "Dates not known", C.grey]];
  const RECS = [["proposed", "Not published yet", C.grey], ["published", "Waiting for the student", C.blue], ["accepted", "Accepted", C.green],
    ["change_requested", "Student asked for another", C.amber], ["declined", "Declined by faculty", C.red], ["superseded", "Replaced by a newer run", C.body]];

  // a stat card with a one-line "what this means" under it
  function card(label, value, detail, meaning, opts = {}) {
    const c = statCard(label, value, detail, { col: "col-12 col-sm-6 col-lg-3", ...opts });
    const body = c.querySelector(".card-body") || c.firstChild;
    (body || c).append(el("p", { class: "small text-secondary mb-0 mt-2 border-top pt-2" }, meaning));
    return c;
  }

  DLE.renderAdminOverview = async function (box) {
    box.replaceChildren(DLE.skeleton(6));
    const r = await DLE.api("/api/dashboard/admin");
    if (!r.ok) { box.replaceChildren(DLE.errorState(r.data.error, () => DLE.renderAdminOverview(box))); return; }
    const d = r.data;
    const users = Object.values(d.users).reduce((a, u) => a + u.active + u.inactive, 0);
    const inactive = Object.values(d.users).reduce((a, u) => a + u.inactive, 0);
    const count = (role) => (d.users[role] ? d.users[role].active + d.users[role].inactive : 0);
    const th = d.matching.thresholds;
    const md = d.minor_degree;
    const model = d.matching.model.state === "ready" ? "Ready" : d.matching.model.state === "unavailable" ? "Not installed" : d.matching.model.state.replace(/_/g, " ");
    const by = d.recommendations.by_status;
    const section = (title, intro, ...children) => el("section", { class: "mb-4", "aria-label": title },
      el("h2", { class: "h6 text-secondary mb-1" }, title), intro ? el("p", { class: "small text-secondary mb-2" }, intro) : null, ...children);

    box.replaceChildren(
      section("People and records", null,
        el("div", { class: "row g-2 g-md-3" },
          card("Accounts", String(users), `${count("admin")} admin · ${count("faculty")} faculty · ${count("student")} students${inactive ? ` · ${inactive} switched off` : ""}`,
            "Everyone who can sign in. A switched-off account cannot sign in until it is switched on again."),
          card("Subjects", String(d.academic.courses), `${plural(d.academic.enrolments, "enrolment")} · ${plural(d.academic.departments, "branch", "branches")}`,
            "Subjects taught at the college. An enrolment is one student taking one subject."),
          card("Topic scores", String(d.evidence.records), `for ${d.evidence.students_with_evidence} of ${plural(d.academic.students, "student")}`,
            "Marks entered by faculty for single syllabus topics. They show which topics each student is weak in; recommendations are built on them."),
          card("Minor Degree", md ? `${md.qualify} of ${md.checked} qualify` : "No rules", md ? md.name : "",
            md ? "Students who meet every VTU Minor Degree rule today (semester, CGPA, no backlogs). Each one gets a notification." : "No Minor Degree rule set is switched on.",
            { muted: !md }))),
      section("Online courses (NPTEL and MIT)", null,
        el("div", { class: "row g-3" },
          el("div", { class: "col-md-4" }, card("Online courses in the list", String(d.nptel.courses),
            `${d.nptel.freshness.verified || 0} checked by a person`,
            "Free courses read from the official NPTEL and MIT OpenCourseWare websites, or typed in by hand. A course is “checked” once someone confirms its details.", { col: "" })),
          el("div", { class: "col-md-4" }, card("Kept for subjects", String(d.course_matches.kept),
            `for ${d.course_matches.subjects} of ${plural(d.academic.courses, "subject")}${d.course_matches.suggested ? ` · ${d.course_matches.suggested} suggestions waiting` : ""}`,
            "Online courses that someone pressed Keep on (Courses → Course matching). Recommendations only ever choose from these.", { col: "" }),
            el("a", { class: "small d-inline-flex align-items-center gap-1 mt-2", href: "/admin/courses.html#matching" }, "Course matching", DLE.icon("chevron-right"))),
          el("div", { class: "col-md-4" }, chartCard({ title: "When the online courses run", type: "bar", horizontal: true, labels: AVAIL.map((f) => f[1]),
            datasets: [{ label: "Courses", data: AVAIL.map((f) => d.nptel.availability[f[0]] || 0), colors: AVAIL.map((f) => f[2]) }], emptyText: "No online courses yet." })))),
      section("Matching and recommendations", "Matching finds online courses that cover a subject's topics. Recommending picks the best of those for each student.",
        el("div", { class: "row g-2 g-md-3 mb-3" },
          card("Faculty match checks", String(d.matching.labels),
            th ? (th.eval_f1 !== null && th.eval_f1 !== undefined ? `agreement score ${Number(th.eval_f1).toFixed(2)} out of 1${th.eval_n ? `, from ${th.eval_n} checks` : ""}` : "cut-offs still at their starting values") : "No cut-offs set",
            "How many times a faculty member said whether a syllabus topic and an NPTEL week really teach the same thing. The app tests its own matching against these answers: the agreement score (called F1) is 1 when the app always agrees with faculty and 0 when it never does."),
          card("Recommendations", String(d.recommendations.total), `${plural(d.recommendations.students, "student")} · ${d.recommendations.created_last_30_days} made in the last 30 days`,
            "One recommendation is one online course suggested to one student for one subject."),
          card("Student answers", `${by.accepted || 0} accepted`, `${by.published || 0} waiting · ${by.change_requested || 0} asked for another course`,
            "What students did after a recommendation was published to them."),
          card("Language model", model, "all-MiniLM-L6-v2, runs on this computer",
            "The AI model that reads course text and measures how alike two pieces of text are. It works offline; no paid or online AI service is used.", { muted: true })),
        el("div", { class: "row g-3" },
          el("div", { class: "col-lg-6" }, chartCard({ title: "Recommendations by what happened to them", type: "bar", horizontal: true, labels: RECS.map((p) => p[1]),
            datasets: [{ label: "Recommendations", data: RECS.map((p) => by[p[0]] || 0), colors: RECS.map((p) => p[2]) }], emptyText: "No recommendations yet." })),
          el("div", { class: "col-lg-6" }, chartCard({ title: "Activity in the last 14 days", type: "line", labels: d.activity_14_days.map((a) => a.date.slice(5)),
            datasets: [{ label: "Logged actions", data: d.activity_14_days.map((a) => a.events), color: C.blue }], emptyText: "No activity in the last 14 days." })))),
      d.tickets.open_to_admins ? el("p", { class: "small" }, DLE.icon("ticket"), ` ${plural(d.tickets.open_to_admins, "open ticket")} sent to administrators. `,
        el("a", { href: "/admin/notifications.html" }, "Open notifications")) : "");
  };
})();
