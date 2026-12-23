"""Finex-inspired anti-aliased vector UI widgets for NitroCore v5.0.

Faithfully adapts the visual language of finex-internet.aura.build:
- Deep Void Black (#020202) & Zinc-900 (#111113 / #18181B) rounded-xl cards
- Full-pill stadium buttons (Pure White CTA, Glowing Cyan Beam, Tinted Cyan, Dark Zinc)
- Centerpiece 270-degree Cyan Arc Speedometer Gauge with radial ambient glow & needle
- Right-rail Sparkline Metric Cards with tinted Cyan/Purple/Emerald icon wells
- Floating Capsule Tab Bar & Online Status Pill
"""

from __future__ import annotations

import math
import random
import sys
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from .icons import IconLibrary
from .tokens import (
    ACCENT,
    ACCENT_BORDER,
    ACCENT_HOVER,
    ACCENT_SUBTLE,
    BG_APP,
    BG_CHROME,
    BG_CONTROL,
    BG_ELEVATED,
    BG_HOVER,
    BG_PILL,
    BG_PILL_ACTIVE,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_FOCUS,
    BORDER_STRONG,
    BORDER_SUBTLE,
    CYAN_400,
    CYAN_500,
    CYAN_700,
    DANGER,
    DANGER_BORDER,
    DANGER_SUBTLE,
    DANGER_TEXT,
    PURE_BLACK,
    PURE_WHITE,
    RADIUS_LG,
    RADIUS_MD,
    SECONDARY_ACCENT,
    SUCCESS,
    SUCCESS_BORDER,
    SUCCESS_GLOW,
    SUCCESS_SUBTLE,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_ON_WHITE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARNING,
    ZINC_200,
    ZINC_800,
    ZINC_900,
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
    glow_color: Optional[str] = None,
    glow_alpha: int = 0,
    top_highlight: Optional[str] = None,
) -> ImageTk.PhotoImage:
    """Render an anti-aliased 3x supersampled rounded rectangle or stadium pill."""
    w = max(8, int(w))
    h = max(8, int(h))
    s = 3
    img = Image.new("RGBA", (w * s, h * s), _hex_rgba(parent_bg, 255))

    pad = 4 * s if (glow_color and glow_alpha > 0) else max(1, border_width * s // 2)
    box = (pad, pad, w * s - 1 - pad, h * s - 1 - pad)
    r = min(radius * s, max(2, (min(box[2] - box[0], box[3] - box[1])) // 2))

    # Optional soft outer Cyan/White ambient glow (Finex Beam & Cyan pill buttons)
    if glow_color and glow_alpha > 0:
        glow = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rounded_rectangle(box, radius=r, fill=_hex_rgba(glow_color, glow_alpha))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=3.5 * s))
        img = Image.alpha_composite(img, glow)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        box,
        radius=r,
        fill=_hex_rgba(fill, 255),
        outline=_hex_rgba(border, 255) if border else None,
        width=border_width * s if border else 0,
    )

    # Optional Finex Annual-Pro style top gradient cyan hairline
    if top_highlight:
        hi = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hi)
        x0, x1 = box[0] + r, box[2] - r
        span = max(1, x1 - x0)
        hr, hg, hb = _hex_to_rgb(top_highlight)
        for x in range(x0, x1, 2):
            t = (x - x0) / span
            a = int(math.sin(t * math.pi) * 210)
            hd.line([(x, box[1]), (x + 2, box[1])], fill=(hr, hg, hb, a), width=2 * s)
        img = Image.alpha_composite(img, hi)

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
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def render_icon_well(
    icons: IconLibrary,
    icon_name: str,
    icon_color: str,
    well_bg: str,
    well_border: str,
    parent_bg: str,
    size: int = 34,
    radius: int = 9,
) -> ImageTk.PhotoImage:
    """Render a Finex-style rounded square tinted icon container."""
    s = 3
    dim = size * s
    img = Image.new("RGBA", (dim, dim), _hex_rgba(parent_bg, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (s, s, dim - s - 1, dim - s - 1),
        radius=radius * s,
        fill=_hex_rgba(well_bg, 255),
        outline=_hex_rgba(well_border, 255),
        width=s,
    )
    base_img = img.resize((size, size), Image.Resampling.LANCZOS)
    # Render icon via PIL directly so we can composite cleanly
    ico_photo = icons.get(icon_name, icon_color, size=int(size * 0.50), stroke=1.8)
    # Composite by returning a small canvas-compatible pair or using ImageTk directly
    return ImageTk.PhotoImage(base_img)


class FinexCard(tk.Frame):
    """Finex rounded-xl dark zinc card with crisp white/10 hairline border."""

    def __init__(
        self,
        parent: tk.Widget,
        bg: str = BG_SURFACE,
        border: str = BORDER_DEFAULT,
        parent_bg: str = BG_APP,
        radius: int = RADIUS_LG,
        padx: int = 18,
        pady: int = 16,
        top_highlight: Optional[str] = None,
    ) -> None:
        super().__init__(parent, bg=parent_bg, bd=0, highlightthickness=0)
        self._card_bg = bg
        self._border = border
        self._parent_bg = parent_bg
        self._radius = radius
        self._top_highlight = top_highlight
        self._bg_img: Optional[ImageTk.PhotoImage] = None
        self._last_size: Tuple[int, int] = (0, 0)

        self._canvas = tk.Canvas(self, bg=parent_bg, bd=0, highlightthickness=0)
        self._canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        self.body = tk.Frame(self, bg=bg, bd=0, highlightthickness=0)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, _e=None) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 12 or h < 12 or (w, h) == self._last_size:
            return
        self._last_size = (w, h)
        self._bg_img = _render_rounded_rect(
            w,
            h,
            self._radius,
            self._card_bg,
            self._border,
            self._parent_bg,
            border_width=1,
            top_highlight=self._top_highlight,
        )
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._bg_img)


class FinexPillButton(tk.Canvas):
    """Finex full-pill stadium button (White CTA, Cyan Beam, Cyan Tint, Dark Zinc)."""

    # variant: (bg, hover_bg, press_bg, fg, border, glow_color, glow_alpha, trailing_well)
    PALETTES = {
        "white": (PURE_WHITE, ZINC_200, "#D4D4D8", TEXT_ON_WHITE, PURE_WHITE, None, 0, False),
        "beam": ("#0B0C14", "#121523", "#090A10", PURE_WHITE, "#3F5464", CYAN_400, 75, True),
        "cyan": (ACCENT_SUBTLE, "#0C313B", "#071E24", CYAN_400, ACCENT_BORDER, CYAN_500, 45, False),
        "dark": (ZINC_900, "#232328", "#131316", TEXT_SECONDARY, BORDER_STRONG, None, 0, False),
        "emerald": (SUCCESS_SUBTLE, "#0E3325", "#071C14", SUCCESS, SUCCESS_BORDER, None, 0, False),
        "danger": (DANGER_SUBTLE, "#3D1824", "#240D15", DANGER_TEXT, DANGER_BORDER, None, 0, False),
        "ghost": (BG_CHROME, ZINC_900, "#1E1E22", TEXT_MUTED, BORDER_DEFAULT, None, 0, False),
    }

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        icons: Optional[IconLibrary] = None,
        icon: Optional[str] = None,
        variant: str = "dark",
        parent_bg: str = BG_CHROME,
        height: int = 38,
        padx: int = 20,
        font=("Plus Jakarta Sans SemiBold", 9),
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
        self._min_width = min_width
        self._hovered = False
        self._pressed = False
        self._focused = False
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
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Return>", lambda _e: self._invoke())
        self.bind("<space>", lambda _e: self._invoke())
        self._draw()

    def _estimate_width(self) -> int:
        extra_well = 30 if self._variant == "beam" else (22 if (self._icons and self._icon_name and self._text) else 0)
        text_w = int(len(self._text) * 7.2) if self._text else 0
        return max(self._min_width, self._padx * 2 + extra_well + text_w + 8)

    def set_state(self, text: Optional[str] = None, variant: Optional[str] = None, icon: Optional[str] = None) -> None:
        if text is not None:
            self._text = text
        if variant is not None:
            self._variant = variant
        if icon is not None:
            self._icon_name = icon
        self._draw()

    def _set_focus(self, val: bool) -> None:
        self._focused = val
        self._draw()

    def _on_enter(self, _e=None) -> None:
        self._hovered = True
        self._draw()

    def _on_leave(self, _e=None) -> None:
        self._hovered = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None) -> None:
        self._pressed = True
        self._draw()

    def _on_release(self, e=None) -> None:
        was = self._pressed
        self._pressed = False
        self._draw()
        if was and (e is None or (0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height())):
            self._invoke()

    def _invoke(self) -> None:
        if self._command:
            self._command()

    def _draw(self) -> None:
        w = self.winfo_width()
        if w < 10:
            w = self._estimate_width()
        h = self._height
        bg, hov, prs, fg, brd, glow_c, glow_a, trail = self.PALETTES.get(self._variant, self.PALETTES["dark"])
        fill = prs if self._pressed else (hov if self._hovered else bg)
        border = BORDER_FOCUS if self._focused else (CYAN_400 if (self._hovered and self._variant == "beam") else brd)
        ga = int(glow_a * (1.45 if self._hovered else 1.0)) if glow_a else 0

        self._bg_img = _render_rounded_rect(
            w, h, h // 2, fill, border, self._parent_bg, border_width=2 if self._focused else 1, glow_color=glow_c, glow_alpha=min(150, ga)
        )
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._bg_img)

        cy = h / 2.0
        has_icon = bool(self._icons and self._icon_name)
        if trail:
            # Finex Hero Beam CTA: text centered-left + circular translucent icon well on right
            t_id = self.create_text(0, -100, text=self._text, font=self._font, fill=fg)
            bbox = self.bbox(t_id)
            tw = (bbox[2] - bbox[0]) if bbox else len(self._text) * 7
            self.delete(t_id)
            well_d = max(22, h - 16)
            gap = 10
            total = tw + gap + well_d
            x0 = (w - total) / 2.0
            self.create_text(x0, cy, text=self._text, font=self._font, fill=fg, anchor="w")
            wx = x0 + tw + gap + well_d / 2.0
            wr = well_d / 2.0
            self.create_oval(wx - wr, cy - wr, wx + wr, cy + wr, fill="#222531", outline="#343A4A", width=1)
            ico_name = self._icon_name or "arrow-right"
            if self._icons:
                self._icon_img = self._icons.get(ico_name, PURE_WHITE, size=12, stroke=1.9)
                self.create_image(wx, cy, image=self._icon_img)
        elif has_icon and self._text:
            self._icon_img = self._icons.get(self._icon_name, fg, size=14, stroke=1.8)  # type: ignore[union-attr]
            t_id = self.create_text(0, -100, text=self._text, font=self._font, fill=fg)
            bbox = self.bbox(t_id)
            tw = (bbox[2] - bbox[0]) if bbox else len(self._text) * 7
            self.delete(t_id)
            gap = 7
            total = 14 + gap + tw
            x0 = (w - total) / 2.0
            self.create_image(x0 + 7, cy, image=self._icon_img)
            self.create_text(x0 + 14 + gap, cy, text=self._text, font=self._font, fill=fg, anchor="w")
        elif has_icon:
            self._icon_img = self._icons.get(self._icon_name, fg, size=15, stroke=1.8)  # type: ignore[union-attr]
            self.create_image(w / 2.0, cy, image=self._icon_img)
        else:
            self.create_text(w / 2.0, cy, text=self._text, font=self._font, fill=fg)


class FinexCapsuleTabs(tk.Canvas):
    """Finex floating rounded-full pill navigation bar (Dashboard | Engine | ...)."""

    def __init__(
        self,
        parent: tk.Widget,
        tabs: Sequence[Tuple[str, str]],
        on_select: Callable[[str], None],
        parent_bg: str = BG_CHROME,
        height: int = 38,
        font=("Plus Jakarta Sans Medium", 8),
    ) -> None:
        self._tabs = list(tabs)
        self._on_select = on_select
        self._parent_bg = parent_bg
        self._height = height
        self._font = font
        self._active = self._tabs[0][0] if self._tabs else ""
        self._hover_id: Optional[str] = None
        self._rects: List[Tuple[str, float, float]] = []
        self._img: Optional[ImageTk.PhotoImage] = None

        # Compute crisp pill width
        self._tab_widths = [max(74, len(lbl) * 8 + 26) for _tid, lbl in self._tabs]
        total_w = sum(self._tab_widths) + 10
        super().__init__(
            parent,
            width=total_w,
            height=height,
            bg=parent_bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self._draw()

    def set_active(self, tab_id: str) -> None:
        self._active = tab_id
        self._draw()

    def _hit(self, x: float) -> Optional[str]:
        for tid, x1, x2 in self._rects:
            if x1 <= x <= x2:
                return tid
        return None

    def _on_click(self, e) -> None:
        tid = self._hit(e.x)
        if tid and tid != self._active:
            self._active = tid
            self._draw()
            self._on_select(tid)

    def _on_motion(self, e) -> None:
        tid = self._hit(e.x)
        if tid != self._hover_id:
            self._hover_id = tid
            self._draw()

    def _on_leave(self, _e=None) -> None:
        if self._hover_id is not None:
            self._hover_id = None
            self._draw()

    def _draw(self) -> None:
        w = int(self.cget("width"))
        h = self._height
        s = 3
        img = Image.new("RGBA", (w * s, h * s), _hex_rgba(self._parent_bg, 255))
        d = ImageDraw.Draw(img)

        # Outer capsule
        d.rounded_rectangle(
            (s, s, w * s - s - 1, h * s - s - 1),
            radius=(h // 2) * s,
            fill=_hex_rgba(BG_PILL, 255),
            outline=_hex_rgba(BORDER_DEFAULT, 255),
            width=s,
        )

        # Inner active capsule
        self._rects.clear()
        x = 5.0
        for (tid, _lbl), tw in zip(self._tabs, self._tab_widths):
            self._rects.append((tid, x, x + tw))
            if tid == self._active:
                d.rounded_rectangle(
                    (int(x * s), 4 * s, int((x + tw) * s), (h - 4) * s),
                    radius=((h - 8) // 2) * s,
                    fill=_hex_rgba(BG_PILL_ACTIVE, 255),
                    outline=_hex_rgba("#32323A", 255),
                    width=s,
                )
            elif tid == self._hover_id:
                d.rounded_rectangle(
                    (int(x * s), 4 * s, int((x + tw) * s), (h - 4) * s),
                    radius=((h - 8) // 2) * s,
                    fill=_hex_rgba("#1C1C20", 255),
                )
            x += tw

        self._img = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._img)

        for (tid, lbl), (_t, x1, x2) in zip(self._tabs, self._rects):
            fg = PURE_WHITE if tid == self._active else (TEXT_SECONDARY if tid == self._hover_id else TEXT_MUTED)
            self.create_text((x1 + x2) / 2.0, h / 2.0, text=lbl, fill=fg, font=self._font)


class FinexOnlinePill(tk.Canvas):
    """Finex glowing green 'Online / Standby' rounded-full status badge."""

    def __init__(self, parent: tk.Widget, parent_bg: str = BG_CHROME, font=("Plus Jakarta Sans Medium", 8)) -> None:
        super().__init__(parent, width=96, height=30, bg=parent_bg, bd=0, highlightthickness=0)
        self._parent_bg = parent_bg
        self._font = font
        self._online = False
        self._label = "Standby"
        self._img: Optional[ImageTk.PhotoImage] = None
        self._draw()

    def set_status(self, online: bool, label: str) -> None:
        self._online = online
        self._label = label
        self._draw()

    def _draw(self) -> None:
        w, h, s = 96, 30, 3
        img = Image.new("RGBA", (w * s, h * s), _hex_rgba(self._parent_bg, 255))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            (s, s, w * s - s - 1, h * s - s - 1),
            radius=(h // 2) * s,
            fill=_hex_rgba("#121316", 255),
            outline=_hex_rgba(BORDER_DEFAULT, 255),
            width=s,
        )
        dot_col = SUCCESS_GLOW if self._online else "#71717A"
        cx, cy = 18 * s, (h // 2) * s
        if self._online:
            glow = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse((cx - 7 * s, cy - 7 * s, cx + 7 * s, cy + 7 * s), fill=_hex_rgba(SUCCESS_GLOW, 150))
            glow = glow.filter(ImageFilter.GaussianBlur(radius=3 * s))
            img = Image.alpha_composite(img, glow)
            d = ImageDraw.Draw(img)
        d.ellipse((cx - 3.5 * s, cy - 3.5 * s, cx + 3.5 * s, cy + 3.5 * s), fill=_hex_rgba(dot_col, 255))

        self._img = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._img)
        self.create_text(30, h / 2.0, text=self._label, fill=TEXT_SECONDARY if self._online else TEXT_MUTED, font=self._font, anchor="w")


class FinexSpeedGauge(tk.Canvas):
    """Finex centerpiece 270-degree Cyan Arc Speedometer Gauge with radial glow & needle."""

    def __init__(
        self,
        parent: tk.Widget,
        size: int = 266,
        bg: str = BG_CHROME,
        num_font=("Plus Jakarta Sans Light", 34),
        dec_font=("Plus Jakarta Sans Light", 14),
        sub_font=("Plus Jakarta Sans Medium", 8),
    ) -> None:
        super().__init__(parent, width=size, height=size - 16, bg=bg, bd=0, highlightthickness=0)
        self._size = size
        self._h = size - 16
        self._bg = bg
        self._num_font = num_font
        self._dec_font = dec_font
        self._sub_font = sub_font
        self._value = 0.0
        self._max_val = 240.0
        self._subtitle = "REAL FPS"
        self._halo_img: Optional[ImageTk.PhotoImage] = None
        self._arc_img: Optional[ImageTk.PhotoImage] = None
        self._build_halo()
        self._draw()

    def _build_halo(self) -> None:
        w, h = self._size, self._h
        img = Image.new("RGBA", (w, h), _hex_rgba(self._bg, 255))
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        cx, cy = w // 2, int(h * 0.50)
        r = int(w * 0.38)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=_hex_rgba(CYAN_500, 34))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=34))
        img = Image.alpha_composite(img, glow)
        self._halo_img = ImageTk.PhotoImage(img)

    def set_reading(self, value: float, max_val: float = 240.0, subtitle: str = "REAL FPS") -> None:
        self._value = max(0.0, value)
        self._max_val = max(10.0, max_val)
        self._subtitle = subtitle
        self._draw()

    def _draw(self) -> None:
        w, h = self._size, self._h
        s = 3
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        cx = (w * s) / 2.0
        cy = (h * s) * 0.52
        rad = (w * s) * 0.41

        # Finex 270-degree dial: starts at 135 deg (bottom-left), sweeps clockwise 270 deg to 45 deg (bottom-right)
        start_deg = 135.0
        sweep_deg = 270.0
        frac = min(1.0, self._value / self._max_val)

        # Background hairline track
        track_pts = []
        steps = 90
        for i in range(steps + 1):
            ang = math.radians(start_deg + (i / steps) * sweep_deg)
            track_pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.line(track_pts, fill=_hex_rgba(ZINC_800, 220), width=max(3, 2 * s))

        # Radial tick marks inside dial (8 ticks like Finex)
        for i in range(9):
            ang = math.radians(start_deg + (i / 8.0) * sweep_deg)
            r_out = rad - 7 * s
            r_in = rad - 16 * s
            p1 = (cx + r_out * math.cos(ang), cy + r_out * math.sin(ang))
            p2 = (cx + r_in * math.cos(ang), cy + r_in * math.sin(ang))
            d.line([p1, p2], fill=_hex_rgba("#383840", 210), width=max(2, s))

        # Active sweeping Cyan gradient arc (#22D3EE bright tail -> #0E7490 head)
        active_steps = max(2, int(steps * frac))
        if frac > 0.005:
            # Subtle arc glow
            aglow = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
            agd = ImageDraw.Draw(aglow)
            apts = [track_pts[i] for i in range(min(len(track_pts), active_steps + 1))]
            if len(apts) >= 2:
                agd.line(apts, fill=_hex_rgba(CYAN_400, 95), width=8 * s)
                aglow = aglow.filter(ImageFilter.GaussianBlur(radius=3 * s))
                img = Image.alpha_composite(img, aglow)
                d = ImageDraw.Draw(img)

            for i in range(min(len(track_pts) - 1, active_steps)):
                t = i / max(1, active_steps)
                col = _blend(CYAN_400, CYAN_700, t * 0.65)
                d.line([track_pts[i], track_pts[i + 1]], fill=_hex_rgba(col, 255), width=max(5, 3 * s))

        # Sleek glowing white needle from center hub
        n_ang = math.radians(start_deg + frac * sweep_deg)
        n_len = rad - 8 * s
        nx = cx + n_len * math.cos(n_ang)
        ny = cy + n_len * math.sin(n_ang)
        d.line([(cx, cy), (nx, ny)], fill=_hex_rgba(PURE_WHITE, 235), width=max(3, int(1.6 * s)))
        hub_r = 5 * s
        d.ellipse((cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r), fill=_hex_rgba(BG_CHROME, 255), outline=_hex_rgba(PURE_WHITE, 255), width=2 * s)

        self._arc_img = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
        self.delete("all")
        if self._halo_img:
            self.create_image(0, 0, anchor="nw", image=self._halo_img)
        self.create_image(0, 0, anchor="nw", image=self._arc_img)

        # Crisp large light-weight Finex numeric readout below hub
        whole = int(self._value)
        dec = int(round((self._value - whole) * 10)) % 10
        y_num = h * 0.80
        self.create_text(w * 0.49, y_num, text=f"{whole}", fill=PURE_WHITE, font=self._num_font, anchor="e")
        self.create_text(w * 0.50, y_num + 7, text=f".{dec}", fill=TEXT_MUTED, font=self._dec_font, anchor="w")
        self.create_text(w * 0.50, h - 10, text=self._subtitle, fill=TEXT_DIM, font=self._sub_font)


class FinexSparkCard(FinexCard):
    """Finex right-column metric card with tinted icon square & sparkline or bar."""

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        unit: str,
        icon_name: str,
        accent: str,
        tint_bg: str,
        tint_border: str,
        icons: IconLibrary,
        mode: str = "spark",
        parent_bg: str = BG_CHROME,
        val_font=("Plus Jakarta Sans Light", 20),
        unit_font=("Plus Jakarta Sans", 8),
        label_font=("Plus Jakarta Sans Medium", 7),
    ) -> None:
        super().__init__(parent, bg=BG_SURFACE, border=BORDER_SUBTLE, parent_bg=parent_bg, radius=RADIUS_MD, padx=14, pady=12)
        self._accent = accent
        self._mode = mode
        self._history: List[float] = []
        self._bar_frac = 0.0
        self._icon_img = icons.get(icon_name, accent, size=15, stroke=1.8)

        # Header: Left tinted rounded icon box | Right subtle uppercase label
        hdr = tk.Frame(self.body, bg=BG_SURFACE)
        hdr.pack(fill="x", pady=(0, 8))
        well = tk.Canvas(hdr, width=30, height=30, bg=BG_SURFACE, bd=0, highlightthickness=0)
        well.pack(side="left")
        self._well_bg = _render_rounded_rect(30, 30, 8, tint_bg, tint_border, BG_SURFACE, 1)
        well.create_image(0, 0, anchor="nw", image=self._well_bg)
        well.create_image(15, 15, image=self._icon_img)

        tk.Label(hdr, text=title, bg=BG_SURFACE, fg=TEXT_DIM, font=label_font).pack(side="right", anchor="n")

        # Main Value + Unit
        val_row = tk.Frame(self.body, bg=BG_SURFACE)
        val_row.pack(fill="x", pady=(0, 6))
        self.lbl_val = tk.Label(val_row, text="--", bg=BG_SURFACE, fg=PURE_WHITE, font=val_font, anchor="w")
        self.lbl_val.pack(side="left")
        self.lbl_unit = tk.Label(val_row, text=f" {unit}", bg=BG_SURFACE, fg=TEXT_MUTED, font=unit_font)
        self.lbl_unit.pack(side="left", pady=(7, 0))

        # Mini Sparkline or Progress Bar
        self._viz = tk.Canvas(self.body, height=24 if mode == "spark" else 8, bg=BG_SURFACE, bd=0, highlightthickness=0)
        self._viz.pack(fill="x")
        self._viz.bind("<Configure>", lambda _e: self._draw_viz())

    def update_metric(self, text_val: str, numeric_val: float, max_ref: float = 100.0, unit_override: Optional[str] = None) -> None:
        self.lbl_val.configure(text=text_val)
        if unit_override is not None:
            self.lbl_unit.configure(text=f" {unit_override}")
        if self._mode == "spark":
            self._history.append(max(0.0, numeric_val))
            if len(self._history) > 22:
                self._history.pop(0)
        else:
            self._bar_frac = max(0.0, min(1.0, numeric_val / max(1.0, max_ref)))
        self._draw_viz()

    def _draw_viz(self) -> None:
        c = self._viz
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 24 or h < 4:
            return
        if self._mode == "bar":
            y = h / 2.0
            c.create_line(0, y, w, y, fill=ZINC_800, width=3, capstyle="round")
            fill_w = max(4.0, w * self._bar_frac)
            c.create_line(0, y, fill_w, y, fill=self._accent, width=3, capstyle="round")
            return

        if len(self._history) < 2:
            c.create_line(0, h - 3, w, h - 3, fill=BORDER_DEFAULT, width=1)
            return

        mx = max(max(self._history), 1.0) * 1.15
        mn = min(self._history) * 0.75
        span = max(1.0, mx - mn)
        n = len(self._history)
        coords: List[Tuple[float, float]] = []
        for i, v in enumerate(self._history):
            x = (i / max(1, n - 1)) * w
            y = (h - 2) - ((v - mn) / span) * (h - 5)
            coords.append((x, y))

        fill_col = _blend(BG_SURFACE, self._accent, 0.16)
        poly: List[float] = [coords[0][0], h]
        for x, y in coords:
            poly.extend([x, y])
        poly.extend([coords[-1][0], h])
        c.create_polygon(*poly, fill=fill_col, outline="")

        flat: List[float] = []
        for x, y in coords:
            flat.extend([x, y])
        c.create_line(*flat, fill=self._accent, width=1.6, joinstyle="round")


class ToggleSwitch(tk.Canvas):
    """Anti-aliased 4x supersampled Finex pill toggle switch with keyboard focus ring."""

    def __init__(
        self,
        parent: tk.Widget,
        variable: tk.BooleanVar,
        command: Optional[Callable[[], None]] = None,
        bg: str = BG_SURFACE,
    ) -> None:
        super().__init__(parent, width=42, height=24, bg=bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1)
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

        track_bg = CYAN_400 if on else ZINC_800
        border = BORDER_FOCUS if self._focused else (CYAN_400 if on else BORDER_STRONG)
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
        knob = PURE_BLACK if on else PURE_WHITE
        d.ellipse((kx - kr, ky - kr, kx + kr, ky + kr), fill=_hex_rgba(knob, 255))

        self._img = ImageTk.PhotoImage(img.resize((w, h), Image.Resampling.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._img)


class SegmentedControl(tk.Frame):
    """Finex pill-capsule segmented option selector."""

    def __init__(
        self,
        parent: tk.Widget,
        options: Sequence[Tuple[str, str]],
        variable: tk.StringVar,
        command: Optional[Callable[[str], None]] = None,
        parent_bg: str = BG_SURFACE,
        font=("Plus Jakarta Sans Medium", 8),
        pady: int = 5,
        padx: int = 11,
    ) -> None:
        super().__init__(parent, bg=BG_CONTROL, highlightbackground=BORDER_DEFAULT, highlightthickness=1)
        self._var = variable
        self._cmd = command
        self._items: Dict[str, tk.Label] = {}

        for val, label in options:
            lbl = tk.Label(
                self,
                text=label,
                bg=BG_CONTROL,
                fg=TEXT_MUTED,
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
                lbl.configure(bg=PURE_WHITE, fg=PURE_BLACK)
            else:
                lbl.configure(bg=BG_CONTROL, fg=TEXT_MUTED)


class InteractiveTelemetryChart(tk.Canvas):
    """Finex Void Black high-DPI real-time area chart with hover crosshair tooltip."""

    def __init__(
        self,
        parent: tk.Widget,
        height: int = 152,
        max_points: int = 60,
        y_max: float = 240.0,
        line_color: str = CYAN_400,
        secondary_color: str = SECONDARY_ACCENT,
        bg: str = BG_SURFACE,
        unit: str = " fps",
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

    def configure_scale(self, y_max: float, line_color: str, secondary_color: str = SECONDARY_ACCENT, unit: str = " fps") -> None:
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

        pl, pr, pt, pb = 36, 12, 14, 20
        cw = w - pl - pr
        ch = h - pt - pb

        peak = max(self._primary) if self._primary else 0.0
        y_cap = max(self._y_max, peak * 1.15)

        for frac in (0.0, 0.33, 0.66, 1.0):
            y = pt + ch * (1.0 - frac)
            self.create_line(pl, y, w - pr, y, fill="#19191D", width=1)
            val = int(round(y_cap * frac))
            self.create_text(pl - 8, y, text=f"{val}", fill=TEXT_DIM, font=(self._mono_font, 7), anchor="e")

        self.create_text(pl, h - 6, text="60s ago", fill=TEXT_DIM, font=(self._mono_font, 7), anchor="w")
        self.create_text(w - pr, h - 6, text="now", fill=TEXT_DIM, font=(self._mono_font, 7), anchor="e")

        n = len(self._primary)
        if n < 2:
            self.create_text(
                pl + cw / 2,
                pt + ch / 2,
                text="Menunggu sampel telemetri aktif...",
                fill=TEXT_DIM,
                font=("Plus Jakarta Sans", 8),
            )
            return

        if len(self._secondary) >= 2:
            m = len(self._secondary)
            s_pts: List[float] = []
            for i, v in enumerate(self._secondary):
                x = pl + (i / max(1, m - 1)) * cw
                y = pt + ch * (1.0 - min(1.0, v / y_cap))
                s_pts.extend([x, y])
            self.create_line(*s_pts, fill=self._secondary_color, width=1.2, dash=(4, 4))

        coords: List[Tuple[float, float]] = []
        for i, v in enumerate(self._primary):
            x = pl + (i / max(1, n - 1)) * cw
            y = pt + ch * (1.0 - min(1.0, v / y_cap))
            coords.append((x, y))

        base_y = pt + ch
        for step in range(4):
            t = (step + 1) / 4.0
            fill_col = _blend(self._bg, self._line_color, 0.05 + (1.0 - t) * 0.16)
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

        lx, ly = coords[-1]
        self.create_oval(lx - 4, ly - 4, lx + 4, ly + 4, fill=PURE_WHITE, outline=self._line_color, width=2)

        if self._hover_idx is not None and 0 <= self._hover_idx < len(coords):
            hx, hy = coords[self._hover_idx]
            hval = self._primary[self._hover_idx]
            self.create_line(hx, pt, hx, base_y, fill=BORDER_STRONG, width=1, dash=(3, 3))
            self.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill=self._line_color, outline=PURE_WHITE, width=1.5)
            sec_txt = f"  |  2nd {self._secondary[self._hover_idx]:.0f}{self._unit}" if self._hover_idx < len(self._secondary) else ""
            tip = f"{hval:.1f}{self._unit}{sec_txt}"
            tx = min(w - pr - 64, max(pl + 64, hx))
            ty = max(pt + 12, hy - 18)
            bw = max(72, len(tip) * 6 + 14)
            self.create_rectangle(tx - bw / 2, ty - 10, tx + bw / 2, ty + 10, fill=ZINC_900, outline=BORDER_STRONG, width=1)
            self.create_text(tx, ty, text=tip, fill=PURE_WHITE, font=(self._mono_font, 7, "bold"))


class CoreMapWidget(tk.Canvas):
    """Finex dark-zinc Intel Hybrid CPU Core Map (P-Cores Cyan vs E-Cores Dim)."""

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
                fill, brd, fg = ACCENT_SUBTLE, CYAN_400, PURE_WHITE
            elif active:
                fill, brd, fg = SUCCESS_SUBTLE, SUCCESS, PURE_WHITE
            else:
                fill, brd, fg = BG_CONTROL, BORDER_SUBTLE, TEXT_DIM
            self.create_rectangle(x1, 4, x2, h - 22, fill=fill, outline=brd, width=1)
            self.create_text((x1 + x2) / 2, (4 + h - 22) / 2, text=f"{i}", fill=fg, font=("Cascadia Mono", 7, "bold"))
            self.create_text((x1 + x2) / 2, h - 10, text="P" if is_p else "E", fill=CYAN_400 if is_p else TEXT_DIM, font=("Cascadia Mono", 7))


class DiagonalStripeBackdrop(tk.Canvas):
    """Finex subtle -45 deg diagonal micro-stripe void background (.bg-stripes)."""

    def __init__(self, parent: tk.Widget, bg: str = BG_APP) -> None:
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self._bg = bg
        self.bind("<Configure>", self._draw)

    def _draw(self, _e=None) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 20:
            return
        step = 36
        # Subtle white/1.5% micro-stripe (#0B0B0D on #020202)
        for offset in range(-h, w + h, step):
            self.create_line(offset, 0, offset + h, h, fill="#0B0B0D", width=1)
