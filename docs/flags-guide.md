# Flags Guide: `/py-backend-reviewer:review-backend`

Complete reference for every argument and flag of the review command, with usage
examples and the rules that govern how they interact.

```
/py-backend-reviewer:review-backend [scope] [--threshold N] [--block LEVEL]
```

Everything is optional. A bare invocation:

```
/py-backend-reviewer:review-backend
```

means: review the uncommitted changes, keep findings scoring 80 or higher, and
unlock the commit gate unless a CRITICAL or HIGH finding survives.

---

## 1. Scope argument (first, positional)

The scope decides **which files enter the review**. Exactly one of these forms:

| Value | Reviews | Needs git? | Notes |
|---|---|---|---|
| *(omitted)* | Uncommitted changes: staged + unstaged + untracked `.py` files | yes | The default. What you run right before `git commit`. |
| `staged` | Only files already in the git index (`git add`-ed) | yes | Use when you stage a subset of changes and want to review just that subset. |
| `branch` | Everything changed on the current branch vs its base | yes | Use before opening a PR. Also enables the `introduced_by_change` filter: pre-existing findings in untouched code are dropped. |
| `path ...` | Whole files, regardless of git state, e.g. `app/api` or `app/api/users.py models.py` | no | Deep review of specific code, not a diff. Multiple paths are allowed. |

Notes:

- `scope.py` detects the stack (Flask / FastAPI / SQLAlchemy / Pydantic v2 /
  async SQLAlchemy) from the resolved files and loads only the matching
  auditors and skills.
- More than 25 resolved files are split into groups of ~10 and audited in
  parallel automatically. You do not need to split manually.
- `branch` and `staged` modes drop findings marked `introduced_by_change = false`
  by the verifier, so the report contains only what the change introduced. Path
  mode keeps everything (you asked about those files as a whole).

### Examples

```
/py-backend-reviewer:review-backend                          # before committing
/py-backend-reviewer:review-backend staged                   # only staged files
/py-backend-reviewer:review-backend branch                   # PR-sized review
/py-backend-reviewer:review-backend app/api                  # whole directory
/py-backend-reviewer:review-backend app/api/users.py app/models.py   # specific files
```

---

## 2. `--threshold N` (0-100, default 80)

The confidence score a finding must reach to appear in the report. After the
specialist agents propose findings, the `confidence-verifier` agent re-scores
each one 0-100 against the real repository context:

| Score band | Meaning |
|---|---|
| 0-25 | False positive, style nit, or pre-existing and untouched |
| 26-50 | Speculative, no concrete evidence in surrounding code |
| 51-79 | Plausible smell or minor maintainability issue, not a clear bug |
| 80-89 | Verified real bug / vuln / perf problem, confirmed in context |
| 90-100 | Critical and unambiguous (e.g. blocking I/O in `async def`, SQL injection, missing rollback) |

- **Default 80**: keeps "verified real problem" and above. Good balance.
- **Raise it** (`--threshold 90`): only near-critical findings survive. Use for a
  fast final check where every reported item must be actionable.
- **Lower it** (`--threshold 60`): plausible smells and maintainability issues
  appear too. Noisier; use for a deep sweep of new or risky code, not every commit.

```
/py-backend-reviewer:review-backend --threshold 90           # strict, high-certainty only
/py-backend-reviewer:review-backend app/api --threshold 60   # deep sweep, accept noise
```

---

## 3. `--block LEVEL` (default HIGH)

Controls **the commit gate**, not the report. After filtering, the command checks
the severities of the surviving findings (CRITICAL > HIGH > MEDIUM). If no
surviving finding is at or above `--block`, `stamp.py` stores a fingerprint of
the current uncommitted `.py` changes and `git commit` is allowed. If one is at
or above the level, no stamp is written and the PreToolUse hook keeps blocking
commits.

| Value | Effect |
|---|---|
| `--block CRITICAL` | Loosest. Only a surviving CRITICAL finding blocks commits. |
| `--block HIGH` (default) | A surviving HIGH or CRITICAL finding blocks commits. |
| `--block MEDIUM` | Strictest. Even MEDIUM findings block commits. |

The gate is per-fingerprint: any later edit to a `.py` file changes the
fingerprint and re-arms the gate, so you must re-run the review. To bypass once
in an emergency: `PY_REVIEW_SKIP=1 git commit ...`.

Stamping never happens in path mode for files with no uncommitted changes (the
script reports "nothing to stamp").

```
/py-backend-reviewer:review-backend --block MEDIUM   # strict: any medium finding blocks
/py-backend-reviewer:review-backend --block CRITICAL # lenient: only criticals block
```

---

## 4. Combining flags

Flags and scope can appear in any order after the scope argument:

```
/py-backend-reviewer:review-backend branch --threshold 85 --block MEDIUM
/py-backend-reviewer:review-backend --block CRITICAL --threshold 95
```

Sensible presets:

| Goal | Command |
|---|---|
| Everyday pre-commit check | `review-backend` |
| Final high-stakes check before merging | `review-backend branch --threshold 90 --block MEDIUM` |
| Audit a risky module, accept noise | `review-backend app/payments --threshold 60` |
| Only block on true emergencies | `review-backend --block CRITICAL` |

---

## 5. What you get

- **Full report**: always written to `code-review/review-YYYYMMDD-HHMMSS.md`
  (UTC timestamp, folder auto-created). Contains metadata (scope, threshold,
  files reviewed, candidates -> survivors, stack) plus every surviving finding:
  `file:line | score | category`, root cause, minimal patch. Pass reviews get a
  short pass report too, so the folder is your review history.
- **Chat**: severity counts only, plus the report file path.
- **AI_log.md**: one line appended per review round.

---

## 6. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "nothing to review" | The resolved scope has no `.py` files. Check `git status` or the path you passed. |
| `git commit` blocked after a passing review | You edited a `.py` file after the stamp. Re-run the review. |
| Findings missing that you expected | They scored below `--threshold`, or were pre-existing in a diff mode. Re-run with a lower threshold. |
| Stamp not written even though review passed | A surviving finding reached `--block` severity, or you ran path mode with no uncommitted changes. |
| `branch` mode fails | Not a git repository, or the branch has no base to diff against. Use path mode instead. |