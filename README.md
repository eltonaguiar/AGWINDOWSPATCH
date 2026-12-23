# AGWINDOWSPATCH

Backup of the Windows-side Antigravity (`agy`) patches and swarm tooling.

| Path | What it is |
|---|---|
| `swarm/script/agy_swarm.py` | Launch / monitor / terminate headless `agy` native swarms. Per-swarm process attribution via the coordinator's parent chain; `launch`, `status`, `board`, `kill`, `list`. |
| `swarm/skill/SKILL.md` | The `agy-swarm` skill: prerequisites (gateway env, model list, tool-capable model), usage, pitfalls. |
| `skills/antigravity-models/` | The `antigravity-models` skill: add/modify agy + Antigravity model config (`custom_models.json` schema, free-antigravity-cli setup). |
| `skills/antigravity-swarm-linux-fixer/` | The `antigravity-swarm-linux-fixer` skill: repair the agy swarm on Linux (`members.json`, board, `swarm_guard.py`). |
| `docs/agy_swarm_fix_20261221.md` | Full write-up: why agy's model list didn't work on Windows, the working configuration, and the verified headless swarm results. |
| `docs/agy_swarm_freellmapi_gx10_20261222.md` | 2026-12-22 update: FreeLLMAPI moved to gx10 (`192.168.2.52:31415`), agy rejects plain-http non-loopback gateways, loopback SSH tunnel fix and verification. |
| `swarm/tunnel/freellmapi-gx10-tunnel.ps1` + `.vbs` | Loopback SSH tunnel keeper `127.0.0.1:31415 -> gx10:31415` (Startup VBS). Active tunnel for agy on Windows. |
| `swarm/tunnel/agy-litellm-tunnel.ps1` + `.vbs` | Older LiteLLM tunnel keeper (`127.0.0.1:4100 -> gx10:4000`), kept for reference; the LiteLLM gateway returned 401 for agy's placeholder key. |

No credentials are stored here. The script reads the FreeLLMAPI unified key from
`%USERPROFILE%\diag\keys\freellm.key` at runtime and never prints it; the documentation
mentions only config variable names and placeholder values.

## Quick use

```bash
python swarm/script/agy_swarm.py launch "<task>" --model auto:free --name X
python swarm/script/agy_swarm.py status <id>
python swarm/script/agy_swarm.py kill <id>
```

Requirements: Windows, `agy.exe` on the machine, and the FreeLLMAPI router
(`http://127.0.0.1:31415/v1`, reached through the gx10 SSH tunnel) running for model access.
