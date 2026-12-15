-- 028_notifications: a Notifications tab for every role (asked for by Yash on 2026-12-15).
--
-- One table holds three kinds of conversation start plus their replies:
--   message  a note from one person to another (anyone can message anyone);
--   ticket   a change request with a status (open / resolved). Students raise tickets to faculty only;
--            faculty raise tickets to administrators (or other faculty). Enforced in notification_service.py;
--   notice   sent by the app itself (sender_id NULL), e.g. "you qualify for a Minor Degree".
--   reply    an answer inside a conversation (parent_id = the conversation's first message).
-- Nothing existing is changed or deleted.

CREATE TABLE messages (
    id            INTEGER PRIMARY KEY,
    sender_id     INTEGER REFERENCES users (id) ON DELETE SET NULL,      -- NULL: the app, or a deleted account
    recipient_id  INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    kind          TEXT    NOT NULL CHECK (kind IN ('message', 'ticket', 'notice', 'reply')),
    parent_id     INTEGER REFERENCES messages (id) ON DELETE CASCADE,
    subject       TEXT    NOT NULL CHECK (length(trim(subject)) > 0 AND length(subject) <= 200),
    body          TEXT    NOT NULL CHECK (length(trim(body)) > 0 AND length(body) <= 4000),
    link          TEXT    CHECK (link IS NULL OR (substr(link, 1, 1) = '/' AND length(link) <= 300)),
    ticket_status TEXT    CHECK (ticket_status IN ('open', 'resolved')),
    resolved_by   INTEGER REFERENCES users (id) ON DELETE SET NULL,
    resolved_at   TEXT,
    dedupe_key    TEXT    UNIQUE,                                         -- app notices: at most one per key
    read_at       TEXT,
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK ((kind = 'reply') = (parent_id IS NOT NULL)),
    CHECK ((kind = 'ticket') = (ticket_status IS NOT NULL)),
    CHECK (kind <> 'notice' OR sender_id IS NULL)
);

CREATE INDEX idx_messages_recipient ON messages (recipient_id, read_at);
CREATE INDEX idx_messages_sender ON messages (sender_id);
CREATE INDEX idx_messages_parent ON messages (parent_id);
