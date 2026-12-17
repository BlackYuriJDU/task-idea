# Setup — reproducing the working system from scratch

This is the exact setup that produced the working system on the target
machine (Omarchy / Arch + Hyprland, 2026-12-17), written so it can be
repeated on a fresh machine without rediscovery. For anything
Omarchy-specific, check `~/.agents/` on the machine first — the Omarchy
skill/docs there update constantly and outrank this file.

## Prerequisites

- Omarchy (Arch + Hyprland + Quickshell shell) for the plugin/keybind.
  The `tq` core alone needs only Python 3 and Taskwarrior, any Linux.
- Python 3 (stdlib only; developed on 3.14).
- Taskwarrior: Arch package `task` (3.6.0-1 at setup; binary reports
  3.5.0). Not installed by default on the target machine.

## 1. Install Taskwarrior

Root actions go through `pkexec` (graphical dialog), never `sudo`:

```bash
pkexec pacman -S task
task --version
```

Gotcha: `pkexec` from a plain SSH session fails — there is no polkit
agent in that session. Run it inside the graphical user session (e.g.
`systemd-run --user` with `WAYLAND_DISPLAY` set) so the dialog reaches
the desktop, or just run it in a local terminal.

## 2. Clone and initialise `tq`

```bash
git clone <this repo> ~/Projects/task-idea
cd ~/Projects/task-idea

# Add the UDAs (kind, parentuuid, purpose, estimate) to ~/.taskrc.
# Backs up taskrc first; idempotent.
./tq init

# Install the time-log hook
mkdir -p ~/.task/hooks
cp hooks/on-modify.tq-time-log ~/.task/hooks/
chmod +x ~/.task/hooks/on-modify.tq-time-log

# Put tq on PATH
ln -sf ~/Projects/task-idea/tq ~/.local/bin/tq

# Verify
tq doctor
```

Expected: doctor clean. On a fresh machine the database is empty; that
is correct.

## 3. Smoke test

```bash
tq add "big idea" --purpose "why it matters"
tq add p: the project --parent "big idea"
tq add t: first task --parent "the project" priority:H
tq next        # first task, with ancestry + inherited purpose
tq tree        # bird's-eye view
tq start "first task"
tq done "first task"   # completes, shows next; time log gets the interval
cat ~/.local/share/task-idea/time_log.jsonl
```

## 4. Omarchy plugin

```bash
mkdir -p ~/.config/omarchy/plugins/rubait.task
cp -r plugin/rubait.task/* ~/.config/omarchy/plugins/rubait.task/
omarchy plugin validate ~/.config/omarchy/plugins/rubait.task
omarchy bar put rubait.task --section centerEnd
```

This registers the widget in the shell config (`shell.json`); back that
file up before editing by hand. On the target machine the backup is
`shell.json.bak-task-idea`.

Gotcha: after editing plugin QML, the bar widget instance may keep
running stale code despite hot-reload/`reloadPlugins` (observed
2026-12-17: panel updated, bar label frozen). `omarchy restart shell`
forces fresh code.

Gotcha: `omarchy agent look plugin` reports `KeyboardPanel unavailable`
for this plugin and for Omarchy's own weather plugin alike — a
look-tool limit, not a plugin error. Verify visually instead.

## 5. Keybind

`Super+N` is capture. On the target machine `Super+N` was previously
bound to Firefox Neovim; it was moved to `Super+Alt+N` (owner's call,
2026-12-17). Back up `~/.config/hypr/bindings.lua` first (target
machine backup: `bindings.lua.bak-task-idea`), then:

```lua
o.bind("SUPER + N", "Task capture", "omarchy-shell shell toggle rubait.task")
o.bind("SUPER + ALT + N", "Firefox Neovim", "<previous Super+N command>")
```

Reload Hyprland and verify the live binds (modmask 64 = Super+N,
72 = Super+Alt+N on the target machine). Note `Super+Shift+N` (Editor)
and `Super+Ctrl+N` (Network) are Omarchy defaults — do not reuse them.

## 6. Verify end to end

1. Press `Super+N`: panel opens, capture field focused.
2. Type a plain line, Enter: it saves as an inbox idea, the panel stays
   open, and the idea appears in the Inbox list immediately.
3. Esc closes. Bar shows `? N` while only inbox ideas exist.
4. `tq add t: real task` in a terminal, open the panel: it shows as
   next with ancestry/purpose; Start next / Done / Stop work.
5. `Super+Alt+N` still opens whatever was moved there.

Focus behaviour through remote streaming (Moonlight) is the one thing
that could not be verified remotely at setup time; test it locally.

## Tests

```bash
python3 -m unittest discover -s tests -v                 # unit only
TQ_TEST_TASK_BIN=/path/to/task \
  python3 -m unittest discover -s tests -v               # + integration
```

Integration tests use a throwaway `TASKDATA`/`TASKRC` and never touch
real task data. `TQ_TEST_THEME` may point at a `default.theme` file for
portable/extracted Taskwarrior builds that cannot find their theme.

## Environment variables

| Variable      | Meaning                                  |
|---------------|------------------------------------------|
| `TQ_TASK_BIN` | Path to the `task` binary                |
| `TASKRC`      | Taskwarrior config (default `~/.taskrc`) |
| `TASKDATA`    | Taskwarrior data directory               |
| `TQ_TIME_LOG` | JSONL time log path                      |

## Uninstall / rollback

- Remove the keybind lines, restore `bindings.lua`/`shell.json` backups,
  reload Hyprland, `omarchy restart shell`.
- Remove `~/.config/omarchy/plugins/rubait.task`, the `tq` symlink, and
  the hook. Taskwarrior data and `~/.taskrc` UDAs can stay — plain
  `task` keeps working with or without them.
