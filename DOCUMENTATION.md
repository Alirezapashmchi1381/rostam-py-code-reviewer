# py-backend-reviewer v2.1.0 — Full Documentation

A **diff-scoped, multi-agent Flask/FastAPI code reviewer** for Claude Code. It reviews only the
lines a change touches, runs three specialized auditors in parallel (framework, security/DB, and
agentic-tooling), adversarially verifies their findings against the real code, drops false
positives by a confidence threshold, and — when the changed Python is clean — stores a fingerprint
so a `git commit` hook will let you commit.

This document explains the architecture, each pipeline stage, every check the reviewers run, the
two hooks, and how to install and operate it.

---

## 1. What it is, in one diagram

```mermaid
flowchart LR
    subgraph CLI / Slash-Command
        CMD["/review-backend"]
    end
    subgraph Pipeline["Review Pipeline (deterministic + agentic)"]
        S1["scope.py<br/>commit gate / stack detect"] --> S2["Parallel Audit"]
        subgraph ParallelAudit["Parallel Audit (1 msg)"]
            A0["agentic-tools-auditor<br/>CLAUDE.md / agent configs"]
            A1["flask-fastapi-auditor<br/>framework anti-patterns"]
            A2["security-db-auditor<br/>security + db perf"]
        end
        S1 --> ParallelAudit
        ParallelAudit --> D1["dedupe.py<br/>deterministic dedupe"]
        D1 --> S3["Verification<br/>confidence-verifier 0-100"]
        S3 --> S4["Filter threshold<br/>+ report by severity"]
        S4 --> S5["stamp.py (if clean)"]
    end
    CMD --> S1
    S5 -->|"unlocks commit"| GATE["git commit hook"]
```

The clever part: **no LLM tokens are spent** until step 2. `scope.py` decides *what* to review and
*which framework stack* is in play using pure string/dependency scanning (Python stdlib only).

---

## 2. Layout of the plugin

```
py-backend-reviewer/
├── README.md                          # quickstart (install / use)
├── DOCUMENTATION.md                   # this file
│
├── explain/                           # deeper explanations (index: explain/README.md)
│
├── hooks/
│   └── hooks.json                     # PreToolUse (commit gate) + PostToolUse (Ruff)
│
├── commands/
│   └── review-backend.md              # slash-command entry point (orchestrates the pipeline)
│
├── scripts/                           # deterministic, stdlib-only Python
│   ├── common.py                      # shared git + fingerprint helpers
│   ├── scope.py                       # resolve files/diff + detect stack (JSON out)
│   ├── dedupe.py                      # collapse near-duplicate findings (JSON lines in/out)
│   ├── stamp.py                       # write fingerprint = "reviewed"
│   ├── commit_gate.py                 # PreToolUse(Bash) hook: block git commit
│   ├── ruff_post.py                   # PostToolUse(Edit/Write/MultiEdit): run Ruff
│   └── log.py                         # append review entries to AI_log.md
│
├── agents/                            # subagent prompt definitions
│   ├── flask-fastapi-auditor.md       # framework-lifecycle auditor      (sonnet)
│   ├── security-db-auditor.md         # OWASP/DB auditor                (sonnet)
│   ├── agentic-tools-auditor.md       # CLAUDE.md / agent-config auditor (sonnet)
│   └── confidence-verifier.md         # adversarial scorer, 0-100       (sonnet)
│
├── skills/                            # reusable review checklists (auto-triggered)
│   ├── flask-best-practices/
│   │   ├── SKILL.md
│   │   └── references/sqlalchemy-flask-patterns.md
│   ├── fastapi-best-practices/
│   │   ├── SKILL.md
│   │   └── references/async-pydantic-patterns.md
│   ├── python-api-security/
│   │   ├── SKILL.md
│   │   └── references/owasp-api-checklist.md
│   └── severity-taxonomy.md           # shared CRITICAL/HIGH/MEDIUM definitions
│
└── tests/                             # pytest suite for scripts/ (dev-only)
```

**Layer separation**
- `scripts/**` — deterministic, no LLM, stdlib-only Python. Cheap, fast, testable.
- `agents/**` — the "brains": subagent personas that produce/disprove findings.
- `skills/**` — declarative checklists loaded by the agents, kept in sync with the search patterns.
- `commands/**` + `hooks/**` — the Claude Code interface (one slash command, two hooks).

---

## 3. The review pipeline (5 steps)

The slash command `review-backend` walks through five stages. It takes a scope argument and options:

```
/review-backend                 # uncommitted changes (default)
/review-backend staged          # only staged changes
/review-backend branch          # against merge-base of main/master
/review-backend app/api         # whole-file review of a path (no diff)
/review-backend --threshold 85  # raise the confidence bar
/review-backend --block HIGH    # require MEDIUM and below to stamp too
```

### Step 1 — Resolve scope (deterministic, no tokens)

`scope.py` returns a JSON blob: `files`, `diff_cmd`, `stack`, `claude_md`, `agentic_files`.

- `files` — the `.py` files to review, from the chosen scope:
  - *changes* (default): `git diff HEAD` tracked edits + untracked `.py` files.
  - *staged*: `git diff --cached`.
  - *branch*: diff against `merge-base HEAD origin/main|origin/master|main|master` (first that exists).
  - *paths*: whole files (directories walked, skipping `.venv`, `node_modules`, `__pycache__`, `.git`).
- `stack` — which frameworks are present, detected by scanning `pyproject.toml`, `requirements*.txt`,
  `Pipfile`, `setup.cfg`, `uv.lock`, then imports: `flask`, `fastapi`, `sqlalchemy`, `pydantic`,
  `pydantic_v2` (`model_validate`/`model_dump`/`field_validator`/`pydantic>=2`), `async_sqlalchemy`
  (`AsyncSession`/`create_async_engine`/`asyncpg`).
- `claude_md` — `CLAUDE.md` / `AGENTS.md` / `.claude/CLAUDE.md` so project conventions count as rules.
- `agentic_files` — agentic config files (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `opencode.json(c)`,
  `.github/copilot-instructions.md`, everything under `.claude/` and `.cursor/`) for the agentic audit.

If `files` is empty the command reports "nothing to review" and stops. Large diffs (>25 files) are
split into groups of ~10 and Step 2 runs once per group, all in parallel.

### Step 2 — Parallel specialist audit

Three agents are launched **in one message** (so they run concurrently), given the same payload:

| Agent | Focus | Loaded skills |
|-------|-------|---------------|
| **flask-fastapi-auditor** | framework lifecycle, event-loop safety, DI, schemas, transactions | `flask-best-practices` and/or `fastapi-best-practices` (only those matching `stack`) |
| **security-db-auditor** | authn/z, IDOR, injection, SSRF, secrets, data exposure, N+1, session/pool leaks | `python-api-security` (+ `references/owasp-api-checklist.md`) |
| **agentic-tools-auditor** | CLAUDE.md / AGENTS.md and agent tooling config (opencode.json, .mcp.json, .claude/, hooks) for secrets, dangerous autonomy, poisoned instructions, permission gaps, broken hooks, inconsistency | none; gets `agentic_files` from Step 1 |

All three auditors assign `severity` using the shared rubric in
`skills/severity-taxonomy.md` (CRITICAL / HIGH / MEDIUM definitions and classification rules).

Each diffs the files (`git diff ... -- <file>`), reads surrounding context, and emits findings as
**JSON lines only** — one object per finding, capped at the 15 most important:

```json
{"id":"F1","file":"app/api/users.py","line":42,"severity":"CRITICAL|HIGH|MEDIUM",
 "category":"async-blocking","claim":"...","evidence":"the exact code/call chain",
 "fix":"minimal patch","introduced_by_change":true}
```

They intentionally skip formatting/naming (Ruff/Black already own that) and report only defects a
production system would feel.

### Step 2b — Optional `AI_log.md` change-log entry

After the audit, the command records the round by running `scripts/log.py`, which prepends an entry
to `AI_log.md` at the repo root (the running changelog of AI-driven work). The entry format is
machine-parseable so accuracy metrics can be tracked across plugin versions:

```
review-backend: candidates=<N> survivors=<N> crit=<N> high=<N> med=<N> threshold=<N> files=<N> stack=<name>
```

### Step 3 — Dedupe, then batched adversarial verification

- All auditor outputs are merged into one JSON-lines stream and piped through `scripts/dedupe.py`,
  a deterministic (stdlib-only) deduper: two findings are duplicates when they share the same
  `file`, `category`, and normalized snippet (comments and whitespace stripped), with line numbers
  within 3 of the cluster's anchor; each cluster keeps the highest severity
  (CRITICAL > HIGH > MEDIUM). Malformed lines are skipped with a stderr note, never crash the
  pipeline.
- Cross-auditor near-duplicates (same file, within 3 lines, overlapping claims from different
  auditors) are folded into one finding before batching, keeping the strongest evidence.
- Findings are grouped by file (top 8 severity-ranked per batch; the dropped remainder is recorded
  as `capped=<file>:<count>` in the report metadata); one `confidence-verifier` runs per batch, all
  in parallel. This is the **anti-false-positive** gate:
  - reads the full file, traces callers, decorators, middleware, `Depends`/`dependencies=[]`,
   blueprint `before_request`, global error handlers, base schemas, settings;
  - checks whether the defect is mitigated elsewhere, reachable from user input, and **introduced by
   this change**;
  - scores each finding 0-100 and returns `{"id","score","introduced_by_change","evidence","why"}`.
   For `score >= 80` the verifier MUST include an `"evidence": "<path>:<line>"` citation naming the
   exact location that proves the finding; a finding it cannot point at precisely must score ≤ 79.

**Ruby rubric:**

| Score | Meaning |
|-------|---------|
| 0–25 | false positive / style nit / pre-existing & untouched |
| 26–50 | speculative, no concrete evidence in surrounding code |
| 51–79 | plausible smell or minor maintainability issue, not a clear bug |
| 80–89 | verified real bug / vuln / perf problem, confirmed in context |
| 90–100 | critical & unambiguous, directly provable (blocking I/O in `async def`, unauthenticated mutating route, SQL injection, missing rollback) |

### Step 4 — Filter and report

- Drop findings with `score < threshold` (default 80) and, in diff modes, any with
  `introduced_by_change == false`.
- Drop every `score >= 80` finding whose verifier output has no valid `"evidence": "<path>:<line>"`
  citation (the path must exist in the repo); these are recorded as `uncited=<count>` in the report
  metadata. No uncited high-score finding ever reaches the report.
- The **full report** is written to `code-review/review-YYYYMMDD-HHMMSS.md` (UTC timestamp) at the
  repo root, with a metadata block (scope, threshold, files reviewed, agents run, candidates →
  survivors, capped/uncited counts, stack). Chat gets only a short summary plus the file path.
- If nothing survives: a short pass line with counts (`N candidates, M filtered`). The pass report
  is still written to `code-review/`.
- Otherwise findings are grouped by severity (CRITICAL > HIGH > MEDIUM) and each gets
  `file:line | score | category`, a one-sentence root cause, and a minimal patch diff. The report is
  kept scannable — no preamble, no diff restatement.
- Ends with a summary line: files reviewed, agents run, candidates → survivors.

### Step 5 — Stamp (unlocks the commit gate)

- If **no** surviving finding is at/above `--block` severity (default HIGH), `stamp.py` writes the
  current fingerprint of all uncommitted `.py` changes into `.git/claude-py-review-stamp`.
- Otherwise it does **not** stamp, so your commit stays blocked until you fix/accept the findings.
- Any later edit to a `.py` file changes the fingerprint and **re-arms** the gate.

> Path-only reviews of files with no uncommitted `.py` changes print "nothing to stamp" — expected.

---

## 4. What checks the reviewers make

This is the accumulated checklist baked into the skills. It is the concrete answer to *"what does it
review via the two hooks? and why should you trust it?"* — the `confidence-verifier` drops anything that
cannot be proven in code.

### 4.1 Framework checks — Flask (`flask-best-practices`)

**Contexts & structure**
- `request`/`session`/`g`/`current_app` used in threads, Celery tasks, or at import time (should use
  `app.app_context()`).
- Routes bound to a module-level `app` instead of `Blueprint` + `create_app()` (circular imports).
- Per-request state in module globals (shared across threads/workers).

**Input & output**
- Un-validated access to `request.json["k"]`/`request.form`/`request.args`; `get_json()` used when it
  may be `None`.
- Mass assignment: `Model(**request.json)` or `setattr` loops over user keys.
- `jsonify`/`to_dict()` returning `password_hash`, tokens, internal flags.
- Open redirects: `redirect(request.args["next"])` without an allow-list.
- Path traversal: `send_file`/`send_from_directory`/`open` with user paths; uploads without
  `secure_filename`, size limit, or type check.

**Security defaults**
- `debug=True` in prod; hardcoded `SECRET_KEY`.
- Cookie flags: `SESSION_COOKIE_HTTPONLY/SECURE/SAMESITE`.
- State-changing cookie-auth routes without CSRF; `flask_cors(origins="*")` + `supports_credentials`.
- Jinja `|safe`, `Markup()`, `render_template_string` with user data (XSS/SSTI).

**WSGI capacity**
- Sync outbound HTTP without `timeout`, big CSV/PDF gen, CPU loops, `time.sleep` in handlers
  (starves Gunicorn/uWSGI workers).

**Error handling**
- Bare `except:` swallowing; stack traces returned to clients; missing JSON `errorhandler`.

### 4.2 Framework checks — FastAPI (`fastapi-best-practices`)

**Event loop (usually CRITICAL)**
- Blocking calls inside `async def`: `requests.*`, `urllib`, `time.sleep`, sync DB drivers/Sessions,
  boto3, `subprocess.run`, big `open().read()`, CPU loops, bcrypt/argon.
- `async def` with no `await` (pointless, hides blocking code).
- `asyncio.create_task` without keeping a reference (GC mid-flight) or error handling.

**Dependencies**
- DB sessions/HTTP clients/locks created in the route body instead of a `yield` dependency with
  `try/finally`.
- Mutable defaults; expensive objects rebuilt per request instead of `lru_cache`/lifespan.
- Auth by memory per-route instead of `APIRouter(dependencies=[Depends(auth)])`.

**Contracts & leaks**
- Missing `response_model` (ORM attribute leak); one model used for input and output.
- Unbounded list endpoints (need `Query(le=...)` / pagination).
- `UploadFile` fully read with no size/type validation.
- Raw `dict`/`Any` bodies; `extra` not forbidden on write models.

**Lifecycle & jobs**
- `@app.on_event` → prefer `lifespan` + `asynccontextmanager`.
- `BackgroundTasks` for work needing durability (billing, webhooks) → Celery/ARQ/Temporal/outbox.

**Security config**
- CORS `allow_origins=["*"]` + `allow_credentials=True`.
- JWT without pinned `algorithms=[...]`, `verify_signature=False`, missing `exp`, secrets in code;
  openapi/docs exposed in prod.
- `HTTPException` echoing internals; broad `except Exception: pass`.

### 4.3 Database & data-access checks (`python-api-security` + OWASP checklist)

These apply to both frameworks (Flask and FastAPI):

**Authn/Authz**
- Mutating/data-returning route with no auth dependency/decorator/router protection.
- Client-trusted role/`is_admin` fields.
- BOLA/IDOR: `Model.query.get(id)` / `select(...).where(id == id)` without owner/tenant filter
  (incl. nested resources).
- Weak password hashing (plaintext/MD5/SHA1) vs argon2/bcrypt/scrypt; timing-unsafe compares.
- JWT: algorithms not pinned, `none` allowed, missing `exp`/`aud`/`iss`, no revocation.
- Missing rate limiting/lockout on login/OTP/reset.

**Injection**
- SQL: f-strings/`%`/`.format` in `text()`, `execute()`, raw queries; dynamic `ORDER BY`.
- Command: `subprocess(shell=True)`, `os.system` with input.
- Template/code: `eval`, `exec`, `render_template_string`, `jinja2.Template(user)`.
- Deserialization: `pickle.loads`, `yaml.load` (unsafe), `marshal`, `jsonpickle`.
- XXE / zip-slip / path traversal in archive/file handling.

**SSRF & outbound**
- `requests`/`httpx`/`urllib` on user URLs without scheme/host allow-list and private-IP blocking;
  blind redirects; no `timeout`; `verify=False`.

**Data exposure**
- Returning ORM objects/dicts containing `password_hash`, tokens, keys, PII, internal flags.
- Hardcoded/committed secrets (`.env`, keys in settings); secrets logged; verbose tracebacks; `DEBUG`.
- Overbroad CORS (`*` + credentials); missing security headers.

**Database integrity & performance (also `references/sqlalchemy-flask-patterns.md`)**
- Missing rollback on exception; unclosed sessions; sessions shared across threads/tasks.
- N+1 in loops/serializers (need `selectinload`/`joinedload`); unbounded `.all()`.
- Check-then-write races (no unique constraint / `FOR UPDATE` / atomic update); multi-step writes
  without a transaction.
- Long transactions holding locks across external HTTP calls.

**Async SQLAlchemy (also `references/async-pydantic-patterns.md`)**
- Lazy-loading relationships in async code → `MissingGreenlet`; need `selectinload`/`joinedload` or
  `lazy="raise"`, or `expire_on_commit=False`.
- `await commit()` without `await rollback()` on error (or `async with session.begin():`).
- Sharing one `AsyncSession` across concurrent tasks (not concurrency-safe).
- Engine/per-request DB objects instead of lifespan engine; check `pool_size`/`max_overflow`/
  `pool_pre_ping`.
- Sync `Session`/`engine` inside `async def`.

**Pydantic v2** (only flagged when project is v2)
- Legacy methods: `.dict()`→`.model_dump()`, `.json()`→`.model_dump_json()`, `.parse_obj()`→
  `.model_validate()`, `.from_orm()`→`.model_validate(obj, from_attributes=True)`, `@validator`→
  `@field_validator`, `@root_validator`→`@model_validator`, `Config`→`model_config`.
- `Optional[X]` without default still required in v2.
- Missing `Field` constraints, `EmailStr`/`HttpUrl`, `extra="forbid"` on write models.
- Secrets not using `SecretStr`; `model_dump()` of internal models returned.

**Resource abuse**
- Unbounded uploads/request bodies/page sizes/regex (ReDoS)/recursion depth.

---

## 5. The hooks

Two hooks in `hooks/hooks.json` make this a *guardrail*, not just a manual command.

```mermaid
flowchart TD
    subgraph CommitPath["git commit (Bash, any command)"]
        B1["PreToolUse hook:<br/>commit_gate.py"]
        B1 --> B2{"fingerprint == stamp?"}
        B2 -- "yes" --> B3["allow commit"]
        B2 -- "no / no stamp" --> B4["exit 2, block commit"]
        B2 -. "PY_REVIEW_SKIP=1" .-> B3
    end
    subgraph EditPath["Edit / Write / MultiEdit"]
        E1["ruff_post.py"]
        E1 --> E2{"ruff clean?"}
        E2 -- "yes" --> E3["silent, allow"]
        E2 -- "no" --> E4["exit 2, findings to Claude"]
    end
```

### 5.1 PreToolUse (Bash) — `commit_gate.py`

Blocks `git commit` when the uncommitted `.py` changes have **not** been reviewed (or changed since
the last review).

- Reads the matched Bash command from hook stdin (JSON), not from a file path.
- Only fires on a `git commit` (regex match); ignores other Bash commands.
- Bypass: prefix with `PY_REVIEW_SKIP=1` (or export it) for a one-shot override.
- Behavior:
  - no git repo, or no uncommitted `.py` changes → allow (exit 0);
  - current fingerprint `==` stamp → allow;
  - otherwise write the block message to stderr and **exit 2** (Claude Code blocks the call and feeds
    stderr back to Claude).

### 5.2 PostToolUse (Edit/Write/MultiEdit) — `ruff_post.py`

Runs Ruff on the file you just edited and feeds findings straight back to Claude via exit code 2, so
fixes happen immediately.

- Reads the edited `file_path` from stdin JSON; does nothing for non-`.py`.
- Silent when `ruff` is not on PATH or the file is clean.
- **Extends** (never replaces) the project's own Ruff config via `--extend-select`.
- Rule selection resolves by precedence:
  1. `PY_REVIEW_RUFF_SELECT` / `PY_REVIEW_RUFF_SELECT_TESTS` environment variables;
  2. `ruff-select` / `ruff-select-tests` under `[tool.py-backend-reviewer]` in `pyproject.toml`;
  3. defaults: `E9,F,B,S,ASYNC` normally, **Bandit `S` rules skipped for test files** (`tests/`,
     `test/`, `test_*.py`) to reduce noise like `S101` (`E9,F,B,ASYNC`).

  Rule codes must match `^[A-Z0-9,]+$`; invalid input logs a warning to stderr and falls through to
  the next source, so changing the enforced rule set never requires editing the plugin.

---

## 6. Data flow & the fingerprint

The commit gate depends on a single idea: a **content fingerprint** of every uncommitted `.py`
change.

```mermaid
sequenceDiagram
    participant C as Claude (command)
    participant S as scripts/
    participant A as agents/
    participant G as .git/ stamp

    Note over C: Step 1
    C->>S: scope.py
    S-->>C: files, diff_cmd, stack, claude_md, agentic_files
    Note over C: Step 2 (parallel)
    C->>A: agentic + framework + security auditors
    A-->>C: findings (JSON lines)
    Note over C: Step 3 (dedupe, then parallel per file batch)
    C->>S: dedupe.py
    C->>A: confidence-verifier
    A-->>C: {score, introduced_by_change, evidence}
    Note over C: Step 4
    C->>C: filter by threshold + diff-introduced + evidence citation
    Note over C: Step 5 (clean)
    C->>S: stamp.py
    S->>G: write fingerprint = "reviewed"
    Note over C: Later
    C->>S: commit_gate.py (PreToolUse)
    S-->>C: allow / block(exit 2)
```

**Fingerprint (`common.py`)** = SHA-256 over three labeled sections — `HEAD:` (the
`git diff HEAD` diff of `*.py`), `CACHED:` (the staged `git diff --cached` diff), and `WORKTREE:`
(the unstaged `git diff` diff) — plus each untracked `.py` file's path + content hash. Because the
sections are concatenated rather than OR-ed as fallbacks, staged-only, unstaged-only, and
untracked changes each produce a stable, distinct fingerprint. Empty string when nothing to review.
Stored at `.git/claude-py-review-stamp`.

---

## 7. Install & use

**Install**
```bash
claude plugin validate ./py-backend-reviewer
claude --plugin-dir ./py-backend-reviewer
# optional companion for full PR reviews:
/plugin install code-review@claude-plugins-official
```

**Use**
```
/py-backend-reviewer:review-backend                 # uncommitted changes
/py-backend-reviewer:review-backend staged
/py-backend-reviewer:review-backend branch --threshold 85
/py-backend-reviewer:review-backend app/api         # whole-file review of a path
```

**Requirements**
- `python3` (stdlib only), `git`.
- `ruff` optional — the PostToolUse hook is silent without it.
- Windows: use `python` if `python3` isn't on PATH (edit `hooks/hooks.json` + the command file).

---

## 8. Design trade-offs worth knowing

- **No "prompt" hook** on every Bash/Edit (removed from v1 — it was slow, unreliable, and demanded
  review before the first edit). Replaced by the deterministic commit gate.
- **Verification is batched per file** (not per finding) → far fewer subagent invocations, and the
  verifier upgrades Haiku → Sonnet for reliability.
- **`introduced_by_change` filter** keeps reviewers focused on what your change actually caused, not
  pre-existing baggage.
- **Scope-first design** means you pay agent tokens only on the files that matter, and framework/
  stack detection is free.

## 9. Version history

- **(unreleased)**: accuracy hardening — deterministic `scripts/dedupe.py` replaces the LLM-only
  dedupe rule; shared `skills/severity-taxonomy.md` unifies CRITICAL/HIGH/MEDIUM across all
  auditors; the Ruff hook rule set became configurable (`PY_REVIEW_RUFF_SELECT` env var or
  `[tool.py-backend-reviewer] ruff-select` in `pyproject.toml`) instead of hardcoded; the
  `confidence-verifier` must cite `"evidence": "path:line"` for scores ≥ 80 and the orchestrator
  drops uncited high-score findings (`uncited=<count>` in report metadata); the commit-gate
  fingerprint now concatenates labeled HEAD + CACHED + WORKTREE diff sections (no more
  OR-fallback under-hashing); `AI_log.md` entries became machine-parseable
  (`candidates=... survivors=... crit=... high=... med=... threshold=... files=... stack=...`);
  per-batch caps record dropped findings (`capped=<file>:<count>`); review reports are always
  written as markdown to `code-review/review-<UTC-timestamp>.md`; a pytest suite covers every
  script.
- **v2.1.0**: added `agentic-tools-auditor` agent — reviews CLAUDE.md / AGENTS.md and agent tooling
  config (opencode.json, .mcp.json, .claude/, hooks) for secrets, dangerous autonomy, poisoned
  instructions, permission gaps, broken hooks, and cross-file inconsistency. The agentic audit runs
  in parallel with the two backend auditors and findings flow through the same verifier. `scope.py`
  now resolves `agentic_files`; `log.py` maintains `AI_log.md` at the repo root as the running
  changelog of AI-driven work.
- **v1** → **v2.0.0** changes: deterministic commit gate replaces the LLM prompt hook; Ruff hook
  fixed to read stdin JSON (`$CLAUDE_TOOL_INPUT_FILE_PATH` never existed) and exit 2; the stamp is now
  actually *checked* (v1 wrote it to `/tmp` but nothing read it) and stored in `.git/`; verification
  batched per file and upgraded to Sonnet with `introduced_by_change`; added `python-api-security`
  skill + OWASP checklist; broader Flask/FastAPI/Pydantic rules and pushier skill descriptions for
  reliable auto-triggering.
