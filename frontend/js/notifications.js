// Notifications for every role: messages, tickets (change requests) and notices from the app.
// DLE.renderNotifications(container, role) draws the list, the "New message" dialog and each conversation.
// Who may raise a ticket to whom is enforced by the server; the page only hides choices the server would refuse.
(function () {
  const { el, icon } = DLE;
  const ROLE = { admin: "Administrator", faculty: "Faculty", student: "Student", app: "App" };
  const KIND = { message: ["Message", "text-bg-secondary", "inbox"], ticket: ["Ticket", "text-bg-warning", "ticket"],
    notice: ["Notice", "text-bg-info", "bell"] };
  const TICKET = { open: ["Open", "text-bg-warning"], resolved: ["Resolved", "text-bg-success"] };
  const HELP = {
    student: "Message anyone. Raise a ticket when you need something changed: tickets go to your faculty (students cannot raise tickets to an administrator).",
    faculty: "Message anyone. Raise a ticket when you need something changed by an administrator. Tickets from your students appear here too.",
    admin: "Message anyone. Tickets are change requests from faculty: reply, then mark them resolved.",
  };

  const badge = (cls, text) => el("span", { class: `badge ${cls}` }, text);

  DLE.renderNotifications = function (box, role) {
    const filter = el("select", { class: "form-select form-select-sm", "aria-label": "Show" },
      [["", "Everything"], ["ticket", "Tickets"], ["message", "Messages"], ["notice", "Notices from the app"]].map(([v, l]) => el("option", { value: v }, l)));
    const compose = el("button", { class: "btn btn-primary", type: "button" }, icon("send"), "New message or ticket");
    const readAll = el("button", { class: "btn btn-outline-secondary", type: "button" }, icon("check-check"), "Mark all as read");
    const list = el("div", { "aria-live": "polite" });
    box.replaceChildren(
      el("p", { class: "small text-secondary" }, HELP[role]),
      el("div", { class: "d-flex flex-wrap gap-2 align-items-center mb-3" }, compose, readAll, el("div", { class: "ms-auto" }, filter)),
      list);
    filter.addEventListener("change", load);
    compose.addEventListener("click", () => openCompose(role, load));
    readAll.addEventListener("click", async () => {
      const r = await DLE.busy(readAll, () => DLE.api("/api/notifications/read-all", { method: "POST" }));
      if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
      DLE.refreshBell(); load();
    });

    async function load() {
      list.replaceChildren(DLE.skeleton(4));
      const r = await DLE.api("/api/notifications" + (filter.value ? `?kind=${filter.value}` : ""));
      if (!r.ok) { list.replaceChildren(DLE.errorState(r.data.error, load)); return; }
      DLE.setBell(r.data.unread);
      if (!r.data.items.length) {
        list.replaceChildren(DLE.emptyState(filter.value ? "Nothing of this type" : "No notifications yet",
          "Messages, tickets and notices from the app will appear here.", null, "bell"));
        return;
      }
      list.replaceChildren(el("ul", { class: "list-group" }, r.data.items.map((m) => {
        const [kl, kc, ki] = KIND[m.kind];
        const other = m.direction === "sent" ? `To ${m.recipient_name} (${ROLE[m.recipient_role]})`
          : `From ${m.sender_name}${m.sender_role ? ` (${ROLE[m.sender_role]})` : ""}`;
        const btn = el("button", { type: "button", class: "list-group-item list-group-item-action d-flex gap-3 align-items-start" + (m.unread ? " fw-semibold" : "") },
          icon(ki, { cls: "mt-1 flex-shrink-0" }),
          el("span", { class: "flex-grow-1 text-start" },
            el("span", { class: "d-flex flex-wrap gap-2 align-items-center" }, el("span", {}, m.subject),
              badge(kc, kl), m.kind === "ticket" ? badge(TICKET[m.ticket_status][1], TICKET[m.ticket_status][0]) : null,
              m.unread ? badge("text-bg-primary", `${m.unread} new`) : null),
            el("span", { class: "d-block small text-secondary fw-normal" }, other, " · ", DLE.when(m.last_at),
              m.replies ? ` · ${DLE.plural(m.replies, "reply", "replies")}` : "")));
        btn.addEventListener("click", () => openConversation(m.id, load));
        return btn;
      })));
    }
    load();
  };

  // ---------------------------------------------------------------- one conversation
  async function openConversation(id, onChange) {
    const m = DLE.modal("Conversation", { size: "modal-lg" });
    m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
    const body = el("div", {}, DLE.skeleton(3));
    m.body.append(body);
    let changed = false;
    m.node.addEventListener("hidden.bs.modal", () => { m.node.remove(); if (changed) onChange(); });
    m.show();

    async function load() {
      const r = await DLE.api(`/api/notifications/${id}`);
      if (!r.ok) { body.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
      draw(r.data);
      if (r.data.messages.some((x) => !x.read_at && !x.mine)) {
        const x = await DLE.api(`/api/notifications/${id}/read`, { method: "POST" });
        if (x.ok && x.data.marked) { changed = true; DLE.setBell(x.data.unread); }
      }
    }

    function draw(d) {
      const root = d.item;
      m.node.querySelector(".modal-title").textContent = root.subject;
      const status = root.kind === "ticket"
        ? el("p", { class: "mb-2" }, "Ticket status: ", badge(TICKET[root.ticket_status][1], TICKET[root.ticket_status][0]),
          root.resolved_at ? el("span", { class: "small text-secondary" }, " · ", DLE.when(root.resolved_at)) : null) : null;
      const thread = el("ol", { class: "list-unstyled mb-3" }, d.messages.map((x) =>
        el("li", { class: "border rounded p-2 mb-2" },
          el("div", { class: "small text-secondary mb-1" }, el("strong", {}, x.sender_name),
            x.sender_role ? ` (${ROLE[x.sender_role]})` : "", ` to ${x.recipient_name} · `, DLE.when(x.created_at)),
          el("div", { class: "text-break text-prewrap" }, x.body),
          x.link ? el("a", { class: "small d-inline-flex align-items-center gap-1 mt-1", href: x.link }, "Open", icon("chevron-right")) : null)));
      const parts = [status, thread];
      if (d.can_set_status) {
        const next = root.ticket_status === "open" ? "resolved" : "open";
        const b = el("button", { class: `btn btn-sm ${next === "resolved" ? "btn-success" : "btn-outline-secondary"} mb-3`, type: "button" },
          icon(next === "resolved" ? "circle-check" : "rotate-cw"), next === "resolved" ? "Mark as resolved" : "Open again");
        b.addEventListener("click", async () => {
          const r = await DLE.busy(b, () => DLE.api(`/api/notifications/${id}/status`, { method: "POST", body: { status: next } }));
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          changed = true; DLE.toast(next === "resolved" ? "Ticket resolved. The sender is told." : "Ticket opened again."); draw(r.data);
        });
        parts.push(b);
      }
      if (d.can_reply) {
        const text = el("textarea", { class: "form-control", name: "body", rows: 3, maxlength: 4000, required: true });
        const err = el("div", { "aria-live": "assertive" });
        const send = el("button", { class: "btn btn-primary", type: "submit" }, icon("send"), "Send reply");
        const form = el("form", { novalidate: true }, DLE.field({ label: "Reply", input: text }), err, send);
        form.addEventListener("submit", async (e) => {
          e.preventDefault(); DLE.setAlert(err, null);
          if (!DLE.validateForm(form)) return;
          const r = await DLE.busy(send, () => DLE.api(`/api/notifications/${id}/reply`, { method: "POST", body: { body: text.value } }));
          if (!r.ok) { DLE.showApiError(form, r, err); return; }
          changed = true; DLE.toast("Reply sent."); draw(r.data);
        });
        parts.push(form);
      } else if (root.kind === "notice") {
        parts.push(el("p", { class: "small text-secondary mb-0" }, "This notice was sent by the app, so it cannot be answered."));
      }
      body.replaceChildren(...parts.filter(Boolean));
    }
    load();
  }

  // ---------------------------------------------------------------- new message or ticket
  function openCompose(role, onSent) {
    const m = DLE.modal("New message or ticket", { size: "modal-lg" });
    const err = el("div", { "aria-live": "assertive" });
    const search = el("input", { class: "form-control", type: "search", name: "recipient", autocomplete: "off", maxlength: 100,
      placeholder: role === "student" ? "Name or staff code" : "Name, USN or staff code", required: true });
    const results = el("div", { class: "list-group mt-1", role: "listbox", "aria-label": "People found" });
    const chosenBox = el("div", { class: "mt-1 small", "aria-live": "polite" });
    let chosen = null;
    const kindMsg = el("input", { class: "form-check-input", type: "radio", name: "kind", value: "message", id: DLE.nextId("k"), checked: true });
    const kindTicket = el("input", { class: "form-check-input", type: "radio", name: "kind", value: "ticket", id: DLE.nextId("k"), disabled: true });
    const ticketHint = el("div", { class: "form-text" }, role === "admin" ? "Administrators send messages; tickets come to you from faculty."
      : role === "student" ? "Choose a faculty member to raise a ticket. Students cannot raise tickets to an administrator."
        : "Choose an administrator (or faculty member) to raise a ticket.");
    const kinds = el("fieldset", { class: "mb-3" }, el("legend", { class: "form-label fs-6 mb-1" }, "Type"),
      el("div", { class: "form-check form-check-inline" }, kindMsg, el("label", { class: "form-check-label", for: kindMsg.id }, "Message")),
      el("div", { class: "form-check form-check-inline" }, kindTicket, el("label", { class: "form-check-label", for: kindTicket.id }, "Ticket (change request)")),
      ticketHint);
    const subject = el("input", { class: "form-control", name: "subject", maxlength: 200, required: true });
    const text = el("textarea", { class: "form-control", name: "body", rows: 5, maxlength: 4000, required: true });
    const form = el("form", { novalidate: true, id: DLE.nextId("compose") },
      DLE.field({ label: "To", input: search, hint: "Type at least 2 letters, then choose a person." }), results, chosenBox,
      kinds, DLE.field({ label: "Subject", input: subject }), DLE.field({ label: "Message", input: text }), err);
    const send = el("button", { class: "btn btn-primary", type: "submit", form: form.id }, icon("send"), "Send");
    m.body.append(form);
    m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), send);
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());

    function choose(p) {
      chosen = p;
      results.replaceChildren();
      search.value = p.full_name;
      chosenBox.replaceChildren(icon("circle-check"), ` ${p.full_name} · ${ROLE[p.role]}${p.detail ? " · " + p.detail : ""}`);
      kindTicket.disabled = !p.can_ticket;
      if (!p.can_ticket) kindMsg.checked = true;
    }
    let timer = null, seq = 0;
    search.addEventListener("input", () => {
      chosen = null; chosenBox.replaceChildren(); kindTicket.disabled = true; kindMsg.checked = true;
      clearTimeout(timer);
      const q = search.value.trim();
      if (q.length < 2) { results.replaceChildren(); return; }
      timer = setTimeout(async () => {
        const mine = ++seq;
        const r = await DLE.api(`/api/notifications/recipients?q=${encodeURIComponent(q)}`);
        if (mine !== seq) return;
        if (!r.ok) { results.replaceChildren(DLE.alertBox("danger", r.data.error)); return; }
        results.replaceChildren(...(r.data.items.length ? r.data.items.map((p) => {
          const b = el("button", { type: "button", class: "list-group-item list-group-item-action", role: "option" },
            el("strong", {}, p.full_name), ` · ${ROLE[p.role]}${p.detail ? " · " + p.detail : ""}`,
            p.can_ticket ? el("span", { class: "badge text-bg-warning ms-2" }, "can take tickets") : null);
          b.addEventListener("click", () => choose(p));
          return b;
        }) : [el("div", { class: "list-group-item text-secondary" }, "No one found.")]));
      }, 250);
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); DLE.setAlert(err, null);
      if (!chosen) { DLE.setAlert(err, "danger", "Choose who the message is for from the list."); return; }
      if (!DLE.validateForm(form)) return;
      const kind = kindTicket.checked ? "ticket" : "message";
      const r = await DLE.busy(send, () => DLE.api("/api/notifications", { method: "POST",
        body: { recipient_id: chosen.id, kind, subject: subject.value, body: text.value } }));
      if (!r.ok) { DLE.showApiError(form, r, err); return; }
      m.hide(); DLE.toast(kind === "ticket" ? `Ticket sent to ${chosen.full_name}.` : `Message sent to ${chosen.full_name}.`); onSent();
    });
    m.show();
    setTimeout(() => search.focus(), 300);
  }
})();

// The admin and faculty Notifications pages draw themselves; the student page uses its Notifications section.
if (document.body.hasAttribute("data-notifications")) {
  const role = document.body.dataset.role;
  DLE.initShell(role).then(() => DLE.renderNotifications(document.getElementById("page"), role));
}
