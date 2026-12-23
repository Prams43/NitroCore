"""Crisp 4x supersampled Lucide-style vector icons for NitroCore v4.0.

Replaces all platform-dependent emojis with consistent-stroke, token-colored
anti-aliased icons rendered on demand via Pillow and cached as Tk PhotoImages.
"""

from __future__ import annotations

import math
from typing import Dict, Tuple

from PIL import Image, ImageDraw, ImageTk


def _hex_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


class IconLibrary:
    """Generates and caches anti-aliased stroke icons at any size & token color."""

    def __init__(self) -> None:
        self._cache: Dict[Tuple[str, str, int, float], ImageTk.PhotoImage] = {}

    def get(self, name: str, color: str, size: int = 16, stroke: float = 1.7) -> ImageTk.PhotoImage:
        key = (name, color, size, stroke)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        scale = 4
        dim = size * scale
        img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        col = _hex_rgba(color)
        w = max(2, int(round(stroke * scale)))

        def pt(x: float, y: float) -> Tuple[float, float]:
            # Normalized 0..24 Lucide coordinate space -> pixel space
            return (x / 24.0 * dim, y / 24.0 * dim)

        def line(x1: float, y1: float, x2: float, y2: float, width: int = w) -> None:
            d.line([pt(x1, y1), pt(x2, y2)], fill=col, width=width, joint="curve")
            r = width * 0.45
            for cx, cy in (pt(x1, y1), pt(x2, y2)):
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)

        def poly(points, close: bool = False, width: int = w) -> None:
            pts = [pt(x, y) for x, y in points]
            if close:
                pts.append(pts[0])
            for i in range(len(pts) - 1):
                d.line([pts[i], pts[i + 1]], fill=col, width=width)
                r = width * 0.46
                for cx, cy in (pts[i], pts[i + 1]):
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)

        def rect(x1: float, y1: float, x2: float, y2: float, rad: float = 2.0) -> None:
            p1, p2 = pt(x1, y1), pt(x2, y2)
            d.rounded_rectangle((p1[0], p1[1], p2[0], p2[1]), radius=rad / 24.0 * dim, outline=col, width=w)

        def circle(cx: float, cy: float, r: float, fill_in: bool = False) -> None:
            px, py = pt(cx, cy)
            pr = r / 24.0 * dim
            if fill_in:
                d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=col)
            else:
                d.ellipse((px - pr, py - pr, px + pr, py + pr), outline=col, width=w)

        if name == "bolt":
            poly([(13, 2), (4, 14), (12, 14), (11, 22), (20, 10), (12, 10)], close=True)
        elif name == "play":
            poly([(7, 4.5), (19.5, 12), (7, 19.5)], close=True)
        elif name == "stop":
            rect(6, 6, 18, 18, rad=2.2)
        elif name == "activity":
            poly([(2.5, 12), (6.5, 12), (9.5, 4.5), (14.5, 19.5), (17.5, 12), (21.5, 12)])
        elif name == "grid":
            rect(3, 3, 10.5, 10.5, rad=1.8)
            rect(13.5, 3, 21, 10.5, rad=1.8)
            rect(3, 13.5, 10.5, 21, rad=1.8)
            rect(13.5, 13.5, 21, 21, rad=1.8)
        elif name == "sliders":
            line(4, 20, 4, 14)
            line(4, 10, 4, 4)
            line(12, 20, 12, 12)
            line(12, 8, 12, 4)
            line(20, 20, 20, 16)
            line(20, 12, 20, 4)
            line(2, 14, 6, 14)
            line(10, 8, 14, 8)
            line(18, 16, 22, 16)
        elif name == "cpu":
            rect(6, 6, 18, 18, rad=2.0)
            rect(9.5, 9.5, 14.5, 14.5, rad=1.0)
            for p in (9, 15):
                line(p, 2.5, p, 6)
                line(p, 18, p, 21.5)
                line(2.5, p, 6, p)
                line(18, p, 21.5, p)
        elif name == "smartphone":
            rect(6, 2.5, 18, 21.5, rad=2.5)
            circle(12, 18, 0.9, fill_in=True)
        elif name == "terminal":
            rect(3, 4, 21, 20, rad=2.2)
            poly([(7, 9.5), (10.5, 12.5), (7, 15.5)])
            line(12.5, 15.5, 17, 15.5)
        elif name == "refresh":
            # Smooth 280 deg arc + arrowhead
            pts = []
            for deg in range(-40, 250, 14):
                rad = math.radians(deg)
                pts.append((12 + 7.5 * math.cos(rad), 12 + 7.5 * math.sin(rad)))
            poly(pts)
            poly([(19.5, 4.5), (19.5, 9.2), (14.8, 9.2)])
        elif name == "rotate-ccw":
            pts = []
            for deg in range(220, -65, -14):
                rad = math.radians(deg)
                pts.append((12 + 7.5 * math.cos(rad), 12 + 7.5 * math.sin(rad)))
            poly(pts)
            poly([(4.5, 4.5), (4.5, 9.5), (9.5, 9.5)])
        elif name == "shield":
            poly([(12, 2.5), (19.5, 5.5), (19.5, 11.5), (17.5, 16.5), (12, 21.5), (6.5, 16.5), (4.5, 11.5), (4.5, 5.5)], close=True)
            poly([(8.8, 12.2), (11.1, 14.5), (15.4, 9.8)])
        elif name == "layers":
            poly([(12, 3), (21, 7.8), (12, 12.5), (3, 7.8)], close=True)
            poly([(3, 12.2), (12, 16.8), (21, 12.2)])
            poly([(3, 16.2), (12, 20.8), (21, 16.2)])
        elif name == "gauge":
            pts = []
            for deg in range(150, 395, 12):
                rad = math.radians(deg)
                pts.append((12 + 8.5 * math.cos(rad), 13.5 + 8.5 * math.sin(rad)))
            poly(pts)
            line(12, 13.5, 16.8, 8.7)
            circle(12, 13.5, 1.4, fill_in=True)
        elif name == "trash":
            line(4, 6.5, 20, 6.5)
            poly([(9, 6.5), (9, 4), (15, 4), (15, 6.5)])
            poly([(6, 6.5), (7, 20), (17, 20), (18, 6.5)])
            line(10, 10.5, 10, 16.5)
            line(14, 10.5, 14, 16.5)
        elif name == "check":
            poly([(4.5, 12.5), (9.5, 17.5), (19.5, 7.2)])
        elif name == "sliders-h":
            line(3, 7, 21, 7)
            line(3, 17, 21, 17)
            circle(9, 7, 2.3, fill_in=True)
            circle(15, 17, 2.3, fill_in=True)
        elif name == "external":
            poly([(14, 4), (20, 4), (20, 10)])
            line(11, 13, 20, 4)
            poly([(18, 13.5), (18, 19.5), (4.5, 19.5), (4.5, 6), (10.5, 6)])
        elif name == "arrow-right":
            line(5, 12, 19, 12)
            poly([(13, 6), (19, 12), (13, 18)])
        elif name == "zap-ring":
            circle(12, 12, 8.5)
            poly([(13, 7), (9.5, 12.5), (12.5, 12.5), (11, 17), (14.8, 11.5), (11.8, 11.5)], close=True)
        else:
            circle(12, 12, 7.5)

        out = img.resize((size, size), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(out)
        self._cache[key] = photo
        return photo
