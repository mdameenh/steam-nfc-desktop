"""
steam_wrapper.py — Launch Steam games via the steam:// URI protocol.
"""

import logging
import os
import subprocess

logger = logging.getLogger("SteamNFCDesktop")


class SteamWrapper:
    def launch_game(self, steam_id: str) -> bool:
        if not steam_id:
            logger.error("launch_game: empty steam_id")
            return False

        uri = f"steam://rungameid/{steam_id}"
        logger.info("Launching: %s", uri)

        try:
            if os.name == "nt":
                os.startfile(uri)          # uses Windows URI handler
            else:
                subprocess.Popen(["xdg-open", uri],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            logger.info("Launch request sent for steam_id=%s", steam_id)
            return True
        except Exception as exc:
            logger.error("Failed to launch steam_id=%s: %s", steam_id, exc)
            return False
