DLE.initShell("admin").then(() => {
  const { el, setAlert } = DLE;

  async function openRecord(row) {
    const m = DLE.modal("Academic record", { size: "modal-xl" });
    const msg = el("div");
    const view = el("div");
    const course = el("select", { class: "form-select", id: "en-course" });
    const period = el("select", { class: "form-select", id: "en-period" });
    const attempt = el("input", { class: "form-control", id: "en-attempt", type: "number", min: 1, max: 20, value: 1 });
    const grade = el("input", { class: "form-control", id: "en-grade", maxlength: 5, placeholder: "blank = in progress" });
    for (const o of await DLE.options.courses()) course.append(el("option", { value: o.value }, o.label));
    for (const o of await DLE.options.periods()) period.append(el("option", { value: o.value }, o.label));
    const add = el("button", { class: "btn btn-primary", type: "button" }, "Add enrolment");

    async function load() {
      const res = await DLE.api(`/api/students/${row.id}/record`);
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      DLE.renderRecord(view, res.data, {
        onEditEnrolment: async (e) => {
          const g = window.prompt(`Grade for ${e.course_code} (${e.period_code}, attempt ${e.attempt_no}). Leave empty to clear:`, e.grade || "");
          if (g === null) return;
          const r = await DLE.api(`/api/enrolments/${e.id}`, { method: "PATCH", body: { grade: g } });
          if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
          setAlert(msg, null, ""); load();
        },
        onDeleteEnrolment: async (e) => {
          if (!(await DLE.confirmDialog({ title: `Delete the enrolment in ${e.course_code}?`, danger: true, confirmLabel: "Delete", message: `The ${e.period_code} enrolment and its grade are removed; CGPA is recalculated.` }))) return;
          const r = await DLE.api(`/api/enrolments/${e.id}`, { method: "DELETE" });
          if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
          load();
        },
      });
    }

    add.addEventListener("click", async () => {
      if (!course.value || !period.value) { setAlert(msg, "warning", "Create a course and an academic period first."); return; }
      const res = await DLE.api("/api/enrolments", { method: "POST", body: {
        student_id: row.id, course_id: course.value, period_id: period.value, attempt_no: attempt.value, grade: grade.value } });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      setAlert(msg, null, ""); grade.value = ""; load();
    });

    m.body.append(msg, view, el("hr"), el("h3", { class: "h6" }, "Add enrolment"),
      el("div", { class: "row g-2 align-items-end" },
        el("div", { class: "col-md-4" }, el("label", { class: "form-label", for: "en-course" }, "Course"), course),
        el("div", { class: "col-md-3" }, el("label", { class: "form-label", for: "en-period" }, "Period"), period),
        el("div", { class: "col-md-1" }, el("label", { class: "form-label", for: "en-attempt" }, "Attempt"), attempt),
        el("div", { class: "col-md-2" }, el("label", { class: "form-label", for: "en-grade" }, "Grade"), grade),
        el("div", { class: "col-md-2" }, add)));
    m.footer.append(el("button", { class: "btn btn-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    await load();
    m.show();
  }

  DLE.crud({
    mount: document.getElementById("page"), title: "Students", singular: "student",
    listUrl: "/api/students", createUrl: "/api/students", itemUrl: (r) => `/api/students/${r.id}`, canDelete: true,
    bulkDelete: { url: "/api/students/bulk-delete", plural: "students",
      message: (rows) => `This permanently deletes ${rows.length === 1 ? "this student" : `these ${rows.length} students`}: their profiles, login accounts, enrolments, topic-level marks, recommendations and learning paths. It cannot be undone. To keep the records and only stop sign-in, deactivate the accounts on the Users page instead.` },
    deleteMessage: (r) => `This permanently deletes ${r.full_name} (${r.roll_no}): the student profile, the login account, enrolments, topic-level marks, recommendations and learning paths. It cannot be undone. To keep the records and only stop sign-in, deactivate the account on the Users page instead.`,
    columns: [{ key: "roll_no", label: "Roll no." }, { key: "full_name", label: "Name" }, { key: "username", label: "Username" },
              { label: "Program", render: (r) => `${r.department_code} / ${r.program_code}` },
              { key: "current_semester", label: "Semester" }, { key: "grade_scale_name", label: "Grade scale" },
              { label: "Account", render: (r) => (r.is_active ? "active" : "inactive") }],
    fields: [
      { name: "roll_no", label: "Roll number", required: true, maxlength: 40 },
      { name: "full_name", label: "Full name", required: true, maxlength: 200 },
      { name: "username", label: "Username", createOnly: true, maxlength: 64, help: "Leave empty to use the roll number." },
      { name: "email", label: "Email", type: "email", maxlength: 200 },
      { name: "program_id", label: "Program", type: "select", required: true, options: DLE.options.programs },
      { name: "admission_year", label: "Admission year", type: "number", min: 1950, max: 2100 },
      { name: "current_semester", label: "Current semester", type: "number", min: 1, max: 12 },
      { name: "grade_scale_id", label: "Grade scale", type: "select", options: DLE.options.gradeScales,
        help: "Needed before grades can be recorded. Cannot change once grades exist." },
      { name: "generate_password", label: "Generate a temporary password", type: "checkbox", createOnly: true, default: true },
      { name: "password", label: "Or set a password", type: "password", createOnly: true, maxlength: 128 },
    ],
    transform: (data, editing) => {
      if (editing) return {};
      if (!data.username) delete data.username;
      if (!data.password) delete data.password; else data.generate_password = false;
      return data;
    },
    onCreated: (data) => {
      if (data.temporary_password) DLE.showSecrets([{ username: data.username, temporary_password: data.temporary_password }], "Student account created.");
    },
    actions: [{ label: "Record", onClick: openRecord }],
  });
});
