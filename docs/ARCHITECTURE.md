# Architecture

## The idea

A keyboard-first personal system for capturing spontaneous ideas, turning
them into projects and actionable tasks, and always being able to answer
two questions:

- **Bird's-eye:** everything I am planning/building, and how it connects.
- **Ground-level:** what exactly do I do next, and *why* does it exist?

It is not a conventional to-do list. Every task stays connected to its
originating idea and purpose. Capture must take a couple of keystrokes and
no thought about how the tool works, or it breaks focus and will not be
used.

Hard requirements (from the owner, 2026-12-04 and 2026-12-17):

1. Keyboard-first; capture in seconds via a global shortcut.
2. No focus break — no cognitive effort to switch to or operate the tool.
3. Desktop integration: active task in the Omarchy top bar, with
   complete/switch without leaving the keyboard.
4. Hierarchy: idea → project → task → subtask, all levels optional and
   editable; dependencies separate from hierarchy.
5. Time: estimates, time spent, breaks, scheduling, recurrence.
6. Persistent, reliable storage. Omarchy first; core kept portable.

## The decision: do not build a task engine

The core design decision (2026-12-17, evidence in
[HISTORY.md](HISTORY.md)) was to **not** write a new task database/engine.
Taskwarrior already solves storage, dependencies, recurrence, urgency,
undo, and sync-grade data handling. What it does not understand is the
idea/project/task hierarchy, purpose, ancestry, and the `next` rule.
So the system is a thin layer over an **unmodified** Taskwarrior:

```
Super+N ──► Omarchy plugin (QML) ──argv──► tq (Python stdlib CLI)
                                              │            ▲
                                     task CLI │            │ task export (JSON)
                                              ▼            │
                                          Taskwarrior (unmodified)
                                              │
                                     on-modify hook ──► time_log.jsonl
```

- **Taskwarrior** owns: storage, `depends:`, recurrence, wait/scheduled,
  priority, due dates, undo.
- **`tq`** owns: hierarchy rules, purpose inheritance, ancestry, the
  `next` rule, capture grammar, integrity checks (`doctor`).
- **Omarchy plugin** owns: bar label, capture panel, Start/Done/Stop.
  It contains no task logic; it shells out to `tq` with argv arrays
  (never shell interpolation — task titles are user input in an
  unsandboxed shell) and renders all task text as `Text.PlainText`.

No daemon, no database of our own, no build step. If `tq` disappeared
tomorrow, all data would still be readable with plain `task` commands.

## Data model

Hierarchy lives in Taskwarrior UDAs (user-defined attributes), added to
`~/.taskrc` by `tq init`:

| UDA          | Type   | Meaning                                             |
|--------------|--------|-----------------------------------------------------|
| `kind`       | string | `idea` \| `proj` \| `task` (values list enforced)  |
| `parentuuid` | string | UUID of the parent item (hierarchy edge)            |
| `purpose`    | string | Why this exists; inherited down the ancestry chain  |
| `estimate`   | numeric| Estimated minutes                                   |

Dependencies are **not** hierarchy: they use native Taskwarrior
`depends:` and can cross the tree. A task can be blocked by a task in a
different project.

Rules enforced by `tq` on write, checked by `tq doctor`:

- Kind ordering (`ALLOWED_PARENTS` in `tq`): an idea's children are
  ideas (sub-ideas) and projects, a project's children are tasks, a
  task's children are tasks (subtasks). A task directly under an idea
  is rejected — it would skip the project layer that carries purpose.
  Any kind may also sit at root.
- Parent must exist; no cycles; no orphans.
- Single active task: `tq start` stops any other active task first.

Verified Taskwarrior quirks that shaped this (2026-12-17, Arch
`task` 3.6.0-1, binary reports 3.5.0):

- A UDA named `parent` is **forbidden** (core recurrence attribute) —
  hence `parentuuid`.
- `kind:project` is **rejected** when a `values` list is set — hence
  `kind:proj`.
- Recurring instances inherit UDAs, including `parentuuid`, so a
  recurring task stays attached to its parent.

## Components

### `tq` — single-file Python 3 stdlib CLI (626 lines)

No dependencies, no build step. All writes go through the `task` CLI as
argv arrays; all reads go through `task export`. `tq` never touches
Taskwarrior's storage files.

Commands: `add`, `next`, `status`, `tree`, `start`, `stop`, `done`,
`doctor`, `init`.

Capture grammar (one line, designed for the Super+N panel):

```
tq add "big idea" --purpose "why it matters"   # plain = inbox idea
tq add p: the project --parent "big idea"
tq add t: first task --parent "the project" priority:H due:tomorrow
tq add > subtask of the active task
```

Plain text = idea, `p:` project, `t:` task, `i:` idea, `>` nest under
the active task. Native Taskwarrior tokens (`due:`, `wait:`,
`scheduled:`, `recur:`, `priority:`, `project:`, `depends:`, `+tag`)
pass through untouched. Selectors are a UUID, a numeric id, or a unique
description substring.

The `next` rule: pending tasks only; blocked (open `depends:`)
excluded; tasks with unfinished children excluded (do the child first);
waiting and future-scheduled excluded. Ordered by priority, then due
date, then age. Output includes the full ancestry chain and the
inherited purpose — the "why" is part of the answer, not a lookup.

`status` emits active + next + counts as JSON; it is the bar widget's
feed. `doctor` checks the binary, hierarchy integrity (orphans, cycles,
kind ordering, single-active), and the time log.

Environment: `TQ_TASK_BIN`, `TASKRC`, `TASKDATA`, `TQ_TIME_LOG`.

### `hooks/on-modify.tq-time-log` — time history

Taskwarrior records that a task *is* started, not the history of
start/stop intervals. The on-modify hook appends every start/stop/done
transition to a JSONL log (`$TQ_TIME_LOG`, default
`~/.local/share/task-idea/time_log.jsonl`). The hook never blocks a
task operation; logging errors are swallowed. This log is the raw
material for future time-spent and break features.

### `plugin/rubait.task` — Omarchy bar widget + capture panel

QML plugin (`BarWidget.qml`, `Panel.qml`, `manifest.json`):

- Bar label: active task with elapsed time, else next task, else `? N`
  when only inbox ideas exist, else a checkmark.
- Panel (Super+N or click): capture field, active/next with ancestry +
  purpose, recent inbox ideas, Start next / Done / Stop buttons.
  Enter saves and **stays open** with the inbox list updated (capture
  several in a row); Esc closes.
- Status refreshes on open, after actions, and every 30s only while a
  task is active — an idle widget spawns no processes. Tradeoff: CLI
  changes made outside the panel can leave the bar label stale until
  the panel opens. Accepted for v1; documented, not hidden.

## Known v1 limits

- Single-active is enforced in `tq start` only. Direct `task start`
  bypasses it; `tq doctor` reports violations.
- Hierarchy integrity is enforced by `tq` on write. Direct `task` edits
  with UDAs can create states `tq` would reject; `doctor` finds them.
- Hooks can be bypassed with `rc.hooks=off`; the time log then has gaps.
- No daemon means no break reminders yet (a shell-process timer dies
  with the shell). Check Omarchy's built-in reminders before building.
- Windows would mean WSL for Taskwarrior (Cygwin unsupported). Accepted:
  Omarchy/Linux first, core is portable Python + CLI calls.

## Performance (measured 2026-12-17, ~500 synthetic tasks)

- `task add` median ~34ms; `task export` ~38ms.
- `tq next/status/tree` ~95ms median; capture add ~130ms.
- Instant enough for a capture overlay. If it ever feels slow, the fix
  is fewer `task export` calls, not a rewrite.

## Roadmap (not built)

Break reminders, scheduling views, estimate-fit `next` ("I have 20
minutes"), skip/snooze for contextually blocked top tasks, Obsidian
import, tree navigation in the panel, time-spent reporting from the
JSONL log.
