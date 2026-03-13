"""
ws_client.py
Persistent WebSocket connection to the cloud server.
Runs in a daemon thread; auto-reconnects on drop.
Receives launch commands and delegates to SteamWrapper.
"""

import asyncio
import json
import logging
import threading
import time
from typing import Callable, Optional

logger = logging.getLogger("SteamNFCDesktop")

try:
    import websockets
    import websockets.exceptions
    _WS_AVAILABLE = True
except ImportError:
    _WS_AVAILABLE = False
    logger.error("'websockets' package not installed — cloud bridge disabled")


class CloudBridge:
    """
    Manages one persistent WebSocket connection to the cloud server.

    Events emitted (callbacks):
      on_connected(token)
      on_disconnected(token)
      on_launched(steam_id, game_name, source)
    """

    RECONNECT_DELAY_MIN = 3
    RECONNECT_DELAY_MAX = 60

    def __init__(
        self,
        server_url:     str,
        token:            str,
        machine_name:     str,
        steam_wrapper     = None,
        machine_id:       str = "",
        on_connected:     Optional[Callable] = None,
        on_disconnected: Optional[Callable] = None,
        on_launched:     Optional[Callable] = None,
        on_token_expired: Optional[Callable] = None,
    ) -> None:
        self._server      = server_url.rstrip("/")
        self._token       = token
        self._machine     = machine_name
        self._machine_id  = machine_id
        self._steam        = steam_wrapper

        self.on_connected    = on_connected    or (lambda t: None)
        self.on_disconnected = on_disconnected or (lambda t: None)
        self.on_launched     = on_launched     or (lambda *a: None)
        # Fired when the server rejects the token (code 4001).
        # main.py should request a new token and call update_token().
        self.on_token_expired: Callable = on_token_expired or (lambda: None)

        self._running = False
        self._thread:  Optional[threading.Thread] = None
        self._ws       = None
        self._connected = False

    # ── Public ────────────────────────────────────────────────────────

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        if not _WS_AVAILABLE:
            return
        self._running = True
        self._thread  = threading.Thread(
            target=self._run_loop, daemon=True, name="CloudBridge"
        )
        self._thread.start()
        logger.info("CloudBridge started for token=%s", self._token)

    def stop(self) -> None:
        self._running = False
        logger.info("CloudBridge stop requested")

    def update_token(self, new_token: str) -> None:
        """Hot-swap the pair token (called after a refresh)."""
        logger.info("CloudBridge token updated: %s → %s", self._token, new_token)
        self._token   = new_token
        self._running = False    # triggers reconnect loop exit — new loop picks up new token
        time.sleep(0.5)
        self._running = True
        t = threading.Thread(target=self._run_loop, daemon=True, name="CloudBridge")
        t.start()

    # ── Private ───────────────────────────────────────────────────────

    def _run_loop(self) -> None:
        delay = self.RECONNECT_DELAY_MIN
        while self._running:
            try:
                asyncio.run(self._connect())
                delay = self.RECONNECT_DELAY_MIN    # reset on clean exit
            except Exception as exc:
                if self._running:
                    logger.warning("CloudBridge error: %s — retry in %ds", exc, delay)
                    self._set_connected(False)
                    time.sleep(delay)
                    delay = min(delay * 2, self.RECONNECT_DELAY_MAX)

    async def _connect(self) -> None:
        # Convert http(s) → ws(s)
        base = self._server.replace("https://", "wss://").replace("http://", "ws://")
        url  = f"{base}/ws/{self._token}?machine={self._machine}&machine_id={self._machine_id}"
        logger.info("CloudBridge connecting: %s", url)

        try:
            async with websockets.connect(
                url,
                ping_interval=25,
                ping_timeout=15,
                close_timeout=5,
            ) as ws:
                self._ws = ws
                self._set_connected(True)
                logger.info("CloudBridge connected ✓")

                async for raw in ws:
                    if not self._running:
                        break
                    await self._handle(ws, raw)

        except websockets.exceptions.InvalidStatusCode as exc:
            # HTTP 403 means the server received the WS upgrade but rejected it
            # before sending a proper close frame — treat it as token expired.
            # (Happens on older server versions or if accept()+close() ordering is wrong.)
            status = getattr(exc, "status_code", None)
            if status == 403:
                logger.warning("CloudBridge: token rejected by server (HTTP 403) — requesting new token")
                self._set_connected(False)
                self.on_token_expired()
                time.sleep(3)
                return
            logger.warning("CloudBridge HTTP rejection: %s", exc)
            raise
        except websockets.exceptions.ConnectionClosedError as exc:
            if exc.rcvd and exc.rcvd.code == 4001:
                logger.warning("CloudBridge: token rejected by server (4001) — requesting new token")
                self._set_connected(False)
                self.on_token_expired()
                # Pause reconnect loop — main.py will call update_token() with a fresh one
                time.sleep(3)
                return
            raise

        self._set_connected(False)

    async def _handle(self, ws, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("CloudBridge: bad JSON: %s", raw[:80])
            return

        cmd = msg.get("cmd", "")

        if cmd == "launch":
            steam_id  = str(msg.get("steam_id", "")).strip()
            game_name = msg.get("game_name", "Unknown")
            source    = msg.get("source", "manual")

            logger.info("Launch command received: %s ('%s') source=%s", steam_id, game_name, source)

            success = self._steam.launch_game(steam_id)
            self.on_launched(steam_id, game_name, source)

            await ws.send(json.dumps({
                "type":      "ack",
                "game_name": game_name,
                "steam_id":  steam_id,
                "status":    "launched" if success else "failed",
            }))

        elif cmd == "ping" or msg.get("type") == "pong":
            pass    # handled by websockets library keep-alive

        else:
            logger.debug("CloudBridge unknown cmd: %s", cmd)

    def _set_connected(self, state: bool) -> None:
        if state != self._connected:
            self._connected = state
            if state:
                self.on_connected(self._token)
            else:
                self.on_disconnected(self._token)
