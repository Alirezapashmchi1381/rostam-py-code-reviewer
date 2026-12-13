# Hooks: commit gate and Ruff feedback loop

`hooks/hooks.json` registers two hooks for the plugin:

```json
"PreToolUse":  [{ "matcher": "Bash",
                 "hooks": [{ "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/scripts/commit_gate.py\"", "timeout": 15 }] }],
"PostToolUse": [{ "matcher": "Edit|Write|MultiEdit",
                 "hooks": [{ "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/scripts/ruff_post.py\"", "timeout": 30 }] }]
```

Both scripts communicate through exit codes: exit 2 is the "blocking error" code. For
PreToolUse it stops the tool call and Claude Code feeds the stderr back to the model; for
PostToolUse the tool already ran, and exit 2 surfaces the stderr as feedback
(`docs/improvement.md:262-266`).

## The commit gate

Goal: `git commit` is blocked while uncommitted `.py` changes exist that were not reviewed
(or changed since the last review). The mechanism is a fingerprint compare.

1. **Detection** (`scripts/commit_gate.py:14`): a regex decides whether the Bash command
   contains `git commit`, tolerating flags between `git` and `commit` and chained commands
   (`foo && git commit`, `git -c x commit`). Non-matching commands pass through instantly.
2. **Bypass** (lines 16-17): `PY_REVIEW_SKIP=1` either inline in the command or exported in
   the environment skips the gate for that one commit.
3. **Fingerprint** (`scripts/common.py:22-46`): a SHA-256 over labeled concatenations of
   `git diff HEAD -- *.py` (section `HEAD:`), `git diff --cached -- *.py` (`CACHED:`), and
   `git diff -- *.py` (`WORKTREE:`), followed by sorted `path\0sha256` entries for every
   untracked `.py` file. Because all three diff sections are always included (each labeled),
   a staged-only change, an unstaged-only edit, and a new untracked file each produce a
   distinct, stable fingerprint. The fingerprint is `""` only when there is nothing at all
   to review (`scripts/common.py:42-44`).
4. **Compare** (`scripts/commit_gate.py:19-30`): the fingerprint is compared against the
   content of `<git-dir>/claude-py-review-stamp` (the stamp path from `common.py:15-16`,
   written by `scripts/stamp.py`). Equal means the current state was reviewed: exit 0,
   commit proceeds. Different (or missing) means exit 2 with the message: run
   `/py-backend-reviewer:review-backend`, fix or accept the findings, retry; or override
   once with `PY_REVIEW_SKIP=1`.

The stamp is normally written by Step 5 of the review command
(`commands/review-backend.md:56-59`), which only stamps when no surviving finding reaches
the `--block` severity (default HIGH). Any edit to a `.py` file afterwards changes the
fingerprint and silently re-arms the gate, so the loop is: edit -> (optional review) ->
stamp -> commit. Without git the gate is inert (`scripts/commit_gate.py:19-21`).

## The Ruff feedback loop

Goal: catch lint problems the moment a file is edited, not at review time.

1. The PostToolUse matcher fires after Edit/Write/MultiEdit; `scripts/ruff_post.py` reads
   `tool_input.file_path` from the hook JSON on stdin.
2. It exits silently (0) unless the path is an existing `.py` file and `ruff` is on PATH
   (`scripts/ruff_post.py:72-77`).
3. It runs `ruff check --extend-select <rules> --no-fix --no-cache --output-format concise`
   on that single file (lines 81-82). `--extend-select` extends the project's own Ruff
   config; it never replaces it, so user rules still apply on top.
4. Clean result: exit 0, nothing printed. Findings: the first 25 lines (plus a
   `... (N more)` tail) go to stderr and the script exits 2, so Claude sees the findings
   immediately after its own edit and can fix them in the same session.

### Configurable rule selection

The `--extend-select` rule string is resolved by precedence (`scripts/ruff_post.py:6-11,
33-49`):

1. Environment variables `PY_REVIEW_RUFF_SELECT` (or `PY_REVIEW_RUFF_SELECT_TESTS` for test
   files).
2. `[tool.py-backend-reviewer]` keys `ruff-select` / `ruff-select-tests` in the project's
   `pyproject.toml` (read with stdlib `tomllib`, so this path needs Python 3.11+).
3. Hardcoded defaults: `E9,F,B,S,ASYNC` for normal files, `E9,F,B,ASYNC` for tests
   (`scripts/ruff_post.py:15-16`; the `S` band is dropped in tests to skip Bandit noise such
   as S101 assert usage).

A file counts as a test file if any path segment is `tests` or `test`, or the basename
starts with `test_` (`scripts/ruff_post.py:62-64`). Rule strings must match `^[A-Z0-9,]+$`;
an invalid value logs a warning to stderr naming the rejected source and falls back to the
next source in precedence, ultimately the default, so the hook can never be broken by a bad
config (`scripts/ruff_post.py:19-30`).

Example pyproject.toml override:

```toml
[tool.py-backend-reviewer]
ruff-select = "E9,F,B,ASYNC,UP"
```