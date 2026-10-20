# Phase 22 — HANDOFF (part 22-1, 2026-10-20)

## Status
| task | status | commits |
|---|---|---|
| 1 RED — contract tests | done | cfa63e4 (initial 6 tests), 81fc2fc (review-driven tightening, +1 test, +1 assertion) |
| 2 GREEN — install.sh + docs | done | 6bf06f6 (impl), ba7e4b3 (README ×2), 51489d9 (review fix: show dry-run output on failure) |

Next task: none. Not pushed, no PR. Tests and implementation are in separate commits (PITFALLS 27).

## Seam shape (decided in task1)
`INSTALL_SELFTEST_ECC=1 bash install.sh --claude <langs…>` with a temp `HOME` containing a fake
`$HOME/everything-claude-code/install.sh`. The seam **skips `sync_ecc_checkout`/clone** (no bare origin needed),
runs only step 3/7 via the same function as the real flow (`run_ecc_install`), prints `SELFTEST ECC_STEP_DONE`, exits 0.
The fake logs `<pwd -P>|<argv>` per call; `ECC_FAKE_MODE` = clean | settings | settings_stderr | dryfail.
`setUp` fails fast with "seam missing" if `install.sh` lacks the string `INSTALL_SELFTEST_ECC`, so the RED run never
executed the real install flow in a temp HOME. Two static guards (`test_every_ecc_installer_call_passes_no_hooks`,
`test_real_step_goes_through_the_gated_function`) cover the real step 3/7, which the seam does not execute.

## Verification
- RED (cfa63e4 on main's install.sh): `Ran 6 tests` — FAILED (failures=6), all
  `AssertionError: seam missing: install.sh has no INSTALL_SELFTEST_ECC`:
  test_clean_plan_runs_dry_run_then_install_with_no_hooks, test_every_ecc_installer_call_passes_no_hooks,
  test_failing_dry_run_skips_real_install_with_warning, test_no_languages_makes_no_calls,
  test_settings_json_in_plan_skips_real_install, test_settings_json_on_dry_run_stderr_is_also_caught.
- RED (81fc2fc on 6bf06f6): `Ran 7 tests` — FAILED (failures=1): test_failing_dry_run_skips_real_install_with_warning
  (`'fatal: unknown option' not found in '   ⚠️ ECC dry-run 실패 (rc=3) — ECC 설치를 건너뛴다\n'`).
- GREEN (51489d9): `python3 -m unittest discover -s tests -p test_install_ecc_step.py` → `Ran 7 tests` OK.
- `bash -n install.sh new-project.sh adopt-project.sh lib/stamp.sh` → exit 0.
- Full suite (`python3 -m unittest discover -s tests`, run at ba7e4b3) → exit 1, 11 failures:
  10 container tests (`test_install_container_step`/`test_install_dashboard_container`: run alone they show the same 10 F
  out of 29, the known worktree env failures) plus `test_rebrand.test_readme_rebranded` (pre-existing: README title is
  `# aigsparc`, the test expects `aigsprac`). The `Ran N tests` total for the full suite was **not captured**: the tool
  truncated the output, and a one-line `countTestCases()` call was denied (1 per my transcript). Supervisor to judge.
- Permission denials this part: 2 per my transcript (`python3 -c "…countTestCases()"`, `python3 -m json.tool LESSONS.json`);
  LESSONS.json was checked by reading it instead.
- `bash scripts/hook-selfcheck.sh`: not run separately (the SessionStart hook printed HOOK_SELFCHECK_PASS).

## Mutations (`.orchestrate/mutation/<name>/`, rsync with .orchestrate/.git excluded)
| mutation | base | result |
|---|---|---|
| m1: drop `--no-hooks` from the real install call | 6bf06f6 + 6 tests | RED, 2 FAIL (clean-plan argv; static --no-hooks guard) |
| m2: settings.json case never matches | 6bf06f6 + 6 tests | RED, 2 FAIL (settings stdout; settings stderr) |
| m3: real step 3/7 calls ECC inline with `--no-hooks`, bypassing the gate | 51489d9 + 7 tests | RED, 1 FAIL (test_real_step_goes_through_the_gated_function) |

## Reviewers
- bash-reviewer (6bf06f6): PASS, 0 🔴. 🟡 a failing real install now warns and continues instead of aborting under `set -e`
  (this matches the contract); 🟡 `*settings.json*` may over-match benign mentions (safe direction; the offending lines are printed).
- security-reviewer (6bf06f6): PASS, 0 🔴. 🟡 `settings.local.json` isn't matched and `--no-hooks` is the real protection
  (the gate is a second layer); 🟡 small dry-run→install race (lying dry-run is out of scope). It confirmed that ECC
  `scripts/lib/install/claude-settings.js:13` names the file `settings.json`, so the literal match covers ECC's paths.
- silent-failure-hunter (6bf06f6): labelled its verdict "FAIL" but listed only 🟡, no 🔴 (the roster rejects only on 🔴):
  (a) dry-run failure dropped the captured output → **fixed** in 51489d9 + frozen in 81fc2fc;
  (b) an ECC skip or failure isn't recorded via `mark_manual_step`, so the final summary can say plain "설치 완료." → **deferred** (see doubts).
- python-reviewer (cfa63e4): PASS, 0 🔴. 🟡 the static guard couldn't detect the real step bypassing the gate → **fixed** in 81fc2fc
  (m3 proves it).
- bash-reviewer (51489d9): PASS, no 🔴/🟡.
- `git stash list` after the reviews: empty. Tree clean.

## Doubts / follow-ups for the supervisor
1. **ECC skip not in the end-of-install summary** (silent-failure-hunter 🟡b). The warning goes to stderr, but
   `MANUAL_STEP_REASONS` stays empty, so the closing line can read "설치 완료.". Fixing it needs a full-flow test
   (the seam exits before the summary), which is beyond this contract. Candidate for a small follow-up.
2. Behaviour change: a failing **real** ECC install used to abort install.sh (`set -e`); now it warns and continues.
   This is consistent with the contract's degrade-and-continue rule. No test covers that branch.
3. The gate matches the literal `settings.json` only, case-sensitive. `settings.local.json` and hook files under other names
   are not gated; `--no-hooks` remains the primary protection.
4. The `kit-scripts` agent declined to edit the READMEs (they're outside its roster scope), so a separate `kit-docs`
   delegation did them (ba7e4b3).

## Delegation log
- task2 impl: kit-scripts, heavy, MODEL_USED=openai/gpt-6.1-sol (standalone fallback: serve session create failed), exit 0.
- task2 docs: kit-docs, default, MODEL_USED=openai/gpt-6-luna, exit 0.
- task2 review fix: kit-scripts, heavy, MODEL_USED=openai/gpt-6.1-sol, exit 0.

## Resume
Part 22-1 complete. Supervisor: judge the full suite, decide on doubt 1, then phase close / PR.

## PR body
**Phase 22 — ECC 설치가 `~/.claude/settings.json` 을 건드리지 않게 (refresh-plan B2)**

- `install.sh` 3/7 단계가 ECC 설치기를 `--no-hooks` 없이 실행해, 사용자의 `~/.claude/settings.json` 훅을 ECC 훅 런타임으로 덮어쓰던 버그를 고쳤다.
- 새 함수 `run_ecc_install` 은 먼저 `./install.sh --dry-run <langs> --no-hooks` 를 돌린다(stdout+stderr 캡처).
  - dry-run 이 실패하면 경고와 출력 마지막 20줄을 보이고 ECC 단계를 건너뛴다.
  - 계획에 `settings.json` 이 있으면 경고와 해당 줄을 보이고 건너뛴다.
  - 어느 경우든 남은 설치 단계는 계속한다.
- 통과하면 실제 설치를 `./install.sh <langs> --no-hooks` 로 실행한다.
- 테스트 시임 `INSTALL_SELFTEST_ECC=1` 은 동기화를 생략하고, 실제 흐름과 같은 함수를 호출한다.
- 동결 테스트 `tests/test_install_ecc_step.py` 7건: 정상·settings.json(stdout/stderr)·dry-run 실패·언어 없음, 정적 가드 2건.
- 변이 검증 3건이 모두 RED 다: 실제 호출에서 `--no-hooks` 제거, settings.json 검사 무력화, 3/7 단계의 게이트 우회.
- README.md·README.ko.md 퀵스타트에 한 문장 추가.
- 리뷰: bash·security·python PASS. silent-failure-hunter 🟡 1건은 반영했다.
- 후속 후보: ECC 를 건너뛰어도 최종 요약에 수동 단계로 남지 않는다.
- 전체 스위트의 알려진 환경 실패: 워크트리 컨테이너 테스트 10건, `test_readme_rebranded` 1건(main 에서도 실패). 이번 변경과 무관하다.
