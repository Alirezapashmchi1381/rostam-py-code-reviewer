# Architecture: layers and data flow

py-backend-reviewer-v2 is a Claude Code plugin (`.claude-plugin/` declares version 2.1.0).
Its design splits work into two kinds of components:

- **Deterministic scripts** (`scripts/*.py`, stdlib only, no LLM) that produce or consume
  exact JSON and exit codes. Everything countable, hashable, or clusterable lives here:
  scope resolution, dedupe, fingerprinting, stamping, linting, logging.
- **Judgment agents** (`agents/*.md`, all pinned to `model: sonnet` with Read/Grep/Glob/Bash
  tools) that do the parts requiring reading code and reasoning: auditing for defects and
  adversarially scoring findings.

Between them sit **skills** (static checklists injected as context) and **hooks** (Claude
Code lifecycle wiring that runs the scripts automatically).

## The five layers

### 1. commands/ - the orchestrator

`commands/review-backend.md` is the single slash command (`/py-backend-reviewer:review-backend`)
and the authoritative pipeline definition. It receives `$ARGUMENTS` (scope, `--threshold`,
`--block`), and its five steps (scope, audit, log, dedupe+verify, report, stamp) tell the main
model exactly which script to run and which agent to launch, in what order. See pipeline.md.

### 2. scripts/ - the deterministic backbone

Seven Python files, no third-party dependencies (`scripts/common.py:1` says "stdlib only,
Python 3.8+"; `scripts/ruff_post.py` uses `tomllib`, so that one script needs 3.11+):

- `scope.py` resolves what to review; `dedupe.py` merges findings deterministically;
  `common.py` provides git helpers and the fingerprint; `stamp.py` and `commit_gate.py`
  implement the review-gated commit check; `ruff_post.py` lints edited files; `log.py`
  appends to `AI_log.md`. Full I/O contracts in scripts.md.

### 3. agents/ - the specialists

Four subagents in `agents/`: three auditors that produce findings
(`flask-fastapi-auditor`, `security-db-auditor`, `agentic-tools-auditor`) and one verifier
(`confidence-verifier`) that scores them. All emit JSON lines only, so their output can be
piped directly into scripts. Details in agents-and-skills.md.

### 4. skills/ - shared knowledge

Static checklists the agents are instructed to load:

- `skills/flask-best-practices/`, `skills/fastapi-best-practices/`,
  `skills/python-api-security/`: each has a `SKILL.md` plus a `references/` directory
  loaded on demand (for example the framework skills say to open their references only when
  the diff touches SQLAlchemy, Pydantic, or async sessions -
  `agents/flask-fastapi-auditor.md:11`).
- `skills/severity-taxonomy.md`: the shared CRITICAL/HIGH/MEDIUM definitions all auditors
  must use verbatim.

### 5. hooks/ - lifecycle wiring

`hooks/hooks.json` registers two hooks: PreToolUse on `Bash` runs `scripts/commit_gate.py`
(timeout 15s), PostToolUse on `Edit|Write|MultiEdit` runs `scripts/ruff_post.py`
(timeout 30s). Details in hooks.md.

## Data flow

```
user invokes /review-backend [args]
        |
        v
commands/review-backend.md (orchestrator)
        |  runs scripts/scope.py --> JSON {files, diff_cmd, stack, claude_md, agentic_files}
        |
        v
3 auditor agents (parallel) --> JSON-lines findings
        |
        v
scripts/dedupe.py (stdin JSONL -> stdout JSONL, deduplicated)
        |
        v
confidence-verifier agents (batches of <=8 per file) --> {id, score, evidence, ...}
        |
        v
filter by score/threshold + uncited-drop --> code-review/review-*.md report
        |
        v
scripts/stamp.py --> fingerprint written to <git-dir>/claude-py-review-stamp
                                          ^
git commit --> hooks.json PreToolUse --> scripts/commit_gate.py compares
             fingerprint vs stamp; exit 2 blocks unreviewed commits

file edit --> hooks.json PostToolUse --> scripts/ruff_post.py (exit 2 feeds Ruff
             findings back to Claude for immediate fixing)
```

Key contract points in the flow:

- The scope JSON (`scripts/scope.py:73-74`) is the only input auditors need; each auditor
  receives file list, `diff_cmd`, stack, and project rules (see the "You receive" lines in
  each `agents/*.md`).
- Auditors write findings as JSON lines with a fixed schema (`agents/flask-fastapi-auditor.md:17-18`);
  `dedupe.py` consumes exactly that shape and rejects malformed lines on stderr
  (`scripts/dedupe.py:41-61`), so a bad auditor line never crashes the pipeline.
- The report is always written to `code-review/` as markdown; the chat gets only a summary
  plus the file path (`commands/review-backend.md:53`).
- The stamp file lives inside the git directory (`scripts/common.py:15-16`), so it is never
  part of the reviewed tree.