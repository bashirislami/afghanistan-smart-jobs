CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fingerprint TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL,
  organization TEXT NOT NULL,
  province TEXT,
  category TEXT,
  education TEXT,
  experience TEXT,
  deadline TEXT,
  salary TEXT,
  apply_email TEXT,
  apply_url TEXT,
  source_name TEXT,
  source_url TEXT,
  description TEXT,
  published_at TEXT,
  fetched_at TEXT,
  status TEXT DEFAULT 'open',
  raw_text TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_deadline ON jobs(deadline);
CREATE INDEX IF NOT EXISTS idx_jobs_title ON jobs(title);
CREATE INDEX IF NOT EXISTS idx_jobs_province_category ON jobs(province, category);
