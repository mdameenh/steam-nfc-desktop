"""
tray.py
System tray icon (pystray) + centred tkinter status window.

Status window shows:
  • Current pair token as a QR code
  • Connection status (Connected / Disconnected)
  • Refresh pair code button
  • Exit button
"""

import logging
import os
import socket
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Optional

logger = logging.getLogger("SteamNFCDesktop")

try:
    import pystray
    from PIL import Image, ImageDraw, ImageFont
    _PYSTRAY = True
except ImportError:
    _PYSTRAY = False
    logger.warning("pystray / Pillow not installed — tray icon disabled")

try:
    import qrcode
    _QR = True
except ImportError:
    _QR = False
    logger.warning("qrcode not installed — QR display disabled")


# ── Tray icon image ────────────────────────────────────────────────────────────

def _icon_path() -> str:
    """
    Resolve the icon.ico path whether running from source or as a PyInstaller bundle.
    PyInstaller extracts --add-data files to sys._MEIPASS at runtime.
    """
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", "icon.ico")


def _build_tray_icon(size: int = 64) -> "Image.Image":
    # Prefer the bundled ICO so the tray icon matches the taskbar/desktop icon
    ico = _icon_path()
    if os.path.isfile(ico):
        try:
            img = Image.open(ico)
            img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
            return img
        except Exception:
            pass  # fall through to drawn fallback
    img  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([2, 2, size-2, size-2], fill=(23, 147, 209, 255))
    r = size // 2
    draw.ellipse([r-18, r-18, r+18, r+18], fill=(255, 255, 255, 200))
    draw.ellipse([r-11, r-11, r+11, r+11], fill=(23, 147, 209, 255))
    for dx, dy in [(-10, 4), (0, -12), (10, 4)]:
        d = 3
        draw.ellipse([r+dx-d, r+dy-d, r+dx+d, r+dy+d], fill=(255, 255, 255, 190))
    return img


# ── QR code builder ────────────────────────────────────────────────────────────

def _make_qr_image(data: str, box_size: int = 6) -> "Image.Image":
    """Return a PIL Image of the QR code for *data*."""
    if not _QR:
        # Fallback: plain dark square with text
        img = Image.new("RGB", (200, 200), "#1b2838")
        return img

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=3,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="#000000", back_color="#ffffff").convert("RGB")


# ── Status window ──────────────────────────────────────────────────────────────

class StatusWindow:
    BG      = "#060b08"
    PANEL   = "#0a120d"
    GREEN   = "#00ff87"
    DIM     = "#004d29"
    RED     = "#ff3b3b"
    BLUE    = "#4dffff"
    MUTED   = "rgba(0,255,135,0.4)"    # tkinter doesn't support rgba — use hex
    MUTED_H = "#2a4a35"

    def __init__(
        self,
        root:        tk.Tk,
        get_token:   Callable[[], Optional[str]],
        get_server:  Callable[[], str],
        on_refresh:  Callable,
        on_exit:     Callable,
        is_connected: Callable[[], bool],
    ) -> None:
        self._root         = root
        self._get_token    = get_token
        self._get_server   = get_server
        self._on_refresh   = on_refresh
        self._on_exit      = on_exit
        self._is_connected = is_connected
        self._win: Optional[tk.Toplevel] = None
        self._qr_photo     = None
        self._poll_id      = None

    # ── Public ────────────────────────────────────────────────────────

    def show(self) -> None:
        if self._win and self._win.winfo_exists():
            self._win.deiconify()
            self._win.lift()
            self._refresh()
            return
        self._build()

    def notify_token_changed(self) -> None:
        """Called when the token is refreshed — rebuilds QR."""
        if self._win and self._win.winfo_exists():
            self._root.after(0, self._rebuild_qr)

    def notify_connected(self, state: bool) -> None:
        if self._win and self._win.winfo_exists():
            self._root.after(0, lambda: self._update_status(state))

    # ── Build ─────────────────────────────────────────────────────────

    def _build(self) -> None:
        win = tk.Toplevel(self._root)
        win.title("Steam NFC Launcher")
        win.configure(bg=self.BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)

        try:
            win.overrideredirect(True)
        except Exception:
            pass

        # ── Drag support ──────────────────────────────────────────────
        self._drag_x = self._drag_y = 0
        def _press(e): self._drag_x, self._drag_y = e.x, e.y
        def _drag(e):
            win.geometry(f"+{win.winfo_x()+e.x-self._drag_x}+{win.winfo_y()+e.y-self._drag_y}")
        win.bind("<ButtonPress-1>", _press)
        win.bind("<B1-Motion>", _drag)

        # ── Header ────────────────────────────────────────────────────
        hdr = tk.Frame(win, bg=self.PANEL, height=44)
        hdr.pack(fill="x")
        hdr.bind("<ButtonPress-1>", _press)
        hdr.bind("<B1-Motion>", _drag)

        tk.Label(
            hdr, text="⬡  STEAM NFC LAUNCHER",
            bg=self.PANEL, fg=self.GREEN,
            font=("Courier New", 9, "bold"),
            padx=14, pady=10,
        ).pack(side="left")

        tk.Button(
            hdr, text="✕",
            bg=self.PANEL, fg="#335533",
            relief="flat", bd=0, padx=12, pady=9,
            cursor="hand2", activebackground="#1a2a1a",
            command=win.withdraw,
        ).pack(side="right")

        # ── Body ──────────────────────────────────────────────────────
        body = tk.Frame(win, bg=self.BG, padx=18, pady=16)
        body.pack(fill="both", expand=True)

        # Status row
        status_row = tk.Frame(body, bg=self.BG)
        status_row.pack(fill="x", pady=(0, 14))

        self._dot_lbl = tk.Label(status_row, text="●", bg=self.BG,
                                  font=("Courier", 10), fg=self.DIM)
        self._dot_lbl.pack(side="left")

        self._status_lbl = tk.Label(status_row, text="DISCONNECTED",
                                     bg=self.BG, fg=self.DIM,
                                     font=("Courier New", 8),
                                     padx=6)
        self._status_lbl.pack(side="left")

        # Token label
        self._token_lbl = tk.Label(
            body, text="TOKEN: ——————",
            bg=self.BG, fg=self.GREEN,
            font=("Courier New", 11, "bold"),
            pady=4,
        )
        self._token_lbl.pack()

        # QR code image
        self._qr_lbl = tk.Label(body, bg=self.BG, cursor="hand2")
        self._qr_lbl.pack(pady=(8, 12))

        hint = tk.Label(
            body,
            text="Scan with phone → Steam NFC app",
            bg=self.BG, fg=self.DIM,
            font=("Courier New", 8),
        )
        hint.pack()

        sep = tk.Frame(body, bg="#0d1a10", height=1)
        sep.pack(fill="x", pady=14)

        # Buttons
        btn_frame = tk.Frame(body, bg=self.BG)
        btn_frame.pack(fill="x")

        self._refresh_btn = self._mk_btn(btn_frame, "↺  Refresh Code", self._click_refresh)
        self._refresh_btn.pack(side="left", padx=(0, 8))

        self._mk_btn(btn_frame, "⏻  Exit", self._click_exit, fg=self.RED).pack(side="left")

        # ── Center on screen ──────────────────────────────────────────
        win.update_idletasks()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        w  = win.winfo_reqwidth()
        h  = win.winfo_reqheight()
        win.geometry(f"+{(sw-w)//2}+{(sh-h)//2}")

        win.protocol("WM_DELETE_WINDOW", win.withdraw)
        self._win = win

        self._rebuild_qr()
        self._update_status(self._is_connected())
        self._start_poll()

    def _mk_btn(self, parent, text, cmd, fg=None):
        return tk.Button(
            parent, text=text, command=cmd,
            bg=self.PANEL, fg=fg or self.GREEN,
            relief="flat", bd=0, padx=10, pady=7,
            cursor="hand2",
            font=("Courier New", 8, "bold"),
            activebackground=self.MUTED_H,
        )

    # ── Update helpers ────────────────────────────────────────────────

    def _rebuild_qr(self) -> None:
        token = self._get_token()
        if not token:
            return

        self._token_lbl.configure(text=f"TOKEN: {token}")

        # Plain token only — simpler QR = faster, more reliable scanning
        qr_img = _make_qr_image(token, box_size=8)
        # Resize cleanly to fixed size
        qr_img = qr_img.resize((220, 220), Image.LANCZOS)

        from PIL import ImageTk
        self._qr_photo = ImageTk.PhotoImage(qr_img)
        self._qr_lbl.configure(image=self._qr_photo)

    def _update_status(self, connected: bool) -> None:
        if connected:
            self._dot_lbl.configure(fg=self.GREEN)
            self._status_lbl.configure(text="CONNECTED", fg=self.GREEN)
        else:
            self._dot_lbl.configure(fg=self.RED)
            self._status_lbl.configure(text="DISCONNECTED", fg=self.RED)

    def _start_poll(self) -> None:
        """Refresh status indicator every 3 s."""
        def _poll():
            if self._win and self._win.winfo_exists():
                self._update_status(self._is_connected())
                self._poll_id = self._win.after(3000, _poll)
        _poll()

    # ── Button handlers ───────────────────────────────────────────────

    def _click_refresh(self) -> None:
        self._refresh_btn.configure(state="disabled")
        self._root.after(0, self._on_refresh)
        self._root.after(1500, lambda: self._rebuild_qr())
        self._root.after(2000, lambda: self._refresh_btn.configure(state="normal"))

    def _click_exit(self) -> None:
        self._on_exit()


# ── TrayManager ───────────────────────────────────────────────────────────────

class TrayManager:
    def __init__(
        self,
        root:         tk.Tk,
        get_token:    Callable[[], Optional[str]],
        get_server:   Callable[[], str],
        on_refresh:   Callable,
        on_exit:      Callable,
        is_connected: Callable[[], bool],
    ) -> None:
        self._root  = root
        self._icon  = None
        self._status_win = StatusWindow(
            root, get_token, get_server, on_refresh,
            lambda: root.after(0, root.quit), is_connected,
        )
        self._on_exit = on_exit

    def start(self) -> None:
        if not _PYSTRAY:
            logger.warning("pystray unavailable — showing status window directly")
            self._root.after(200, self._status_win.show)
            return

        img  = _build_tray_icon()
        menu = pystray.Menu(
            pystray.MenuItem("Steam Card", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Show Status / QR", self._cb_show, default=True),
            pystray.MenuItem("Refresh Pair Code", self._cb_refresh),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", self._cb_exit),
        )
        self._icon = pystray.Icon("SteamNFCLauncher", img, "Steam NFC Launcher", menu)
        threading.Thread(target=self._icon.run, daemon=True, name="TrayIcon").start()
        logger.info("Tray icon running")

    def notify_token_changed(self) -> None:
        self._status_win.notify_token_changed()

    def notify_connected(self, state: bool) -> None:
        self._status_win.notify_connected(state)

    # ── Tray callbacks ────────────────────────────────────────────────

    def _cb_show(self, *_):
        self._root.after(0, self._status_win.show)

    def _cb_refresh(self, *_):
        self._root.after(0, self._status_win._click_refresh)

    def _cb_exit(self, *_):
        self._on_exit()
        if self._icon:
            self._icon.stop()
        self._root.after(0, self._root.quit)
