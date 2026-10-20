# Phase 21 — serve freshness check + per-directory reload (queue K-OC2 · 2026-10-19)

## Why
- Queue row K-OC2 (approved by the user 2026-09-02, prerequisite K-RD1 done). Background in `QUEUE.md` 「K-OC2 배경」:
  the host serve ran 19 days on a deleted binary and never saw config edits, because the only recycle trigger
  lived inside `opencode-autoupdate.sh`'s `UPGRADED=1` branch. [canonical: QUEUE.md]
- The host fixed it with `check_serve_freshness()` in `~/.local/bin/model-doctor-cron.sh` (lines 30–98, a host-only
  asset outside the manifest). This phase extracts that check into the kit. [measured 2026-10-19: `sed -n 30,98p`]
- A second staleness mode appeared since: the serve caches config + `.opencode/agent/*` **per directory** on first
  use; an edited agent file stays invisible until `POST /instance/dispose?directory=<dir>`. The host repos fixed it
  with a `reload` subcommand (tobuilder-bot `scripts/opencode-serve-ctl.sh` lines 327–385, commits `7d67b18e`,
  `cbba5463`). Supervisor decision: port it in the same phase (same failure family: "serve does not see the config
  you changed"). [measured 2026-10-19]

## Decision taken at kickoff (the queue row left it open)
- **Subcommands of `core/scripts/opencode-serve-ctl.sh`**, not a separate cron wrapper: `freshness` (report only),
  `recycle` (freshness + stop when stale and nothing is in flight), `reload` (per-directory dispose).
  A host cron line calls `recycle`; the kit ships only a documented example line, no crontab writer.
- **No silent skip on platforms without `/proc`** (queue row risk note). When the start time or binary state cannot
  be determined the result is an explicit `UNKNOWN` with its own exit code — never "fresh".

## Measured premises (source grade on each)
- Kit `core/scripts/opencode-serve-ctl.sh` = 304 lines, subcommands `ensure|status|start|stop|sessions|session|create|abort`,
  argument count fixed at 1 (`[ "$#" -eq 1 ] || usage`). `scripts/opencode-serve-ctl.sh` is a **symlink** to it
  (CLAUDE.md) — edit `core/scripts/` only. [measured 2026-10-19]
- This phase edits the serve ctl that `run-delegation.sh` calls → PITFALLS 13 + 32 apply: delegate through a
  **frozen copy** of both `run-delegation.sh` and `opencode-serve-ctl.sh` taken before task2 starts, never through
  the live symlinks. [canonical: CLAUDE.md pitfalls]
- Kit ctl keeps `PID_FILE="$STATE_DIR/serve.pid"`, `server_request <path> <method> <body|code|bodycode>`,
  `require_action_dir` (absolute path in `OPENCODE_SERVE_ACTION_DIR`). Use the pidfile, not `pgrep -x opencode`, to
  find the serve. [measured]
- Serve API (live serve `/doc`, 162 paths): `GET /session/status` takes `directory`/`workspace` query params and
  returned `{}` when idle — it is **per directory**, so it cannot prove "nothing in flight anywhere".
  `POST /instance/dispose` takes `directory`; `POST /global/dispose` exists (disposes every instance — not used here).
  [measured 2026-10-19 via curl on the host serve]
- Linux: `readlink /proc/<pid>/exe` ends in ` (deleted)` after a binary upgrade; `stat -c %Y /proc/<pid>` = process
  start epoch. [measured: host serve, exe `/home/jh/.opencode/bin/opencode`]
- Delegations hold a per-project lock `"$LOCK_DIR/opencode-<project>-<hash>.lock"` in `core/scripts/run-delegation.sh`
  (line ~174; `LOCK_DIR=${ORCHESTRATE_STATE_DIR:-$HOME/.local/state/orchestrate}`; flock on Linux, mkdir lock on macOS
  per the ctl header comment). [measured — read the script for the exact macOS shape before relying on it]
- Config files the host checks: `~/.config/opencode/{opencode.json,model-policy.json,provider-models.json}`. [measured]
- Tests: `tests/test_serve_ctl.py` (16 tests) is the existing isolation pattern (env overrides such as
  `OPENCODE_SERVE_ENV_FILE`, `OPENCODE_SERVE_STATE_DIR`). [measured]
- Skills: the kit repo has no `.claude/skills/` overlapping this domain. [measured: roster + `ls`]

## Scope (revised 2026-10-19 after the user approved the kit refresh plan `~/docs/2026-10-19-aigsparc-refresh-plan.md`)
This phase = refresh-plan row 21 = K-OC2 + K-SC2 (script sync).
1. task1 — sync serve-ctl (incl. `reload`), phase-tools (`event`, `handoff --resume`), run-delegation init-wait,
   docs-index (`--check`) from the staged host copies, with tests.
2. task2 RED → task3 GREEN — `freshness` / `recycle` on top of the synced serve-ctl.
3. task4 — docs, closing frontmatter, draft PR.

## Out of scope
- Editing the host `~/.local/bin/model-doctor-cron.sh` or the host crontab (home session switches it later).
- Touching the live serve, `~/.config/opencode`, `~/.local/state/orchestrate` — tests must isolate everything.
- `opencode-autoupdate.sh` (host-only).
- Any other drift between the kit ctl and the host repos' ctl (port-gap G13 — separate phase).

## DoD
- `python3 -m unittest discover -s tests -v` green; new tests fail on the pre-change script (RED recorded in HANDOFF).
- `bash -n core/scripts/opencode-serve-ctl.sh` clean; `scripts/opencode-serve-ctl.sh` is still a symlink.
- `usage` lists the three new subcommands.
- QUEUE.md K-OC2 → `done` (state column) with the phase number; INDEX regenerated by the closing task if the kit has a generator (`scripts/docs-index.py`).
- task files carry `status: done` · `commits:` · `cost:` frontmatter.

## Result (2026-10-20, parts 21-1 + 21-2)

### What landed
- task1 (part 21-1): host sync of serve-ctl (`reload`, create retry), phase-tools (`event`, `handoff --resume`),
  run-delegation init-wait, docs-index (`--check`) — details in HANDOFF `## task 1`.
- task2: `tests/test_serve_ctl.py::ServeCtlFreshnessTest` (22 RED tests, `17d139f`), +10 review tests (`2d644d9`).
- task3: `freshness` / `recycle` in `core/scripts/opencode-serve-ctl.sh` (`0d7f0e3`, review fixes `e9da2b3`):
  pidfile + `kill -0`; start time = `/proc/<pid>/stat` field 22 + `btime` / `CLK_TCK` → `OPENCODE_SERVE_START_EPOCH` →
  `ps -o lstart=`; any failure → `UNKNOWN` exit 3; binary skew (`exe (deleted)` / `stat -L` of `command -v opencode`);
  config skew (`stat -L`); `recycle` probes delegation locks (flock, mkdir variant with live owner, also
  `ORCHESTRATE_STATE_DIR`), reuses `stop` via `stop_server <expected pid>`.
- task4: README.md / README.ko.md bullet + exit-code table + opt-in cron example (`5e278b1`, `112fa5e`); INDEX regenerated.

### Decision changed during the phase (auto decision log)
- **Start-time source.** The kickoff premise "`stat -c %Y /proc/<pid>` = process start epoch [measured]" (also the host
  reference) was replaced: the proc dir mtime is the inode instantiation time, not the fork time (silent-failure-hunter
  🔴 on `0d7f0e3`; kernel semantics — `stat /proc/1` was denied in the part session, so the gap itself is not measured
  here). The new source was checked against a real process (tmux server, own user, report-only `freshness`): a config
  mtime 6 s before `ps lstart` → `FRESH`, 6 s after → `STALE`.

### Evidence
- RED (task2, on `159df08`): `Ran 55 tests` `FAILED (failures=22)` — all 22 new tests via `usage` → 64; the 33 earlier pass.
  Review RED (on `0d7f0e3`): `Ran 65 tests` `FAILED (failures=12)`; `test_mkdir_lock_without_pid_file_is_in_flight` passed
  already (regression guard).
- GREEN: `python3 -m unittest tests.test_serve_ctl` → `Ran 65 tests` OK. Full suite by `discover` pattern groups → 674 tests,
  11 failures = the same environmental set as task1 (10 install-container/dashboard: submodules not initialised in this
  worktree, PITFALLS 24; 1 `test_rebrand` README title). `bash -n` clean; `scripts/opencode-serve-ctl.sh` still a symlink.
- Mutations: 6/6 killed on `0d7f0e3`, 10/10 killed on `e9da2b3` (incl. the two required: UNKNOWN→0, lock probe removed).
- Reviews: round 1 bash PASS · security PASS · silent-failure-hunter REJECT (🔴 R1) → fixed; round 2 bash PASS ·
  silent-failure-hunter PASS; docs code-reviewer PASS (🟠 start-time wording, exit-code table → fixed in `112fa5e`).
- Denials: 10 per my transcript (part 21-2) — see HANDOFF.

### Open doubts / follow-ups
- The `stop_server` pid-changed guard (TOCTOU between judgement and stop) has no test.
- Not done (reviewer 🟠/🟡, recorded): process identity check before kill (cmdline), serve answering without a pidfile,
  zero config files checked still reports FRESH, sessions holding no delegation lock (interactive attach) are invisible,
  macOS EPERM without `/proc` reads as NOT_RUNNING, garbage pidfile → NOT_RUNNING, swallowed stderr in UNKNOWN reasons,
  1-second mtime granularity, `serve.env`/agent files not watched, probe→stop window for a new delegation.
