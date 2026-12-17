# History — how this got built, what was rejected, what broke

Problem/fix logging is how learning happens here. This file records the
decisions and dead ends so the next run follows the guide instead of
figuring it out again. Dates are 2026-12.

## Timeline

- **Dec 4** — Owner proposes the system: capture spontaneous ideas, turn
  them into projects/tasks, hierarchical + dependency-aware, every small
  action connected to its original purpose, bird's-eye + ground-level
  views. Review verdict: conditional reject building a new standalone
  system; thin Omarchy integration over an existing task engine instead.
  Nothing built.
- **Dec 17, 16:21** — Handover doc arrives from a planning conversation
  ([handover-2026-12-17.md](handover-2026-12-17.md)): goal, hierarchy,
  hard requirements, milestone plan. Its chosen fork base was **Tasc**
  (`github.com/aescoubas/tasc`).
- **Dec 17, 16:22** — Tasc verified live: **404**. Repo deleted, renamed,
  or made private; owner profile still loads. Forking it was dead as
  written — and it was never battle-tested reuse anyway (0 stars, plus
  Gemini/web/MCP surface to strip and MPL-2.0 obligations). Owner drops
  Tasc and section 5 of the handover; orders a Step 0 comparison of two
  candidates, no feature work until he picks.
- **Dec 17, ~16:34** — Step 0 comparison done on the target PC with
  portable extracts under `/tmp/step0` (synthetic databases only, nothing
  installed system-wide). Neither Go nor Taskwarrior was installed.
  `Super+N` was already bound to Firefox Neovim.
- **Dec 17, 16:49** — Owner asks if TaskFrame is better for unix-only.
  Answer: no — unix-only removes TaskFrame's one clear win (native
  Windows). Owner picks **B: Taskwarrior backend**.
- **Dec 17, 16:50** — Owner: build core against the portable `task`
  extract now, install the real package later.
- **Dec 17, ~16:53** — Core built and verified: `tq` CLI + time-log hook
  + tests + README, local git commit `54e8abc`. 8/8 tests pass against
  the portable extract; smoke scenario verified.
- **Dec 17, 16:56** — Owner: he can enter the pkexec password via
  Moonlight; move `Super+N`'s current binding to `Super+Alt+N`, use
  `Super+N` for task capture.
- **Dec 17, ~17:01** — Live install: Arch `task` via pkexec, `tq init`,
  hook, symlink, doctor clean, plugin `rubait.task` on the bar
  (commit `ddd0db7`), keybinds swapped, Hyprland reload clean, panel
  screenshot-verified.
- **Dec 17, 17:04** — Owner tests via Moonlight: inputs "don't seem to
  save". They had saved (two inbox ideas) — the panel gave no feedback.
  Fixed same hour (commit `74354da`): Enter stays open with inbox list,
  bar shows `? N`.
- **Dec 17, 17:14** — Owner asks for a proper GitHub repo + documents.
  This documentation set and the repo creation follow from that.

## Step 0: TaskFrame vs Taskwarrior (measured, not vibes)

Candidate A: **TaskFrame** (`mustachius/taskframe`, MIT, Go, pure-Go
SQLite, Bubble Tea TUI). Candidate B: **Taskwarrior** unmodified +
thin external program.

Performance was a tie at ~500 synthetic tasks on the target PC:
TaskFrame `add` median 27.7ms / export 41.1ms; Taskwarrior `add`
34.2ms / export 37.6ms. Both process-spawn-bound, both instant for a
capture overlay. Speed decided nothing.

What decided it was maintenance ownership:

- TaskFrame is clean (builds cold in 43s, `go vet` clean, 106 tests
  pass, WAL + foreign keys, append-only migrations, activity-log undo),
  but has no `kind`, `purpose`, estimate, blocks, time-log, or
  `status --json`; allows multiple simultaneous active tasks; completing
  a task does not clear its start. Adding the missing pieces touches
  schema, struct, scan/insert/update, diff, undo whitelist, snapshot,
  export/import, tokens, CLI, i18n, and TUI — estimated 4–6 focused
  days, then permanent divergence from an 8-star single-maintainer repo
  with no releases. Its CLI layer is nearly untested; no migration tests.
- Taskwarrior verified working with quirks (below). UDA config +
  ancestry/`next`/status program + hooks + time-log sidecar estimated
  2–3 days, **no fork**. Dependencies, recurrence, urgency, and undo are
  solved problems we do not re-own.
- TaskFrame's only clear win was native Windows. Owner confirmed
  unix-like only, which removed it. Taskwarrior on Windows means WSL.

What would flip the decision: evidence from daily use that the UDA
quirks bite, or the owner deciding to own one binary and its data model
long-term.

Also rejected earlier: building a fresh core (Dec 4 verdict), forking
Tasc (dead repo, Dec 17), a standalone system with its own database.

## Verified Taskwarrior quirks (found by testing, not docs)

- UDA named `parent` is forbidden (core recurrence attribute) →
  `parentuuid`.
- `kind:project` rejected when a `values` list is set → `kind:proj`.
- Recurring instances inherit UDAs including `parentuuid`.
- Shell-metacharacter titles and spaced `purpose` values store verbatim
  when passed as argv arrays — the plugin must never shell-interpolate.

## Problems and fixes

1. **argparse vs capture grammar.** Options could not interleave with
   capture words (`--parent`, `priority:H` anywhere in the line).
   Fix: parse capture options manually, anywhere in the line.
2. **`doctor` reported unknown version.** Fixed during core testing.
3. **pkexec from SSH failed** — no polkit agent in that session.
   Fix: run inside the graphical user session (`systemd-run --user` +
   `WAYLAND_DISPLAY`) so the dialog reaches the desktop (Moonlight).
4. **`omarchy agent look plugin` claimed KeyboardPanel unavailable.**
   It says the same for Omarchy's own weather plugin — a look-tool
   limit, not a plugin fault. Verified by live screenshot instead.
5. **Captures looked unsaved.** Plain capture creates an inbox *idea*,
   but the panel showed only active/next *tasks* and closed instantly;
   bar stayed at checkmark. Data was fine, feedback was absent — which
   correctly looked broken. Fix (`74354da`): Enter saves and stays
   open, field cleared, Inbox list under the field, Esc closes, bar
   shows `? N` when only inbox ideas exist.
6. **Stale bar widget code.** After the fix, the panel updated but the
   bar kept running old QML through hot-reload and `reloadPlugins`.
   Fix: `omarchy restart shell`. Remember this before debugging QML
   that "didn't change".
7. **Keybind collision.** `Super+N` was Firefox Neovim;
   `Super+Shift+N`/`Super+Ctrl+N` are Omarchy defaults (Editor/Network).
   Owner's call: Firefox Neovim → `Super+Alt+N`, capture → `Super+N`.
   Backups kept (`bindings.lua.bak-task-idea`, `shell.json.bak-task-idea`).

## Verification status

Verified: 8/8 tests (6 unit, 2 integration with throwaway TASKDATA)
against both the portable extract and the real installed binary; smoke
scenario idea → project → tasks with `next` picking priority-H and
inheriting purpose; doctor clean; panel rendering and capture feedback
screenshot-verified; live keybinds verified after Hyprland reload.

Implemented-pending owner retest: capture feedback fix via Moonlight
(focus behaviour through streaming cannot be verified remotely).

Not built: break reminders, scheduling views, estimate-fit/skip in
`next`, Obsidian import, panel tree navigation, time-spent reporting.
