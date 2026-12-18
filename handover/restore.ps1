<#
  restore.ps1 — Rebuild the VAT project on a NEW Windows device from the handover bundle.

  Run this FROM the unzipped bundle folder (the one containing secrets\, claude-session\,
  RESTORE.md). It does the deterministic steps and PAUSES at the interactive ones
  (git / vercel / claude login). Read RESTORE.md first — especially §1 (Entra path +
  production backend) which this script cannot decide for you.

  Usage (from the bundle folder):
    powershell -ExecutionPolicy Bypass -File .\restore.ps1
    # skip rebuilding deps:   -NoBuild
    # skip copying the session: -NoSession
#>
param(
  [string]$Repo    = "C:\Users\AmeenAboSallow\Downloads\VAT",
  [string]$Bundle  = $PSScriptRoot,
  [switch]$NoBuild,
  [switch]$NoSession
)
$ErrorActionPreference = "Stop"
$node = "$env:LOCALAPPDATA\nodejs-portable\node-v20.18.1-win-x64"
function Pause-Step($msg){ Write-Host "`n>>> MANUAL STEP: $msg" -ForegroundColor Cyan; Read-Host "    press Enter when done" }

Write-Host "== VAT restore ==  repo target: $Repo"

# 0. preconditions -------------------------------------------------------------
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "git not found — install Git for Windows first." }
if (-not (Test-Path "$Repo\.git")) {
  Write-Host "Repo not present. Clone it to the LITERAL path (see RESTORE.md 1b)."
  Pause-Step "git clone https://github.com/Ameen2060/VAT.git `"$Repo`"  (create C:\Users\AmeenAboSallow if needed — may need admin)"
}
if (-not (Test-Path "$Repo\.git")) { throw "Still no repo at $Repo. Cannot continue." }

# 1. git identity (global config is empty on the source) -----------------------
if (-not (git config --global user.email)) {
  git config --global user.name  "Ameen AboSallow"
  git config --global user.email "a.salouaa@mag.global"
  Write-Host "  set git identity"
}

# 2. drop the git-ignored config files back into the clone ----------------------
$secrets = Join-Path $Bundle "secrets"
if (Test-Path $secrets) {
  robocopy $secrets $Repo /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
  Write-Host "  restored secrets\ -> repo (6 config files + cloudflared.exe if present)"
} else { Write-Host "  ! no secrets\ in bundle" -ForegroundColor Yellow }

if (-not $NoBuild) {
  # 3. API venv (recreate — never copy) ---------------------------------------
  if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "python not found — install Python 3.12.x (per-user, Add to PATH)." }
  Push-Location "$Repo\apps\api"
  if (-not (Test-Path ".venv")) { python -m venv .venv }
  .\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
  $lock = Join-Path $Bundle "requirements.lock.txt"
  if (Test-Path $lock) {
    .\.venv\Scripts\python.exe -m pip install -r $lock
    .\.venv\Scripts\python.exe -m pip install -e . --no-deps   # register the app package (no re-clone)
    Write-Host "  API deps installed from requirements.lock.txt (exact versions)"
  } else {
    .\.venv\Scripts\python.exe -m pip install -e ".[all,dev]"
    Write-Host "  API deps installed from pyproject [all,dev]"
  }
  Pop-Location

  # 4. web deps (portable node not on PATH) -----------------------------------
  if (-not (Test-Path "$node\npm.cmd")) { throw "portable Node not at $node — see RESTORE.md §2." }
  Push-Location "$Repo\apps\web"
  & "$node\npm.cmd" ci
  Pop-Location
  Write-Host "  web deps installed (npm ci)"
}

# 5. Claude session -----------------------------------------------------------
if (-not $NoSession) {
  $sessSrc = Join-Path $Bundle "claude-session\C--Users-AmeenAboSallow-Downloads-VAT"
  if (Test-Path $sessSrc) {
    $dst = Join-Path $env:USERPROFILE ".claude\projects\C--Users-AmeenAboSallow-Downloads-VAT"
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    robocopy $sessSrc $dst /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
    Write-Host "  restored Claude session -> $dst"
  } else { Write-Host "  ! no claude-session\ in bundle" -ForegroundColor Yellow }
}

# 6. interactive logins + cloud refresh ---------------------------------------
Write-Host "`n--- Manual steps left (interactive) ---" -ForegroundColor Cyan
Pause-Step "git auth: run 'gh auth login'  OR  'git config --global credential.helper manager' (needed before first push)"
Pause-Step "vercel: '& `"$node\npm.cmd`" i -g vercel@58.7.1' then 'vercel login' and 'vercel switch ameen-ai'"
Pause-Step "refresh cloud env: in apps\api and apps\web run 'vercel env pull .env.local' (regenerates the OIDC token)"
Pause-Step "claude: install Claude Code, 'claude login', then  cd `"$Repo`"  and  'claude --resume 212a87bc-d58c-42e2-a147-655823f24869'"

Write-Host "`nVerify:" -ForegroundColor Green
Write-Host "  cd `"$Repo\apps\api`" ; .\.venv\Scripts\python.exe -m pytest -q"
Write-Host "  See RESTORE.md §1a: re-point production BACKEND_ORIGIN to https://vat-ameen-api.vercel.app"
Write-Host "  See RESTORE.md §7: rotate Neon password + SECRET_KEY if the transfer channel was not encrypted."
