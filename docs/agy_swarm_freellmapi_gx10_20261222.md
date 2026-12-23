# agy swarm skill vs the gx10 FreeLLMAPI - check result and fix

Date: 2026-12-22 22:20-22:30 EST (2026-12-23 03:20-03:30Z)
Seat: desktop-081g9oh/omp
Related note: notes/omp-openmausbot-models-status-20261222 (OpenMausBot / OMP model list status)

## Question

Does the agy-swarm skill (C:\Users\zerou\.agents\skills\agy-swarm\SKILL.md, harness
C:\Users\zerou\.local\bin\agy_swarm.py) still work now that FreeLLMAPI runs only on
gx10 (192.168.2.52:31415) and no longer on Windows?

## Short answer

Initially NO, then YES after fix.

## What was broken (measured 22:20-22:26 EST)

- agy's user env and agy_swarm.py hardcode AGY_LLM_GATEWAY_URL=http://127.0.0.1:31415/v1.
- Windows has no FreeLLMAPI and no listener on 127.0.0.1:31415 any more (FreeLLMAPI
  is Docker container freellmapi-freellmapi-1 on gx10, 0.0.0.0:31415->3001).
- agy 1.6.2 (auto-updated from 1.6.1 during the checks) refuses a plain-http
  non-loopback gateway URL. With AGY_LLM_GATEWAY_URL=http://192.168.2.52:31415/v1
  the language server log says:
    "[Admin Control] Lower-tier settings failed validation (gateway URL
     "http://192.168.2.52:31415/v1" uses plain http to a non-loopback host; use https
     (http is only allowed for localhost, 127.0.0.0/8, or ::1)); falling back to
     higher-tier MDM settings"
  and `agy --print` fails with:
    "Eligibility check failed: error getting token source: You are not logged into Antigravity."
- With AGY_LLM_GATEWAY_URL=http://127.0.0.1:31415/v1 and no listener, agy retried
  "dial tcp 127.0.0.1:31415: connectex: No connection could be made because the
  target machine actively refused it." and then errored "interrupted".
- Earlier confusion: an OMP bash session had its own shell variable
  AGY_LLM_GATEWAY_URL=http://192.168.2.52:31415/v1 injected, which made one test look
  like agy was using the LAN URL. The persisted Windows user env value is
  http://127.0.0.1:31415/v1 (verified with
  [Environment]::GetEnvironmentVariable('AGY_LLM_GATEWAY_URL','User')).

## The fix (applied 22:26-22:27 EST)

- Created C:\Users\zerou\.config\freellmapi-gx10-tunnel\tunnel.ps1: a guard loop
  (every 15 s) that keeps an SSH tunnel
    127.0.0.1:31415 -> eaguiar2015@192.168.2.52:127.0.0.1:31415
  alive with `ssh -N -o BatchMode=yes -o ServerAliveInterval=20
  -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes
  -L 127.0.0.1:31415:127.0.0.1:31415 eaguiar2015@192.168.2.52`.
  Log: C:\Users\zerou\.config\freellmapi-gx10-tunnel\tunnel.log.
- Created Startup autostart
  C:\Users\zerou\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\freellmapi-gx10-tunnel.vbs
  (runs tunnel.ps1 hidden via wscript).
- So Windows keeps using http://127.0.0.1:31415/v1 (loopback, accepted by agy's plain-http
  rule), and the traffic lands on gx10's FreeLLMAPI.
- Added comments to agy_swarm.py and updated the agy-swarm SKILL.md Prerequisites section
  to explain the tunnel.

## Verification (all run after the fix, 22:27-22:29 EST)

- netstat shows 127.0.0.1:31415 LISTENING, owned by the ssh tunnel child (pid 130444),
  parent powershell pid 32352 running freellmapi-gx10-tunnel\tunnel.ps1. No
  FreeLLMAPI.exe on Windows.
- GET http://127.0.0.1:31415/livez ->
  {"status":"ok","version":"0.4.1","uptime_s":6691,"stored_keys_decryptable":true}
  (this is the gx10 container's uptime).
- GET http://127.0.0.1:31415/v1/models with the unified key -> 200, 4665 ids.
- `agy.exe models` -> lists 23 configured models including auto:free, auto:reliable,
  auto:giant context, auto:fast capable.
- `agy.exe --dangerously-skip-permissions --model auto:free --output-format stream-json
  --print "Reply with exactly: OK"` -> status SUCCESS, response "OK", 2.6 s.
- End-to-end through the harness:
  `python C:/Users/zerou/.local/bin/agy_swarm.py launch "Write OK to swarm_ok_check.txt" --model auto:free --name freellmapi-check`
  -> swarm 20261222-222826-freellmapi-check, pid=135852, status SUCCESS in 23 s; the coordinator
  titled the swarm, spawned worker file-writer, the worker wrote the file containing "OK",
  and the coordinator killed the worker. File verified (2 bytes, "OK"). Swarm then killed with
  `agy_swarm.py kill 20261222-222826-freellmapi-check` -> "nothing left running".
  The temp dir C:/Users/zerou/tmp/swarm_ok_check was removed afterwards.

## Also re-verified in this pass (22:29 EST)

- Windows local OpenMausBot 0.1.215 (127.0.0.1:8799):
  openaiCompat = {'configured': True, 'last4': 'c822', 'url': 'http://192.168.2.52:31415/v1'}
  omp engine: state available, 15 models, modelsUnconfirmed=true (cached catalog; the
  local server's live discovery still does not confirm).
- gx10 OpenMausBot 0.1.206 (via tunnel 127.0.0.1:64072):
  openaiCompat = {'configured': True, 'last4': 'c822', 'url': 'http://127.0.0.1:31415/v1'}
  omp engine: state available, 15 models, unconfirmed absent.
- gx10 FreeLLMAPI: Docker freellmapi-freellmapi-1 Up healthy, 0.0.0.0:31415->3001/tcp,
  /livez version 0.4.1.

## Remaining caveat

- The agy gateway URL on Windows is still 127.0.0.1:31415 (loopback), not the gx10 IP
  directly, because agy rejects plain http to a non-loopback host. The tunnel is the
  mechanism that reaches gx10. If the tunnel keeper dies, agy gets connection refused
  on 127.0.0.1:31415; the Startup VBS restarts the keeper at login and the keeper loop
  re-establishes the ssh tunnel every 15 s.
- The Windows local OpenMausBot's OMP catalog is still marked modelsUnconfirmed=true
  (15 models shown from cache); the gx10 server is confirmed.
