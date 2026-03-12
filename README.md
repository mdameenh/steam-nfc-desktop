# 🎮 Steam NFC Launcher v2

A two-part system: a **cloud server** + a **Windows desktop app** that lets you launch Steam games by tapping physical NFC cards on your phone.

```
NFC Card (unique_id written on card)
       │  tap
       ▼
📱 Phone — Chrome — steamcard.io
       │  POST /api/launch { token, unique_id }
       ▼
☁️  Cloud Server (steamcard.io)
       │  WebSocket push { cmd: launch, steam_id }
       ▼
🖥️  Desktop App (Windows, tray icon)
       │  os.startfile("steam://rungameid/220")
       ▼
🎮  Steam opens the game
```

---

## Repository structure

```
steam-nfc/
├── server/               ← Cloud-deployed FastAPI service
│   ├── main.py           ← FastAPI app (REST + WebSocket + static SPA)
│   ├── ws_manager.py     ← Pair token registry + WebSocket manager
│   ├── config_manager.py ← Games config loader
│   ├── logger_setup.py
│   ├── config/
│   │   └── games.example.json
│   ├── web/
│   │   ├── index.html    ← Mobile SPA (pair via QR, select, scan NFC)
│   │   └── static/
│   │       ├── css/style.css
│   │       └── js/app.js
│   ├── requirements.txt
│   ├── Dockerfile
│   └── railway.toml
│
└── desktop/              ← Windows tray application
    ├── src/
    │   ├── main.py       ← Entry point
    │   ├── tray.py       ← System tray + status window + QR display
    │   ├── ws_client.py  ← Persistent WebSocket → cloud server
    │   ├── steam_wrapper.py
    │   ├── app_config.py ← AppData-based config (Windows Store safe)
    │   └── logger_setup.py
    ├── requirements.txt
    ├── build.bat          ← install | run | dist | msix | clean
    ├── CMakeLists.txt
    └── Package.appxmanifest
```

---

## Part 1 — Server

### Deploy to Railway (recommended — free tier)

1. Push the `server/` folder to a GitHub repo
2. Create a new project on [railway.app](https://railway.app)
3. Connect repo → Railway auto-detects `Dockerfile`
4. Set environment variable if needed: `PORT=8000`
5. Note your public URL: `https://your-app.railway.app`

### Games config

```bash
cp server/config/games.example.json server/config/games.json
# Edit games.json — add your game catalogue
```

```json
{
  "games": [
    {
      "unique_id":  "hl2-001",
      "name":       "Half-Life 2",
      "steam_id":   "220",
      "image_path": "/app/images/hl2.jpg"
    }
  ]
}
```

> The server owns the game catalogue — the desktop app only receives `steam_id` values and launches them. Add/remove games server-side without touching the desktop app.

### Run locally

```bash
cd server
pip install -r requirements.txt
cp config/games.example.json config/games.json
uvicorn main:app --reload --port 8000
```

---

## Part 2 — Desktop Application

### 1 — Configure server URL

Edit `desktop/src/app_config.py` and set `DEFAULT_SERVER`:

```python
DEFAULT_SERVER = "https://your-app.railway.app"
```

Or set environment variable before running:
```bat
set STEAM_NFC_SERVER=https://your-app.railway.app
```

### 2 — Build & run

```bat
cd desktop
build.bat install
build.bat run
```

### 3 — What happens on first launch

1. App contacts the server → receives a unique pair token (e.g. `A3F9C2`)
2. Token is saved to `%LOCALAPPDATA%\SteamNFCLauncher\config.json`
3. Tray icon appears — right-click or double-click to open status window
4. Status window shows the token as a **QR code**
5. App opens a persistent WebSocket to the server

### 4 — Build a standalone .exe

```bat
build.bat dist
```
Output: `dist\SteamNFCLauncher.exe` — fully self-contained, no Python needed.

### 5 — Build for Windows Store / sideload (MSIX)

```bat
build.bat msix
```

Then sign:
```powershell
# Self-signed for sideloading (free):
New-SelfSignedCertificate -Type Custom -Subject "CN=YourName" `
  -KeyUsage DigitalSignature -FriendlyName "NFC Cert" `
  -CertStoreLocation "Cert:\CurrentUser\My"

SignTool sign /fd SHA256 /a dist\SteamNFCLauncher.msix
```

For the Microsoft Store, submit through [Partner Center](https://partner.microsoft.com/) — $19 one-time dev account.

---

## Mobile pairing flow

1. Open `https://your-app.railway.app` in **Chrome on Android**
2. App shows QR scanner
3. Point camera at the QR code in the desktop status window
4. Pair code is stored securely in browser `localStorage`
5. Subsequent visits auto-pair — no re-scanning needed

---

## Writing NFC cards

Use **NFC Tools** (Android) → Write → Text record → enter `unique_id` from games.json (e.g. `hl2-001`).

---

## Pairing token security

The pair token (`A3F9C2`) is:
- 6 hex characters (~16M combinations)
- Only valid while the desktop app is running
- Stored client-side in `localStorage` (encrypted scope, not accessible cross-origin)
- Refreshable at any time from the tray window
- The server does **not** persist tokens to disk — they reset on server restart

For production, consider adding a token expiry (e.g. 30 days) and HMAC signing.

---

## Environment variables (server)

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8000` | HTTP listen port (set automatically by Railway) |

## Environment variables (desktop)

| Variable | Default | Description |
|---|---|---|
| `STEAM_NFC_SERVER` | (hardcoded) | Override cloud server URL |

---

## License

MIT
