# explain/ - how py-backend-reviewer works

This folder is a developer-oriented walkthrough of the py-backend-reviewer-v2 plugin (v2.1.0):
what each layer of the plugin is, what data flows through it, and why the deterministic pieces
(scripts) and the judgment pieces (agents) are split the way they are. It is meant to be read
alongside the authoritative sources it cites (commands/, agents/, scripts/, skills/, hooks/),
not to replace them. The top-level `README.md` and `DOCUMENTATION.md` are also at v2.1.0;
prefer this folder plus the source files for the most current behavior.

## Files

- [architecture.md](architecture.md) - the five layers (`commands/`, `agents/`, `skills/`,
  `scripts/`, `hooks/`) and how data flows between them.
- [pipeline.md](pipeline.md) - the 5-step review pipeline defined by
  `commands/review-backend.md`, including Step 2b logging and the uncited-drop rule.
- [scripts.md](scripts.md) - the I/O contract of every script in `scripts/`, plus the
  `tests/` layout.
- [agents-and-skills.md](agents-and-skills.md) - the three auditor agents, the confidence
  verifier rubric, the shared severity taxonomy, and the skill triggers.
- [hooks.md](hooks.md) - the commit gate fingerprint logic and the per-edit Ruff feedback
  loop, including configurable rule selection.
- [dedupe-and-verification.md](dedupe-and-verification.md) - deterministic dedupe clustering
  rules and batched adversarial verification.

## One-paragraph orientation

`/py-backend-reviewer:review-backend` is the entry point (`commands/review-backend.md`). It
resolves scope with `scripts/scope.py`, launches three specialist auditor agents in parallel
(see `agents/`), pipes their JSON-lines findings through the deterministic deduper
(`scripts/dedupe.py`), scores every candidate with batched `confidence-verifier` agents,
filters by score (with a hard uncited-drop rule), writes a markdown report to `code-review/`,
and finally stamps the reviewed state (`scripts/stamp.py`) so the commit gate
(`scripts/commit_gate.py`, wired in `hooks/hooks.json`) lets `git commit` through. A second
hook runs `scripts/ruff_post.py` after every file edit for immediate lint feedback.