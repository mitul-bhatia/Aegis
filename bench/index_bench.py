#!/usr/bin/env python3
"""Benchmark the AST-aware structural indexer on a real repository.

The indexer in backend/app/rag/tree_indexer.py builds the architectural map the
Finder agent reads. This script times it on a repository you point it at, so any
speed figure in the README can be reproduced on a named repo instead of guessed.

Usage:
    python bench/index_bench.py                     # benchmark this repo
    python bench/index_bench.py --repo /path/to/repo
    python bench/index_bench.py --repo /path/to/repo --runs 10
    python bench/index_bench.py --repo /path/to/repo --json

The first call in a process includes interpreter warm-up, so it is discarded.
Reported figures are the minimum and median of the timed runs.
"""

import argparse
import json
import os
import platform
import statistics
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from backend.app.rag.tree_indexer import IGNORE_DIRS, index_repository_structure  # noqa: E402

SKIP_FOR_LINE_COUNT = IGNORE_DIRS | {".mypy_cache", ".ruff_cache"}


def repo_size(root_dir):
    """Count Python files and Python lines, so a timing has a denominator."""
    py_files = 0
    py_lines = 0
    all_files = 0
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in SKIP_FOR_LINE_COUNT]
        for name in filenames:
            all_files += 1
            if name.endswith(".py"):
                py_files += 1
                path = os.path.join(dirpath, name)
                try:
                    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                        py_lines += sum(1 for _ in handle)
                except OSError:
                    pass
    return {"python_files": py_files, "python_lines": py_lines, "files": all_files}


def time_indexer(root_dir, runs):
    timings = []
    result = None
    for _ in range(runs):
        started = time.perf_counter()
        result = index_repository_structure(root_dir)
        timings.append((time.perf_counter() - started) * 1000.0)
    return timings, result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=REPO_ROOT, help="repository to index (default: this repo)")
    parser.add_argument("--runs", type=int, default=5, help="timed runs after one warm-up run (default: 5)")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON only")
    args = parser.parse_args()

    root_dir = os.path.abspath(os.path.expanduser(args.repo))
    if not os.path.isdir(root_dir):
        parser.error("not a directory: %s" % root_dir)
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    size = repo_size(root_dir)

    # Warm-up run: excluded from the reported figures.
    index_repository_structure(root_dir)
    timings, result = time_indexer(root_dir, args.runs)

    context_bytes = len(json.dumps(result))
    payload = {
        "repo": root_dir,
        "runs": args.runs,
        "python_files": size["python_files"],
        "python_lines": size["python_lines"],
        "files": size["files"],
        "min_ms": round(min(timings), 1),
        "median_ms": round(statistics.median(timings), 1),
        "max_ms": round(max(timings), 1),
        "all_ms": [round(t, 1) for t in timings],
        "index_payload_kb": round(context_bytes / 1024.0, 1),
        "python": platform.python_version(),
        "platform": platform.platform(),
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return

    print("repo:            %s" % payload["repo"])
    print("size:            %d Python files, %d Python lines, %d files total"
          % (payload["python_files"], payload["python_lines"], payload["files"]))
    print("runs:            %d (plus 1 warm-up)" % payload["runs"])
    print("index time:      min %.1f ms, median %.1f ms, max %.1f ms"
          % (payload["min_ms"], payload["median_ms"], payload["max_ms"]))
    print("index payload:   %.1f KB of JSON (tree, routes, classes, language counts)" % payload["index_payload_kb"])
    print("environment:     Python %s, %s" % (payload["python"], payload["platform"]))


if __name__ == "__main__":
    main()
