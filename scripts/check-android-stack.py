#!/usr/bin/env python3
"""Audit Luminex's Android recursive-search stack from compiler .su output."""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--stack-usage", type=Path, required=True,
                    help="compiler-generated search.cpp .su file")
args = parser.parse_args()
stack_file = args.stack_usage
if not stack_file.is_file():
    raise SystemExit(f"missing compiler stack-usage file: {stack_file}")

# GCC/Clang .su records have: function<TAB>bytes<TAB>static|dynamic,bounded.
records: list[tuple[str, int, str]] = []
for raw in stack_file.read_text(errors="replace").splitlines():
    fields = raw.split("\t")
    if len(fields) < 2:
        continue
    match = re.match(r"\s*(\d+)", fields[1])
    if not match:
        continue
    usage = int(match.group(1))
    status = fields[2].strip() if len(fields) > 2 else "unknown"
    records.append((fields[0], usage, status))

if not records:
    raise SystemExit("no parseable stack usage records found")

source_lines = (ROOT / "src/search.cpp").read_text().splitlines()
qsearch_start = next((i + 1 for i, line in enumerate(source_lines)
                      if re.search(r"\bValue\s+qsearch\s*\(", line)), None)
worker_start = next((i + 1 for i, line in enumerate(source_lines)
                     if re.search(r"\bsearch_worker\s*\(", line) and "static Value" in line), None)
if qsearch_start is None or worker_start is None or worker_start <= qsearch_start:
    raise SystemExit("could not locate qsearch/search_worker source ranges")

def source_line(name: str) -> int | None:
    match = re.search(r"search\.cpp:(\d+):", name)
    return int(match.group(1)) if match else None

# GCC can emit an opaque '0(...)' name for qsearch in .su, so identify that
# frame by its source line. Include both recursively called functions.
recursive = []
for name, size, status in records:
    line = source_line(name)
    if "search_worker" in name or (line is not None and qsearch_start <= line < worker_start):
        recursive.append((name, size, status))
if not recursive:
    raise SystemExit("could not find qsearch/search_worker frames in .su output")

search_entry = []
for name, size, status in records:
    line = source_line(name)
    if (re.search(r"\bluminex::search\s*\(", name)
            or "_ZN7luminex6search" in name
            or (line is not None and "Move luminex::search" in name)):
        search_entry.append((name, size, status))

max_ply_match = re.search(r"constexpr\s+int\s+MAX_PLY\s*=\s*(\d+)",
                           (ROOT / "src/types.h").read_text())
if not max_ply_match:
    raise SystemExit("could not read MAX_PLY from src/types.h")
max_ply = int(max_ply_match.group(1))

android_stack_match = re.search(
    r"#if\s+defined\(__ANDROID__\)(.*?)#else",
    (ROOT / "src/thread.h").read_text(), re.S)
if not android_stack_match:
    raise SystemExit("Android SEARCH_THREAD_STACK conditional is missing")
stack_match = re.search(
    r"SEARCH_THREAD_STACK\s*=\s*std::size_t\((\d+)\)\s*\*\s*1024\s*\*\s*1024",
    android_stack_match.group(1))
if not stack_match:
    raise SystemExit("could not parse Android SEARCH_THREAD_STACK")
stack_budget = int(stack_match.group(1)) * 1024 * 1024

worker_frame = max(size for _, size, _ in recursive)
entry_frame = max((size for _, size, _ in search_entry), default=0)
# SearchWorker is recursively called through at most MAX_PLY plies. Include
# six extra frames used by the search arrays, the large top-level search frame,
# a 256 KiB allowance for the by-value Position/call chain, and 1 MiB headroom
# for libc++/pthread/other non-recursive calls. Dynamic,bounded entries use
# their compiler-reported fixed upper bound; unbounded frames are rejected.
if any("dynamic,unbounded" in status for _, _, status in records):
    bad = [name for name, _, status in records if "dynamic,unbounded" in status]
    raise SystemExit("unbounded dynamic stack allocation found: " + "; ".join(bad[:8]))
frames = max_ply + 6
estimate = worker_frame * frames + entry_frame + 256 * 1024 + 1024 * 1024
print("Recursive search frames:")
for name, size, status in recursive:
    print(f"  {size:,} bytes ({status}): {name}")
print(f"Maximum recursive frame: {worker_frame:,} bytes")
print(f"Compiler luminex::search entry frame: {entry_frame:,} bytes")
print(f"Maximum search ply: {max_ply} (+6 safety frames)")
print(f"Conservative recursive stack estimate: {estimate:,} bytes")
print(f"Android worker stack: {stack_budget:,} bytes")
if estimate >= stack_budget:
    raise SystemExit("Android search stack estimate exceeds configured pthread stack")
print("PASS: compiler-measured search frames fit the Android pthread stack with headroom")
