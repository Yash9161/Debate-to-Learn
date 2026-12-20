DLE.initShell("admin").then((me) => {
  const { el } = DLE;
  const page = document.getElementById("page");

  function setPassword(row, reload) {
    const m = DLE.modal("Set password for " + row.username);
    const msg = el("div");
    const input = el("input", { class: "form-control", type: "password", maxlength: 128, autocomplete: "new-password", id: "admin-set-pw" });
    m.body.append(msg,
      el("p", { class: "small text-secondary" }, "Leave empty to generate a temporary password. The user must change it at next sign-in, and their current sessions end."),
      el("label", { class: "form-label", for: "admin-set-pw" }, "New password"), input);
    DLE.passwordToggle(input);
    const go = el("button", { class: "btn btn-primary", type: "button" }, "Set password");
    m.footer.append(el("button", { class: "btn btn-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), go);
    go.addEventListener("click", async () => {
      const body = input.value ? { password: input.value } : { generate: true };
      const res = await DLE.api(`/api/admin/users/${row.id}/password`, { method: "POST", body });
      if (!res.ok) { DLE.setAlert(msg, "danger", res.data.error || "Could not set the password."); return; }
      m.hide();
      if (res.data.temporary_password) {
        DLE.showSecrets([{ username: row.username, temporary_password: res.data.temporary_password }], "Password generated.");
      }
      reload();
    });
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    m.show();
  }

  async function toggleActive(row, reload) {
    const verb = row.is_active ? "Deactivate" : "Reactivate";
    if (!(await DLE.confirmDialog({ title: `${verb} ${row.username}?`, danger: row.is_active, confirmLabel: verb, message: row.is_active ? "The user is signed out everywhere and can no longer sign in. Their records are kept." : "The user can sign in again with their current password." }))) return;
    const res = await DLE.api(`/api/admin/users/${row.id}`, { method: "PATCH", body: { is_active: !row.is_active } });
    if (!res.ok) { window.alert(res.data.error || "Update failed."); return; }
    reload();
  }

  DLE.crud({
    mount: page,
    title: "All users",
    singular: "admin",
    listUrl: "/api/admin/users",
    createUrl: "/api/admin/users",
    itemUrl: (r) => `/api/admin/users/${r.id}`,
    plural: "users",
    bulkActions: [
      { label: "Deactivate selected", url: "/api/admin/users/bulk-status", body: { is_active: false }, danger: true, confirmLabel: "Deactivate",
        title: (rows) => `Deactivate ${DLE.plural(rows.length, "account")}?`,
        message: () => "The selected users are signed out everywhere and can no longer sign in. Their records are kept. Your own account and the last active admin cannot be deactivated.",
        done: (d) => `Deactivated ${DLE.plural(d.changed, "account")}.` },
      { label: "Reactivate selected", url: "/api/admin/users/bulk-status", body: { is_active: true }, confirmLabel: "Reactivate",
        title: (rows) => `Reactivate ${DLE.plural(rows.length, "account")}?`,
        message: () => "The selected users can sign in again with their current passwords.",
        done: (d) => `Reactivated ${DLE.plural(d.changed, "account")}.` },
    ],
    columns: [
      { key: "username", label: "Username" },
      { key: "full_name", label: "Name" },
      { key: "role", label: "Role" },
      { label: "Status", render: (r) => el("span", { class: `badge ${r.is_active ? "text-bg-success" : "text-bg-secondary"}` }, r.is_active ? "active" : "inactive") },
      { label: "Password", render: (r) => !r.has_password ? "not set" : r.must_change_password ? "must change" : "set" },
      { label: "Last sign-in", render: (r) => (r.last_login_at ? DLE.timeEl(r.last_login_at) : "—") },
    ],
    fields: [
      { name: "username", label: "Username", required: true, createOnly: true, maxlength: 64 },
      { name: "full_name", label: "Full name", required: true, maxlength: 200 },
      { name: "email", label: "Email", type: "email", maxlength: 200 },
      { name: "generate_password", label: "Generate a temporary password", type: "checkbox", createOnly: true, default: true,
        help: "Or untick and type one below. The new admin must change it at first sign-in." },
      { name: "password", label: "Password", type: "password", createOnly: true, maxlength: 128 },
    ],
    transform: (data, editing) => {
      if (editing) return {};
      if (!data.password) delete data.password; else data.generate_password = false;
      return data;
    },
    onCreated: (data) => {
      if (data.temporary_password) DLE.showSecrets([{ username: data.username, temporary_password: data.temporary_password }], "Admin account created.");
    },
    actions: [
      { label: "Set password", visible: (r) => r.id !== me.id, onClick: setPassword },
      { label: "Activate / deactivate", visible: (r) => r.id !== me.id, onClick: toggleActive },
    ],
  });
});
