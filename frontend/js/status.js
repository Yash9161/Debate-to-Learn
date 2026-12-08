// Renders /api/health on the landing page. All values come from the API.
(function () {
  const summary = document.getElementById("status-summary");
  const details = document.getElementById("status-details");

  function addRow(label, value) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    details.append(dt, dd);
  }

  fetch("/api/health", { headers: { Accept: "application/json" } })
    .then((res) => res.json().then((body) => ({ ok: res.ok, body })))
    .then(({ ok, body }) => {
      const db = body.database || {};
      summary.textContent = ok ? "Running. Database ready." : "Not ready: " + (db.message || body.status);
      summary.className = ok ? "ok" : "error";
      addRow("Schema version", db.schema_version || "none");
      addRow("Pending migrations", (db.pending_migrations || []).join(", ") || "none");
      if ("foreign_keys" in db) addRow("Foreign keys", db.foreign_keys ? "on" : "OFF");
      if ("journal_mode" in db) addRow("Journal mode", db.journal_mode);
      if ("sample_data_present" in db) {
        addRow("Sample data", db.sample_data_present ? "present (SAMPLE DATA)" : "none");
      }
      addRow("SECRET_KEY in .env", body.secret_key_configured ? "yes" : "no (temporary key in use)");
      details.hidden = false;
    })
    .catch((err) => {
      summary.textContent = "Could not reach the server: " + err.message;
      summary.className = "error";
    });
})();
