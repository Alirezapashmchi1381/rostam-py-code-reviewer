# AI_log.md — changelog of AI-driven work
## 2026-12-06 (2)

Added docs/flags-guide.md: full reference for scope args, --threshold (score bands), --block (gate levels), combinations/presets, outputs, troubleshooting. README Use section links to it.

## 2026-12-06

review-backend.md Step 4 now always writes the full report as markdown to `code-review/review-<UTC-timestamp>.md` (creates folder if missing; chat gets summary + file path). Added Write to allowed-tools; plugin.json description updated.
## 2026-12-01 17:00

Added agentic-tools-auditor agent (CLAUDE.md / AGENTS.md / opencode.json / .claude/ / .mcp.json / hooks review: secrets, dangerous autonomy, poisoned instructions, permission gaps, broken hooks, consistency). scope.py now resolves agentic_files. New log.py script maintains this AI_log.md changelog; wire into review-backend.md Step 2 as a parallel agent + Step 2b logging. v2.1.0.
