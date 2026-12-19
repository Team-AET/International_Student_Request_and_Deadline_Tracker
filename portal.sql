CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id),
    status TEXT NOT NULL, note TEXT, actor TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, recipient INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL, created TEXT NOT NULL, seen INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, expires TEXT,
    author TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, due TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (ip TEXT, stamp INTEGER);
CREATE INDEX IF NOT EXISTS student_history ON history(request_id);
CREATE INDEX IF NOT EXISTS user_alerts ON alerts(recipient, seen);
CREATE UNIQUE INDEX IF NOT EXISTS student_number ON users(student_number COLLATE NOCASE)
    WHERE student_number IS NOT NULL AND student_number != '';
