# Project settings and rules

Owned by this project; sync never overwrites it. Machine-readable settings
are in `project.json`.

## Settings

In `project.json`; the code reads them and prints what you need (`batch start`
prints `max_parallel_implementers`; `next` says when a survey, housekeeping, retro or
checkpoint is due). Setup writes `harness_commands`, the relay's headless command
per harness; `tools/agents/setup smoke` proves it.

- `install_command` (default empty, off): the project's dependency install. It runs in every scratch
  worktree (`ticket.py merge` and the revert check) before `verify_command`. Scratch worktrees live outside the main
  checkout and have no packages without it.
- `survey_every_merged_tickets` (default 0, off): a survey is due after each spec ships; above 0 it
  is also due after that many merged ticket PRs.
- `checkpoint_after_jobs` (default 8; projects set up earlier have it as
  `restart_after_jobs`, which is still read): after this many merges and review
  verdicts on open specs since the orchestrator's last `Report` note, `next`
  says "Checkpoint due": post a Report and keep working.
- `resume_command`: the line that starts a fresh orchestrator session resumed
  with `/bt-resume`, proved by setup; `watch.py` gives it to the owner. Empty:
  it says to start an orchestrator session and type `/bt-resume`.
- `watch_stale_minutes` (default 30, never below 10): `watch.py` treats the
  orchestrator's session as ended when `ticket.py next` hasn't stamped
  `.work/watch/heartbeat` for this long (`next --wait` stamps it at least every
  5 minutes), then tells the owner if work is still in flight.
- `stall_minutes` (default 60; 0 turns it off): the routine loop stops and hands
  back to the orchestrator when work is in flight and nothing has moved (the
  board, or any relay's files) for this long.
- `test_paths` (optional): globs for the test files `ticket.py revert-check`
  keeps as on the PR head. Unset: a path with a `test`, `tests`, `spec` or
  `__tests__` folder at any depth, or a file named `test_*`, `*_test.*`,
  `*.test.*` or `*.spec.*`.
- `keep_session_logs` (default 20): `ticket.py tidy` keeps this many newest
  relay sessions per identity.
- `ticket_limits` (default 8 acceptance criteria, 10 Touches entries): `lint`
  refuses bigger slices and bugs.

## Harness locations

- OpenCode: v2.6.7, used by orchestrator (interactive) and by implementer and reviewer as sub-agents; rules `AGENTS.md`; skills `.agents/skills/`; project config `opencode.json` (deny-first permissions, narrow shell allowlist, `/tmp` and worktree `/workspace/.worktrees/baton-pantry` external directories); sub-agent definitions `.opencode/agents/{implementer,reviewer}.md` (each pins its model); plugin `.opencode/plugins/baton.js` (guard hook + session-start check); `opencode run --standalone --archived --agent {role} {model_args} {prompt}` is recorded in `harness_commands` for headless use; guard first on PATH via the launch line `PATH="$PWD/tools/agents/guard:$PATH"`, and `AGENT_SIGNATURE=orchestrator` in the launching environment; a sub-agent's shell inherits the orchestrator's `AGENT_SIGNATURE` and prefixes each `ticket.py` call with `AGENT_SIGNATURE=<role>#<n>` (allowed per identity in `opencode.json`); headless logs `.work/smoke/opencode/run.log` and `.work/relay/<id>/<seq>.log`, session data `$XDG_DATA_HOME/opencode/opencode.db` and log `$XDG_DATA_HOME/opencode/log/opencode.log`, transcript via `opencode session export <id>`. Global config `~/.config/opencode/opencode.json` and managed `/etc/opencode/opencode.json` are loaded; neither was changed.

## Model proof

- Orchestrator: OpenCode, `openrouter/deepseek/deepseek-v4.1-flash-1214` @ default; [verified: this setup session was launched by OpenCode with `--model openrouter/deepseek/deepseek-v4.1-flash-1214`; `opencode --version` 2.6.7; `opencode run --help` lists `--model`, `--prompt`]. Interactive launch: `AGENT_SIGNATURE=orchestrator PATH="$PWD/tools/agents/guard:$PATH" opencode`; resume line: `AGENT_SIGNATURE=orchestrator PATH="$PWD/tools/agents/guard:$PATH" opencode --prompt "/bt-resume"` [verified: `--prompt, -p` in `opencode --help`; the prompt-arrival behavior is unverified until the owner's first hand-run].
- Implementer: OpenCode, `openrouter/recursive/flint-v1.1:free` @ default; [verified: `opencode run --standalone --format json --archived --model openrouter/recursive/flint-v1.1:free "Reply with exactly: OK"` then `opencode session export ses_d52ceac52ffeG5wRl9Qs7xbZJz` → `{"id": "recursive/flint-v1.1:free", "providerID": "openrouter", "variant": "default"}`; `#high` failed "Variant unavailable for openrouter/recursive/flint-v1.1:free: high"; `opencode debug agents` resolved `.opencode/agents/implementer.md` to openrouter / recursive/flint-v1.1:free]; guard, allowlist and signature [verified: `python3 tools/agents/setup smoke --harness OpenCode --role implementer` 2026-12-25: 18 ok, 0 fail, including guard on path, git guard on path, guarded write refused, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, signature set, unlisted tool refused, agent loaded, plugin ran the guard].
- Reviewer: OpenCode, `openrouter/nvidia/nemotron-3.5-super-vl:free` @ default; [verified: `opencode run --standalone --format json --archived --model openrouter/nvidia/nemotron-3.5-super-vl:free --agent reviewer "Reply with exactly: OK"` exited 0; `opencode debug agents` resolved `.opencode/agents/reviewer.md` to openrouter / nvidia/nemotron-3.5-super-vl:free; effort is the model's default (no valid variant probed beyond default)]; guard, allowlist and signature [verified: `python3 tools/agents/setup smoke --harness OpenCode --role reviewer` 2026-12-25: 18 ok, 0 fail, including guard on path, git guard on path, guarded write refused, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, signature set, unlisted tool refused, agent loaded, plugin ran the guard].

## Extras

<!-- Optional extras the owner chose at setup, each enabled only in this project's own config (never
globally), one `- <Extra> [role, role]: <session-start line>` per extra and role set, written by
`python3 tools/agents/setup extras enable <Extra>`. Read your role's lines at session start
(bt-work Session start). The method never depends on an extra: with none enabled, nothing
changes. -->

## Smoke test results

<!-- Written by `python3 tools/agents/setup smoke --harness <name>`: one `- <Harness> verified <date>: ...`
line per harness, what the setup session checked from inside the harness's shell. -->

- OpenCode implementer verified 2026-12-25: passed harness ran, guard on path, gh read, guarded write refused, signature set, viewer permission, issues enabled, labels creatable, push dry run, git guard on path, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, unlisted tool refused, agent loaded, plugin ran the guard, exit code meaning, log location; role implementer, model openrouter/recursive/flint-v1.1:free, effort default
- OpenCode reviewer verified 2026-12-25: passed harness ran, guard on path, gh read, guarded write refused, signature set, viewer permission, issues enabled, labels creatable, push dry run, git guard on path, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, unlisted tool refused, agent loaded, plugin ran the guard, exit code meaning, log location; role reviewer, model openrouter/nvidia/nemotron-3.5-super-vl:free, effort default

## Project-specific rules

<!-- Rules that apply only to this project, each naming the incident that
caused it. General rules go to the master copy instead. -->

- CLI-seam tests must turn unexpected argument rejection into an assertion failure (catch `SystemExit` and call `self.fail`, as `run_cli_json` in `tests/test_pantry.py` does). A red run for a new subcommand whose output ends in `argparse: invalid choice` (or another argparse rejection of that subcommand) is a valid red proof, not an inconclusive error. Incident: tickets #4-#6 added CLI tests before the new subcommands existed, so argparse exited with `SystemExit` before any assertion, and the batch report miscalled the #5 and #6 red proofs inconclusive; #7 later added `run_cli_json`.
