#!/usr/bin/env python3
"""Resolve review scope + detect stack. Prints JSON.
Usage: scope.py [staged | branch | <path> ...]   (no args = uncommitted changes)"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import git, repo_root

args = [a for a in sys.argv[1:] if not a.startswith("--")]
root = repo_root() or os.getcwd()
os.chdir(root)
mode, files, diff_cmd = "changes", [], "git diff HEAD -- <file>"

def lines(s): return [l for l in s.splitlines() if l.endswith(".py")]

if args and args[0] == "staged":
    mode, diff_cmd = "staged", "git diff --cached -- <file>"
    files = lines(git("diff", "--cached", "--name-only", "--diff-filter=ACMR"))
elif args and args[0] == "branch":
    base = ""
    for ref in ("origin/main", "origin/master", "main", "master"):
        base = git("merge-base", "HEAD", ref).strip()
        if base: break
    mode, diff_cmd = "branch", f"git diff {base[:12]}...HEAD -- <file>"
    files = lines(git("diff", base, "--name-only", "--diff-filter=ACMR")) if base else []
elif args:
    mode, diff_cmd = "paths", "(no diff: review whole files)"
    for a in args:
        if os.path.isdir(a):
            for d, _, fs in os.walk(a):
                if any(p in d for p in (".venv", "node_modules", "__pycache__", ".git")): continue
                files += [os.path.join(d, f) for f in fs if f.endswith(".py")]
        elif a.endswith(".py"):
            files.append(a)
else:
    files = lines(git("diff", "HEAD", "--name-only", "--diff-filter=ACMR"))
    files += lines(git("ls-files", "-o", "--exclude-standard"))

files = sorted(set(f for f in files if os.path.exists(f)))

# stack detection: dependency files first, imports as fallback
blob = ""
for f in ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "Pipfile", "setup.cfg", "uv.lock"):
    if os.path.exists(f):
        blob += open(f, errors="ignore").read().lower()
for f in files[:60]:
    blob += "\n" + open(f, errors="ignore").read()[:20000]
has = lambda p: bool(re.search(p, blob, re.I))
m = re.search(r"pydantic[^\n]*?([<>=~!]=?\s*)?(\d+)\.", blob)
stack = {
    "flask": has(r"\bflask\b"),
    "fastapi": has(r"\bfastapi\b"),
    "sqlalchemy": has(r"\bsqlalchemy\b"),
    "pydantic": has(r"\bpydantic\b"),
    "pydantic_v2": has(r"model_validate|model_dump|field_validator|pydantic\s*[>=~]=?\s*2"),
    "async_sqlalchemy": has(r"asyncsession|create_async_engine|asyncpg"),
}
def _agentic_config_files():
    out = []
    for name in ("CLAUDE.md", "AGENTS.md", ".mcp.json", "opencode.json", "opencode.jsonc",
                 ".github/copilot-instructions.md"):
        if os.path.isfile(name):
            out.append(name)
    for base in (".claude", ".cursor"):
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
            out += [os.path.join(dirpath, f) for f in filenames]
    return out

claude_md = [p for p in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md") if os.path.isfile(p)]
agentic_files = sorted(set(_agentic_config_files()))
print(json.dumps({"root": root, "mode": mode, "files": files, "diff_cmd": diff_cmd,
                  "stack": stack, "claude_md": claude_md, "agentic_files": agentic_files}, indent=2))
