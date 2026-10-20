---
task: 2
status: done
commits: [6bf06f6, ba7e4b3, 51489d9]
cost: unknown
---

## Task 2: GREEN — implement, verify, document
- **Agent**: `kit-scripts` implementer via `bash scripts/run-delegation.sh` (this phase does not edit the delegation scripts).
- **Target**: `install.sh` step 3/7 + the `INSTALL_SELFTEST_ECC` seam. Inline the contract from the PHASE doc and the
  host reference below into the delegation prompt (the implementer cannot read host paths):
  ```bash
  plan=$(cd "$ECC_REPO" && ./install.sh --dry-run "${ECC_LANGS[@]}" --no-hooks 2>&1) || true
  if printf '%s' "$plan" | grep -q 'settings.json'; then log "...abort"; exit 5; fi
  (cd "$ECC_REPO" && ./install.sh "${ECC_LANGS[@]}" --no-hooks)
  ```
  Note: the host's `$ECC_REPO` is the checkout path — in the kit that is `$ECC_DIR` (`$ECC_REPO` is the URL).
  Differences required: a failing dry-run is a skip-with-warning (not `|| true`), and the kit continues the
  remaining steps instead of `exit 5`. bash 3.2 compatible.
- **Docs**: one line in README.md and README.ko.md where the ECC step is described: the kit installs ECC with
  `--no-hooks` and refuses if the plan would change `~/.claude/settings.json`.
- **Done when**: task1 tests green; `bash -n install.sh`; mutations (drop `--no-hooks` on the real call; drop the
  settings.json check) each red; reviewer per roster PASS; implementation committed separately; task1–2 frontmatter
  (`status: done`, `commits:`, `cost: unknown`); HANDOFF ends with `## PR body` (Korean, ≤ 20 lines). Do not push.
