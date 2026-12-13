# Agents and skills

## The three auditors

All auditor agents live in `agents/`, pin `model: sonnet`, and get `Read, Grep, Glob, Bash`.
Each receives a file list, a `diff_cmd`, the detected stack, and project rules from the
orchestrator, and must output JSON lines only, one object per finding, no prose. Every
auditor caps its output at the 15 most important findings. The orchestrator dispatches each
auditor via its fully-qualified `subagent_type` (`py-backend-reviewer:<name>`); a rejected
dispatch halts the review instead of being silently skipped.

### flask-fastapi-auditor (`agents/flask-fastapi-auditor.md`)

Framework half of the review: lifecycle, event-loop safety, DI, schemas, transactions. It
loads `flask-best-practices` when `stack.flask` and `fastapi-best-practices` when
`stack.fastapi`, opening their `references/` files only when the diff touches SQLAlchemy,
Pydantic, or async sessions (line 11). It reports only defects a production system would
feel (crashes, data corruption, leaks, blocked workers, broken contracts), skips anything
Ruff/Black already enforce, and marks pre-existing issues `"introduced_by_change": false`
(lines 13-14). Finding schema (line 18):

```json
{"id":"F1","file":"app/api/users.py","line":42,"severity":"CRITICAL|HIGH|MEDIUM","category":"async-blocking","claim":"...","evidence":"the exact code/call chain","fix":"minimal patch","introduced_by_change":true}
```

### security-db-auditor (`agents/security-db-auditor.md`)

Security half: OWASP API Top-10 style flaws, SQLAlchemy N+1 and transaction/session leaks,
secret exposure, unsafe deserialization. It loads the `python-api-security` skill and traces
data from request input to sinks (SQL, shell, file paths, outbound URLs, templates,
deserializers, responses). Before reporting an auth finding it must check whether auth is
enforced at router/blueprint/middleware/`dependencies=[...]` level (line 13). It never prints
secret values, only file:line (line 14). Same JSON-lines schema, ids prefixed `S`, categories
like `idor`.

### agentic-tools-auditor (`agents/agentic-tools-auditor.md`)

Audits the repo's AI-agent configuration instead of application code: CLAUDE.md, AGENTS.md,
opencode.json/jsonc, .mcp.json, `.claude/**`, hooks. It reads every given config file in
full (line 12) and checks for: committed secrets in agent configs or MCP definitions (cited
as file:line, value never printed), permission rules allowing destructive commands without
confirmation, autonomy overreach ("always approve", auto-commit/auto-push), poisoned or
prompt-injection instructions, hooks that can silently block or corrupt work, and
contradictions or drift between config sources (lines 13-19). Categories are a fixed enum:
`secret-exposure|dangerous-autonomy|poisoned-instructions|permission-gap|broken-hook|
stale-config|contradiction` (line 23). It receives `agentic_files` from the scope JSON.

## confidence-verifier (`agents/confidence-verifier.md`)

The adversarial verifier. It is a "skeptical staff engineer" whose default assumption is that
each finding is a false positive until the code proves otherwise (line 8). For each finding
in its batch it reads the full file, traces callers, decorators, middleware, `Depends`,
`before_request`, global error handlers, base schemas, and settings; checks whether the issue
is mitigated elsewhere or reachable from user input; and checks whether the change actually
introduced it (lines 12-15).

Scoring rubric (restated from `commands/review-backend.md:38-42`):

| Score | Meaning |
|-------|---------|
| 0-25  | false positive, style nit, or pre-existing and untouched by the change |
| 26-50 | speculative, no concrete evidence in surrounding code |
| 51-79 | plausible smell or minor maintainability issue, not a clear bug |
| 80-89 | verified real bug / vuln / perf problem, confirmed in context |
| 90-100| critical and unambiguous, directly provable (blocking I/O in `async def`, unauthenticated mutating route, SQL injection, missing rollback) |

Only scores >= 80 may be given with a concrete citable trace (line 16). Output is JSON lines:
`{"id","score","introduced_by_change","evidence","why"}` where `why` is at most two sentences
citing the proof or the mitigation (line 19).

**Evidence rule (hard, line 21)**: any score >= 80 MUST carry `"evidence": "<file>:<line>"`
pointing at the exact location that proves the finding, and that path must exist in the
repository. A finding that cannot be pointed at precisely must score <= 79. The orchestrator
independently drops any uncited score >= 80 finding (`commands/review-backend.md:46`), so the
rule is enforced from both ends. For scores < 80, evidence is optional but encouraged.

## Severity taxonomy (`skills/severity-taxonomy.md`)

All auditors and verifiers must read this file and use it verbatim when assigning severity
(each auditor's step 0 or 1 says so). Exactly three levels exist; inventing others is
forbidden:

- **CRITICAL** - unauthenticated or cross-tenant data access, RCE, injection (SQL/command),
  missing rollback on data-mutating paths, secret leakage with immediate exploitability.
- **HIGH** - privilege escalation, IDOR, SSRF, secret leakage needing some setup, data loss
  on error paths, blocking I/O inside `async def`, N+1 patterns that will hurt in production.
- **MEDIUM** - missing hardening that needs another bug to exploit, weak-but-not-broken
  validation, misleading error handling, non-exploitable secret exposure (e.g. test fixtures).

Classification rules: report only production-affecting issues (two-bug chains are MEDIUM at
most); pre-existing issues keep their true severity but must be marked
`"introduced_by_change": false`; when torn between levels, cite the deciding rule or treat
the finding as speculative and do not report it; never echo secret values, reference
file:line only (`skills/severity-taxonomy.md:9-14`).

## Skill triggers

Skills are checklists the agents load as context, each with a `description` used for
triggering:

- `skills/flask-best-practices/SKILL.md` - "Use whenever reviewing, writing, or debugging
  Flask code"; the body says to load `references/sqlalchemy-flask-patterns.md` if models or
  queries changed.
- `skills/fastapi-best-practices/SKILL.md` - "Use whenever reviewing, writing, or debugging
  FastAPI code, including 'why is my async endpoint slow/hanging' questions"; loads
  `references/async-pydantic-patterns.md` when async DB sessions or Pydantic models changed.
- `skills/python-api-security/SKILL.md` - "Use for any security review, 'is this endpoint
  safe' question, or when auditing Python backend code"; loads
  `references/owasp-api-checklist.md` and points severity assignment at
  `../severity-taxonomy.md`.
- `skills/severity-taxonomy.md` - not a triggered skill directory but a shared reference
  every agent reads before labeling severity.

During a review, only the framework skills matching the detected `stack` are loaded
(`commands/review-backend.md:22`), so a pure-Django or pure-security review does not pay for
the Flask checklist.