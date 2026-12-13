#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): run Ruff on the edited .py file.
Extends (never replaces) the project's own Ruff config. Findings go to stderr + exit 2
so Claude sees and fixes them immediately. Silent when clean or Ruff is missing.

Ruff --extend-select rules resolve by precedence:
  1. PY_REVIEW_RUFF_SELECT / PY_REVIEW_RUFF_SELECT_TESTS env vars
  2. [tool.py-backend-reviewer] ruff-select / ruff-select-tests in pyproject.toml
  3. Hardcoded defaults (E9,F,B,S,ASYNC; E9,F,B,ASYNC in tests)
Rule codes must match ^[A-Z0-9,]+$; invalid input logs a warning to stderr and
falls back to the next source."""
import json, os, re, shutil, subprocess, sys, tomllib

RULE_RE = re.compile(r"^[A-Z0-9,]+$")
DEFAULT_SELECT = "E9,F,B,S,ASYNC"        # skip Bandit noise (S101 etc.) in tests
DEFAULT_SELECT_TESTS = "E9,F,B,ASYNC"


def _valid(code):
    return isinstance(code, str) and bool(RULE_RE.match(code.strip())) and code.strip() == code


def _resolve(env_value, code, warn_key):
    """Validate one candidate rule string; return it, or None (with a warning)."""
    if _valid(code):
        return code.strip()
    if code is not None:
        sys.stderr.write("py-backend-reviewer: ignoring invalid %s=%r (must match ^[A-Z0-9,]+$)\n"
                         % (warn_key, code))
    return None


def resolve_select(is_test, root=None, env=None):
    """Resolve the --extend-select rule string by precedence. Always returns a
    valid rule string (defaults when nothing else is set or all are invalid)."""
    env = os.environ if env is None else env
    root = os.getcwd() if root is None else root
    env_key = "PY_REVIEW_RUFF_SELECT_TESTS" if is_test else "PY_REVIEW_RUFF_SELECT"
    pyproject_key = "ruff-select-tests" if is_test else "ruff-select"
    default = DEFAULT_SELECT_TESTS if is_test else DEFAULT_SELECT

    candidates = [(env_key, env.get(env_key)), ("pyproject.toml", None)]
    for key, value in candidates:
        if key == "pyproject.toml":
            value = _pyproject_ruff_select(root, pyproject_key)
        resolved = _resolve(value, value, key)
        if resolved:
            return resolved
    return default


def _pyproject_ruff_select(root, key):
    path = os.path.join(root, "pyproject.toml")
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return None
    return (data.get("tool", {}).get("py-backend-reviewer", {}) or {}).get(key)


def is_test_file(path):
    parts = {p.lower() for p in os.path.normpath(path).split(os.sep)}
    return bool(parts & {"tests", "test"}) or os.path.basename(path).startswith("test_")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    path = (data.get("tool_input") or {}).get("file_path", "")
    if not path.endswith(".py") or not os.path.isfile(path):
        sys.exit(0)
    ruff = shutil.which("ruff")
    if not ruff:
        sys.exit(0)

    select = resolve_select(is_test_file(path))

    r = subprocess.run([ruff, "check", "--extend-select", select, "--no-fix", "--no-cache",
                        "--output-format", "concise", path], capture_output=True, text=True)
    if r.returncode == 0:
        sys.exit(0)
    out = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    sys.stderr.write("Ruff findings in %s:\n%s\n" % (path, "\n".join(out[:25])
                     + ("\n... (%d more)" % (len(out) - 25) if len(out) > 25 else "")))
    sys.exit(2)


if __name__ == "__main__":
    main()