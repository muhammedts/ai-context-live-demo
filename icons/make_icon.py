"""Draws icons\\ai-demo.ico and icons\\ai-demo-stop.ico (16 to 256 px) with the standard library only: a rounded
square in the page's accent blue (#1F4FBF) with a white "play" triangle (start) or a white square (stop).
No downloads, no image library. make_shortcuts.ps1 uses them for the Start and Stop shortcuts.

    .venv\\Scripts\\python.exe -B icons\\make_icon.py
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

BLUE = (0x1F, 0x4F, 0xBF)
SIZES = (16, 24, 32, 48, 64, 128, 256)
SS = 4  # supersampling per axis, for smooth edges


def coverage(size: int, x: int, y: int, inside) -> float:
    hits = 0
    for sy in range(SS):
        for sx in range(SS):
            if inside((x + (sx + 0.5) / SS) / size, (y + (sy + 0.5) / SS) / size):
                hits += 1
    return hits / (SS * SS)


def in_rounded_square(u: float, v: float, r: float = 0.22, pad: float = 0.02) -> bool:
    lo, hi = pad, 1 - pad
    if not (lo <= u <= hi and lo <= v <= hi):
        return False
    cx = min(max(u, lo + r), hi - r)
    cy = min(max(v, lo + r), hi - r)
    return (u - cx) ** 2 + (v - cy) ** 2 <= r * r


def in_triangle(u: float, v: float) -> bool:
    # play triangle, optically centred: points (0.38,0.27), (0.38,0.73), (0.75,0.5)
    ax, ay, bx, by, cx, cy = 0.38, 0.27, 0.38, 0.73, 0.75, 0.50

    def side(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)
    d1, d2, d3 = side(ax, ay, bx, by, u, v), side(bx, by, cx, cy, u, v), side(cx, cy, ax, ay, u, v)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def in_stop(u: float, v: float) -> bool:
    return 0.33 <= u <= 0.67 and 0.33 <= v <= 0.67


def png(size: int, mark=in_triangle) -> bytes:
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            a = coverage(size, x, y, in_rounded_square)
            w = coverage(size, x, y, mark)
            rgb = [round(c * (1 - w) + 255 * w) for c in BLUE]
            row += bytes(rgb + [round(255 * a)])
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def write_ico(name: str, mark) -> None:
    images = [png(s, mark) for s in SIZES]
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for s, img in zip(SIZES, images):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), offset + len(data))
        data += img
    out = Path(__file__).with_name(name)
    out.write_bytes(head + entries + data)
    print(f"{out} ({out.stat().st_size:,} bytes)")


def main() -> None:
    write_ico("ai-demo.ico", in_triangle)
    write_ico("ai-demo-stop.ico", in_stop)


if __name__ == "__main__":
    main()
