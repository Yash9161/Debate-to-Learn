DLE.initShell("admin").then(() => {
  DLE.crud({
    mount: document.getElementById("page"), title: "Courses", singular: "course",
    listUrl: "/api/courses", createUrl: "/api/courses", itemUrl: (r) => `/api/courses/${r.id}`, canDelete: true,
    columns: [{ key: "code", label: "Code" }, { key: "title", label: "Title" }, { key: "department_code", label: "Department" },
              { key: "credits", label: "Credits" }, { key: "semester", label: "Semester" }, { key: "course_type", label: "Type" }],
    fields: [
      { name: "department_id", label: "Department", type: "select", required: true, options: DLE.options.departments },
      { name: "code", label: "Course code", required: true, maxlength: 20 },
      { name: "title", label: "Title", required: true, maxlength: 200 },
      { name: "credits", label: "Credits", type: "number", step: "0.5", min: 0, max: 40, required: true },
      { name: "semester", label: "Semester", type: "number", min: 1, max: 12 },
      { name: "course_type", label: "Type", type: "select", required: true, default: "core",
        options: ["core", "elective", "lab", "other"] },
    ],
  });
});
