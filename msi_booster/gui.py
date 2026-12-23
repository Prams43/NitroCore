"""NitroCore v4.0 Desktop Operations Console.

Built with UI/UX Pro Max (Operations App Shell, density 8, 3-layer design
tokens, WCAG AA contrast >= 4.5:1, hover-interactive telemetry charts, keyboard
focus rings) and Hallmark visual discipline (zero emojis, zero card-in-card,
zero tracked-capital eyebrows, crisp Lucide-style vector icons, Windows 11
native dark chrome).
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Dict, List, Optional, Tuple

from . import __version__
from .adb_engine import AdbEngine, FpsSample, GuestBloatSummary
from .config_engine import BlueStacksConfig, InstanceInfo
from .cpu_pinner import (
    ABOVE_NORMAL_PRIORITY_CLASS,
    HIGH_PRIORITY_CLASS,
    NORMAL_PRIORITY_CLASS,
    CpuTopology,
    TimerResolutionGuard,
    detect_cpu_topology,
    find_emulator_processes,
    pin_emulator_processes,
)
from .icons import IconLibrary
from .smart_launch import smart_launch
from .telemetry import CpuLoadSampler, get_ram_usage, query_cpu_clock_and_temp
from .tokens import (
    ACCENT,
    ACCENT_SUBTLE,
    BG_APP,
    BG_CHROME,
    BG_CONTROL,
    BG_ELEVATED,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_SUBTLE,
    DANGER,
    DANGER_TEXT,
    SUCCESS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARNING,
    Typography,
    apply_windows_dark_chrome,
)
from .ui_widgets import (
    AmbientFieldAnimator,
    CoreMapWidget,
    InteractiveTelemetryChart,
    PillButton,
    RoundedCard,
    SegmentedBarWidget,
    SegmentedControl,
    ToggleSwitch,
    create_brand_logo,
)
from .vm_engine import (
    VmEngine,
    open_nvidia_control_panel,
    query_nvidia_gpu_status,
)


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _mask_indices(mask: int, total: int) -> List[int]:
    return [i for i in range(total) if mask & (1 << i)]


class NitroCoreApp:
    """NitroCore v4.0 Operations Console for MSI App Player."""

    TABS: List[Tuple[str, str, str]] = [
        ("overview", "Overview", "grid"),
        ("engine", "Engine", "sliders"),
        ("hardware", "Hardware", "cpu"),
        ("android", "Android", "smartphone"),
        ("telemetry", "Telemetry", "terminal"),
    ]

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"NitroCore v{__version__}")
        self.root.configure(bg=BG_APP)
        self.root.geometry("1140x670")
        self.root.minsize(940, 540)

        self.typo = Typography(root)
        self.icons = IconLibrary()
        self._logo_img = create_brand_logo(26)

        # Core modules
        self.cfg = BlueStacksConfig()
        self.vm = VmEngine()
        self.topo: CpuTopology = detect_cpu_topology()
        self.instances: List[InstanceInfo] = self.cfg.list_instances()
        self.active_instance: Optional[InstanceInfo] = self.instances[0] if self.instances else None
        self.adb = AdbEngine(port=self.active_instance.adb_port if self.active_instance else 5555)
        self.timer_guard = TimerResolutionGuard()
        self.cpu_sampler = CpuLoadSampler()

        # Runtime state
        self._active_tab = "overview"
        self._wave_mode = tk.StringVar(value="fps")
        self._monitor_running = False
        self._guard_running = False
        self._monitor_after_id: Optional[str] = None
        self._guard_after_id: Optional[str] = None
        self._pulse_after_id: Optional[str] = None
        self._thermal_after_id: Optional[str] = None
        self._ambient_animators: List[AmbientFieldAnimator] = []
        self._tab_widgets: Dict[str, Tuple[tk.Frame, tk.Label, tk.Label, tk.Frame, str]] = {}
        self._page_frames: Dict[str, tk.Frame] = {}
        self._recent_logs: List[str] = []
        self._closed = False

        # Control variables (safe RTX 3060 + i7-12700H optimal defaults)
        inst0 = self.active_instance
        self.var_instance = tk.StringVar(value=inst0.name if inst0 else "Pie64")
        self.var_fps = tk.StringVar(value=str(max(300, inst0.max_fps) if inst0 else 300))

        self.var_renderer = tk.StringVar(value=(inst0.graphics_renderer if inst0 else "vlcn") or "vlcn")
        self.var_astc = tk.StringVar(value=(inst0.astc_mode if inst0 else "disabled") or "disabled")
        self.var_cpus = tk.StringVar(value=str(inst0.cpus if inst0 else 6))
        self.var_ram = tk.StringVar(value=str(inst0.ram_mb if inst0 else 8192))

        self.var_disable_imgd = tk.BooleanVar(value=True)
        self.var_disable_dedup = tk.BooleanVar(value=True)
        self.var_disable_bloat = tk.BooleanVar(value=True)
        self.var_quiet_logs = tk.BooleanVar(value=True)
        self.var_disable_gamepad = tk.BooleanVar(value=False)

        self.var_affinity = tk.StringVar(value="p_all" if self.topo.is_hybrid else "all")
        self.var_priority = tk.StringVar(value="high")
        self.var_timer_1ms = tk.BooleanVar(value=True)
        self.var_auto_guard = tk.BooleanVar(value=False)

        self.var_vm_spec = tk.BooleanVar(value=True)
        self.var_vm_kvm = tk.BooleanVar(value=False)
        self.var_vm_vpid = tk.BooleanVar(value=False)
        self.var_vm_gpu = tk.BooleanVar(value=True)

        self.var_and_anim_off = tk.BooleanVar(value=True)
        self.var_and_sf_lat = tk.BooleanVar(value=True)
        self.var_and_kernel = tk.BooleanVar(value=True)
        self.var_and_trim = tk.BooleanVar(value=True)

        self._setup_styles()
        self._build_layout()
        self._build_overview_tab()
        self._build_engine_tab()
        self._build_hardware_tab()
        self._build_android_tab()
        self._build_telemetry_tab()

        self._select_tab("overview")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Apply Windows 11 native Obsidian title bar right after window maps
        self.root.after(20, lambda: apply_windows_dark_chrome(self.root))

        # Initial background scan & live loops
        self._run_bg(self._initial_scan)
        self._schedule_system_pulse()
        self._schedule_thermal_poll()

    # =========================================================================
    # STYLES & HELPERS
    # =========================================================================
    def _setup_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Shot.Vertical.TScrollbar",
            background="#1D2738",
            troughcolor=BG_APP,
            bordercolor=BG_APP,
            arrowcolor=TEXT_MUTED,
            darkcolor="#1D2738",
            lightcolor="#1D2738",
            relief="flat",
        )
        style.map(
            "Shot.Vertical.TScrollbar",
            background=[("active", "#2D3C56"), ("pressed", ACCENT)],
        )

    def _safe_after(self, delay_ms: int, fn) -> Optional[str]:
        if self._closed:
            return None
        try:
            return self.root.after(delay_ms, fn)
        except (RuntimeError, tk.TclError):
            return None

    def _hairline(self, parent: tk.Widget, color: str = BORDER_SUBTLE, pady: Tuple[int, int] = (8, 8)) -> None:
        tk.Frame(parent, bg=color, height=1).pack(fill="x", pady=pady)

    def _switch_row(
        self,
        parent: tk.Widget,
        title: str,
        desc: str,
        var: tk.BooleanVar,
        command=None,
        divider: bool = True,
    ) -> None:
        row = tk.Frame(parent, bg=BG_SURFACE)
        row.pack(fill="x", pady=5)
        left = tk.Frame(row, bg=BG_SURFACE)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text=title, bg=BG_SURFACE, fg=TEXT_PRIMARY, font=self.typo.body_bold, anchor="w").pack(fill="x")
        tk.Label(
            left,
            text=desc,
            bg=BG_SURFACE,
            fg=TEXT_MUTED,
            font=self.typo.caption,
            anchor="w",
            wraplength=320,
            justify="left",
        ).pack(fill="x", pady=(1, 0))
        ToggleSwitch(row, variable=var, command=command, bg=BG_SURFACE).pack(side="right", anchor="center")
        if divider:
            tk.Frame(parent, bg=BORDER_SUBTLE, height=1).pack(fill="x", pady=(3, 0))

    def _card_header(
        self,
        parent: tk.Widget,
        title: str,
        subtitle: Optional[str] = None,
        icon: Optional[str] = None,
        accent: str = ACCENT,
    ) -> tk.Frame:
        hdr = tk.Frame(parent, bg=BG_SURFACE)
        hdr.pack(fill="x", pady=(0, 10))
        left = tk.Frame(hdr, bg=BG_SURFACE)
        left.pack(side="left", fill="x", expand=True)
        title_row = tk.Frame(left, bg=BG_SURFACE)
        title_row.pack(fill="x")
        if icon:
            img = self.icons.get(icon, accent, size=15, stroke=1.8)
            tk.Label(title_row, image=img, bg=BG_SURFACE, bd=0).pack(side="left", padx=(0, 7))
        tk.Label(title_row, text=title, bg=BG_SURFACE, fg=TEXT_PRIMARY, font=self.typo.h2, anchor="w").pack(side="left")
        if subtitle:
            tk.Label(left, text=subtitle, bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(
                fill="x", pady=(2, 0)
            )
        return hdr

    # =========================================================================
    # ROOT SHELL: TOP COMMAND DECK + LEFT SCROLLABLE OPS + RIGHT TELEMETRY DOCK
    # =========================================================================
    def _build_layout(self) -> None:
        # ---- TOP COMMAND DECK (60px) ----
        top = tk.Frame(self.root, bg=BG_CHROME, height=60)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Frame(self.root, bg=BORDER_DEFAULT, height=1).pack(fill="x")

        # Left Brand Mark
        t_left = tk.Frame(top, bg=BG_CHROME)
        t_left.pack(side="left", padx=(16, 12), pady=12)
        tk.Label(t_left, image=self._logo_img, bg=BG_CHROME, bd=0).pack(side="left", padx=(0, 8))
        tk.Label(t_left, text="Nitro", bg=BG_CHROME, fg=TEXT_PRIMARY, font=self.typo.brand).pack(side="left")
        tk.Label(t_left, text="Core", bg=BG_CHROME, fg=ACCENT, font=self.typo.brand).pack(side="left")
        tk.Label(t_left, text=f"v{__version__}", bg=BG_CHROME, fg=TEXT_MUTED, font=self.typo.mono_xs).pack(
            side="left", padx=(6, 0), pady=(4, 0)
        )

        # Center Navigation Tabs with crisp Lucide vector icons
        t_nav = tk.Frame(top, bg=BG_APP, highlightbackground=BORDER_DEFAULT, highlightthickness=1)
        t_nav.pack(side="left", padx=(8, 8), pady=11)
        for tid, label, icon_name in self.TABS:
            wrap = tk.Frame(t_nav, bg=BG_APP, cursor="hand2")
            wrap.pack(side="left", padx=2, pady=2)
            row = tk.Frame(wrap, bg=BG_APP)
            row.pack(padx=9, pady=5)
            ico_lbl = tk.Label(row, image=self.icons.get(icon_name, TEXT_MUTED, size=14, stroke=1.7), bg=BG_APP, bd=0)
            ico_lbl.pack(side="left", padx=(0, 6))
            txt_lbl = tk.Label(row, text=label, bg=BG_APP, fg=TEXT_SECONDARY, font=self.typo.body)
            txt_lbl.pack(side="left")
            ul = tk.Frame(wrap, bg=BG_APP, height=2)
            ul.pack(fill="x")
            for w in (wrap, row, ico_lbl, txt_lbl, ul):
                w.bind("<Button-1>", lambda _e, t=tid: self._select_tab(t))
            self._tab_widgets[tid] = (wrap, ico_lbl, txt_lbl, ul, icon_name)

        # Right Instance Switcher + Primary Boost + Refresh
        t_right = tk.Frame(top, bg=BG_CHROME)
        t_right.pack(side="right", padx=(8, 16), pady=12)

        inst_opts = [(i.name, i.name) for i in self.instances[:3]] or [("Pie64", "Pie64")]
        SegmentedControl(
            t_right,
            options=inst_opts,
            variable=self.var_instance,
            command=self._on_instance_selected,
            parent_bg=BG_CHROME,
            font=self.typo.mono_xs,
            padx=8,
            pady=5,
        ).pack(side="left", padx=(0, 8))

        PillButton(
            t_right,
            text="Boost",
            command=self._action_full_boost,
            icons=self.icons,
            icon="bolt",
            variant="primary",
            parent_bg=BG_CHROME,
            height=32,
            padx=12,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 6))

        PillButton(
            t_right,
            text="",
            command=lambda: self._run_bg(self._refresh_status),
            icons=self.icons,
            icon="refresh",
            variant="secondary",
            parent_bg=BG_CHROME,
            height=32,
            padx=8,
            min_width=34,
        ).pack(side="left")

        # ---- MAIN BODY ----
        body = tk.Frame(self.root, bg=BG_APP)
        body.pack(fill="both", expand=True)

        # LEFT SCROLLABLE OPERATIONS WORKSPACE
        left_wrap = tk.Frame(body, bg=BG_APP)
        left_wrap.pack(side="left", fill="both", expand=True)

        self.page_canvas = tk.Canvas(left_wrap, bg=BG_APP, bd=0, highlightthickness=0)
        self.page_sb = ttk.Scrollbar(
            left_wrap, orient="vertical", command=self.page_canvas.yview, style="Shot.Vertical.TScrollbar"
        )
        self.page_canvas.configure(yscrollcommand=self.page_sb.set)
        self.page_canvas.pack(side="left", fill="both", expand=True, padx=(16, 4), pady=14)
        self.page_sb.pack(side="right", fill="y", pady=14, padx=(0, 4))

        self.page_host = tk.Frame(self.page_canvas, bg=BG_APP)
        self._page_win_id = self.page_canvas.create_window((0, 0), window=self.page_host, anchor="nw")

        self.page_host.bind(
            "<Configure>", lambda _e: self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))
        )
        self.page_canvas.bind(
            "<Configure>", lambda e: self.page_canvas.itemconfigure(self._page_win_id, width=e.width)
        )

        def _on_wheel(e):
            if isinstance(e.widget, tk.Text):
                return
            bbox = self.page_canvas.bbox("all")
            if not bbox:
                return
            if (bbox[3] - bbox[1]) > self.page_canvas.winfo_height():
                self.page_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        self.root.bind_all("<MouseWheel>", _on_wheel)

        # RIGHT PERSISTENT TELEMETRY DOCK (280px)
        tk.Frame(body, bg=BORDER_DEFAULT, width=1).pack(side="left", fill="y")
        dock = tk.Frame(body, bg=BG_CHROME, width=280)
        dock.pack(side="right", fill="y")
        dock.pack_propagate(False)
        self._build_right_dock(dock)

    def _build_right_dock(self, dock: tk.Frame) -> None:
        # 1. Dedicated Top-Right Interactive Constellation Header (zero button overlap)
        banner = tk.Canvas(dock, bg="#0B0F17", height=82, bd=0, highlightthickness=0)
        banner.pack(fill="x")
        tk.Frame(dock, bg=BORDER_DEFAULT, height=1).pack(fill="x")

        anim = AmbientFieldAnimator(
            banner,
            bg_hex="#0B0F17",
            node_count=16,
            max_link_dist=94,
            speed=0.26,
            cursor_radius=115,
            bounds_frac=(0.04, 0.08, 0.96, 0.92),
        )
        anim.start()
        self._ambient_animators.append(anim)

        banner.create_text(16, 14, text="Telemetry dock", anchor="nw", fill=ACCENT, font=self.typo.caption_bold)
        self._dock_status_id = banner.create_text(
            16, 33, text="Memindai MSI App Player...", anchor="nw", fill=TEXT_PRIMARY, font=self.typo.h3
        )
        self._dock_sub_id = banner.create_text(
            16, 55, text="Arahkan kursor ke sini untuk interaksi", anchor="nw", fill=TEXT_MUTED, font=self.typo.caption
        )

        # 2. Horizontal Segmented Resource Meters
        meters = tk.Frame(dock, bg=BG_CHROME)
        meters.pack(fill="x", padx=16, pady=(12, 6))

        def _meter(label: str, default_val: str) -> Tuple[tk.Label, SegmentedBarWidget]:
            hdr = tk.Frame(meters, bg=BG_CHROME)
            hdr.pack(fill="x", pady=(4, 2))
            tk.Label(hdr, text=label, bg=BG_CHROME, fg=TEXT_MUTED, font=self.typo.caption).pack(side="left")
            val = tk.Label(hdr, text=default_val, bg=BG_CHROME, fg=TEXT_PRIMARY, font=self.typo.mono_sm)
            val.pack(side="right")
            bar = SegmentedBarWidget(meters, segments=24, height=7, bg=BG_CHROME)
            bar.pack(fill="x", pady=(0, 4))
            return val, bar

        self.dock_cpu_val, self.dock_cpu_bar = _meter("CPU load", "0%")
        self.dock_thm_val, self.dock_thm_bar = _meter("Clock & suhu", "-- GHz / -- C")
        self.dock_ram_val, self.dock_ram_bar = _meter("Host memory", "-- / -- GB")
        self.dock_gpu_val, self.dock_gpu_bar = _meter("RTX GPU", "--")

        tk.Frame(dock, bg=BORDER_SUBTLE, height=1).pack(fill="x", padx=16, pady=(8, 10))

        # 3. Flat Hairline Engine State Table (zero nested card-in-card)
        tk.Label(dock, text="Status engine", bg=BG_CHROME, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
            fill="x", padx=16, pady=(0, 6)
        )
        state_box = tk.Frame(dock, bg=BG_CHROME)
        state_box.pack(fill="x", padx=16)

        def _kv_row(label: str, default_v: str, last: bool = False) -> tk.Label:
            r = tk.Frame(state_box, bg=BG_CHROME)
            r.pack(fill="x", pady=4)
            tk.Label(r, text=label, bg=BG_CHROME, fg=TEXT_MUTED, font=self.typo.caption).pack(side="left")
            v = tk.Label(r, text=default_v, bg=BG_CHROME, fg=TEXT_PRIMARY, font=self.typo.mono_sm)
            v.pack(side="right")
            if not last:
                tk.Frame(state_box, bg=BORDER_SUBTLE, height=1).pack(fill="x")
            return v

        self.mat_fps = _kv_row("FPS cap aktif", "--")
        self.mat_aff = _kv_row("CPU affinity", "--")
        self.mat_vm = _kv_row("VM SpecCtrl", "--")
        self.mat_bloat = _kv_row("Android bloat", "--", last=True)

        # 4. Dock Footer: Restore Stock + Safety Verification
        foot = tk.Frame(dock, bg=BG_CHROME)
        foot.pack(side="bottom", fill="x", padx=16, pady=12)

        PillButton(
            foot,
            text="Restore All (Stock)",
            command=self._action_restore_all,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_CHROME,
            height=32,
            padx=12,
            font=self.typo.caption_bold,
        ).pack(fill="x", pady=(0, 10))

        safe = tk.Frame(foot, bg=BG_CHROME)
        safe.pack(fill="x")
        tk.Label(safe, image=self.icons.get("shield", SUCCESS, size=14, stroke=1.8), bg=BG_CHROME, bd=0).pack(
            side="left", padx=(0, 7), anchor="n", pady=(1, 0)
        )
        s_txt = tk.Frame(safe, bg=BG_CHROME)
        s_txt.pack(side="left", fill="x", expand=True)
        tk.Label(s_txt, text="0 DLL injection, 0 fake FPS", bg=BG_CHROME, fg=SUCCESS, font=self.typo.caption_bold, anchor="w").pack(fill="x")
        tk.Label(s_txt, text="File Free Fire & GMS tidak disentuh", bg=BG_CHROME, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(fill="x")

    def _select_tab(self, tab_id: str) -> None:
        self._active_tab = tab_id
        for tid, _label, _ico in self.TABS:
            wrap, ico_lbl, txt_lbl, ul, icon_name = self._tab_widgets[tid]
            active = tid == tab_id
            bg = BG_ELEVATED if active else BG_APP
            wrap.configure(bg=bg)
            ico_lbl.master.configure(bg=bg)
            ico_lbl.configure(
                bg=bg,
                image=self.icons.get(icon_name, ACCENT if active else TEXT_MUTED, size=14, stroke=1.8 if active else 1.6),
            )
            txt_lbl.configure(bg=bg, fg=TEXT_PRIMARY if active else TEXT_SECONDARY, font=self.typo.body_bold if active else self.typo.body)
            ul.configure(bg=ACCENT if active else BG_APP)
        for tid, frame in self._page_frames.items():
            if tid == tab_id:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self.page_canvas.yview_moveto(0.0)
        self._safe_after(10, lambda: self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all")))

    # =========================================================================
    # TAB 1: OVERVIEW (KPI STRIP + COMMAND BAR + HOVER CHART + QUICK CAP/FEED)
    # =========================================================================
    def _build_overview_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["overview"] = page

        # 1. Flat 4-Column KPI Strip (zero nested cards, separated by crisp hairlines)
        kpi_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=12)
        kpi_card.pack(fill="x", pady=(0, 12))
        strip = tk.Frame(kpi_card.body, bg=BG_SURFACE)
        strip.pack(fill="x")
        for c in (0, 2, 4, 6):
            strip.columnconfigure(c, weight=1)

        def _kpi(col: int, title: str, default_v: str, fg: str, unit: str) -> tk.Label:
            box = tk.Frame(strip, bg=BG_SURFACE)
            box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 14, 14 if col < 6 else 0))
            tk.Label(box, text=title, bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(fill="x")
            val_row = tk.Frame(box, bg=BG_SURFACE)
            val_row.pack(fill="x", pady=(2, 0))
            lbl = tk.Label(val_row, text=default_v, bg=BG_SURFACE, fg=fg, font=self.typo.metric_xl, anchor="w")
            lbl.pack(side="left")
            if unit:
                tk.Label(val_row, text=unit, bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.mono_xs).pack(
                    side="left", padx=(4, 0), pady=(7, 0)
                )
            return lbl

        self.dash_kpi_fps = _kpi(0, "Avg FPS (real)", "--", SUCCESS, "fps")
        tk.Frame(strip, bg=BORDER_SUBTLE, width=1).grid(row=0, column=1, sticky="ns", pady=2)
        self.dash_kpi_low = _kpi(2, "1% low FPS", "--", WARNING, "fps")
        tk.Frame(strip, bg=BORDER_SUBTLE, width=1).grid(row=0, column=3, sticky="ns", pady=2)
        self.dash_kpi_ms = _kpi(4, "Frame time", "--", ACCENT, "ms")
        tk.Frame(strip, bg=BORDER_SUBTLE, width=1).grid(row=0, column=5, sticky="ns", pady=2)
        self.dash_kpi_cpu = _kpi(6, "Host CPU load", "0", TEXT_PRIMARY, "%")

        # 2. Primary Command Strip (3 clean horizontal actions, no eyebrow spam)
        cmd_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        cmd_card.pack(fill="x", pady=(0, 12))
        cmd_grid = tk.Frame(cmd_card.body, bg=BG_SURFACE)
        cmd_grid.pack(fill="x")
        cmd_grid.columnconfigure((0, 2, 4), weight=1)

        # Col 0: Full Boost
        c0 = tk.Frame(cmd_grid, bg=BG_SURFACE)
        c0.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.lbl_dash_state = tk.Label(c0, text="Full Boost Live", bg=BG_SURFACE, fg=TEXT_PRIMARY, font=self.typo.h3, anchor="w")
        self.lbl_dash_state.pack(fill="x")
        tk.Label(c0, text="Pin P-Core, cap FPS, kernel & strip bloat.", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(
            fill="x", pady=(2, 10)
        )
        PillButton(
            c0,
            text="Jalankan Full Boost",
            command=self._action_full_boost,
            icons=self.icons,
            icon="bolt",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(fill="x")

        tk.Frame(cmd_grid, bg=BORDER_SUBTLE, width=1).grid(row=0, column=1, sticky="ns", pady=2)

        # Col 2: Smart Launch
        c1 = tk.Frame(cmd_grid, bg=BG_SURFACE)
        c1.grid(row=0, column=2, sticky="nsew", padx=14)
        tk.Label(c1, text="1-Klik Smart Launch", bg=BG_SURFACE, fg=TEXT_PRIMARY, font=self.typo.h3, anchor="w").pack(fill="x")
        tk.Label(c1, text="SpecCtrl Off, buka MSI lalu auto-boost.", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(
            fill="x", pady=(2, 10)
        )
        PillButton(
            c1,
            text="Smart Launch MSI",
            command=self._action_smart_launch,
            icons=self.icons,
            icon="play",
            variant="emerald",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(fill="x")

        tk.Frame(cmd_grid, bg=BORDER_SUBTLE, width=1).grid(row=0, column=3, sticky="ns", pady=2)

        # Col 4: Live FPS Monitor
        c2 = tk.Frame(cmd_grid, bg=BG_SURFACE)
        c2.grid(row=0, column=4, sticky="nsew", padx=(14, 0))
        tk.Label(c2, text="Real FPS Probe", bg=BG_SURFACE, fg=TEXT_PRIMARY, font=self.typo.h3, anchor="w").pack(fill="x")
        tk.Label(c2, text="Baca frame asli SurfaceFlinger via ADB.", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(
            fill="x", pady=(2, 10)
        )
        self.btn_dash_mon = PillButton(
            c2,
            text="Start Live FPS",
            command=self._toggle_live_monitor,
            icons=self.icons,
            icon="activity",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=34,
        )
        self.btn_dash_mon.pack(fill="x")

        # 3. Interactive Telemetry Chart Card
        chart_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        chart_card.pack(fill="x", pady=(0, 12))
        ch_hdr = self._card_header(
            chart_card.body,
            "Live telemetry stream",
            "Arahkan kursor pada grafik untuk melihat nilai presisi",
            icon="activity",
            accent=ACCENT,
        )
        SegmentedControl(
            ch_hdr,
            options=[("fps", "SurfaceFlinger FPS"), ("cpu", "Host CPU & RAM")],
            variable=self._wave_mode,
            command=self._set_chart_mode,
            parent_bg=BG_SURFACE,
            font=self.typo.caption_bold,
            padx=9,
            pady=4,
        ).pack(side="right")

        self.dash_chart = InteractiveTelemetryChart(
            chart_card.body,
            height=158,
            max_points=60,
            y_max=240.0,
            line_color=SUCCESS,
            secondary_color=WARNING,
            bg=BG_SURFACE,
            unit=" fps",
            mono_font=self.typo.mono_family,
        )
        self.dash_chart.pack(fill="x", pady=(2, 0))

        # 4. Bottom Asymmetric Row: Quick FPS Cap (56%) + Session Feed (44%)
        bot = tk.Frame(page, bg=BG_APP)
        bot.pack(fill="x")
        bot.columnconfigure(0, weight=56)
        bot.columnconfigure(1, weight=44)

        cap_card = RoundedCard(bot, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        cap_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._card_header(cap_card.body, "Quick FPS cap", "Buka batas 240 FPS lewat bst.max_fps & config", icon="gauge", accent=ACCENT)

        SegmentedControl(
            cap_card.body,
            options=[(v, f"{v}") for v in ("240", "300", "360", "480", "999")],
            variable=self.var_fps,
            parent_bg=BG_SURFACE,
            font=self.typo.mono_sm,
            padx=11,
            pady=5,
        ).pack(anchor="w", pady=(0, 10))

        cap_act = tk.Frame(cap_card.body, bg=BG_SURFACE)
        cap_act.pack(fill="x")
        PillButton(
            cap_act,
            text="Terapkan FPS Cap Live",
            command=self._action_apply_fps_only,
            icons=self.icons,
            icon="check",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=32,
        ).pack(side="left")

        self.lbl_dash_abi = tk.Label(
            cap_card.body,
            text="Game ABI: memindai...",
            bg=BG_SURFACE,
            fg=TEXT_MUTED,
            font=self.typo.mono_xs,
            anchor="w",
        )
        self.lbl_dash_abi.pack(fill="x", pady=(10, 0))

        feed_card = RoundedCard(bot, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        feed_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._card_header(feed_card.body, "Session feed", "Aktivitas sistem terbaru", icon="terminal", accent=TEXT_SECONDARY)
        self.lbl_mini_feed = tk.Label(
            feed_card.body,
            text="Menunggu aksi optimasi...",
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            font=self.typo.mono_xs,
            anchor="nw",
            justify="left",
            wraplength=310,
        )
        self.lbl_mini_feed.pack(fill="both", expand=True)

    # =========================================================================
    # TAB 2: ENGINE (bluestacks.conf)
    # =========================================================================
    def _build_engine_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["engine"] = page

        grid = tk.Frame(page, bg=BG_APP)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1)

        # Left: Feature Toggles
        c_left = RoundedCard(grid, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        c_left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._card_header(c_left.body, "Engine flags", "Konfigurasi aman di bluestacks.conf", icon="sliders", accent=ACCENT)

        self._switch_row(
            c_left.body,
            "Disable IMGD telemetry",
            "Matikan layanan diagnostik & unggah log latar belakang MSI.",
            self.var_disable_imgd,
        )
        self._switch_row(
            c_left.body,
            "Disable memory deduplication",
            "Hindari pemindaian RAM periodik yang memicu micro-stutter.",
            self.var_disable_dedup,
        )
        self._switch_row(
            c_left.body,
            "Strip UI bloat & promo",
            "Nonaktifkan iklan overlay, notifikasi promo & game center.",
            self.var_disable_bloat,
        )
        self._switch_row(
            c_left.body,
            "Quiet engine logs",
            "Kurangi penulisan log disk saat bermain intensif.",
            self.var_quiet_logs,
        )
        self._switch_row(
            c_left.body,
            "Disable gamepad polling",
            "Hentikan polling controller jika bermain pakai keyboard & mouse.",
            self.var_disable_gamepad,
            divider=False,
        )

        # Right: Graphics & Allocation
        c_right = RoundedCard(grid, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        c_right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._card_header(c_right.body, "Alokasi & renderer", "Profil optimal untuk RTX 3060 + 6 P-Core", icon="layers", accent=ACCENT)

        def _seg_block(title: str, var: tk.StringVar, opts: List[Tuple[str, str]]) -> None:
            tk.Label(c_right.body, text=title, bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
                fill="x", pady=(6, 4)
            )
            SegmentedControl(c_right.body, options=opts, variable=var, parent_bg=BG_SURFACE, font=self.typo.mono_xs, padx=9, pady=4).pack(
                anchor="w", pady=(0, 6)
            )

        _seg_block("Graphics renderer", self.var_renderer, [("vlcn", "Vulkan"), ("gl", "OpenGL"), ("dx", "DirectX")])
        _seg_block("ASTC texture decoding", self.var_astc, [("disabled", "Disabled"), ("software", "Software"), ("hardware", "Hardware")])
        _seg_block("Alokasi vCPU", self.var_cpus, [("4", "4 Core"), ("6", "6 Core"), ("8", "8 Core")])
        _seg_block("Alokasi RAM VM", self.var_ram, [("4096", "4 GB"), ("6144", "6 GB"), ("8192", "8 GB")])

        self._hairline(c_right.body, pady=(10, 12))
        btn_row = tk.Frame(c_right.body, bg=BG_SURFACE)
        btn_row.pack(fill="x")
        PillButton(
            btn_row,
            text="Simpan Konfigurasi",
            command=lambda: self._action_save_config(restart=False),
            icons=self.icons,
            icon="check",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left", padx=(0, 8))
        PillButton(
            btn_row,
            text="Simpan & Restart MSI",
            command=lambda: self._action_save_config(restart=True),
            icons=self.icons,
            icon="refresh",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left")

    # =========================================================================
    # TAB 3: HARDWARE (HYBRID CPU P-CORE PINNING & VIRTUALBOX HYPERVISOR)
    # =========================================================================
    def _build_hardware_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["hardware"] = page

        # Top Full-Width CPU Topology Map
        map_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        map_card.pack(fill="x", pady=(0, 12))
        hdr = self._card_header(
            map_card.body,
            f"Topologi CPU: {self.topo.cpu_name}",
            f"{self.topo.p_core_count} P-Core ({self.topo.p_thread_count}T) dan {self.topo.e_core_count} E-Core ({self.topo.e_thread_count}T) terdeteksi",
            icon="cpu",
            accent=ACCENT,
        )
        self.lbl_hw_gpu = tk.Label(hdr, text="GPU: memindai...", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.mono_xs)
        self.lbl_hw_gpu.pack(side="right", anchor="n")

        p_idx = _mask_indices(self.topo.p_all_threads_mask, self.topo.logical_count)
        e_idx = _mask_indices(self.topo.e_cores_mask, self.topo.logical_count)
        self.core_map = CoreMapWidget(map_card.body, p_idx, e_idx, bg=BG_SURFACE)
        self.core_map.pack(fill="x", pady=(2, 0))
        self.core_map.set_mask(self.topo.p_all_threads_mask if self.topo.is_hybrid else self.topo.all_mask)

        # Bottom 2-Column Split: Affinity & Timer | VM Hypervisor & RTX
        grid = tk.Frame(page, bg=BG_APP)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1)

        c_aff = RoundedCard(grid, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        c_aff.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._card_header(c_aff.body, "CPU affinity & timer", "Kunci HD-Player.exe hanya di P-Core berkecepatan tinggi", icon="cpu", accent=ACCENT)

        tk.Label(c_aff.body, text="Preset affinity", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
            fill="x", pady=(2, 4)
        )
        SegmentedControl(
            c_aff.body,
            options=[("p_all", "All P-Threads"), ("p_phys", "Physical P"), ("all", "All Cores")],
            variable=self.var_affinity,
            command=lambda _v: self._update_core_preview(),
            parent_bg=BG_SURFACE,
            font=self.typo.mono_xs,
            padx=9,
            pady=4,
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(c_aff.body, text="Prioritas proses", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
            fill="x", pady=(2, 4)
        )
        SegmentedControl(
            c_aff.body,
            options=[("high", "High"), ("above", "Above Normal"), ("normal", "Normal")],
            variable=self.var_priority,
            parent_bg=BG_SURFACE,
            font=self.typo.mono_xs,
            padx=9,
            pady=4,
        ).pack(anchor="w", pady=(0, 8))

        self._switch_row(
            c_aff.body,
            "Timer resolution 1 ms",
            "Aktifkan timeBeginPeriod(1) selama NitroCore berjalan untuk frame pacing rapat.",
            self.var_timer_1ms,
            command=self._on_timer_toggle,
        )
        self._switch_row(
            c_aff.body,
            "Auto-Guard setiap 3 detik",
            "Otomatis mengunci ulang affinity jika HD-Player direstart.",
            self.var_auto_guard,
            command=self._on_guard_toggle,
            divider=False,
        )

        PillButton(
            c_aff.body,
            text="Terapkan Affinity Sekarang",
            command=self._action_apply_affinity,
            icons=self.icons,
            icon="check",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(fill="x", pady=(10, 0))

        # Right: VirtualBox Hypervisor & RTX GPU
        c_vm = RoundedCard(grid, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        c_vm.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self._card_header(c_vm.body, "Hypervisor & RTX GPU", "Patch VirtualBox VMM tanpa menyentuh file game", icon="layers", accent=ACCENT)

        self.lbl_vm_summary = tk.Label(
            c_vm.body,
            text="VM status: memindai...",
            bg=BG_SURFACE,
            fg=TEXT_SECONDARY,
            font=self.typo.mono_xs,
            anchor="w",
        )
        self.lbl_vm_summary.pack(fill="x", pady=(0, 8))

        self._switch_row(
            c_vm.body,
            "Matikan SpecCtrl & IBPB-on-VM-Entry",
            "Pangkas overhead mitigasi Spectre saat transisi VM-Exit VirtualBox.",
            self.var_vm_spec,
        )
        self._switch_row(
            c_vm.body,
            "Paravirt provider KVM",
            "Aktifkan antarmuka paravirtualisasi KVM pada hypervisor MSI.",
            self.var_vm_kvm,
        )
        self._switch_row(
            c_vm.body,
            "VT-x VPID & HPET Off",
            "Kurangi flush TLB dan latensi timer perangkat keras tamu.",
            self.var_vm_vpid,
        )
        self._switch_row(
            c_vm.body,
            "Force RTX High-Performance GPU",
            "Arahkan HD-Player.exe ke GPU diskret NVIDIA via registry Windows.",
            self.var_vm_gpu,
            divider=False,
        )

        vm_btns = tk.Frame(c_vm.body, bg=BG_SURFACE)
        vm_btns.pack(fill="x", pady=(10, 0))
        PillButton(
            vm_btns,
            text="Patch VM & Launch",
            command=self._action_patch_vm,
            icons=self.icons,
            icon="bolt",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left", padx=(0, 8))
        PillButton(
            vm_btns,
            text="NVIDIA Panel",
            command=self._action_open_nvcp,
            icons=self.icons,
            icon="external",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left")

    # =========================================================================
    # TAB 4: ANDROID (GUEST COMPOSITOR, KERNEL & REVERSIBLE DEBLOAT)
    # =========================================================================
    def _build_android_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["android"] = page

        # Top Card: ABI & Reversible Debloat Controls
        top_c = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        top_c.pack(fill="x", pady=(0, 12))
        self._card_header(
            top_c.body,
            "Guest Android & debloat aman",
            "Nonaktifkan 17 paket latar belakang Android tanpa menyentuh Free Fire atau Play Services",
            icon="smartphone",
            accent=ACCENT,
        )

        self.lbl_and_abi = tk.Label(
            top_c.body,
            text="Game ABI: memindai via ADB...",
            bg=BG_SURFACE,
            fg=TEXT_PRIMARY,
            font=self.typo.mono_sm,
            anchor="w",
        )
        self.lbl_and_abi.pack(fill="x")
        self.lbl_and_bloat = tk.Label(
            top_c.body,
            text="Bloatware aktif: memindai...",
            bg=BG_SURFACE,
            fg=TEXT_MUTED,
            font=self.typo.caption,
            anchor="w",
        )
        self.lbl_and_bloat.pack(fill="x", pady=(2, 12))

        b_row = tk.Frame(top_c.body, bg=BG_SURFACE)
        b_row.pack(fill="x")
        PillButton(
            b_row,
            text="Debloat Permanen (17 Paket)",
            command=self._action_permanent_debloat,
            icons=self.icons,
            icon="trash",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left", padx=(0, 8))
        PillButton(
            b_row,
            text="Strip RAM Sementara",
            command=self._action_strip_bloat,
            icons=self.icons,
            icon="bolt",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left", padx=(0, 8))
        PillButton(
            b_row,
            text="Restore Semua Paket",
            command=self._action_restore_android,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(side="left")

        # Bottom Card: Compositor & Kernel Tuning
        tune_c = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        tune_c.pack(fill="x")
        self._card_header(
            tune_c.body,
            "Compositor & kernel tuning",
            "Terapkan langsung ke sesi Android aktif lewat HD-Adb resmi",
            icon="sliders",
            accent=ACCENT,
        )

        self._switch_row(
            tune_c.body,
            "Matikan animasi sistem Android",
            "Set window, transition & animator duration scale ke 0.",
            self.var_and_anim_off,
        )
        self._switch_row(
            tune_c.body,
            "SurfaceFlinger low-latency mode",
            "Aktifkan debug.sf.latch_unsignaled & matikan hwui vsync delay.",
            self.var_and_sf_lat,
        )
        self._switch_row(
            tune_c.body,
            "Guest Linux kernel VM tuning",
            "Optimalkan vm.swappiness & sched_migration_cost di kernel tamu.",
            self.var_and_kernel,
        )
        self._switch_row(
            tune_c.body,
            "Trim cache aplikasi non-game",
            "Bersihkan cache sementara proses latar belakang yang boros memori.",
            self.var_and_trim,
            divider=False,
        )

        PillButton(
            tune_c.body,
            text="Terapkan Tuning Android Live",
            command=self._action_apply_android,
            icons=self.icons,
            icon="check",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=34,
        ).pack(anchor="w", pady=(10, 0))

    # =========================================================================
    # TAB 5: TELEMETRY (REAL SURFACEFLINGER PROBE & FULL ACTIVITY LOG)
    # =========================================================================
    def _build_telemetry_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["telemetry"] = page

        # Top Card: SurfaceFlinger Real FPS Telemetry
        sf_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        sf_card.pack(fill="x", pady=(0, 12))
        hdr = self._card_header(
            sf_card.body,
            "Real SurfaceFlinger frame telemetry",
            "Membaca frameReadyTime asli dari compositor Android (read-only)",
            icon="activity",
            accent=SUCCESS,
        )
        self.lbl_mon_layer = tk.Label(hdr, text="Layer: belum terdeteksi", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.mono_xs)
        self.lbl_mon_layer.pack(side="right", anchor="n")

        # Flat 4-metric readout strip
        m_row = tk.Frame(sf_card.body, bg=BG_SURFACE)
        m_row.pack(fill="x", pady=(0, 10))
        for c in (0, 2, 4, 6):
            m_row.columnconfigure(c, weight=1)

        def _m(col: int, title: str, color: str) -> tk.Label:
            b = tk.Frame(m_row, bg=BG_SURFACE)
            b.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 12, 12 if col < 6 else 0))
            tk.Label(b, text=title, bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(fill="x")
            l = tk.Label(b, text="--", bg=BG_SURFACE, fg=color, font=self.typo.metric_lg, anchor="w")
            l.pack(fill="x")
            return l

        self.lbl_m_fps = _m(0, "Avg FPS", SUCCESS)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=1, sticky="ns", pady=2)
        self.lbl_m_low = _m(2, "1% low FPS", WARNING)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=3, sticky="ns", pady=2)
        self.lbl_m_ms = _m(4, "Frame time (ms)", ACCENT)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=5, sticky="ns", pady=2)
        self.lbl_m_cap = _m(6, "Active cap", TEXT_PRIMARY)

        self.fps_chart = InteractiveTelemetryChart(
            sf_card.body,
            height=155,
            max_points=60,
            y_max=240.0,
            line_color=SUCCESS,
            secondary_color=WARNING,
            bg=BG_SURFACE,
            unit=" fps",
            mono_font=self.typo.mono_family,
        )
        self.fps_chart.pack(fill="x", pady=(0, 10))

        ctrl = tk.Frame(sf_card.body, bg=BG_SURFACE)
        ctrl.pack(fill="x")
        self.btn_mon_toggle = PillButton(
            ctrl,
            text="Start Live Monitor",
            command=self._toggle_live_monitor,
            icons=self.icons,
            icon="play",
            variant="primary",
            parent_bg=BG_SURFACE,
            height=32,
        )
        self.btn_mon_toggle.pack(side="left", padx=(0, 8))
        PillButton(
            ctrl,
            text="Sample 1x",
            command=lambda: self._run_bg(self._sample_fps_once),
            icons=self.icons,
            icon="activity",
            variant="secondary",
            parent_bg=BG_SURFACE,
            height=32,
        ).pack(side="left", padx=(0, 8))
        PillButton(
            ctrl,
            text="Reset Grafik",
            command=self._reset_charts,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=32,
        ).pack(side="right")

        # Bottom Card: Activity Log
        log_card = RoundedCard(page, bg=BG_SURFACE, parent_bg=BG_APP, padx=16, pady=14)
        log_card.pack(fill="x")
        lh = self._card_header(log_card.body, "Activity log", "Catatan lengkap seluruh operasi engine", icon="terminal", accent=TEXT_SECONDARY)
        PillButton(
            lh,
            text="Bersihkan Log",
            command=self._clear_log,
            icons=self.icons,
            icon="trash",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=28,
            padx=10,
            font=self.typo.caption,
        ).pack(side="right")

        log_wrap = tk.Frame(log_card.body, bg=BG_CONTROL, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        log_wrap.pack(fill="x")
        self.txt_log = tk.Text(
            log_wrap,
            height=10,
            bg=BG_CONTROL,
            fg=TEXT_SECONDARY,
            font=self.typo.mono_xs,
            bd=0,
            padx=10,
            pady=8,
            state="disabled",
            wrap="word",
            insertbackground=ACCENT,
        )
        self.txt_log.pack(fill="x")
        self.txt_log.tag_configure("ok", foreground=SUCCESS)
        self.txt_log.tag_configure("warn", foreground=WARNING)
        self.txt_log.tag_configure("err", foreground=DANGER_TEXT)
        self.txt_log.tag_configure("info", foreground=TEXT_SECONDARY)

    # =========================================================================
    # LOGGING & BACKGROUND RUNNER
    # =========================================================================
    def _log(self, msg: str, tag: str = "info") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"

        def _append():
            try:
                self.txt_log.configure(state="normal")
                self.txt_log.insert("end", line + "\n", tag)
                self.txt_log.see("end")
                self.txt_log.configure(state="disabled")
                self._recent_logs.append(line if len(line) <= 56 else line[:53] + "...")
                self._recent_logs = self._recent_logs[-5:]
                self.lbl_mini_feed.configure(text="\n".join(self._recent_logs))
            except (RuntimeError, tk.TclError):
                pass

        self._safe_after(0, _append)

    def _clear_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")
        self._recent_logs.clear()
        self.lbl_mini_feed.configure(text="Log dibersihkan.")

    def _run_bg(self, fn) -> None:
        threading.Thread(target=fn, daemon=True).start()

    # =========================================================================
    # LIVE PULSE (1 Hz) & THERMAL POLL (5 s)
    # =========================================================================
    def _schedule_system_pulse(self) -> None:
        if self._closed:
            return
        cpu_pct = self.cpu_sampler.sample()
        ram_used, ram_total, ram_pct = get_ram_usage()

        cpu_col = DANGER if cpu_pct >= 85 else (WARNING if cpu_pct >= 65 else ACCENT)
        ram_col = DANGER if ram_pct >= 88 else (WARNING if ram_pct >= 75 else ACCENT)

        self.dock_cpu_val.configure(text=f"{cpu_pct:.0f}%", fg=cpu_col)
        self.dock_cpu_bar.set_value(cpu_pct / 100.0, cpu_col)
        self.dock_ram_val.configure(text=f"{ram_used:.1f} / {ram_total:.0f} GB")
        self.dock_ram_bar.set_value(ram_pct / 100.0, ram_col)
        self.dash_kpi_cpu.configure(text=f"{cpu_pct:.0f}", fg=cpu_col)

        if self._wave_mode.get() == "cpu":
            self.dash_chart.push(cpu_pct, ram_pct)

        self._pulse_after_id = self._safe_after(1000, self._schedule_system_pulse)

    def _schedule_thermal_poll(self) -> None:
        if self._closed:
            return
        self._run_bg(self._poll_thermal_and_gpu)
        self._thermal_after_id = self._safe_after(5000, self._schedule_thermal_poll)

    def _poll_thermal_and_gpu(self) -> None:
        thm = query_cpu_clock_and_temp()
        gpu = query_nvidia_gpu_status()

        def _apply():
            if self._closed:
                return
            if thm and (thm.freq_ghz is not None or thm.temp_c is not None):
                f_str = f"{thm.freq_ghz:.2f} GHz" if thm.freq_ghz else "-- GHz"
                t_str = f"{thm.temp_c:.0f} C" if thm.temp_c else "-- C"
                t_col = DANGER if (thm.temp_c or 0) >= 88 else (WARNING if (thm.temp_c or 0) >= 78 else SUCCESS)
                self.dock_thm_val.configure(text=f"{f_str} / {t_str}", fg=t_col)
                frac = min(1.0, (thm.temp_c or 45.0) / 100.0)
                self.dock_thm_bar.set_value(frac, t_col)
            if gpu:
                g_col = SUCCESS if gpu.pstate == "P0" else ACCENT
                self.dock_gpu_val.configure(text=f"{gpu.util_gpu_pct}% ({gpu.pstate})", fg=g_col)
                self.dock_gpu_bar.set_value(gpu.util_gpu_pct / 100.0, g_col)
                self.lbl_hw_gpu.configure(
                    text=f"{gpu.name} | {gpu.clock_mhz} MHz ({gpu.pstate}) | {gpu.power_w:.0f}W"
                )

        self._safe_after(0, _apply)

    # =========================================================================
    # STATUS SCAN & SYNC
    # =========================================================================
    def _initial_scan(self) -> None:
        self._log(f"NitroCore v{__version__} siap (0 DLL injection, 0 fake FPS).", "info")
        if self.var_timer_1ms.get():
            self.timer_guard.enable()
        self._refresh_status()

    def _refresh_status(self) -> None:
        self.cfg.reload()
        self.instances = self.cfg.list_instances()
        cur_name = self.var_instance.get()
        inst = next((i for i in self.instances if i.name == cur_name), self.instances[0] if self.instances else None)
        self.active_instance = inst
        if inst:
            self.adb.set_port(inst.adb_port)

        procs = find_emulator_processes()
        hd = next((p for p in procs if p.name.lower() == "hd-player.exe"), None)
        vm_stat = self.vm.inspect_vm(inst.name) if inst else None

        ok_adb, _ = self.adb.connect()
        live_cap = self.adb.get_live_max_fps() if ok_adb else None
        bloat: Optional[GuestBloatSummary] = self.adb.inspect_guest_bloat() if ok_adb else None
        abi_val, ver_val = self.adb.detect_game_abi("com.dts.freefireth") if ok_adb else (None, None)
        if not abi_val and ok_adb:
            abi_val, ver_val = self.adb.detect_game_abi("com.dts.freefiremax")

        def _update():
            if self._closed:
                return
            banner = self._ambient_animators[0].canvas if self._ambient_animators else None
            if hd:
                if banner:
                    banner.itemconfigure(self._dock_status_id, text=f"MSI Aktif (PID {hd.pid})", fill=SUCCESS)
                    banner.itemconfigure(self._dock_sub_id, text=f"RAM {hd.ram_mb:.0f} MB | {hd.threads} threads | {hd.priority_label}")
                self.mat_aff.configure(text=f"0x{hd.affinity_mask:04X}", fg=ACCENT)
                self.core_map.set_mask(hd.affinity_mask)
            else:
                if banner:
                    banner.itemconfigure(self._dock_status_id, text="MSI App Player Standby", fill=TEXT_PRIMARY)
                    banner.itemconfigure(self._dock_sub_id, text="Buka MSI atau klik Smart Launch")
                self.mat_aff.configure(text="Standby", fg=TEXT_MUTED)

            cap_show = live_cap if live_cap is not None else (inst.max_fps if inst else None)
            if cap_show is not None:
                self.mat_fps.configure(text=f"{cap_show} FPS", fg=ACCENT if cap_show > 240 else TEXT_PRIMARY)
                self.lbl_m_cap.configure(text=str(cap_show))

            if vm_stat:
                sp_off = vm_stat.spec_ctrl_xml is False
                self.mat_vm.configure(text="OFF (Fast)" if sp_off else "Default", fg=SUCCESS if sp_off else WARNING)
                self.lbl_vm_summary.configure(
                    text=f"VM {vm_stat.instance} | SpecCtrl={'OFF' if sp_off else 'ON'} | Paravirt={vm_stat.paravirt_provider} | vCPU={vm_stat.cpus}"
                )

            if bloat:
                self.mat_bloat.configure(
                    text=f"{bloat.bloat_count} aktif" if bloat.bloat_count > 0 else "Bersih",
                    fg=WARNING if bloat.bloat_count > 0 else SUCCESS,
                )
                self.lbl_and_bloat.configure(
                    text=f"Bloatware berjalan: {bloat.bloat_count} proses ({bloat.bloat_ram_mb:.0f} MB RAM)"
                )
            else:
                self.mat_bloat.configure(text="ADB Off" if not ok_adb else "Bersih", fg=TEXT_MUTED)

            if abi_val:
                abi_txt = f"Free Fire {ver_val or ''} | ABI: {abi_val}"
                self.lbl_dash_abi.configure(text=abi_txt, fg=SUCCESS if "x86" in abi_val else WARNING)
                self.lbl_and_abi.configure(text=abi_txt, fg=SUCCESS if "x86" in abi_val else WARNING)
            else:
                self.lbl_dash_abi.configure(text="Game ABI: buka MSI + ADB untuk deteksi", fg=TEXT_MUTED)
                self.lbl_and_abi.configure(text="Game ABI: belum terdeteksi (pastikan ADB aktif)", fg=TEXT_MUTED)

        self._safe_after(0, _update)

    # =========================================================================
    # INTERACTIONS & ENGINE ACTIONS
    # =========================================================================
    def _on_instance_selected(self, name: str) -> None:
        inst = next((i for i in self.instances if i.name == name), None)
        if inst:
            self.active_instance = inst
            self.adb.set_port(inst.adb_port)
            self.var_renderer.set(inst.graphics_renderer or "vlcn")
            self.var_astc.set(inst.astc_mode or "disabled")
            self.var_cpus.set(str(inst.cpus))
            self.var_ram.set(str(inst.ram_mb))
            self._log(f"Instance aktif dipindah ke {inst.name} (ADB {inst.adb_port}).", "info")
            self._run_bg(self._refresh_status)

    def _set_chart_mode(self, mode: str) -> None:
        self.dash_chart.clear()
        if mode == "fps":
            self.dash_chart.configure_scale(240.0, SUCCESS, WARNING, " fps")
        else:
            self.dash_chart.configure_scale(100.0, ACCENT, WARNING, "%")

    def _reset_charts(self) -> None:
        self.fps_chart.clear()
        self.dash_chart.clear()

    def _selected_affinity_mask(self) -> int:
        preset = self.var_affinity.get()
        if preset == "p_all" and self.topo.p_all_threads_mask:
            return self.topo.p_all_threads_mask
        if preset == "p_phys" and self.topo.p_physical_only_mask:
            return self.topo.p_physical_only_mask
        return self.topo.all_mask

    def _selected_priority(self) -> int:
        p = self.var_priority.get()
        if p == "high":
            return HIGH_PRIORITY_CLASS
        if p == "above":
            return ABOVE_NORMAL_PRIORITY_CLASS
        return NORMAL_PRIORITY_CLASS

    def _update_core_preview(self) -> None:
        self.core_map.set_mask(self._selected_affinity_mask())

    def _on_timer_toggle(self) -> None:
        if self.var_timer_1ms.get():
            self.timer_guard.enable()
            self._log("Timer resolution 1 ms diaktifkan.", "ok")
        else:
            self.timer_guard.disable()
            self._log("Timer resolution dikembalikan ke default Windows.", "info")

    def _on_guard_toggle(self) -> None:
        if self.var_auto_guard.get():
            self._guard_running = True
            self._log("Auto-Guard aktif (cek affinity tiap 3 detik).", "ok")
            self._schedule_guard()
        else:
            self._guard_running = False
            if self._guard_after_id:
                try:
                    self.root.after_cancel(self._guard_after_id)
                except Exception:
                    pass
                self._guard_after_id = None
            self._log("Auto-Guard dimatikan.", "info")

    def _schedule_guard(self) -> None:
        if not self._guard_running or self._closed:
            return
        self._run_bg(lambda: pin_emulator_processes(self._selected_affinity_mask(), self._selected_priority(), include_service=False))
        self._guard_after_id = self._safe_after(3000, self._schedule_guard)

    def _action_apply_fps_only(self) -> None:
        fps = int(self.var_fps.get())
        inst = self.active_instance.name if self.active_instance else "Pie64"

        def _work():
            updates = {
                f"bst.instance.{inst}.max_fps": str(fps),
                f"bst.instance.{inst}.enable_high_fps": "1",
            }
            self.cfg.apply_updates(updates, backup_tag="fps_cap")
            ok, msg = self.adb.set_live_max_fps(fps)
            self._log(f"FPS cap -> {fps} ({'live OK' if ok else msg}).", "ok" if ok else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_full_boost(self) -> None:
        fps = int(self.var_fps.get())
        inst = self.active_instance.name if self.active_instance else "Pie64"
        mask = self._selected_affinity_mask()
        prio = self._selected_priority()

        def _work():
            self._log(f"Menjalankan Full Boost pada {inst} (target cap {fps} FPS)...", "info")
            if self.var_timer_1ms.get():
                self.timer_guard.enable()
            res_pin = pin_emulator_processes(mask, prio, include_service=False)
            if res_pin:
                self._log(f"CPU Affinity 0x{mask:04X} + prioritas diterapkan ke {len(res_pin)} proses.", "ok")
            else:
                self._log("HD-Player.exe belum berjalan (pin akan aktif saat MSI dibuka).", "warn")

            ok_adb, _ = self.adb.connect()
            if ok_adb:
                ok_fps, m_fps = self.adb.set_live_max_fps(fps)
                self._log(f"Live bst.max_fps -> {fps}: {m_fps}", "ok" if ok_fps else "warn")
                if self.var_and_anim_off.get():
                    self.adb.set_android_animations(False)
                if self.var_and_sf_lat.get():
                    self.adb.tune_surfaceflinger_latency(True)
                if self.var_and_kernel.get():
                    self.adb.tune_guest_kernel_vm()
                ok_b, m_b, _ = self.adb.strip_guest_bloat(trim_caches=self.var_and_trim.get())
                self._log(f"Guest cleanup: {m_b}", "ok" if ok_b else "warn")
            else:
                self._log("ADB belum tersambung; tuning live Android dilewati.", "warn")

            self._refresh_status()
            self._log("Full Boost selesai.", "ok")

        self._run_bg(_work)

    def _action_smart_launch(self) -> None:
        inst = self.active_instance.name if self.active_instance else "Pie64"
        fps = int(self.var_fps.get())

        def _work():
            self._log(f"Memulai 1-Klik Smart Launch untuk {inst} (target {fps} FPS)...", "info")
            try:
                smart_launch(instance=inst, target_fps=fps)
                self._log("Smart Launch selesai! MSI berjalan dengan boost penuh.", "ok")
            except Exception as exc:
                self._log(f"Smart Launch gagal: {exc}", "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_save_config(self, restart: bool = False) -> None:
        inst = self.active_instance.name if self.active_instance else "Pie64"
        fps = int(self.var_fps.get())

        def _work():
            updates = self.cfg.build_engine_optimization_map(
                instance=inst,
                target_fps=fps,
                disable_imgd=self.var_disable_imgd.get(),
                disable_mem_dedup=self.var_disable_dedup.get(),
                disable_bloat_features=self.var_disable_bloat.get(),
                quiet_logs=self.var_quiet_logs.get(),
                disable_gamepad=self.var_disable_gamepad.get(),
                cpus=int(self.var_cpus.get()),
                ram_mb=int(self.var_ram.get()),
                renderer=self.var_renderer.get(),
                astc_mode=self.var_astc.get(),
            )
            if restart:
                self.vm.stop_emulator_cleanly()
                time.sleep(1.5)
            self.cfg.apply_updates(updates, backup_tag="engine_save")
            self._log(f"Konfigurasi bluestacks.conf disimpan ({len(updates)} kunci).", "ok")
            if restart:
                ok, msg = self.vm.launch_emulator(inst)
                self._log(f"Restart MSI: {msg}", "ok" if ok else "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_apply_affinity(self) -> None:
        mask = self._selected_affinity_mask()
        prio = self._selected_priority()

        def _work():
            res = pin_emulator_processes(mask, prio, include_service=False)
            if res:
                self._log(f"Affinity 0x{mask:04X} diterapkan ke {len(res)} proses.", "ok")
            else:
                self._log("HD-Player.exe tidak ditemukan (buka MSI terlebih dahulu).", "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_patch_vm(self) -> None:
        inst = self.active_instance.name if self.active_instance else "Pie64"

        def _work():
            self._log(f"Menerapkan patch VirtualBox VM pada {inst}...", "info")
            ok, msgs = self.vm.apply_deep_vm_patch(
                instance=inst,
                disable_spec_ctrl=self.var_vm_spec.get(),
                enable_paravirt_kvm=self.var_vm_kvm.get(),
                enable_vpid_ux=self.var_vm_vpid.get(),
                disable_hpet=self.var_vm_vpid.get(),
                stop_if_running=True,
                relaunch_after=True,
            )
            for m in msgs:
                self._log(m, "ok" if ok else "warn")
            if self.var_vm_gpu.get():
                ok_g, mg = self.vm.force_hd_player_dedicated_gpu()
                self._log(mg, "ok" if ok_g else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_open_nvcp(self) -> None:
        ok, msg = open_nvidia_control_panel()
        self._log(msg, "ok" if ok else "warn")

    def _action_permanent_debloat(self) -> None:
        def _work():
            ok, msg = self.adb.apply_permanent_android_debloat()
            self._log(msg, "ok" if ok else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_strip_bloat(self) -> None:
        def _work():
            ok, msg, _ = self.adb.strip_guest_bloat(trim_caches=self.var_and_trim.get())
            self._log(msg, "ok" if ok else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restore_android(self) -> None:
        def _work():
            ok, msg = self.adb.restore_android_packages()
            self._log(msg, "ok" if ok else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_apply_android(self) -> None:
        def _work():
            ok_adb, msg_adb = self.adb.connect()
            if not ok_adb:
                self._log(f"ADB gagal tersambung: {msg_adb}", "err")
                return
            if self.var_and_anim_off.get():
                ok, m = self.adb.set_android_animations(False)
                self._log(m, "ok" if ok else "warn")
            if self.var_and_sf_lat.get():
                ok, m = self.adb.tune_surfaceflinger_latency(True)
                self._log(m, "ok" if ok else "warn")
            if self.var_and_kernel.get():
                ok, m = self.adb.tune_guest_kernel_vm()
                self._log(m, "ok" if ok else "warn")
            ok_b, m_b, _ = self.adb.strip_guest_bloat(trim_caches=self.var_and_trim.get())
            self._log(m_b, "ok" if ok_b else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restore_all(self) -> None:
        if not messagebox.askyesno(
            "Restore All (Stock)",
            "Kembalikan semua konfigurasi bluestacks.conf, VM .bstk, paket Android, GPU preference, dan CPU affinity ke kondisi bawaan pabrik?",
        ):
            return
        inst = self.active_instance.name if self.active_instance else "Pie64"

        def _work():
            self._log("Memulai Restore All ke pengaturan bawaan...", "warn")
            if self.adb.connect()[0]:
                ok_a, m_a = self.adb.restore_android_packages()
                self._log(m_a, "ok" if ok_a else "warn")
                self.adb.set_android_animations(True)
                self.adb.tune_surfaceflinger_latency(False)
                self.adb.set_live_max_fps(240)
            self.vm.stop_emulator_cleanly()
            time.sleep(1.5)
            baks = self.cfg.list_backups()
            if baks:
                self.cfg.restore_backup(baks[-1])
                self._log(f"bluestacks.conf dipulihkan dari {baks[-1].name}.", "ok")
            ok_v, mv = self.vm.restore_bstk(inst)
            self._log(mv, "ok" if ok_v else "warn")
            ok_g, mg = self.vm.clear_hd_player_gpu_preference()
            self._log(mg, "ok" if ok_g else "warn")
            self.timer_guard.disable()
            self._refresh_status()
            self._log("Restore All selesai. Silakan buka ulang MSI App Player.", "ok")

        self._run_bg(_work)

    # =========================================================================
    # REAL SURFACEFLINGER LIVE FPS MONITOR
    # =========================================================================
    def _toggle_live_monitor(self) -> None:
        if not self._monitor_running:
            self._monitor_running = True
            self.btn_mon_toggle.set_state(text="Stop Live Monitor", variant="danger", icon="stop")
            self.btn_dash_mon.set_state(text="Stop Live FPS", variant="danger", icon="stop")
            self._log("Live SurfaceFlinger FPS Monitor dimulai.", "info")
            self._schedule_monitor()
        else:
            self._monitor_running = False
            self.btn_mon_toggle.set_state(text="Start Live Monitor", variant="primary", icon="play")
            self.btn_dash_mon.set_state(text="Start Live FPS", variant="secondary", icon="activity")
            if self._monitor_after_id:
                try:
                    self.root.after_cancel(self._monitor_after_id)
                except Exception:
                    pass
                self._monitor_after_id = None
            self._log("Live FPS Monitor dihentikan.", "info")

    def _schedule_monitor(self) -> None:
        if not self._monitor_running or self._closed:
            return
        self._run_bg(self._sample_fps_once)
        self._monitor_after_id = self._safe_after(1200, self._schedule_monitor)

    def _sample_fps_once(self) -> None:
        sample: Optional[FpsSample] = self.adb.measure_surfaceflinger_fps()
        live_cap = self.adb.get_live_max_fps()

        def _update():
            if self._closed:
                return
            if live_cap is not None:
                self.lbl_m_cap.configure(text=str(live_cap))
                self.mat_fps.configure(text=f"{live_cap} FPS")
            if sample:
                self.lbl_m_fps.configure(text=f"{sample.avg_fps:.0f}")
                self.lbl_m_low.configure(text=f"{sample.low_1pct_fps:.0f}")
                self.lbl_m_ms.configure(text=f"{sample.frame_time_ms:.1f}")
                self.dash_kpi_fps.configure(text=f"{sample.avg_fps:.0f}")
                self.dash_kpi_low.configure(text=f"{sample.low_1pct_fps:.0f}")
                self.dash_kpi_ms.configure(text=f"{sample.frame_time_ms:.1f}")
                short = sample.layer_name if len(sample.layer_name) <= 52 else sample.layer_name[:49] + "..."
                self.lbl_mon_layer.configure(text=f"Layer: {short}")
                self.fps_chart.push(sample.avg_fps, sample.low_1pct_fps)
                if self._wave_mode.get() == "fps":
                    self.dash_chart.push(sample.avg_fps, sample.low_1pct_fps)
            else:
                self.lbl_mon_layer.configure(text="Layer: belum ada frame aktif (buka game)")

        self._safe_after(0, _update)

    def _on_close(self) -> None:
        self._closed = True
        self._monitor_running = False
        self._guard_running = False
        for anim in self._ambient_animators:
            anim.stop()
        for aid in (self._guard_after_id, self._monitor_after_id, self._pulse_after_id, self._thermal_after_id):
            if aid:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
        self.timer_guard.disable()
        self.root.destroy()


def launch_gui() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    try:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico = base / "NitroCore.ico"
        if ico.exists():
            root.iconbitmap(default=str(ico))
    except Exception:
        pass
    NitroCoreApp(root)
    root.mainloop()
