"""NitroCore v5.0 Design Tokens (Finex Void Black + Cyan/Purple/Emerald).

Inspired by finex-internet.aura.build:
- Deep Void Black (#020202) canvas with subtle diagonal micro-stripes
- Near-Black Cockpit Frame (#0A0A0A) & Zinc-900 (#111113 / #18181B) cards
- Hairline white/10 (#1F1F22) & white/5 (#141416) structural borders
- Full-pill buttons (Solid White #FFFFFF, Glowing Cyan Beam, Tinted Cyan, Dark Zinc)
- Native bundled Plus Jakarta Sans + Oswald TTF fonts via Win32 FR_PRIVATE
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

# ---------------------------------------------------------------------------
# Layer 1: Finex Void & Zinc Primitives
# ---------------------------------------------------------------------------
VOID_BLACK = "#020202"
FRAME_BLACK = "#0A0A0A"
CARD_BLACK = "#111113"
ZINC_900 = "#18181B"
ZINC_850 = "#1E1E22"
ZINC_800 = "#27272A"
ZINC_700 = "#3F3F46"
ZINC_500 = "#71717A"
ZINC_400 = "#A1A1AA"
ZINC_300 = "#D4D4D8"
ZINC_200 = "#E4E4E7"
PURE_WHITE = "#FFFFFF"
PURE_BLACK = "#000000"

CYAN_300 = "#67E8F9"
CYAN_400 = "#22D3EE"
CYAN_500 = "#06B6D4"
CYAN_700 = "#0E7490"
CYAN_TINT = "#082228"
CYAN_BORDER = "#14515F"

PURPLE_400 = "#C084FC"
PURPLE_500 = "#A855F7"
PURPLE_TINT = "#1C1126"
PURPLE_BORDER = "#4C1D95"

EMERALD_400 = "#34D399"
EMERALD_500 = "#10B981"
GREEN_500 = "#22C55E"
EMERALD_TINT = "#092118"
EMERALD_BORDER = "#14532D"

AMBER_400 = "#F59E0B"

CRIMSON_400 = "#F43F5E"
CRIMSON_300 = "#FDA4AF"
CRIMSON_TINT = "#291018"
CRIMSON_BORDER = "#5B1F30"

# ---------------------------------------------------------------------------
# Layer 2: Semantic Tokens
# ---------------------------------------------------------------------------
BG_APP = VOID_BLACK
BG_CHROME = FRAME_BLACK
BG_SURFACE = CARD_BLACK
BG_ELEVATED = ZINC_900
BG_HOVER = ZINC_850
BG_CONTROL = "#0D0D0F"
BG_PILL = "#141417"
BG_PILL_ACTIVE = "#26262B"

BORDER_SUBTLE = "#17171A"
BORDER_DEFAULT = "#222226"
BORDER_STRONG = "#323238"
BORDER_FOCUS = CYAN_400

TEXT_PRIMARY = PURE_WHITE
TEXT_SECONDARY = ZINC_300
TEXT_MUTED = ZINC_400
TEXT_DIM = ZINC_500
TEXT_ON_WHITE = PURE_BLACK

ACCENT = CYAN_400
ACCENT_HOVER = CYAN_300
ACCENT_SUBTLE = CYAN_TINT
ACCENT_BORDER = CYAN_BORDER

SECONDARY_ACCENT = PURPLE_500
SECONDARY_TINT = PURPLE_TINT
SECONDARY_BORDER = PURPLE_BORDER

SUCCESS = EMERALD_500
SUCCESS_GLOW = GREEN_500
SUCCESS_SUBTLE = EMERALD_TINT
SUCCESS_BORDER = EMERALD_BORDER

WARNING = AMBER_400

DANGER = CRIMSON_400
DANGER_TEXT = CRIMSON_300
DANGER_SUBTLE = CRIMSON_TINT
DANGER_BORDER = CRIMSON_BORDER

RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_LG = 14
RADIUS_PILL = 999

_FONTS_REGISTERED = False


def register_bundled_fonts() -> None:
    """Register bundled Plus Jakarta Sans & Oswald TTFs privately for this process."""
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    try:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        fonts_dir = base / "msi_booster" / "fonts"
        if not fonts_dir.exists():
            fonts_dir = Path(__file__).resolve().parent / "fonts"
        if fonts_dir.exists():
            gdi32 = ctypes.windll.gdi32
            FR_PRIVATE = 0x10
            for ttf in sorted(fonts_dir.glob("*.ttf")):
                gdi32.AddFontResourceExW(str(ttf.resolve()), FR_PRIVATE, 0)
        _FONTS_REGISTERED = True
    except Exception:
        pass


class Typography:
    """Resolves Finex Plus Jakarta Sans + Oswald + Cascadia Mono hierarchy."""

    def __init__(self, root: tk.Tk) -> None:
        try:
            fams = set(tkfont.families(root))
        except Exception:
            fams = set()

        self.sans = "Plus Jakarta Sans" if "Plus Jakarta Sans" in fams else (
            "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
        )
        self.sans_light = "Plus Jakarta Sans Light" if "Plus Jakarta Sans Light" in fams else self.sans
        self.sans_medium = "Plus Jakarta Sans Medium" if "Plus Jakarta Sans Medium" in fams else self.sans
        self.sans_semi = "Plus Jakarta Sans SemiBold" if "Plus Jakarta Sans SemiBold" in fams else self.sans
        self.oswald = "Oswald SemiBold" if "Oswald SemiBold" in fams else (
            "Oswald" if "Oswald" in fams else self.sans
        )
        self.mono_family = (
            "Cascadia Mono" if "Cascadia Mono" in fams else ("Consolas" if "Consolas" in fams else "Courier New")
        )

        self.brand = (self.sans_semi, 12, "bold")
        self.display = (self.oswald, 18)
        self.h1 = (self.sans_semi, 15)
        self.h2 = (self.sans_semi, 11)
        self.h3 = (self.sans_medium, 10)
        self.body = (self.sans, 9)
        self.body_med = (self.sans_medium, 9)
        self.body_bold = (self.sans_semi, 9)
        self.caption = (self.sans, 8)
        self.caption_med = (self.sans_medium, 8)
        self.caption_bold = (self.sans_semi, 8)

        self.gauge_num = (self.sans_light, 34)
        self.gauge_dec = (self.sans_light, 14)
        self.metric_xl = (self.sans_light, 22)
        self.metric_lg = (self.sans_light, 17)
        self.metric_md = (self.sans_medium, 11)
        self.mono = (self.mono_family, 9)
        self.mono_sm = (self.mono_family, 8)
        self.mono_xs = (self.mono_family, 7)


def apply_windows_dark_chrome(root: tk.Tk) -> None:
    """Apply pure Void Black (#020202) native Windows 11 titlebar via DWM."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        dwm = ctypes.windll.dwmapi

        dark = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))

        # #020202 -> COLORREF 0x00020202
        caption_color = ctypes.c_int(0x00020202)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))

        text_color = ctypes.c_int(0x00FFFFFF)
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_color), ctypes.sizeof(text_color))

        border_color = ctypes.c_int(0x00262222)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_color), ctypes.sizeof(border_color))
    except Exception:
        pass
