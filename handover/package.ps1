<#
  package.ps1 — Build the VAT handover bundle.

  Collects the pieces that are NOT in GitHub and cannot be regenerated:
    - the 6 git-ignored config files (+ cloudflared.exe for the tunnel path)
    - the whole Claude session folder (transcripts + memory)   <-- the irreplaceable artifact
    - the exact Python dependency lock + a version manifest + RESTORE.md

  Everything else (code, node_modules, .venv, the Neon DB, Blob files, Vercel env)
  is rebuilt or re-pulled on the new device — see RESTORE.md.

  Run it again right before you actually migrate, so the latest transcript is captured.

  Usage:
    powershell -ExecutionPolicy Bypass -File .\handover\package.ps1
    # optional best-effort Neon dump (needs pg_dump on PATH):
    powershell -ExecutionPolicy Bypass -File .\handover\package.ps1 -DumpDb
#>
param(
  [string]$Repo    = "C:\Users\AmeenAboSallow\Downloads\VAT",
  [string]$OutRoot = "C:\Users\AmeenAboSallow\Downloads\VAT-handover",
  [switch]$DumpDb
)
$ErrorActionPreference = "Stop"
$stamp   = Get-Date -Format "yyyyMMdd-HHmmss"
$work    = Join-Path $OutRoot "bundle-$stamp"
$claudeProjects = Join-Path $env:USERPROFILE ".claude\projects"
$sessionDir     = "C--Users-AmeenAboSallow-Downloads-VAT"

Write-Host "== VAT handover bundle ==  -> $work"
New-Item -ItemType Directory -Force -Path $work | Out-Null

# --- 1. git-ignored config files (preserve relative paths) ---------------------
$secretFiles = @(
  "apps\api\.env",
  "apps\api\.env.local",
  "apps\web\.env.local",
  "apps\web\.env.production",
  "apps\web\.env.production.example",
  "apps\api\.vercel\project.json",
  "apps\web\.vercel\project.json",
  "infra\cloudflared.exe"            # tunnel path only; skipped if absent
)
foreach ($rel in $secretFiles) {
  $src = Join-Path $Repo $rel
  if (Test-Path $src) {
    $dst = Join-Path (Join-Path $work "secrets") $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
    Copy-Item $src $dst -Force
    Write-Host "  + secrets\$rel"
  } else {
    Write-Host "  - (missing, skipped) $rel" -ForegroundColor Yellow
  }
}

# --- 2. exact Python dependency lock (from the live venv, if present) ----------
$venvPy = Join-Path $Repo "apps\api\.venv\Scripts\python.exe"
$lock   = Join-Path $work "requirements.lock.txt"
if (Test-Path $venvPy) {
  # Drop the self-referential editable line (egg=vat_api) — the app is installed
  # separately with `pip install -e . --no-deps`, not re-cloned from git.
  & $venvPy -m pip freeze | Where-Object { $_ -notmatch 'egg=vat_api' -and $_ -notmatch '^\s*-e ' } | Out-File -Encoding utf8 $lock
  Write-Host "  + requirements.lock.txt ($((Get-Content $lock).Count) pkgs)"
} elseif (Test-Path (Join-Path $Repo "apps\api\requirements.lock.txt")) {
  Copy-Item (Join-Path $Repo "apps\api\requirements.lock.txt") $lock
  Write-Host "  + requirements.lock.txt (from repo copy)"
}

# --- 3. the Claude session folder (the irreplaceable artifact) -----------------
$sessSrc = Join-Path $claudeProjects $sessionDir
if (Test-Path $sessSrc) {
  $sessDst = Join-Path (Join-Path $work "claude-session") $sessionDir
  New-Item -ItemType Directory -Force -Path $sessDst | Out-Null
  # /E recurse incl empty, /COPY:DAT (data only — NO ACLs, avoids stale Entra SID)
  robocopy $sessSrc $sessDst /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
  $mb = [math]::Round((Get-ChildItem $sessDst -Recurse -File | Measure-Object Length -Sum).Sum/1MB,1)
  Write-Host "  + claude-session\$sessionDir  ($mb MB)"
} else {
  Write-Host "  ! session folder not found at $sessSrc" -ForegroundColor Red
}

# --- 4. optional best-effort Neon dump ----------------------------------------
if ($DumpDb) {
  $pg = Get-Command pg_dump -ErrorAction SilentlyContinue
  $envLocal = Join-Path $Repo "apps\api\.env.local"
  if ($pg -and (Test-Path $envLocal)) {
    $line = Select-String -Path $envLocal -Pattern "^POSTGRES_URL_NON_POOLING=" | Select-Object -First 1
    if ($line) {
      $url = ($line.Line -replace "^POSTGRES_URL_NON_POOLING=","").Trim('"')
      try { & $pg.Source $url -Fc -f (Join-Path $work "neon-backup.dump"); Write-Host "  + neon-backup.dump" }
      catch { Write-Host "  - Neon dump failed: $_" -ForegroundColor Yellow }
    }
  } else { Write-Host "  - pg_dump not found; skipping DB dump (DB persists in Neon cloud)" -ForegroundColor Yellow }
}

# --- 5. manifest + RESTORE.md --------------------------------------------------
Push-Location $Repo
$commit = (git rev-parse HEAD 2>$null); $branch = (git rev-parse --abbrev-ref HEAD 2>$null)
Pop-Location
@"
VAT Platform handover bundle
Built:        $(Get-Date -Format u)
Repo:         https://github.com/Ameen2060/VAT.git
Commit:       $commit  (branch $branch)
Target path:  C:\Users\AmeenAboSallow\Downloads\VAT   (MUST be literal — see RESTORE.md 1b)

Pinned versions: Python 3.12.10 | Node 20.18.1 (npm 10.8.2) | Vercel CLI 58.7.1 | Next 14.2.35

Contents:
  secrets\...                     6 git-ignored config files (+ cloudflared.exe)
  claude-session\$sessionDir\     conversation transcripts + memory (resume THIS session)
  requirements.lock.txt           exact Python deps from the live venv
  RESTORE.md                      full step-by-step restore guide

NOT included (rebuilt / cloud-persistent): source (git clone), node_modules (npm ci),
.venv (recreate), Neon DB, Vercel Blob files, Vercel dashboard env vars (vercel env pull).

SECURITY: contains live credentials + transcripts that may hold secrets.
Transfer ONLY inside an encrypted container. Compress-Archive is NOT encrypted.
Rotate the Neon password + SECRET_KEY after migration unless the channel was encrypted.
"@ | Out-File -Encoding utf8 (Join-Path $work "MANIFEST.txt")
Copy-Item (Join-Path $Repo "handover\RESTORE.md") (Join-Path $work "RESTORE.md") -Force
Write-Host "  + MANIFEST.txt + RESTORE.md"

# --- 6. zip it -----------------------------------------------------------------
$zip = Join-Path $OutRoot "vat-handover-$stamp.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $work "*") -DestinationPath $zip
$zmb = [math]::Round((Get-Item $zip).Length/1MB,1)
Write-Host ""
Write-Host "DONE. Bundle folder: $work"
Write-Host "DONE. Zip:           $zip  ($zmb MB)"
Write-Host "NEXT: encrypt the zip before transfer (Compress-Archive has no password)." -ForegroundColor Cyan
