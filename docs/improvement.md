# Improvement proposal: making review accuracy provably improvable

Status: Implemented (P1–P7). Verified with automated test suite. Every proposal cites concrete
`file:lines` in this plugin (py-backend-reviewer-v2), names a concrete change, and states a
measurable metric. Claude Code behavior claims cite verified doc pages; anything not verified
there is marked UNVERIFIED.

## 1. Current behavior summary

The pipeline is defined end to end in `commands/review-backend.md:10-54`:

- Scope (Step 1, `commands/review-backend.md:10-15`): `scripts/scope.py` resolves files, a
  `diff_cmd`, stack detection, and agentic config files, emitting JSON. Empty file list stops
  the review (except agentic files). More than 25 files splits into groups of ~10 audited in
  parallel.
- Parallel audit (Step 2, `commands/review-backend.md:17-23`): the command launches
  `agentic-tools-auditor`, `flask-fastapi-auditor`, and `security-db-auditor` in one message.
  Note the `flask-fastapi-auditor` bullet is duplicated at `commands/review-backend.md:20-21`
  (see P6).
- Dedupe and verification (Step 3, `commands/review-backend.md:30-38`): merge findings and
  drop "exact duplicates (same file, line +/-3, same category) keeping the higher severity" -
  a rule executed by the LLM, not by code. Findings are grouped by file, max 8 per batch
  (`commands/review-backend.md:32`), each batch scored by a `confidence-verifier` using the
  rubric at `commands/review-backend.md:33-38` (80-89 verified, 90-100 critical/provable).
  The verifier agent restates the rubric and requires a citable trace for score >= 80
  (`agents/confidence-verifier.md:8`, `agents/confidence-verifier.md:12-16`), and its output
  schema is `{"id","score","introduced_by_change","why"}` (`agents/confidence-verifier.md:18-19`).
- Filter and report (Step 4, `commands/review-backend.md:40-49`): drop `score < threshold`
  (default 80) and, in diff modes, `introduced_by_change = false`; write the full report under
  `code-review/`; print only a summary.
- Stamp (Step 5, `commands/review-backend.md:51-54`): if nothing survives at or above the
  `--block` severity (default HIGH), `scripts/stamp.py` stores a fingerprint.

Key facts behind the proposals:

- Fingerprinting (`scripts/common.py:22-34`): `fingerprint()` hashes
  `git diff HEAD -- *.py` OR (fallback) `git diff --cached -- *.py`, plus sha256 of every
  untracked `.py`. The `or` at `scripts/common.py:25` means a staged+unstaged mix can be
  under-hashed: if the staged diff is non-empty, unstaged-only working-tree changes to tracked
  files are invisible to the fingerprint.
- Non-git fallback (`scripts/scope.py:15-36`): `root = repo_root() or os.getcwd()`
  (`scripts/scope.py:9`); in non-git directories, git calls return empty strings, so default
  mode finds no files and only `paths` mode works. `scripts/stamp.py:6-8` prints "not a git
  repo" and exits 0. The commit gate is inert without git (`scripts/commit_gate.py:19-21`).
- Commit gate (`scripts/commit_gate.py:14-36`): regex on `git commit` at line 14;
  `PY_REVIEW_SKIP=1` bypass at lines 16-17; fingerprint-vs-stamp comparison at lines 22-30;
  exit 2 with stderr guidance at lines 32-36.
- Auditors cap output at 15 findings (`agents/flask-fastapi-auditor.md:15`,
  `agents/agentic-tools-auditor.md:19`, `agents/security-db-auditor.md:15`) and emit
  `severity: CRITICAL|HIGH|MEDIUM` with no mapping rule tying it to anything; the only
  severity guide in the plugin lives in the security skill at
  `skills/python-api-security/SKILL.md:10`.
- Ruff hook rule set is hardcoded (`scripts/ruff_post.py:20`):
  `E9,F,B,S,ASYNC` (minus `S` in tests), applied via `--extend-select` at line 22, so it adds
  to the project's config but the selection itself cannot be changed without editing code.
- Logging (`scripts/log.py:1-52`): `log.py` prepends free-text entries to `AI_log.md`. The
  command instructs one line of the form `review-backend: N files, severity counts, threshold,
  survivors` (`commands/review-backend.md:25-28`), which is the current candidates-to-survivors
  data source.
- Hooks (`hooks/hooks.json:1-21`): PreToolUse Bash matcher (lines 4-11) runs the commit gate;
  PostToolUse matcher `Edit|Write|MultiEdit` (lines 12-19) runs `scripts/ruff_post.py`. See
  section 3 for the MultiEdit finding.
- Tests now exist: `tests/` holds a 50-test `pytest` suite covering every script, including the
  dedupe clustering rules (verified by running the suite). The original proposal's "no tests
  exist" note referred to the pre-implementation state.

## 2. Prioritized proposals P1-P7

### P1. Deterministic dedupe instead of an LLM-only rule

Evidence: dedupe is one prose sentence the orchestrating model must execute while holding all
findings in context (`commands/review-backend.md:31`): "Merge findings; drop exact duplicates
(same file, line +/-3, same category) keeping the higher severity." No script enforces it.

Change: add `scripts/dedupe.py` (proposed, not written here) that reads JSON-lines findings on
stdin and emits deduped JSON-lines. Key each finding on `file + category + normalized code
snippet` (strip whitespace/comments from the `evidence`/`claim` before comparing), treat
line-number collisions as `abs(l1 - l2) <= 3` per the current rule, and keep the higher severity
per group (CRITICAL > HIGH > MEDIUM). Have `commands/review-backend.md:31` instruct: pipe merged
findings through `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dedupe.py"` and treat its output as the
only candidate set.

Metric: replaying the same batch of findings twice yields zero duplicate findings, and two
orchestration runs over the same diff report the same candidate count (deterministic
candidates -> N, verifiable against `AI_log.md`).

### P2. Unified severity taxonomy across all auditors

Evidence: every auditor emits `severity: CRITICAL|HIGH|MEDIUM`
(`agents/flask-fastapi-auditor.md:18`, `agents/agentic-tools-auditor.md:22`,
`agents/security-db-auditor.md:18`) but none of them carry a definition of what qualifies. The
only mapping in the plugin is `skills/python-api-security/SKILL.md:10` (CRITICAL =
unauthenticated or cross-tenant data access, RCE, injection; HIGH = privilege escalation, SSRF,
secret leakage, data loss on error paths; MEDIUM = missing hardening that needs another bug to
exploit). Report grouping by severity (`commands/review-backend.md:46`) and the `--block` gate
(`commands/review-backend.md:52`) therefore depend on each auditor's private judgment.

Change: extract the taxonomy from `skills/python-api-security/SKILL.md:10` into a shared
reference file and have all three auditor agents load it (or inline the three lines) before
assigning severity. Keep the existing enum untouched so no published schema changes.

Metric: 100% of emitted findings carry a severity whose definition matches a rubric band, i.e.
for a sample of N findings, all N are classifiable against the shared guide with zero "unclear
band" disputes in verifier scoring; tracked as band-coverage count per review round.

### P3. Fingerprint robustness for staged+unstaged mixes

Evidence: `scripts/common.py:25` computes
`git diff HEAD -- *.py` **or** falls back to `git diff --cached -- *.py`. In a git repo,
`git diff HEAD` normally covers staged and unstaged changes for tracked files, but any case
where it returns empty while staged content exists (e.g. `git diff HEAD` failing or an unusual
ref state) silently narrows the fingerprint to the cached diff only; conversely the fallback can
never see unstaged edits to tracked files when the first call returns text. Either way, a mixed
staging state can produce a fingerprint that does not change when it should.

Change: replace the `or` chain in `scripts/common.py:25` with a concatenation of all three
sources: `git diff HEAD -- *.py`, `git diff --cached -- *.py`, and `git diff -- *.py`, each
prefixed with a label so ordering is deterministic, before hashing untracked contents as today.

Metric: fingerprint stability test - staging a subset of modified files, unstaging one, and
editing again must produce a different fingerprint at every state; a test suite (see P7) asserts
fingerprint changes for: stage-only change, unstage-only change, working-tree-only edit. Zero
false "reviewed" states across the test matrix.

### P4. Configurable Ruff rule set for the PostToolUse hook

Evidence: `scripts/ruff_post.py:20` hardcodes the selection
(`E9,F,B,S,ASYNC`, minus `S` for tests) and passes it with `--extend-select` at line 22. A user
who wants different rules must edit the plugin source.

Change: read an override, in this order: environment variable
`PY_REVIEW_RUFF_SELECT` (and `PY_REVIEW_RUFF_SELECT_TESTS` for the test variant), else a
`[tool.py-backend-reviewer] ruff-select` key in the project's `pyproject.toml` (read with
stdlib `tomllib` on 3.11+, graceful skip otherwise), else today's hardcoded defaults. Validate
the value with a `ruff check --select <value>` dry probe or a regex for rule-code shape before
use; on invalid input, fall back to defaults and warn on stderr.

Metric: changing the enforced rule set requires zero code edits - verifiable by running the hook
with `PY_REVIEW_RUFF_SELECT=F,B` and confirming the finding set changes without touching
`scripts/ruff_post.py`.

### P5. Verifier evidence schema, cross-auditor dedupe input, and cap reconciliation

Evidence, four coupled gaps:

- The verifier output (`agents/confidence-verifier.md:18-19`) is
  `{"id","score","introduced_by_change","why"}` with `why` as free text ("two sentences max").
  The scoring rule at `agents/confidence-verifier.md:8` and the numbered rules at
  `agents/confidence-verifier.md:12-16` demand a citable trace for score >= 80
  (`agents/confidence-verifier.md:16`) but nothing checks that `why` actually contains a
  `file:line` citation.
- Dedupe happens before batching (batch of 8 per file, `commands/review-backend.md:32`), but
  dedupe only matches `file + line +/-3 + category` (`commands/review-backend.md:31`). Two
  auditors reporting the same root cause under different categories (framework vs security)
  survive dedupe and consume two verifier slots.
- Each auditor caps at 15 findings (`agents/flask-fastapi-auditor.md:15`,
  `agents/agentic-tools-auditor.md:19`, `agents/security-db-auditor.md:15`), so up to 45
  candidates per file can arrive for a batch size of 8 (`commands/review-backend.md:32`) - a
  file can generate 6 verifier batches; no priority ordering reconciles the caps with the
  batches.
- Severity bands (P2) and score bands (`commands/review-backend.md:33-38`) are independent
  scales; a CRITICAL auditor label does not bias or validate the verifier score.

Change: extend the verifier output schema to require `evidence: "file:line"` (a concrete
citation) whenever `score >= 80`, and make the orchestrator drop any `score >= 80` finding whose
`why`/`evidence` lacks a parseable `path:line` token. Before batching, group near-duplicates
across auditors (same file, overlapping line range, different category) into one batch entry
carrying both categories. Reconcile caps: after P1 dedupe, if a file has more than 8 candidates,
rank by auditor severity then category risk order and take the top 8 per batch, recording the
dropped remainder in the report metadata (`commands/review-backend.md:44`).

Metric: zero reported findings at score >= 80 lack a `file:line` citation in the report
(automatable grep over `code-review/` output); cross-auditor duplicates surviving into reports =
0 on a fixed test corpus; verifier batches per file bounded by ceil(candidates/8) with the
dropped count visible in report metadata.

### P6. Remove the duplicate flask auditor bullet

Evidence: `commands/review-backend.md:20-21` contains the identical bullet twice
("`flask-fastapi-auditor`: framework lifecycle, async/event-loop safety, DI, schemas,
transactions."). It wastes prompt tokens and invites the orchestrator to launch the same agent
twice per group.

Change: delete one of the two lines in `commands/review-backend.md:20-21`.

Metric: a fresh review of the same diff launches exactly 3 audit agents per group (or 4 with
the security auditor counted once), checkable in the report metadata "agents run" field
(`commands/review-backend.md:44`).

### P7. pytest suite for the scripts (none exist)

Evidence: `scripts/scope.py`, `scripts/commit_gate.py`, `scripts/common.py`, `scripts/stamp.py`,
`scripts/ruff_post.py`, and `scripts/log.py` have no tests anywhere in the plugin.

Change: propose (not written here) a `tests/` directory with pytest files per script:

- `test_scope.py`: `paths` mode in a non-git tmpdir (the `os.getcwd()` fallback at
  `scripts/scope.py:9`); stack-detection fixtures for flask/fastapi/pydantic v2 regexes at
  `scripts/scope.py:40-56`; agentic file discovery at `scripts/scope.py:57-74`.
- `test_common.py`: fingerprint stability matrix per P3, including untracked-file hashing.
- `test_commit_gate.py`: git-commit regex variants at `scripts/commit_gate.py:14` (chained
  commands, aliases), `PY_REVIEW_SKIP` bypass at lines 16-17, exit-2 path at lines 32-36 with
  stdin JSON fixtures.
- `test_stamp.py`: "not a git repo" path at `scripts/stamp.py:6-8`; empty-fingerprint path.
- `test_ruff_post.py`: stdin JSON with non-`.py` path exits 0 (`scripts/ruff_post.py:12-13`);
  test-file rule-set switch at line 20; P4 override precedence.
- `test_log.py`: prepend semantics in `scripts/log.py:41-47`; no-git cwd fallback at
  `scripts/log.py:13-15`.

All tests must run with `python3 -I` and no git dependency except where a tmp git repo is
created by the fixture.

Metric: `python3 -m pytest tests/` exits 0 with >= 20 test cases covering every branch of
`scripts/common.py:22-34` and `scripts/commit_gate.py:14-36`; CI-less local run documented in
README as an optional dev command.

## 3. Claude Code mechanisms (verified citations)

All claims below were checked against the current doc pages listed; anything else is UNVERIFIED.

- Subagent model pinning (code.claude.com/docs/en/sub-agents.md): a subagent's `model`
  frontmatter field accepts `sonnet`, `opus`, `haiku`, `fable`, a full model ID, or `inherit`.
  All four agents here already pin `model: sonnet`
  (`agents/confidence-verifier.md:5`, `agents/flask-fastapi-auditor.md:5`,
  `agents/agentic-tools-auditor.md:5`, `agents/security-db-auditor.md:5`). Lever: pinning is a
  cost/quality knob - e.g. `agentic-tools-auditor` reads small config files and could plausibly
  run on `haiku`; the verifier must stay on `sonnet`+ (tracing real context). Any downgrade
  should be validated with the Measurement plan below.
- Skills preload into subagents (code.claude.com/docs/en/sub-agents.md): the `skills` frontmatter
  field preloads named skills into the subagent's context at startup ("The full content of each
  listed skill is injected into the subagent's context at startup", up to 32 names). Lever:
  instead of the current prose instruction at
  `agents/flask-fastapi-auditor.md:11` ("Load only the relevant skills...") and
  `agents/security-db-auditor.md:11`, declare `skills:` per agent where the stack is known up
  front, or keep prose if conditional loading by `stack` is required (preload is static, so the
  conditional stack match at `commands/review-backend.md:23` argues for keeping the prose
  instruction; preload only helps for always-on skills such as `python-api-security`).
- Skill frontmatter (code.claude.com/docs/en/skills.md): supported fields include `paths`
  ("Glob patterns for the files that activate this skill"), `when_to_use` ("Additional context
  for when Claude should invoke the skill... Appended to `description`"), and `user-invocable`
  (set `false` to hide from the `/` menu for background knowledge). Lever:
  `skills/python-api-security/SKILL.md` could carry `paths: ["**/*.py"]` so it activates on
  Python files, and `user-invocable: false` would make it pure background knowledge for
  auditors rather than a user-facing skill - though that changes the published surface, so it is
  a judgment call, not a default.
- MultiEdit matcher (code.claude.com/docs/en/hooks.md + tools-reference): the hooks doc states
  the PostToolUse matcher filters the `tool_name` field of the stdin JSON and gives `Edit|Write`
  as the example; neither the hooks page nor the current tools reference mentions `MultiEdit`
  anywhere (verified: zero occurrences of "MultiEdit" in the tools reference built-in tool list,
  which lists `Edit` and `Write` as the file-editing tools). So the `Edit|Write|MultiEdit`
  matcher at `hooks/hooks.json:14` likely has a dead arm: it cannot hurt (exact-match list, and
  an unmatched alternative simply never fires) but it signals the hook was written for an older
  tool set. UNVERIFIED: whether some Claude Code version still emits `MultiEdit` as a tool name;
  the docs do not mention it at all. Proposal: simplify the matcher to `Edit|Write` (or `Edit.*`
  only if multi-file edit tools return) after confirming on the installed Claude Code version.
- Task-to-Agent rename (code.claude.com/docs/en/sub-agents.md): "In version 2.1.63, the Task
  tool was renamed to Agent. Existing `Task(...)` references in settings and agent definitions
  still work as aliases." The command file lists `Task` in `allowed-tools`
  (`commands/review-backend.md:4`). Since aliases still work this is cosmetic; the proposal is to
  update to `Agent` at the next compatibility break, not now. Note the docs also say unknown
  frontmatter fields are ignored without error, so a stale name fails silently either way.
- Hook exit-2 semantics (code.claude.com/docs/en/hooks.md): "Blocking error: your hook exits 2.
  On events that can block, Claude Code stops the action." For PreToolUse this blocks the tool
  call, which is what `scripts/commit_gate.py:32-36` relies on; for PostToolUse, "the tool
  already ran" and exit 2 shows stderr to Claude, which is what `scripts/ruff_post.py:27-29`
  relies on. Both current uses match the documented behavior; no change needed.

## 4. Measurement plan

Goal: turn "review accuracy" into a number that can be tracked across versions of this plugin.

Data source: `AI_log.md` entries written by `scripts/log.py` (invoked per
`commands/review-backend.md:25-28`). Today the entry is free text: `review-backend: N files,
severity counts, threshold, survivors` - the candidates -> survivors funnel already exists but is
unparsed prose. Step 1 of the plan: make the entry machine-parseable, e.g.
`review-backend: candidates=23 survivors=7 crit=0 high=2 med=5 threshold=80 files=6 stack=fastapi`.

Procedure (golden-diff replay):

1. Build a golden corpus: 10-20 fixed diffs of a test Flask/FastAPI project, each with a
   human-annotated ground-truth list (finding present / absent, severity band). The corpus is
   static so every plugin version reviews identical inputs.
2. For each candidate plugin version, run `/py-backend-reviewer:review-backend` on each golden
   diff with a fixed `--threshold 80 --block HIGH`, writing reports to `code-review/`.
3. Score:
   - Precision = survivors that match a ground-truth finding / all survivors (false-positive
     rate is 1 - precision; this is the number the `confidence-verifier` is supposed to push up).
   - Recall = ground-truth findings that survive / all ground-truth findings (the number auditors
     and caps like `agents/flask-fastapi-auditor.md:15` limit).
   - Dedupe rate = duplicate report entries per report (P1 metric, expected 0).
   - Evidence rate = share of score >= 80 findings carrying a `file:line` citation (P5 metric).
   - Cost proxy = total agents launched per diff (P6 metric; auditor count x groups).
4. Record the tuple (version, precision, recall, dedupe rate, evidence rate, agents launched) as
   a parsed line appended to `AI_log.md` or a `docs/metrics.csv`; compare across versions before
   and after each proposal lands.

Acceptance example: P1 is accepted when dedupe rate is 0 across all golden diffs and replaying
the same batch twice yields identical candidate counts; P5 is accepted when evidence rate is 100%.

This plan makes every proposal in section 2 falsifiable: if a change does not move precision,
recall, dedupe rate, or evidence rate on the golden corpus, it is reverted or reworked.