$ErrorActionPreference = 'SilentlyContinue'
$ssh = "C:\Windows\System32\OpenSSH\ssh.exe"
$log = "$env:USERPROFILE\.config\agy-litellm\tunnel.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
while ($true) {
  $listening = Get-NetTCPConnection -LocalPort 4100 -State Listen -ErrorAction SilentlyContinue
  if (-not $listening) {
    Add-Content -Path $log -Value "$(Get-Date -Format o) starting tunnel 4100 -> eltonsGX10:4000"
    Start-Process -FilePath $ssh -ArgumentList @('-N','-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3','-o','ExitOnForwardFailure=yes','-L','4100:127.0.0.1:4000','eltonsGX10') -WindowStyle Hidden
  }
  Start-Sleep -Seconds 20
}
