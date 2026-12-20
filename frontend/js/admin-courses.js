// Admin Courses: the subjects list, and (second tab) Course matching, where each subject gets its online courses.
DLE.initShell("admin").then(() => {
  const { el } = DLE;
  const page = document.getElementById("page");
  let tabsApi;
  const matchingBox = el("div");

  function renderSubjects(panel) {
    const box = el("div");
    panel.append(box);
    DLE.crud({
      mount: box, title: "Subjects", singular: "course",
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
      actions: [{ label: "Match online courses", onClick: (row) => {
        history.replaceState(null, "", `?course=${row.id}#matching`);
        const wasRendered = !!matchingBox.dataset.loaded;
        tabsApi.select("matching");
        if (wasRendered) DLE.renderCourseMatching(matchingBox, "admin");
        window.scrollTo({ top: 0 });
      } }],
    });
  }

  tabsApi = DLE.tabs([
    { id: "subjects", label: "Subjects", render: renderSubjects },
    { id: "matching", label: "Course matching", render: (panel) => {
      panel.append(el("p", { class: "small text-secondary mt-2" },
        "Choose a subject, then add the NPTEL and MIT online courses that fit it: Auto match and press Keep, pick one from the list, or enter one by hand. Kept courses are saved straight away."),
        matchingBox);
      if (!matchingBox.dataset.loaded) { matchingBox.dataset.loaded = "1"; DLE.renderCourseMatching(matchingBox, "admin"); }
    } },
  ], { label: "Courses", initial: (location.hash || "").slice(1) || "subjects",
    onChange: (id) => history.replaceState(null, "", location.pathname + location.search + (id === "subjects" ? "" : "#" + id)) });
  page.append(tabsApi.node);
});
