// Page shell for signed-in pages: navbar, sign-out, change-password dialog.
// Usage: DLE.initShell("student").then((user) => { ...page code... })
(function () {
  const ROLE_LABEL = { student: "Student", faculty: "Faculty", admin: "Admin" };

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
    const right = el("div", { class: "d-flex align-items-center gap-2 ms-auto" });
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

  function wirePasswordModal(modalNode) {
    const modal = new bootstrap.Modal(modalNode);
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
        show("Password changed.", "success");
      } else {
        show((res.data && res.data.error) || "Could not change password.", "danger");
      }
    });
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
    wirePasswordModal(modalNode);
    document.getElementById("btn-logout").addEventListener("click", logout);
    document.querySelectorAll("[data-user-name]").forEach((n) => { n.textContent = info.user.full_name; });
    return info.user;
  }

  window.DLE = Object.assign(window.DLE || {}, { initShell });
})();
