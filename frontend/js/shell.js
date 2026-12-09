// App shell for signed-in pages: sidebar navigation (off-canvas on small screens),
// top bar with user menu, sample-data banner, change-password dialog and toasts.
// Usage: DLE.initShell("student").then((user) => { ...page code... })
(function () {
  const ROLE_LABEL = { student: "Student", faculty: "Faculty", admin: "Administrator" };
  const NAV = {
    admin: [
      ["Overview", [["Dashboard", "/admin/index.html"]]],
      ["People", [["Users", "/admin/users.html"], ["Faculty", "/admin/faculty.html"], ["Students", "/admin/students.html"]]],
      ["Academics", [["Institution", "/admin/institution.html"], ["Courses", "/admin/courses.html"], ["Honours rules", "/admin/honours.html"]]],
      ["Data", [["Courses (NPTEL & free)", "/admin/nptel.html"], ["Course catalogue", "/admin/catalog.html"], ["CSV / Excel import", "/admin/import.html"]]],
      ["AI", [["Matching & model", "/admin/ai.html"], ["Knowledge graph", "/admin/kg.html"], ["Evaluation", "/admin/evaluation.html"]]],
    ],
    faculty: [["Faculty", [["Dashboard", "/faculty/index.html"], ["Syllabi", "/faculty/syllabi.html"], ["NPTEL matching", "/faculty/matching.html"], ["Competency", "/faculty/competency.html"], ["Compare versions", "/faculty/compare.html"], ["Recommendations", "/faculty/recommendations.html"], ["Prerequisites", "/faculty/prerequisites.html"], ["Knowledge graph", "/faculty/kg.html"], ["Evaluation", "/faculty/evaluation.html"]]]],
    student: [["Student", [["My records", "/student/index.html"]]]],
  };

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v; else node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }

  function initials(name) {
    return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "?";
  }

  // ---------------------------------------------------------------- toasts
  function toast(message, kind = "success") {
    let box = document.getElementById("toast-box");
    if (!box) {
      box = el("div", { id: "toast-box", class: "toast-container position-fixed bottom-0 end-0 p-3" });
      document.body.append(box);
    }
    const t = el("div", { class: `toast align-items-center text-bg-${kind} border-0`, role: kind === "danger" ? "alert" : "status",
      "aria-live": kind === "danger" ? "assertive" : "polite", "aria-atomic": "true" },
      el("div", { class: "d-flex" }, el("div", { class: "toast-body" }, message),
        el("button", { type: "button", class: "btn-close btn-close-white me-2 m-auto", "data-bs-dismiss": "toast", "aria-label": "Close" })));
    box.append(t);
    t.addEventListener("hidden.bs.toast", () => t.remove());
    new bootstrap.Toast(t, { delay: kind === "danger" ? 6000 : 3500 }).show();
  }

  // ---------------------------------------------------------------- layout
  function buildSidebar(user) {
    const path = window.location.pathname;
    const body = el("div", { class: "offcanvas-body d-flex flex-column p-0" },
      el("a", { class: "app-brand d-none d-lg-flex", href: user.home }, el("span", { class: "app-brand-mark", "aria-hidden": "true" }, "DL"), "DeepLearnEdu"));
    for (const [section, links] of NAV[user.role] || []) {
      body.append(el("div", { class: "app-nav-label" }, section));
      const ul = el("ul", { class: "app-nav" });
      for (const [label, href] of links) {
        const a = el("a", { href }, label);
        if (path === href) { a.classList.add("active"); a.setAttribute("aria-current", "page"); }
        ul.append(el("li", {}, a));
      }
      body.append(ul);
    }
    body.append(el("div", { class: "app-sidebar-footer" }, "Signed in as " + ROLE_LABEL[user.role]));
    return el("aside", { class: "app-sidebar offcanvas-lg offcanvas-start", id: "app-sidebar", tabindex: "-1", "aria-label": "Main navigation" },
      el("div", { class: "offcanvas-header" },
        el("a", { class: "app-brand p-0", href: user.home }, el("span", { class: "app-brand-mark", "aria-hidden": "true" }, "DL"), "DeepLearnEdu"),
        el("button", { type: "button", class: "btn-close", "data-bs-dismiss": "offcanvas", "data-bs-target": "#app-sidebar", "aria-label": "Close menu" })),
      body);
  }

  function buildTopbar(user) {
    const menuBtn = el("button", { class: "btn btn-link p-2 d-lg-none", type: "button", "data-bs-toggle": "offcanvas",
      "data-bs-target": "#app-sidebar", "aria-controls": "app-sidebar", "aria-label": "Open menu" },
      el("span", { class: "navbar-toggler-icon-dark", "aria-hidden": "true" }));
    const userMenu = el("div", { class: "dropdown app-user" },
      el("button", { class: "btn btn-link dropdown-toggle d-flex align-items-center gap-2 px-1", type: "button",
        "data-bs-toggle": "dropdown", "aria-expanded": "false" },
        el("span", { class: "app-avatar", "aria-hidden": "true" }, initials(user.full_name)),
        el("span", { class: "d-none d-sm-inline fw-medium" }, user.full_name)),
      el("ul", { class: "dropdown-menu dropdown-menu-end shadow-sm" },
        el("li", {}, el("div", { class: "dropdown-header" }, user.username + " · " + ROLE_LABEL[user.role])),
        el("li", {}, el("button", { class: "dropdown-item", type: "button", id: "btn-change-password" }, "Change password")),
        el("li", {}, el("hr", { class: "dropdown-divider" })),
        el("li", {}, el("button", { class: "dropdown-item text-danger", type: "button", id: "btn-logout" }, "Sign out"))));
    return el("header", { class: "app-topbar" }, menuBtn,
      el("a", { class: "fw-bold text-decoration-none text-reset d-lg-none", href: user.home }, "DeepLearnEdu"),
      el("div", { class: "ms-auto d-flex align-items-center gap-2" },
        user.is_sample ? el("span", { class: "badge badge-sample d-none d-sm-inline", title: "This is a sample account from the seed script" }, "Sample account") : null,
        userMenu));
  }

  function buildLayout(user) {
    const main = document.querySelector("main");
    const content = el("div", { class: "app-content" });
    const appMain = el("div", { class: "app-main" }, buildTopbar(user), content);
    const layout = el("div", { class: "app-layout" }, buildSidebar(user), appMain);
    document.body.prepend(layout);
    if (main) content.append(main);
    // Sample-data banner (rule: sample records must be visibly marked).
    fetch("/api/health", { headers: { Accept: "application/json" } }).then((r) => r.json()).then((h) => {
      if (h.database && h.database.sample_data_present) {
        appMain.insertBefore(el("div", { class: "sample-banner", role: "note" },
          el("strong", {}, "Sample data is loaded. "),
          "Records marked SAMPLE DATA are fictional and exist only for demonstration."), appMain.children[1]);
      }
    }).catch(() => {});
  }

  // ---------------------------------------------------------------- change password
  function buildPasswordModal() {
    const modal = el("div", { class: "modal fade", id: "password-modal", tabindex: "-1", "aria-labelledby": "pw-title" });
    modal.innerHTML = `
      <div class="modal-dialog modal-dialog-centered">
        <form class="modal-content" id="password-form" novalidate>
          <div class="modal-header">
            <h2 class="modal-title fs-5" id="pw-title">Change password</h2>
            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
          </div>
          <div class="modal-body">
            <div class="alert d-none" id="pw-message" role="alert"></div>
            <div class="mb-3">
              <label class="form-label" for="pw-current">Current password</label>
              <input class="form-control" type="password" id="pw-current" autocomplete="current-password" maxlength="128" required>
            </div>
            <div class="mb-3">
              <label class="form-label" for="pw-new">New password</label>
              <input class="form-control" type="password" id="pw-new" autocomplete="new-password" minlength="8" maxlength="128" required>
              <div class="form-text">8–128 characters and must not contain your username. Your other signed-in sessions will end.</div>
            </div>
            <div class="mb-1">
              <label class="form-label" for="pw-repeat">Repeat new password</label>
              <input class="form-control" type="password" id="pw-repeat" autocomplete="new-password" maxlength="128" required>
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-outline-secondary" data-bs-dismiss="modal">Cancel</button>
            <button type="submit" class="btn btn-primary" id="pw-submit">Change password</button>
          </div>
        </form>
      </div>`;
    return modal;
  }

  function wirePasswordModal(modalNode, forced) {
    const modal = new bootstrap.Modal(modalNode, forced ? { backdrop: "static", keyboard: false } : {});
    const form = modalNode.querySelector("#password-form");
    const msg = modalNode.querySelector("#pw-message");
    const show = (text, kind) => { msg.textContent = text; msg.className = "alert alert-" + kind; };
    document.getElementById("btn-change-password").addEventListener("click", () => {
      form.reset();
      msg.className = "alert d-none";
      modal.show();
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const current = form.querySelector("#pw-current").value;
      const next = form.querySelector("#pw-new").value;
      if (!current || !next) return show("Fill in all fields.", "danger");
      if (next !== form.querySelector("#pw-repeat").value) return show("New passwords do not match.", "danger");
      const res = await DLE.api("/api/auth/change-password", { method: "POST", body: { current_password: current, new_password: next } });
      if (res.ok) {
        form.reset();
        if (forced) { window.location.reload(); return; }
        modal.hide();
        toast("Password changed.");
      } else {
        show((res.data && res.data.error) || "Could not change password.", "danger");
      }
    });
    if (forced) {
      modalNode.querySelectorAll("[data-bs-dismiss]").forEach((b) => b.remove());
      show("Your password was set by an administrator. Choose a new password to continue.", "warning");
      modal.show();
    }
  }

  async function logout() {
    await DLE.api("/api/auth/logout", { method: "POST" });
    window.location.replace("/login.html");
  }

  async function initShell(role) {
    let info;
    try {
      info = await DLE.me();
    } catch (err) {
      document.body.prepend(el("div", { class: "alert alert-danger m-3" }, "Cannot reach the server."));
      throw err;
    }
    if (!info.authenticated) { window.location.replace("/login.html"); return new Promise(() => {}); }
    if (info.user.role !== role) { window.location.replace(info.user.home); return new Promise(() => {}); }
    buildLayout(info.user);
    const modalNode = buildPasswordModal();
    document.body.append(modalNode);
    const forced = !!info.user.must_change_password;
    wirePasswordModal(modalNode, forced);
    document.getElementById("btn-logout").addEventListener("click", logout);
    document.querySelectorAll("[data-user-name]").forEach((n) => { n.textContent = info.user.full_name; });
    if (forced) return new Promise(() => {}); // page content loads after the password is changed
    if (DLE._shellResolve) DLE._shellResolve(info.user);
    return info.user;
  }

  let resolveShell;
  const shellReady = new Promise((r) => { resolveShell = r; });
  window.DLE = Object.assign(window.DLE || {}, { initShell, toast, shellReady, _shellResolve: (u) => resolveShell(u) });
})();
