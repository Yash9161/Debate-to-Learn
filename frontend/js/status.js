// Landing page status from /api/health. Shows only what a visitor needs: running or not, whether sample data
// is loaded, and (only when something is wrong) what to do. Internals stay out of the public page.
(function () {
  const summary = document.getElementById("status-summary");
  const details = document.getElementById("status-details");
  const action = document.getElementById("primary-action");

  function line(text, cls = "") {
    const p = document.createElement("p");
    p.className = "mb-1 " + cls;
    p.textContent = text;
    details.append(p);
  }

  DLE.me().then((info) => {
    if (info.authenticated) {
      action.textContent = "Go to my overview";
      action.href = info.user.home;
    }
  }).catch(() => { /* the status block reports connectivity */ });

  fetch("/api/health", { headers: { Accept: "application/json" } })
    .then((res) => res.json().then((body) => ({ ok: res.ok, body })))
    .then(({ ok, body }) => {
      const db = body.database || {};
      summary.textContent = ok ? "Running." : "Not ready: " + (db.message || body.status);
      summary.className = ok ? "text-success fw-semibold mb-0" : "text-danger fw-semibold mb-0";
      if (ok && db.sample_data_present) line("Sample data is loaded; records marked SAMPLE DATA are fictional.", "text-secondary");
      if (!ok && (db.pending_migrations || []).length) line("Pending database updates: " + db.pending_migrations.join(", ") + ".");
      if (body.secret_key_configured === false) line("SECRET_KEY is not set in .env; sign-ins end when the app restarts.", "text-warning");
      details.hidden = !details.childElementCount;
    })
    .catch((err) => {
      summary.textContent = "Could not reach the server: " + err.message;
      summary.className = "text-danger fw-semibold mb-0";
    });
})();
