$ErrorActionPreference = 'SilentlyContinue'
# Keeps 127.0.0.1:31415 -> gx10 (192.168.2.52) 127.0.0.1:31415 alive.
# FreeLLMAPI moved from the Windows desktop app to the gx10 Docker container on 2026-12-22/23.
# agy (Antigravity CLI) only accepts a plain-http gateway URL on a loopback host,
# so Windows clients keep using http://127.0.0.1:31415/v1 through this tunnel.
$ssh = "C:\Windows\System32\OpenSSH\ssh.exe"
$log = "$env:USERPROFILE\.config\freellmapi-gx10-tunnel\tunnel.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
while ($true) {
  $listening = Get-NetTCPConnection -LocalPort 31415 -State Listen -ErrorAction SilentlyContinue
  if (-not $listening) {
    Add-Content -Path $log -Value "$(Get-Date -Format o) starting tunnel 127.0.0.1:31415 -> eaguiar2015@192.168.2.52:31415"
    Start-Process -FilePath $ssh -ArgumentList @('-N','-o','BatchMode=yes','-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3','-o','ExitOnForwardFailure=yes','-L','127.0.0.1:31415:127.0.0.1:31415','eaguiar2015@192.168.2.52') -WindowStyle Hidden
  }
  Start-Sleep -Seconds 15
}
