"""
main.py — Steam NFC Launcher Desktop Application

Execution model
───────────────
1. Set up logging
2. Load / create AppData config
3. If no pair token → request one from server
4. Start CloudBridge (WebSocket daemon thread)
5. Create tkinter root (hidden) + tray icon
6. Run tkinter mainloop (blocks until exit)
"""

import logging
import os
import socket
import sys
import tkinter as tk

# Allow src/ imports regardless of cwd or PyInstaller bundle path
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from logger_setup  import setup_logger
from app_config    import AppConfig
from steam_wrapper import SteamWrapper
from ws_client     import CloudBridge
from tray          import TrayManager

try:
    import requests
    _REQUESTS = True
except ImportError:
    _REQUESTS = False


def _request_token(server_url: str, machine_name: str) -> str | None:
    """POST /api/pair and return the token string, or None on failure."""
    if not _REQUESTS:
        logger.error("'requests' package not installed — cannot contact server")
        return None
    try:
        r = requests.post(
            f"{server_url}/api/pair",
            json={"machine_name": machine_name},
            timeout=10,
        )
        r.raise_for_status()
        return r.json()["token"]
    except Exception as exc:
        logger.error("Failed to request pair token: %s", exc)
        return None


def _refresh_token(server_url: str, machine_name: str, old_token: str = "") -> str | None:
    """
    POST /api/pair/refresh — always works, even after a server redeployment.
    The old token is sent as a hint so the server can clean it up, but the
    server will issue a new token regardless of whether the old one is known.
    Falls back to /api/pair if the refresh endpoint fails.
    """
    if not _REQUESTS:
        return None
    for endpoint, payload in [
        ("/api/pair/refresh", {"token": old_token, "machine_name": machine_name}),
        ("/api/pair",         {"machine_name": machine_name}),
    ]:
        try:
            r = requests.post(f"{server_url}{endpoint}", json=payload, timeout=10)
            r.raise_for_status()
            token = r.json().get("token")
            if token:
                logger.info("Token obtained via %s: %s", endpoint, token)
                return token
        except Exception as exc:
            logger.warning("Token request to %s failed: %s", endpoint, exc)
    return None


# ── Bootstrap logging early ───────────────────────────────────────────────────
logger = setup_logger()


def main() -> None:
    logger.info("=" * 60)
    logger.info("Steam NFC Launcher Desktop starting")

    # ── Config ────────────────────────────────────────────────────────
    cfg = AppConfig()
    logger.info("Server: %s", cfg.server_url)
    logger.info("Machine: %s", cfg.machine_name)

    # ── Pair token ────────────────────────────────────────────────────
    if not cfg.token:
        logger.info("No token — requesting from server …")
        token = _request_token(cfg.server_url, cfg.machine_name)
        if not token:
            logger.critical("Could not obtain pair token — check server URL in config")
            # Still launch the UI so user can see the error
        else:
            cfg.token = token
            logger.info("Token received: %s", token)
    else:
        logger.info("Existing token: %s", cfg.token)

    # ── Steam wrapper ─────────────────────────────────────────────────
    steam = SteamWrapper()

    # ── tkinter root (hidden) ─────────────────────────────────────────
    root = tk.Tk()
    root.withdraw()

    # ── CloudBridge ───────────────────────────────────────────────────
    bridge: CloudBridge | None = None

    def _on_connected(token):
        logger.info("Connected to server [%s]", token)
        root.after(0, lambda: tray.notify_connected(True))

    def _on_disconnected(token):
        logger.info("Disconnected from server [%s]", token)
        root.after(0, lambda: tray.notify_connected(False))

    def _on_launched(steam_id, game_name, source):
        logger.info("Game launched: '%s' steam_id=%s source=%s", game_name, steam_id, source)

    if cfg.token:
        bridge = CloudBridge(
            server_url       = cfg.server_url,
            token            = cfg.token,
            machine_name     = cfg.machine_name,
            steam_wrapper    = steam,
            on_connected     = _on_connected,
            on_disconnected  = _on_disconnected,
            on_launched      = _on_launched,
            on_token_expired = on_token_expired,
        )
        bridge.start()

    # ── Refresh pair code handler ──────────────────────────────────────
    def on_refresh():
        """
        Always requests a fresh token — works even after server redeployment.
        No valid existing token is required.
        """
        new = _refresh_token(cfg.server_url, cfg.machine_name, old_token=cfg.token or "")
        if new:
            cfg.token = new
            logger.info("Token refreshed: %s", new)
            if bridge:
                bridge.update_token(new)
            tray.notify_token_changed()
        else:
            logger.warning("Token refresh failed — server may be unreachable")

    def on_token_expired():
        """
        Called by CloudBridge when the server rejects our token (close code 4001).
        This happens after a server redeployment when all in-memory tokens are gone.
        Automatically requests a new token and reconnects — no user action needed.
        """
        logger.info("Token expired (server redeployment?) — auto-requesting new token …")
        new = _refresh_token(cfg.server_url, cfg.machine_name, old_token="")
        if new:
            cfg.token = new
            logger.info("Auto-recovered with new token: %s", new)
            if bridge:
                bridge.update_token(new)
            tray.notify_token_changed()
        else:
            logger.error("Auto-recovery failed — server may be unreachable")

    def on_exit():
        logger.info("Exiting …")
        if bridge:
            bridge.stop()
        root.after(0, root.quit)

    # ── Tray ──────────────────────────────────────────────────────────
    tray = TrayManager(
        root         = root,
        get_token    = lambda: cfg.token,
        get_server   = lambda: cfg.server_url,
        on_refresh   = on_refresh,
        on_exit      = on_exit,
        is_connected = lambda: bridge.is_connected if bridge else False,
    )
    tray.start()

    # Show status window immediately on first launch (no token yet)
    if not cfg.token:
        root.after(500, tray._status_win.show)

    logger.info("Application ready — running in system tray")

    try:
        root.mainloop()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt")
    finally:
        if bridge:
            bridge.stop()
        logger.info("Steam NFC Launcher exited")


if __name__ == "__main__":
    main()
