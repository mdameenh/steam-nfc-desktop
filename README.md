# Steam Card — Desktop Application

Windows system tray app that receives game launch commands from the Steam Card mobile web app and fires them at the local Steam client.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Steam Card System                        │
│                                                             │
│  📱 Phone (Chrome)                                          │
│       │  tap NFC card                                       │
│       │  POST /api/launch {token, unique_id}                │
│       ▼                                                     │
│  ☁️  Cloud Server (Railway)                                  │
│       │  WebSocket push {cmd:launch, steam_id}              │
│       ▼                                                     │
│  🖥️  Desktop App  ◄─── this app                             │
│       │  os.startfile("steam://rungameid/220")              │
│       ▼                                                     │
│  🎮 Steam                                                   │
└─────────────────────────────────────────────────────────────┘
```

The desktop app **dials outward** to the cloud server over WebSocket — no port forwarding, no firewall rules, no local server to expose.

---

## How pairing works

```
Desktop starts
    │
    ├─ No token saved? → POST /api/pair {machine_name, machine_id}
    │                  ← {token: "A3F9C2"}  saved to AppData
    │
    └─ Token saved? → connect to WS /ws/A3F9C2
                      (server re-derives same token from machine_id + secret)

Mobile opens https://your-server.railway.app
    │
    └─ Scans QR code showing "A3F9C2"
       → token stored in browser localStorage
       → paired — tapping NFC cards now launches games
```

**Tokens are deterministic** (with `STEAM_CARD_SECRET` set on the server):
`token = SHA256(secret + ":" + machine_id)[:6]` — so the same machine always gets
the same token even after a server restart. The mobile never needs to re-pair.

**Manual refresh** (tray menu → Refresh Pair Code) rotates the `machine_id`, generating
a brand-new token. All previously paired mobiles must re-scan.

---

## File structure

```
desktop/
├── .github/
│   └── workflows/
│       └── release.yml      ← auto-builds SteamCard.exe on git tag push
├── assets/
│   ├── icon.ico             ← multi-size app icon (16–256 px)
│   └── icon.png             ← 256 px reference
├── installer/
│   └── SteamCard.iss        ← Inno Setup script (optional installer)
├── src/
│   ├── main.py              ← entry point; wires all components
│   ├── tray.py              ← pystray tray icon + tkinter status window
│   ├── ws_client.py         ← persistent WebSocket with auto-reconnect
│   ├── steam_wrapper.py     ← fires steam://rungameid/<id> URIs
│   ├── app_config.py        ← JSON config in %LOCALAPPDATA%
│   └── logger_setup.py      ← rotating log files
├── build.bat                ← dev build script
├── requirements.txt
├── CMakeLists.txt           ← optional CMake wrapper
└── Package.appxmanifest     ← MSIX manifest (Windows Store)
```

### Component responsibilities

| File | Role |
|---|---|
| `main.py` | Bootstrap, config, token lifecycle, callback wiring |
| `tray.py` | System tray icon, status/QR window, user actions |
| `ws_client.py` | Outbound WebSocket, reconnect loop, 4001/403 recovery |
| `steam_wrapper.py` | `steam://` URI launch via `os.startfile` |
| `app_config.py` | Persistent JSON in `%LOCALAPPDATA%\SteamNFCLauncher\` |

---

## Requirements

- Windows 10 or later
- Steam installed and running
- Python 3.11+ (for running from source)
- Internet connection to reach the cloud server

---

## Quick start (from source)

### 1 — Set your server URL

Edit `src/app_config.py`:

```python
DEFAULT_SERVER = "https://your-app.railway.app"
```

Or set an environment variable (no code change needed):

```bat
set STEAM_NFC_SERVER=https://your-app.railway.app
```

### 2 — Install and run

```bat
build.bat install    :: create .venv and install dependencies
build.bat run        :: run from source
```

### 3 — First launch

1. A tray icon appears in the system tray (bottom-right of taskbar)
2. The app contacts the server and receives a pair token (e.g. `A3F9C2`)
3. Token is saved to `%LOCALAPPDATA%\SteamNFCLauncher\config.json`
4. Double-click the tray icon → status window shows the QR code
5. Open `https://your-server.railway.app` in Chrome on your Android phone
6. Scan the QR code → paired

---

## Build commands

```bat
build.bat install     :: create .venv, install deps
build.bat run         :: run from source (dev)
build.bat dist        :: build dist\SteamCard.exe  (standalone, no Python needed)
build.bat installer   :: build dist\SteamCard-Setup.exe  (requires Inno Setup 6)
build.bat msix        :: build dist\SteamCard.msix  (Windows Store / sideload)
build.bat clean       :: remove .venv, dist\, build\, artefacts
```

---

## Building a standalone exe

```bat
build.bat install
build.bat dist
```

Output: `dist\SteamCard.exe` — fully self-contained (~35–50 MB), no Python or
dependencies needed on the target machine.

PyInstaller flags used:

| Flag | Purpose |
|---|---|
| `--onefile` | Single exe, everything bundled |
| `--windowed` | No console window on launch |
| `--icon assets\icon.ico` | Taskbar and Explorer icon |
| `--add-data assets;assets` | Bundles icon for tray display |
| `--hidden-import ...` | Forces inclusion of dynamic imports |

---

## Automated builds via GitHub Actions

Every push of a version tag automatically builds `SteamCard.exe` and attaches it
as a GitHub Release asset.

### Release a new version

```bash
git tag v1.2.0
git push origin v1.2.0
```

GitHub Actions will:
1. Spin up a `windows-latest` runner
2. Install Python 3.11 + all dependencies
3. Run PyInstaller
4. Create a GitHub Release named `Steam Card v1.2.0`
5. Attach `SteamCard.exe` as a downloadable asset

The direct download URL will be:
```
https://github.com/<you>/steam-card/releases/latest/download/SteamCard.exe
```

Pre-releases are detected automatically — tags containing `-` (e.g. `v1.0.0-beta`)
are marked as pre-release.

### Manual build via Actions UI

Go to **Actions → Build & Release → Run workflow** in GitHub to trigger a build
without creating a tag (artifact available for 30 days, no Release created).

---

## Config file

Location: `%LOCALAPPDATA%\SteamNFCLauncher\config.json`

```json
{
  "server_url":  "https://your-app.railway.app",
  "token":       "A3F9C2",
  "machine_id":  "9bb89b2e10445a995e2be2ab",
  "machine_name": "DESKTOP-AMEEN"
}
```

| Field | Description |
|---|---|
| `server_url` | Cloud server base URL |
| `token` | Current pair token — delete to force re-pair |
| `machine_id` | Random UUID generated on first run. Rotating this invalidates all mobile pairings |
| `machine_name` | Display name shown in the mobile app (defaults to hostname) |

To reset pairing entirely, delete the config file:

```bat
del "%LOCALAPPDATA%\SteamNFCLauncher\config.json"
```

---

## Token recovery after server restart

If `STEAM_CARD_SECRET` is set on the server, tokens are **deterministic**:
the same `machine_id` always produces the same token. After a server restart:

```
WS connection dropped
    │
    ▼
Server restarts → in-memory tokens gone
    │
    ▼
Desktop reconnects → server sends HTTP 403 or WS close 4001
    │
    ▼
ws_client.py detects this → fires on_token_expired()
    │
    ▼
POST /api/pair/refresh {machine_id}
    │
    ▼
Server re-derives same token → "A3F9C2" again
    │
    ▼
Desktop reconnects with same token ✓
Mobile's stored token still valid ✓  (no re-pairing needed)
```

---

## Logs

Location: `%LOCALAPPDATA%\SteamNFCLauncher\logs\desktop.log`

Rotating log — max 1 MB, 3 backups. Useful for diagnosing connection issues:

```
2026-03-13 16:46:32  INFO   CloudBridge connecting: wss://…/ws/A3F9C2
2026-03-13 16:46:33  INFO   CloudBridge connected ✓
2026-03-13 16:46:45  INFO   Launch command received: 220 ('Half-Life 2') source=nfc-tap
```

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `STEAM_NFC_SERVER` | (hardcoded in app_config.py) | Override cloud server URL without rebuilding |

---

## MSIX / Windows Store packaging

```bat
build.bat msix
```

Then sign with a self-signed certificate for local sideloading:

```powershell
# Create certificate
$cert = New-SelfSignedCertificate -Type Custom -Subject "CN=YourName" `
    -KeyUsage DigitalSignature -FriendlyName "Steam Card" `
    -CertStoreLocation "Cert:\CurrentUser\My"

# Sign
SignTool sign /fd SHA256 /sha1 $cert.Thumbprint dist\SteamCard.msix
```

For Microsoft Store submission, use [Partner Center](https://partner.microsoft.com/)
($19 one-time developer account fee).

---

## License

MIT
