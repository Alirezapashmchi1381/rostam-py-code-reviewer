# scripts/ - I/O contracts

Every script is stdlib-only Python and is invoked as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>"`.
The commands and hooks pass and read data through argv, stdin JSON, stdout JSON, and exit codes.

## common.py - shared git helpers (`scripts/common.py`)

Library module, not a CLI. Exports (`scripts/common.py:4-46`):

- `git(*args)` - run git, return stdout, empty string on failure.
- `repo_root()` / `git_dir(root)` - repo top level and git directory (resolved to an absolute
  path).
- `stamp_path(root)` - `<git-dir>/claude-py-review-stamp`, where the reviewed fingerprint is
  stored (inside the git dir, so it is never part of the tree).
- `untracked_py(root)` - untracked `.py` files via `git ls-files -o --exclude-standard`.
- `fingerprint(root)` - deterministic SHA-256 over every uncommitted `.py` change: labeled
  sections `HEAD:` (`git diff HEAD`), `CACHED:` (`git diff --cached`), `WORKTREE:`
  (`git diff`), plus sorted `path\0sha256` entries for untracked `.py` files. Returns `""`
  only when all three diffs are empty AND nothing is untracked (`scripts/common.py:42-44`),
  so staged-only, unstaged-only, and untracked states each produce a stable, distinct value.

## scope.py - scope resolution + stack detection (`scripts/scope.py`)

CLI: `scope.py [staged | branch | <path> ...]` (no args = uncommitted changes). Prints one
JSON object: `root`, `mode`, `files`, `diff_cmd`, `stack`, `claude_md`, `agentic_files`
(`scripts/scope.py:73-74`).

- Modes: `staged` uses `git diff --cached`; `branch` diffs against the first working merge
  base among origin/main, origin/master, main, master (`scripts/scope.py:18-24`); `paths`
  reviews whole files with no diff (directories walked, skipping `.venv`, `node_modules`,
  `__pycache__`, `.git`); the default uses `git diff HEAD` plus untracked files.
- Stack detection: concatenates dependency files (pyproject.toml, requirements*.txt,
  Pipfile, setup.cfg, uv.lock) with the first 60 files (20 KB each) and regex-matches for
  flask, fastapi, sqlalchemy, pydantic, pydantic_v2 (`model_validate|model_dump|
  field_validator|pydantic 2`), and async_sqlalchemy (`scripts/scope.py:40-56`).
- `agentic_files` collects CLAUDE.md, AGENTS.md, .mcp.json, opencode.json(c),
  .github/copilot-instructions.md, and everything under `.claude/` and `.cursor/`
  (`scripts/scope.py:57-69`).
- Outside a git repo, `repo_root()` returns empty and the script falls back to `os.getcwd()`
  (`scripts/scope.py:9`); only `paths` mode finds files there.

## dedupe.py - deterministic deduper (`scripts/dedupe.py`)

CLI: reads JSON lines on stdin, writes deduplicated JSON lines on stdout. Validation rules,
severity ranking, and clustering are documented in dedupe-and-verification.md; malformed
lines are reported on stderr and skipped so the pipeline never crashes.

## ruff_post.py - per-edit Ruff feedback (`scripts/ruff_post.py`)

Hook script for PostToolUse(Edit|Write|MultiEdit). Input: Claude Code hook JSON on stdin; it
reads `tool_input.file_path` and exits 0 unless that path is an existing `.py` file and `ruff`
is on PATH (`scripts/ruff_post.py:67-77`). It then runs
`ruff check --extend-select <rules> --no-fix --no-cache --output-format concise <file>`
(line 81). Clean (or missing Ruff): exit 0, silent. Findings: first 25 lines plus a
"... (N more)" tail go to stderr and the script exits 2, so Claude sees and fixes them
immediately. Rule selection is configurable; see hooks.md.

## commit_gate.py - review-gated commits (`scripts/commit_gate.py`)

Hook script for PreToolUse(Bash). Input: hook JSON on stdin; it reads `tool_input.command`
and `cwd`. Logic (`scripts/commit_gate.py:13-36`):

1. Ignore anything that is not a `git commit` invocation (regex at line 14 also matches
   chained commands like `cd x && git commit`).
2. Honor the one-shot bypass: `PY_REVIEW_SKIP=1` in the command or in the environment.
3. Compute `fingerprint(root)`; empty fingerprint (no `.py` changes) exits 0.
4. If the fingerprint equals the stored stamp, exit 0; otherwise write guidance to stderr
   and exit 2, which blocks the tool call and feeds the message back to Claude.

## log.py - AI_log.md change log (`scripts/log.py`)

CLI: `log.py "<message>"`, or the message on STDIN, or the default editor when interactive
(`scripts/log.py:19-26`). Prepend semantics: new entries go directly under the fixed
`# AI_log.md` title, above older entries, each with a `YYYY-MM-DD HH:MM` heading and (when in
a git repo) a collapsible block with the last 8 commits (`scripts/log.py:28-37`). Creates
the file if missing; outside a git repo it falls back to the current directory
(`scripts/log.py:13-15`). Prints `appended to <path>` on success, or writes nothing if the
message is empty.

## stamp.py - record the reviewed state (`scripts/stamp.py`)

CLI with no arguments. Computes `fingerprint(root)` and writes it to `stamp_path(root)`;
prints `stamped`, or `nothing to stamp (no uncommitted .py changes)` when the fingerprint is
empty, or `not a git repo` and exits 0 when there is no repo (`scripts/stamp.py:6-11`).
Together with commit_gate.py this forms the fingerprint-compare loop; see hooks.md.

## tests/ - pytest suite

`tests/` mirrors the scripts one file each: `test_common.py`, `test_scope.py`,
`test_dedupe.py`, `test_ruff_post.py`, `test_commit_gate.py`, `test_log.py`, `test_stamp.py`,
plus a `conftest.py` with shared fixtures. Per `docs/improvement.md:63-65` the suite covers
every script (50 tests as of the P1-P7 implementation) and runs with `python3 -m pytest tests/`.