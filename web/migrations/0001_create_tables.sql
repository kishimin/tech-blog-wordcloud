-- docs/design.md 3.1. Times are ISO 8601 text in UTC.

CREATE TABLE settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  qiita_user_id TEXT NOT NULL DEFAULT '',
  zenn_username TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE included_pos (
  pos TEXT PRIMARY KEY
);

CREATE TABLE excluded_words (
  word TEXT PRIMARY KEY,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE user_dictionary (
  surface TEXT PRIMARY KEY,
  reading TEXT NOT NULL,
  normalized_form TEXT NOT NULL,
  pos TEXT NOT NULL CHECK (pos IN ('proper', 'common')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE articles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL CHECK (source IN ('qiita', 'zenn')),
  source_id TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  published_at TEXT NOT NULL,
  UNIQUE (source, source_id)
);

CREATE INDEX articles_published_at ON articles (published_at);

CREATE TABLE clouds (
  unit_type TEXT NOT NULL CHECK (unit_type IN ('all', 'source', 'year', 'article')),
  unit_key TEXT NOT NULL,
  label TEXT NOT NULL,
  article_count INTEGER NOT NULL,
  total_tokens INTEGER NOT NULL,
  distinct_tokens INTEGER NOT NULL,
  words TEXT NOT NULL,
  analyzed_at TEXT NOT NULL,
  PRIMARY KEY (unit_type, unit_key)
);

-- run_id is shared by the requests that one analysis took together, and is NULL while queued.
CREATE TABLE analysis_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reason TEXT NOT NULL CHECK (reason IN ('schedule', 'manual', 'settings')),
  status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'in_progress', 'success', 'failure')),
  requested_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  started_at TEXT,
  finished_at TEXT,
  github_run_url TEXT,
  run_id INTEGER
);

CREATE INDEX analysis_runs_status ON analysis_runs (status);
CREATE INDEX analysis_runs_run_id ON analysis_runs (run_id);
CREATE INDEX analysis_runs_reason_requested_at ON analysis_runs (reason, requested_at);

INSERT INTO included_pos (pos) VALUES ('名詞'), ('動詞'), ('形容詞'), ('形状詞');

INSERT INTO settings (id) VALUES (1);
