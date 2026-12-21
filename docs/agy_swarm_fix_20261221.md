# agy (Antigravity CLI) on Windows: working models + headless native swarm

Date: 2026-12-21 · Host: desktop-081g9oh · agy 1.6.1 · Model gateway: FreeLLMAPI router `http://127.0.0.1:31415/v1`

## Problem

`agy` on Windows failed with `Authentication Error, No api key passed in.` and the model list didn't work.
On the Linux peer (gx10) agy works, so the binary is fine and the difference is configuration.

## Root causes (measured, not inferred)

1. **Wrong gateway.** The persisted user env pointed agy at `http://127.0.0.1:4100/v1` (an ssh tunnel to
   LiteLLM on gx10:4000) with `AGY_LLM_GATEWAY_MODELS` listing `ULTRA_*` ids. That LiteLLM returns 401
   for `<litellm-placeholder-key>` ("no database configured"), so every request failed.
2. **Model list in a file agy doesn't read.** Candidates:
   `~/.gemini/antigravity/admin_settings.json`, `%LOCALAPPDATA%\antigravity\admin_settings.json`,
   `%APPDATA%\Antigravity\admin_settings.json`, `C:\ProgramData\Antigravity\admin_settings.json`.
   A probe marker inserted into each showed only **`C:\ProgramData\Antigravity\admin_settings.json`**
   appears in `agy models` output. The binary embeds the literal
   `C:\ProgramData` + `Antigravity\admin_settings.json` path.
3. **`custom_models.json` is not read by the CLI.** Only `free-antigravity-cli` consumes it.
4. **32-entry cap.** Both `models.list` and `AGY_LLM_GATEWAY_MODELS` silently keep the first 32 ids
   (`1 custom gateway model(s) exceeded the maximum placeholder limit (32); skipped` in the log).

## The working configuration

- `C:\ProgramData\Antigravity\admin_settings.json` → `models.list[]` holds 23 ids, every one verified with
  an HTTP 200 completion through the router (G4F kept although its provider was cooling down):

| Group | Ids |
|---|---|
| FreeLLMAPI auto routes | `auto`, `auto:reliable`, `auto:fast capable`, `auto:giant context`, `auto:free`, `auto:large`, `auto:trust`, `auto:uncensored`, `autocodingfree`, `autoreasoningfree` |
| Direct | `qwen3.8-27b`, `gemma-4-31b-it` |
| OpenRouter free only | `liquid/lfm-3-1.7b:free`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3.5-super-vl:free`, `recursive/flint-v1.1:free`, `z-ai/glm-5.3:free`, `~recursive/flint-latest:free` |
| apinex free only | `free/deepseek-v4.1-flash`, `free/glm-5.3` |
| nous | `hermes-4-14b` |
| G4F | `G4FSpace:srv_mrdypihj16e8b1776409:auto` |

- User env vars (`setx`): `AGY_LLM_GATEWAY_URL=http://127.0.0.1:31415/v1`,
  `AGY_LLM_GATEWAY_WIRE_PROTOCOL=openai`, `AGY_LLM_GATEWAY_API_KEY=<freellm unified key from freellm.key>`,
  `AGY_LLM_DEFAULT_MODEL=auto:free`, `AGY_LLM_GATEWAY_MODELS=<same 23 ids>`.
- `~/.gemini/antigravity-cli/settings.json` → `"model": "auto:free"`.
- Proof: `agy --print "Reply with exactly: OK"` → `OK`.

## Headless native swarm

The Swarm plugin is embedded in the Language Server (gated on `enable-native-swarm`, on by default).
In print mode the coordinator has `swarm`, `read_board`, `post_message`, `swarm_wait` tools:

```bash
agy --dangerously-skip-permissions --model auto:free --output-format stream-json --print \
  'Without asking me anything: title the native swarm "X"; swarm add name=w1 brief="..."; swarm add name=w2 brief="..."; swarm status.'
```

- `stream-json` emits NDJSON (`init`, `step_update` with tool calls/args/output, `result`) → live monitoring.
- Verified: coordinator titled the swarm, two workers ran in parallel, each wrote its own file, status
  reported the board. The board/sidecar is **per conversation** (own `board.jsonl`, `members.json`, port).
- `swarm add` takes `name` + `brief` (public, the worker's entire context); optional `model`, `tasks[]`, `n`.

## Concurrent swarms and termination

- N swarms = N independent `agy.exe` processes; they don't share board state.
- **Per-swarm attribution:** every process whose parent chain leads to the coordinator PID. Windows keeps
  the parent PID of reparented processes, so parked workers (`agy.exe -c`) remain attributable.
- Windows **Job Objects** would be cleaner but failed in this session: `AssignProcessToJobObject` →
  `Access is denied` (the agent runs inside a job that forbids breakaway).
- Verified isolation: launched K and L, killed K mid-run → L kept running and wrote its file.
- Parked workers outlive the coordinator; always `kill` the swarm when done.

## Harness (skill `agy-swarm`)

`C:\Users\zerou\.local\bin\agy_swarm.py`, state in `C:\Users\zerou\.agy_swarm\`:

```bash
python agy_swarm.py launch "<task>" --model auto:free --name X
python agy_swarm.py status [<id>] --lines 20
python agy_swarm.py board <id>
python agy_swarm.py kill <id|all>
python agy_swarm.py list
```

## Backups

- `C:\ProgramData\Antigravity\admin_settings.json.bak-<ts>` (pre-change)
- `~/.gemini/antigravity-cli/settings.json.bak-<ts>`
- `~/.gemini/antigravity/custom_models.json.bak-<ts>` (unchanged content)

## Pitfalls

- `--model` is validated against the list before any network call (~0.4 s) → "not recognized" never means the gateway is down.
- Pinned model ids 429 while `auto` substitutes; prefer `auto:*` unless model identity matters.
- `auto:reliable`/`auto` served a model that stalled or emitted malformed tool-call markup; `auto:free` was reliable.
- The 32-id cap truncates silently.
