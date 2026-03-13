"""
main.py — Steam NFC Launcher Desktop Application

Execution model
───────────────
1. Set up logging
2. Load / create AppData config
3. If no pair token → request one from server
4. Define ALL callbacks
5. Start CloudBridge (WebSocket daemon thread)
6. Create tkinter root (hidden) + tray icon
7. Run tkinter mainloop (blocks until exit)
"""

import logging
import os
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


# ── Bootstrap logging early ───────────────────────────────────────────────────
logger = setup_logger()


# ── Token helpers ─────────────────────────────────────────────────────────────

def _request_token(server_url: str, machine_name: str, machine_id: str = ""):
    """POST /api/pair and return the token string, or None on failure."""
    if not _REQUESTS:
        logger.error("'requests' package not installed — cannot contact server")
        return None
    try:
        r = requests.post(
            f"{server_url}/api/pair",
            json={"machine_name": machine_name, "machine_id": machine_id},
            timeout=10,
        )
        r.raise_for_status()
        return r.json()["token"]
    except Exception as exc:
        logger.error("Failed to request pair token: %s", exc)
        return None


def _refresh_token(server_url: str, machine_name: str, machine_id: str = "",
                   old_token: str = ""):
    """
    Always returns a fresh token — works even after a server redeployment.
    With machine_id + STEAM_CARD_SECRET set on server, returns the same
    deterministic token every time — mobile pairing survives server restarts.
    Falls back to /api/pair if the refresh endpoint fails.
    """
    if not _REQUESTS:
        return None
    for endpoint, payload in [
        ("/api/pair/refresh", {"token": old_token, "machine_name": machine_name, "machine_id": machine_id}),
        ("/api/pair",         {"machine_name": machine_name, "machine_id": machine_id}),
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


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("Steam NFC Launcher Desktop starting")

    # ── Config ────────────────────────────────────────────────────────
    cfg = AppConfig()
    logger.info("Server: %s", cfg.server_url)
    logger.info("Machine: %s", cfg.machine_name)

    # ── Pair token ────────────────────────────────────────────────────
    if not cfg.token:
        logger.info("No token — requesting from server ...")
        token = _request_token(cfg.server_url, cfg.machine_name, cfg.machine_id)
        if not token:
            logger.critical("Could not obtain pair token — check server URL in config")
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

    # Use a list so inner functions can mutate the bridge reference
    # without needing 'nonlocal' (more compatible across Python versions)
    bridge_ref = [None]

    # =========================================================
    # ALL callbacks defined here — before CloudBridge is built
    # =========================================================

    def _on_connected(token):
        logger.info("Connected to server [%s]", token)
        root.after(0, lambda: tray.notify_connected(True))

    def _on_disconnected(token):
        logger.info("Disconnected from server [%s]", token)
        root.after(0, lambda: tray.notify_connected(False))

    def _on_launched(steam_id, game_name, source):
        logger.info("Game launched: '%s'  steam_id=%s  source=%s",
                    game_name, steam_id, source)

    def on_token_expired():
        """
        Called by CloudBridge when the server closes the WS with code 4001.
        Happens after a server redeployment — all in-memory tokens are wiped.
        Requests a brand-new token and reconnects automatically.
        """
        logger.info("Token rejected by server (4001) — requesting new token ...")
        new = _refresh_token(cfg.server_url, cfg.machine_name, cfg.machine_id, old_token="")
        if new:
            cfg.token = new
            logger.info("Auto-recovered: new token = %s", new)
            if bridge_ref[0]:
                bridge_ref[0].update_token(new)
            root.after(0, tray.notify_token_changed)
        else:
            logger.error("Auto-recovery failed — server unreachable")

    def on_refresh():
        """
        Refresh pair code.
        Rotates the machine UUID so the new token is completely different —
        all previously paired mobile devices must re-scan the QR code.
        """
        logger.info("Manual refresh — rotating machine_id to invalidate existing pairings")
        cfg.reset_machine_id()   # new UUID -> new token -> old mobile pairings expire
        new = _refresh_token(cfg.server_url, cfg.machine_name, cfg.machine_id,
                             old_token=cfg.token or "")
        if new:
            cfg.token = new
            logger.info("Token refreshed: %s (all previous pairings invalidated)", new)
            if bridge_ref[0]:
                bridge_ref[0].update_token(new)
            tray.notify_token_changed()
        else:
            logger.warning("Token refresh failed — server may be unreachable")

    def on_exit():
        logger.info("Exiting ...")
        if bridge_ref[0]:
            bridge_ref[0].stop()
        root.after(0, root.quit)

    # =========================================================
    # CloudBridge — constructed after all callbacks are defined
    # =========================================================

    if cfg.token:
        bridge = CloudBridge(
            server_url       = cfg.server_url,
            token            = cfg.token,
            machine_name     = cfg.machine_name,
            machine_id       = cfg.machine_id,
            steam_wrapper    = steam,
            on_connected     = _on_connected,
            on_disconnected  = _on_disconnected,
            on_launched      = _on_launched,
            on_token_expired = on_token_expired,
        )
        bridge_ref[0] = bridge
        bridge.start()

    # ── Tray ──────────────────────────────────────────────────────────
    tray = TrayManager(
        root         = root,
        get_token    = lambda: cfg.token,
        get_server   = lambda: cfg.server_url,
        on_refresh   = on_refresh,
        on_exit      = on_exit,
        is_connected = lambda: bridge_ref[0].is_connected if bridge_ref[0] else False,
    )
    tray.start()

    if not cfg.token:
        root.after(500, tray._status_win.show)

    logger.info("Application ready — running in system tray")

    try:
        root.mainloop()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt")
    finally:
        if bridge_ref[0]:
            bridge_ref[0].stop()
        logger.info("Steam NFC Launcher exited")


if __name__ == "__main__":
    main()
