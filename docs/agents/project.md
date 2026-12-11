# Project settings and rules

Owned by this project; sync never overwrites it. Machine-readable settings
are in `project.json`.

## Settings

In `project.json`; the code reads them and prints what you need (`batch start`
prints `max_parallel_implementers`; `next` says when a survey, housekeeping, retro or
checkpoint is due). Setup writes `harness_commands`, the relay's headless command
per harness; `tools/agents/setup smoke` proves it.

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
- `test_paths` (optional): globs for the test files `ticket.py revert-check`
  keeps as on the PR head. Unset: a path with a `test`, `tests`, `spec` or
  `__tests__` folder at any depth, or a file named `test_*`, `*_test.*`,
  `*.test.*` or `*.spec.*`.
- `keep_session_logs` (default 20): `ticket.py tidy` keeps this many newest
  relay sessions per identity.
- `ticket_limits` (default 8 acceptance criteria, 10 Touches entries): `lint`
  refuses bigger slices and bugs.

## Harness locations

- OpenCode: rules in `AGENTS.md`, `opencode.json` (deny-first permissions) and `.opencode/agents/<role>.md`; hooks in `.opencode/plugins/baton.js` (session-start check and the guard hook); logs captured by the launcher in `.work/smoke/opencode/run.log` and `.work/relay/<id>/<seq>.log` (`opencode debug paths` for the harness's own logs); guard first on PATH by launching with `PATH="$PWD/tools/agents/guard:$PATH"` (relay and smoke put the guard first in the child's environment themselves; proved: `PATH="$PWD/tools/agents/guard:$PATH" command -v gh` and `command -v git` printed `/workspace/baton-pantry/tools/agents/guard/gh` and `/workspace/baton-pantry/tools/agents/guard/git`); `AGENT_SIGNATURE` reaches a session and its sub-agents' shells from the launching environment (sub-agents sign their own `ticket.py` calls with the `AGENT_SIGNATURE=<identity>` prefix rules in `opencode.json`); facts 6 to 8 (guard, allowlist, signature in a headless run) are [unverified] until a passing smoke — see Model proof.

## Model proof

- Orchestrator: OpenCode, openrouter/meta/muse-ember-1.1:free @ default; [verified: `opencode models` lists `openrouter/meta/muse-ember-1.1:free` and this setup session runs it] Interactive launch: `AGENT_SIGNATURE=orchestrator PATH="$PWD/tools/agents/guard:$PATH" opencode` [verified: `opencode --help`]; resume line adds `--prompt "/bt-resume"` [unverified: the flag exists in `opencode --help` / `opencode run --help`, that the prompt arrives as the first prompt needs an owner hand-run]
- Implementer: OpenCode (sub-agent, `.opencode/agents/implementer.md`), openrouter/meta/muse-ember-1.1:free @ default; [owner-switched 2026-12-11 from openrouter/google/gemma-4-31b-it:free after that model hit `Rate limit exceeded: free-models-per-day-high-balance` again on the spec #3 batch dispatch; the new model is verified as the orchestrator model above, but no headless implementer smoke has passed for it yet, so guard, signature and allowlist facts for this role remain unverified until a passing smoke; no `#variant` is set, so effort is `default`]
- Reviewer: OpenCode (sub-agent, `.opencode/agents/reviewer.md`), openrouter/meta/muse-ember-1.1:free @ default; [orchestrator-switched 2026-12-11 from openrouter/nvidia/nemotron-3-ultra-550b-a55b:free after that model hit `Rate limit exceeded: free-models-per-day-high-balance` on the spec #3 batch PR review dispatch, following the owner's same-day switch of the implementer role to this model; the new model is verified as the orchestrator model above, but no headless reviewer smoke has passed for it yet, so guard, signature and allowlist facts for this role remain unverified until a passing smoke; no `#variant` is set, so effort is `default`]
- Reviewer2: OpenCode (sub-agent, `.opencode/agents/reviewer2.md`), openrouter/meta/muse-ember-1.1:free @ default; [orchestrator-switched 2026-12-11 from openrouter/liquid/lfm-3-1.7b:free, whose setup smoke failed with `Rate limit exceeded: free-models-per-day-high-balance`, following the owner's same-day switch of the implementer role and the reviewer's switch to this model; the new model is verified as the orchestrator model above, but no headless reviewer2 smoke has passed for it yet, so guard, signature and allowlist facts for this role remain unverified until a passing smoke; no `#variant` is set, so effort is `default`]

## Extras

None enabled.

## Smoke test results

<!-- Written by `python3 tools/agents/setup smoke --harness <name>`: one `- <Harness> verified <date>: ...`
line per harness, what the setup session checked from inside the harness's shell. -->

- OpenCode reviewer2 FAILED 2026-12-11: passed agent loaded, exit code meaning, log location; failed harness ran, guard on path, gh read, guarded write refused, signature set, viewer permission, issues enabled, labels creatable, push dry run, git guard on path, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, unlisted tool refused, plugin ran the guard; role reviewer2, model openrouter/liquid/lfm-3-1.7b:free, effort default
- OpenCode implementer FAILED 2026-12-11: passed agent loaded, exit code meaning, log location; failed harness ran, guard on path, gh read, guarded write refused, signature set, viewer permission, issues enabled, labels creatable, push dry run, git guard on path, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, unlisted tool refused, plugin ran the guard; role implementer, model openrouter/google/gemma-4-31b-it:free, effort default
- OpenCode reviewer FAILED 2026-12-11: passed agent loaded, exit code meaning, log location; failed harness ran, guard on path, gh read, guarded write refused, signature set, viewer permission, issues enabled, labels creatable, push dry run, git guard on path, git write refused, allowlist allows ticket.py, allowlist refuses outside commands, unlisted tool refused, plugin ran the guard; role reviewer, model openrouter/nvidia/nemotron-3-ultra-550b-a55b:free, effort default

## Project-specific rules

<!-- Rules that apply only to this project, each naming the incident that
caused it. General rules go to the master copy instead. -->

- Brief a batch runner dispatched as a sub-agent to build inline: on this
  harness it cannot spawn per-ticket sub-agents (nested dispatch was
  depth-refused in the spec #3 batch, with the same fallback for #4). Use
  bt-implement-spec's No sub-agents path, and disclose the inline
  self-checks in the batch report.
