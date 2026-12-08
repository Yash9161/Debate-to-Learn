(function () {
  const form = document.getElementById("login-form");
  const errorBox = document.getElementById("login-error");
  const submit = document.getElementById("login-submit");

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("d-none");
  }

  // Already signed in: go straight to the role's home page.
  DLE.me().then((info) => {
    if (info.authenticated) window.location.replace(info.user.home);
  }).catch(() => showError("Cannot reach the server. Is it running?"));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.classList.add("d-none");
    const username = form.username.value.trim();
    const password = form.password.value;
    if (!username || !password) {
      showError("Enter your username and password.");
      return;
    }
    submit.disabled = true;
    submit.textContent = "Signing in…";
    const res = await DLE.api("/api/auth/login", { method: "POST", body: { username, password } });
    if (res.ok) {
      window.location.replace(res.data.user.home);
      return;
    }
    showError((res.data && res.data.error) || "Sign-in failed.");
    form.password.value = "";
    submit.disabled = false;
    submit.textContent = "Sign in";
  });
})();
