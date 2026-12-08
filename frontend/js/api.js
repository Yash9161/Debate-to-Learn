// Shared API client. Sends the CSRF token on state-changing requests.
// Exposes window.DLE.api and window.DLE.me.
(function () {
  let csrfToken = null;

  async function request(path, { method = "GET", body } = {}) {
    const headers = { Accept: "application/json" };
    const opts = { method, headers, credentials: "same-origin" };
    if (method !== "GET" && method !== "HEAD") {
      if (!csrfToken) await me();
      headers["X-CSRF-Token"] = csrfToken;
    }
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (err) {
      return { ok: false, status: 0, data: { error: "Cannot reach the server. Is it running?" } };
    }
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = { error: "Unexpected response from the server (HTTP " + res.status + ")." };
    }
    if (data && data.csrf_token) csrfToken = data.csrf_token;
    return { ok: res.ok, status: res.status, data };
  }

  async function me() {
    const res = await fetch("/api/auth/me", { headers: { Accept: "application/json" }, credentials: "same-origin" });
    const data = await res.json();
    csrfToken = data.csrf_token;
    return data;
  }

  window.DLE = Object.assign(window.DLE || {}, { api: request, me });
})();
