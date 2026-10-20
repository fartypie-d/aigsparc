---
task: 4
status: done
commits: [5e278b1, 112fa5e]
cost: unknown
---

## Task 4: docs, closing frontmatter, draft PR
- **Agent**: you directly for `docs/phases/`; `kit-docs` delegation for `README*`/`docs/` if needed.
- **Prerequisite**: tasks 1–3 done. Phase docs / HANDOFF in English; README sections keep their existing language.

### Steps
1. Document `freshness`, `recycle`, `reload` where the kit documents `opencode-serve-ctl.sh` (find with
   `grep -rn "opencode-serve-ctl" README.md README.ko.md docs core/project-template`, one command per line):
   exit codes (`0` fresh/not running/recycled · `1` stale/stale-busy · `3` unknown · `64` usage · `65` reload
   refused) and one example cron line `45 5 * * * bash <kit>/scripts/opencode-serve-ctl.sh recycle >> <log> 2>&1`.
   Say plainly the kit installs no cron entry (opt-in crons come in Phase 30).
2. Append a 「Result」 section to `docs/phases/PHASE21_serve-freshness-check.md`: what landed, RED/GREEN evidence,
   mutation results, denials **as N per your transcript**, open doubts.
3. Regenerate INDEX with `python3 scripts/docs-index.py` (now the host version) and run `--check`.
4. Frontmatter on task1–4: `status: done`, `commits: [<sha>…]`, `cost:` (`unknown` if you cannot measure — never invent).
5. Do not push or open a PR (not in your allow list) — write a Korean PR summary (≤ 25 lines) at the end of
   HANDOFF under `## PR body`; the supervisor pushes, opens the draft PR, runs review/CI and merges.
- QUEUE.md is already updated by the supervisor's kickoff commit — do not edit the queue table.
