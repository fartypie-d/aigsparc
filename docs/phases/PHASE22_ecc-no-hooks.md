# Phase 22 — ECC install must not touch `~/.claude/settings.json` (2026-10-20)

## Why
- Refresh plan `~/docs/2026-10-19-aigsparc-refresh-plan.md` bug **B2**. User 2026-10-20: 「install.sh --no-hooks 버그부터 고치고 마무리 하자」 → this phase is narrowed to B2 only; B1/B3/B4 (stamp self-substitution, ECC pin, registry init) stay in queue row K-ST1 for a later phase.
- `install.sh` step 3/7 runs `( cd "$ECC_DIR" && ./install.sh "${ECC_LANGS[@]}" )` (line ~1565 on main `84576ce`) **without `--no-hooks`**. The ECC installer then installs its automatic hook runtime into `~/.claude/settings.json`, overwriting the user's hooks. [measured 2026-10-20: ECC `b92f181b` `scripts/install-apply.js:66` documents `--no-hooks  Install everything except the automatic hook runtime`, `:67` `--dry-run  Show the install plan without copying files`]
- The host already guards this in `~/.local/bin/skillpack-update-apply.sh` lines 122–129: dry-run with `--no-hooks` first, abort if the plan mentions `settings.json`, then the real install with `--no-hooks`. [measured 2026-10-20] The public kit release exposes every user to the bug → the user decided a public release right after this phase merges.

## Scope
1. task1 (RED, you) — freeze the contract in tests.
2. task2 (GREEN, delegated) — implement in `install.sh` step 3/7; docs + closing.

## Contract
- Real install command = `./install.sh <langs…> --no-hooks`, run in `$ECC_DIR`.
- Before it, a dry-run `./install.sh --dry-run <langs…> --no-hooks`. If the dry-run exits non-zero **or** its output mentions `settings.json`, do **not** run the real install: print a clear warning naming the reason (and the offending lines for the settings case) to stderr, skip the ECC step, and continue the rest of install.sh (consistent with how the step already degrades on fetch failure). Never silently succeed.
- No change to `sync_ecc_checkout`, language parsing, or other steps.

## Measured premises
- Test seams follow the existing `INSTALL_SELFTEST_<STEP>` pattern (`install.sh` lines ~1379–1440: `INSTALL_SELFTEST_AUTH`, `_CONTAINERS`, `_MCP`) and `tests/_install_helpers.py` (`run_install`, scratch dirs under `.orchestrate/mut6a`). [measured]
- `ECC_DIR="$HOME/everything-claude-code"` (line 12) → a temp `HOME` isolates it; `sync_ecc_checkout` fetches `origin`, so a fake checkout needs a local bare origin (or the seam skips the sync). [measured]
- Kit pitfalls: never validate behaviour with `INSTALL_PARSE_ONLY` (exits before the code); mutation copies in `.orchestrate/mutation/` with rsync; tests must never touch the real `~/.claude`. [canonical: CLAUDE.md]

## Out of scope
B1/B3/B4, ECC rosters/isolation (K-EC1), apply script (Phase 24).

## DoD
- New tests fail on main's `install.sh`, pass after task2; full suite judged by the supervisor (known env failures: 10 container tests in worktrees, `test_readme_rebranded` pre-existing on main).
- Mutation: dropping `--no-hooks` from the real install, and dropping the settings.json check, each turn a test red.
- `bash -n install.sh` clean; reviewer pass; task frontmatter filled; HANDOFF with `## PR body` (Korean).
