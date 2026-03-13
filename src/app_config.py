"""
app_config.py
Stores the desktop application's persistent settings in
%LOCALAPPDATA%/SteamNFCLauncher/config.json
(Windows Store / MSIX compatible write location).
"""

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger("SteamNFCDesktop")

# The cloud server URL — change this to your deployed domain.
# Can also be overridden by an env variable STEAM_NFC_SERVER.
DEFAULT_SERVER = os.environ.get("STEAM_NFC_SERVER", "https://steamcard.up.railway.app")


class AppConfig:
    """Thin JSON config wrapper stored in user's AppData."""

    def __init__(self) -> None:
        self._path = self._config_path()
        self._data: dict[str, Any] = {}
        self._load()

    # ── Public helpers ────────────────────────────────────────────────

    @property
    def server_url(self) -> str:
        return self._data.get("server_url", DEFAULT_SERVER).rstrip("/")

    @property
    def token(self) -> str | None:
        return self._data.get("token")

    @token.setter
    def token(self, value: str | None) -> None:
        self._data["token"] = value
        self._save()

    @property
    def machine_name(self) -> str:
        import socket
        return self._data.get("machine_name", socket.gethostname())

    @property
    def machine_id(self) -> str:
        """
        Stable, globally unique identifier for this machine.
        Generated once as a random UUID and persisted to config.json in AppData.

        Why not hostname?
        Two machines can share the same hostname (e.g. "DESKTOP-1"), which would
        produce the same deterministic token and cause them to collide on the server.
        A random UUID is guaranteed unique regardless of machine name.

        It survives:
          - App reinstalls (config lives in AppData, not the install dir)
          - Hostname changes
          - Server redeployments

        Call reset_machine_id() to intentionally rotate it — this invalidates all
        existing mobile pairings, forcing a fresh QR scan on every paired device.
        """
        if "machine_id" not in self._data:
            import uuid
            self._data["machine_id"] = str(uuid.uuid4()).replace("-", "")[:24]
            self._save()
        return self._data["machine_id"]

    def reset_machine_id(self) -> str:
        """
        Generate a brand-new random UUID and persist it.
        The next token derived from this machine will be completely different,
        invalidating all existing mobile pairings — they must re-scan the QR code.
        Returns the new machine_id.
        """
        import uuid
        self._data["machine_id"] = str(uuid.uuid4()).replace("-", "")[:24]
        self._save()
        return self._data["machine_id"]

    # ── Persistence ───────────────────────────────────────────────────

    def _load(self) -> None:
        if os.path.exists(self._path):
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                logger.info("Config loaded from %s", self._path)
                return
            except Exception as exc:
                logger.warning("Config parse error (%s) — resetting", exc)
        self._data = {"server_url": DEFAULT_SERVER}
        self._save()

    def _save(self) -> None:
        Path(os.path.dirname(self._path)).mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)

    @staticmethod
    def _config_path() -> str:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "SteamNFCLauncher", "config.json")
