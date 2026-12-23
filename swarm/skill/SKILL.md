---
name: agy-swarm
description: Launch, monitor, and terminate headless agy (Antigravity CLI) native swarms on Windows via the agy_swarm.py harness.
version: 1
author: omp
metadata:
  hermes:
    tags:
      - antigravity
      - agy
      - swarm
      - multi-agent
      - freellmapi
---

# agy native swarm: launch / monitor / terminate

Drive `agy.exe` headless with its built-in **Swarm** plugin (embedded in the Language Server, gated on
`enable-native-swarm`, on by default) from a script, not the TUI.

## Prerequisites (all verified on this machine, 2026-12-21)

1. **Gateway env** pointing agy at the FreeLLMAPI router (`http://127.0.0.1:31415/v1`, OpenAI wire):
   `AGY_LLM_GATEWAY_URL`, `AGY_LLM_GATEWAY_WIRE_PROTOCOL=openai`, `AGY_LLM_GATEWAY_API_KEY`
   (from `C:\Users\zerou\diag\keys\freellm.key`), optional `AGY_LLM_GATEWAY_MODELS`, `AGY_LLM_DEFAULT_MODEL`.
   Persisted as user env vars via `setx`; `agy_swarm.py` also injects them per launch.
   Without them agy prints `Authentication Error, No api key passed in.`
   **FreeLLMAPI now runs on gx10 (Docker, `192.168.2.52:31415`)**, not on Windows. agy refuses a plain-http
   non-loopback gateway URL (`uses plain http to a non-loopback host`), so Windows keeps
   `AGY_LLM_GATEWAY_URL=http://127.0.0.1:31415/v1` and a loopback SSH tunnel forwards it to gx10:
   `C:\Users\zerou\.config\freellmapi-gx10-tunnel\tunnel.ps1` (started by `Startup\freellmapi-gx10-tunnel.vbs`,
   logs to `.config\freellmapi-gx10-tunnel\tunnel.log`, guard loop every 15 s). If agy hangs on connect
   refused, check `netstat -ano | findstr :31415` - the tunnel should be LISTENING on `127.0.0.1:31415`.
2. **The model you pass to `--model` must be listed** in
   `C:\ProgramData\Antigravity\admin_settings.json` → `models.list[].modelId` (cap: 32 entries).
   That is the file the Windows CLI actually reads — NOT `~/.gemini/antigravity/admin_settings.json`
   nor `%APPDATA%\Antigravity\admin_settings.json`. A model missing there fails instantly with
   `invalid model selection … not recognized as a known model or custom model in settings`.
3. **A model that can emit tool calls.** `auto:free` has been the reliable choice
   (`supports_tools=1`). `auto:reliable`/`auto` route to Beam-1.0 which has produced malformed
   tool-call markup (literal DSML tags) and stalls on multi-step swarm work. Route quality also drifts
   with key quota, so a 429 (`keys are paused by provider free limits`) is a router condition, not an agy bug.

## The harness

`C:\Users\zerou\.local\bin\agy_swarm.py` (stdlib only; state under `C:\Users\zerou\.agy_swarm\`).

```bash
python C:/Users/zerou/.local/bin/agy_swarm.py launch "<task>" --model auto:free --name mytask
python C:/Users/zerou/.local/bin/agy_swarm.py list
python C:/Users/zerou/.local/bin/agy_swarm.py status [<id>] --lines 20
python C:/Users/zerou/.local/bin/agy_swarm.py board <id>          # board/worker lines only
python C:/Users/zerou/.local/bin/agy_swarm.py kill <id|all>
```

- `launch` runs `agy.exe --dangerously-skip-permissions --model <m> --output-format stream-json --print <prompt>`
  detached with its own log, and records the pid. The prompt makes the coordinator title the swarm,
  split the task into non-colliding slices, `swarm add` one worker per slice, then `swarm status`.
- `status` parses the `stream-json` log into readable lines (init, tool calls with args/output, merged text,
  final result), so progress is visible while it runs.
- `kill <id>` terminates only that swarm: the coordinator plus every agy.exe whose parent chain
  leads to it. Windows keeps the dead parent's PID on reparented processes, so a swarm's parked
  workers stay attributable to their own swarm. Verified: killing swarm K mid-run left concurrent
  swarm L running to completion.

## Running several swarms at once

Each `launch` is an independent `agy` process with its own sidecar, board and worker set
(the board is per-conversation), so N swarms run in parallel by launching N times.
Manage them by id:

```bash
python C:/Users/zerou/.local/bin/agy_swarm.py launch "<task A>" --name A
python C:/Users/zerou/.local/bin/agy_swarm.py launch "<task B>" --name B
python C:/Users/zerou/.local/bin/agy_swarm.py status            # all swarms
python C:/Users/zerou/.local/bin/agy_swarm.py status <idA>      # one swarm + log tail
python C:/Users/zerou/.local/bin/agy_swarm.py kill <idA>        # B unaffected
python C:/Users/zerou/.local/bin/agy_swarm.py kill all
```

Do NOT kill by "other agy.exe processes" heuristics: with concurrent swarms the only safe
ownership signal is the parent chain from the coordinator PID.
`--app_data_dir` / `ANTIGRAVITY_SIDECAR_APP_DATA_DIR` exist if a swarm ever needs a fully
separate board directory, but separate boards are already the default per conversation.

## Raw invocation (no harness)

```bash
# 127.0.0.1:31415 is an SSH tunnel to gx10's FreeLLMAPI (see Prerequisites 1)
export AGY_LLM_GATEWAY_URL=http://127.0.0.1:31415/v1 AGY_LLM_GATEWAY_WIRE_PROTOCOL=openai \
       AGY_LLM_GATEWAY_API_KEY="$(cat /c/Users/zerou/diag/keys/freellm.key | tr -d '\r\n')"
"$LOCALAPPDATA/agy/bin/agy.exe" --dangerously-skip-permissions --model auto:free \
  --output-format stream-json --print 'Without asking me anything: title the native swarm "smoke test"; \
  call the swarm tool with action="add", name="w1", brief="…"; then action="status". Report the board state.'
```

The swarm tool's `add` takes `name` + `brief` (plus optional `model`, `tasks[]`, `n`). The coordinator is
always `coordinator`; `all` is the broadcast channel. The `open_board` value in an `add`/`status` result is
the board link to show the user.

## Pitfalls

- **32-model cap**: `AGY_LLM_GATEWAY_MODELS` and `models.list` silently keep only the first 32 ids
  (`1 custom gateway model(s) exceeded the maximum placeholder limit (32); skipped` in the log).
- **`--model` is validated against the list before any network call** (fails in ~0.4 s), so a rejection
  never means the gateway is down.
- **Pinned models can 429 while `auto` works**: a pinned id has no failover substitute. Prefer `auto:*`
  routes unless model identity matters.
- **Workers park after their turn** (`agy.exe -c` process stays alive) to stay resumable; kill the swarm
  when done or they accumulate. `kill` follows the parent chain, so parked workers of one swarm are
  terminated without touching another's.
- **Windows Job Object isolation does not work in every session**: assigning a process to a job can
  fail with `Access is denied` when the agent itself runs inside a job that forbids breakaway.
- Logs: harness log `C:\Users\zerou\.agy_swarm\<id>.log`; agy's own logs in
  `C:\Users\zerou\.gemini\antigravity-cli\log\`; swarm board sidecar log in
  `C:\Users\zerou\.gemini\antigravity\sidecar_data\swarm\swarm_board\logs\sidecar.log`.
- Desktop/IDE surfaces: the Swarm pane needs `"swarm": {"enabled": true}` in
  `C:\Users\zerou\.gemini\config\config.json` (already set).
