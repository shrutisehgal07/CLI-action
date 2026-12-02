"""Non-functional checks NFR-001..NFR-011 (specs/nfr.md).

Black box through the CLI (``env``) with SQLite used only for inspection, plus
static scans of the repository for the never-mail-anything rules.  "Today" is
always injected; no test touches the network or a real mailbox.

Never-send scan note: the scans in this module also cover the test files
themselves, so the Gmail operation names are assembled from fragments at run
time and never appear as literals in any test file.
"""

from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from helpers.cli import run_cli
from helpers.env import Env
from helpers.notes import SAMPLES, copy_samples, make_note, write_note

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
PACKAGE = SRC / "actiontrack"
SETTINGS = REPO / ".claude" / "settings.json"
SKILL = REPO / ".claude" / "skills" / "followup" / "SKILL.md"
COLUMNS = ["ID", "Owner", "Task", "Due", "Status", "Source"]

# Gmail operations that send or change mail, built at run time (see module docstring).
MAIL_CHANGING = [
    "se" + "nd_message",
    "re" + "ply",
    "for" + "ward",
    "update" + "_draft",
    "tra" + "sh_message",
    "tra" + "sh_thread",
]
MAIL_NAME_RE = re.compile(
    r"(?<![A-Za-z_])(?:" + "|".join(re.escape(n) for n in MAIL_CHANGING) + r")(?![A-Za-z_])"
)
SCAN_SUFFIXES = {".py", ".md", ".json", ".sql", ".toml", ".txt", ".cfg", ".ini", ".yml", ".yaml"}


# --- module-local helpers -------------------------------------------------
def parse_table(stdout: str) -> list[dict[str, str]]:
    """Parse the aligned ``list`` table (values start at the header offsets)."""
    lines = stdout.splitlines()
    header_at = next(
        (i for i, ln in enumerate(lines) if [m.group() for m in re.finditer(r"\S+", ln)] == COLUMNS),
        None,
    )
    if header_at is None:
        return []
    offsets = [m.start() for m in re.finditer(r"\S+", lines[header_at])]
    rows = []
    for line in lines[header_at + 1:]:
        if not line.strip():
            break
        if set(line.strip()) <= {"-", " "} and len(line.strip()) > 3:
            continue
        cells = [
            line[start: offsets[i + 1] if i + 1 < len(offsets) else None].strip()
            for i, start in enumerate(offsets)
        ]
        rows.append(dict(zip(COLUMNS, cells)))
    return rows


def repo_files(*roots: Path, skip_fixtures: bool = True) -> list[Path]:
    """Text files under ``roots`` worth scanning (no caches, no sample notes)."""
    found = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SCAN_SUFFIXES:
                continue
            parts = set(path.relative_to(REPO).parts)
            if "__pycache__" in parts or ".venv" in parts or ".pytest_cache" in parts:
                continue
            if skip_fixtures and "fixtures" in parts:
                continue
            found.append(path)
    return found


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace")


def string_columns(env: Env, tables: list[str]) -> list[tuple[str, str]]:
    """Every (table.column, text value) stored in ``tables``."""
    out = []
    for table in tables:
        for row in env.rows(f"SELECT * FROM {table}"):
            for key in row.keys():
                if isinstance(row[key], str):
                    out.append((f"{table}.{key}", row[key]))
    return out


def item_tuples(env: Env) -> list[tuple]:
    return [
        (r["id"], r["owner_name"], r["owner_state"], r["task"], r["due_date"], r["status"])
        for r in env.items()
    ]


# --- NFR-001 ---------------------------------------------------------------
def test_NFR_001_deterministic_list_output(env, tmp_path):
    """TC-NFR-001-01: identical input gives byte-identical output across two fresh databases."""
    other = tmp_path / "second.db"

    ingest1 = env.ingest(SAMPLES)
    ingest2 = run_cli("ingest", str(SAMPLES), db=other)
    assert ingest1.code == 0, ingest1.stderr
    assert ingest2.code == 0, ingest2.stderr

    list1 = env.list(today="2026-10-15")
    list2 = run_cli("list", db=other, today="2026-10-15")
    assert list1.code == 0 and list2.code == 0
    assert list1.stdout, "list printed nothing"
    assert list1.stdout.encode("utf-8") == list2.stdout.encode("utf-8")
    assert ingest1.stdout.encode("utf-8") == ingest2.stdout.encode("utf-8")
    again = env.list(today="2026-10-15")
    assert again.stdout.encode("utf-8") == list1.stdout.encode("utf-8")


# --- NFR-002 ---------------------------------------------------------------
def _descending_scans(m: pytest.MonkeyPatch, calls: list[str]) -> None:
    """Patch every directory-scan entry point to return entries in descending name order.

    Sorting (not reversing) is idempotent, so it stays correct when one scan
    function is implemented on top of another patched one.
    """
    real_scandir, real_listdir, real_walk = os.scandir, os.listdir, os.walk
    real_iterdir, real_glob, real_rglob = Path.iterdir, Path.glob, Path.rglob

    class _Entries:
        def __init__(self, entries):
            self._entries = entries

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def __iter__(self):
            return iter(self._entries)

        def close(self):
            pass

    def scandir(path="."):
        calls.append("os.scandir")
        with real_scandir(path) as it:
            entries = sorted(it, key=lambda e: e.name, reverse=True)
        return _Entries(entries)

    def listdir(path="."):
        calls.append("os.listdir")
        return sorted(real_listdir(path), reverse=True)

    def walk(top, topdown=True, onerror=None, followlinks=False):
        calls.append("os.walk")
        for dirpath, dirnames, filenames in real_walk(top, topdown, onerror, followlinks):
            dirnames.sort(reverse=True)
            filenames.sort(reverse=True)
            yield dirpath, dirnames, filenames

    def iterdir(self):
        calls.append("Path.iterdir")
        return iter(sorted(real_iterdir(self), key=str, reverse=True))

    def glob(self, *a, **k):
        calls.append("Path.glob")
        return iter(sorted(real_glob(self, *a, **k), key=str, reverse=True))

    def rglob(self, *a, **k):
        calls.append("Path.rglob")
        return iter(sorted(real_rglob(self, *a, **k), key=str, reverse=True))

    m.setattr(os, "scandir", scandir)
    m.setattr(os, "listdir", listdir)
    m.setattr(os, "walk", walk)
    m.setattr(Path, "iterdir", iterdir)
    m.setattr(Path, "glob", glob)
    m.setattr(Path, "rglob", rglob)


def test_NFR_002_ids_independent_of_read_order(env, tmp_path):
    """TC-NFR-002-01: item IDs do not depend on file read order."""
    first = env.ingest(SAMPLES)
    assert first.code == 0, first.stderr

    reverse = Env(tmp_path / "reverse")
    reverse.root.mkdir()
    calls: list[str] = []
    with pytest.MonkeyPatch.context() as m:
        _descending_scans(m, calls)
        second = reverse.ingest(SAMPLES)
    assert second.code == 0, second.stderr
    assert calls, "no patched directory scan was used, so read order was not varied"

    ids1, ids2 = item_tuples(env), item_tuples(reverse)
    assert ids1, "no items were stored"
    assert ids1 == ids2
    assert env.list().stdout == reverse.list().stdout


# --- NFR-003 ---------------------------------------------------------------
def test_NFR_003_reingest_idempotent(env):
    """TC-NFR-003-01: re-ingesting an unchanged folder changes no row in any table."""
    env.ingest_samples()
    before = env.dump_ignoring_audit()
    assert before["items"], "first ingest stored no items"

    again = env.ingest(SAMPLES)
    assert again.code == 0, again.stderr
    assert env.dump_ignoring_audit() == before
    assert re.search(r"32\D{0,30}unchanged|unchanged\D{0,30}32", again.stdout, re.IGNORECASE), (
        f"summary does not report 32 unchanged files:\n{again.stdout}"
    )


# --- NFR-004 ---------------------------------------------------------------
def test_NFR_004_no_traceback_on_bad_notes(env):
    """TC-NFR-004-01: malformed notes cause no traceback and exit 0 or 1 only."""
    folder = env.folder("bad")
    write_note(folder, "scratch.md", b"\x00\x01\x02\xff\xfe\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe\x00")
    write_note(folder, "empty.md", b"")
    write_note(folder, "unclosed.md", "# Meeting: X\nDate: 2026-10-01\n<!-- - [ ] A to b")
    write_note(folder, "unclosed-fence.md",
               "# Meeting: Fence\nDate: 2026-10-02\nAttendees: Sam Okafor\n\n```\n- [ ] Sam to hide\n")
    long_item = "- [ ] Sam to " + "word " * 10000 + "by 2026-10-05"
    make_note(folder, "huge-line.md", title="Huge", date="2026-10-03",
              items=[long_item, "- [ ] Sam to stay normal"], body="a" * 100_000)
    make_note(folder, "unicode.md", title="Unicode \U0001F680 ‮RTL‬", date="2026-10-04",
              attendees="Zoë ​Müller, Sam Okafor",
              items=["- [ ] Sam to café résumé \U0001F469‍\U0001F4BB é by 2026-10-06"])

    result = env.ingest(folder)
    assert "Traceback" not in result.stdout and "Traceback" not in result.stderr
    assert result.code in (0, 1), f"exit status {result.code}"
    for name in ("scratch.md", "empty.md"):
        assert any(name in ln for ln in result.err_lines), f"{name} not reported on stderr"

    listing = env.list()
    assert "Traceback" not in listing.stdout and "Traceback" not in listing.stderr
    assert listing.code == 0, listing.stderr


# --- NFR-005 ---------------------------------------------------------------
def test_NFR_005_crlf_and_emdash(env):
    """TC-NFR-005-01: CRLF text is stored without \\r and the em dash is intact (also under a cp1252 stdout)."""
    folder = env.samples(names=["2026-10-02-finance-sync.md", "2026-09-08-quote-portal-weekly.md"])
    assert b"\r\n" in (folder / "2026-10-02-finance-sync.md").read_bytes(), "fixture is not CRLF"
    ingested = env.ingest(folder)
    assert ingested.code == 0, ingested.stderr

    listed = env.list()
    assert listed.code == 0, listed.stderr
    assert "\r" not in listed.stdout
    tasks = [r["Task"] for r in parse_table(listed.stdout)]
    assert any("cut cloud costs by 10% — proposal" in t for t in tasks), tasks

    stored = string_columns(env, ["people", "notes", "items", "occurrences"])
    assert stored, "nothing was stored"
    assert [c for c, v in stored if "\r" in v] == []
    assert any(c == "occurrences.raw_text" and "Acme — by Friday" in v for c, v in stored), (
        "em dash missing from the stored raw line"
    )
    assert ("people.full_name", "Meera Iyer") in stored

    child_env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
    child_env.update(PYTHONIOENCODING="cp1252", PYTHONPATH=str(SRC))
    proc = subprocess.run(
        [sys.executable, "-m", "actiontrack", "--db", str(env.db), "--today", "2026-10-15", "list"],
        capture_output=True, env=child_env, cwd=str(env.root), timeout=120,
    )
    assert proc.returncode == 0, proc.stderr.decode("cp1252", errors="replace")
    assert b"\x97" in proc.stdout, "em dash did not survive a cp1252 stdout"
    assert b"Traceback" not in proc.stderr


def test_NFR_005_bom_tolerated(env):
    """TC-NFR-005-02: a UTF-8 BOM at the start of a note is tolerated."""
    folder = env.folder("bom")
    text = ("# Meeting: Sync\nDate: 2026-10-01\nAttendees: Sam Okafor\n"
            "## Action items\n- [ ] Sam to ship it by 2026-10-05")
    write_note(folder, "bom.md", b"\xef\xbb\xbf" + text.encode("utf-8"))

    ingested = env.ingest(folder)
    assert ingested.code == 0, ingested.stderr
    assert not [ln for ln in ingested.err_lines if "bom.md" in ln], ingested.stderr

    rows = parse_table(env.list().stdout)
    assert len(rows) == 1, rows
    assert rows[0]["Task"] == "ship it"
    assert rows[0]["Owner"] == "Sam Okafor"
    assert rows[0]["Due"] == "2026-10-05"
    stored = string_columns(env, ["people", "notes", "items", "occurrences"])
    assert [c for c, v in stored if "﻿" in v] == []
    assert env.rows("SELECT title FROM notes")[0]["title"] == "Sync"


# --- NFR-006 ---------------------------------------------------------------
def test_NFR_006_windows_paths(env, tmp_path):
    """TC-NFR-006-01: Windows paths with spaces work and stored note paths use '/'."""
    folder = tmp_path / "my notes" / "notes"
    copy_samples(folder)
    make_note(folder / "sub dir", "2026-10-20-extra.md", title="Extra", date="2026-10-20",
              items=["- [ ] Sam to prove nested folders work by 2026-10-25"])
    nested = folder / "sub dir" / "2026-10-20-extra.md"
    assert nested.is_file()

    a = Env(tmp_path / "a")
    b = Env(tmp_path / "b")
    a.root.mkdir()
    b.root.mkdir()
    backslash = str(folder)             # native separators (backslashes on Windows)
    slash = folder.as_posix()           # slash separators
    first = a.cli("--db", str(a.db), "ingest", backslash)
    second = b.cli("--db", b.db.as_posix(), "ingest", slash)
    assert first.code == 0, first.stderr
    assert second.code == 0, second.stderr

    paths_a = [r["path"] for r in a.rows("SELECT path FROM notes ORDER BY path")]
    paths_b = [r["path"] for r in b.rows("SELECT path FROM notes ORDER BY path")]
    assert paths_a, "no notes stored"
    assert all("\\" not in p for p in paths_a + paths_b), paths_a
    assert "sub dir/2026-10-20-extra.md" in paths_a
    assert "2026-09-01-quote-portal-kickoff.md" in paths_a
    assert all(not Path(p).is_absolute() and ":" not in p for p in paths_a)
    assert paths_a == paths_b
    assert a.dump_ignoring_audit() == b.dump_ignoring_audit()


# --- NFR-007 ---------------------------------------------------------------
def test_NFR_007_no_send_symbols():
    """TC-NFR-007-01: no source, test or skill file references the Gmail operations that change mail."""
    skill_ok = SKILL.is_file()
    targets = repo_files(PACKAGE, REPO / "sql", REPO / "tests", REPO / ".claude" / "skills")
    targets = [p for p in targets if p != SETTINGS]
    assert any(p.is_relative_to(PACKAGE) for p in targets), "scan found no source files"
    assert any(p.is_relative_to(REPO / "tests") for p in targets), "scan found no test files"

    hits = []
    for path in targets:
        for lineno, line in enumerate(read_text(path).splitlines(), 1):
            match = MAIL_NAME_RE.search(line)
            if match:
                hits.append(f"{path.relative_to(REPO).as_posix()}:{lineno}: {match.group()}")
    assert not hits, "mail-changing Gmail operations referenced:\n" + "\n".join(hits)
    assert skill_ok, f"{SKILL.relative_to(REPO).as_posix()} does not exist yet, so it could not be scanned"


def test_NFR_007_gateway_only_create_draft(env):
    """TC-NFR-007-02: the Gmail gateway interface exposes only create_draft and no send switch exists."""
    from helpers.fake_gateway import FakeGateway

    assert FakeGateway.OPERATIONS == ("create_draft",)
    public = {n for n in dir(FakeGateway) if not n.startswith("_")}
    assert "create_draft" in public
    assert not public & set(MAIL_CHANGING), public & set(MAIL_CHANGING)

    gateway_src = PACKAGE / "gateway.py"
    assert gateway_src.is_file()
    tree = ast.parse(read_text(gateway_src))
    names = {n.name for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_")}
    banned = re.compile("send|" + "re" + "ply|" + "for" + "ward|update|trash|delete|deliver", re.IGNORECASE)
    assert not [n for n in names if banned.search(n)], f"gateway.py public names: {sorted(names)}"

    switch = re.compile(r"--[\w-]*(?:send|deliver)[\w-]*", re.IGNORECASE)
    for argv in (("--help",), ("followup", "--help")):
        helped = env.cli(*argv)
        assert helped.code == 0, helped.stderr
        assert not switch.findall(helped.stdout + helped.stderr), argv
    refused = env.followup("Karan Joshi", "--send")
    assert refused.code == 2

    flagged = []
    for path in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(read_text(path))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            strings = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if isinstance(func, ast.Attribute) and func.attr == "add_argument":
                flagged += [(path.name, s) for s in strings if s.startswith("-") and re.search(r"send|deliver", s, re.I)]
            reads_env = isinstance(func, ast.Attribute) and (
                func.attr == "getenv" or (func.attr == "get" and "environ" in ast.unparse(func.value)))
            if reads_env:
                flagged += [(path.name, s) for s in strings if re.search(r"send|deliver", s, re.I)]
    assert not flagged, f"send-like option or environment variable in src/: {flagged}"


# --- NFR-008 ---------------------------------------------------------------
def test_NFR_008_no_network(env, gateway, monkeypatch):
    """TC-NFR-008-01: ingest, list, done and followup make no network connection (sockets blocked)."""
    attempts: list[str] = []

    class _BlockedSocket:
        def __init__(self, *args, **kwargs):
            attempts.append("socket.socket")
            raise OSError("network disabled by test")

    def _blocked(name):
        def fn(*args, **kwargs):
            attempts.append(name)
            raise OSError("network disabled by test")
        return fn

    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex", "socketpair"):
        monkeypatch.setattr(socket, name, _blocked("socket." + name))

    ingest = env.ingest(SAMPLES)
    assert ingest.code == 0, ingest.stderr
    listing = env.list()
    assert listing.code == 0, listing.stderr
    item_id = env.rows(
        "SELECT i.id FROM items i JOIN people p ON p.id = i.owner_person_id"
        " WHERE i.status = 'open' AND p.full_name <> 'Karan Joshi' ORDER BY i.id LIMIT 1"
    )[0]["id"]
    done = env.done(item_id)
    assert done.code == 0, done.stderr
    followup = env.followup("Karan Joshi")
    assert followup.code == 0, followup.stderr

    assert attempts == [], f"network access attempted: {attempts}"
    assert env.count("drafts") == 0
    pending = env.rows("SELECT COUNT(*) AS n FROM draft_requests WHERE status = 'pending'")[0]["n"]
    assert pending >= 1, "followup did not write a pending draft request"
    assert gateway.call_count == 0


# --- NFR-009 ---------------------------------------------------------------
SQL_UPPER = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE)\b")
SQL_SHAPE = re.compile(
    r"\b(?:select\s.+\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from"
    r"|create\s+(?:table|index|view|trigger|unique))\b",
    re.IGNORECASE | re.DOTALL,
)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    skipped = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                skipped.add(id(first.value))
    return skipped


def _is_formatted(arg: ast.AST) -> str | None:
    if isinstance(arg, ast.JoinedStr):
        return "f-string"
    if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Mod):
        return "% formatting"
    if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add):
        return "string concatenation"
    if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Attribute) and arg.func.attr == "format":
        return ".format()"
    return None


def test_NFR_009_sql_in_files_parameterised():
    """TC-NFR-009-01: SQL lives only in sql/ and is never built by string formatting."""
    assert (REPO / "sql" / "schema.sql").is_file()
    sources = sorted(PACKAGE.rglob("*.py"))
    assert sources, "no source files found"

    problems = []
    for path in sources:
        tree = ast.parse(read_text(path))
        docstrings = _docstring_nodes(tree)
        rel = path.relative_to(REPO).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                if SQL_UPPER.search(node.value) or SQL_SHAPE.search(node.value):
                    problems.append(f"{rel}:{node.lineno}: SQL text in a string literal: {node.value[:50]!r}")
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("execute", "executemany", "executescript") and node.args):
                how = _is_formatted(node.args[0])
                if how:
                    problems.append(f"{rel}:{node.lineno}: execute() argument built with {how}")
    assert not problems, "\n".join(problems)


# --- NFR-010 ---------------------------------------------------------------
def test_NFR_010_usage_before_missing_db(env):
    """TC-NFR-010-01: a usage error (exit 2) wins over a missing database."""
    assert not env.db.exists()
    result = env.cli("done", "abc")
    assert result.code == 2
    assert result.stderr.strip(), "usage error produced no message on stderr"
    assert result.stdout == ""
    assert not env.db.exists(), "a usage error must not create the database"


def test_NFR_010_missing_db_exit_1(env):
    """TC-NFR-010-02: a missing database gives exit 1, a stderr message and empty stdout."""
    assert not env.db.exists()
    result = env.cli("done", "1")
    assert result.code == 1
    assert result.stdout == ""
    assert "no database found; run 'actiontrack ingest <folder>' first" in result.stderr
    assert not env.db.exists(), "a runtime error must not create the database"


def test_NFR_010_list_bogus_status_exit_2(env):
    """TC-NFR-010-03: an invalid --status value is a usage error."""
    env.ingest_samples()
    result = env.list("--status", "bogus")
    assert result.code == 2
    assert result.stderr.strip()
    assert result.stdout == ""


# --- NFR-011 ---------------------------------------------------------------
def _settings_permissions() -> dict:
    assert SETTINGS.is_file(), f"{SETTINGS.relative_to(REPO).as_posix()} does not exist"
    try:
        data = json.loads(read_text(SETTINGS))
    except json.JSONDecodeError as exc:
        pytest.fail(f".claude/settings.json is not valid JSON: {exc}")
    assert isinstance(data, dict), ".claude/settings.json must hold a JSON object"
    perms = data.get("permissions")
    assert isinstance(perms, dict), ".claude/settings.json has no 'permissions' object"
    return perms


def _entry_rule(entry: str) -> str:
    """Strip an optional ``(...)`` argument pattern from a permission rule."""
    return entry.split("(", 1)[0].strip()


def _denies(deny: list, tool: str) -> list[str]:
    rules = [_entry_rule(e) for e in deny if isinstance(e, str)]
    return [r for r in rules if r == tool or (r.startswith("mcp__") and r.endswith("__" + tool))]


def test_NFR_011_settings_deny_gmail_tools():
    """TC-NFR-011-01: .claude/settings.json denies all six Gmail send/change tools."""
    perms = _settings_permissions()
    deny = perms.get("deny")
    assert isinstance(deny, list) and deny, "permissions.deny is missing or empty"
    missing = [t for t in MAIL_CHANGING if not _denies(deny, t)]
    assert not missing, f"permissions.deny has no entry for: {missing}"


def test_NFR_011_no_allow_for_denied_tools():
    """TC-NFR-011-02: no allow entry matches any of the six denied Gmail tools."""
    perms = _settings_permissions()
    allow = perms.get("allow", [])
    assert isinstance(allow, list), "permissions.allow must be a list"
    deny = perms.get("deny", [])
    assert isinstance(deny, list) and any(_denies(deny, t) for t in MAIL_CHANGING), (
        "permissions.deny has no entry for the mail-changing tools, so allow cannot be judged"
    )

    full_names = {f"mcp__gmail__{t}" for t in MAIL_CHANGING}
    for t in MAIL_CHANGING:
        full_names.update(_denies(deny, t))
    servers = {n.rsplit("__", 1)[0] for n in full_names if n.startswith("mcp__")}

    offenders = []
    for entry in allow:
        if not isinstance(entry, str):
            continue
        rule = _entry_rule(entry)
        for full in sorted(full_names):
            tool = full.rsplit("__", 1)[-1]
            if (rule in ("*", "mcp__*") or fnmatch.fnmatchcase(full, rule) or rule == tool
                    or rule in servers and full.startswith(rule + "__")):
                offenders.append((entry, full))
                break
    assert not offenders, f"allow entries that match denied Gmail tools: {offenders}"
