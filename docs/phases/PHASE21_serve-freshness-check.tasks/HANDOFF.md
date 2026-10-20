# HANDOFF — Phase 21 (serve freshness check + per-directory reload)

Status: **all tasks done** (part 21-1 = task1, part 21-2 = tasks 2–4). Next task: none — supervisor: push, draft PR
(body at the end of this file), review/CI, merge, phase-close.
Resume: nothing to resume in the part protocol; read `## task 2`–`## task 4` and `## PR body` below.

| task | status | commits |
|---|---|---|
| 1 | done | b26dc7e, 5d9dce8, e11e06d, 55c7f2b |
| 2 | done | 17d139f |
| 3 | done | 0d7f0e3, 2d644d9, e9da2b3 |
| 4 | done | 5e278b1, 112fa5e + the closing docs commit (this HANDOFF, PHASE21 Result, INDEX, frontmatter, LESSONS) |

## Propagated constraints (for task2–4)
- Delegate only through `bash .orchestrate/frozen/run-delegation.sh …` (PITFALLS 13/32). The live
  `core/scripts/opencode-serve-ctl.sh` now has `reload`; the frozen ctl does not, which is fine.
- `core/scripts/opencode-serve-ctl.sh` is now byte-identical to `.orchestrate/assets/host/opencode-serve-ctl.sh`
  (usage: `ensure|status|start|stop|sessions|session|create|abort|reload`). task2/3 add `freshness`/`recycle`
  on top of it; keep `tests/test_serve_ctl.py::ServeCtlReloadTest` (stdlib `http.server` fake + real curl/jq) as the
  pattern for HTTP-facing tests. Set `OPENCODE_SECRETS_ENV_FILE` to a missing temp path in new tests — otherwise
  the ctl sources the real `~/.config/opencode/secrets.env` (the older ServeCtlTest does not override it).
- `docs/phases/INDEX.md` is stale only by the Phase 21 row (`python3 scripts/docs-index.py --check` → exit 1,
  diff = `24개`→`25개` + the PHASE21 row). task4 regenerates it.
- Full suite baseline in this worktree has 11 environmental failures (see below); judge new work against that list.

## task 1
### Landed
- `b26dc7e` test(scripts): RED tests (orchestrator-written, frozen).
- `5d9dce8` feat(scripts): implementation (delegated: `kit-scripts`, heavy tier, `MODEL_USED=openai/gpt-6.1-sol`;
  the frozen runner printed `SERVE_FALLBACK: standalone 모드 (서버 세션 생성 실패)` — ran standalone, exit 0).
- `e11e06d` test(scripts): review-round RED tests (whitelist after `pwd -P`, handoff `sed` line numbers, create timeout 0,
  init-wait warning + its negative guard).
- `55c7f2b` fix(scripts): review fixes A–E (delegated again, attach mode this time, `MODEL_USED=openai/gpt-6.1-sol`, exit 0).

### ⚠️ Kit is now AHEAD of the host reference copies (back-port candidates for the home session)
`55c7f2b` makes the kit diverge from `.orchestrate/assets/host/*` (tobuilder-bot `0d6f9918`) on purpose:
- `opencode-serve-ctl.sh`: (A) `check_action_dir_chars` helper, re-run after `pwd -P` in `reload` — the host copy lets a whitelisted
  symlink resolve to a path with `#`/`"`/newline, which goes into the dispose URL and the curl config (bash- and security-reviewer, same finding).
  (E) `OPENCODE_SERVE_CREATE_TIMEOUT=0` and `server_request` max-time `0` → 64 (curl `--max-time 0` = no limit).
  Side effect: the host's 2-line English rationale comment above the whitelist became a 1-line Korean comment.
- `run-delegation.sh`: (D) invalid `DELEGATION_INIT_WAIT_SEC` is reported via `emit` (once per model attempt), still falls back to 600.
- `phase-tools.py`: (B) `handoff_resume_text` splits on `\n` only (host uses `splitlines()`, which also breaks on `\f`/`\v`/` `, so the
  TOC ranges disagree with `sed -n`).
- `docs-index.py`: (C) `render_index` returns the row count (no second scan) and orders through `sort_rows`.

### What was synced, and kit-only changes preserved
| file | result |
|---|---|
| `core/scripts/opencode-serve-ctl.sh` | host copy byte for byte (`cmp` clean). Kit had no kit-only change (diff was host additions only). File mode stayed 0644, as before. |
| `core/scripts/phase-tools.py` | host copy + **kept** the kit's 4-line Phase 19 provenance comment (lines 52–55); the host's replacement line cites `tests/test_secret_scan.py`, which the kit lacks. `diff` vs host = that hunk only. 139 pure insertions (`event`, `handoff`). |
| `core/scripts/run-delegation.sh` | kit file kept (it is ahead on `FAIL_RE`/`ERROR_LINE_RE`, K-RD1). Ported only the init-wait block: `DELEGATION_INIT_WAIT_SEC` (default 600, non-numeric → 600, `10#` decimal, min 1 tick, 10 s ticks). Host "로컬 오버레이" block NOT imported. Comment reworded without project names. |
| `core/scripts/docs-index.py` | host copy + **kept** kit `sort_rows()` (Phase 19 contract: ties by doc path ascending). The host's `render_index` sorted ties descending; changed to two stable sorts (doc-key asc, then (phase, date) desc) for generated and preserved rows. **Kept** the kit's `INDEX.md 갱신: N개 문서 (…)` message (two existing tests assert `1개 문서`). |

Strip check `grep -n -i 'tobuilder\|/home/jh\|ACIF' core/scripts/*.sh core/scripts/*.py` → no output (also none before).
`scripts/{opencode-serve-ctl.sh,phase-tools.py,run-delegation.sh,docs-index.py}` are still symlinks.

### Tests (all written by the orchestrator)
- `tests/test_serve_ctl.py`: +5 in `ServeCtlTest` (create retry once / give up after 2 / `OPENCODE_SERVE_CREATE_TIMEOUT` override and
  validation / ACTION_DIR metacharacters → 64 / usage lists reload) + new `ServeCtlReloadTest` (10): canonical path
  (symlink + trailing slash, `..`) in dispose and `/agent` URLs and basic auth · empty `part*.json` → 65 with **zero** requests ·
  `.opencode.started` newer than result → 65 · finished parts / usage / review files ignored · non-2xx dispose → 1 ·
  missing `part-orchestrator` when its file exists → 1 · not required when file absent · empty agent list → 1 · relative/empty/missing dir → 64.
- `tests/test_phase_tools_event.py` (5, new) — adapted host test; temp git repo + worktree, script copies stamped, `ORCH_STATE_DIR` temp.
- `tests/test_phase_tools_handoff.py` (8, new) — 5 host unit tests on `handoff_resume_text` + 3 CLI tests (`handoff 9 --resume`, without `--resume`, missing phase → 2).
- `tests/test_docs_index.py`: + `TestDocsIndexPreserveAndCheck` (19) adapted from host; tie test inverted to the kit's ascending
  order, plus a preserved-row tie test and a "no mtime date fallback" test. The host's `RepositoryIndexTest` (checks the real
  INDEX.md) was **not** ported: it would turn the suite red after every phase-doc edit until close.
- `tests/test_run_delegation.py`: +5 init-wait tests (logging `sleep` stub, count `sleep 10` ticks: default 60, `30`→3, `2m`→60,
  `5`→1, `090`→9). Existing `test_init_stall_does_not_report_orphan_after_successful_abort` now pins `DELEGATION_INIT_WAIT_SEC=120`
  (its CURL_SESSIONS_CALL_14 numbering assumes 12 ticks).

RED (measured on the pre-change scripts, before `5d9dce8`): serve-ctl 14 failed of 31; phase-tools event+handoff 10 failed/errored
(after tightening, the reject tests require the failure NOT to be argparse's `invalid choice`); docs-index 16 failed/errored of 40;
init-wait 5/5 failed (all 12 ticks). Pre-existing passes among the new tests (regression guards, not RED): `reload` relative/missing-dir
→ 64 (pre-change exits 64 through `usage`; covered by no mutation — weak), docs-index "same phase replaced", "linked row replaced",
ascending tie order (kit already had it).
Contract check before delegating: host serve-ctl + host phase-tools in a whole-repo copy → serve-ctl 31 OK, phase-tools 116 OK.

### Verification (after delegation, run by me)
- `python3 -m unittest discover -s tests` → `Ran 637 tests in 170.121s` `FAILED (failures=11)`. All 11 are outside this task:
  - 10 × `test_install_dashboard_container` / `test_install_container_step` ("compose 파일이 없다"): this worktree's submodules
    `containers/browser` and `components/usage-dashboard` are not initialized (`git submodule status` shows `-`, dirs empty) — PITFALLS 24.
    These tests call `phase-tools.py dashboard-mounts`, but the phase-tools change is 139 pure insertions with no edit to that path.
    I could not run a pre-change baseline copy (`tar -xf` and a `python3 -c` git-show restore both needed approval and were declined),
    so "pre-existing" is inferred from the cause, not measured on a baseline.
  - 1 × `test_rebrand.test_readme_rebranded`: README title is `# aigsparc` since `2e41b53` (release sanitize); the test still wants
    `aigsprac`. Pre-existing, unrelated.
- Targeted: serve-ctl 31 OK, phase-tools* 116 OK, docs-index 40 OK, run-delegation 142 OK (delegate's report, re-confirmed in the full run).
- `bash -n core/scripts/opencode-serve-ctl.sh core/scripts/run-delegation.sh install.sh new-project.sh adopt-project.sh lib/stamp.sh` → exit 0.
- `bash scripts/hook-selfcheck.sh` → `HOOK_SELFCHECK_PASS`.
- `python3 scripts/docs-index.py --check` → exit 1, diff = only the new Phase 21 row (expected; task4).

### Mutations (`.orchestrate/mutation/m1/`, rsync without `.orchestrate`/`.git`) — 10/10 killed
| # | mutation | result |
|---|---|---|
| M1 | drop reload canonicalisation (`cd … && pwd -P`) | 2 red (symlink+slash, `..`) |
| M2 | drop empty-`part*.json` in-flight refusal | 1 red |
| M3 | create loop `1 2` → `1` (no retry) | 2 red |
| M4 | drop `10#` (+ min-1-tick clamp) in init window | 2 red (`090`, `5`) |
| M5 | non-numeric fallback 600 → 120 | 1 red |
| M6 | docs-index tie order back to host's descending | 3 red |
| M7 | no preserved rows | 8 red |
| M8 | `--check` compares `rstrip()`ed bytes | 1 red (trailing newline) |
| M9 | `event` writes to cwd instead of main checkout | 3 red/err |
| M10 | handoff ignores code fences | 1 red |

After `55c7f2b`: `python3 -m unittest discover -s tests` → **`Ran 642 tests in 175.583s` `FAILED (failures=11)`** — the same 11
environmental failures listed above, nothing else. `bash -n` on both shell files clean; strip check 0 hits.
Review-fix mutations (`.orchestrate/mutation/m2/`): M11 drop the post-`pwd -P` re-check → 1 red; M12 back to `splitlines()` → 1 red.
**12/12 mutations killed in total.**

### Reviewers
Round 1 on `5d9dce8` — all **PASS**, no 🔴:
- bash-reviewer: 🟠 whitelist not re-applied after `pwd -P` → fixed (A). 🟡 TOCTOU between the in-flight check and dispose,
  `-nt` mtime granularity, `/agent` check proves presence not freshness. 🟢 jq missing → misleading message, `CREATE_TIMEOUT=0` (fixed, E),
  huge `DELEGATION_INIT_WAIT_SEC` overflow → clamped to 1 tick, init loop ignores `DELEGATION_MAX_SEC`, dispose/health code-check duplication.
- security-reviewer: 🟡 same post-canonicalisation gap (curl config injection / wrong directory disposed) → fixed (A). Password never
  reaches argv/stdout/stderr; `event` JSON safe; docs-index writes only `docs_dir/INDEX.md`.
- python-reviewer: 🟠 double scan in docs-index → fixed (C); 🟠 `splitlines` vs `sed` → fixed (B); 🟡 `sort_rows` unused in the real path
  → fixed (C). Not fixed (follow-ups): `--max-chars` is not a hard cap (2000 floor, preamble/TOC uncapped); fence tracking ignores `~~~`
  and unclosed fences hide later sections; `-f K=V` JSON coercion (`sha=1234567` → int, leading zeros lost); `mkdir` before the NaN
  check; `--part ""` dropped; `str.removesuffix` needs Python ≥ 3.9.
- silent-failure-hunter: 🟠 `reload` "verification" proves agent presence, not freshness (design of the host copy — follow-up);
  🟠 `docs-index --check` stays green while `(보존)` rows exist (F-261 design — a `--strict` flag is a follow-up). 🟡 in-flight check
  passes vacuously when `.orchestrate/` is missing; stale empty `part*.json` blocks reload forever without a hint; invalid
  `DELEGATION_INIT_WAIT_SEC` silent (fixed, D); `seq` missing → 0 ticks → false STALLED_AT_INIT; the new ACTION_DIR whitelist also
  applies to `create`, so a run dir with a space/`@`/`+` now silently falls back to standalone (`SERVE_FALLBACK`) — worth a
  louder message in run-delegation.

Round 2 on `55c7f2b` (bash-reviewer + python-reviewer) — both **PASS**, 🟢/🟡 only:
- bash: helper defined before any runtime call; zero check accepts `010`, rejects `0`/`00`; per-attempt warning acceptable.
  🟢 restore the specific rationale (`#` = URL fragment → different directory disposed) in the whitelist comment — follow-up.
- python: order unchanged vs the two-sort version; empty input safe; single caller of `render_index`. 🟡 CRLF HANDOFF keeps `\r`
  in lines (counts shift slightly, headings still detected).

### Unsure / for the supervisor
- Event log: `delegation_start` written to the main `.orchestrate/events.jsonl` (ts from `date -Iseconds`).
- Denials, 4 per my transcript: a `>` redirect of the suite output, `tar -xf`, a `python3 -c` restore of HEAD files into the
  baseline copy, and `python3 -m json.tool` on LESSONS.json (checked by reading it back instead).
- Follow-ups not done (out of task1 scope): reviewer 🟠/🟡 items listed under "Reviewers" that were not fixed; restore the `#`-fragment
  rationale comment in serve-ctl; back-port A–E to the host repos (home session / supervisor).
- LESSONS.json written (3 pitfall drafts).
- `phase-tools.py event` now exists in the kit; parts could use it instead of the two-command `date` + `printf | tee -a` dance —
  that is a protocol change for the supervisor, not done here.

## task 2 (part 21-2) — RED
- `17d139f` test(scripts): `ServeCtlFreshnessTest` (22 tests) in `tests/test_serve_ctl.py`, `unittest.main()` guard kept last.
  Seams frozen: `OPENCODE_SERVE_PROC_ROOT`, `_CONFIG_DIR`, `_CONFIG_FILES`, `_START_EPOCH`, `_STATE_DIR`; dummy serve =
  `setsid sleep 300` reparented (a direct child would stay a zombie and keep `kill -0` true); `run_ctl` pops
  `OPENCODE_SERVE_START_EPOCH`/`_CONFIG_FILES`/`ORCHESTRATE_STATE_DIR` and sets `OPENCODE_SECRETS_ENV_FILE` to a missing path.
- RED on `159df08`: `python3 -m unittest tests.test_serve_ctl` → **`Ran 55 tests` `FAILED (failures=22)`**. Every new test
  failed with `64 != <expected>` and stderr `사용법: … {ensure|…|reload}` (unknown action), the usage test with
  `'freshness' not found in '사용법: …'`. FAIL list: config_files_override, fresh_when_start_is_newer…, freshness_does_not_stop…,
  missing_config_files_are_skipped, newer_opencode_binary…, not_running_with_dead_pid, not_running_without_pidfile,
  ps_lstart_fallback…, recycle_leaves_a_fresh_serve_alone, recycle_not_running, recycle_refuses_when_freshness_is_unknown,
  recycle_refuses_when_in_flight_state_is_unknown, recycle_refuses_while_a_mkdir…, …_project_delegation_lock…,
  …_global_delegation_lock…, recycle_stops_a_stale_idle_serve, stale_when_a_config_file…, stale_when_exe_is_deleted,
  start_epoch_override_without_proc_tree, unknown_when_start_epoch_override_is_not_numeric,
  unknown_when_start_time_cannot_be_determined, usage_lists_freshness_and_recycle.
  `test_freshness_does_not_stop_a_stale_serve` first passed vacuously (only checked "alive"); tightened to also assert
  `STALE`/1 before commit (PITFALLS 42).
- Doubt: RED failures are all at the dispatcher, so fixture correctness was only proven at GREEN — and one fixture was wrong
  (see task3: the fake proc dir mtime encoded the bad start-time source).

## task 3 (part 21-2) — GREEN
- `0d7f0e3` feat (delegated: `kit-scripts`, heavy, frozen runner, attach mode, `MODEL_USED=openai/gpt-6.1-sol`, exit 0).
  `Ran 55 tests` OK; `bash -n` clean. Mutations (`.orchestrate/mutation/t3a…t3f`): (a) ps failure → FRESH/0: 2 red;
  (b) lock probe removed: 4 red; mkdir-lock check removed: 1 red; `(deleted)` check removed: 6 red; binary-mtime check removed:
  1 red; start-epoch integer check removed: 1 red → **6/6 killed**.
- Review round 1: bash-reviewer PASS (🟠 empty `ps` output → `date -d ""` = today 00:00; 🟠 `stat` without `-L`),
  security-reviewer PASS (🟠 no identity check before kill, 🟠 proc dir mtime), silent-failure-hunter **REJECT** —
  🔴 R1: `/proc/<pid>` dir mtime is the inode instantiation time, not the process start → false FRESH; the fake proc fixture
  encoded the same assumption. (`stat /proc/1` to measure it was denied for me; the kernel semantics are the basis.)
- `2d644d9` test: review RED (+10): `fake_proc` now writes `<proc>/stat` (`btime`) and `<proc>/<pid>/stat` (field 22 ticks, comm
  `(open) code)`) and sets the dir mtime to NOW as a decoy; tests for stat-based start, unparsable stat → UNKNOWN, empty `ps`,
  symlinked binary/config, pid 0/1, unsignalable pid with proc entry, dead/missing mkdir-lock owner, `ORCHESTRATE_STATE_DIR`.
  Run on `0d7f0e3`: **`Ran 65 tests` `FAILED (failures=12)`** (9 new + 3 existing config-skew tests now catching the decoy;
  `test_mkdir_lock_without_pid_file_is_in_flight` already passed — regression guard).
- `e9da2b3` fix (delegated again, heavy, `MODEL_USED=openai/gpt-6.1-sol`, exit 0) → `Ran 65 tests` OK, `bash -n` clean.
  Real-process check (scratch test, not committed: `.orchestrate/scratch/realcheck/check_real_proc.py`, tmux server pid,
  default `/proc`, `freshness` only): `ps lstart` 2026-07-21 14:28:04; config mtime −6 s → `FRESH` exit 0, +6 s → `STALE` exit 1.
- Mutations on `e9da2b3` (`.orchestrate/mutation/r1`, applied/reverted one at a time): M1 start time from dir mtime 5 red ·
  M2 no empty-lstart guard 1 · M3 `stat` without `-L` 2 · M4 pid-1 guard removed 1 (pid-0 guard deliberately kept — removing it
  would make the test `kill 0` its own process group) · M5 EPERM→NOT_RUNNING 1 · M6 dead lock owner = busy 1 · M7 missing
  lock pid = not busy 1 · M8 no `ORCHESTRATE_STATE_DIR` probe 1 · M9 (a) ps failure → FRESH/0 4 · M10 (b) lock probe removed 6
  → **10/10 killed**.
- Review round 2: silent-failure-hunter **PASS** (R1 fixed; 🟡 macOS EPERM without `/proc` → NOT_RUNNING, garbage pidfile →
  NOT_RUNNING, probe→stop window, pid-changed guard untested, btime clock-step drift), bash-reviewer **PASS** (🟡 integer
  division ±1 s; 🟢 line-number cross-reference in the lock comment will drift; mkdir stale-owner check now in 3 places).
- Not fixed (follow-ups): identity check before kill (cmdline), serve answering without pidfile → UNKNOWN, zero config files
  checked, sessions without a delegation lock, stderr reasons swallowed, cron log timestamps, `serve.env`/agent files not
  watched, untested pid-changed guard.

## task 4 (part 21-2) — docs
- `5e278b1` README.md / README.ko.md bullet (delegated `kit-docs`, default, `MODEL_USED=openai/gpt-6-luna`).
  code-reviewer PASS with 🟠 "`OPENCODE_SERVE_START_EPOCH` overrides" (wrong — it is a fallback after `/proc`), 🟠 exit-code table
  incomplete for `recycle`, plus the "part of that directory"/"디렉터리의 일부" mistranslation of *part* (session).
- `112fa5e` review fixes (delegated, orchestrator-supplied text, `MODEL_USED=openai/gpt-6-luna`). Kept the clause "opt-in crons are
  planned for a later phase" — task4.md names Phase 30; the reviewer could not find it in the phase docs.
- `python3 scripts/docs-index.py` → `INDEX.md 갱신: 25개 문서` (re-run after the closing doc edits), then
  `python3 scripts/docs-index.py --check` → `INDEX.md 최신` exit 0. `phase-tools.py tasks 21` → all 4 `done`, `"complete": true`.
- Full suite (run by `discover` pattern groups because the container tests' failure dumps truncate the summary):
  `test_[!i]*` 541 (1 fail: test_rebrand) · `test_instr*` 8 OK · `test_install_[!cd]*` 88 OK · `test_install_cl*` 8 OK ·
  `test_install_co*` 13 (1 fail) · `test_install_da*` 16 (9 fail, from the progress line `..FF..FFFFFFF...`; summary truncated)
  → **674 tests, 11 failures = the task1 environmental set** (submodules not initialised here / README title).
- `bash -n core/scripts/opencode-serve-ctl.sh install.sh new-project.sh adopt-project.sh lib/stamp.sh` → exit 0.
  `git stash list` after reviews → empty.

### Part 21-2 notes for the supervisor
- Denials, 10 per my transcript: 6 × `python3 .orchestrate/mutation/<copy>/tests/test_serve_ctl.py ServeCtlFreshnessTest`
  (direct script run; `python3 -m unittest discover -s <copy>/tests -p test_serve_ctl.py` works), `stat -c %Y /proc/1`
  (outside working dirs), `echo $PPID` (unanalysable variable), `chmod 600` on a scratch file, `sed -i` on a mutation copy.
  Reviewer sub-agents reported their own denials (a `date -d ""` probe, a `stat /proc` probe, two awk probes).
- Events: `delegation_start` ×4 appended to the main `.orchestrate/events.jsonl` (ts from `date -Iseconds`).
- Scratch left in `.orchestrate/scratch/` and `.orchestrate/mutation/{t3a..t3f,r1..r9}` (gitignored; r2–r9 unused copies —
  `sed`/extra Read cost made me reuse r1). The supervisor may delete them before phase-close (I cannot `rm`).
- Kit is now ahead of the host `model-doctor-cron.sh` check: the home session can replace `check_serve_freshness()` with a
  `bash <kit>/scripts/opencode-serve-ctl.sh recycle` cron line (out of scope here).

## PR body
Phase 21 — serve 신선도 점검 + 디렉터리별 reload (큐 K-OC2 + K-SC2)

**무엇**
- `core/scripts/opencode-serve-ctl.sh`: 호스트 판 동기화(`reload`, create 재시도) + 신규 `freshness`·`recycle`.
  - `freshness`: serve 기동 시각(`/proc/<pid>/stat` 필드 22 + btime → `OPENCODE_SERVE_START_EPOCH` → `ps -o lstart=`)과
    설정 파일 mtime·바이너리 교체(`exe (deleted)`/`stat -L`)를 비교. 판단 불가면 **`UNKNOWN` exit 3 — 절대 FRESH 아님**.
  - `recycle`: STALE 이고 위임 락(flock·mkdir 변형, `ORCHESTRATE_STATE_DIR` 포함)이 없을 때만 기존 `stop` 경로로 정지.
    다음 위임의 `ensure` 가 재기동. pid 0/1·신호 불가 pid 는 UNKNOWN.
- phase-tools(`event`, `handoff --resume`), run-delegation init-wait, docs-index `--check` 호스트 동기화(task1).
- README 영/국문: 세 서브커맨드·종료 코드표·opt-in cron 예시(킷은 cron 을 설치하지 않음).

**검증**
- RED 22건(디스패처 64) → GREEN, 리뷰 RED 12건 → GREEN. `tests.test_serve_ctl` 65 OK.
- 전체 674건 중 실패 11건 = task1 과 같은 환경 요인(서브모듈 미초기화 10, README 제목 1).
- 변이 16/16 사살(1차 6, 최종 10). 실프로세스 대조: ps lstart ±6초에서 FRESH/STALE 경계 정확.
- 리뷰: silent-failure-hunter 1차 🔴(proc 디렉터리 mtime ≠ 기동 시각) → 수정 후 PASS. bash·security·docs PASS.

**남은 것**
- pid 변경 가드 무테스트, kill 전 프로세스 신원 확인 없음, 위임 락 없는 세션(대화형 attach) 미감지.
- 호스트 `model-doctor-cron.sh` 교체·크론 등록은 홈 세션 몫.
