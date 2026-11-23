CREATE TABLE IF NOT EXISTS pilot_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  company TEXT NOT NULL DEFAULT '',
  message TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL DEFAULT 'en',
  ip_hash TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_pilot_ip_time ON pilot_requests (ip_hash, created_at);
CREATE INDEX IF NOT EXISTS idx_pilot_time ON pilot_requests (created_at);
CREATE INDEX IF NOT EXISTS idx_pilot_email_time ON pilot_requests (email, created_at);
