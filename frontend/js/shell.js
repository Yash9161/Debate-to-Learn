// App shell for signed-in pages: header (logo, account menu), side navigation (off-canvas on small screens),
// sample-data banner, change-password dialog and toasts.
// Usage: DLE.initShell("student").then((user) => { ...page code... })
(function () {
  const ROLE_LABEL = { student: "Student", faculty: "Faculty", admin: "Administrator" };
  // [label, href, icon]
  const NAV = {
    admin: [
      ["Overview", [["Overview", "/admin/index.html", "layout-dashboard"]]],
      ["People", [["Users", "/admin/users.html", "users"], ["Faculty", "/admin/faculty.html", "user"], ["Students", "/admin/students.html", "graduation-cap"]]],
      ["Academics", [["Institution", "/admin/institution.html", "building-2"], ["Courses", "/admin/courses.html", "book-marked"], ["Honours rules", "/admin/honours.html", "circle-check"]]],
      ["Data", [["Courses (NPTEL & free)", "/admin/nptel.html", "library"], ["Course catalogue", "/admin/catalog.html", "cloud-download"], ["CSV / Excel import", "/admin/import.html", "upload"]]],
      ["AI", [["Matching & model", "/admin/ai.html", "cpu"], ["Knowledge graph", "/admin/kg.html", "network"], ["Evaluation", "/admin/evaluation.html", "chart-column"]]],
    ],
    faculty: [
      ["Teaching", [["Overview", "/faculty/index.html", "layout-dashboard"], ["Syllabi", "/faculty/syllabi.html", "book-open"], ["NPTEL matching", "/faculty/matching.html", "arrow-left-right"], ["Compare versions", "/faculty/compare.html", "workflow"]]],
      ["Students", [["Competency", "/faculty/competency.html", "clipboard-list"], ["Recommendations", "/faculty/recommendations.html", "lightbulb"]]],
      ["Data", [["Prerequisites", "/faculty/prerequisites.html", "signpost"], ["Knowledge graph", "/faculty/kg.html", "network"], ["Evaluation", "/faculty/evaluation.html", "chart-column"]]],
    ],
    student: [["Student", [["My progress", "/student/index.html", "house"]]]],
  };

  const { el, icon } = DLE;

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
      el("div", { class: "d-flex align-items-start" }, el("div", { class: "toast-body d-flex gap-2" },
        icon(kind === "danger" ? "triangle-alert" : "circle-check", { cls: "mt-1" }), el("span", {}, message)),
        el("button", { type: "button", class: "btn-close btn-close-white me-2 m-auto", "data-bs-dismiss": "toast", "aria-label": "Close" })));
    box.append(t);
    t.addEventListener("hidden.bs.toast", () => t.remove());
    new bootstrap.Toast(t, { delay: kind === "danger" ? 6000 : 3500 }).show();
  }

  // ---------------------------------------------------------------- layout
  // The supplied logo, unaltered: full lockup from 480px, the DLE symbol (cropped from it) on narrow phones.
  function logoLink(href) {
    return el("a", { class: "app-logo", href, "aria-label": "DeepLearnEdu home" },
      el("picture", {},
        el("source", { media: "(min-width: 480px)", srcset: "/assets/brand/logo.webp", width: "758", height: "96" }),
        el("img", { src: "/assets/brand/logo-symbol.webp", width: "234", height: "96", alt: "DeepLearnEdu" })));
  }

  function buildSidebar(user) {
    const path = window.location.pathname;
    const body = el("div", { class: "offcanvas-body d-flex flex-column p-0" });
    for (const [section, links] of NAV[user.role] || []) {
      body.append(el("div", { class: "app-nav-label" }, section));
      const ul = el("ul", { class: "app-nav" });
      for (const [label, href, ico] of links) {
        const a = el("a", { href }, icon(ico), label);
        if (path === href) { a.classList.add("active"); a.setAttribute("aria-current", "page"); }
        ul.append(el("li", {}, a));
      }
      body.append(ul);
    }
    body.append(el("div", { class: "app-sidebar-footer" }, "Signed in as " + ROLE_LABEL[user.role]));
    return el("nav", { class: "app-sidebar offcanvas-lg offcanvas-start", id: "app-sidebar", tabindex: "-1", "aria-label": "Main" },
      el("div", { class: "offcanvas-header d-lg-none" },
        el("span", { class: "offcanvas-title" }, "Menu"),
        el("button", { type: "button", class: "btn btn-link btn-icon text-reset", "data-bs-dismiss": "offcanvas", "data-bs-target": "#app-sidebar",
          "aria-label": "Close menu" }, icon("x", { cls: "icon-lg" }))),
      body);
  }

  function buildHeader(user) {
    const userMenu = el("div", { class: "dropdown app-user" },
      el("button", { class: "btn btn-link dropdown-toggle d-flex align-items-center gap-2 px-1", type: "button",
        "data-bs-toggle": "dropdown", "aria-expanded": "false" },
        el("span", { class: "app-avatar", "aria-hidden": "true" }, initials(user.full_name)),
        el("span", { class: "app-user-name" }, user.full_name, DLE.visuallyHidden(", account menu"))),
      el("ul", { class: "dropdown-menu dropdown-menu-end" },
        el("li", {}, el("div", { class: "dropdown-header" }, user.username + " · " + ROLE_LABEL[user.role])),
        el("li", {}, el("button", { class: "dropdown-item", type: "button", id: "btn-change-password" }, icon("key-round"), "Change password")),
        el("li", {}, el("hr", { class: "dropdown-divider" })),
        el("li", {}, el("button", { class: "dropdown-item text-danger", type: "button", id: "btn-logout" }, icon("log-out"), "Sign out"))));
    // students have one page with its own section bar, so they get no navigation drawer
    const menuBtn = user.role === "student" ? null : el("button", { class: "btn btn-link btn-icon app-menu-btn d-lg-none", type: "button",
      "data-bs-toggle": "offcanvas", "data-bs-target": "#app-sidebar", "aria-controls": "app-sidebar", "aria-label": "Open menu" },
      icon("menu", { cls: "icon-lg" }));
    return el("header", { class: "app-header" }, logoLink(user.home),
      el("div", { class: "app-header-actions" },
        user.is_sample ? el("span", { class: "badge badge-sample d-none d-sm-inline", title: "This is a sample account from the seed script" }, "Sample account") : null,
        userMenu, menuBtn));
  }

  function buildLayout(user, health) {
    const main = document.querySelector("main");
    const content = el("div", { class: "app-content" });
    const layout = el("div", { class: "app-layout" }, buildSidebar(user), el("div", { class: "app-main" }, content));
    document.body.prepend(el("a", { class: "skip-link", href: "#main" }, "Skip to main content"), buildHeader(user), layout);
    if (main) { main.id = "main"; main.tabIndex = -1; content.append(main); }
    // Sample-data banner (rule: sample records must be visibly marked). The status is fetched together with the
    // sign-in check, so the notice is in place before page content renders and nothing shifts when it appears.
    if (main && health && health.database && health.database.sample_data_present) {
      const note = el("div", { class: "sample-banner", role: "note" }, icon("info"),
        el("div", {}, el("strong", {}, "Sample data is loaded. "), "Records marked SAMPLE DATA are fictional and exist only for demonstration."));
      const anchor = main.querySelector("h1 + p") || main.querySelector("h1");
      if (anchor) anchor.after(note); else main.prepend(note);
    }
  }

  // ---------------------------------------------------------------- change password
  function buildPasswordModal() {
    const modal = el("div", { class: "modal fade", id: "password-modal", tabindex: "-1", role: "dialog", "aria-modal": "true", "aria-labelledby": "pw-title" });
    modal.innerHTML = `
      <div class="modal-dialog modal-dialog-centered">
        <form class="modal-content" id="password-form" novalidate>
          <div class="modal-header">
            <h2 class="modal-title" id="pw-title">Change password</h2>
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
    const health = fetch("/api/health", { headers: { Accept: "application/json" } }).then((r) => r.json()).catch(() => null);
    try {
      info = await DLE.me();
    } catch (err) {
      document.body.prepend(el("div", { class: "alert alert-danger m-3" }, "Cannot reach the server."));
      throw err;
    }
    if (!info.authenticated) { window.location.replace("/login.html"); return new Promise(() => {}); }
    if (info.user.role !== role) { window.location.replace(info.user.home); return new Promise(() => {}); }
    buildLayout(info.user, await health);
    const modalNode = buildPasswordModal();
    document.body.append(modalNode);
    modalNode.querySelectorAll("input[type=password]").forEach((i) => DLE.passwordToggle(i));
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
