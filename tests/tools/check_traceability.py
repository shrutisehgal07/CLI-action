"""Traceability check (T-SET-08).

Reads ``specs/*.md`` and every ``test cases/<module>/Test.md`` and prints:

* each non-retired requirement ID that has no TC row;
* each TC row whose pytest function is missing: a function in
  ``tests/<module>/`` whose docstring starts with the TC id, whose name
  starts with ``test_<REQ>_`` (REQ with ``-`` as ``_``), and that equals the
  name given in the row when the row gives one;
* each pytest function in ``tests/<module>/`` that no TC row refers to.

Exit code 1 on any gap, 0 otherwise. Run from anywhere:
``python tests/tools/check_traceability.py``.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = {  # requirement prefix -> (spec file, Test.md folder, tests folder)
    "ING": ("ingest", "ingest", "ingest"),
    "LST": ("list", "list", "list"),
    "DON": ("done", "done", "done"),
    "FUP": ("followup", "followup", "followup"),
    "DM": ("data-model", "data-model", "data-model"),
    "EDG": ("edge-cases", "edge-cases", "edge-cases"),
    "NFR": ("nfr", "nfr", "nfr"),
}
REQ_LINE = re.compile(r"^\*\*([A-Z]+-\d{3})\*\*(.*)")
ROW_ID = re.compile(r"^\|\s*(TC-([A-Z]+-\d{3})-\d{2})\s*\|")
ROW_NAME = re.compile(r"\(`?(test_[A-Za-z0-9_]+)`?\)")


def requirements() -> dict[str, bool]:
    """requirement id -> retired?"""
    found: dict[str, bool] = {}
    for prefix, (spec, _, _) in MODULES.items():
        for line in (ROOT / "specs" / f"{spec}.md").read_text(encoding="utf-8").splitlines():
            m = REQ_LINE.match(line)
            if m and m.group(1).startswith(prefix + "-"):
                found[m.group(1)] = "Retired" in m.group(2)[:40]
    return found


def tc_rows() -> dict[str, tuple[str, str | None, str]]:
    """tc id -> (requirement id, function name given in the row or None, module folder)"""
    rows = {}
    for prefix, (_, case_dir, _) in MODULES.items():
        path = ROOT / "test cases" / case_dir / "Test.md"
        for line in path.read_text(encoding="utf-8").splitlines():
            m = ROW_ID.match(line)
            if m:
                name = ROW_NAME.search(line)
                rows[m.group(1)] = (m.group(2), name.group(1) if name else None, case_dir)
    return rows


def test_functions() -> dict[str, list[tuple[str, str]]]:
    """module folder -> [(function name, docstring)]"""
    out: dict[str, list[tuple[str, str]]] = {}
    for _, (_, _, test_dir) in MODULES.items():
        funcs = []
        for path in sorted((ROOT / "tests" / test_dir).glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    funcs.append((node.name, ast.get_docstring(node) or ""))
        out[test_dir] = funcs
    return out


def check() -> list[str]:
    problems: list[str] = []
    reqs, rows, funcs = requirements(), tc_rows(), test_functions()
    covered = {req for req, _, _ in rows.values()}
    for req, retired in sorted(reqs.items()):
        if not retired and req not in covered:
            problems.append(f"requirement {req} has no TC row")
    used: set[tuple[str, str]] = set()
    for tc, (req, given, folder) in sorted(rows.items()):
        wanted_prefix = "test_" + req.replace("-", "_") + "_"
        match = [n for n, doc in funcs.get(folder, []) if doc.startswith(tc)]
        if not match:
            problems.append(f"{tc}: no pytest function with docstring starting '{tc}' in tests/{folder}/")
            continue
        used.add((folder, match[0]))
        if not match[0].startswith(wanted_prefix):
            problems.append(f"{tc}: function {match[0]} should start with {wanted_prefix}")
        if given and match[0] != given:
            problems.append(f"{tc}: function {match[0]} != name in Test.md row ({given})")
    for folder, items in funcs.items():
        for name, _ in items:
            if (folder, name) not in used:
                problems.append(f"tests/{folder}/{name}: no TC row refers to this function")
    return problems


def main() -> int:
    problems = check()
    reqs = requirements()
    live = sum(1 for retired in reqs.values() if not retired)
    for p in problems:
        print(p)
    print(f"{live} non-retired requirements, {len(tc_rows())} TC rows, "
          f"{sum(len(v) for v in test_functions().values())} test functions, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
