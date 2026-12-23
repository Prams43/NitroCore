"""NitroCore v4.0 three-layer design tokens (UI/UX Pro Max + Fluent Dark).

Palette preserves NitroCore's signature Obsidian + Ice Cyan identity while
enforcing WCAG AA (>= 4.5:1) contrast on every text role and consistent 4/8px
spacing rhythm across the entire desktop console.
"""

from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import font as tkfont

# ---------------------------------------------------------------------------
# Layer 1: Primitive Colors (Obsidian + Ice Cyan)
# ---------------------------------------------------------------------------
OBSIDIAN_950 = "#080A0F"
OBSIDIAN_900 = "#0A0D13"
OBSIDIAN_850 = "#0E121A"
OBSIDIAN_800 = "#131924"
OBSIDIAN_750 = "#18202E"
OBSIDIAN_700 = "#1E2839"
OBSIDIAN_600 = "#2C3950"

SLATE_50 = "#F1F5F9"
SLATE_200 = "#CBD5E1"
SLATE_300 = "#A8B5C9"
SLATE_400 = "#8494AD"  # 5.9:1 on OBSIDIAN_850 (passes WCAG AA 4.5:1)
SLATE_500 = "#66768F"

CYAN_400 = "#38BDF8"
CYAN_300 = "#67D1FC"
CYAN_500 = "#0EA5E9"
CYAN_950 = "#0B2434"
CYAN_INK = "#06121A"

EMERALD_400 = "#10B981"
EMERALD_300 = "#34D399"
EMERALD_950 = "#0B2920"
EMERALD_800 = "#154738"

AMBER_400 = "#F59E0B"
AMBER_950 = "#2E2008"

CRIMSON_400 = "#F43F5E"
CRIMSON_300 = "#FDA4AF"
CRIMSON_950 = "#2B1119"
CRIMSON_800 = "#542030"

# ---------------------------------------------------------------------------
# Layer 2: Semantic Tokens
# ---------------------------------------------------------------------------
BG_APP = OBSIDIAN_950
BG_CHROME = OBSIDIAN_900
BG_SURFACE = OBSIDIAN_850
BG_ELEVATED = OBSIDIAN_800
BG_HOVER = OBSIDIAN_750
BG_CONTROL = "#111722"

BORDER_SUBTLE = "#1B2333"
BORDER_DEFAULT = OBSIDIAN_700
BORDER_STRONG = OBSIDIAN_600
BORDER_FOCUS = CYAN_400

TEXT_PRIMARY = SLATE_50
TEXT_SECONDARY = SLATE_300
TEXT_MUTED = SLATE_400
TEXT_ON_ACCENT = CYAN_INK

ACCENT = CYAN_400
ACCENT_HOVER = CYAN_300
ACCENT_SUBTLE = CYAN_950

SUCCESS = EMERALD_400
SUCCESS_SUBTLE = EMERALD_950
SUCCESS_BORDER = EMERALD_800

WARNING = AMBER_400
WARNING_SUBTLE = AMBER_950

DANGER = CRIMSON_400
DANGER_TEXT = CRIMSON_300
DANGER_SUBTLE = CRIMSON_950
DANGER_BORDER = CRIMSON_800

# ---------------------------------------------------------------------------
# Layer 3: Spacing, Radius & Typography Tokens (4/8px rhythm)
# ---------------------------------------------------------------------------
SPACE_1 = 4
SPACE_2 = 8
SPACE_3 = 12
SPACE_4 = 16
SPACE_5 = 20
SPACE_6 = 24

RADIUS_SM = 6
RADIUS_MD = 8
RADIUS_LG = 11


class Typography:
    """Resolves crisp Windows 11 Fluent / Cascadia fonts with clean fallbacks."""

    def __init__(self, root: tk.Tk) -> None:
        try:
            fams = set(tkfont.families(root))
        except Exception:
            fams = set()

        self.display_family = (
            "Segoe UI Variable Display"
            if "Segoe UI Variable Display" in fams
            else ("Segoe UI" if "Segoe UI" in fams else "Arial")
        )
        self.body_family = (
            "Segoe UI Variable Text"
            if "Segoe UI Variable Text" in fams
            else ("Segoe UI" if "Segoe UI" in fams else "Arial")
        )
        self.mono_family = (
            "Cascadia Mono"
            if "Cascadia Mono" in fams
            else ("Consolas" if "Consolas" in fams else "Courier New")
        )

        self.brand = (self.display_family, 13, "bold")
        self.h1 = (self.display_family, 14, "bold")
        self.h2 = (self.display_family, 11, "bold")
        self.h3 = (self.body_family, 10, "bold")
        self.body = (self.body_family, 9)
        self.body_bold = (self.body_family, 9, "bold")
        self.caption = (self.body_family, 8)
        self.caption_bold = (self.body_family, 8, "bold")

        self.metric_xl = (self.mono_family, 20, "bold")
        self.metric_lg = (self.mono_family, 15, "bold")
        self.metric_md = (self.mono_family, 10, "bold")
        self.mono = (self.mono_family, 9)
        self.mono_sm = (self.mono_family, 8)
        self.mono_xs = (self.mono_family, 7)


def apply_windows_dark_chrome(root: tk.Tk) -> None:
    """Apply Windows 11 native Obsidian dark titlebar & border via DWM API."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()
        dwm = ctypes.windll.dwmapi

        # DWMWA_USE_IMMERSIVE_DARK_MODE (20)
        dark = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))

        # COLORREF is 0x00BBGGRR: BG_CHROME #0A0D13 -> 0x00130D0A
        caption_color = ctypes.c_int(0x00130D0A)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))

        # DWMWA_TEXT_COLOR (36): SLATE_50 #F1F5F9 -> 0x00F9F5F1
        text_color = ctypes.c_int(0x00F9F5F1)
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_color), ctypes.sizeof(text_color))

        # DWMWA_BORDER_COLOR (34): BORDER_DEFAULT #1E2839 -> 0x0039281E
        border_color = ctypes.c_int(0x0039281E)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_color), ctypes.sizeof(border_color))
    except Exception:
        pass
