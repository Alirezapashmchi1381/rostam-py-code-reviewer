# py-backend-reviewer v2.1.0

Diff-scoped, multi-agent Flask/FastAPI reviewer for Claude Code.

## Install

### Local / user scope (recommended)
The folder is a plugin marketplace. For development, install from the local
directory into your user scope so it applies to every project:

```bash
# validate the plugin first (optional but recommended)
claude plugin validate .

# install from the local directory marketplace at user scope
claude plugin install py-backend-reviewer \
  --marketplace /path/to/py-backend-reviewer-v2 \
  --scope user
```

It is registered in `~/.claude/plugins/installed_plugins.json` under the id
`py-backend-reviewer@py-backend-reviewer` and shows as enabled in
`claude plugin list`.

### From a published marketplace
Once the marketplace is hosted at `owner/repo`:

```bash
/plugin install py-backend-reviewer --marketplace owner/repo
```

### One-off session (no install)
Load it for just this session without touching user config:

```bash
claude --plugin-dir ./py-backend-reviewer
```

### Optional companion for full PR reviews
```bash
/plugin install code-review@claude-plugins-official
```

## Use

Run `/py-backend-reviewer:review-backend` from inside the project you want to review. With no arguments it reviews your **uncommitted changes**:

```
/py-backend-reviewer:review-backend                 # uncommitted changes (default)
```

### What to pass (scope, first argument)
| Argument | Reviews |
|---|---|
| *(nothing)* | uncommitted changes (staged + unstaged + untracked `.py` files) |
| `staged` | only files added to the git index (`git add`-ed) |
| `branch` | everything changed on the current branch vs its base |
| `path ...` | whole-file review of a directory or files, e.g. `app/api` or `app/api/users.py` |

### Options
| Flag | Default | Meaning |
|---|---|---|
| `--threshold N` | `80` | minimum confidence score (0-100) a finding must reach to be reported. Raise it (`--threshold 90`) for fewer, higher-certainty findings; lower it (`--threshold 60`) to see more, possibly noisier, candidates. |
| `--block LEVEL` | `HIGH` | if any surviving finding is at or above this severity, the commit gate is NOT unlocked (`stamp.py` is skipped). Use `--block MEDIUM` to make the gate stricter, `--block CRITICAL` to make it looser. |

Combine them: `--threshold 85 --block MEDIUM`.

### Examples
```
/py-backend-reviewer:review-backend                 # quick check before committing
/py-backend-reviewer:review-backend staged          # only what you staged
/py-backend-reviewer:review-backend branch --threshold 85
/py-backend-reviewer:review-backend app/api         # whole directory, not just the diff
/py-backend-reviewer:review-backend app/api/users.py --threshold 90
/py-backend-reviewer:review-backend --block MEDIUM  # stricter commit gate
```

### Reading the output
- Every review writes its **full report to `code-review/review-YYYYMMDD-HHMMSS.md`** (UTC timestamp) at the repo root. The folder is created if missing; reports accumulate there so you keep history of past reviews.
- The chat gets only a short summary (survivor counts per severity) plus the report file path. Open the markdown file for the details: each finding is `file:line | score | category` with a root cause and a minimal patch.
- If nothing survives the threshold you get a short pass line (`N candidates, M filtered`) in chat, and a pass report is still written to `code-review/`.
- When the review passes below `--block` severity, the stamp is stored and `git commit` is allowed for the current `.py` fingerprint. Any later `.py` edit re-arms the gate (override once with `PY_REVIEW_SKIP=1 git commit ...`).
- Each review round is appended to `AI_log.md` at the repo root.

Full flag reference, per-flag examples, and troubleshooting: [docs/flags-guide.md](docs/flags-guide.md)

### Notes and limits
- Works best on git repositories; the `path` mode does not need git, but diff modes (`staged`, `branch`) do. The commit gate and stamp only apply to `.py` changes inside a git repo.
- Stack is auto-detected (Flask / FastAPI / SQLAlchemy / Pydantic v2 / async SQLAlchemy); the matching auditor agents and skills load automatically.
- Reviews with more than 25 files are split into groups of ~10 and audited in parallel automatically; each group runs the same three qualified auditors (`py-backend-reviewer:agentic-tools-auditor`, `py-backend-reviewer:flask-fastapi-auditor`, `py-backend-reviewer:security-db-auditor`), and each file batch then goes to `py-backend-reviewer:confidence-verifier`.

## What it does
1. `scope.py` resolves files/diff, detects Flask / FastAPI / SQLAlchemy / Pydantic v2, and locates agentic config (CLAUDE.md / AGENTS.md / opencode.json / .claude/ / .mcp.json) (no LLM tokens spent).
2. `py-backend-reviewer:agentic-tools-auditor` (CLAUDE.md / AGENTS.md / agent tooling config) runs in parallel with `py-backend-reviewer:flask-fastapi-auditor` + `py-backend-reviewer:security-db-auditor`, all diff-scoped, JSON-lines output.
3. Findings are deduped, then `py-backend-reviewer:confidence-verifier` runs once per file batch (not once per finding) and scores 0-100.
4. Findings below the threshold, pre-existing in diff modes, or score >= 80 without a `file:line` evidence citation are dropped; the rest are reported by severity with patches.
5. If no CRITICAL/HIGH survives, `stamp.py` stores a fingerprint of the uncommitted `.py` changes.
6. `log.py` appends each review round to `AI_log.md` (repo root), the running changelog of AI-driven work.

## Hooks
- **PreToolUse (Bash)**: `git commit` is blocked unless the current `.py` fingerprint matches the stamp. Any later edit re-arms the gate. Override once with `PY_REVIEW_SKIP=1 git commit ...`.
- **PostToolUse (Edit/Write/MultiEdit)**: Ruff (default `E9,F,B,S,ASYNC`, extending your project config; Bandit rules skipped for tests) runs on the edited file; findings are fed back to Claude. The rule set is configurable without editing the plugin: `PY_REVIEW_RUFF_SELECT` (and `PY_REVIEW_RUFF_SELECT_TESTS` for test files) env vars, or `ruff-select` / `ruff-select-tests` under `[tool.py-backend-reviewer]` in `pyproject.toml`.

## Requirements
`python3` (stdlib only), `git`; `ruff` optional (hook is silent without it). On Windows use `python` if `python3` is not on PATH (edit hooks/hooks.json and the command file).

## Change log
- (unreleased): accuracy hardening - deterministic `scripts/dedupe.py` replaces the LLM-only dedupe rule; shared `skills/severity-taxonomy.md` unifies severity across auditors; Ruff hook rule set is configurable via `PY_REVIEW_RUFF_SELECT` env var or `[tool.py-backend-reviewer] ruff-select` in `pyproject.toml`; verifier scores >= 80 must carry a `file:line` evidence citation or they are dropped (`uncited` metadata); commit-gate fingerprint now hashes HEAD + CACHED + WORKTREE diff sections (no OR-fallback); `AI_log.md` entries are machine-parseable (`candidates=... survivors=...`); capped-batch drops recorded as `capped=<file>:<count>`; full review reports are always written as markdown to `code-review/review-<UTC-timestamp>.md`; chat shows only a summary + file path. README usage section expanded. pytest suite added for all scripts.
- v2.1.0: `agentic-tools-auditor` agent reviews CLAUDE.md / AGENTS.md and agent tooling config (opencode.json, .claude/, .mcp.json, hooks) for secrets, dangerous autonomy, poisoned instructions, and inconsistency. `log.py` maintains `AI_log.md` (repo root) as the changelog of AI-driven work.

## Changes from v1
- Removed LLM "prompt" hook on every Bash/Edit call (slow, unreliable, and it demanded review *before* the first edit). Replaced by a deterministic commit gate.
- Fixed Ruff hook: `$CLAUDE_TOOL_INPUT_FILE_PATH` does not exist; hooks receive JSON on stdin. Output now reaches Claude via exit code 2.
- Stamp is now actually checked (v1 wrote /tmp stamp but nothing read it); stored in `.git/` and tied to a content fingerprint.
- Verification batched per file and upgraded from Haiku to Sonnet; `introduced_by_change` filter added.
- New `python-api-security` skill + OWASP checklist; broader Flask/FastAPI/Pydantic rules; pushier skill descriptions for reliable auto-triggering.
