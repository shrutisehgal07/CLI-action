"""Per-test environment: a temp database, CLI calls and direct SQLite reads."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from helpers.cli import DEFAULT_TODAY, CliResult, run_cli
from helpers.notes import SAMPLES, build_set, copy_samples

TABLES = [
    "people", "notes", "note_attendees", "items", "item_candidates", "occurrences",
    "drafts", "draft_items", "draft_requests", "draft_request_items",
]

ITEM_SELECT = """
SELECT i.*, p.full_name AS owner_name
FROM items i LEFT JOIN people p ON p.id = i.owner_person_id
"""


class Env:
    """A temp workspace with database ``t.db`` and ``--today 2026-10-15`` by default."""

    def __init__(self, root: Path):
        self.root = root
        self.db = root / "t.db"
        self.today = DEFAULT_TODAY

    # --- running the CLI -------------------------------------------------
    def cli(self, *argv: str, today: str | None = ..., db: bool = True) -> CliResult:
        """Run ``actiontrack`` against this env's database (``db=False``: no --db)."""
        t = self.today if today is ... else today
        return run_cli(*argv, db=self.db if db else None, today=t)

    def ingest(self, folder: Path | str, *extra: str, today: str | None = ...) -> CliResult:
        return self.cli("ingest", str(folder), *extra, today=today)

    def list(self, *extra: str, today: str | None = ...) -> CliResult:
        return self.cli("list", *extra, today=today)

    def done(self, item_id: int | str, *extra: str, today: str | None = ...) -> CliResult:
        return self.cli("done", str(item_id), *extra, today=today)

    def followup(self, *argv: str, today: str | None = ...) -> CliResult:
        return self.cli("followup", *argv, today=today)

    # --- folders and sets ------------------------------------------------
    def folder(self, name: str = "notes") -> Path:
        """A new empty writable folder under the temp root."""
        path = self.root / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def samples(self, name: str = "notes", names: list[str] | None = None) -> Path:
        """Writable copy of the sample notes (default all 36) in a temp folder."""
        return copy_samples(self.root / name, names)

    def build_set(self, set_name: str, name: str | None = None) -> Path:
        return build_set(self.root / (name or f"set-{set_name.lower()}"), set_name)

    def ingest_set(self, set_name: str, *extra: str) -> Path:
        folder = self.build_set(set_name)
        result = self.ingest(folder, *extra)
        assert result.code == 0, result.stderr
        return folder

    def ingest_samples(self, *extra: str) -> Path:
        """P-FULL: ingest all 36 sample files straight from tests/fixtures/notes."""
        result = self.ingest(SAMPLES, *extra)
        assert result.code == 0, result.stderr
        return SAMPLES

    # --- reading the database -------------------------------------------
    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def rows(self, sql: str, *params) -> list[sqlite3.Row]:
        conn = self.connect()
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def execute(self, sql: str, *params) -> None:
        """Run one write statement (for constraint tests); errors propagate."""
        conn = self.connect()
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def count(self, table: str) -> int:
        return self.rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]

    def dump(self) -> dict[str, list[tuple]]:
        """Every row of every table (ordered by rowid), for 'database unchanged' checks."""
        conn = self.connect()
        try:
            out = {}
            for table in TABLES:
                cur = conn.execute(f"SELECT * FROM {table} ORDER BY rowid")
                out[table] = [tuple(r) for r in cur.fetchall()]
            return out
        finally:
            conn.close()

    def dump_ignoring_audit(self) -> dict[str, list[tuple]]:
        """Like ``dump`` but drops audit timestamps (``last_ingested_at``, ``created_at``)."""
        conn = self.connect()
        try:
            out = {}
            for table in TABLES:
                cur = conn.execute(f"SELECT * FROM {table} ORDER BY rowid")
                cols = [d[0] for d in cur.description]
                keep = [i for i, c in enumerate(cols) if c not in ("last_ingested_at", "created_at")]
                out[table] = [tuple(r[i] for i in keep) for r in cur.fetchall()]
            return out
        finally:
            conn.close()

    # --- convenient item lookups ----------------------------------------
    def items(self, *, owner: str | None = None, task_key: str | None = None,
              task: str | None = None, state: str | None = None) -> list[sqlite3.Row]:
        """Items (with ``owner_name``) filtered by exact owner full name / task_key /
        task text / owner_state, ordered by id."""
        where, params = [], []
        if owner is not None:
            where.append("p.full_name = ?"); params.append(owner)
        if task_key is not None:
            where.append("i.task_key = ?"); params.append(task_key)
        if task is not None:
            where.append("i.task = ?"); params.append(task)
        if state is not None:
            where.append("i.owner_state = ?"); params.append(state)
        sql = ITEM_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY i.id"
        return self.rows(sql, *params)

    def item(self, **kw) -> sqlite3.Row:
        found = self.items(**kw)
        assert len(found) == 1, f"expected exactly one item for {kw}, found {len(found)}"
        return found[0]

    def occurrences(self, item_id: int) -> list[sqlite3.Row]:
        return self.rows(
            "SELECT o.*, n.path AS note_path FROM occurrences o JOIN notes n ON n.id = o.note_id"
            " WHERE o.item_id = ? ORDER BY n.meeting_date, n.path, o.line_no", item_id)

    def candidates(self, item_id: int) -> list[str]:
        return [r["full_name"] for r in self.rows(
            "SELECT p.full_name FROM item_candidates c JOIN people p ON p.id = c.person_id"
            " WHERE c.item_id = ? ORDER BY p.full_name", item_id)]

    def item_id(self, **kw) -> int:
        return self.item(**kw)["id"]
