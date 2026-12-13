"""Shared helpers (stdlib only, Python 3.8+)."""
import hashlib, os, subprocess

def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""

def repo_root(cwd=None):
    return git("rev-parse", "--show-toplevel", cwd=cwd).strip()

def git_dir(root):
    d = git("rev-parse", "--git-dir", cwd=root).strip()
    return d if os.path.isabs(d) else os.path.join(root, d)

def stamp_path(root):
    return os.path.join(git_dir(root), "claude-py-review-stamp")

def untracked_py(root):
    out = git("ls-files", "-o", "--exclude-standard", "--", "*.py", cwd=root)
    return [l for l in out.splitlines() if l]

def fingerprint(root):
    """Deterministic hash of every uncommitted .py change.

    Concatenates labeled sections - HEAD (committed-vs-worktree diff), CACHED
    (staged diff), WORKTREE (unstaged diff) - plus sorted SHA-256 hashes of
    untracked .py files, so staged-only, unstaged-only, and untracked changes
    each produce a stable, distinct fingerprint.
    Returns '' when there is nothing to review."""
    parts = [
        "HEAD:" + git("diff", "HEAD", "--", "*.py", cwd=root),
        "CACHED:" + git("diff", "--cached", "--", "*.py", cwd=root),
        "WORKTREE:" + git("diff", "--", "*.py", cwd=root),
    ]
    untracked = sorted(untracked_py(root))
    for rel in untracked:
        try:
            with open(os.path.join(root, rel), "rb") as f:
                parts.append(rel + "\0" + hashlib.sha256(f.read()).hexdigest())
        except OSError:
            pass
    # Nothing to review only when every diff section is empty and no .py file is untracked.
    if not any(p.split(":", 1)[1] for p in parts[:3]) and not untracked:
        return ""
    blob = "\n".join(parts)
    return hashlib.sha256(blob.encode()).hexdigest()
