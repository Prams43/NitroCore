"""High-craft anti-aliased vector widgets for ShotBoost Console (PIL + Tkinter)."""

from __future__ import annotations

import ctypes
import math
import tkinter as tk
from collections import deque
from typing import Callable, Deque, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageTk


# Obsidian Matte Palette (Original ShotBoost Design System)
C_BG = "#080A0F"          # Deep obsidian canvas
C_SIDEBAR = "#0A0D13"     # Slightly lifted navigation rail
C_CARD = "#0F131B"        # Primary elevated card surface
C_CARD_ALT = "#131823"    # Nested/hover surface
C_BORDER = "#1C2331"      # Hairline 1px border
C_BORDER_HI = "#2B364B"   # Hover/active border

C_ACCENT = "#38BDF8"      # Signature Ice Cyan (distinct from pure monochrome)
C_ACCENT_DIM = "#0F293A"  # Cyan tint surface
C_EMERALD = "#10B981"     # Safe / active / optimal
C_EMERALD_DIM = "#0C271E"
C_AMBER = "#F59E0B"       # Warning / thermal notice
C_CRIMSON = "#F43F5E"     # Alert / hot throttle / danger
C_TEXT = "#F1F5F9"        # Crisp primary white
C_TEXT_SUB = "#94A3B8"    # Secondary slate
C_TEXT_MUTED = "#526077"  # Hairline captions / metadata


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex_to_colorref(h: str) -> int:
    r, g, b = _hex_to_rgb(h)
    return (b << 16) | (g << 8) | r


def apply_dark_dwm_chrome(root: tk.Tk) -> None:
    """Blends Windows 11 native title bar & border seamlessly into the obsidian canvas."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        cap = ctypes.c_int(_hex_to_colorref(C_BG))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
        brd = ctypes.c_int(_hex_to_colorref(C_BORDER))
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(brd), ctypes.sizeof(brd))
    except Exception:
        pass


def make_brand_logo(size: int = 34) -> ImageTk.PhotoImage:
    """Renders an original geometric ShotBoost hexagon emblem (4x supersampled)."""
    s = 4
    W = size * s
    img = Image.new("RGBA", (W, W), (*_hex_to_rgb(C_SIDEBAR), 255))
    d = ImageDraw.Draw(img)
    cx, cy = W / 2, W / 2
    r = W * 0.42
    pts = []
    for i in range(6):
        ang = math.radians(60 * i - 90)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    d.polygon(pts, fill=(14, 21, 32, 255), outline=(56, 189, 248, 220))
    for i in range(6):
        p1, p2 = pts[i], pts[(i + 1) % 6]
        d.line([p1, p2], fill=(56, 189, 248, 210), width=max(2, s))
    # Crisp angular 'S' / bolt monogram inside the hexagon
    s_pts = [
        (cx + r * 0.34, cy - r * 0.30),
        (cx - r * 0.24, cy - r * 0.30),
        (cx - r * 0.34, cy - r * 0.04),
        (cx + r * 0.34, cy + r * 0.04),
        (cx + r * 0.24, cy + r * 0.30),
        (cx - r * 0.34, cy + r * 0.30),
    ]
    d.line(s_pts, fill=(241, 245, 249, 255), width=max(3, int(s * 1.35)), joint="curve")
    # Small cyan accent spark at top-right vertex
    d.ellipse((cx + r * 0.24, cy - r * 0.40, cx + r * 0.44, cy - r * 0.20), fill=(56, 189, 248, 255))
    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


class AmbientFieldAnimator:
    """Interactive drifting constellation particle field at the deepest canvas z-layer.

    Features:
    - Smooth floating nodes and faint hairline links between nearby particles.
    - Interactive cursor web: when the mouse hovers the canvas, nearby nodes connect
      to the cursor with luminous cyan lines and gently orbit around the pointer.
    - Pure in-place Canvas coords() updates (zero PIL allocation per frame, <0.5% CPU).
    """

    def __init__(
        self,
        canvas: tk.Canvas,
        bg_hex: str = C_BG,
        node_count: int = 24,
        max_link_dist: float = 135.0,
        speed: float = 0.35,
        cursor_radius: float = 145.0,
        bounds_frac: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    ) -> None:
        self.canvas = canvas
        self._bg_hex = bg_hex
        self._node_count = node_count
        self._max_link_dist = max_link_dist
        self._speed = speed
        self._cursor_radius = cursor_radius
        self._bounds_frac = bounds_frac  # (x0_frac, y0_frac, x1_frac, y1_frac)
        self._running = False
        self._after_id: Optional[str] = None
        # [x, y, vx, vy, base_vx, base_vy, radius, is_cyan]
        self._nodes: List[List[float]] = []
        self._dot_ids: List[int] = []
        self._line_ids: List[int] = []
        self._cursor_line_ids: List[int] = []
        self._initialized = False
        self._last_box: Tuple[float, float, float, float] = (0.0, 0.0, 400.0, 200.0)

        # Ripple state on click: [x, y, progress 0..1]
        self._ripple: Optional[List[float]] = None

        # Pre-allocate dot & link line pool at the very back ("ambient_bg")
        for i in range(node_count):
            is_cyan = (i % 3 == 0)
            col = "#2E7496" if is_cyan else "#253042"
            did = canvas.create_oval(0, 0, 0, 0, fill=col, outline="", tags="ambient_bg")
            self._dot_ids.append(did)
        for _ in range(node_count * 2):
            lid = canvas.create_line(0, 0, 0, 0, fill=bg_hex, width=1, state="hidden", tags="ambient_bg")
            self._line_ids.append(lid)
        for _ in range(min(node_count, 14)):
            clid = canvas.create_line(0, 0, 0, 0, fill=C_ACCENT, width=1, state="hidden", tags="ambient_bg")
            self._cursor_line_ids.append(clid)

        self._cursor_halo = canvas.create_oval(0, 0, 0, 0, outline="#1C465E", width=1, state="hidden", tags="ambient_bg")
        self._cursor_dot = canvas.create_oval(0, 0, 0, 0, fill=C_ACCENT, outline="", state="hidden", tags="ambient_bg")
        self._ripple_ring = canvas.create_oval(0, 0, 0, 0, outline=C_ACCENT, width=1, state="hidden", tags="ambient_bg")

        canvas.bind("<Button-1>", self._on_click, add="+")
        canvas.tag_lower("ambient_bg")

    def _zone_box(self, w: float, h: float) -> Tuple[float, float, float, float]:
        x0f, y0f, x1f, y1f = self._bounds_frac
        return (w * x0f, h * y0f, w * x1f, h * y1f)

    def _on_click(self, event) -> None:
        try:
            cx = float(self.canvas.canvasx(event.x))
            cy = float(self.canvas.canvasy(event.y))
            bx0, by0, bx1, by1 = self._last_box
            if bx0 <= cx <= bx1 and by0 <= cy <= by1:
                self._ripple = [cx, cy, 0.0]
        except Exception:
            pass

    def _seed(self, bx0: float, by0: float, bx1: float, by1: float) -> None:
        self._nodes.clear()
        seed = 1337 + int(self._node_count * 31)

        def _rand() -> float:
            nonlocal seed
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            return seed / 4294967296.0

        bw = max(40.0, bx1 - bx0)
        bh = max(40.0, by1 - by0)
        for i in range(self._node_count):
            x = bx0 + _rand() * bw
            y = by0 + _rand() * bh
            ang = _rand() * 2.0 * math.pi
            spd = self._speed * (0.45 + 0.85 * _rand())
            vx, vy = math.cos(ang) * spd, math.sin(ang) * spd
            rad = 2.0 if (i % 3 == 0) else 1.4
            self._nodes.append([x, y, vx, vy, vx, vy, rad, 1.0 if (i % 3 == 0) else 0.0])
        self._initialized = True

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._tick()

    def stop(self) -> None:
        self._running = False
        if self._after_id:
            try:
                self.canvas.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    @staticmethod
    def _blend_hex(hex_a: str, hex_b: str, t: float) -> str:
        t = max(0.0, min(1.0, t))
        ra, ga, ba = _hex_to_rgb(hex_a)
        rb, gb, bb = _hex_to_rgb(hex_b)
        r = int(ra + (rb - ra) * t)
        g = int(ga + (gb - ga) * t)
        b = int(ba + (bb - ba) * t)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _get_cursor_pos(self, bx0: float, by0: float, bx1: float, by1: float) -> Optional[Tuple[float, float]]:
        try:
            if not self.canvas.winfo_viewable():
                return None
            px = float(self.canvas.canvasx(self.canvas.winfo_pointerx() - self.canvas.winfo_rootx()))
            py = float(self.canvas.canvasy(self.canvas.winfo_pointery() - self.canvas.winfo_rooty()))
            if bx0 <= px <= bx1 and by0 <= py <= by1:
                return px, py
        except Exception:
            pass
        return None

    def _tick(self) -> None:
        if not self._running:
            return
        w = max(float(self.canvas.winfo_width()), 320.0)
        h = max(float(self.canvas.winfo_height()), 120.0)
        bx0, by0, bx1, by1 = self._zone_box(w, h)
        self._last_box = (bx0, by0, bx1, by1)

        if not self._initialized:
            self._seed(bx0, by0, bx1, by1)

        cursor = self._get_cursor_pos(bx0, by0, bx1, by1)
        cr = self._cursor_radius
        cr2 = cr * cr

        # Advance particles strictly inside the dedicated ornament zone (smooth soft bounce)
        cursor_hits: List[Tuple[float, int]] = []
        for idx, n in enumerate(self._nodes):
            n[2] += (n[4] - n[2]) * 0.04
            n[3] += (n[5] - n[3]) * 0.04

            bright = False
            if cursor is not None:
                dx = cursor[0] - n[0]
                dy = cursor[1] - n[1]
                d2 = dx * dx + dy * dy
                if d2 < cr2 and d2 > 0.01:
                    dist = math.sqrt(d2)
                    nx, ny = dx / dist, dy / dist
                    if dist < 34.0:
                        push = (1.0 - dist / 34.0) * 0.22
                        n[2] -= nx * push
                        n[3] -= ny * push
                    else:
                        pull = (1.0 - dist / cr) * 0.055
                        n[2] += nx * pull
                        n[3] += ny * pull
                    cursor_hits.append((dist, idx))
                    bright = True

            spd2 = n[2] * n[2] + n[3] * n[3]
            if spd2 > 3.0:
                scale = math.sqrt(3.0 / spd2)
                n[2] *= scale
                n[3] *= scale

            n[0] += n[2]
            n[1] += n[3]

            # Keep particles cleanly inside ornament zone bounds (zero bleed onto buttons!)
            if n[0] < bx0 + 4:
                n[0] = bx0 + 4
                n[2] = abs(n[2])
                n[4] = abs(n[4])
            elif n[0] > bx1 - 4:
                n[0] = bx1 - 4
                n[2] = -abs(n[2])
                n[4] = -abs(n[4])
            if n[1] < by0 + 4:
                n[1] = by0 + 4
                n[3] = abs(n[3])
                n[5] = abs(n[5])
            elif n[1] > by1 - 4:
                n[1] = by1 - 4
                n[3] = -abs(n[3])
                n[5] = -abs(n[5])

            r = n[6] + (0.7 if bright else 0.0)
            self.canvas.coords(self._dot_ids[idx], n[0] - r, n[1] - r, n[0] + r, n[1] + r)
            dot_col = C_ACCENT if bright else ("#2E7496" if n[7] else "#253042")
            self.canvas.itemconfigure(self._dot_ids[idx], fill=dot_col)

        # Particle-to-particle hairlines
        max_d = self._max_link_dist
        max_d2 = max_d * max_d
        used_lines = 0
        n_len = len(self._nodes)
        line_cap = len(self._line_ids)

        for i in range(n_len):
            if used_lines >= line_cap:
                break
            x1, y1 = self._nodes[i][0], self._nodes[i][1]
            for j in range(i + 1, n_len):
                if used_lines >= line_cap:
                    break
                dx = self._nodes[j][0] - x1
                if abs(dx) > max_d:
                    continue
                dy = self._nodes[j][1] - y1
                if abs(dy) > max_d:
                    continue
                d2 = dx * dx + dy * dy
                if d2 < max_d2:
                    dist = math.sqrt(d2)
                    strength = 1.0 - (dist / max_d)
                    base_col = "#24546E" if (self._nodes[i][7] or self._nodes[j][7]) else "#1F293B"
                    col = self._blend_hex(self._bg_hex, base_col, strength * 0.85)
                    lid = self._line_ids[used_lines]
                    self.canvas.coords(lid, x1, y1, self._nodes[j][0], self._nodes[j][1])
                    self.canvas.itemconfigure(lid, fill=col, state="normal")
                    used_lines += 1

        for k in range(used_lines, line_cap):
            self.canvas.itemconfigure(self._line_ids[k], state="hidden")

        # Interactive cursor web lines + subtle halo
        if cursor is not None:
            mx, my = cursor
            self.canvas.coords(self._cursor_halo, mx - 18, my - 18, mx + 18, my + 18)
            self.canvas.coords(self._cursor_dot, mx - 2.2, my - 2.2, mx + 2.2, my + 2.2)
            self.canvas.itemconfigure(self._cursor_halo, state="normal")
            self.canvas.itemconfigure(self._cursor_dot, state="normal")

            cursor_hits.sort(key=lambda t: t[0])
            c_used = 0
            for dist, idx in cursor_hits[: len(self._cursor_line_ids)]:
                strength = 1.0 - (dist / cr)
                col = self._blend_hex(self._bg_hex, C_ACCENT, strength * 0.90)
                clid = self._cursor_line_ids[c_used]
                self.canvas.coords(clid, mx, my, self._nodes[idx][0], self._nodes[idx][1])
                self.canvas.itemconfigure(clid, fill=col, state="normal")
                c_used += 1
            for k in range(c_used, len(self._cursor_line_ids)):
                self.canvas.itemconfigure(self._cursor_line_ids[k], state="hidden")
        else:
            self.canvas.itemconfigure(self._cursor_halo, state="hidden")
            self.canvas.itemconfigure(self._cursor_dot, state="hidden")
            for clid in self._cursor_line_ids:
                self.canvas.itemconfigure(clid, state="hidden")

        # Optional click ripple expansion
        if self._ripple is not None:
            rx, ry, prog = self._ripple
            prog += 0.055
            if prog >= 1.0:
                self._ripple = None
                self.canvas.itemconfigure(self._ripple_ring, state="hidden")
            else:
                self._ripple[2] = prog
                rr = 8.0 + prog * 110.0
                col = self._blend_hex(C_ACCENT, self._bg_hex, prog ** 0.75)
                self.canvas.coords(self._ripple_ring, rx - rr, ry - rr, rx + rr, ry + rr)
                self.canvas.itemconfigure(self._ripple_ring, outline=col, state="normal")

        self.canvas.tag_lower("ambient_bg")
        self._after_id = self.canvas.after(33, self._tick)


class RingGaugeWidget(tk.Label):
    """4x supersampled anti-aliased circular gauge (CPU load + GHz / temp sublabel)."""

    def __init__(self, parent: tk.Widget, size: int = 166, bg: str = C_CARD) -> None:
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self._size = size
        self._bg_rgb = _hex_to_rgb(bg)
        self._photo: Optional[ImageTk.PhotoImage] = None
        self.update_value(0.0, "CPU", "-- GHz · --°C", C_ACCENT)

    def update_value(
        self,
        percent: float,
        unit: str = "CPU",
        subtext: str = "",
        accent_hex: str = C_ACCENT,
    ) -> None:
        pct = max(0.0, min(100.0, percent))
        s = 3
        W = self._size * s
        img = Image.new("RGBA", (W, W), (*self._bg_rgb, 255))
        d = ImageDraw.Draw(img)

        cx, cy = W / 2, W / 2
        r_outer = W * 0.45
        r_arc = W * 0.39
        start_deg = 135
        sweep_total = 270

        # Subtle outer tick marks (36 ticks around 270 deg)
        for i in range(37):
            deg = start_deg + (sweep_total * i / 36.0)
            rad = math.radians(deg)
            t_len = 7 * s if i % 6 == 0 else 4 * s
            x1 = cx + (r_outer - t_len) * math.cos(rad)
            y1 = cy + (r_outer - t_len) * math.sin(rad)
            x2 = cx + r_outer * math.cos(rad)
            y2 = cy + r_outer * math.sin(rad)
            tick_col = (60, 74, 98, 200) if i % 6 == 0 else (38, 48, 66, 160)
            d.line([(x1, y1), (x2, y2)], fill=tick_col, width=max(2, s // 2))

        # Track arc
        bbox = (cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc)
        d.arc(bbox, start=start_deg, end=start_deg + sweep_total, fill=(28, 36, 52, 255), width=6 * s)

        # Active glowing arc
        if pct > 0.5:
            acc_rgb = _hex_to_rgb(accent_hex)
            end_deg = start_deg + sweep_total * (pct / 100.0)
            # Soft outer glow pass
            d.arc(bbox, start=start_deg, end=end_deg, fill=(*acc_rgb, 60), width=11 * s)
            # Crisp main arc
            d.arc(bbox, start=start_deg, end=end_deg, fill=(*acc_rgb, 255), width=6 * s)
            # Leading dot
            end_rad = math.radians(end_deg)
            ex = cx + r_arc * math.cos(end_rad)
            ey = cy + r_arc * math.sin(end_rad)
            dr = 4.5 * s
            d.ellipse((ex - dr, ey - dr, ex + dr, ey + dr), fill=(241, 245, 249, 255))

        img = img.resize((self._size, self._size), Image.Resampling.LANCZOS)
        # Overlay crisp Tkinter text via Canvas? Even cleaner: draw directly on a Canvas!
        self._photo = ImageTk.PhotoImage(img)
        self.configure(image=self._photo)


class RingGaugeCard(tk.Canvas):
    """Combines anti-aliased PIL ring with razor-sharp native ClearType typography."""

    def __init__(self, parent: tk.Widget, size: int = 166, bg: str = C_CARD) -> None:
        super().__init__(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        self._size = size
        self._bg_rgb = _hex_to_rgb(bg)
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._img_id = self.create_image(size // 2, size // 2)
        self._val_id = self.create_text(size // 2, size // 2 - 8, text="0%", fill=C_TEXT, font=("Segoe UI Semibold", 22))
        self._unit_id = self.create_text(size // 2, size // 2 + 16, text="CPU LOAD", fill=C_TEXT_MUTED, font=("Segoe UI Semibold", 7))
        self._sub_id = self.create_text(size // 2, size - 16, text="-- GHz · --°C", fill=C_TEXT_SUB, font=("Consolas", 8))
        self.update_value(0.0, "CPU LOAD", "-- GHz · --°C", C_ACCENT)

    def update_value(
        self,
        percent: float,
        unit: str = "CPU LOAD",
        subtext: str = "",
        accent_hex: str = C_ACCENT,
        center_text: Optional[str] = None,
    ) -> None:
        pct = max(0.0, min(100.0, percent))
        s = 3
        W = self._size * s
        img = Image.new("RGBA", (W, W), (*self._bg_rgb, 255))
        d = ImageDraw.Draw(img)

        cx, cy = W / 2, W / 2
        r_outer = W * 0.45
        r_arc = W * 0.38
        start_deg = 135
        sweep_total = 270

        for i in range(37):
            deg = start_deg + (sweep_total * i / 36.0)
            rad = math.radians(deg)
            t_len = 6 * s if i % 6 == 0 else 3.5 * s
            x1 = cx + (r_outer - t_len) * math.cos(rad)
            y1 = cy + (r_outer - t_len) * math.sin(rad)
            x2 = cx + r_outer * math.cos(rad)
            y2 = cy + r_outer * math.sin(rad)
            tick_col = (64, 80, 106, 210) if i % 6 == 0 else (36, 46, 64, 150)
            d.line([(x1, y1), (x2, y2)], fill=tick_col, width=max(2, s // 2))

        bbox = (cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc)
        d.arc(bbox, start=start_deg, end=start_deg + sweep_total, fill=(26, 34, 49, 255), width=5 * s)

        if pct > 0.5:
            acc_rgb = _hex_to_rgb(accent_hex)
            end_deg = start_deg + sweep_total * (pct / 100.0)
            d.arc(bbox, start=start_deg, end=end_deg, fill=(*acc_rgb, 55), width=10 * s)
            d.arc(bbox, start=start_deg, end=end_deg, fill=(*acc_rgb, 255), width=5 * s)
            end_rad = math.radians(end_deg)
            ex = cx + r_arc * math.cos(end_rad)
            ey = cy + r_arc * math.sin(end_rad)
            dr = 4.2 * s
            d.ellipse((ex - dr, ey - dr, ex + dr, ey + dr), fill=(241, 245, 249, 255))

        img = img.resize((self._size, self._size), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.itemconfigure(self._img_id, image=self._photo)
        self.itemconfigure(self._val_id, text=center_text if center_text is not None else f"{pct:.0f}%")
        self.itemconfigure(self._unit_id, text=unit)
        self.itemconfigure(self._sub_id, text=subtext, fill=accent_hex if "°C" in subtext and accent_hex != C_ACCENT else C_TEXT_SUB)


class AreaPulseChart(tk.Canvas):
    """Smooth anti-aliased area sparkline chart with real alpha vertical gradient fill."""

    def __init__(
        self,
        parent: tk.Widget,
        height: int = 210,
        maxlen: int = 60,
        bg: str = C_CARD,
    ) -> None:
        super().__init__(parent, height=height, bg=bg, bd=0, highlightthickness=0)
        self._bg_rgb = _hex_to_rgb(bg)
        self._primary: Deque[float] = deque(maxlen=maxlen)
        self._secondary: Deque[float] = deque(maxlen=maxlen)
        self._max_y = 100.0
        self._primary_color = C_ACCENT
        self._secondary_color = "#64748B"
        self._unit_suffix = "%"
        self._empty_msg = "Sampling live telemetry..."
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._img_id = self.create_image(0, 0, anchor="nw")
        self.bind("<Configure>", lambda _e: self.redraw())

    def configure_series(
        self,
        max_y: float = 100.0,
        primary_color: str = C_ACCENT,
        secondary_color: str = "#64748B",
        unit_suffix: str = "%",
        empty_msg: str = "Sampling live telemetry...",
    ) -> None:
        self._max_y = max(10.0, max_y)
        self._primary_color = primary_color
        self._secondary_color = secondary_color
        self._unit_suffix = unit_suffix
        self._empty_msg = empty_msg
        self.redraw()

    def push(self, primary_val: float, secondary_val: Optional[float] = None) -> None:
        self._primary.append(max(0.0, primary_val))
        if secondary_val is not None:
            self._secondary.append(max(0.0, secondary_val))
        self.redraw()

    def clear(self) -> None:
        self._primary.clear()
        self._secondary.clear()
        self.redraw()

    def redraw(self) -> None:
        w = max(self.winfo_width(), 360)
        h = max(self.winfo_height(), 160)
        pad_l, pad_r, pad_t, pad_b = 40, 12, 14, 24
        pw = max(20, w - pad_l - pad_r)
        ph = max(20, h - pad_t - pad_b)

        s = 2  # 2x supersample for buttery anti-aliased lines
        W, H = w * s, h * s
        img = Image.new("RGBA", (W, H), (*self._bg_rgb, 255))
        d = ImageDraw.Draw(img)

        max_y = max(self._max_y, max(self._primary, default=0.0) * 1.12)

        # Horizontal hairline grid
        for frac in (0.0, 0.33, 0.66, 1.0):
            y = int((pad_t + ph * (1.0 - frac)) * s)
            d.line([(pad_l * s, y), ((w - pad_r) * s, y)], fill=(28, 36, 52, 160), width=1)

        def _build_pts(series: Deque[float]) -> List[Tuple[float, float]]:
            if len(series) < 2:
                return []
            step = (pw * s) / max(1, series.maxlen - 1)
            start_x = pad_l * s + (series.maxlen - len(series)) * step
            pts = []
            for idx, val in enumerate(series):
                x = start_x + idx * step
                y = (pad_t + ph * (1.0 - min(val, max_y) / max_y)) * s
                pts.append((x, y))
            return pts

        # Secondary subtle dashed/thin curve (e.g. RAM % or 1% Low)
        sec_pts = _build_pts(self._secondary)
        if len(sec_pts) >= 2:
            sr, sg, sb = _hex_to_rgb(self._secondary_color)
            d.line(sec_pts, fill=(sr, sg, sb, 130), width=max(2, s))

        # Primary gradient-filled area + luminous line
        pri_pts = _build_pts(self._primary)
        if len(pri_pts) >= 2:
            pr, pg, pb = _hex_to_rgb(self._primary_color)
            # Build alpha gradient mask for polygon fill
            grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(grad)
            top_y = int(min(p[1] for p in pri_pts))
            bot_y = int((pad_t + ph) * s)
            span = max(1, bot_y - top_y)
            for y_row in range(top_y, bot_y + 1, 2):
                t = 1.0 - (y_row - top_y) / span
                alpha = int(78 * (t ** 1.4))
                gd.line([(pad_l * s, y_row), ((w - pad_r) * s, y_row)], fill=(pr, pg, pb, alpha), width=2)

            mask = Image.new("L", (W, H), 0)
            md = ImageDraw.Draw(mask)
            poly = [(pri_pts[0][0], bot_y)] + pri_pts + [(pri_pts[-1][0], bot_y)]
            md.polygon(poly, fill=255)
            img.paste(grad, (0, 0), mask)

            # Soft glow stroke + crisp core line
            d = ImageDraw.Draw(img)
            d.line(pri_pts, fill=(pr, pg, pb, 75), width=max(5, s * 3), joint="curve")
            d.line(pri_pts, fill=(pr, pg, pb, 255), width=max(2, int(s * 1.3)), joint="curve")
            # Bright terminal dot
            lx, ly = pri_pts[-1]
            dr = 3.5 * s
            d.ellipse((lx - dr, ly - dr, lx + dr, ly + dr), fill=(241, 245, 249, 255), outline=(pr, pg, pb, 255))

        img = img.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.delete("overlay")
        self.itemconfigure(self._img_id, image=self._photo)

        # Crisp ClearType axis labels on Canvas
        for frac in (0.0, 0.33, 0.66, 1.0):
            y = pad_t + ph * (1.0 - frac)
            lbl = f"{int(round(max_y * frac))}"
            self.create_text(pad_l - 8, y, text=lbl, anchor="e", fill=C_TEXT_MUTED, font=("Consolas", 8), tags="overlay")

        self.create_text(pad_l, h - 8, text="60 s", anchor="w", fill=C_TEXT_MUTED, font=("Consolas", 8), tags="overlay")
        self.create_text(w - pad_r, h - 8, text="now", anchor="e", fill=C_TEXT_MUTED, font=("Consolas", 8), tags="overlay")

        if len(self._primary) < 2:
            self.create_text(
                pad_l + pw / 2,
                pad_t + ph / 2,
                text=self._empty_msg,
                fill=C_TEXT_MUTED,
                font=("Segoe UI", 9),
                tags="overlay",
            )


class CoreMapWidget(tk.Canvas):
    """Visual map of P-Cores vs E-Cores with active pinned affinity highlighting."""

    def __init__(self, parent: tk.Widget, height: int = 82, bg: str = C_CARD) -> None:
        super().__init__(parent, height=height, bg=bg, bd=0, highlightthickness=0)
        self._p_threads = 12
        self._e_threads = 8
        self._active_mask = 0x0FFF
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_topology(self, p_threads: int, e_threads: int, active_mask: int) -> None:
        self._p_threads = max(1, p_threads)
        self._e_threads = max(0, e_threads)
        self._active_mask = active_mask
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 420)
        total = self._p_threads + self._e_threads
        gap = 5
        box_w = max(24, min(42, (w - gap * (total - 1) - 8) // max(1, total)))
        y0, y1 = 22, 58

        self.create_text(2, 8, text=f"P-CORES ({self._p_threads}T)", anchor="w", fill=C_ACCENT, font=("Consolas", 8, "bold"))
        if self._e_threads > 0:
            ex = self._p_threads * (box_w + gap) + 4
            self.create_text(ex, 8, text=f"E-CORES ({self._e_threads}T)", anchor="w", fill=C_TEXT_MUTED, font=("Consolas", 8))

        for i in range(total):
            x0 = 2 + i * (box_w + gap) + (4 if i >= self._p_threads else 0)
            x1 = x0 + box_w
            is_p = i < self._p_threads
            pinned = bool(self._active_mask & (1 << i))
            if pinned and is_p:
                fill, outline, fg = C_ACCENT_DIM, C_ACCENT, C_TEXT
            elif pinned:
                fill, outline, fg = "#262218", C_AMBER, C_AMBER
            else:
                fill, outline, fg = "#0B0E14", C_BORDER, C_TEXT_MUTED
            self.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=1)
            self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=f"T{i}", fill=fg, font=("Consolas", 8, "bold" if pinned else "normal"))

        self.create_text(
            2,
            72,
            text=f"Active Affinity Mask: 0x{self._active_mask:X}  •  Cyan = P-Core Pinned  •  Dim = Isolated (Zero E-Core Spillover)",
            anchor="w",
            fill=C_TEXT_MUTED,
            font=("Segoe UI", 8),
        )


class ToggleSwitch(tk.Canvas):
    """Crisp anti-aliased pill toggle switch replacing legacy Tk checkboxes."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.BooleanVar,
        command: Optional[Callable[[], None]] = None,
        bg: str = C_CARD,
    ) -> None:
        super().__init__(parent, width=40, height=22, bg=bg, bd=0, highlightthickness=0, cursor="hand2")
        self._var = variable
        self._cmd = command
        self._bg_rgb = _hex_to_rgb(bg)
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._img_id = self.create_image(0, 0, anchor="nw")
        self.bind("<Button-1>", self._toggle)
        self._var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _e=None) -> None:
        self._var.set(not self._var.get())
        if self._cmd:
            self._cmd()

    def _draw(self) -> None:
        on = bool(self._var.get())
        w, h, s = 40, 22, 3
        W, H = w * s, h * s
        img = Image.new("RGBA", (W, H), (*self._bg_rgb, 255))
        d = ImageDraw.Draw(img)
        track_col = (*_hex_to_rgb(C_ACCENT), 255) if on else (28, 36, 52, 255)
        border_col = (*_hex_to_rgb(C_ACCENT), 255) if on else (48, 60, 82, 255)
        d.rounded_rectangle((s, s, W - s, H - s), radius=(H - 2 * s) // 2, fill=track_col, outline=border_col, width=s)
        pad = 3 * s
        kd = H - 2 * pad
        kx = (W - pad - kd) if on else pad
        knob_col = (8, 12, 18, 255) if on else (148, 163, 184, 255)
        d.ellipse((kx, pad, kx + kd, pad + kd), fill=knob_col)
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.itemconfigure(self._img_id, image=self._photo)
