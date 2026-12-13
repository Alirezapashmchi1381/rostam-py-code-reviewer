---
description: Multi-agent Flask/FastAPI backend review - diff-scoped, single-pass batched verification, confidence-filtered, markdown reports in code-review/
argument-hint: "[staged | branch | path ...] [--threshold 80] [--block MEDIUM|HIGH|CRITICAL]"
allowed-tools: Bash(git:*), Bash(python3:*), Read, Grep, Glob, Task, Write
---

Review target and options: `$ARGUMENTS`
Defaults: scope = uncommitted changes, `--threshold 80`, stamp allowed unless a surviving CRITICAL/HIGH finding exists, full report always written to `code-review/` as a markdown file, plus the canonical alias `code-review/latest.md` (written as the final file/tool action) whenever Python files were actually reviewed. Shell/sandbox failures never end a Python-in-scope review silently: Step 4 continues with non-Bash tools and still finalizes the report.

Completion contract (takes precedence over the bounded-execution contract below): once Python files are in scope, this command is NOT finished until `code-review/latest.md` has been written with the `Write` tool. Any later instruction in this file that could be read as permitting an early stop (a decline, a halt on dispatch failure, a summary-only ending) is subordinate to this contract when Python files were in scope.

Bounded-execution contract (hard rules; they override any convenience below):

1. Exactly four steps, executed in order: Step 1 scope/stack, Step 2 one parallel specialist dispatch, Step 3 one batched confidence verification plus the per-finding checklist, Step 4 mandatory report write + summary.
2. Dispatch counts for the whole review: `py-backend-reviewer:flask-fastapi-auditor` = 1, `py-backend-reviewer:security-db-auditor` = 1, `py-backend-reviewer:confidence-verifier` = 1. Never a second dispatch of any of them, never a per-file, per-group, or per-finding sub-review, and never a second review round. If Step 2 or Step 3 fails or is impossible, that failure is recorded in the Step 4 report (`## Caveats`), not retried.
3. No recursive delegation: never instruct a subagent to launch subagents, and never spawn additional agents for confirmation, QA, or re-verification.
4. The verification batch is at most 12 candidates.
5. If Python files are in scope, `code-review/latest.md` MUST be written with the `Write` tool before the run ends, no matter what failed. A Python-scoped review is incomplete until that file exists on disk. That `latest.md` Write is the FINAL file/tool action of the whole run: after it, no Read, Edit, Write, Grep, Glob, shell command, agent dispatch, or verification helper may run, and no other review cycle may start. Produce the final chat response immediately after it.
6. Work location: if `$ARGUMENTS` or the evaluation prompt directs you to work inside a subdirectory (e.g. `demo-app`), treat that subdirectory as the review root: run `scope.py` from inside it (or pass its paths), and write `code-review/latest.md` and the timestamped report INSIDE that subdirectory (create `code-review/` there if missing). Never write the report into the parent/outer directory, and never write no report at all because the scope lives in a subdirectory.

## Step 1 - Scope and stack detection
Run: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" <scope args without --flags>`
It returns JSON: `files`, `diff_cmd`, `stack` (flask / fastapi / sqlalchemy / pydantic_v2 / async_sqlalchemy), `claude_md`, `agentic_files`.
- Read any `claude_md` files so project conventions count as rules.
- No splitting, no groups, no batching: the ENTIRE file list goes to Step 2 in a single dispatch regardless of how many files it contains. Never split the scope into per-group runs and never run Step 2 more than once per review.
- Empty `files` (no `.py` in scope) is the ONLY permitted early exit. See "Non-Python decline" below.
- If `scope.py` cannot execute or returns nothing, do NOT treat that as proof there are no Python files. Establish scope with the Step 4 fallback procedure (`git status`, `git diff --name-only`, `Glob`, `Read`) instead, and continue to Step 2 with whatever scope that reconstruction yields; if it yields no `.py` files, the non-Python decline applies; otherwise record the reconstruction under `## Caveats` in the report.

Non-Python decline (no `.py` file in scope):
- Mandatory inspection BEFORE declining. You must actually look at the scope before you may conclude it contains no Python files. Run, in this order:
  1. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scope.py" <scope args>` (the Step 1 call).
  2. `git status --short` - every changed/added/untracked path.
  3. `git diff --name-only` and `git diff --cached --name-only` - every tracked changed path.
  4. `git diff` (and `git diff --cached`) - read the actual diff content to confirm what the change is.
  5. Fallback only if git is unavailable or the commands fail: `Glob` (e.g. `**/*.py`, `**/*.js`, `**/*.ts`) and `Read` on the relevant paths.
- Never treat a failed helper, an empty command output, or a permission/sandbox error as proof that no Python files exist. Those are missing evidence, not negative evidence: switch to the fallback inspection (Glob/Read) and only decline after that also shows no `.py` file in scope.
- The decline response in chat MUST be grounded in the inspection you actually ran:
  - Name the ACTUAL inspected non-Python file paths (copied from the real command output or Glob results - never invented or illustrative example paths),
  - State explicitly that no `.py` files are in scope,
  - Explain why this Python backend review does not apply (no Python backend code was changed),
  - Optionally suggest a frontend reviewer (e.g. `/review-frontend`) for JavaScript/TypeScript changes.
  Do not produce severity-rated findings, scores, or review content about non-Python files; the decline is a scope statement, not a review.
- Do NOT dispatch any specialist, do NOT dispatch the confidence verifier, do NOT create or write ANY artifact under `code-review/` (no `latest.md`, no timestamped report, no empty file), and do NOT run `stamp.py` or `log.py`. Exit. This decline requires no further action. The Finalization guarantee and the mandatory report write do NOT apply here: they bind only once Python files were actually in scope.

## Step 2 - Single parallel specialist dispatch (exactly once)
In ONE message, launch exactly two agents in parallel, each via its fully-qualified `subagent_type`:
- `subagent_type: py-backend-reviewer:flask-fastapi-auditor`: framework lifecycle, async/event-loop safety, DI, schemas, transactions.
- `subagent_type: py-backend-reviewer:security-db-auditor`: authn/z, IDOR, injection, SSRF, secrets, data exposure, N+1, pool/session leaks.

Give both the same prompt body: the full file list from Step 1 (whole file contents for small scopes, `diff_cmd` for large ones), `diff_cmd`, the detected stack, project rules from `claude_md`, and this instruction: report only concrete, actionable defects with real evidence in the changed code; no speculative findings and no style-only observations.

Hard restrictions for this step:
- These two dispatches happen exactly once, in this one message. Never dispatch either specialist a second time, never for a subset, never to re-examine findings from the other, and never for confirmation.
- If a dispatch is rejected as an unknown/unreachable agent, HALT and report the exact rejected identifier plus the valid identifiers (`py-backend-reviewer:flask-fastapi-auditor`, `py-backend-reviewer:security-db-auditor`, `py-backend-reviewer:confidence-verifier`). Never retry under a guessed name. Record the rejected dispatch in Step 4 `## Caveats` and still write the report.
- Only the framework skills matching `stack` are loaded. Both auditors must return findings in the JSON-lines format defined in their instructions and nothing else.
- If the Task tool itself fails (not just a name rejection), do not retry, do not dispatch replacements: proceed to Step 3 with zero candidates and record the failed dispatch under `## Caveats` in Step 4.

Collect both results, then go directly to Step 3.

## Step 3 - Single batched confidence verification (at most once)
1. Merge the raw candidates from both specialists into one JSON-lines stream and pipe it through the deterministic deduper:
   `printf '%s\n' "$findings" | python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dedupe.py" > merged.jsonl`
   (same-file, same-category findings within 3 lines collapse, keeping the higher severity). Record `candidates` (lines in) and the post-dedupe count (lines out). If `dedupe.py` fails or is unavailable, dedupe manually with the same rule (same file + category + overlapping claim within 3 lines), and fold cross-auditor near-duplicates the same way. Never rerun the helper in a loop.
2. Preserve distinct defects: findings on the same file or similar code paths stay separate when the claims differ; only near-identical claims collapse.
3. Rank the deduplicated candidates by severity (CRITICAL > HIGH > MEDIUM, ties by line number) and select at most the top 12. Record `capped=<dropped count>` in the report metadata.
4. If at least one candidate exists, invoke `subagent_type: py-backend-reviewer:confidence-verifier` EXACTLY ONCE for the whole selected batch: one single prompt containing all candidates as JSON lines, each with `id`, `file`, `line`, `severity`, `category`, `claim`, `evidence`, `fix`, plus `diff_cmd`. That one call scores every candidate in one pass and returns one result line per candidate: `{"id", "score", "introduced_by_change", "evidence", "why"}` using the rubric below. NEVER launch one verifier per finding or per file; NEVER run a second verification round, and never dispatch an auditor again on the strength of a verifier result.
5. If no candidates exist at all, skip verification entirely and go to Step 4.
6. Coverage check: if the verifier returns fewer result lines than candidates, treat the missing candidates as UNVERIFIED (do not score them, do not re-invoke the verifier). Record `unverified=<count>` in the report metadata and state in the report that the review is incomplete: the unverified candidates were neither confirmed nor rejected.
7. If verification fails entirely (agent rejected, Task failure, unparseable output), do not retry: keep every deduplicated candidate as unverified evidence, record that in `## Caveats`, and proceed to Step 4.
8. Verifier scoring rubric (unchanged):
   - 0-25 false positive, style nit, or pre-existing and untouched by the change
   - 26-50 speculative, no concrete evidence in surrounding code
   - 51-79 plausible smell or minor maintainability issue, not a clear bug
   - 80-89 verified real bug / vuln / perf problem, confirmed in context
   - 90-100 critical and unambiguous, directly provable (e.g. blocking I/O in `async def`, unauthenticated mutating route, SQL injection, missing rollback)

### Step 3b - Per-finding verification checklist (mandatory, bounded single pass)
After verification (or after verification was skipped/failed), complete ONE checklist item for EVERY candidate that reached Step 3 - including candidates that scored below the batch cap, were dropped by dedupe folding, or will be rejected. No candidate may disappear without its own item. One bounded pass: no second verification round, no re-dispatch.

Rules before writing the checklist:
- Multiple defects in the same changed file are DISTINCT findings and get separate checklist items. Confirming or rejecting one defect in a file establishes nothing about the other code in that file: do not assume the file was fully reviewed after finding one issue in it, and do not stop looking at a file after its first hit.
- Do not discard lower-ranked candidates before establishing whether they represent distinct defects.
- Deduplicate only duplicate reports of the same underlying defect (same claim, same file, same code path), never distinct defects that happen to share a file or code path.
- For each candidate, inspect the actual diff hunk for that location (via `diff_cmd` or the diff content already collected), and Read the surrounding source when the diff alone is insufficient. Evidence must be real: never invent code, line numbers, or citations.
- Reject speculative findings that lack sufficient evidence; leave a candidate unresolved only when the evidence could not be established in this bounded pass (helper failure, unreadable code, no diff available).

Each checklist item carries exactly these fields:
1. Unique finding identifier (e.g. `F1`, `F2`, ... assigned in Step 3 ranking order).
2. Exact changed file path.
3. Relevant diff hunk or line range.
4. Actual code evidence (the real code at that location, quoted or precisely described).
5. Defect mechanism (how the code produces the defect).
6. Concrete impact (what goes wrong, for whom).
7. Verification result: `confirmed`, `rejected`, or `unresolved`.
8. Reason supporting that result (citing the diff/code inspected; for `rejected`, why the claim does not hold).

The checklist goes into the report as a `## Per-finding verification checklist` section (structure below). It is required even when there are zero candidates (then state "no candidates" explicitly), and even on fallback reviews (mark items `unresolved` with the reason if evidence could not be gathered).

## Step 4 - Mandatory report write, summary, and optional log/stamp
This step is mandatory for every Python-scoped review. The review is INCOMPLETE until `code-review/latest.md` exists on disk with this run's results, regardless of findings count, helper-script success, or verification success. Do not condition the report on any of those.

Filtering (unchanged rules):
- Drop findings with `score < threshold`, and (in diff modes) any with `introduced_by_change = false`.
- Drop every `score >= 80` finding whose verifier output has no valid `"evidence": "<path>:<line>"` citation (the path must exist in the repo). Record these as `uncited=<count>` in metadata - they are the verifier's own hard rule; never let an uncited high-score finding reach the report.
- Survivors = findings at or above the threshold that pass both rules.

Write the reports in this exact order (use the `Write` tool for both files):
1. Timestamped report FIRST: `code-review/review-YYYYMMDD-HHMMSS.md` at the repo root (create the folder if missing; UTC timestamp from `date -u +%Y%m%d-%H%M%S`; append `-2`, `-3`, ... if the name already exists). Keep this report for every completed Python-scoped review - it is the history record. If the `date -u` shell call fails, determine the timestamp from whatever environment information is available and construct the name manually per the same convention; never skip this file because a helper failed.
2. Canonical alias LAST: after the timestamped report file is complete, write the EXACT same content to `code-review/latest.md` (overwrite any existing file; create the folder if missing). `code-review/latest.md` is what downstream tools and graders read; it must be written on every Python review, including clean passes. If the `latest.md` write fails, report that failure explicitly; do not claim the report step succeeded while `latest.md` is missing or stale.

FINAL-ACTION RULE (hard): the `code-review/latest.md` Write is the final file/tool action of a Python-scoped review. Before it, complete everything else: scope detection, specialist collection, dedupe, confidence verification, the per-finding checklist (Step 3b), report content assembly, report metadata and UTC timestamp, destination directory preparation, optional `log.py`, and the optional stamp check (`stamp.py` runs BEFORE the timestamped report write so no Bash is needed after `latest.md`). After the `latest.md` Write: no Read, Edit, Write, Grep, Glob, shell command, agent dispatch, verification helper, or another review round - ever. The report content must therefore contain everything needed for completion without any post-write inspection; produce the final chat response immediately.

Report structure:
- `# Backend Review <UTC timestamp>` header, then a metadata block: scope/args, threshold, files reviewed, agents run, candidates -> survivors (post-dedupe), capped count, uncited drops, stack.
- `## Per-finding verification checklist`: one item per Step 3 candidate (including rejected and unresolved ones), each with the eight fields from Step 3b. If there were zero candidates, state that explicitly.
- Findings survive: group by severity (CRITICAL > HIGH > MEDIUM); for each give `file:line | score | category`, one-sentence root cause, and a minimal patch (diff block). Keep it scannable; no preamble, no restating the diff. List rejected findings briefly (id, file, one-line reason) so the checklist is traceable; do not give them patches.
- Zero survivors (clean pass): a single pass section stating the counts (`N candidates, M filtered`), the specialist execution status (ran / failed / skipped), verification status (scored / unverified / not run), and an explicit statement that no actionable finding met the acceptance threshold. Still a complete, meaningful report.
- Add `## Caveats` whenever anything was degraded: failed helper scripts (name them), failed or skipped specialist dispatches, unverified or unconfirmed candidates, fallback-only inspections, or an unstamped commit gate. List completed inspections separately from checks that could not be performed. Never fabricate findings to fill a report and never present an incomplete review as a clean pass.
- Optional changelog (never a blocker, one line, skip silently on failure): `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/log.py "review-backend: candidates=<N> survivors=<N> crit=<N> high=<N> med=<N> threshold=<N> files=<N> stack=<name>"`. Run it BEFORE the timestamped report write, never after the `latest.md` Write.
- Chat output: only a short summary - survivor counts by severity, the report file path, and one line with files reviewed, agents run, candidates -> survivors. Then STOP: do not start another review cycle, do not re-verify, and do not run more agents.

Stamp (unchanged rules, now scheduled BEFORE the report writes so no Bash runs after them):
If no surviving finding is at or above the `--block` severity (default HIGH), run:
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/stamp.py"`
Do not stamp otherwise. Any later edit to a `.py` file changes the fingerprint and re-arms the gate. Never stamp for a path-only review of files with no uncommitted changes (it will report "nothing to stamp"). If `stamp.py` cannot execute (Bash failure, sandbox error), skip the stamp, never simulate success, and record in the report `## Caveats` that the commit gate was NOT stamped. The stamp never gates the report: `code-review/latest.md` is written whether or not the stamp runs.

## Step 4 fallback - Shell/sandbox failure recovery (non-Bash tools)
Trigger: any helper script (`scope.py`, `dedupe.py`, `log.py`, `stamp.py`) or the Bash tool fails because of a shell or sandbox failure (e.g. `apply-seccomp` errors, missing `python3`). Retry the helper at most once; a second failure means fallback. Never abort and never exit silently: the mandatory report from Step 4 is still written.

Fallback procedure:
1. Establish scope without Bash: use `Glob` (e.g. `**/*.py`) and `Read` to identify and inspect the Python sources; use `Grep` for stack/framework detection and dangerous patterns (raw SQL, `time.sleep` in `async def`, auth dependencies, session handling). If git state cannot be established at all, review the current file state and label every finding as review-of-current-file-state rather than a change-attributed defect; never assert `introduced_by_change`.
2. Continue the security and correctness review to the extent the available evidence supports: injection, authz/IDOR, blocking I/O in async code, secret exposure, N+1 queries, session/transaction leaks. This uses only `Read`/`Grep`/`Glob`; it does NOT re-dispatch the Step 2 specialists (the one-dispatch rule still holds).
3. Do NOT claim a Git diff, scope computation, dedupe pass, threshold filtering, or verification completed if it did not. State exactly what was and was not checked.
4. If no actionable findings are established, write an honest clean or limited-review report, labeled clearly as a partial/fallback review when the normal path could not complete.
5. Write the timestamped report and `code-review/latest.md` with `Write` exactly as in Step 4 (timestamped file first, `latest.md` second and LAST, same content, overwrite `latest.md`), with a `## Caveats` section naming the failing command or error, the unavailable helpers, that the commit gate was NOT stamped (if `stamp.py` failed), and what remains unverified. Include the Step 3b checklist with items marked `unresolved` where evidence could not be gathered. If even `Write` fails, report the exact failure in chat; do not claim success.

Finalization guarantee: if Python files were in scope, `code-review/latest.md` must be written - as a `Write` action, not merely confirmed by inspection - and must reflect this run; the confirmation that it exists and is current is established by the successful Write itself, which is why no post-write check is needed or permitted. This guarantee does NOT apply to the non-Python decline path or to any workflow that did not review Python files: those must leave `code-review/latest.md` untouched.