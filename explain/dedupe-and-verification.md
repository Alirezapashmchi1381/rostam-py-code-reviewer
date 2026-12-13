# Dedupe and adversarial verification

Two mechanisms keep the report honest: a deterministic deduper that collapses near-duplicate
findings before any tokens are spent verifying them, and a batched adversarial verification
stage where a skeptical agent tries to disprove every candidate.

## Deterministic dedupe (`scripts/dedupe.py`)

Before P1, dedupe was a prose sentence the orchestrating model had to execute by hand
(`docs/improvement.md:69-81`). Now it is code: merged auditor JSON lines go in on stdin,
deduplicated JSON lines come out on stdout. The module docstring
(`scripts/dedupe.py:1-15`) is the specification.

### Validation

Each line must be a JSON object with `file` and `category` as strings, `line` as an int
(booleans rejected), `severity` in {CRITICAL, HIGH, MEDIUM}, and a string `evidence` or
`claim`. Anything else is skipped with a message on stderr (line numbers included); the
pipeline never crashes on a malformed auditor line (`scripts/dedupe.py:41-63`).

### Clustering rules

Two findings are duplicates when ALL of these hold (`scripts/dedupe.py:66-90`):

1. Same `file`.
2. Same `category`.
3. Same normalized snippet: the `evidence` (or `claim`) text with `#` comments stripped and
   all whitespace removed (`scripts/dedupe.py:23-31`), so formatting-only differences compare
   equal.
4. Line proximity: `|line - anchor| <= 3`, where the anchor is the line of the FIRST finding
   that created the cluster. Proximity is compared only against the anchor, never against
   later members, so a chain of findings 3 lines apart cannot drift into one cluster.

The cluster key is therefore `(file, category, normalized_snippet)` plus the anchor check.

### Survivors

A cluster collapses to its highest-severity member (CRITICAL > HIGH > MEDIUM via
`SEVERITY_RANK`, `scripts/dedupe.py:20`); ties keep the first-seen object. Surviving findings
are emitted in input order of their clusters' anchors, each re-serialized with sorted keys
(`scripts/dedupe.py:85-95`). The process is fully deterministic: replaying the same batch
yields the same output, which is what makes the `candidates -> survivors` counts recorded in
the report metadata and in `AI_log.md` comparable across runs.

### Cross-auditor folding

The script only merges lines that share the exact category. The command adds a second,
model-executed pass on top (`commands/review-backend.md:34`): after the script, the
orchestrator re-checks findings from different auditors on the same file within 3 lines with
overlapping claims and folds them into one finding, keeping the strongest evidence. This
covers the case two auditors report one root cause under different categories
(`docs/improvement.md:147-151`).

## Batched adversarial verification

### Batching

After dedupe, findings are grouped by file and capped at the top 8 severity-ranked findings
per file (CRITICAL > HIGH > MEDIUM, ties by line number). Findings beyond the cap are
dropped and the dropped count per file is recorded in the report metadata as
`capped=<file>:<count>` (`commands/review-backend.md:35`). One `confidence-verifier` agent is
launched per batch, all in parallel (`commands/review-backend.md:36`).

### What each verifier does

The verifier (`agents/confidence-verifier.md`) assumes every finding in its batch is a false
positive until the code proves otherwise. Per finding it reads the full file, traces callers,
decorators, middleware, `Depends`/`dependencies=[...]`, blueprint `before_request`, global
error handlers, base schemas, and settings; asks whether the issue is mitigated elsewhere or
even reachable from user input; and checks whether the reviewed change introduced it via
`diff_cmd`. It scores 0-100 on the rubric reproduced in pipeline.md and agents-and-skills.md,
and only scores >= 80 with a concrete trace it can cite.

Output per finding is a JSON line:
`{"id","score","introduced_by_change","evidence","why"}` with `why` limited to two sentences
citing the file:line of the proof or of the mitigation.

### The evidence hard rule and the uncited drop

The verifier's own hard rule (`agents/confidence-verifier.md:21`): score >= 80 requires a
valid `"evidence": "<file>:<line>"` citation naming the exact proof location, and the path
must exist in the repository; anything unpointable scores <= 79. The orchestrator enforces
the same rule independently (`commands/review-backend.md:46`): every score >= 80 finding
without a valid citation is dropped and counted as `uncited=<count>` in the report metadata.
An uncited high-score finding can therefore never reach the report, from either direction.

### Filtering after verification

The final survivors are those with `score >= threshold` (default 80), `introduced_by_change =
true` in diff modes, and a valid evidence citation when the score is >= 80. They are grouped
by severity in the markdown report; see pipeline.md for the report format.