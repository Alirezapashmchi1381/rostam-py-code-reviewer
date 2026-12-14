#!/usr/bin/env bash
# run-eval.sh - hardened evaluation runner for py-backend-reviewer.
#
# Wraps `claude plugin eval` with:
#   - user-namespace pre-flight (fails fast, never burns tokens on a broken sandbox)
#   - bounded, safe OMC hard-link cleanup before evaluation
#   - model routing: agent model via ANTHROPIC_MODEL, judge isolated via --judge-model
#   - smoke / full-suite / ablation modes against the real evaluator CLI
#
# Usage:
#   scripts/run-eval.sh smoke                 # one-case gate: 01-flask-sqli-rollback, 1 run
#   scripts/run-eval.sh full                  # Phase 2: all 6 cases, 5 runs, ablation
#   scripts/run-eval.sh full --runs 3         # override run count
#   scripts/run-eval.sh --case 04-clean-diff-pass --runs 1
#   scripts/run-eval.sh --ablation none ...   # ablation mode passthrough
#
# Exit codes are propagated from `claude plugin eval`. Results are written by the
# evaluator to evals/results/<UTC-timestamp>/ and are never overwritten.

set -euo pipefail

PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RESULTS_DIR="$PLUGIN_ROOT/evals/results"

# Model routing (agent side). Override with AGENT_MODEL=... only if the local
# proxy serves a different agent-model id.
AGENT_MODEL="${AGENT_MODEL:-qwen4.35}"
# Judge is a separate responsibility and must never be the agent model.
JUDGE_MODEL="${JUDGE_MODEL:-sonnet}"

usage() {
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
  exit "${1:-0}"
}

die() {
  echo "ERROR: $*" >&2
  exit 1
}

# ---------------------------------------------------------------------------
# Argument parsing: mode + passthrough flags for `claude plugin eval`.
# ---------------------------------------------------------------------------
MODE=""
PASSTHROUGH=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    smoke)
      [[ -z "$MODE" ]] || die "conflicting modes: smoke given twice"
      MODE="smoke"
      shift
      ;;
    full)
      [[ -z "$MODE" ]] || die "conflicting modes: full given twice"
      MODE="full"
      shift
      ;;
    --help|-h)
      usage 0
      ;;
    *)
      PASSTHROUGH+=("$1")
      shift
      ;;
  esac
done

if [[ -z "$MODE" ]]; then
  # No mode keyword: require at least --case, else default to smoke guidance.
  case " ${PASSTHROUGH[*]-} " in
    *" --case "*) MODE="custom" ;;
    *) echo "No mode or --case given. Expected 'smoke', 'full', or explicit flags." >&2; usage 1 ;;
  esac
fi

# ---------------------------------------------------------------------------
# Mode defaults (passthrough flags always win).
# ---------------------------------------------------------------------------
has_flag() { case " ${PASSTHROUGH[*]-} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

if [[ "$MODE" == "smoke" ]]; then
  has_flag --case      || PASSTHROUGH+=(--case 01-flask-sqli-rollback)
  has_flag --runs      || PASSTHROUGH+=(--runs 1)
  has_flag --scaffold  || PASSTHROUGH+=(--scaffold)
  has_flag --ablation  || PASSTHROUGH+=(--ablation with-without)
fi

if [[ "$MODE" == "full" ]]; then
  has_flag --runs      || PASSTHROUGH+=(--runs 5)
  has_flag --ablation  || PASSTHROUGH+=(--ablation with-without)
fi

# Custom single-case runs (e.g. `--case 03-fastapi-leak-nplus1 --runs 1`) need
# the case's scaffold_script too: without --scaffold the eval runs against an
# unstaged workspace and fixture-based cases see no fixture. Cases without a
# scaffold_script are unaffected.
if [[ "$MODE" == "custom" ]]; then
  has_flag --scaffold  || PASSTHROUGH+=(--scaffold)
fi

# Shared invariants: judge isolation, tool grants, trust, no publishing.
has_flag --judge-model || PASSTHROUGH+=(--judge-model "$JUDGE_MODEL")
has_flag --allow-tools || PASSTHROUGH+=(--allow-tools Skill Bash Read Write Edit Task Grep Glob)
has_flag --trust-plugin || PASSTHROUGH+=(--trust-plugin)
has_flag --no-publish   || PASSTHROUGH+=(--no-publish)

# Guard against judge/agent collision.
if has_flag --judge-model; then
  for i in "${!PASSTHROUGH[@]}"; do
    if [[ "${PASSTHROUGH[$i]}" == "--judge-model" ]]; then
      if [[ "${PASSTHROUGH[$((i+1))]}" == "$AGENT_MODEL" ]]; then
        die "refusing to run: judge model equals agent model ($AGENT_MODEL); qwen4.35 must not judge its own outputs"
      fi
    fi
  done
fi

# ---------------------------------------------------------------------------
# Command validation.
# ---------------------------------------------------------------------------
for cmd in claude find python3; do
  command -v "$cmd" >/dev/null 2>&1 || die "required command not found: $cmd"
done

# ---------------------------------------------------------------------------
# Pre-flight 1: user-namespace capability. `claude plugin eval` sandboxes its
# child runs with user namespaces; on a restricted host every Bash call fails
# with apply-seccomp errors and the whole evaluation is wasted.
# ---------------------------------------------------------------------------
if ! unshare -Ur true 2>/dev/null; then
  cat >&2 <<'EOF'
ERROR: The current host/container does not support the required user-namespace
operation (`unshare -Ur true` failed). Stopping before any evaluation runs -
no `claude plugin eval` invocation, no model tokens consumed.

Remediation (pick one):
  1. Docker: recreate the container with
       --security-opt seccomp=unconfined --security-opt apparmor=unconfined
  2. Run this evaluation on a standard Linux or macOS host with supported
     user-namespace capability.

Do not retry in the same environment; the sandbox limitation is not transient.
EOF
  exit 3
fi

# ---------------------------------------------------------------------------
# Pre-flight 2: OMC hard-link cleanup.
# OMC state can leave hard-linked duplicates of generated artifacts under
# .omc/. A hard-linked file shares content with another path, so an edit
# through one path mutates the other. Break the link for clearly identified
# generated OMC artifacts only. Everything else hard-linked is unexpected and
# is reported, never touched.
# ---------------------------------------------------------------------------
clean_hardlinks() {
  local broken=0 unexpected=0 f
  # -links +1: regular files with link count > 1. Symlinks are not followed
  # (-type f only matches regular files; find does not follow symlinks by
  # default without -L).
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    case "$f" in
      ./.omc/*)
        # Generated OMC artifact: break the hard link by replacing the inode
        # with a copy (contents preserved, no deletion of tracked data).
        cp --preserve=mode,timestamps -- "$f" "$f.omc-unlinked.tmp" \
          && mv -- "$f.omc-unlinked.tmp" "$f"
        broken=$((broken+1))
        ;;
      *)
        # Tracked source, eval rubric, or excluded directory: do NOT modify.
        echo "UNEXPECTED hard-linked file (left untouched, inspect manually): $f" >&2
        unexpected=$((unexpected+1))
        ;;
    esac
  done < <(find . -path ./.git -prune -o -type f -links +1 -print 2>/dev/null)

  if (( unexpected > 0 )); then
    die "found $unexpected unexpected hard-linked tracked/excluded file(s); resolve them manually before evaluating (listed above)"
  fi
  if (( broken > 0 )); then
    echo "Hard-link cleanup: broke $broken hard link(s) under .omc/ (contents preserved)."
  fi
}
clean_hardlinks

# ---------------------------------------------------------------------------
# Model routing: agent work on $AGENT_MODEL, judging on $JUDGE_MODEL.
# ---------------------------------------------------------------------------
export ANTHROPIC_MODEL="$AGENT_MODEL"
export ANTHROPIC_SMALL_FAST_MODEL="$AGENT_MODEL"

echo "=== run-eval.sh ==="
echo "mode:         $MODE"
echo "agent model:  $AGENT_MODEL (ANTHROPIC_MODEL / ANTHROPIC_SMALL_FAST_MODEL)"
echo "judge model:  $JUDGE_MODEL (--judge-model)"
echo "results dir:  $RESULTS_DIR/<new timestamp dir per run>"
echo "args:         claude plugin eval . ${PASSTHROUGH[*]}"
echo "==================="

# Snapshot existing result dirs so we can report the new one afterwards
# without overwriting anything.
before="$(ls -1 "$RESULTS_DIR" 2>/dev/null | sort)"

set +e
claude plugin eval . "${PASSTHROUGH[@]}"
rc=$?
set -e

after="$(ls -1 "$RESULTS_DIR" 2>/dev/null | sort)"
new="$(comm -13 <(printf '%s\n' "$before") <(printf '%s\n' "$after") || true)"

echo
echo "evaluator exit code: $rc"
if [[ -n "$new" ]]; then
  latest="$(printf '%s\n' "$new" | tail -1)"
  echo "new result directory: $RESULTS_DIR/$latest"
  echo "score it with: python3 scripts/score_four_metrics.py --results-dir '$RESULTS_DIR/$latest'"
else
  echo "no new result directory was created under $RESULTS_DIR" >&2
fi

exit "$rc"