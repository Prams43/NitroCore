"""Custom anti-aliased vector UI widgets for NitroCore v4.0.

Built on Pillow 4x supersampling + Tkinter Canvas for crisp rounded corners,
consistent 1px hairline borders, keyboard focus rings, zero emoji icons,
and interactive hover telemetry readouts.
"""

from __future__ import annotations

import math
import random
import sys
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageTk

from .icons import IconLibrary
from .tokens import (
    ACCENT,
    ACCENT_HOVER,
    ACCENT_SUBTLE,
    BG_APP,
    BG_CHROME,
    BG_CONTROL,
    BG_ELEVATED,
    BG_HOVER,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_FOCUS,
    BORDER_STRONG,
    BORDER_SUBTLE,
    DANGER,
    DANGER_BORDER,
    DANGER_SUBTLE,
    DANGER_TEXT,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SM,
    SUCCESS,
    SUCCESS_BORDER,
    SUCCESS_SUBTLE,
    TEXT_MUTED,
    TEXT_ON_ACCENT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARNING,
)


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _hex_rgba(h: str, a: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = _hex_to_rgb(h)
    return (r, g, b, a)


def _blend(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return f"#{r:02X}{g:02X}{b:02X}"


def _render_rounded_rect(
    w: int,
    h: int,
    radius: int,
    fill: str,
    border: Optional[str],
    parent_bg: str,
    border_width: int = 1,
) -> ImageTk.PhotoImage:
    """Render an anti-aliased 3x supersampled rounded rectangle over parent_bg."""
    w = max(8, int(w))
    h = max(8, int(h))
    s = 3
    img = Image.new("RGBA", (w * s, h * s), _hex_rgba(parent_bg, 255))
    d = ImageDraw.Draw(img)
    pad = max(1, border_width * s // 2)
    r = min(radius * s, (min(w, h) * s) // 2 - 1)
    box = (pad, pad, w * s - 1 - pad, h * s - 1 - pad)
    d.rounded_rectangle(
        box,
        radius=r,
        fill=_hex_rgba(fill, 255),
        outline=_hex_rgba(border, 255) if border else None,
        width=border_width * s if border else 0,
    )
    out = img.resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(out)


def create_brand_logo(size: int = 28) -> ImageTk.PhotoImage:
    """Load NitroCore custom brush 'N' logo PNG/ICO, with clean vector fallback."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for fname in ("NitroCore_logo.png", "NitroCore.ico"):
        candidate = base / fname
        if candidate.exists():
            try:
                im = Image.open(candidate).convert("RGBA")
                return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS))
            except Exception:
                pass

    # Fallback crisp rounded Obsidian tile with 'N' stroke
    s = 4
    dim = size * s
    img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (2 * s, 2 * s, dim - 2 * s, dim - 2 * s),
        radius=6 * s,
        fill=_hex_rgba(BG_CHROME, 255),
        outline=_hex_rgba(ACCENT, 255),
        width=max(2, s),
    )
    sw = max(3, int(dim * 0.085))
    pts = [
        (dim * 0.28, dim * 0.74),
        (dim * 0.28, dim * 0.26),
        (dim * 0.72, dim * 0.74),
        (dim * 0.72, dim * 0.26),
    ]
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=_hex_rgba(TEXT_PRIMARY, 255), width=sw)
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


class RoundedCard(tk.Frame):
    """Smooth anti-aliased rounded container with hairline border.

    Packs child widgets inside `card.body` with clean 8px-rhythm padding and
    automatically redraws its rounded background when resized.
    """

    def __init__(
        self,
        parent: tk.Widget,
        bg: str = BG_SURFACE,
        border: str = BORDER_DEFAULT,
        parent_bg: str = BG_APP,
        radius: int = RADIUS_LG,
        padx: int = 16,
        pady: int = 14,
        accent_bar: Optional[str] = None,
    ) -> None:
        super().__init__(parent, bg=parent_bg, bd=0, highlightthickness=0)
        self._card_bg = bg
        self._border = border
        self._parent_bg = parent_bg
        self._radius = radius
        self._accent_bar = accent_bar
        self._bg_img: Optional[ImageTk.PhotoImage] = None
        self._last_size: Tuple[int, int] = (0, 0)

        self._canvas = tk.Canvas(self, bg=parent_bg, bd=0, highlightthickness=0)
        self._canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        self.body = tk.Frame(self, bg=bg, bd=0, highlightthickness=0)
        top_pad = pady + (3 if accent_bar else 0)
        self.body.pack(fill="both", expand=True, padx=padx, pady=(top_pad, pady))

        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event=None) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 12 or h < 12 or (w, h) == self._last_size:
            return
        self._last_size = (w, h)
        self._bg_img = _render_rounded_rect(w, h, self._radius, self._card_bg, self._border, self._parent_bg, 1)
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._bg_img)
        if self._accent_bar:
            self._canvas.create_line(
                self._radius,
                2,
                w - self._radius,
                2,
                fill=self._accent_bar,
                width=2,
                capstyle="round",
            )


class PillButton(tk.Canvas):
    """Anti-aliased rounded button with vector icon, hover/press states & focus ring."""

    PALETTES: Dict[str, Tuple[str, str, str, str, str]] = {
        # variant: (bg, hover_bg, press_bg, fg, border)
        "primary": (ACCENT, ACCENT_HOVER, "#0EA5E9", TEXT_ON_ACCENT, ACCENT),
        "secondary": (BG_ELEVATED, BG_HOVER, "#1E293B", TEXT_PRIMARY, BORDER_STRONG),
        "emerald": (SUCCESS_SUBTLE, "#103B2D", "#0B2920", SUCCESS, SUCCESS_BORDER),
        "danger": (DANGER_SUBTLE, "#3D1824", "#260E16", DANGER_TEXT, DANGER_BORDER),
        "ghost": (BG_CHROME, BG_ELEVATED, BG_HOVER, TEXT_SECONDARY, BORDER_DEFAULT),
        "subtle": (BG_CONTROL, BG_ELEVATED, BG_HOVER, TEXT_PRIMARY, BORDER_SUBTLE),
    }

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        icons: Optional[IconLibrary] = None,
        icon: Optional[str] = None,
        variant: str = "secondary",
        parent_bg: str = BG_SURFACE,
        height: int = 34,
        padx: int = 14,
        font=("Segoe UI Variable Text", 9, "bold"),
        radius: int = RADIUS_MD,
        min_width: int = 0,
    ) -> None:
        self._text = text
        self._command = command
        self._icons = icons
        self._icon_name = icon
        self._variant = variant
        self._parent_bg = parent_bg
        self._height = height
        self._padx = padx
        self._font = font
        self._radius = radius
        self._min_width = min_width
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._disabled = False
        self._bg_img: Optional[ImageTk.PhotoImage] = None
        self._icon_img: Optional[ImageTk.PhotoImage] = None

        est_w = self._estimate_width()
        super().__init__(
            parent,
            width=est_w,
            height=height,
            bg=parent_bg,
            bd=0,
            highlightthickness=0,
            takefocus=1,
            cursor="hand2",
        )
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", lambda _e: self._invoke())
        self.bind("<space>", lambda _e: self._invoke())
        self._draw()

    def _estimate_width(self) -> int:
        icon_w = 22 if (self._icons and self._icon_name and self._text) else (16 if (self._icons and self._icon_name) else 0)
        text_w = int(len(self._text) * 6.8) if self._text else 0
        return max(self._min_width, self._padx * 2 + icon_w + text_w + 4)

    def set_state(self, text: Optional[str] = None, variant: Optional[str] = None, icon: Optional[str] = None) -> None:
        if text is not None:
            self._text = text
        if variant is not None:
            self._variant = variant
        if icon is not None:
            self._icon_name = icon
        self._draw()

    def _on_enter(self, _e=None) -> None:
        if not self._disabled:
            self._hovered = True
            self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hovered = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        if not self._disabled:
            self._pressed = True
            self._draw()

    def _on_release(self, e=None) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and not self._disabled:
            if e is None or (0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()):
                self._invoke()

    def _on_focus_in(self, _e=None) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _e=None) -> None:
        self._focused = False
        self._draw()

    def _invoke(self) -> None:
        if self._command and not self._disabled:
            self._command()

    def _draw(self) -> None:
        w = self.winfo_width()
        if w < 10:
            w = self._estimate_width()
        h = self._height
        bg, hov, prs, fg, brd = self.PALETTES.get(self._variant, self.PALETTES["secondary"])
        fill = prs if self._pressed else (hov if self._hovered else bg)
        border = BORDER_FOCUS if self._focused else brd
        bw = 2 if self._focused else 1

        self._bg_img = _render_rounded_rect(w, h, self._radius, fill, border, self._parent_bg, bw)
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._bg_img)

        cy = h // 2
        has_icon = bool(self._icons and self._icon_name)
        if has_icon and self._text:
            self._icon_img = self._icons.get(self._icon_name, fg, size=14, stroke=1.8)  # type: ignore[union-attr]
            t_id = self.create_text(0, -100, text=self._text, font=self._font, fill=fg)
            bbox = self.bbox(t_id)
            tw = (bbox[2] - bbox[0]) if bbox else len(self._text) * 6
            self.delete(t_id)
            gap = 7
            total_w = 14 + gap + tw
            x0 = (w - total_w) / 2.0
            self.create_image(x0 + 7, cy, image=self._icon_img)
            self.create_text(x0 + 14 + gap, cy, text=self._text, font=self._font, fill=fg, anchor="w")
        elif has_icon:
            self._icon_img = self._icons.get(self._icon_name, fg, size=15, stroke=1.8)  # type: ignore[union-attr]
            self.create_image(w / 2.0, cy, image=self._icon_img)
        else:
            self.create_text(w / 2.0, cy, text=self._text, font=self._font, fill=fg)


class ToggleSwitch(tk.Canvas):
    """Anti-aliased 4x supersampled pill toggle switch with keyboard focus ring."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.BooleanVar,
        command: Optional[Callable[[], None]] = None,
        bg: str = BG_SURFACE,
    ) -> None:
        super().__init__(
            parent,
            width=42,
            height=24,
            bg=bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=1,
        )
        self._var = variable
        self._cmd = command
        self._parent_bg = bg
        self._focused = False
        self._img: Optional[ImageTk.PhotoImage] = None

        self.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self._var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _set_focus(self, val: bool) -> None:
        self._focused = val
        self._draw()

    def _toggle(self, _e=None) -> None:
        self._var.set(not self._var.get())
        if self._cmd:
            self._cmd()

    def _draw(self) -> None:
        w, h, s = 42, 24, 4
        on = bool(self._var.get())
        img = Image.new("RGBA", (w * s, h * s), _hex_rgba(self._parent_bg, 255))
        d = ImageDraw.Draw(img)

        track_bg = ACCENT if on else "#1B2435"
        border = BORDER_FOCUS if self._focused else (ACCENT if on else BORDER_STRONG)
        d.rounded_rectangle(
            (2 * s, 2 * s, (w - 2) * s, (h - 2) * s),
            radius=10 * s,
            fill=_hex_rgba(track_bg, 255),
            outline=_hex_rgba(border, 255),
            width=(2 if self._focused else 1) * s,
        )
        kx = (w - 11) * s if on else 11 * s
        ky = (h // 2) * s
        kr = 7 * s
        knob = TEXT_ON_ACCENT if on else TEXT_PRIMARY
        d.ellipse((kx - kr, ky - kr, kx + kr, ky + kr), fill=_hex_rgba(knob, 255))

        self._img = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._img)


class SegmentedControl(tk.Frame):
    """Clean rounded pill segmented selector replacing clunky radio/dropdowns."""

    def __init__(
        self,
        parent: tk.Widget,
        options: Sequence[Tuple[str, str]],
        variable: tk.StringVar,
        command: Optional[Callable[[str], None]] = None,
        parent_bg: str = BG_SURFACE,
        font=("Segoe UI Variable Text", 8, "bold"),
        pady: int = 5,
        padx: int = 10,
    ) -> None:
        super().__init__(parent, bg=BG_CONTROL, highlightbackground=BORDER_DEFAULT, highlightthickness=1)
        self._var = variable
        self._cmd = command
        self._items: Dict[str, tk.Label] = {}
        self._font = font

        for val, label in options:
            lbl = tk.Label(
                self,
                text=label,
                bg=BG_CONTROL,
                fg=TEXT_SECONDARY,
                font=font,
                padx=padx,
                pady=pady,
                cursor="hand2",
            )
            lbl.pack(side="left", padx=2, pady=2)
            lbl.bind("<Button-1>", lambda _e, v=val: self._pick(v))
            self._items[val] = lbl

        self._var.trace_add("write", lambda *_: self._refresh())
        self._refresh()

    def _pick(self, val: str) -> None:
        self._var.set(val)
        if self._cmd:
            self._cmd(val)

    def _refresh(self) -> None:
        cur = self._var.get()
        for val, lbl in self._items.items():
            if val == cur:
                lbl.configure(bg=ACCENT_SUBTLE, fg=ACCENT)
            else:
                lbl.configure(bg=BG_CONTROL, fg=TEXT_SECONDARY)


class SegmentedBarWidget(tk.Canvas):
    """Crisp horizontal segmented telemetry bar with semantic threshold colors."""

    def __init__(
        self,
        parent: tk.Widget,
        segments: int = 24,
        height: int = 8,
        bg: str = BG_CHROME,
    ) -> None:
        super().__init__(parent, height=height, bg=bg, bd=0, highlightthickness=0)
        self._segments = max(8, segments)
        self._bg = bg
        self._fraction = 0.0
        self._color = ACCENT
        self.bind("<Configure>", lambda _e: self._draw())

    def set_value(self, fraction: float, color: str = ACCENT) -> None:
        self._fraction = max(0.0, min(1.0, fraction))
        self._color = color
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 24 or h < 4:
            return
        gap = 2
        n = self._segments
        seg_w = max(2.0, (w - gap * (n - 1)) / n)
        filled = int(round(self._fraction * n))
        for i in range(n):
            x1 = i * (seg_w + gap)
            x2 = x1 + seg_w
            col = self._color if i < filled else "#182131"
            self.create_rectangle(x1, 1, x2, h - 1, fill=col, outline="")


class InteractiveTelemetryChart(tk.Canvas):
    """High-DPI real-time area line chart with hover crosshair & value tooltip."""

    def __init__(
        self,
        parent: tk.Widget,
        height: int = 164,
        max_points: int = 60,
        y_max: float = 100.0,
        line_color: str = ACCENT,
        secondary_color: str = WARNING,
        bg: str = BG_SURFACE,
        unit: str = "%",
        mono_font: str = "Cascadia Mono",
    ) -> None:
        super().__init__(parent, height=height, bg=bg, bd=0, highlightthickness=0)
        self._bg = bg
        self._max_points = max_points
        self._y_max = y_max
        self._line_color = line_color
        self._secondary_color = secondary_color
        self._unit = unit
        self._mono_font = mono_font
        self._primary: List[float] = []
        self._secondary: List[float] = []
        self._hover_idx: Optional[int] = None

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)

    def configure_scale(self, y_max: float, line_color: str, secondary_color: str = WARNING, unit: str = "%") -> None:
        self._y_max = max(10.0, y_max)
        self._line_color = line_color
        self._secondary_color = secondary_color
        self._unit = unit
        self._draw()

    def push(self, primary_val: float, secondary_val: Optional[float] = None) -> None:
        self._primary.append(max(0.0, primary_val))
        if len(self._primary) > self._max_points:
            self._primary.pop(0)
        if secondary_val is not None:
            self._secondary.append(max(0.0, secondary_val))
            if len(self._secondary) > self._max_points:
                self._secondary.pop(0)
        self._draw()

    def clear(self) -> None:
        self._primary.clear()
        self._secondary.clear()
        self._hover_idx = None
        self._draw()

    def _on_motion(self, e) -> None:
        n = len(self._primary)
        if n < 2:
            return
        w = self.winfo_width()
        pl, pr = 36, 12
        cw = max(10, w - pl - pr)
        ratio = max(0.0, min(1.0, (e.x - pl) / cw))
        idx = int(round(ratio * (n - 1)))
        if idx != self._hover_idx:
            self._hover_idx = idx
            self._draw()

    def _on_leave(self, _e=None) -> None:
        if self._hover_idx is not None:
            self._hover_idx = None
            self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 80 or h < 50:
            return

        pl, pr, pt, pb = 36, 12, 14, 22
        cw = w - pl - pr
        ch = h - pt - pb

        peak = max(self._primary) if self._primary else 0.0
        y_cap = max(self._y_max, peak * 1.15)

        # Horizontal hairline grid + tabular Y-axis labels
        for frac in (0.0, 0.33, 0.66, 1.0):
            y = pt + ch * (1.0 - frac)
            self.create_line(pl, y, w - pr, y, fill="#172030", width=1)
            val = int(round(y_cap * frac))
            self.create_text(pl - 8, y, text=f"{val}", fill=TEXT_MUTED, font=(self._mono_font, 7), anchor="e")

        self.create_text(pl, h - 7, text="60s ago", fill=TEXT_MUTED, font=(self._mono_font, 7), anchor="w")
        self.create_text(w - pr, h - 7, text="now", fill=TEXT_MUTED, font=(self._mono_font, 7), anchor="e")

        n = len(self._primary)
        if n < 2:
            self.create_text(
                pl + cw / 2,
                pt + ch / 2,
                text="Menunggu sampel telemetri aktif...",
                fill=TEXT_MUTED,
                font=("Segoe UI Variable Text", 8),
            )
            return

        # Secondary dashed trace (1% low or RAM)
        if len(self._secondary) >= 2:
            m = len(self._secondary)
            s_pts: List[float] = []
            for i, v in enumerate(self._secondary):
                x = pl + (i / max(1, m - 1)) * cw
                y = pt + ch * (1.0 - min(1.0, v / y_cap))
                s_pts.extend([x, y])
            self.create_line(*s_pts, fill=self._secondary_color, width=1.2, dash=(4, 4), smooth=False)

        coords: List[Tuple[float, float]] = []
        for i, v in enumerate(self._primary):
            x = pl + (i / max(1, n - 1)) * cw
            y = pt + ch * (1.0 - min(1.0, v / y_cap))
            coords.append((x, y))

        # Layered subtle gradient fill under line
        base_y = pt + ch
        for step in range(4):
            t = (step + 1) / 4.0
            fill_col = _blend(self._bg, self._line_color, 0.06 + (1.0 - t) * 0.16)
            poly: List[float] = [coords[0][0], base_y]
            for x, y in coords:
                yy = y + (base_y - y) * (step / 4.0)
                poly.extend([x, yy])
            poly.extend([coords[-1][0], base_y])
            self.create_polygon(*poly, fill=fill_col, outline="")

        flat: List[float] = []
        for x, y in coords:
            flat.extend([x, y])
        self.create_line(*flat, fill=self._line_color, width=2.0, joinstyle="round")

        # Live tail dot
        lx, ly = coords[-1]
        self.create_oval(lx - 4, ly - 4, lx + 4, ly + 4, fill=TEXT_PRIMARY, outline=self._line_color, width=2)

        # Hover crosshair & readout pill
        if self._hover_idx is not None and 0 <= self._hover_idx < len(coords):
            hx, hy = coords[self._hover_idx]
            hval = self._primary[self._hover_idx]
            self.create_line(hx, pt, hx, base_y, fill=BORDER_STRONG, width=1, dash=(3, 3))
            self.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill=self._line_color, outline=TEXT_PRIMARY, width=1.5)

            sec_txt = ""
            if self._hover_idx < len(self._secondary):
                sec_txt = f"  |  2nd {self._secondary[self._hover_idx]:.0f}{self._unit}"
            tip = f"{hval:.1f}{self._unit}{sec_txt}"
            tx = min(w - pr - 64, max(pl + 64, hx))
            ty = max(pt + 12, hy - 18)
            box_w = max(68, len(tip) * 6 + 14)
            self.create_rectangle(
                tx - box_w / 2,
                ty - 10,
                tx + box_w / 2,
                ty + 10,
                fill=BG_ELEVATED,
                outline=BORDER_STRONG,
                width=1,
            )
            self.create_text(tx, ty, text=tip, fill=TEXT_PRIMARY, font=(self._mono_font, 7, "bold"))


class CoreMapWidget(tk.Canvas):
    """Visual Intel Hybrid CPU Core Map (P-Cores vs E-Cores)."""

    def __init__(self, parent: tk.Widget, p_indices: List[int], e_indices: List[int], bg: str = BG_SURFACE) -> None:
        super().__init__(parent, height=58, bg=bg, bd=0, highlightthickness=0)
        self._p_set = set(p_indices)
        self._e_set = set(e_indices)
        self._total = max((p_indices + e_indices) or [0]) + 1
        self._active_mask = 0
        self.bind("<Configure>", lambda _e: self._draw())

    def set_mask(self, mask: int) -> None:
        self._active_mask = mask
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 100 or self._total <= 0:
            return
        gap = 4
        n = self._total
        cw = max(14.0, (w - gap * (n - 1)) / n)
        for i in range(n):
            x1 = i * (cw + gap)
            x2 = x1 + cw
            is_p = i in self._p_set
            active = bool(self._active_mask & (1 << i))
            if active and is_p:
                fill, brd, fg = ACCENT_SUBTLE, ACCENT, TEXT_PRIMARY
            elif active:
                fill, brd, fg = SUCCESS_SUBTLE, SUCCESS, TEXT_PRIMARY
            else:
                fill, brd, fg = BG_CONTROL, BORDER_SUBTLE, TEXT_MUTED

            self.create_rectangle(x1, 4, x2, h - 22, fill=fill, outline=brd, width=1)
            self.create_text((x1 + x2) / 2, (4 + h - 22) / 2, text=f"{i}", fill=fg, font=("Cascadia Mono", 7, "bold"))
            tag = "P" if is_p else "E"
            self.create_text((x1 + x2) / 2, h - 10, text=tag, fill=ACCENT if is_p else TEXT_MUTED, font=("Cascadia Mono", 7))


class AmbientFieldAnimator:
    """Interactive geometric constellation canvas confined to a dedicated banner."""

    def __init__(
        self,
        canvas: tk.Canvas,
        bg_hex: str = "#0B0F17",
        node_count: int = 16,
        max_link_dist: float = 95.0,
        speed: float = 0.28,
        cursor_radius: float = 115.0,
        bounds_frac: Tuple[float, float, float, float] = (0.04, 0.08, 0.96, 0.92),
    ) -> None:
        self.canvas = canvas
        self.bg_hex = bg_hex
        self.node_count = node_count
        self.max_link_dist = max_link_dist
        self.speed = speed
        self.cursor_radius = cursor_radius
        self.bounds_frac = bounds_frac
        self._running = False
        self._after_id: Optional[str] = None
        self._nodes: List[List[float]] = []
        self._ripples: List[List[float]] = []
        self._mouse_x: float = -9999.0
        self._mouse_y: float = -9999.0
        self._mouse_inside = False

        canvas.bind("<Motion>", self._on_motion, add="+")
        canvas.bind("<Leave>", self._on_leave, add="+")
        canvas.bind("<Button-1>", self._on_click, add="+")

    def _on_motion(self, e) -> None:
        self._mouse_x = float(e.x)
        self._mouse_y = float(e.y)
        self._mouse_inside = True

    def _on_leave(self, _e=None) -> None:
        self._mouse_inside = False

    def _on_click(self, e) -> None:
        self._ripples.append([float(e.x), float(e.y), 6.0, 1.0])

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

    def _init_nodes(self, w: float, h: float) -> None:
        bx1, by1, bx2, by2 = self.bounds_frac
        x_lo, x_hi = w * bx1, w * bx2
        y_lo, y_hi = h * by1, h * by2
        self._nodes = []
        for _ in range(self.node_count):
            ang = random.uniform(0, math.tau)
            sp = random.uniform(self.speed * 0.5, self.speed * 1.3)
            self._nodes.append([
                random.uniform(x_lo, x_hi),
                random.uniform(y_lo, y_hi),
                math.cos(ang) * sp,
                math.sin(ang) * sp,
                random.uniform(1.4, 2.5),
            ])

    def _tick(self) -> None:
        if not self._running:
            return
        try:
            w = float(self.canvas.winfo_width())
            h = float(self.canvas.winfo_height())
        except tk.TclError:
            self._running = False
            return

        if w > 30 and h > 30:
            if not self._nodes:
                self._init_nodes(w, h)
            bx1, by1, bx2, by2 = self.bounds_frac
            x_lo, x_hi = w * bx1, w * bx2
            y_lo, y_hi = h * by1, h * by2

            self.canvas.delete("ambient")
            for n in self._nodes:
                if self._mouse_inside:
                    dx = self._mouse_x - n[0]
                    dy = self._mouse_y - n[1]
                    dist = math.hypot(dx, dy)
                    if 12.0 < dist < self.cursor_radius:
                        pull = (1.0 - dist / self.cursor_radius) * 0.05
                        n[2] += (dx / dist) * pull
                        n[3] += (dy / dist) * pull
                spd = math.hypot(n[2], n[3])
                max_s = self.speed * 2.2
                if spd > max_s:
                    n[2] = n[2] / spd * max_s
                    n[3] = n[3] / spd * max_s
                n[0] += n[2]
                n[1] += n[3]
                if n[0] < x_lo or n[0] > x_hi:
                    n[2] *= -1
                    n[0] = max(x_lo, min(x_hi, n[0]))
                if n[1] < y_lo or n[1] > y_hi:
                    n[3] *= -1
                    n[1] = max(y_lo, min(y_hi, n[1]))

            # Subtle node-to-node links
            n_len = len(self._nodes)
            for i in range(n_len):
                x1, y1 = self._nodes[i][0], self._nodes[i][1]
                for j in range(i + 1, n_len):
                    x2, y2 = self._nodes[j][0], self._nodes[j][1]
                    d = math.hypot(x2 - x1, y2 - y1)
                    if d < self.max_link_dist:
                        t = (1.0 - d / self.max_link_dist) * 0.28
                        col = _blend(self.bg_hex, ACCENT, t)
                        self.canvas.create_line(x1, y1, x2, y2, fill=col, width=1, tags="ambient")

            # Cursor interactive links
            if self._mouse_inside:
                for n in self._nodes:
                    d = math.hypot(self._mouse_x - n[0], self._mouse_y - n[1])
                    if d < self.cursor_radius:
                        t = (1.0 - d / self.cursor_radius) * 0.65
                        col = _blend(self.bg_hex, ACCENT, t)
                        self.canvas.create_line(self._mouse_x, self._mouse_y, n[0], n[1], fill=col, width=1.1, tags="ambient")

            # Nodes
            for n in self._nodes:
                r = n[4]
                near = self._mouse_inside and math.hypot(self._mouse_x - n[0], self._mouse_y - n[1]) < self.cursor_radius
                col = ACCENT if near else _blend(self.bg_hex, ACCENT, 0.45)
                self.canvas.create_oval(n[0] - r, n[1] - r, n[0] + r, n[1] + r, fill=col, outline="", tags="ambient")

            # Click ripples
            alive: List[List[float]] = []
            for rp in self._ripples:
                rp[2] += 3.2
                rp[3] -= 0.055
                if rp[3] > 0.05:
                    col = _blend(self.bg_hex, ACCENT, rp[3] * 0.7)
                    self.canvas.create_oval(
                        rp[0] - rp[2],
                        rp[1] - rp[2],
                        rp[0] + rp[2],
                        rp[1] + rp[2],
                        outline=col,
                        width=1.2,
                        tags="ambient",
                    )
                    alive.append(rp)
            self._ripples = alive
            self.canvas.tag_lower("ambient")

        self._after_id = self.canvas.after(42, self._tick)
