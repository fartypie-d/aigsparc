---
task: 1
status: done
commits: [b26dc7e, 5d9dce8, e11e06d, 55c7f2b]
cost: unknown
---

## Task 1: sync four scripts from the host reference copies (+ their tests)
- **Agent**: implementation via delegation (`kit-scripts` implementer) through the **frozen copy** of the delegation
  scripts (PITFALLS 13 + 32). The supervisor already made it before any edit: `.orchestrate/frozen/run-delegation.sh`
  + `.orchestrate/frozen/opencode-serve-ctl.sh` (sha1 `e9d9eba4…` / `96b699c5…` = main `84576ce`). Delegate with
  `bash .orchestrate/frozen/run-delegation.sh …` (allowed for this spawn) — never `bash scripts/run-delegation.sh`
  in this phase. `.orchestrate/mutation/` also exists. Tests under `tests/` are yours (PITFALLS 14).
- **Inputs (staged by the supervisor, grade = measured 2026-10-19, tobuilder-bot `0d6f9918` `git show HEAD:scripts/<f>`)**:
  `.orchestrate/assets/host/{opencode-serve-ctl.sh,phase-tools.py,docs-index.py,run-delegation.sh,phase_tools_event_test.py,phase_tools_handoff_test.py,docs_index_test.py}`.
  Delegation prompts must use these relative paths only (PITFALLS 16).

### What to bring in (verdicts from the 2026-10-19 gap review — re-check each with `diff` before delegating)
1. `core/scripts/opencode-serve-ctl.sh` ← host copy **as is** (adds `reload`, create timeout 30 s + one retry,
   ACTION_DIR character whitelist, per-request `--max-time`). Keep the usage line in sync.
2. `core/scripts/phase-tools.py` ← host copy (adds `event` and `handoff --resume`). Confirm the kit file has no
   kit-only change the host lacks (`diff` both ways); if it does, merge rather than overwrite and say so in HANDOFF.
3. `core/scripts/run-delegation.sh` — **kit is ahead** on `FAIL_RE`/`ERROR_LINE_RE` (K-RD1): keep the kit file and
   port only the init-wait block (host lines ~367–372: `DELEGATION_INIT_WAIT_SEC`, default 600, 10 s ticks) replacing
   the kit's fixed init window. Do not import the host "로컬 오버레이" block (already absorbed by the kit).
4. `core/scripts/docs-index.py` ← host copy (adds `--check`, preserved rows, deterministic tie-break, stale report).
   Then run `python3 scripts/docs-index.py --check` on this repo and record the result.
5. Tests: adapt the three host test files into `tests/` following the kit's test layout and isolation pattern
   (temp HOME/state dirs; never the real `~/.local/state`). Add `tests/test_serve_ctl.py` cases for `reload`
   using a local stdlib `http.server` fake (password via temp `OPENCODE_SERVE_ENV_FILE`): canonical path in the
   dispose URL · in-flight refusal (empty `.orchestrate/part*.json`) makes **no** HTTP request and exits 65 ·
   non-2xx dispose → 1 · missing `part-orchestrator` when its agent file exists → 1 · relative/missing dir → 64.
   Add one init-wait test (non-numeric `DELEGATION_INIT_WAIT_SEC` falls back to 600) if the existing
   run-delegation tests give a seam; otherwise state why not.
- **Strip check**: `grep -n -i 'tobuilder\|/home/jh\|ACIF' core/scripts/*.sh core/scripts/*.py` must print nothing new.

### Done when
- `python3 -m unittest discover -s tests -v` green (judge after delegations end — PITFALLS 41); `Ran N` recorded.
- `bash -n core/scripts/opencode-serve-ctl.sh core/scripts/run-delegation.sh` clean; `scripts/*` still symlinks.
- One mutation per new test group in `.orchestrate/mutation/` (whole-repo copy without `.orchestrate`/`.git`,
  PITFALLS 15/34) turns red: e.g. drop the reload canonicalisation, drop the in-flight check.
- Reviewer per roster on the committed diff (read-only git, PITFALLS 26). Commits split tests / implementation.

### 위임 로그 요약 (part 21-1)
- Delegation 1 → `5d9dce8` (kit-scripts, heavy, `MODEL_USED=openai/gpt-6.1-sol`, standalone fallback, exit 0).
  Delegation 2 (review fixes) → `55c7f2b` (attach, same model, exit 0).
- `python3 -m unittest discover -s tests` → `Ran 642 tests`, `FAILED (failures=11)`: all 11 environmental (10 container tests on
  uninitialized submodules — PITFALLS 24; `test_readme_rebranded` since `2e41b53`). Every Phase 21 test passes.
- `bash -n` both shell files: exit 0. Strip check: 0 hits. `hook-selfcheck`: PASS. `docs-index.py --check`: exit 1, only the Phase 21 row (task4).
- Mutations 12/12 killed. Reviewers: round 1 four PASS, round 2 two PASS. Details in HANDOFF.md `## task 1`.
