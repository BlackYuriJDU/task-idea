<!-- One topic per PR. See CONTRIBUTING.md. -->

## What / why

<!-- What changes, and what problem it solves. Link the issue if any. -->

## Verification

<!-- Paste the full-suite result. Integration must not be skipped:
     TQ_TEST_TASK_BIN="$(which task)" python3 -m unittest discover -s tests -v -->

- [ ] Full test suite passes with integration enabled (paste output below)
- [ ] Verified against a scratch `TASKDATA`/`TASKRC`, not a real task database
- [ ] Plugin/QML changes verified visually in a live Omarchy session
      (or explicitly marked implemented-pending-visual-check)
- [ ] Docs updated in this PR where behaviour changed
      (README / docs/ARCHITECTURE.md / docs/SETUP.md), including
      removing stale "known limit" notes this PR fixes

```text
<test output>
```

## Invariants check

- [ ] `tq`/hook stay single-file, Python stdlib only, no new dependencies
- [ ] Writes still go through the `task` CLI as argv arrays (no shell),
      reads through `task export`; no direct Taskwarrior storage access
- [ ] Hook still never blocks a task operation and always echoes the
      new task JSON
- [ ] Task text in QML still renders as `Text.PlainText`
