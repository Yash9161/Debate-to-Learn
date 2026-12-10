// Landing page: system status from /api/health and the real catalogue figures from /api/public/catalogue.
// Every number comes from the API; with no data the panel says so. Internals stay out of the public page.
(function () {
  const $ = (id) => document.getElementById(id);
  const summary = $("status-summary");
  const details = $("status-details");
  const body = $("catalogue-body");
  const action = $("primary-action");
  const numbers = new Intl.NumberFormat("en-IN");

  function make(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function icon(name, cls) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "icon " + (cls || ""));
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "/assets/vendor/lucide-1.89.0/icons.svg#" + name);
    svg.append(use);
    return svg;
  }
  function day(iso) {
    if (!iso) return null;
    const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso + "T00:00:00" : iso);
    return Number.isNaN(d.getTime()) ? null : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  }
  function line(text, cls = "") {
    details.append(make("p", "mb-1 " + cls, text));
  }

  // ---------------------------------------------------------------- sign-in button follows the session
  DLE.me().then((info) => {
    if (info.authenticated) {
      action.textContent = "Go to my overview";
      action.href = info.user.home;
    }
  }).catch(() => { /* the status pill reports connectivity */ });

  // ---------------------------------------------------------------- system status
  fetch("/api/health", { headers: { Accept: "application/json" } })
    .then((res) => res.json().then((b) => ({ ok: res.ok, b })))
    .then(({ ok, b }) => {
      const db = b.database || {};
      summary.textContent = ok ? "System running" : "Not ready";
      summary.className = "status-pill " + (ok ? "is-ok" : "is-bad");
      if (!ok) line(db.message || "The server reports that it is not ready.");
      if (!ok && (db.pending_migrations || []).length) line("Pending database updates: " + db.pending_migrations.join(", ") + ".");
      if (b.secret_key_configured === false) line("SECRET_KEY is not set in .env; sign-ins end when the app restarts.", "text-warning");
      details.hidden = !details.childElementCount;
    })
    .catch((err) => {
      summary.textContent = "Server not reachable";
      summary.className = "status-pill is-bad";
      line("Could not reach the server: " + err.message);
      details.hidden = false;
    });

  // ---------------------------------------------------------------- catalogue figures
  function figure(label, value) {
    const f = make("div", "figure");
    f.append(make("div", "figure-value", numbers.format(value)), make("div", "figure-label", label));
    return f;
  }

  function render(d) {
    if (!d.courses) {
      const e = make("div", "empty-state");
      e.append(icon("inbox"), make("div", "empty-state-title", "No courses have been collected yet"),
        make("p", "", "An administrator collects them from NPTEL and MIT OpenCourseWare, or imports a file. Until then there is nothing to recommend."));
      body.replaceChildren(e);
      return;
    }
    const grid = make("div", "figure-grid");
    grid.append(figure("Courses", d.courses), figure("Weekly lessons", d.modules), figure("Checked by a person", d.verified));
    const src = make("ul", "source-list");
    for (const s of d.sources) {
      const li = make("li");
      li.append(make("span", "", s.provider), make("span", "source-count", numbers.format(s.courses) + (s.courses === 1 ? " course" : " courses")));
      src.append(li);
    }
    const when = day(d.last_collected_at);
    body.replaceChildren(grid, src,
      make("p", "catalogue-note", (when ? "Last collected " + when + ". " : "") +
        "Collected automatically from official sites. Every record keeps its source link and stays unverified until a person checks it."));
  }

  function failed(message) {
    const box = make("div", "error-state");
    const retry = make("button", "btn btn-sm btn-outline-secondary ms-auto", "Try again");
    retry.type = "button";
    retry.addEventListener("click", load);
    box.setAttribute("role", "alert");
    box.append(icon("triangle-alert"), make("div", "flex-grow-1", message), retry);
    body.replaceChildren(box);
  }

  function load() {
    body.replaceChildren(make("div", "skeleton skeleton-block"));
    fetch("/api/public/catalogue", { headers: { Accept: "application/json" } })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("HTTP " + res.status))))
      .then(render)
      .catch((err) => failed("The catalogue figures could not be loaded (" + err.message + ")."));
  }
  load();
})();
