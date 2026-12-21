# AGWINDOWSPATCH

Backup of the Windows-side Antigravity (`agy`) patches and swarm tooling.

| Path | What it is |
|---|---|
| `swarm/script/agy_swarm.py` | Launch / monitor / terminate headless `agy` native swarms. Per-swarm process attribution via the coordinator's parent chain; `launch`, `status`, `board`, `kill`, `list`. |
| `swarm/skill/SKILL.md` | The `agy-swarm` skill: prerequisites (gateway env, model list, tool-capable model), usage, pitfalls. |
| `docs/agy_swarm_fix_20261221.md` | Full write-up: why agy's model list didn't work on Windows, the working configuration, and the verified headless swarm results. |

No credentials are stored here. The script reads the FreeLLMAPI unified key from
`%USERPROFILE%\diag\keys\freellm.key` at runtime and never prints it; the documentation
mentions only config variable names and placeholder values.

## Quick use

```bash
python swarm/script/agy_swarm.py launch "<task>" --model auto:free --name X
python swarm/script/agy_swarm.py status <id>
python swarm/script/agy_swarm.py kill <id>
```

Requirements: Windows, `agy.exe` on the machine, the FreeLLMAPI router
(`http://127.0.0.1:31415/v1`) running for model access.
