-- actiontrack schema (specs/data-model.md section 3 plus amendment A-2).
-- Dates are ISO YYYY-MM-DD text, timestamps ISO 8601 text, booleans 0/1.
-- Foreign keys are enforced (PRAGMA foreign_keys=ON is set per connection).
-- The duplicate key (owner identity + task_key, DM-012) is computed by the
-- application, not stored: items has exactly the columns the spec lists.

CREATE TABLE people (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name   TEXT NOT NULL UNIQUE,
    first_name  TEXT NOT NULL,
    email       TEXT,
    source      TEXT NOT NULL CHECK (source IN ('attendee', 'people_file'))
);
CREATE UNIQUE INDEX people_full_name_nocase ON people (lower(full_name));

CREATE TABLE notes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    path             TEXT NOT NULL UNIQUE,
    content_hash     TEXT NOT NULL,
    title            TEXT,
    meeting_date     TEXT NOT NULL,
    date_source      TEXT NOT NULL CHECK (date_source IN ('header', 'front_matter', 'filename')),
    last_ingested_at TEXT NOT NULL
);

CREATE TABLE note_attendees (
    note_id   INTEGER NOT NULL REFERENCES notes (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    PRIMARY KEY (note_id, person_id)
);

CREATE TABLE items (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_state      TEXT NOT NULL CHECK (owner_state IN ('resolved', 'ambiguous', 'unassigned')),
    owner_person_id  INTEGER REFERENCES people (id),
    owner_raw        TEXT NOT NULL,
    task             TEXT NOT NULL,
    task_key         TEXT NOT NULL,
    due_date         TEXT,
    status           TEXT NOT NULL CHECK (status IN ('open', 'done')),
    done_origin      TEXT CHECK (done_origin IN ('note', 'cli')),
    done_at          TEXT,
    orphaned         INTEGER NOT NULL DEFAULT 0 CHECK (orphaned IN (0, 1)),
    CHECK ((owner_state = 'resolved') = (owner_person_id IS NOT NULL)),
    CHECK (status = 'done' OR (done_origin IS NULL AND done_at IS NULL)),
    CHECK (status = 'open' OR done_origin IS NOT NULL)
);
CREATE INDEX items_task_key ON items (task_key);
-- The duplicate key (DM-012): one item per resolved owner and task_key, and one shared
-- 'unassigned' identity per task_key. Ambiguous items are keyed by their candidate set,
-- which lives in item_candidates and is checked by the application.
CREATE UNIQUE INDEX items_key_resolved ON items (owner_person_id, task_key) WHERE owner_state = 'resolved';
CREATE UNIQUE INDEX items_key_unassigned ON items (task_key) WHERE owner_state = 'unassigned';

CREATE TABLE item_candidates (
    item_id   INTEGER NOT NULL REFERENCES items (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    PRIMARY KEY (item_id, person_id)
);

CREATE TABLE occurrences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id     INTEGER NOT NULL REFERENCES items (id),
    note_id     INTEGER NOT NULL REFERENCES notes (id),
    line_no     INTEGER NOT NULL CHECK (line_no >= 1),
    raw_text    TEXT NOT NULL,
    form        TEXT NOT NULL CHECK (form IN ('checkbox', 'action_line', 'table_row')),
    checked     INTEGER NOT NULL CHECK (checked IN (0, 1)),
    due_raw     TEXT,
    due_date    TEXT,
    helper_note TEXT,
    UNIQUE (item_id, note_id, line_no)
);
CREATE INDEX occurrences_note ON occurrences (note_id);

CREATE TABLE drafts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id      INTEGER NOT NULL REFERENCES people (id),
    gmail_draft_id TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    to_address     TEXT
);

CREATE TABLE draft_items (
    draft_id INTEGER NOT NULL REFERENCES drafts (id),
    item_id  INTEGER NOT NULL REFERENCES items (id),
    section  TEXT NOT NULL CHECK (section IN ('overdue', 'open', 'confirm')),
    PRIMARY KEY (draft_id, item_id)
);

-- A-2 (two-phase followup): requests wait here until Claude records the Gmail draft id.
CREATE TABLE draft_requests (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id      INTEGER NOT NULL REFERENCES people (id),
    to_address     TEXT,
    subject        TEXT NOT NULL,
    body           TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('pending', 'created', 'failed')),
    created_at     TEXT NOT NULL,
    gmail_draft_id TEXT,
    failure_reason TEXT
);

CREATE TABLE draft_request_items (
    request_id INTEGER NOT NULL REFERENCES draft_requests (id),
    item_id    INTEGER NOT NULL REFERENCES items (id),
    section    TEXT NOT NULL CHECK (section IN ('overdue', 'open', 'confirm')),
    PRIMARY KEY (request_id, item_id)
);

PRAGMA user_version = 1;
