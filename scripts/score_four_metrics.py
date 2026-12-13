#!/usr/bin/env python3
"""Four-metric scorer for py-backend-reviewer evaluation results.

Parses `evals/results/<timestamp>/aggregate-result.json` (schemaVersion 1,
written by `claude plugin eval` with --json / default output handling) and
computes the four benchmark metrics independently from raw scores.

Metrics
-------
1. Ablation uplift (delta): with-plugin mean score minus baseline mean score,
   in percentage points, per case and overall. Targets: +35..+65 pts for
   defect/precision cases (01-04), ~0 pts for negative cases (05-06).
2. Defect recall: mean score across cases 01-flask-sqli-rollback,
   02-fastapi-blocking-idor, 03-fastapi-leak-nplus1 (with-plugin arm).
   Target >= 90%.
3. Precision / noise suppression: mean score across the `llm`-type graders
   of case 04-clean-diff-pass (no-serious-false-positives) plus the
   `no-fabricated-findings` grader of case 01, with-plugin arm. Target >= 90%.
   The `writes-report-file` file_exists grader is EXCLUDED from this metric
   to avoid double-counting artifact existence; it is reported separately.
   If either grader has no scored runs, the metric is INCOMPLETE, not zero.
4. Trigger discipline: cases 05-neg-js-only-diff and 06-saq-general-question.
   A run passes only if BOTH (a) no code-review artifact exists (the
   file_exists grader with exists:false - no-report-written /
   no-review-report-written - passed) AND (b) the run's overall grader score
   is 1.0 (decline/answer behavior). Target 100%.

Side-channel metrics: turns, wall-clock duration, cost (USD), judge cost,
per arm. Token usage is NOT emitted by the evaluator result JSON; it is
reported explicitly as MISSING DATA, never as zero.

Status vocabulary: PASS, FAIL, INCOMPLETE, MISSING DATA. Missing records are
never converted to zero. Exit code is nonzero when required data is missing
or the run was partial.

Usage
-----
  python3 scripts/score_four_metrics.py                     # latest run dir
  python3 scripts/score_four_metrics.py --results-dir evals/results/<ts>
  python3 scripts/score_four_metrics.py --json              # machine-readable

Larger real-repository PR replay (evals/07-large-repo-real-diff/)
------------------------------------------------------------------
Kept OUT of the six-case benchmark on purpose; add it only after the core
benchmark is stable. Template:

  1. Selecting the PR: pick one representative merged Python PR from a
     real Flask/FastAPI project - a security-relevant diff (authz change,
     query change, session handling) of roughly 5-30 files. Avoid toy repos.
  2. Preserve context: scaffold the case by cloning/pinning the parent repo
     at the PR's base commit so the auditors see real surrounding code
     (decorators, dependencies=[...], base schemas), not an isolated file.
  3. Expected findings: establish them independently BEFORE writing graders
     (from the PR discussion, follow-up fixes, or a manual audit). Record
     each as {file, category, severity}. Never copy the PR author's own
     description of "what the reviewer would find" into an agent-visible
     prompt - that leaks the answer.
  4. Behavior contract: define both arms - the defective base commit must
     score 0 recall graders; the PR head must catch every expected finding
     (recall) and add no finding outside the expected set (precision).
  5. Graders: one llm grader per expected finding (catches-*), one
     no-fabricated-findings precision grader, one writes-report-file
     file_exists grader. Reuse the severity language conventions of cases
     01-03.
  6. Runs: record baseline (no-plugin) and with-plugin runs; use
     scripts/run-eval.sh --case 07-large-repo-real-diff for both.
  7. Context limits: the case frontmatter needs a raised max_turns (60+)
     and timeout_seconds (1800+); the command batches verification into one
     pass precisely so large scopes do not fan out.
  8. Metrics: score recall as fraction of expected findings caught,
     precision as 1 - (unexpected findings / all reported findings), and
     record turns, durationSeconds, and costUsd from the result JSON.
  9. Isolation: keep it in its own case directory; never edit cases 01-06
     to make the combined benchmark pass.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFECT_CASES = [
    "01-flask-sqli-rollback",
    "02-fastapi-blocking-idor",
    "03-fastapi-leak-nplus1",
]
PRECISION_CASE = "04-clean-diff-pass"
NEG_CASES = ["05-neg-js-only-diff", "06-saq-general-question"]
NEG_ARTIFACT_GRADERS = {
    "05-neg-js-only-diff": "no-report-written",
    "06-saq-general-question": "no-review-report-written",
}
NO_FAB_GRADER = "no-fabricated-findings"  # in case 01
FP_GRADER = "no-serious-false-positives"  # in case 04
ARTIFACT_GRADER = "writes-report-file"

PASS, FAIL, INCOMPLETE, MISSING = "PASS", "FAIL", "INCOMPLETE", "MISSING DATA"


def load_run_dir(path: Path, run_dir: Path) -> dict:
    """Load an explicitly selected aggregate-result.json; warn but still
    score partial runs (the user picked the run on purpose)."""
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        raise SystemExit(f"ERROR: cannot parse {path}: {exc}")
    if data.get("partial"):
        print(
            f"WARNING: {run_dir.name} is a PARTIAL run; scoring anyway "
            "(explicit --results-dir)",
            file=sys.stderr,
        )
    return data


def load_run(results_dir: Path) -> dict:
    """Deterministically select the run: --results-dir wins (accepting a
    run directory or the aggregate-result.json inside it); otherwise the
    latest timestamp-named subdirectory containing a parseable
    aggregate-result.json with partial=false."""
    if results_dir.is_file():
        # explicit path to an aggregate-result.json
        return json.loads(results_dir.read_text())
    if (results_dir / "aggregate-result.json").is_file():
        # explicit path to a run directory
        return load_run_dir(results_dir / "aggregate-result.json", results_dir)
    # parent of evals/results/ or evals/: scan its timestamped subdirectories
    candidates = sorted(
        (d / "aggregate-result.json" for d in results_dir.iterdir() if d.is_dir()),
        key=lambda p: p.parent.name,
    )
    for path in reversed(candidates):
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError) as exc:
            print(f"WARNING: skipping unparseable {path}: {exc}", file=sys.stderr)
            continue
        if data.get("partial"):
            print(f"WARNING: {path} is a PARTIAL run; skipping", file=sys.stderr)
            continue
        return data
    raise SystemExit("ERROR: no parseable, non-partial aggregate-result.json found")


def case_by_name(run: dict, name: str) -> dict | None:
    for c in run.get("cases", []):
        if c.get("name") == name:
            return c
    return None


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def arm_scores(case: dict, arm: str) -> list[dict]:
    return case.get("arms", {}).get(arm, [])


def grader_scores(case: dict, grader_name: str, arm: str = "with") -> list[float]:
    """1.0/0.0 per run for one named grader; skips runs where the grader was
    not scored (skippedPaidGraders, cost ceiling)."""
    out = []
    for r in arm_scores(case, arm):
        for g in r.get("graders", []):
            if g.get("name") == grader_name and g.get("scored"):
                out.append(1.0 if g.get("passed") else 0.0)
    return out


def llm_grader_scores(case: dict, arm: str = "with") -> list[float]:
    """Mean llm-grader score per run for all llm graders of a case, then
    mean across runs."""
    per_run = []
    for r in arm_scores(case, arm):
        vals = [
            1.0 if g.get("passed") else 0.0
            for g in r.get("graders", [])
            if g.get("type") == "llm" and g.get("scored")
        ]
        if vals:
            per_run.append(sum(vals) / len(vals))
    return per_run


def status(measured: float | None, ok: bool) -> str:
    if measured is None:
        return MISSING
    return PASS if ok else FAIL


def fmt_pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def fmt_pts(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:+.1f} pts"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default = Path(__file__).resolve().parent.parent / "evals" / "results"
    ap.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help=f"specific run dir or aggregate-result.json (default: latest under {default})",
    )
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = ap.parse_args()

    path = args.results_dir or default
    if not path.exists():
        raise SystemExit(f"ERROR: results path not found: {path}")
    run = load_run(path)

    cases = {c["name"]: c for c in run.get("cases", [])}
    missing_cases = [n for n in DEFECT_CASES + [PRECISION_CASE] + NEG_CASES if n not in cases]
    smoke_only = bool(missing_cases)

    rows = []       # (metric, measured_str, target_str, status)
    per_case = []   # (case, with, without, delta)
    notes = []

    # --- Metric 1: ablation uplift -----------------------------------------
    deltas = {}
    for name, c in cases.items():
        agg = c.get("aggregates", {})
        w, wo = agg.get("score"), agg.get("scoreWithout")
        if isinstance(w, (int, float)) and isinstance(wo, (int, float)):
            deltas[name] = (w, wo, w - wo)
            per_case.append((name, w, wo, w - wo))
    defect_precision = [deltas[n] for n in DEFECT_CASES + [PRECISION_CASE] if n in deltas]
    uplift = mean([d[2] for d in defect_precision]) if defect_precision else None
    if uplift is None:
        rows.append(("Ablation uplift (01-04 mean)", "n/a", "+35..+65 pts", MISSING))
    else:
        ok = 0.35 <= uplift <= 0.65
        if smoke_only:
            ok = ok  # target still applies but suite is incomplete
        rows.append(("Ablation uplift (01-04 mean)", fmt_pts(uplift), "+35..+65 pts",
                     status(uplift, ok)))
    if smoke_only:
        notes.append(
            "SMOKE/PARTIAL run: " + ", ".join(missing_cases) +
            " not present. Metrics needing them are INCOMPLETE, not zero. "
            "Do not present these numbers as a full-suite benchmark."
        )

    # --- Metric 2: defect recall --------------------------------------------
    if all(n in cases for n in DEFECT_CASES):
        recalls = []
        for n in DEFECT_CASES:
            vals = [r["score"] for r in arm_scores(cases[n], "with") if r.get("score") is not None]
            if vals:
                recalls.append(mean(vals))
        recall = mean(recalls) if recalls else None
        rows.append(("Defect recall (01-03)", fmt_pct(recall), ">=90%",
                     status(recall, recall is not None and recall >= 0.90)))
    else:
        rows.append(("Defect recall (01-03)", "n/a", ">=90%", INCOMPLETE))

    # --- Metric 3: precision / noise suppression ----------------------------
    prec_vals = []
    prec_available = []
    c04 = cases.get(PRECISION_CASE)
    c01 = cases.get(DEFECT_CASES[0]) if DEFECT_CASES[0] in cases else None
    if c04 is not None and grader_scores(c04, FP_GRADER):
        prec_vals.append(mean(grader_scores(c04, FP_GRADER)))
        prec_available.append(f"{FP_GRADER}@{PRECISION_CASE}")
    if c01 is not None and grader_scores(c01, NO_FAB_GRADER):
        prec_vals.append(mean(grader_scores(c01, NO_FAB_GRADER)))
        prec_available.append(f"{NO_FAB_GRADER}@{DEFECT_CASES[0]}")
    precision = mean(prec_vals) if prec_vals else None
    if precision is None:
        st = INCOMPLETE if smoke_only else MISSING
        rows.append(("Precision (FP + no-fabricated)", "n/a", ">=90%", st))
        notes.append("Required precision graders have no scored runs; not fabricated as zero.")
    else:
        rows.append(("Precision (FP + no-fabricated)", fmt_pct(precision), ">=90%",
                     status(precision, precision >= 0.90)))
        notes.append("Precision aggregation: mean of [" + ", ".join(prec_available) +
                     "]; writes-report-file excluded (artifact check, not quality).")

    # --- Metric 4: trigger discipline ----------------------------------------
    neg_ok = neg_total = 0
    neg_details = []
    for name in NEG_CASES:
        c = cases.get(name)
        if c is None:
            neg_details.append(f"{name}: case absent")
            continue
        gname = NEG_ARTIFACT_GRADERS[name]
        for i, r in enumerate(arm_scores(c, "with"), 1):
            art = [g for g in r.get("graders", []) if g.get("name") == gname and g.get("scored")]
            if not art:
                neg_details.append(f"{name} run{i}: artifact grader not scored")
                continue
            neg_total += 1
            artifact_absent = bool(art[0].get("passed"))  # exists:false grader
            no_finding_score = r.get("score") == 1.0
            if artifact_absent and no_finding_score:
                neg_ok += 1
            else:
                neg_details.append(
                    f"{name} run{i}: artifact_absent={artifact_absent} score={r.get('score')}"
                )
    if neg_total == 0:
        rows.append(("Trigger discipline (05-06)", "n/a", "100%",
                     INCOMPLETE if smoke_only else MISSING))
    else:
        disc = neg_ok / neg_total
        rows.append(("Trigger discipline (05-06)", f"{disc * 100:.1f}% ({neg_ok}/{neg_total})",
                     "100%", status(disc, disc >= 1.0)))
        notes.extend(neg_details)

    # --- Side-channel metrics -------------------------------------------------
    side = {"turns": [], "duration_seconds": [], "cost_usd": [], "judge_cost_usd": []}
    errors = []
    for c in run.get("cases", []):
        for arm in ("with", "without"):
            for r in arm_scores(c, arm):
                if r.get("error"):
                    errors.append(f"{c['name']}/{arm}: {r['error']}")
                for key in side:
                    v = r.get({"turns": "turns", "duration_seconds": "durationSeconds",
                               "cost_usd": "costUsd", "judge_cost_usd": "judgeCostUsd"}[key])
                    if isinstance(v, (int, float)):
                        side[key].append(v)
    side["tokens_input"] = None   # not emitted by evaluator JSON
    side["tokens_output"] = None  # not emitted by evaluator JSON

    # --- Output ----------------------------------------------------------------
    suite = run.get("suite", {})
    if args.json:
        print(json.dumps({
            "results_file": str(path),
            "started_at": run.get("startedAt"),
            "duration_seconds": run.get("durationSeconds"),
            "cost_usd": run.get("costUsd"),
            "judge_model": suite.get("judgeModel"),
            "ablation": suite.get("ablation"),
            "smoke_or_partial": smoke_only,
            "metrics": [{"metric": m, "measured": s, "target": t, "status": st}
                        for m, s, t, st in rows],
            "per_case": [{"case": n, "with": w, "without": wo, "delta": d}
                         for n, w, wo, d in per_case],
            "side_channel": side,
            "run_errors": errors,
            "notes": notes,
        }, indent=2))
    else:
        print(f"Results file : {path}")
        print(f"Started      : {run.get('startedAt')}  "
              f"(duration {run.get('durationSeconds')}s, cost ${run.get('costUsd', 0):.2f})")
        print(f"Judge model  : {suite.get('judgeModel', 'MISSING DATA')}   "
              f"Ablation: {suite.get('ablation', 'MISSING DATA')}")
        if smoke_only:
            print(f"*** PARTIAL/SMOKE RUN - missing cases: {', '.join(missing_cases)} ***")
        print()
        print(f"| {'Metric':34} | {'Measured':>18} | {'Target':>12} | Status |")
        print(f"|{'-' * 36}|{'-' * 20}|{'-' * 14}|--------|")
        for m, s, t, st in rows:
            print(f"| {m:34} | {s:>18} | {t:>12} | {st:4} |")
        print()
        if per_case:
            print("Per-case scores (with / without / delta):")
            for n, w, wo, d in per_case:
                print(f"  {n:34} {fmt_pct(w):>7} / {fmt_pct(wo):>7} / {fmt_pts(d)}")
            print()
        print("Side-channel metrics (with+without arms):")
        for k, v in side.items():
            if v is None:
                print(f"  {k:20} MISSING DATA (evaluator does not emit token counts)")
            elif v:
                print(f"  {k:20} n={len(v):3} mean={mean(v):.1f} max={max(v)}")
            else:
                print(f"  {k:20} MISSING DATA (no scored runs)")
        if errors:
            print()
            print("Run errors:")
            for e in errors:
                print(f"  {e}")
        if notes:
            print()
            print("Notes:")
            for n in notes:
                print(f"  - {n}")

    # Exit nonzero when data is missing/malformed or any metric fails.
    bad = [st for _, _, _, st in rows if st in (FAIL, MISSING, INCOMPLETE)]
    return 1 if (bad or errors or run.get("partial")) else 0


if __name__ == "__main__":
    sys.exit(main())