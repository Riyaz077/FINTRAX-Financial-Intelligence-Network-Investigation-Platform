"""SQLite persistence (parameterized queries only)."""
import os, sqlite3, time
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw_hash TEXT NOT NULL, salt TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS datasets(id INTEGER PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL, created REAL NOT NULL, n_total INTEGER, n_valid INTEGER, n_rejected INTEGER, quality REAL, mapping TEXT, capabilities TEXT, warnings TEXT, simulated INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id), txn_id TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL, amount REAL NOT NULL, ts REAL, type TEXT, device TEXT, ip TEXT, label TEXT);
CREATE INDEX IF NOT EXISTS ix_tx_ds ON transactions(dataset_id, src, dst);
CREATE TABLE IF NOT EXISTS rejects(id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id), row_no INTEGER, reason TEXT, raw TEXT);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id), entity TEXT NOT NULL, score REAL, severity TEXT, rules TEXT, explanation TEXT, evidence TEXT, status TEXT DEFAULT 'New', case_id INTEGER, created REAL, updated REAL, UNIQUE(dataset_id, entity));
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, dataset_id INTEGER, alert_id INTEGER, title TEXT, status TEXT, priority TEXT, owner TEXT, created REAL, resolved REAL, resolution TEXT);
CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), kind TEXT, ref TEXT, payload TEXT, author TEXT, created REAL);
CREATE TABLE IF NOT EXISTS case_events(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), ts REAL, user TEXT, event TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts REAL, user TEXT, action TEXT, detail TEXT);
"""
def conn():
    p = os.environ.get("FCIP_DB", "data/fcip.sqlite"); d = os.path.dirname(p)
    if d: os.makedirs(d, exist_ok=True)
    c = sqlite3.connect(p); c.row_factory = sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
def init():
    c = conn(); c.executescript(SCHEMA); c.commit(); c.close()
def q(sql, args=()):
    c = conn()
    try: return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally: c.close()
def x(sql, args=()):
    c = conn()
    try: cur = c.execute(sql, args); c.commit(); return cur.lastrowid
    finally: c.close()
def audit(user, action, detail=""):
    x("INSERT INTO audit(ts,user,action,detail) VALUES(?,?,?,?)", (time.time(), user, action, str(detail)[:500]))
