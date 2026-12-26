"""
Database layer. SQLite for the MVP slice (single file, zero setup).
Schema is written to be Postgres-portable in shape so Phase 2 migration
is a config change, not a rewrite.
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "crm.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row          # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")  # enforce FK constraints
    return conn


# --- Schema -----------------------------------------------------------------
# Entities chosen for the MVP (not the full 20-table wishlist):
#   users            -> auth + persona (role) + which rep they map to
#   regions          -> territory grouping (analytics dimension)
#   lead_sources     -> where a lead came from (lead-intelligence dimension)
#   customers        -> companies we sell to (industry, region, value)
#   leads            -> potential deals in the funnel (status = funnel stage)
#   opportunities    -> qualified deals with money + stage + owner
#   activities       -> calls/emails/meetings (engagement signal)
#
# Deferred to later phases: products, notes, tasks, segments, audit_logs,
# separate roles/permissions tables. We keep role as a column now and can
# normalise it later -- a documented tradeoff, not an oversight.

SCHEMA = """
CREATE TABLE IF NOT EXISTS regions (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS lead_sources (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    hashed_pw     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK(role IN ('rep','manager','analyst','admin')),
    manager_id    INTEGER REFERENCES users(id),   -- reps report to a manager
    region_id     INTEGER REFERENCES regions(id),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS customers (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    industry      TEXT NOT NULL,
    region_id     INTEGER REFERENCES regions(id),
    owner_id      INTEGER REFERENCES users(id),    -- the rep who owns it
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    last_activity_at TEXT
);

CREATE TABLE IF NOT EXISTS leads (
    id            INTEGER PRIMARY KEY,
    customer_id   INTEGER REFERENCES customers(id),
    source_id     INTEGER REFERENCES lead_sources(id),
    owner_id      INTEGER REFERENCES users(id),
    status        TEXT NOT NULL CHECK(status IN
                    ('new','contacted','qualified','proposal','won','lost')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS opportunities (
    id            INTEGER PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(id),
    owner_id      INTEGER NOT NULL REFERENCES users(id),
    lead_id       INTEGER REFERENCES leads(id),
    amount        REAL NOT NULL,
    stage         TEXT NOT NULL CHECK(stage IN
                    ('qualified','proposal','negotiation','won','lost')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    closed_at     TEXT
);

CREATE TABLE IF NOT EXISTS activities (
    id            INTEGER PRIMARY KEY,
    customer_id   INTEGER REFERENCES customers(id),
    opportunity_id INTEGER REFERENCES opportunities(id),
    owner_id      INTEGER NOT NULL REFERENCES users(id),
    type          TEXT NOT NULL CHECK(type IN ('call','email','meeting')),
    occurred_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Indexes: chosen for the queries we actually run (see analytics + list APIs).
CREATE INDEX IF NOT EXISTS idx_leads_owner   ON leads(owner_id);
CREATE INDEX IF NOT EXISTS idx_leads_status  ON leads(status);
CREATE INDEX IF NOT EXISTS idx_opps_owner    ON opportunities(owner_id);
CREATE INDEX IF NOT EXISTS idx_opps_stage    ON opportunities(stage);
CREATE INDEX IF NOT EXISTS idx_cust_owner    ON customers(owner_id);
CREATE INDEX IF NOT EXISTS idx_acts_owner    ON activities(owner_id);
CREATE INDEX IF NOT EXISTS idx_acts_when     ON activities(occurred_at);
"""


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
