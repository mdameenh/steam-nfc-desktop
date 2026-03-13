"""
make_icon.py
Generates assets/icon.ico (and icon.png) from scratch using Pillow.
Called automatically by build.bat when the assets folder is missing.
Can also be run manually:  python src/make_icon.py
"""

import io
import os
import struct
import sys


def _make_frame(size: int):
    from PIL import Image, ImageDraw

    img  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d    = ImageDraw.Draw(img)
    s    = size
    rw   = max(1, s // 32)
    green = (0, 255, 135, 255)

    # Rounded dark background
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s // 6,
                        fill=(6, 11, 8, 255))

    # Outer ring
    m = s * 0.08
    d.ellipse([m, m, s - m - 1, s - m - 1], outline=green, width=rw)

    # Middle ring
    m2 = s * 0.20
    d.ellipse([m2, m2, s - m2 - 1, s - m2 - 1],
              outline=(0, 255, 135, 128), width=max(1, rw - 1))

    # Card body
    cw   = int(s * 0.50)
    ch   = int(s * 0.32)
    cx0  = (s - cw) // 2 - s // 16
    cy0  = (s - ch) // 2
    cy   = s // 2
    cr   = max(2, s // 20)
    d.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch], radius=cr,
                        fill=(10, 42, 24, 255), outline=green,
                        width=max(1, rw))

    # Chip
    csz  = max(4, s // 10)
    cpx  = cx0 + s // 16
    cpy  = cy0 + (ch - csz) // 2
    d.rounded_rectangle([cpx, cpy, cpx + csz, cpy + csz],
                        radius=max(1, csz // 5),
                        outline=green, width=max(1, rw - 1))

    # NFC arcs
    ax = cx0 + cw + s // 20
    for r, alpha in [(int(s * 0.13), 220), (int(s * 0.20), 140)]:
        d.arc([ax - r, cy - r, ax + r, cy + r],
              start=-50, end=50,
              fill=(0, 255, 135, alpha), width=max(1, rw))

    return img


def build_ico(out_path: str) -> None:
    """Write a multi-size ICO file using PNG-in-ICO encoding."""
    sizes  = [16, 32, 48, 64, 128, 256]
    frames = []
    for sz in sizes:
        buf = io.BytesIO()
        _make_frame(sz).save(buf, format="PNG")
        frames.append((sz, buf.getvalue()))

    # ICO header
    data = struct.pack("<HHH", 0, 1, len(frames))

    # Directory (16 bytes per entry)
    offset = 6 + 16 * len(frames)
    for sz, png in frames:
        w = h = sz if sz < 256 else 0   # 0 means 256 in the ICO spec
        data += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(png), offset)
        offset += len(png)

    # Image data
    for _, png in frames:
        data += png

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    print(f"[+] icon.ico written ({len(data) // 1024} KB, sizes: {sizes})")


def build_png(out_path: str) -> None:
    img = _make_frame(256)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, format="PNG")
    print(f"[+] icon.png written")


if __name__ == "__main__":
    try:
        from PIL import Image, ImageDraw  # noqa: F401
    except ImportError:
        print("[!] Pillow is not installed — run: pip install Pillow")
        sys.exit(1)

    # Resolve assets/ relative to this script or the PyInstaller bundle root
    here       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(here, "assets")

    build_ico(os.path.join(assets_dir, "icon.ico"))
    build_png(os.path.join(assets_dir, "icon.png"))
