#!/usr/bin/env python3
"""Append a human-readable entry to AI_log.md (changelog of AI-driven work).
Intended to be run by an agent (or person) after a round of AI-authored changes.

Reads the message from argv, STDIN, or opens the default editor for a rich message.
Creates AI_log.md in the repo root and prepends new entries above older ones.
"""
import os, subprocess, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(__file__))
from common import repo_root

root = repo_root() if (len(sys.argv) > 1 or not sys.stdin.isatty()) else None
if not root:
    root = os.getcwd()
log = os.path.join(root, "AI_log.md")
title = "# AI_log.md — changelog of AI-driven work\n"

msg = ""
if len(sys.argv) > 1:
    msg = " ".join(sys.argv[1:])
elif not sys.stdin.isatty():
    msg = sys.stdin.read().strip()

if not msg:
    msg = input("Changelog message (empty line = save, skip with Ctrl-D):\n") if sys.stdin.isatty() else ""

def git_log_head(n=8):
    r = subprocess.run(["git", "log", "--pretty=format:%h %s", "-n", str(n)],
                       cwd=root, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""

if msg:
    entry = "## %s\n\n%s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M"), msg)
    commits = git_log_head()
    if commits:
        entry += "\n<details><summary>head commits</summary>\n\n```\n%s\n```\n</details>\n" % commits
else:
    print("no message; nothing written"); sys.exit(0)

if os.path.exists(log):
    text = open(log, encoding="utf-8").read()
    body = text.lstrip()
    if body.startswith(title.strip()):
        body = body[len(title.strip()):].lstrip("\n")
    with open(log, "w", encoding="utf-8") as f:
        f.write(title + entry + "\n" + body)
else:
    with open(log, "w", encoding="utf-8") as f:
        f.write(title + entry)

print("appended to", log)
