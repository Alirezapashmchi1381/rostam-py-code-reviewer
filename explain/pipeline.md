# The review pipeline, step by step

The pipeline is defined end to end in `commands/review-backend.md` (v2.1.0). The command
accepts `[staged | branch | path ...] [--threshold 80] [--block MEDIUM|HIGH|CRITICAL]`
(`commands/review-backend.md:3`). Defaults: scope = uncommitted changes, threshold 80, stamp
allowed unless a surviving CRITICAL/HIGH finding exists, full report always written to
`code-review/` (`commands/review-backend.md:8`).

## Step 1 - Resolve scope (`commands/review-backend.md:10-15`)

Run `scripts/scope.py <scope args without --flags>`. It prints JSON with `files`, `diff_cmd`,
`stack` (boolean flags for flask / fastapi / sqlalchemy / pydantic / pydantic_v2 /
async_sqlalchemy), `claude_md`, and `agentic_files`.

- Empty `files` means stop, but still audit `agentic_files` if any exist.
- Any `claude_md` files (CLAUDE.md, AGENTS.md, .claude/CLAUDE.md) are read so project
  conventions count as review rules.
- More than 25 files, or a very large diff, splits `files` into groups of ~10; Step 2 runs
  once per group, all groups in parallel.

## Step 2 - Parallel specialist audit (`commands/review-backend.md:17-22`)

In ONE message (per group), launch three subagents in parallel. Dispatch uses the
fully-qualified `subagent_type` values (`py-backend-reviewer:<name>`,
`commands/review-backend.md:17-22`), not bare role names: an unreachable or rejected
dispatch must halt the review, never be retried under a guessed name.

- `py-backend-reviewer:agentic-tools-auditor` - CLAUDE.md / AGENTS.md / agent tooling
  configs, fed with `agentic_files` from the scope JSON.
- `py-backend-reviewer:flask-fastapi-auditor` - framework lifecycle, async/event-loop
  safety, DI, schemas, transactions.
- `py-backend-reviewer:security-db-auditor` - authn/z, IDOR, injection, SSRF, secrets,
  data exposure, N+1, pool/session leaks.

Only the framework skills matching the detected `stack` are loaded. All agents must return
findings as JSON lines in the schema defined in their own instructions and nothing else.

## Step 2b - Optional AI_log.md change log (`commands/review-backend.md:24-28`)

If a review ran (any findings, or a pass line) OR the agentic audit produced findings, record
it by running:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/log.py "review-backend: candidates=<N> survivors=<N> crit=<N> high=<N> med=<N> threshold=<N> files=<N> stack=<name>"
```

`candidates` is all findings before dedupe; `survivors`/`crit`/`high`/`med` are the counts
after Step 4 filtering; `stack` is the primary detected stack (or `none`). `scripts/log.py`
prepends the entry (with a timestamp and the last 8 commits) above older ones in `AI_log.md`
at the repo root. This line is the plugin's machine-parseable record of the
candidates-to-survivors funnel across versions.

## Step 3 - Dedupe, then batched adversarial verification (`commands/review-backend.md:30-42`)

1. Merge all auditor outputs into one JSON-lines stream and pipe through
   `scripts/dedupe.py`; record `candidates` (lines in) and `survivors` (lines out).
2. Additionally fold cross-auditor near-duplicates (different auditors, same file, within
   3 lines, overlapping claims) into one finding, keeping the strongest evidence.
3. Group by file, cap each batch at the top 8 severity-ranked findings per file (CRITICAL >
   HIGH > MEDIUM, ties by line). Overflow is dropped and recorded as `capped=<file>:<count>`
   in the report metadata.
4. Launch one `py-backend-reviewer:confidence-verifier` per batch, all in parallel, using
   the fully-qualified `subagent_type`. A rejected or unreachable dispatch halts the
   review; never retry it under a guessed name.
5. Each verifier returns `{"id", "score", "introduced_by_change", "why"}` per finding using
   the 0-100 rubric: 0-25 false positive or pre-existing/untouched; 26-50 speculative;
   51-79 plausible smell, not a clear bug; 80-89 verified real bug/vuln/perf problem;
   90-100 critical and directly provable (e.g. blocking I/O in `async def`, unauthenticated
   mutating route, SQL injection, missing rollback).

See dedupe-and-verification.md for the clustering rules and the verifier details.

## Step 4 - Filter and report (`commands/review-backend.md:44-54`)

- Drop findings with `score < threshold`; in diff modes, also drop any with
  `introduced_by_change = false`.
- **Uncited-drop rule**: drop every `score >= 80` finding whose verifier output has no valid
  `"evidence": "<path>:<line>"` citation (the path must exist in the repo). Record the count
  as `uncited=<count>` in the report metadata. The command states this never lets an uncited
  high-score finding reach the report; the verifier enforces the same rule on its own side
  (`agents/confidence-verifier.md:21`).
- Write the FULL report to `code-review/review-YYYYMMDD-HHMMSS.md` (UTC timestamp via
  `date -u +%Y%m%d-%H%M%S`, suffix `-2`, `-3`, ... on collision; folder created if missing).
- Report structure: a `# Backend Review <UTC timestamp>` header, a metadata block (scope/args,
  threshold, files reviewed, agents run, candidates -> survivors, capped counts per file,
  uncited drops, stack), then either a single pass section (`N candidates, M filtered`) or
  survivors grouped by severity, each as `file:line | score | category` with a one-sentence
  root cause and a minimal patch diff block. No preamble, no restating the diff.
- Print to chat only a short summary (survivor counts by severity) plus the report path,
  ending with one line: files reviewed, agents run, candidates -> survivors.

## Step 5 - Stamp (`commands/review-backend.md:56-59`)

If no surviving finding is at or above the `--block` severity (default HIGH), run
`scripts/stamp.py`, which writes the current uncommitted-`.py` fingerprint to
`<git-dir>/claude-py-review-stamp`. Any later edit to a `.py` file changes the fingerprint
and re-arms the commit gate. The command explicitly says: never stamp for a path-only review
of files with no uncommitted changes (the script then reports "nothing to stamp",
`scripts/stamp.py:11`).