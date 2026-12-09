"""
Suite D: her memory architecture under attack (`python -m benchmarks memory`).

Runs tests/memory_battery/test_suite_d.py, which probes every memory rule on
a synthetic world of invented people (no model calls, never her store), and
turns its scorecard into a results file and a page:

    docs/benchmarks/results/<stamp>-memory.json
    docs/benchmarks/memory.md   (every run, newest first)

A miss is reported as a miss, including the known findings the suite marks
xfail: the page shows the counts, not the test outcome.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
RESULTS_DIR = REPO / "docs" / "benchmarks" / "results"
PAGE = REPO / "docs" / "benchmarks" / "memory.md"
SUITE = "tests/memory_battery/test_suite_d.py"


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def run(results_dir: Path = RESULTS_DIR) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "card.json"
        env = dict(os.environ, BENCH_MEMORY_OUT=str(out))
        proc = subprocess.run([sys.executable, "-m", "pytest", SUITE, "-q", "-p", "no:cacheprovider"],
                              cwd=BACKEND, env=env, capture_output=True, text=True)
        if not out.exists():
            raise RuntimeError(f"the suite wrote no scorecard:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
        card = json.loads(out.read_text())
    now = datetime.now(timezone.utc)
    result = {
        "suite": "D (memory architecture under attack)",
        "when": now.isoformat(timespec="seconds"),
        "commit": _commit(),
        "pytest_exit": proc.returncode,
        "pytest_summary": (proc.stdout.strip().splitlines() or [""])[-1].strip("= "),
        "categories": card,
        "probes": sum(c["probes"] for c in card.values()),
        "misses": sum(c["misses"] for c in card.values()),
    }
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"{now:%Y%m%dT%H%M%SZ}-memory.json"
    path.write_text(json.dumps(result, indent=1))
    return path


def render(results_dir: Path = RESULTS_DIR) -> str:
    runs = sorted(results_dir.glob("*-memory.json"), reverse=True)
    lines = [
        "# Suite D: her memory architecture under attack",
        "",
        "Every memory rule, probed many times on a synthetic world of invented people "
        "(`backend/tests/memory_battery/`). No model calls and never her store. A miss is "
        "counted whether or not it is a known finding. Plan: \"Cass benchmarks: demonstrating "
        "what the architecture does\", suite D. Regenerate with `python -m benchmarks memory`.",
        "",
    ]
    for i, p in enumerate(runs):
        r = json.loads(p.read_text())
        lines += [f"## {r['when'][:16].replace('T', ' ')} UTC, commit {r['commit']}"
                  + (" (latest)" if i == 0 else ""), "",
                  f"{r['misses']} {'miss' if r['misses'] == 1 else 'misses'} in {r['probes']} probes. pytest: {r['pytest_summary']}", "",
                  "| Rule | Probes | Misses | Example miss |", "| --- | --- | --- | --- |"]
        for name, c in r["categories"].items():
            ex = (c["examples"][0] if c["examples"] else "").replace("|", "\\|")
            lines.append(f"| {name} | {c['probes']} | {c['misses']} | {ex} |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    path = run()
    PAGE.write_text(render())
    r = json.loads(path.read_text())
    print(f"{r['misses']} misses in {r['probes']} probes ({r['pytest_summary']})")
    print(f"Results: {path}\nPage: {PAGE}")
    return 0
