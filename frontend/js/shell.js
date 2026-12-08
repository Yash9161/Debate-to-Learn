// Page shell for signed-in pages: navbar, sign-out, change-password dialog.
// Usage: DLE.initShell("student").then((user) => { ...page code... })
(function () {
  const ROLE_LABEL = { student: "Student", faculty: "Faculty", admin: "Admin" };
  const NAV = {
    admin: [["Activity", "/admin/index.html"], ["Users", "/admin/users.html"], ["Institution", "/admin/institution.html"],
            ["Courses", "/admin/courses.html"], ["Faculty", "/admin/faculty.html"], ["Students", "/admin/students.html"],
            ["Import", "/admin/import.html"]],
    faculty: [["My profile", "/faculty/index.html"]],
    student: [["My records", "/student/index.html"]],
  };

  function el(tag, attrs = {}, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function buildNavbar(user) {
    const nav = el("nav", { class: "navbar navbar-expand bg-dark", "data-bs-theme": "dark" });
    const wrap = el("div", { class: "container" });
    wrap.append(el("a", { class: "navbar-brand", href: user.home }, "DeepLearnEdu"));
    const links = el("ul", { class: "navbar-nav me-auto flex-wrap" });
    for (const [label, href] of NAV[user.role] || []) {
      const a = el("a", { class: "nav-link", href }, label);
      if (window.location.pathname === href) { a.classList.add("active"); a.setAttribute("aria-current", "page"); }
      const li = el("li", { class: "nav-item" });
      li.append(a);
      links.append(li);
    }
    wrap.append(links);
    const right = el("div", { class: "d-flex align-items-center gap-2 ms-auto flex-wrap" });
    if (user.is_sample) right.append(el("span", { class: "badge text-bg-warning" }, "SAMPLE DATA"));
    right.append(el("span", { class: "navbar-text me-2" }, user.full_name + " · " + ROLE_LABEL[user.role]));
    const pwBtn = el("button", { class: "btn btn-outline-light btn-sm", type: "button", id: "btn-change-password" },
      "Change password");
    const outBtn = el("button", { class: "btn btn-light btn-sm", type: "button", id: "btn-logout" }, "Sign out");
    right.append(pwBtn, outBtn);
    wrap.append(right);
    nav.append(wrap);
    return nav;
  }

  function buildPasswordModal() {
    const modal = el("div", { class: "modal fade", id: "password-modal", tabindex: "-1", "aria-labelledby": "pw-title" });
    modal.innerHTML = `
      <div class="modal-dialog">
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
              <div class="form-text">8–128 characters, must not contain your username. Other signed-in sessions will be signed out.</div>
            </div>
            <div class="mb-3">
              <label class="form-label" for="pw-repeat">Repeat new password</label>
              <input class="form-control" type="password" id="pw-repeat" autocomplete="new-password" maxlength="128" required>
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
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
    const show = (text, kind) => {
      msg.textContent = text;
      msg.className = "alert alert-" + kind;
    };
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
      const res = await DLE.api("/api/auth/change-password", {
        method: "POST", body: { current_password: current, new_password: next },
      });
      if (res.ok) {
        form.reset();
        if (forced) { window.location.reload(); return; }
        show("Password changed.", "success");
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
    if (!info.authenticated) {
      window.location.replace("/login.html");
      return new Promise(() => {});
    }
    if (info.user.role !== role) {
      window.location.replace(info.user.home);
      return new Promise(() => {});
    }
    document.body.prepend(buildNavbar(info.user));
    const modalNode = buildPasswordModal();
    document.body.append(modalNode);
    const forced = !!info.user.must_change_password;
    wirePasswordModal(modalNode, forced);
    document.getElementById("btn-logout").addEventListener("click", logout);
    document.querySelectorAll("[data-user-name]").forEach((n) => { n.textContent = info.user.full_name; });
    if (forced) return new Promise(() => {}); // page content loads after the password is changed
    return info.user;
  }

  window.DLE = Object.assign(window.DLE || {}, { initShell });
})();
