# Changelog

Notable changes to aigsparc, newest first. Each entry is one public release (`release: sync with private
development through <date>`). **If you already use the kit, read "Upgrading" in the entry you are moving to** —
`./install.sh` refreshes only some global assets, and it never overwrites files it already stamped into your
projects.

한국어: [CHANGELOG.ko.md](CHANGELOG.ko.md)

## How upgrades reach you

| What | Updated by `git pull && ./install.sh`? | What to do |
|---|---|---|
| `~/.claude/skills/*` from the kit, `~/.config/opencode/opencode.json` (previous file backed up), generated `model-policy.json` | Yes | — |
| `~/.claude/commands`, `~/.claude/supervisor`, `~/.local/bin/{supervisor-state.sh,skillpack-update-check.sh}`, other manifest files | **Only when missing** — `./install.sh --doctor --add-missing` fills missing files and never overwrites | `./install.sh --doctor` reports `DRIFT` lines; copy those files from the kit by hand if you want the new version |
| Scripts already stamped into a project (`<project>/scripts/*`) | **No** — `new-project.sh`/`adopt-project.sh` never overwrite existing files | Copy the changed files from `core/scripts/` into each project (diff first) |
| Project docs/roster you edited (`.claude/orchestrate.md`, `CLAUDE.md`, …) | No | Merge by hand if the entry says so |

Per-project script refresh (run from the kit checkout, once per project):

```bash
P=/path/to/your/project
for f in opencode-serve-ctl.sh phase-tools.py docs-index.py run-delegation.sh; do
  diff -q core/scripts/$f "$P/scripts/$f" || cp core/scripts/$f "$P/scripts/$f"
done
```

Keep local edits you made to those files: `diff` them first and re-apply your changes after copying. If your
project's `scripts/*` are symlinks into a kit checkout, skip this — `git pull` already updated them.

---

## 2026-10-20

### Fixed — 🔴 ECC install could replace your Claude Code hooks
- `install.sh` step 3/7 ran the ECC (everything-claude-code) installer **without `--no-hooks`**, so the ECC hook
  runtime could be written into `~/.claude/settings.json`, replacing hooks you had there.
- Now the step first runs `./install.sh --dry-run <langs> --no-hooks`. If the dry-run fails (its last 20 output
  lines are shown) or its plan mentions `settings.json` (the matching lines are shown), the ECC step is skipped
  with a warning and the rest of the install continues. The real install always passes `--no-hooks`.
- A failing real ECC install now warns and continues instead of stopping `install.sh`.

**Who is affected**: anyone who ran `./install.sh <language…>` (with ECC languages) from a kit release up to
2026-09-24.
**Check**:
1. `~/.claude/ecc/install-state.json` → `request.hookConsent`. `"declined"` = no hooks were installed. Anything
   else (`"enabled"`, `null`, missing) = check step 2.
2. Open `~/.claude/settings.json` → `hooks`. ECC hook commands reference ECC's hook scripts
   (`scripts/hooks/…`, `CLAUDE_PLUGIN_ROOT`, or your `everything-claude-code` checkout). If you did not want them,
   remove those entries (back up the file first) and restore your own hooks from your backup or dotfiles.

### Added — opencode serve
- `opencode-serve-ctl.sh reload` — disposes the serve's cached instance for one directory
  (`OPENCODE_SERVE_ACTION_DIR=<abs dir>`), so edited `.opencode/agent/*` or config are picked up without
  restarting the serve (which would kill other projects' running sessions). Refuses (exit 65) while a part is in
  flight in that directory; verifies the agent list afterwards.
- `opencode-serve-ctl.sh freshness` — prints `NOT_RUNNING` / `FRESH` / `STALE` / `UNKNOWN`: compares the serve's
  start time (`/proc/<pid>/stat` + boot time, else `OPENCODE_SERVE_START_EPOCH`, else `ps -o lstart=`) with the
  mtimes of `opencode.json`, `model-policy.json`, `provider-models.json` and checks for a replaced binary. If it
  cannot tell, it prints `UNKNOWN` (exit 3), never `FRESH`.
- `opencode-serve-ctl.sh recycle` — stops the serve only when it is `STALE` and no delegation lock is held
  (`RECYCLED`; otherwise `STALE_BUSY`). The next delegation restarts it. Sessions without a delegation lock (an
  interactive attach) are not detected — run it when you are not using opencode interactively. The kit installs
  no cron entry; an opt-in example line and the exit-code table are in the README.
- `create` now times out after 30 s and retries once; directory names are checked against a character whitelist
  (also after resolving symlinks).

### Added — phase tools
- `phase-tools.py event` — append a structured event line (replaces hand-written `tee -a …events.jsonl`).
- `phase-tools.py handoff --resume` — print where to resume from a HANDOFF file.
- `docs-index.py --check` — exit non-zero when `docs/phases/INDEX.md` is stale; preserved rows and a deterministic
  order.

### Changed
- `run-delegation.sh`: the init window is now `DELEGATION_INIT_WAIT_SEC` (default **600 s**, was a fixed 120 s).
  Slow first responses from newer models were declared `STALLED_AT_INIT` while the session kept working, which
  led to duplicate runs. An invalid value warns and falls back to 600.

### Upgrading
1. `git pull && ./install.sh <your usual flags>` — picks up the ECC fix for future installs.
2. Do the settings.json check above if you installed ECC before.
3. Refresh per-project scripts with the loop in "How upgrades reach you"
   (`opencode-serve-ctl.sh`, `phase-tools.py`, `docs-index.py`, `run-delegation.sh`).

### Known issues (fixes planned)
- In projects stamped by `new-project.sh`/`adopt-project.sh`, the copied `scripts/kit-doctor.sh` had its own
  `__PROJECT__` placeholder substituted, so its `--add-missing` no longer fills the project name into a missing
  `supervise-<project>` command. Run kit-doctor from the kit checkout (`./install.sh --doctor --add-missing`)
  instead of the project copy until the fix lands.
- ECC is not pinned to a tested version; the installer follows upstream HEAD.
- When the ECC step is skipped, the final install summary does not list it as a manual step — read the warning
  in the install output.

---

## 2026-09-24
- run-delegation: the four downstream variants unified into one script (limit/provider-error signatures).
- phase-tools: repository-root anchoring; supervisor tools added.
- Part contract fixes and the `/restart-prep` command.

## 2026-09-08
- `kit-doctor`: install self-check and missing-asset fill (`--doctor`, `--add-missing`), symlinked entry points.
- Delegation observability: run-delegation v3 events and limit signatures; model-policy with two scopes (project
  first, then host).
- Supervisor: `/supervise` command, `PROCEDURE.md`, `supervisor-state.sh` — a home session that drives a phase
  part by part.
- `skillpack-update-check`: daily skill-pack update detector (notifies only, never applies).
- Machine-readable task state (frontmatter + `phase-tools tasks`); docs-index recognises `DESIGN_`/`PLAN_` docs.

## 2026-08-17
- Rebrand to aigsprac (now spelled aigsparc).

## 2026-08-14
- `--containers=dashboard`: usage-dashboard container option in the installer.
- Installer wizard (arrow-key TUI, back navigation, subscription auth, browser container, chrome-devtools-mcp).
- run-delegation v3: opencode serve attach with per-project locks; `opencode-serve-ctl.sh` daemon manager.
