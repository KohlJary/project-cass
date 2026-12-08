#!/usr/bin/env python3
"""
The wiring map: what the vessel's subsystems say to each other, read out of the code.

    python scripts/wiring_map.py            # rewrite docs/wiring/map.json and map.md
    python scripts/wiring_map.py --check    # exit 1 if either is stale (CI runs this)
    python scripts/wiring_map.py --root DIR --json-out FILE   # map another tree (an old commit)

Kohl, 2026-12-03: the codebase is too big for one brain, and a map is only useful if it
stays true. So this one is generated, committed, and checked in CI like a lockfile: a PR
that changes the wiring has to carry the new map.

It reads the source with `ast` (standard library only, nothing is imported or run) and
records only what the code names literally:

  events   emit_event("x") / _emit_event("x") / StateDelta(event="x")  -> who emits x
           subscribe("x", ...)                                         -> who listens for x
  state    StateDelta(emotional_delta={"curiosity": ...}, ...)          -> who writes emotional.curiosity
           .read_state() / .get_context_snapshot()                      -> who reads the workspace
  tables   SQL in string literals: INSERT INTO / UPDATE / DELETE FROM / REPLACE INTO -> writes,
           FROM / JOIN -> reads, for the tables schema.py creates
  data     DATA_DIR / "x", data_dir / "x"                               -> who uses DATA_DIR/x

Anything it can't resolve (an event name held in a variable, say) goes in `unresolved`
with its file and line, so a gap is visible instead of silently missing.

It takes --root so it can run on any checkout, including old commits, for a history of the
wiring. It must not depend on today's code shapes existing: a tree with no state bus just
maps to fewer things.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
OUT_DIR = BACKEND / "docs" / "wiring"
SKIP_DIRS = {"tests", "venv", ".venv", "__pycache__", "node_modules", "data", "testing"}

EMIT_METHOD = re.compile(r"^_?emit(_\w+)?_event$")   # emit_event, _emit_event, _emit_goal_event, ...
SUBSCRIBE_METHODS = {"subscribe"}
READ_METHODS = {"read_state", "get_context_snapshot"}
DATA_NAMES = {"DATA_DIR", "data_dir", "_data_dir", "DATA_ROOT", "data_root"}

CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"`]?(\w+)", re.I)
SQL_WRITE = re.compile(r"\b(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+[\"`]?(\w+)", re.I)
SQL_READ = re.compile(r"\b(?:FROM|JOIN)\s+[\"`]?(\w+)", re.I)
SQL_HINT = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|REPLACE)\b", re.I)


def module_name(path: Path, root: Path) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = [p for p in rel.parts if p != "__init__"]
    return ".".join(parts) or "__init__"


def subsystem(module: str) -> str:
    return module.split(".")[0]


def source_files(root: Path, suffix: str):
    """Files under root with this suffix, minus SKIP_DIRS. In a git checkout only tracked
    files count, so a local scratch file can't make this machine's map differ from CI's."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", f"*{suffix}"],
                           capture_output=True, text=True, timeout=30)
        paths = [root / f for f in r.stdout.split("\0") if f] if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        paths = None
    if paths is None:
        paths = list(root.rglob(f"*{suffix}"))
    for p in sorted(paths):
        if p.resolve() == Path(__file__).resolve():
            continue  # its own patterns aren't wiring, and tracked-or-not would change the map
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            yield p


def python_files(root: Path):
    return source_files(root, ".py")


def known_tables(root: Path) -> set[str]:
    schema = root / "database" / "schema.py"
    try:
        return set(CREATE_TABLE.findall(schema.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return set()


def _str(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _callee(node: ast.Call) -> str | None:
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None


def _name_of(node) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _strings(node) -> list[str]:
    """Literal string pieces in an expression (plain constants and f-string parts)."""
    out = []
    for n in ast.walk(node):
        s = _str(n)
        if s is not None:
            out.append(s)
    return out


class Visitor(ast.NodeVisitor):
    def __init__(self, module: str, rel: str, tables: set[str], m: dict):
        self.module, self.rel, self.tables, self.m = module, rel, tables, m
        self.params: set[str] = set()
        self.assigned: dict[str, list[str]] = {}
        self.module_consts: dict[str, list[str]] = {}
        self.depth = 0

    in_function = False

    def visit_FunctionDef(self, node):
        outer, self.in_function = self.in_function, True
        saved, self.params = self.params, {a.arg for a in node.args.args + node.args.kwonlyargs}
        saved_assign, self.assigned = self.assigned, dict(self.module_consts)
        self.generic_visit(node)
        self.params, self.assigned = saved, saved_assign
        self.in_function = outer

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Assign(self, node: ast.Assign):
        vals = self.literal(node.value)
        for t in node.targets:
            if isinstance(t, ast.Name):
                if vals:
                    self.assigned[t.id] = vals
                    if self.params == set() and not self.in_function:
                        self.module_consts[t.id] = vals
                else:
                    self.assigned.pop(t.id, None)
        self.generic_visit(node)

    def literal(self, node) -> list[str]:
        """The string(s) an expression can be: a constant, either arm of `a if c else b`,
        or a local name last assigned one of those in the same function."""
        s = _str(node)
        if s is not None:
            return [s]
        if isinstance(node, ast.IfExp):
            a, b = self.literal(node.body), self.literal(node.orelse)
            return a + b if a and b else []
        if isinstance(node, ast.Name):
            return list(self.assigned.get(node.id, []))
        return []

    def forwarded(self, node) -> bool:
        """A wrapper passing its own parameter through: its callers name the event."""
        return isinstance(node, ast.Name) and node.id in self.params

    def gap(self, node, what: str):
        self.m["unresolved"].append({"where": f"{self.rel}:{node.lineno}", "what": what})

    def visit_Call(self, node: ast.Call):
        name = _callee(node)
        first = node.args[0] if node.args else None
        if name and EMIT_METHOD.match(name) and first is not None:
            evs = next((v for v in (self.literal(a) for a in node.args[:2]) if v), [])
            for ev in evs:
                self.m["events"][ev]["emitted_by"].add(self.module)
            if not evs and not any(self.forwarded(a) for a in node.args[:2]):
                self.gap(node, f"{name}() with a computed event name")
        elif name in SUBSCRIBE_METHODS and first is not None and len(node.args) >= 2:
            evs = self.literal(first)
            for ev in evs:
                self.m["events"][ev]["heard_by"].add(self.module)
            if not evs:
                self.gap(node, "subscribe() with a computed event name")
        elif name == "get_recent_events":
            self.m["event_log_readers"].add(self.module)
        elif name in READ_METHODS:
            self.m["workspace_readers"].add(self.module)
        elif name == "StateDelta":
            self._delta(node)
        self.generic_visit(node)

    def _delta(self, node: ast.Call):
        for kw in node.keywords:
            if kw.arg == "event":
                evs = self.literal(kw.value)
                for ev in evs:
                    self.m["events"][ev]["emitted_by"].add(self.module)
                if evs or self.forwarded(kw.value):
                    pass
                elif not (isinstance(kw.value, ast.Constant) and kw.value.value is None):
                    self.gap(node, "StateDelta(event=...) with a computed event name")
            elif kw.arg and kw.arg.endswith("_delta"):
                area = kw.arg[: -len("_delta")]
                if isinstance(kw.value, ast.Dict):
                    for k in kw.value.keys:
                        key = _str(k) if k is not None else None
                        if key is not None:
                            self.m["state_writes"][f"{area}.{key}"].add(self.module)
                        else:
                            self.gap(node, f"StateDelta({kw.arg}=...) with a computed key")
                elif not (isinstance(kw.value, ast.Constant) and kw.value.value is None):
                    self.m["state_writes"][f"{area}.*"].add(self.module)
                    self.gap(node, f"StateDelta({kw.arg}=...) built elsewhere")

    def visit_BinOp(self, node: ast.BinOp):
        if isinstance(node.op, ast.Div) and _name_of(node.left) in DATA_NAMES:
            seg = _str(node.right)
            if seg is not None:
                self.m["data_dirs"][seg.split("/")[0]].add(self.module)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant):
        if isinstance(node.value, str):
            self.m["strings"][node.value].add(self.module)
            self._sql(node.value)

    def visit_JoinedStr(self, node: ast.JoinedStr):
        self._sql("".join(_strings(node)))
        self.generic_visit(node)

    def _sql(self, s: str):
        if not SQL_HINT.search(s):
            return
        writes = {t for t in SQL_WRITE.findall(s) if t in self.tables}
        for t in writes:
            self.m["tables"][t]["written_by"].add(self.module)
        for t in SQL_READ.findall(s):
            if t in self.tables and t not in writes or (t in self.tables and "SELECT" in s.upper()):
                self.m["tables"][t]["read_by"].add(self.module)


def build(root: Path) -> dict:
    tables = known_tables(root)
    m = {
        "events": defaultdict(lambda: {"emitted_by": set(), "heard_by": set()}),
        "state_writes": defaultdict(set),
        "workspace_readers": set(),
        "event_log_readers": set(),
        "tables": defaultdict(lambda: {"read_by": set(), "written_by": set()}),
        "data_dirs": defaultdict(set),
        "unresolved": [],
        "unparsed": [],
        "strings": defaultdict(set),
    }
    for path in python_files(root):
        rel = str(path.relative_to(root))
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=rel)
        except (SyntaxError, ValueError):
            m["unparsed"].append(rel)
            continue
        Visitor(module_name(path, root), rel, tables, m).visit(tree)
    # Config files count too: Thymos hears "*" and picks events out of thymos_config.json.
    for path in source_files(root, ".json"):
        rel = path.relative_to(root)
        if rel.parts[:2] == ("docs", "wiring"):
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stack = [doc]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                for k, v in x.items():
                    m["strings"][k].add(str(rel))
                    stack.append(v)
            elif isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, str):
                m["strings"][x].add(str(rel))
    # Modules that name an event without sending or subscribing to it: a mapping table
    # (Thymos turning events into needs), a filter, a dashboard. Weaker than a subscribe,
    # but it's how a "*" listener tells events apart, so it's shown.
    for ev, v in m["events"].items():
        named = m["strings"].get(ev, set()) if ev != "*" else set()
        v["mentioned_by"] = named - v["emitted_by"] - v["heard_by"]
    return normalize(m)


def normalize(m: dict) -> dict:
    def s(x):
        return sorted(x)
    return {
        "events": {k: {kk: s(vv) for kk, vv in v.items()} for k, v in sorted(m["events"].items())},
        "state_writes": {k: s(v) for k, v in sorted(m["state_writes"].items())},
        "workspace_readers": s(m["workspace_readers"]),
        "event_log_readers": s(m["event_log_readers"]),
        "tables": {k: {kk: s(vv) for kk, vv in v.items()} for k, v in sorted(m["tables"].items())},
        "data_dirs": {k: s(v) for k, v in sorted(m["data_dirs"].items())},
        "unresolved": sorted(m["unresolved"], key=lambda u: (u["where"], u["what"])),
        "unparsed": s(m["unparsed"]),
    }


def render_md(m: dict) -> str:
    ev = m["events"]
    wild = ev.get("*", {}).get("heard_by", [])
    unheard = [k for k, v in ev.items() if v["emitted_by"] and not v["heard_by"] and not v["mentioned_by"]]
    unsent = [k for k, v in ev.items() if v["heard_by"] and not v["emitted_by"]]
    wired = [k for k, v in ev.items() if v["emitted_by"] and v["heard_by"]]
    L = ["# The vessel's wiring",
         "",
         "*Generated by `backend/scripts/wiring_map.py` from the code; CI fails if it's stale. "
         "Don't edit by hand. It records only what the code names literally; see Unresolved.*",
         "",
         f"{len(ev)} events ({len(wired)} with both a sender and a listener), "
         f"{len(m['state_writes'])} workspace fields written, {len(m['workspace_readers'])} workspace readers, "
         f"{len(m['tables'])} tables touched, {len(m['data_dirs'])} DATA_DIR folders, "
         f"{len(m['unresolved'])} unresolved.",
         "",
         "## Events on the state bus", "",
         (f"Every event also reaches the `*` listener in {', '.join(wild)}. " if wild else "")
         + "*Named by* is a module that has the event's name as a string without subscribing "
           "(a mapping table, a filter): weaker evidence than a subscribe.", "",
         "| Event | Sent by | Heard by | Named by |", "|---|---|---|---|"]
    for k, v in ev.items():
        L.append(f"| `{k}` | {', '.join(v['emitted_by']) or '—'} | {', '.join(v['heard_by']) or '—'} "
                 f"| {', '.join(v['mentioned_by']) or '—'} |")
    L += ["", "Every event is also written to the bus's event log, which these read back "
          "(`get_recent_events`): " + (", ".join(m["event_log_readers"]) or "none")]
    L += ["", f"**Sent, and no module subscribes to or names it ({len(unheard)}):** " + (", ".join(f"`{k}`" for k in unheard) or "none"),
          "", f"**Listened for, never sent ({len(unsent)}):** " + (", ".join(f"`{k}`" for k in unsent) or "none"),
          "", "## Workspace fields written (StateDelta)", "", "| Field | Written by |", "|---|---|"]
    L += [f"| `{k}` | {', '.join(v)} |" for k, v in m["state_writes"].items()]
    L += ["", "**Read the whole workspace:** " + ", ".join(m["workspace_readers"]),
          "", "## Tables", "", "| Table | Written by | Read by |", "|---|---|---|"]
    L += [f"| `{k}` | {', '.join(v['written_by']) or '—'} | {', '.join(v['read_by']) or '—'} |"
          for k, v in m["tables"].items()]
    L += ["", "## DATA_DIR folders", "", "| Folder | Used by |", "|---|---|"]
    L += [f"| `{k}/` | {', '.join(v)} |" for k, v in m["data_dirs"].items()]
    L += ["", "## Unresolved", "", "Places the map can't read literally:", ""]
    L += [f"- `{u['where']}`: {u['what']}" for u in m["unresolved"]] or ["- none"]
    if m["unparsed"]:
        L += ["", "Files that didn't parse: " + ", ".join(f"`{f}`" for f in m["unparsed"])]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").strip().splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed map is stale")
    ap.add_argument("--root", type=Path, default=BACKEND, help="backend directory to map")
    ap.add_argument("--json-out", type=Path, help="write the JSON here instead of docs/wiring")
    a = ap.parse_args(argv)
    m = build(a.root.resolve())
    js = json.dumps(m, indent=1, sort_keys=True) + "\n"
    if a.json_out:
        a.json_out.write_text(js)
        return 0
    md = render_md(m)
    files = {OUT_DIR / "map.json": js, OUT_DIR / "map.md": md}
    if a.check:
        stale = [p.name for p, text in files.items() if not p.exists() or p.read_text() != text]
        if stale:
            print(f"wiring map is stale ({', '.join(stale)}): run python scripts/wiring_map.py", file=sys.stderr)
            return 1
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, text in files.items():
        p.write_text(text)
    print(f"{len(m['events'])} events, {len(m['tables'])} tables, {len(m['data_dirs'])} folders, "
          f"{len(m['unresolved'])} unresolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
