CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, telegram_chat_id INTEGER UNIQUE, email TEXT,
  timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata', cf_handle TEXT, lc_username TEXT,
  paused INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  text TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  goal_id INTEGER REFERENCES goals, title TEXT NOT NULL,
  type TEXT NOT NULL CHECK(type IN ('leetcode','codeforces','manual')),
  schedule TEXT NOT NULL, due_time TEXT NOT NULL,
  priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3),
  target_count INTEGER NOT NULL DEFAULT 1 CHECK(target_count > 0),
  created_at TEXT NOT NULL, synced_through TEXT, archived_at TEXT);
CREATE TABLE IF NOT EXISTS task_runs(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  task_id INTEGER NOT NULL REFERENCES tasks, date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK(status IN ('pending','done','skipped','missed','unverified')),
  source TEXT, resolved_at TEXT, UNIQUE(task_id, date));
CREATE TABLE IF NOT EXISTS submissions(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  platform TEXT NOT NULL, external_id TEXT NOT NULL, problem_key TEXT, verdict TEXT,
  tags TEXT, rating INTEGER, submitted_at TEXT NOT NULL,
  UNIQUE(user_id, platform, external_id));
CREATE TABLE IF NOT EXISTS proposals(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, kind TEXT NOT NULL,
  payload_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, decided_at TEXT);
CREATE TABLE IF NOT EXISTS outbox(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, channel TEXT NOT NULL,
  proactive INTEGER NOT NULL, dedupe_key TEXT NOT NULL UNIQUE, body TEXT NOT NULL,
  status TEXT NOT NULL, created_at TEXT NOT NULL, sent_at TEXT);
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users,
  text TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT);
CREATE TABLE IF NOT EXISTS decisions(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, trigger TEXT NOT NULL,
  state_json TEXT, action TEXT NOT NULL, args_json TEXT, reason TEXT NOT NULL,
  followup_at TEXT, outcome TEXT, created_at TEXT NOT NULL);
