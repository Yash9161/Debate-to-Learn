DLE.initShell("admin").then(() => {
  const { el, setAlert, fmt } = DLE;

  async function manageCourses(row, reload) {
    const m = DLE.modal("Teaching assignments: " + row.full_name, { size: "modal-lg" });
    const msg = el("div");
    const list = el("tbody");
    const course = el("select", { class: "form-select", id: "fa-course" });
    const period = el("select", { class: "form-select", id: "fa-period" });
    for (const o of await DLE.options.courses()) course.append(el("option", { value: o.value }, o.label));
    for (const o of await DLE.options.periods()) period.append(el("option", { value: o.value }, o.label));
    const add = el("button", { class: "btn btn-primary", type: "button" }, "Assign");

    function render(item) {
      list.replaceChildren();
      if (!item.courses.length) list.append(el("tr", {}, el("td", { colspan: 3, class: "text-secondary" }, "No courses assigned.")));
      for (const c of item.courses) {
        const remove = el("button", { class: "btn btn-outline-danger btn-sm", type: "button" }, "Remove");
        remove.addEventListener("click", async () => {
          const res = await DLE.api(`/api/faculty/${row.id}/courses/${c.course_id}/${c.period_id}`, { method: "DELETE" });
          if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
          render(res.data.item); reload();
        });
        list.append(el("tr", {}, el("td", {}, `${c.course_code} – ${c.course_title}`),
          el("td", {}, c.period_code), el("td", { class: "text-end" }, remove)));
      }
    }

    add.addEventListener("click", async () => {
      if (!course.value || !period.value) { setAlert(msg, "warning", "Create a course and an academic period first."); return; }
      const res = await DLE.api(`/api/faculty/${row.id}/courses`, { method: "POST", body: { course_id: course.value, period_id: period.value } });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      setAlert(msg, null, "");
      render(res.data.item); reload();
    });

    m.body.append(msg,
      el("table", { class: "table table-sm" }, el("thead", {}, el("tr", {}, el("th", {}, "Course"), el("th", {}, "Period"), el("th", {}, ""))), list),
      el("div", { class: "row g-2 align-items-end" },
        el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "fa-course" }, "Course"), course),
        el("div", { class: "col-md-4" }, el("label", { class: "form-label", for: "fa-period" }, "Period"), period),
        el("div", { class: "col-md-2" }, add)));
    m.footer.append(el("button", { class: "btn btn-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
    const res = await DLE.api(`/api/faculty/${row.id}`);
    if (res.ok) render(res.data.item); else setAlert(msg, "danger", res.data.error);
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    m.show();
  }

  DLE.crud({
    mount: document.getElementById("page"), title: "Faculty members", singular: "faculty member",
    listUrl: "/api/faculty", createUrl: "/api/faculty", itemUrl: (r) => `/api/faculty/${r.id}`, canDelete: true,
    bulkDelete: { url: "/api/faculty/bulk-delete", plural: "faculty",
      message: (rows) => `This permanently deletes ${rows.length === 1 ? "this faculty member" : `these ${rows.length} faculty members`}: their profiles, login accounts, teaching assignments and teaching needs. It cannot be undone. If any of them has authored syllabi or given labels, feedback or ratings, nothing is deleted; deactivate those accounts on the Users page instead.` },
    deleteMessage: (r) => `This permanently deletes ${r.full_name}: the faculty profile, the login account, teaching assignments and teaching needs. It cannot be undone. A faculty member who has authored syllabi or given labels or feedback cannot be deleted; deactivate the account on the Users page instead.`,
    columns: [{ key: "full_name", label: "Name" }, { key: "username", label: "Username" },
              { key: "department_code", label: "Department" }, { key: "employee_code", label: "Employee code" },
              { key: "designation", label: "Designation" }, { key: "course_count", label: "Courses" },
              { label: "Account", render: (r) => (r.is_active ? "active" : "inactive") }],
    fields: [
      { name: "username", label: "Username", required: true, createOnly: true, maxlength: 64 },
      { name: "full_name", label: "Full name", required: true, maxlength: 200 },
      { name: "email", label: "Email", type: "email", maxlength: 200 },
      { name: "department_id", label: "Department", type: "select", options: DLE.options.departments },
      { name: "employee_code", label: "Employee code", maxlength: 40 },
      { name: "designation", label: "Designation", maxlength: 100 },
      { name: "expertise", label: "Expertise", type: "textarea", maxlength: 1000 },
      { name: "generate_password", label: "Generate a temporary password", type: "checkbox", createOnly: true, default: true,
        help: "If unticked and no password is typed, the account cannot sign in until you set one on the Users page." },
      { name: "password", label: "Or set a password", type: "password", createOnly: true, maxlength: 128 },
    ],
    transform: (data, editing) => {
      if (editing) return {};
      if (!data.password) delete data.password; else data.generate_password = false;
      return data;
    },
    onCreated: (data) => {
      if (data.temporary_password) DLE.showSecrets([{ username: data.username, temporary_password: data.temporary_password }], "Faculty account created.");
    },
    actions: [{ label: "Courses", onClick: manageCourses }],
  });
});
