#!/usr/bin/env python3
"""PreToolUse(Bash): block `git commit` when uncommitted .py changes were not reviewed.
Exit 2 => Claude Code blocks the call and feeds stderr back to Claude.
Bypass: prefix the command with PY_REVIEW_SKIP=1 (or export it)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import repo_root, fingerprint, stamp_path

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
cmd = (data.get("tool_input") or {}).get("command", "")
if not re.search(r"(^|[;&|(]\s*|\s)git\s+(?:-[^\s]+\s+)*commit\b", cmd):
    sys.exit(0)
if "PY_REVIEW_SKIP=1" in cmd or os.environ.get("PY_REVIEW_SKIP") == "1":
    sys.exit(0)

root = repo_root(data.get("cwd") or None)
if not root:
    sys.exit(0)
fp = fingerprint(root)
if not fp:                      # no .py changes
    sys.exit(0)
try:
    stamped = open(stamp_path(root)).read().strip()
except OSError:
    stamped = ""
if fp == stamped:
    sys.exit(0)

sys.stderr.write(
    "Commit blocked by py-backend-reviewer: uncommitted Python changes have not been reviewed "
    "(or changed since the last review). Run /py-backend-reviewer:review-backend, fix or accept "
    "the findings, then retry. To override once, prefix the command with PY_REVIEW_SKIP=1.\n")
sys.exit(2)
