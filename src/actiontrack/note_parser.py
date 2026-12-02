"""Parse one note's text: header, YAML front matter (a small subset) and, later, items.

Pure functions: text in, values out. Line numbers are 1-based in the file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_NEWLINE = re.compile(r"\r\n|\n|\r")
_FM_KEY = re.compile(r"([A-Za-z_][\w-]*)\s*:\s*(.*)")
_TITLE = re.compile(r"#\s+Meeting:\s*(.*)", re.I)
_DATE = re.compile(r"Date:\s*(.*)", re.I)
_ATTENDEES = re.compile(r"Attendees:\s*(.*)", re.I)
_SECTION = re.compile(r"#{2,}\s")
_CHECKBOX = re.compile(r"\s*[-*+]\s+\[")


def split_lines(text: str) -> list[str]:
    """Split on LF, CRLF or lone CR; no terminator is kept, no trailing empty line."""
    lines = _NEWLINE.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


@dataclass
class Header:
    title: str | None = None
    date_raw: str | None = None
    date_in_front_matter: bool = False
    attendees: list[str] = field(default_factory=list)
    body_start: int = 0  # index of the first line after front matter


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _split_list(value: str) -> list[str]:
    return [_unquote(part) for part in value.split(",") if _unquote(part)]


def parse_front_matter(lines: list[str]) -> tuple[dict[str, str | list[str]], int] | None:
    """Return (keys, index after the closing ``---``) or None when there is none.

    Subset supported (P-03, D-53): ``key: value``, ``key: [a, b]`` and block
    lists (``key:`` followed by ``- item`` lines). Keys are lower-cased.
    """
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return None
    data: dict[str, str | list[str]] = {}
    i = 1
    while i < end:
        m = _FM_KEY.fullmatch(lines[i].strip()) if not lines[i].startswith((" ", "\t", "-")) else None
        i += 1
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            data[key] = _split_list(value[1:-1])
        elif value == "":
            items: list[str] = []
            while i < end and re.match(r"\s*-\s+", lines[i]):
                items.append(_unquote(re.sub(r"^\s*-\s+", "", lines[i])))
                i += 1
            data[key] = [x for x in items if x]
        else:
            data[key] = _unquote(value)
    return data, end + 1


def parse_header(lines: list[str]) -> Header:
    """Read title, date text and attendees from front matter and/or header lines."""
    header = Header()
    fm = parse_front_matter(lines)
    start = 0
    if fm is not None:
        data, start = fm
        header.body_start = start
        title = data.get("title")
        if isinstance(title, str) and title:
            header.title = title
        date = data.get("date")
        if isinstance(date, str) and date:
            header.date_raw = date
            header.date_in_front_matter = True
        attendees = data.get("attendees")
        if isinstance(attendees, list):
            header.attendees = attendees
        elif isinstance(attendees, str):
            header.attendees = _split_list(attendees)
    for line in lines[start:]:
        if _SECTION.match(line) or _CHECKBOX.match(line):
            break
        if header.title is None and (m := _TITLE.fullmatch(line.strip())):
            header.title = m.group(1).strip() or None
        elif header.date_raw is None and (m := _DATE.fullmatch(line.strip())):
            header.date_raw = m.group(1).strip()
        elif not header.attendees and (m := _ATTENDEES.fullmatch(line.strip())):
            header.attendees = _split_list(m.group(1))
    return header


# --------------------------------------------------------------------------
# Item extraction (ING-019..028)
# --------------------------------------------------------------------------
_CHECKBOX_ITEM = re.compile(r"\s*[-*+]\s+\[([ xX])\]\s*(.*)")
_ACTION_ITEM = re.compile(r"\s*ACTION:\s*(.*)", re.I)
_FENCE = re.compile(r"\s*(```|~~~)")
_TABLE_SEPARATOR_CELL = re.compile(r":?-+:?")


@dataclass
class RawItem:
    """One item line before owner, task and due-date interpretation."""

    line_no: int
    raw_text: str
    form: str            # checkbox | action_line | table_row
    checked: bool
    text: str = ""       # text after the marker (checkbox / ACTION lines)
    owner_cell: str = "" # table rows only
    action_cell: str = ""
    due_cell: str = ""


@dataclass
class ScanResult:
    items: list[RawItem] = field(default_factory=list)
    warnings: list[tuple[int, str]] = field(default_factory=list)  # (line_no, message)


def _strip_comments(line: str, in_comment: bool) -> tuple[str, bool, bool]:
    """Remove HTML comment text from ``line``.

    Returns (visible text, still inside an unclosed comment, saw a comment).
    """
    out: list[str] = []
    pos = 0
    saw = in_comment
    while pos < len(line):
        if in_comment:
            end = line.find("-->", pos)
            if end < 0:
                return "".join(out), True, True
            pos, in_comment = end + 3, False
        else:
            start = line.find("<!--", pos)
            if start < 0:
                out.append(line[pos:])
                break
            out.append(line[pos:start])
            saw = True
            pos, in_comment = start + 4, True
    return "".join(out), in_comment, saw


def _cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [c.strip() for c in inner.split("|")]


def scan_items(lines: list[str], start: int = 0) -> ScanResult:
    """Find item lines from ``lines[start:]``; ignore fenced code, HTML comments, blockquotes."""
    result = ScanResult()
    fence: str | None = None
    fence_line = 0
    in_comment = False
    comment_line = 0
    columns: dict[str, int] | None = None   # Owner/Action/Due column positions while in a table
    for index in range(start, len(lines)):
        line_no = index + 1
        raw = lines[index]
        if fence is not None:
            if raw.lstrip().startswith(fence):
                fence = None
            continue
        was_in_comment = in_comment
        visible, in_comment, saw_comment = _strip_comments(raw, in_comment)
        if in_comment and not was_in_comment:
            comment_line = line_no
        if saw_comment and not visible.strip():
            continue
        text = visible
        m = _FENCE.match(text)
        if m:
            fence, fence_line = m.group(1), line_no
            columns = None
            continue
        if text.lstrip().startswith(">"):
            columns = None
            continue
        if text.lstrip().startswith("|"):
            cells = _cells(text)
            if columns is None:
                lowered = [c.lower() for c in cells]
                if {"owner", "action", "due"} <= set(lowered):
                    columns = {name: lowered.index(name) for name in ("owner", "action", "due")}
                continue
            if all(_TABLE_SEPARATOR_CELL.fullmatch(c) for c in cells if c) and any(cells):
                continue
            pick = lambda name: cells[columns[name]] if columns[name] < len(cells) else ""
            result.items.append(RawItem(
                line_no, raw, "table_row", False,
                owner_cell=pick("owner"), action_cell=pick("action"), due_cell=pick("due"),
            ))
            continue
        columns = None
        m = _CHECKBOX_ITEM.fullmatch(text)
        if m and m.group(2).strip():
            result.items.append(RawItem(line_no, raw, "checkbox", m.group(1) in "xX", text=m.group(2).strip()))
            continue
        m = _ACTION_ITEM.fullmatch(text)
        if m and m.group(1).strip():
            result.items.append(RawItem(line_no, raw, "action_line", False, text=m.group(1).strip()))
    if fence is not None:
        result.warnings.append((fence_line, f"unclosed code fence; the rest of the note was ignored"))
    if in_comment:
        result.warnings.append((comment_line, f"unclosed HTML comment; the rest of the note was ignored"))
    return result
