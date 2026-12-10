// Sign-in form: inline field errors, one summary for server errors, busy button.
(function () {
  const form = document.getElementById("login-form");
  const errorBox = document.getElementById("login-error");
  const submit = document.getElementById("login-submit");
  DLE.passwordToggle(form.password);

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("d-none");
  }
  function fieldError(input, msg) {
    const err = document.getElementById(input.id + "-err");
    input.classList.toggle("is-invalid", !!msg);
    if (msg) input.setAttribute("aria-invalid", "true"); else input.removeAttribute("aria-invalid");
    err.textContent = msg || "";
  }

  // Already signed in: go straight to the role's home page.
  DLE.me().then((info) => {
    if (info.demo_notice) document.getElementById("demo-notice").textContent = info.demo_notice;
    if (info.authenticated) window.location.replace(info.user.home);
  }).catch(() => showError("Cannot reach the server. Is it running?"));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.classList.add("d-none");
    const username = form.username.value.trim();
    const password = form.password.value;
    fieldError(form.username, username ? null : "Enter your username.");
    fieldError(form.password, password ? null : "Enter your password.");
    if (!username) { form.username.focus(); return; }
    if (!password) { form.password.focus(); return; }
    submit.disabled = true;
    submit.classList.add("is-busy");
    submit.textContent = "Signing in…";
    const res = await DLE.api("/api/auth/login", { method: "POST", body: { username, password } });
    if (res.ok) {
      window.location.replace(res.data.user.home);
      return;
    }
    showError((res.data && res.data.error) || "Sign-in failed.");
    form.password.value = "";
    form.password.focus();
    submit.disabled = false;
    submit.classList.remove("is-busy");
    submit.textContent = "Sign in";
  });
})();
