-- 003_auth: session invalidation and IP-level login throttling.
--
-- session_nonce: random value copied into each signed session cookie. Rotating it
-- (on logout, password change or deactivation) invalidates every existing session
-- for that user, because Flask sessions are client-side cookies.

ALTER TABLE users ADD COLUMN session_nonce TEXT;

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('auth.ip_max_failures', '20', 'int',
  'Failed logins allowed from one IP address (any usernames) within the login window before blocking.');
