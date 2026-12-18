# VAT Platform — Handover & Restore Guide

How to rebuild this project **and resume this Claude Code session** on a new Windows device.

Generated for repo `Ameen2060/VAT` at `C:\Users\AmeenAboSallow\Downloads\VAT`.

---

## 0. The one thing to understand first

Almost everything here is **reproducible** or **cloud-persistent** — you do *not* copy it, you rebuild or re-pull it:

| Layer | Where it lives | On the new device |
|---|---|---|
| Source code (168 files) | GitHub `Ameen2060/VAT` | `git clone` |
| Python deps | `pyproject.toml` + `requirements.lock.txt` | `pip install` (recreate `.venv`, never copy it) |
| Node deps | `package-lock.json` | `npm ci` (never copy `node_modules`) |
| Database (Neon Postgres) | Neon cloud | **persists** — just use the connection string |
| Uploaded files/reports | Vercel Blob / Postgres | **persists in cloud** — just the token |
| Production env vars, secrets | Vercel dashboard (both projects) | `vercel env pull` after login |
| Live deployments | Vercel cloud | **persist** — see the backend caveat in §1 |

**The ONLY irreplaceable, non-cloud artifact is the Claude session folder** (`~/.claude/projects/C--Users-AmeenAboSallow-Downloads-VAT`): conversation transcripts + your 8 memory files. Nothing in GitHub or Vercel contains it. The handover bundle exists mainly to carry **that** plus the six git-ignored config files.

---

## 1. ⚠️ Two decisions to make BEFORE you migrate

### 1a. Production backend is currently tied to THIS machine (must fix)

`apps/web/.env.production` has `BACKEND_ORIGIN=https://…trycloudflare.com` and `NEXT_PUBLIC_API_BASE=` (empty). `start-live.ps1` runs a **local uvicorn + a cloudflared quick-tunnel on this computer** and points the live site `vat-ameen.vercel.app` at that tunnel. **If you power off the old device, the live backend goes dark.**

A fully-working serverless API already exists and was verified this session: **`https://vat-ameen-api.vercel.app`**.

**Recommended (removes the single-machine dependency):**
1. In Vercel → project **vat-ameen** → Settings → Environment Variables, set `BACKEND_ORIGIN=https://vat-ameen-api.vercel.app` (and clear the trycloudflare value; also update `apps/web/.env.production` in the repo).
2. Confirm **vat-ameen-api** has `DATABASE_URL`, `ANTHROPIC_API_KEY`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `BLOB_READ_WRITE_TOKEN` set in its Vercel env.
3. Redeploy both projects. The site no longer needs any local machine.

**Fallback (keep the tunnel):** after restore, run `start-live.ps1` on the new device — but that needs the portable Node, `vercel@58.7.1`, `cloudflared.exe`, and `vercel login` all in place first (see §4).

### 1b. This is an Entra / Azure-AD corporate laptop — the profile path will differ

The source device is Entra-joined (`AzureAD\AmeenAboSallow`, UPN `a.salouaa@mag.global`). On a new Entra-joined laptop, Windows derives `C:\Users\<name>` from the identity — it will most likely be **`C:\Users\a.salouaa`, not `AmeenAboSallow`**. You cannot "just create the same user."

**Session resume does NOT require the OS account to match** — it requires only two literal strings to match what is baked into the transcripts:
- the repo path `C:\Users\AmeenAboSallow\Downloads\VAT` (stored as `cwd` in every transcript line), and
- the encoded folder name `C--Users-AmeenAboSallow-Downloads-VAT`.

So you must **force the repo to the literal path** `C:\Users\AmeenAboSallow\Downloads\VAT` regardless of the login name, and place the session folder under the **real** profile's `.claude`. See §6.

> **Go/no-go gate:** can you create `C:\Users\AmeenAboSallow\` as a plain folder on the new device? On a locked-down managed laptop this may need local admin — ask MAG IT to pre-create it with your write access. If the literal path is truly impossible, resume requires the fragile fallback in §6.

> **OneDrive:** this tenant uses OneDrive Known-Folder-Move. Keep the repo OUT of OneDrive sync scope (the current `Downloads\VAT` is plain, not synced). Never let `node_modules`/`.venv` land in a synced folder — it causes file-lock build failures.

---

## 2. Install prerequisites (versions pinned)

| Tool | Version | Install |
|---|---|---|
| Git for Windows | any recent | https://git-scm.com/download/win |
| Python | **3.12.x** (source is 3.12.10) | python.org, **per-user**, tick "Add to PATH". NOT the Store build. Do **not** grab "latest" (3.13+ breaks the OCR wheels). |
| Node.js | **v20.18.1 portable** | Extract https://nodejs.org/dist/v20.18.1/node-v20.18.1-win-x64.zip to exactly `%LOCALAPPDATA%\nodejs-portable\node-v20.18.1-win-x64` |
| Vercel CLI | **58.7.1** | with the portable npm: `& "$env:LOCALAPPDATA\nodejs-portable\node-v20.18.1-win-x64\npm.cmd" i -g vercel@58.7.1` |
| Claude Code | latest | reinstall + `claude login` |
| GitHub CLI (`gh`) | latest (optional) | for git auth |

---

## 3. Restore the code + secrets

```
# 3.1 Force the repo to the LITERAL path (create C:\Users\AmeenAboSallow if needed — may need admin)
git clone https://github.com/Ameen2060/VAT.git C:\Users\AmeenAboSallow\Downloads\VAT

# 3.2 Set git identity (global config is EMPTY on the source machine)
git config --global user.name  "Ameen AboSallow"
git config --global user.email "a.salouaa@mag.global"

# 3.3 Authenticate git push BEFORE you need it (no credential helper is configured):
#     gh auth login            (registers gh as the helper)  — OR —
git config --global credential.helper manager
```

Then copy the **six git-ignored files** from the bundle's `secrets\` tree over the clone, preserving relative paths:
```
apps\api\.env
apps\api\.env.local
apps\web\.env.local
apps\web\.env.production
apps\web\.env.production.example   (also git-ignored — not restored by clone)
apps\api\.vercel\project.json
apps\web\.vercel\project.json
```
`restore.ps1` does this for you. Alternatively re-pull the Vercel-stored ones with `vercel env pull` (see §5).

---

## 4. Rebuild the apps

```
# 4.1 API — recreate the venv (NEVER copy .venv; its paths are absolute)
cd C:\Users\AmeenAboSallow\Downloads\VAT\apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip

# Reproduce the EXACT running versions, then register the app package itself:
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
# (or, to re-resolve latest within ranges + get OCR/report/test extras in one go:)
# .\.venv\Scripts\python.exe -m pip install -e ".[all,dev]"
```
> Do **not** use `pip install -e .` alone or `-r requirements.txt` for local work — both omit `pytest`, and `requirements.txt` (the slim Vercel set) also omits `uvicorn`.

```
# 4.2 Web — portable Node is NOT on PATH, so call npm by full path (or prepend it)
$env:PATH = "$env:LOCALAPPDATA\nodejs-portable\node-v20.18.1-win-x64;$env:PATH"
cd C:\Users\AmeenAboSallow\Downloads\VAT\apps\web
npm ci
```

---

## 5. Re-auth the cloud (no data migration needed)

```
vercel login                     # sign in as the owner of team ameen-ai
vercel switch ameen-ai
cd ..\api ; vercel env pull .env.local     # refreshes Neon strings + a fresh OIDC token
cd ..\web ; vercel env pull .env.local
```
- **Neon**: the connection string *is* the credential — no separate login. If the Neon project has an IP allow-list, add the new device's IP.
- `VERCEL_OIDC_TOKEN` in the carried `.env.local` is short-lived and will be expired — `vercel env pull` regenerates it. (The bundle strips it.)

> **Important — which file the API reads:** `app/core/config.py` loads **`.env` only** (not `.env.local`). To run the backend locally against live config, put the keys you need in `apps\api\.env`, not `.env.local`:
> `DATABASE_URL` (use the **UNPOOLED** Neon URL `POSTGRES_URL_NON_POOLING` for local runs, or set `VERCEL=1`, to avoid pgbouncer "prepared statement already exists" errors), `SECRET_KEY` (must match prod or all JWTs invalidate), `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ANTHROPIC_API_KEY`, and `BLOB_READ_WRITE_TOKEN` if you want Blob locally. Unset keys fall back to **insecure defaults** (`SECRET_KEY='change-me'`, `ADMIN_PASSWORD='ChangeMe!123'`).

---

## 6. Resume THIS Claude session

1. Make sure the repo sits at the **literal** `C:\Users\AmeenAboSallow\Downloads\VAT` (§1b).
2. Copy the bundle's `claude-session\C--Users-AmeenAboSallow-Downloads-VAT\` folder into the **real** profile's projects dir, i.e. `%USERPROFILE%\.claude\projects\` (e.g. `C:\Users\a.salouaa\.claude\projects\`). Keep the folder name byte-for-byte identical. Copy it **recursively** (all `*.jsonl` + every `<uuid>\` subfolder + `memory\`).
3. Install Claude Code and `claude login`. Do **not** copy `.credentials.json` or the signed org policy files — they re-sync on sign-in.
4. Resume:
```
cd C:\Users\AmeenAboSallow\Downloads\VAT
claude --resume 212a87bc-d58c-42e2-a147-655823f24869   # this conversation
# or:  claude --resume   (pick from list)   /   claude --continue   (most recent)
```
Verify the history loads and `memory\MEMORY.md` is present.

> **Fallback if you cannot use the literal path:** rename the session subfolder to the new encoded path AND rewrite every `cwd`/path string inside all `*.jsonl` files to the new path. Fragile on the 35 MB active transcript — avoid if at all possible.

> Optional nicety: copy `%USERPROFILE%\.claude.json` (preserves project trust, tool allowlist, MCP servers) — but it is keyed by the absolute project path, so it only helps if the repo is at the literal path. It is secret-bearing; move it only inside the encrypted bundle.

---

## 7. Secret hygiene & rotation (do not skip)

- The bundle contains **live Neon credentials** and the **`.claude` transcripts likely contain secret values** echoed during development (connection strings, `SECRET_KEY`, admin password). Treat the whole bundle as secret-at-rest.
- Transfer it **only inside an encrypted container** (password-manager attachment, age, or 7-Zip AES). PowerShell `Compress-Archive` has **no** encryption — encrypt separately.
- When copying files, do **not** preserve NTFS ACLs (`robocopy` without `/COPYALL`) — the old Entra SID won't resolve.
- **After migrating, rotate** unless the channel was verifiably end-to-end encrypted: the Neon role password and `SECRET_KEY` (then update both in Vercel). Rotating `SECRET_KEY` invalidates existing JWTs — admin re-login required.

---

## 8. Verify

```
cd apps\api ; .\.venv\Scripts\python.exe -m pytest -q        # ~112 tests green
cd ..\web   ; npm run build                                   # Next build passes
# live checks:
#   https://vat-ameen-api.vercel.app/health          -> {"status":"ok"}
#   https://vat-ameen.vercel.app                      -> app loads
claude --resume 212a87bc-d58c-42e2-a147-655823f24869          # session + memory present
```

---

## 9. Appendix — version manifest & file inventory

**Pinned versions:** Python 3.12.10 · Node 20.18.1 (npm 10.8.2) · Vercel CLI 58.7.1 · Next 14.2.35 · React 18. Commit at packaging time is recorded in `MANIFEST.txt`.

**Hand-carried (git-ignored, not in GitHub):**
`apps/api/.env`, `apps/api/.env.local`, `apps/web/.env.local`, `apps/web/.env.production`, `apps/web/.env.production.example`, `apps/api/.vercel/project.json`, `apps/web/.vercel/project.json`, `infra/cloudflared.exe` (tunnel path only), and the whole `~/.claude/projects/C--Users-AmeenAboSallow-Downloads-VAT` folder.

**Env key inventory (names only):**
- `apps/api/.env`: `ANTHROPIC_API_KEY`, `AI_PROVIDER`, `AI_MODEL`, `DATABASE_URL`
- `apps/api/.env.local`: `DATABASE_URL(_UNPOOLED)`, `PG*`, `POSTGRES_URL*`, `NEON_PROJECT_ID`, `VERCEL_OIDC_TOKEN`, …
- `apps/web/.env.local`: `NEXT_PUBLIC_API_BASE`, `VERCEL_OIDC_TOKEN`
- `apps/web/.env.production`: `NEXT_PUBLIC_API_BASE`, `BACKEND_ORIGIN`
- Vercel dashboard (both projects, the real source of truth): `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `API_CORS_ORIGINS`, `BLOB_READ_WRITE_TOKEN`, plus the above.

**Optional data insurance (not required — both persist in cloud):**
- Neon dump: `pg_dump "<POSTGRES_URL_NON_POOLING>" -Fc -f neon-backup.dump`
- Vercel Blob: list/export via the Blob REST API or `vercel blob`.
