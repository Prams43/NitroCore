"""NitroCore v5.0 Desktop Console (Finex Void Aesthetic).

Design reference: https://finex-internet.aura.build/
- Deep Void Black (#020202) canvas with subtle diagonal micro-stripes
- Near-Black Cockpit Frame (#0A0A0A) & Zinc-900 (#111113) cards with white/10 hairlines
- Bundled Plus Jakarta Sans + Oswald TTF fonts loaded natively via Win32 FR_PRIVATE
- Full-pill stadium buttons (Pure White CTA, Glowing Cyan Beam, Tinted Cyan, Dark Zinc)
- Centerpiece 270-degree Cyan Arc Speedometer Gauge & 3 right-rail Sparkline Cards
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
    disable_process_power_throttling,
    find_emulator_processes,
    pin_emulator_processes,
    spread_emulator_vcpu_threads,
)
from .icons import IconLibrary
from .smart_launch import smart_launch
from .telemetry import CpuLoadSampler, get_ram_usage, query_cpu_clock_and_temp
from .tokens import (
    ACCENT,
    ACCENT_BORDER,
    ACCENT_SUBTLE,
    BG_APP,
    BG_CHROME,
    BG_CONTROL,
    BG_SURFACE,
    BORDER_DEFAULT,
    BORDER_SUBTLE,
    CYAN_400,
    DANGER,
    DANGER_TEXT,
    PURE_WHITE,
    RADIUS_LG,
    RADIUS_MD,
    SECONDARY_ACCENT,
    SECONDARY_BORDER,
    SECONDARY_TINT,
    SUCCESS,
    SUCCESS_BORDER,
    SUCCESS_GLOW,
    SUCCESS_SUBTLE,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARNING,
    ZINC_900,
    Typography,
    apply_windows_dark_chrome,
    register_bundled_fonts,
)
from .ui_widgets import (
    CoreMapWidget,
    DiagonalStripeBackdrop,
    FinexCapsuleTabs,
    FinexCard,
    FinexOnlinePill,
    FinexPillButton,
    FinexSparkCard,
    FinexSpeedGauge,
    InteractiveTelemetryChart,
    SegmentedControl,
    ToggleSwitch,
    _render_rounded_rect,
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
    """NitroCore v5.0 Finex-inspired Console for MSI App Player."""

    TABS: List[Tuple[str, str]] = [
        ("dashboard", "Dashboard"),
        ("engine", "Engine"),
        ("hardware", "Hardware"),
        ("android", "Android"),
        ("telemetry", "Telemetry"),
    ]

    def __init__(self, root: tk.Tk) -> None:
        register_bundled_fonts()
        self.root = root
        self.root.title(f"NitroCore v{__version__}")
        self.root.configure(bg=BG_APP)
        self.root.geometry("1160x700")
        self.root.minsize(1060, 580)

        self.typo = Typography(root)
        self.icons = IconLibrary()
        self._logo_img = create_brand_logo(28)
        self._info_well_imgs: List[object] = []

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
        self._active_tab = "dashboard"
        self._wave_mode = tk.StringVar(value="fps")
        self._monitor_running = False
        self._guard_running = False
        self._monitor_after_id: Optional[str] = None
        self._guard_after_id: Optional[str] = None
        self._pulse_after_id: Optional[str] = None
        self._thermal_after_id: Optional[str] = None
        self._page_frames: Dict[str, tk.Frame] = {}
        self._recent_logs: List[str] = []
        self._last_fps: Optional[float] = None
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
        self.var_thread_spread = tk.BooleanVar(value=True)
        self.var_disable_ecoqos = tk.BooleanVar(value=True)

        self.var_vm_spec = tk.BooleanVar(value=True)
        self.var_vm_kvm = tk.BooleanVar(value=False)
        self.var_vm_vpid = tk.BooleanVar(value=False)
        self.var_vm_gpu = tk.BooleanVar(value=True)

        self.var_and_anim_off = tk.BooleanVar(value=True)
        self.var_and_sf_lat = tk.BooleanVar(value=True)
        self.var_and_kernel = tk.BooleanVar(value=True)
        self.var_and_trim = tk.BooleanVar(value=True)
        self.var_and_fixed_perf = tk.BooleanVar(value=True)
        self.var_guest_res = tk.StringVar(value="stock")

        self._setup_styles()
        self._build_layout()
        self._build_dashboard_tab()
        self._build_engine_tab()
        self._build_hardware_tab()
        self._build_android_tab()
        self._build_telemetry_tab()

        self._select_tab("dashboard")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(20, lambda: apply_windows_dark_chrome(self.root))

        self._run_bg(self._initial_scan)
        self._schedule_system_pulse()
        self._schedule_thermal_poll()

    # =========================================================================
    # STYLES & REUSABLE FINEX PRIMITIVES
    # =========================================================================
    def _setup_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Finex.Vertical.TScrollbar",
            background="#222226",
            troughcolor=BG_APP,
            bordercolor=BG_APP,
            arrowcolor=TEXT_DIM,
            darkcolor="#222226",
            lightcolor="#222226",
            relief="flat",
        )
        style.map(
            "Finex.Vertical.TScrollbar",
            background=[("active", "#323238"), ("pressed", CYAN_400)],
        )

    def _safe_after(self, delay_ms: int, fn) -> Optional[str]:
        if self._closed:
            return None
        try:
            return self.root.after(delay_ms, fn)
        except (RuntimeError, tk.TclError):
            return None

    def _hairline(self, parent: tk.Widget, color: str = BORDER_SUBTLE, pady: Tuple[int, int] = (10, 10)) -> None:
        tk.Frame(parent, bg=color, height=1).pack(fill="x", pady=pady)

    def _info_row(self, parent: tk.Widget, icon_name: str, primary: str, secondary: str, bg: str = BG_CHROME) -> Tuple[tk.Label, tk.Label]:
        """Finex left-rail icon-square + stacked primary/muted info item."""
        row = tk.Frame(parent, bg=bg)
        row.pack(fill="x", pady=7)
        well = tk.Canvas(row, width=36, height=36, bg=bg, bd=0, highlightthickness=0)
        well.pack(side="left", padx=(0, 12))
        wbg = _render_rounded_rect(36, 36, 9, "#151518", "#242429", bg, 1)
        ico = self.icons.get(icon_name, TEXT_MUTED, size=15, stroke=1.7)
        self._info_well_imgs.extend([wbg, ico])
        well.create_image(0, 0, anchor="nw", image=wbg)
        well.create_image(18, 18, image=ico)

        txt = tk.Frame(row, bg=bg)
        txt.pack(side="left", fill="x", expand=True)
        l1 = tk.Label(txt, text=primary, bg=bg, fg=PURE_WHITE, font=self.typo.body_med, anchor="w")
        l1.pack(fill="x")
        l2 = tk.Label(txt, text=secondary, bg=bg, fg=TEXT_DIM, font=self.typo.caption, anchor="w")
        l2.pack(fill="x", pady=(1, 0))
        return l1, l2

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
        row.pack(fill="x", pady=6)
        left = tk.Frame(row, bg=BG_SURFACE)
        left.pack(side="left", fill="x", expand=True, padx=(0, 14))
        tk.Label(left, text=title, bg=BG_SURFACE, fg=PURE_WHITE, font=self.typo.body_bold, anchor="w").pack(fill="x")
        tk.Label(
            left,
            text=desc,
            bg=BG_SURFACE,
            fg=TEXT_MUTED,
            font=self.typo.caption,
            anchor="w",
            wraplength=360,
            justify="left",
        ).pack(fill="x", pady=(2, 0))
        ToggleSwitch(row, variable=var, command=command, bg=BG_SURFACE).pack(side="right", anchor="center")
        if divider:
            tk.Frame(parent, bg=BORDER_SUBTLE, height=1).pack(fill="x", pady=(4, 0))

    def _section_title(self, parent: tk.Widget, heading: str, subtitle: str, bg: str = BG_SURFACE) -> tk.Frame:
        hdr = tk.Frame(parent, bg=bg)
        hdr.pack(fill="x", pady=(0, 12))
        left = tk.Frame(hdr, bg=bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=heading, bg=bg, fg=PURE_WHITE, font=self.typo.h1, anchor="w").pack(fill="x")
        tk.Label(left, text=subtitle, bg=bg, fg=TEXT_MUTED, font=self.typo.caption, anchor="w").pack(fill="x", pady=(2, 0))
        return hdr

    # =========================================================================
    # ROOT SHELL: VOID DIAGONAL BACKDROP + FLOATING FINEX HEADER + SCROLL BODY
    # =========================================================================
    def _build_layout(self) -> None:
        # Subtle Finex diagonal micro-stripe backdrop across the entire window
        self._backdrop = DiagonalStripeBackdrop(self.root, bg=BG_APP)
        self._backdrop.place(x=0, y=0, relwidth=1.0, relheight=1.0)

        # ---- TOP FINEX HEADER BAR ----
        top = tk.Frame(self.root, bg=BG_CHROME, height=64)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Frame(self.root, bg=BORDER_DEFAULT, height=1).pack(fill="x")

        # Left Brand Wordmark + Custom Brush N Logo
        t_left = tk.Frame(top, bg=BG_CHROME)
        t_left.pack(side="left", padx=(20, 12), pady=14)
        tk.Label(t_left, image=self._logo_img, bg=BG_CHROME, bd=0).pack(side="left", padx=(0, 10))
        tk.Label(t_left, text="NITRO", bg=BG_CHROME, fg=PURE_WHITE, font=self.typo.brand).pack(side="left")
        tk.Label(t_left, text="CORE", bg=BG_CHROME, fg=CYAN_400, font=self.typo.brand).pack(side="left")
        tk.Label(t_left, text=f"v{__version__}", bg=BG_CHROME, fg=TEXT_DIM, font=self.typo.mono_xs).pack(
            side="left", padx=(7, 0), pady=(3, 0)
        )

        # Center Floating Finex Capsule Pill Tabs
        t_center = tk.Frame(top, bg=BG_CHROME)
        t_center.place(relx=0.5, rely=0.5, anchor="center")
        self.capsule_tabs = FinexCapsuleTabs(
            t_center,
            tabs=self.TABS,
            on_select=self._select_tab,
            parent_bg=BG_CHROME,
            height=38,
            font=self.typo.caption_med,
        )
        self.capsule_tabs.pack()

        # Right Status Pill + Refresh + Iconic Finex Solid White Pill CTA
        t_right = tk.Frame(top, bg=BG_CHROME)
        t_right.pack(side="right", padx=(8, 20), pady=13)

        self.online_pill = FinexOnlinePill(t_right, parent_bg=BG_CHROME, font=self.typo.caption_med)
        self.online_pill.pack(side="left", padx=(0, 8))

        FinexPillButton(
            t_right,
            text="",
            command=lambda: self._run_bg(self._refresh_status),
            icons=self.icons,
            icon="refresh",
            variant="dark",
            parent_bg=BG_CHROME,
            height=34,
            padx=8,
            min_width=36,
        ).pack(side="left", padx=(0, 8))

        FinexPillButton(
            t_right,
            text="Boost Engine",
            command=self._action_full_boost,
            variant="white",
            parent_bg=BG_CHROME,
            height=34,
            padx=18,
            font=self.typo.caption_bold,
        ).pack(side="left")

        # ---- SCROLLABLE MAIN WORKSPACE ----
        wrap = tk.Frame(self.root, bg=BG_APP)
        wrap.pack(fill="both", expand=True)

        self.page_canvas = tk.Canvas(wrap, bg=BG_APP, bd=0, highlightthickness=0)
        self.page_sb = ttk.Scrollbar(wrap, orient="vertical", command=self.page_canvas.yview, style="Finex.Vertical.TScrollbar")
        self.page_canvas.configure(yscrollcommand=self.page_sb.set)
        self.page_canvas.pack(side="left", fill="both", expand=True, padx=(20, 4), pady=16)
        self.page_sb.pack(side="right", fill="y", pady=16, padx=(0, 6))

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

    def _select_tab(self, tab_id: str) -> None:
        self._active_tab = tab_id
        self.capsule_tabs.set_active(tab_id)
        for tid, frame in self._page_frames.items():
            if tid == tab_id:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self.page_canvas.yview_moveto(0.0)
        self._safe_after(10, lambda: self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all")))

    # =========================================================================
    # TAB 1: DASHBOARD (FINEX 3-COLUMN SPEEDOMETER COCKPIT + STREAM + QUICK CAP)
    # =========================================================================
    def _build_dashboard_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["dashboard"] = page

        # 1. MAIN FINEX 3-COLUMN COCKPIT FRAME (#0A0A0A + top cyan gradient highlight)
        cockpit = FinexCard(
            page,
            bg=BG_CHROME,
            border=BORDER_DEFAULT,
            parent_bg=BG_APP,
            radius=RADIUS_LG,
            padx=22,
            pady=18,
            top_highlight=CYAN_400,
        )
        cockpit.pack(fill="x", pady=(0, 14))

        grid = tk.Frame(cockpit.body, bg=BG_CHROME)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=28)
        grid.columnconfigure(1, weight=42)
        grid.columnconfigure(2, weight=30)

        # ---- LEFT COLUMN: CONNECTION / SYSTEM NODES + STATUS CARD ----
        col_l = tk.Frame(grid, bg=BG_CHROME)
        col_l.grid(row=0, column=0, sticky="nsew", padx=(0, 16))

        tk.Label(col_l, text="ENGINE NODE", bg=BG_CHROME, fg=TEXT_DIM, font=self.typo.mono_xs, anchor="w").pack(
            fill="x", pady=(0, 6)
        )

        inst0 = self.active_instance
        self.lbl_info_inst, self.lbl_info_inst_sub = self._info_row(
            col_l,
            "smartphone",
            f"{inst0.name if inst0 else 'Pie64'} (ADB {inst0.adb_port if inst0 else 5555})",
            "Active MSI App Player Instance",
        )
        self.lbl_info_cpu, self.lbl_info_cpu_sub = self._info_row(
            col_l,
            "cpu",
            f"{self.topo.p_core_count} P-Core / {self.topo.e_core_count} E-Core",
            self.topo.cpu_name[:34],
        )
        self.lbl_info_vm, self.lbl_info_vm_sub = self._info_row(
            col_l,
            "layers",
            "Memindai VM & GPU...",
            "VirtualBox Hypervisor + RTX",
        )

        # Instance Quick Picker if multiple instances exist
        if len(self.instances) > 1:
            inst_opts = [(i.name, i.name) for i in self.instances[:3]]
            SegmentedControl(
                col_l,
                options=inst_opts,
                variable=self.var_instance,
                command=self._on_instance_selected,
                parent_bg=BG_CHROME,
                font=self.typo.mono_xs,
                padx=8,
                pady=4,
            ).pack(anchor="w", pady=(4, 8))

        # Bottom-Left Finex "System Optimal" Status Card
        st_card = FinexCard(col_l, bg=BG_SURFACE, border=BORDER_SUBTLE, parent_bg=BG_CHROME, radius=RADIUS_MD, padx=14, pady=12)
        st_card.pack(fill="x", side="bottom", pady=(10, 0))

        st_top = tk.Frame(st_card.body, bg=BG_SURFACE)
        st_top.pack(fill="x")
        self.st_dot = tk.Canvas(st_top, width=10, height=10, bg=BG_SURFACE, bd=0, highlightthickness=0)
        self.st_dot.pack(side="left", padx=(0, 7))
        self.st_dot.create_oval(1, 1, 9, 9, fill=TEXT_DIM, outline="")
        self.lbl_sys_title = tk.Label(st_top, text="System Standby", bg=BG_SURFACE, fg=PURE_WHITE, font=self.typo.caption_bold, anchor="w")
        self.lbl_sys_title.pack(side="left")

        self.lbl_sys_desc = tk.Label(
            st_card.body,
            text="0 DLL injection, 0 fake FPS. Klik Smart Launch atau Boost Engine untuk memulai.",
            bg=BG_SURFACE,
            fg=TEXT_MUTED,
            font=self.typo.caption,
            anchor="w",
            justify="left",
            wraplength=230,
        )
        self.lbl_sys_desc.pack(fill="x", pady=(4, 10))

        FinexPillButton(
            st_card.body,
            text="Restore All (Stock)",
            command=self._action_restore_all,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=30,
            padx=12,
            font=self.typo.caption,
        ).pack(fill="x")

        # ---- CENTER COLUMN: FINEX SPEEDOMETER GAUGE + HERO PILL BUTTONS ----
        col_c = tk.Frame(grid, bg=BG_CHROME)
        col_c.grid(row=0, column=1, sticky="nsew", padx=8)

        tk.Label(
            col_c,
            text="EMULATOR PERFORMANCE",
            bg=BG_CHROME,
            fg=TEXT_MUTED,
            font=self.typo.mono_xs,
        ).pack(pady=(0, 2))

        self.speed_gauge = FinexSpeedGauge(
            col_c,
            size=268,
            bg=BG_CHROME,
            num_font=self.typo.gauge_num,
            dec_font=self.typo.gauge_dec,
            sub_font=self.typo.mono_xs,
        )
        self.speed_gauge.pack(pady=(4, 10))

        # Center Hero Finex Beam Button ("Boost Engine ->")
        FinexPillButton(
            col_c,
            text="Boost Engine Live",
            command=self._action_full_boost,
            icons=self.icons,
            icon="arrow-right",
            variant="beam",
            parent_bg=BG_CHROME,
            height=44,
            padx=26,
            font=self.typo.body_bold,
        ).pack(pady=(0, 10))

        # Two Finex Side-by-Side Pills ("Smart Launch" dark pill | "Start Live FPS" cyan pill)
        act_row = tk.Frame(col_c, bg=BG_CHROME)
        act_row.pack()
        FinexPillButton(
            act_row,
            text="Smart Launch",
            command=self._action_smart_launch,
            icons=self.icons,
            icon="play",
            variant="dark",
            parent_bg=BG_CHROME,
            height=36,
            padx=16,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))

        self.btn_dash_mon = FinexPillButton(
            act_row,
            text="LIVE FPS PROBE",
            command=self._toggle_live_monitor,
            icons=self.icons,
            icon="activity",
            variant="cyan",
            parent_bg=BG_CHROME,
            height=36,
            padx=16,
            font=self.typo.caption_bold,
        )
        self.btn_dash_mon.pack(side="left")

        # ---- RIGHT COLUMN: 3 FINEX SPARKLINE METRIC CARDS ----
        col_r = tk.Frame(grid, bg=BG_CHROME)
        col_r.grid(row=0, column=2, sticky="nsew", padx=(16, 0))

        self.card_fps = FinexSparkCard(
            col_r,
            title="FPS / CPU",
            unit="fps",
            icon_name="activity",
            accent=CYAN_400,
            tint_bg=ACCENT_SUBTLE,
            tint_border=ACCENT_BORDER,
            icons=self.icons,
            mode="spark",
            parent_bg=BG_CHROME,
            val_font=self.typo.metric_xl,
            unit_font=self.typo.caption,
            label_font=self.typo.mono_xs,
        )
        self.card_fps.pack(fill="x", pady=(0, 10))

        self.card_mem = FinexSparkCard(
            col_r,
            title="HOST MEMORY",
            unit="GB",
            icon_name="layers",
            accent=SECONDARY_ACCENT,
            tint_bg=SECONDARY_TINT,
            tint_border=SECONDARY_BORDER,
            icons=self.icons,
            mode="spark",
            parent_bg=BG_CHROME,
            val_font=self.typo.metric_xl,
            unit_font=self.typo.caption,
            label_font=self.typo.mono_xs,
        )
        self.card_mem.pack(fill="x", pady=(0, 10))

        self.card_lat = FinexSparkCard(
            col_r,
            title="FRAME / TEMP",
            unit="ms",
            icon_name="gauge",
            accent=SUCCESS,
            tint_bg=SUCCESS_SUBTLE,
            tint_border=SUCCESS_BORDER,
            icons=self.icons,
            mode="bar",
            parent_bg=BG_CHROME,
            val_font=self.typo.metric_xl,
            unit_font=self.typo.caption,
            label_font=self.typo.mono_xs,
        )
        self.card_lat.pack(fill="x")

        # 2. BOTTOM ROW: QUICK FPS CAP & SESSION FEED (LEFT) | LIVE WAVE CHART (RIGHT)
        bot = tk.Frame(page, bg=BG_APP)
        bot.pack(fill="x")
        bot.columnconfigure(0, weight=44)
        bot.columnconfigure(1, weight=56)

        cap_card = FinexCard(bot, bg=BG_CHROME, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=18, pady=16)
        cap_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self._section_title(cap_card.body, "Quick FPS Cap", "Buka batas 240 FPS lewat bst.max_fps & config", bg=BG_CHROME)

        SegmentedControl(
            cap_card.body,
            options=[(v, v) for v in ("240", "300", "360", "480", "999")],
            variable=self.var_fps,
            parent_bg=BG_CHROME,
            font=self.typo.mono_sm,
            padx=11,
            pady=5,
        ).pack(anchor="w", pady=(0, 10))

        cap_btns = tk.Frame(cap_card.body, bg=BG_CHROME)
        cap_btns.pack(fill="x", pady=(0, 8))
        FinexPillButton(
            cap_btns,
            text="Terapkan Cap Live",
            command=self._action_apply_fps_only,
            icons=self.icons,
            icon="check",
            variant="white",
            parent_bg=BG_CHROME,
            height=32,
            padx=16,
            font=self.typo.caption_bold,
        ).pack(side="left")

        self.lbl_dash_abi = tk.Label(
            cap_card.body,
            text="Game ABI: memindai...",
            bg=BG_CHROME,
            fg=TEXT_MUTED,
            font=self.typo.mono_xs,
            anchor="w",
        )
        self.lbl_dash_abi.pack(fill="x", pady=(4, 6))
        tk.Frame(cap_card.body, bg=BORDER_SUBTLE, height=1).pack(fill="x", pady=(2, 8))
        self.lbl_mini_feed = tk.Label(
            cap_card.body,
            text="Menunggu aksi optimasi...",
            bg=BG_CHROME,
            fg=TEXT_MUTED,
            font=self.typo.mono_xs,
            anchor="nw",
            justify="left",
            wraplength=390,
        )
        self.lbl_mini_feed.pack(fill="x")

        wave_card = FinexCard(bot, bg=BG_CHROME, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=18, pady=16)
        wave_card.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        wh = self._section_title(wave_card.body, "Telemetry Stream", "Arahkan kursor di grafik untuk membaca nilai presisi", bg=BG_CHROME)
        SegmentedControl(
            wh,
            options=[("fps", "Real FPS"), ("cpu", "CPU & RAM")],
            variable=self._wave_mode,
            command=self._set_chart_mode,
            parent_bg=BG_CHROME,
            font=self.typo.caption_bold,
            padx=10,
            pady=4,
        ).pack(side="right", anchor="n")

        self.dash_chart = InteractiveTelemetryChart(
            wave_card.body,
            height=168,
            max_points=60,
            y_max=240.0,
            line_color=CYAN_400,
            secondary_color=SECONDARY_ACCENT,
            bg=BG_CHROME,
            unit=" fps",
            mono_font=self.typo.mono_family,
        )
        self.dash_chart.pack(fill="x")

    # =========================================================================
    # TAB 2: ENGINE (bluestacks.conf)
    # =========================================================================
    def _build_engine_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["engine"] = page

        grid = tk.Frame(page, bg=BG_APP)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1)

        c_left = FinexCard(grid, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        c_left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self._section_title(c_left.body, "Engine Flags", "Konfigurasi aman pada bluestacks.conf tanpa menyentuh game")

        self._switch_row(c_left.body, "Disable IMGD telemetry", "Matikan layanan diagnostik & unggah log latar belakang MSI.", self.var_disable_imgd)
        self._switch_row(c_left.body, "Disable memory deduplication", "Hindari pemindaian RAM periodik yang memicu micro-stutter.", self.var_disable_dedup)
        self._switch_row(c_left.body, "Strip UI bloat & promo", "Nonaktifkan iklan overlay, notifikasi promo & game center.", self.var_disable_bloat)
        self._switch_row(c_left.body, "Quiet engine logs", "Kurangi penulisan log disk saat bermain intensif.", self.var_quiet_logs)
        self._switch_row(c_left.body, "Disable gamepad polling", "Hentikan polling controller jika bermain pakai keyboard & mouse.", self.var_disable_gamepad, divider=False)

        c_right = FinexCard(
            grid, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18, top_highlight=CYAN_400
        )
        c_right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self._section_title(c_right.body, "Alokasi & Renderer", "Profil stabil untuk GPU NVIDIA RTX + CPU 6 P-Core")

        def _seg(title: str, var: tk.StringVar, opts: List[Tuple[str, str]]) -> None:
            tk.Label(c_right.body, text=title, bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
                fill="x", pady=(6, 5)
            )
            SegmentedControl(c_right.body, options=opts, variable=var, parent_bg=BG_SURFACE, font=self.typo.mono_xs, padx=11, pady=5).pack(
                anchor="w", pady=(0, 6)
            )

        _seg("Graphics renderer", self.var_renderer, [("vlcn", "Vulkan"), ("gl", "OpenGL"), ("dx", "DirectX")])
        _seg("ASTC texture decoding", self.var_astc, [("disabled", "Disabled"), ("software", "Software"), ("hardware", "Hardware")])
        _seg("Alokasi vCPU", self.var_cpus, [("4", "4 Core"), ("6", "6 Core"), ("8", "8 Core")])
        _seg("Alokasi RAM VM", self.var_ram, [("4096", "4 GB"), ("6144", "6 GB"), ("8192", "8 GB")])

        self._hairline(c_right.body, pady=(12, 14))
        btn_row = tk.Frame(c_right.body, bg=BG_SURFACE)
        btn_row.pack(fill="x")
        FinexPillButton(
            btn_row,
            text="Simpan Konfigurasi",
            command=lambda: self._action_save_config(restart=False),
            variant="white",
            parent_bg=BG_SURFACE,
            height=38,
            padx=20,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 10))
        FinexPillButton(
            btn_row,
            text="Simpan & Restart MSI",
            command=lambda: self._action_save_config(restart=True),
            icons=self.icons,
            icon="refresh",
            variant="dark",
            parent_bg=BG_SURFACE,
            height=38,
            padx=18,
            font=self.typo.caption_bold,
        ).pack(side="left")

    # =========================================================================
    # TAB 3: HARDWARE (HYBRID CPU P-CORE PINNING & VIRTUALBOX HYPERVISOR)
    # =========================================================================
    def _build_hardware_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["hardware"] = page

        map_card = FinexCard(page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        map_card.pack(fill="x", pady=(0, 14))
        hdr = self._section_title(
            map_card.body,
            f"Topologi CPU: {self.topo.cpu_name}",
            f"{self.topo.p_core_count} P-Core ({self.topo.p_thread_count}T) dan {self.topo.e_core_count} E-Core ({self.topo.e_thread_count}T) terdeteksi",
        )
        self.lbl_hw_gpu = tk.Label(hdr, text="GPU: memindai...", bg=BG_SURFACE, fg=CYAN_400, font=self.typo.mono_xs)
        self.lbl_hw_gpu.pack(side="right", anchor="n")

        p_idx = _mask_indices(self.topo.p_all_threads_mask, self.topo.logical_count)
        e_idx = _mask_indices(self.topo.e_cores_mask, self.topo.logical_count)
        self.core_map = CoreMapWidget(map_card.body, p_idx, e_idx, bg=BG_SURFACE)
        self.core_map.pack(fill="x")
        self.core_map.set_mask(self.topo.p_all_threads_mask if self.topo.is_hybrid else self.topo.all_mask)

        grid = tk.Frame(page, bg=BG_APP)
        grid.pack(fill="x")
        grid.columnconfigure((0, 1), weight=1)

        c_aff = FinexCard(grid, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        c_aff.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self._section_title(c_aff.body, "CPU Affinity & Timer", "Kunci HD-Player.exe khusus di P-Core berkecepatan tinggi")

        tk.Label(c_aff.body, text="Preset affinity", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
            fill="x", pady=(2, 5)
        )
        SegmentedControl(
            c_aff.body,
            options=[("p_all", "All P-Threads"), ("p_phys", "Physical P"), ("all", "All Cores")],
            variable=self.var_affinity,
            command=lambda _v: self._update_core_preview(),
            parent_bg=BG_SURFACE,
            font=self.typo.mono_xs,
            padx=10,
            pady=5,
        ).pack(anchor="w", pady=(0, 10))

        tk.Label(c_aff.body, text="Prioritas proses", bg=BG_SURFACE, fg=TEXT_SECONDARY, font=self.typo.caption_bold, anchor="w").pack(
            fill="x", pady=(2, 5)
        )
        SegmentedControl(
            c_aff.body,
            options=[("high", "High"), ("above", "Above Normal"), ("normal", "Normal")],
            variable=self.var_priority,
            parent_bg=BG_SURFACE,
            font=self.typo.mono_xs,
            padx=10,
            pady=5,
        ).pack(anchor="w", pady=(0, 10))

        self._switch_row(
            c_aff.body,
            "Smart Per-Thread P-Core Spread",
            "Sebar thread vCPU/render terberat 1-ke-1 ke P-Core fisik berbeda.",
            self.var_thread_spread,
        )
        self._switch_row(
            c_aff.body,
            "Disable Windows 11 EcoQoS",
            "Matikan ProcessPowerThrottling pada HD-Player.exe & BstkSVC.exe.",
            self.var_disable_ecoqos,
        )
        self._switch_row(c_aff.body, "Timer resolution 1 ms", "Aktifkan timeBeginPeriod(1) selama NitroCore berjalan.", self.var_timer_1ms, command=self._on_timer_toggle)
        self._switch_row(c_aff.body, "Auto-Guard setiap 3 detik", "Kunci ulang affinity otomatis jika HD-Player direstart.", self.var_auto_guard, command=self._on_guard_toggle, divider=False)

        FinexPillButton(
            c_aff.body,
            text="Terapkan Affinity Sekarang",
            command=self._action_apply_affinity,
            variant="white",
            parent_bg=BG_SURFACE,
            height=38,
            font=self.typo.caption_bold,
        ).pack(fill="x", pady=(12, 0))

        c_vm = FinexCard(
            grid, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18, top_highlight=CYAN_400
        )
        c_vm.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self._section_title(c_vm.body, "Hypervisor & RTX GPU", "Patch VirtualBox VMM tanpa menyentuh file game")

        self.lbl_vm_summary = tk.Label(c_vm.body, text="VM status: memindai...", bg=BG_SURFACE, fg=CYAN_400, font=self.typo.mono_xs, anchor="w")
        self.lbl_vm_summary.pack(fill="x", pady=(0, 8))

        self._switch_row(c_vm.body, "Matikan SpecCtrl & IBPB-on-VM-Entry", "Pangkas overhead mitigasi Spectre saat transisi VM-Exit.", self.var_vm_spec)
        self._switch_row(c_vm.body, "Paravirt provider KVM", "Aktifkan antarmuka paravirtualisasi KVM pada hypervisor.", self.var_vm_kvm)
        self._switch_row(c_vm.body, "VT-x VPID & HPET Off", "Kurangi flush TLB dan latensi timer perangkat keras tamu.", self.var_vm_vpid)
        self._switch_row(c_vm.body, "Force RTX High-Performance GPU", "Arahkan HD-Player.exe ke GPU diskret NVIDIA via registry.", self.var_vm_gpu, divider=False)

        vm_btns = tk.Frame(c_vm.body, bg=BG_SURFACE)
        vm_btns.pack(fill="x", pady=(12, 0))
        FinexPillButton(
            vm_btns,
            text="Patch VM & Launch",
            command=self._action_patch_vm,
            icons=self.icons,
            icon="arrow-right",
            variant="beam",
            parent_bg=BG_SURFACE,
            height=38,
            padx=20,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 10))
        FinexPillButton(
            vm_btns,
            text="NVIDIA Panel",
            command=self._action_open_nvcp,
            icons=self.icons,
            icon="external",
            variant="dark",
            parent_bg=BG_SURFACE,
            height=38,
            padx=16,
            font=self.typo.caption_bold,
        ).pack(side="left")

    # =========================================================================
    # TAB 4: ANDROID (GUEST COMPOSITOR, KERNEL & REVERSIBLE DEBLOAT)
    # =========================================================================
    def _build_android_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["android"] = page

        top_c = FinexCard(
            page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18, top_highlight=CYAN_400
        )
        top_c.pack(fill="x", pady=(0, 14))
        hdr_and = self._section_title(
            top_c.body,
            "Guest Android & Debloat Aman",
            "Nonaktifkan 17 paket latar belakang Android (jalan otomatis via Root maupun ADB Shell non-root)",
        )
        self.lbl_and_root = tk.Label(hdr_and, text="ADB / Root: memindai...", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.mono_xs)
        self.lbl_and_root.pack(side="right", anchor="n")

        self.lbl_and_abi = tk.Label(top_c.body, text="Game ABI: memindai via ADB...", bg=BG_SURFACE, fg=PURE_WHITE, font=self.typo.mono_sm, anchor="w")
        self.lbl_and_abi.pack(fill="x")
        self.lbl_and_bloat = tk.Label(top_c.body, text="Bloatware aktif: memindai...", bg=BG_SURFACE, fg=TEXT_MUTED, font=self.typo.caption, anchor="w")
        self.lbl_and_bloat.pack(fill="x", pady=(3, 14))

        b_row = tk.Frame(top_c.body, bg=BG_SURFACE)
        b_row.pack(fill="x")
        FinexPillButton(
            b_row,
            text="Debloat Permanen (17 Paket)",
            command=self._action_permanent_debloat,
            variant="white",
            parent_bg=BG_SURFACE,
            height=38,
            padx=18,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))
        FinexPillButton(
            b_row,
            text="Strip RAM",
            command=self._action_strip_bloat,
            icons=self.icons,
            icon="bolt",
            variant="cyan",
            parent_bg=BG_SURFACE,
            height=38,
            padx=15,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))
        FinexPillButton(
            b_row,
            text="Aktifkan Root + Restart",
            command=self._action_enable_root,
            icons=self.icons,
            icon="shield",
            variant="dark",
            parent_bg=BG_SURFACE,
            height=38,
            padx=15,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))
        FinexPillButton(
            b_row,
            text="Restore Paket",
            command=self._action_restore_android,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=38,
            padx=14,
            font=self.typo.caption_bold,
        ).pack(side="left")

        # Middle Card: Display Resolution (Framebuffer Safe via bluestacks.conf)
        res_c = FinexCard(page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        res_c.pack(fill="x", pady=(0, 14))
        rh = self._section_title(
            res_c.body,
            "Display Resolution (Framebuffer Safe)",
            "Ubah fb_width/fb_height asli di bluestacks.conf + restart MSI agar layar tetap 16:9 & keymap akurat",
        )
        self.lbl_and_res = tk.Label(rh, text="Resolusi aktif: memindai...", bg=BG_SURFACE, fg=CYAN_400, font=self.typo.mono_xs)
        self.lbl_and_res.pack(side="right", anchor="n")

        res_row = tk.Frame(res_c.body, bg=BG_SURFACE)
        res_row.pack(fill="x")
        SegmentedControl(
            res_row,
            options=[("stock", "Stock (Asli)"), ("1080p", "1080p"), ("900p", "900p"), ("720p", "720p")],
            variable=self.var_guest_res,
            parent_bg=BG_SURFACE,
            font=self.typo.mono_xs,
            padx=12,
            pady=5,
        ).pack(side="left", padx=(0, 10))
        FinexPillButton(
            res_row,
            text="Terapkan & Restart MSI",
            command=self._action_apply_resolution,
            icons=self.icons,
            icon="refresh",
            variant="white",
            parent_bg=BG_SURFACE,
            height=34,
            padx=16,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))
        FinexPillButton(
            res_row,
            text="Fix Layar Kotak",
            command=self._action_fix_wm_override,
            icons=self.icons,
            icon="rotate-ccw",
            variant="dark",
            parent_bg=BG_SURFACE,
            height=34,
            padx=14,
            font=self.typo.caption_bold,
        ).pack(side="left")

        tune_c = FinexCard(page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        tune_c.pack(fill="x")
        self._section_title(tune_c.body, "Compositor, ART & Kernel Tuning", "Terapkan langsung ke sesi Android aktif lewat HD-Adb resmi")

        self._switch_row(tune_c.body, "Fixed Performance & Thermal Override", "Aktifkan cmd power fixed-performance & thermalservice override-status 0.", self.var_and_fixed_perf)
        self._switch_row(tune_c.body, "Matikan animasi sistem Android", "Set window, transition & animator duration scale ke 0.", self.var_and_anim_off)
        self._switch_row(tune_c.body, "SurfaceFlinger low-latency mode", "Aktifkan debug.sf.latch_unsignaled & matikan hwui vsync delay.", self.var_and_sf_lat)
        self._switch_row(tune_c.body, "Guest Linux kernel VM tuning", "Optimalkan vm.swappiness & sched_migration_cost di kernel tamu.", self.var_and_kernel)
        self._switch_row(tune_c.body, "Trim cache aplikasi non-game", "Bersihkan cache sementara proses latar belakang yang boros memori.", self.var_and_trim, divider=False)

        tune_btns = tk.Frame(tune_c.body, bg=BG_SURFACE)
        tune_btns.pack(fill="x", pady=(12, 0))
        FinexPillButton(
            tune_btns,
            text="Terapkan Tuning Android Live",
            command=self._action_apply_android,
            variant="white",
            parent_bg=BG_SURFACE,
            height=38,
            padx=22,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 10))
        FinexPillButton(
            tune_btns,
            text="ART Speed-Profile Compile",
            command=self._action_compile_art,
            icons=self.icons,
            icon="bolt",
            variant="cyan",
            parent_bg=BG_SURFACE,
            height=38,
            padx=18,
            font=self.typo.caption_bold,
        ).pack(side="left")

    # =========================================================================
    # TAB 5: TELEMETRY (REAL SURFACEFLINGER PROBE & FULL ACTIVITY LOG)
    # =========================================================================
    def _build_telemetry_tab(self) -> None:
        page = tk.Frame(self.page_host, bg=BG_APP)
        self._page_frames["telemetry"] = page

        sf_card = FinexCard(
            page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18, top_highlight=CYAN_400
        )
        sf_card.pack(fill="x", pady=(0, 14))
        hdr = self._section_title(
            sf_card.body,
            "Real SurfaceFlinger Frame Telemetry",
            "Membaca frameReadyTime asli dari compositor Android secara read-only",
        )
        self.lbl_mon_layer = tk.Label(hdr, text="Layer: belum terdeteksi", bg=BG_SURFACE, fg=TEXT_DIM, font=self.typo.mono_xs)
        self.lbl_mon_layer.pack(side="right", anchor="n")

        m_row = tk.Frame(sf_card.body, bg=BG_SURFACE)
        m_row.pack(fill="x", pady=(0, 12))
        for c in (0, 2, 4, 6):
            m_row.columnconfigure(c, weight=1)

        def _m(col: int, title: str, color: str) -> tk.Label:
            b = tk.Frame(m_row, bg=BG_SURFACE)
            b.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 14, 14 if col < 6 else 0))
            tk.Label(b, text=title, bg=BG_SURFACE, fg=TEXT_DIM, font=self.typo.mono_xs, anchor="w").pack(fill="x")
            l = tk.Label(b, text="--", bg=BG_SURFACE, fg=color, font=self.typo.metric_xl, anchor="w")
            l.pack(fill="x")
            return l

        self.lbl_m_fps = _m(0, "AVG FPS", CYAN_400)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=1, sticky="ns", pady=2)
        self.lbl_m_low = _m(2, "1% LOW FPS", SECONDARY_ACCENT)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=3, sticky="ns", pady=2)
        self.lbl_m_ms = _m(4, "FRAME TIME (MS)", SUCCESS)
        tk.Frame(m_row, bg=BORDER_SUBTLE, width=1).grid(row=0, column=5, sticky="ns", pady=2)
        self.lbl_m_cap = _m(6, "ACTIVE CAP", PURE_WHITE)

        self.fps_chart = InteractiveTelemetryChart(
            sf_card.body,
            height=162,
            max_points=60,
            y_max=240.0,
            line_color=CYAN_400,
            secondary_color=SECONDARY_ACCENT,
            bg=BG_SURFACE,
            unit=" fps",
            mono_font=self.typo.mono_family,
        )
        self.fps_chart.pack(fill="x", pady=(0, 12))

        ctrl = tk.Frame(sf_card.body, bg=BG_SURFACE)
        ctrl.pack(fill="x")
        self.btn_mon_toggle = FinexPillButton(
            ctrl,
            text="Start Live Monitor",
            command=self._toggle_live_monitor,
            icons=self.icons,
            icon="play",
            variant="cyan",
            parent_bg=BG_SURFACE,
            height=36,
            padx=18,
            font=self.typo.caption_bold,
        )
        self.btn_mon_toggle.pack(side="left", padx=(0, 8))
        FinexPillButton(
            ctrl,
            text="Sample 1x",
            command=lambda: self._run_bg(self._sample_fps_once),
            icons=self.icons,
            icon="activity",
            variant="dark",
            parent_bg=BG_SURFACE,
            height=36,
            padx=16,
            font=self.typo.caption_bold,
        ).pack(side="left", padx=(0, 8))
        FinexPillButton(
            ctrl,
            text="Reset Grafik",
            command=self._reset_charts,
            icons=self.icons,
            icon="rotate-ccw",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=36,
            padx=16,
            font=self.typo.caption,
        ).pack(side="right")

        log_card = FinexCard(page, bg=BG_SURFACE, border=BORDER_DEFAULT, parent_bg=BG_APP, radius=RADIUS_LG, padx=20, pady=18)
        log_card.pack(fill="x")
        lh = self._section_title(log_card.body, "Activity Log", "Catatan lengkap seluruh operasi engine NitroCore")
        FinexPillButton(
            lh,
            text="Bersihkan Log",
            command=self._clear_log,
            icons=self.icons,
            icon="trash",
            variant="ghost",
            parent_bg=BG_SURFACE,
            height=30,
            padx=14,
            font=self.typo.caption,
        ).pack(side="right", anchor="n")

        log_wrap = tk.Frame(log_card.body, bg=BG_CONTROL, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        log_wrap.pack(fill="x")
        self.txt_log = tk.Text(
            log_wrap,
            height=10,
            bg=BG_CONTROL,
            fg=TEXT_SECONDARY,
            font=self.typo.mono_xs,
            bd=0,
            padx=12,
            pady=10,
            state="disabled",
            wrap="word",
            insertbackground=CYAN_400,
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
                self._recent_logs.append(line if len(line) <= 62 else line[:59] + "...")
                self._recent_logs = self._recent_logs[-4:]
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

        self.card_mem.update_metric(f"{ram_used:.1f}", ram_pct, 100.0, f"/ {ram_total:.0f} GB")

        if self._last_fps is None:
            self.speed_gauge.set_reading(cpu_pct, 100.0, "HOST CPU LOAD %")
            self.card_fps.update_metric(f"{cpu_pct:.0f}", cpu_pct, 100.0, "% CPU")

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
                t_val = thm.temp_c or 0.0
                if self._last_fps is None:
                    self.card_lat.update_metric(f"{t_val:.0f}" if thm.temp_c else "--", t_val, 100.0, f"C | {f_str}")
                self.lbl_info_cpu_sub.configure(text=f"{f_str} | Suhu {t_val:.0f} C" if thm.temp_c else f_str)
            if gpu:
                self.lbl_hw_gpu.configure(text=f"{gpu.name} | {gpu.clock_mhz} MHz ({gpu.pstate}) | {gpu.power_w:.0f}W")
                self.lbl_info_vm_sub.configure(text=f"{gpu.name.replace('NVIDIA GeForce ', '')} ({gpu.pstate})")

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
        root_ok, root_bin = self.adb.get_root_info() if ok_adb else (False, "OFF")
        live_cap = self.adb.get_live_max_fps() if ok_adb else None
        bloat: Optional[GuestBloatSummary] = self.adb.inspect_guest_bloat() if ok_adb else None
        guest_res = self.adb.get_guest_resolution() if ok_adb else None
        abi_val, ver_val = self.adb.detect_game_abi() if ok_adb else (None, None)

        def _update():
            if self._closed:
                return
            if inst:
                self.lbl_info_inst.configure(text=f"{inst.name} (ADB {inst.adb_port})")

            if hd:
                self.online_pill.set_status(True, "Online")
                self.st_dot.delete("all")
                self.st_dot.create_oval(1, 1, 9, 9, fill=SUCCESS_GLOW, outline="")
                self.lbl_sys_title.configure(text="System Optimal" if ok_adb else "MSI Running")
                self.lbl_sys_desc.configure(
                    text=f"HD-Player PID {hd.pid} ({hd.ram_mb:.0f} MB, {hd.priority_label}, 0x{hd.affinity_mask:04X})."
                )
                self.lbl_info_inst_sub.configure(text=f"PID {hd.pid} | Affinity 0x{hd.affinity_mask:04X}")
                self.core_map.set_mask(hd.affinity_mask)
            else:
                self.online_pill.set_status(False, "Standby")
                self.st_dot.delete("all")
                self.st_dot.create_oval(1, 1, 9, 9, fill=TEXT_DIM, outline="")
                self.lbl_sys_title.configure(text="System Standby")
                self.lbl_sys_desc.configure(text="Buka MSI App Player atau klik Smart Launch untuk optimasi otomatis.")
                self.lbl_info_inst_sub.configure(text="MSI App Player belum berjalan")

            cap_show = live_cap if live_cap is not None else (inst.max_fps if inst else None)
            if cap_show is not None:
                self.lbl_m_cap.configure(text=str(cap_show))

            if vm_stat:
                sp_off = vm_stat.spec_ctrl_xml is False
                self.lbl_info_vm.configure(text=f"SpecCtrl {'OFF (Fast)' if sp_off else 'Default'} | vCPU {vm_stat.cpus}")
                self.lbl_vm_summary.configure(
                    text=f"VM {vm_stat.instance} | SpecCtrl={'OFF' if sp_off else 'ON'} | Paravirt={vm_stat.paravirt_provider} | vCPU={vm_stat.cpus}"
                )

            if ok_adb:
                r_txt = f"ADB {self.adb.serial} | Root: OK ({root_bin})" if root_ok else f"ADB {self.adb.serial} | Root: OFF (debloat via shell)"
                self.lbl_and_root.configure(text=r_txt, fg=SUCCESS if root_ok else WARNING)
            else:
                self.lbl_and_root.configure(text="ADB: belum tersambung (cek Settings > Advanced > ADB)", fg=DANGER_TEXT)

            if bloat:
                self.lbl_and_bloat.configure(
                    text=f"Bloatware berjalan: {bloat.bloat_count} proses ({bloat.bloat_ram_mb:.0f} MB RAM)"
                )

            fb_w, fb_h, fb_dpi = self.cfg.get_instance_resolution(inst.name) if inst else (1920, 1080, 240)
            if guest_res and "(override)" in guest_res:
                self.lbl_and_res.configure(text=f"FB {fb_w}x{fb_h} | WARN wm override: {guest_res}", fg=WARNING)
            else:
                self.lbl_and_res.configure(text=f"Framebuffer: {fb_w}x{fb_h} ({fb_dpi} DPI)", fg=CYAN_400)

            if abi_val:
                abi_txt = f"Free Fire {ver_val or ''} | ABI: {abi_val}"
                self.lbl_dash_abi.configure(text=abi_txt, fg=SUCCESS if "x86" in abi_val else WARNING)
                self.lbl_and_abi.configure(text=abi_txt, fg=SUCCESS if "x86" in abi_val else WARNING)
            else:
                self.lbl_dash_abi.configure(text="Game ABI: buka MSI + ADB untuk deteksi", fg=TEXT_MUTED)
                self.lbl_and_abi.configure(text="Game ABI: belum terdeteksi (pastikan ADB aktif)", fg=TEXT_MUTED)

        self._safe_after(0, _update)

    # =========================================================================
    # ENGINE & HARDWARE ACTIONS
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
            self.dash_chart.configure_scale(240.0, CYAN_400, SECONDARY_ACCENT, " fps")
        else:
            self.dash_chart.configure_scale(100.0, CYAN_400, SECONDARY_ACCENT, "%")

    def _reset_charts(self) -> None:
        self.fps_chart.clear()
        self.dash_chart.clear()
        self._last_fps = None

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

        def _guard_tick():
            pin_emulator_processes(self._selected_affinity_mask(), self._selected_priority(), include_service=False)
            if self.var_disable_ecoqos.get():
                disable_process_power_throttling(("HD-Player.exe", "BstkSVC.exe"), True)

        self._run_bg(_guard_tick)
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
                if self.var_disable_ecoqos.get():
                    for name, _pid, ok_e, det in disable_process_power_throttling(("HD-Player.exe", "BstkSVC.exe"), True):
                        self._log(f"{name}: {det}", "ok" if ok_e else "warn")
                if self.var_thread_spread.get():
                    ok_sp, m_sp = spread_emulator_vcpu_threads(self.topo)
                    self._log(m_sp, "ok" if ok_sp else "warn")
            else:
                self._log("HD-Player.exe belum berjalan (pin akan aktif saat MSI dibuka).", "warn")

            ok_adb, _ = self.adb.connect()
            if ok_adb:
                ok_fps, m_fps = self.adb.set_live_max_fps(fps)
                self._log(f"Live bst.max_fps -> {fps}: {m_fps}", "ok" if ok_fps else "warn")
                if self.var_and_fixed_perf.get():
                    ok_fp, m_fp = self.adb.apply_android_performance_boost()
                    self._log(m_fp, "ok" if ok_fp else "warn")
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
            self._log(f"Memulai Smart Launch untuk {inst} (target {fps} FPS)...", "info")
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
                if self.var_disable_ecoqos.get():
                    for name, _pid, ok_e, det in disable_process_power_throttling(("HD-Player.exe", "BstkSVC.exe"), True):
                        self._log(f"{name}: {det}", "ok" if ok_e else "warn")
                if self.var_thread_spread.get():
                    ok_sp, m_sp = spread_emulator_vcpu_threads(self.topo)
                    self._log(m_sp, "ok" if ok_sp else "warn")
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

    def _action_enable_root(self) -> None:
        inst = self.active_instance.name if self.active_instance else "Pie64"
        if not messagebox.askyesno(
            "Aktifkan Root Access",
            f"Tutup MSI App Player, aktifkan bst.feature.rooting & enable_root_access untuk {inst} di bluestacks.conf (auto-backup), lalu jalankan ulang MSI?",
        ):
            return

        def _work():
            self._log(f"Mengaktifkan Root Access bawaan untuk {inst}...", "info")
            self.vm.stop_emulator_cleanly()
            time.sleep(1.5)
            self.cfg.apply_updates(
                {
                    "bst.feature.rooting": "1",
                    f"bst.instance.{inst}.enable_root_access": "1",
                    f"bst.instance.{inst}.enable_adb_access": "1",
                },
                backup_tag="enable_root",
            )
            self._log(f"Root + ADB diaktifkan di bluestacks.conf untuk {inst}.", "ok")
            ok_l, msg_l = self.vm.launch_emulator(inst)
            self._log(f"Launch MSI: {msg_l}", "ok" if ok_l else "err")
            self._refresh_status()

        self._run_bg(_work)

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

    def _action_fix_wm_override(self) -> None:
        def _work():
            ok, msg = self.adb.reset_wm_overrides()
            self._log(msg, "ok" if ok else "warn")
            self._refresh_status()

        self._run_bg(_work)

    def _action_apply_resolution(self) -> None:
        preset = self.var_guest_res.get()
        inst = self.active_instance.name if self.active_instance else "Pie64"

        def _work():
            updates, label = self.cfg.build_resolution_update_map(inst, preset)
            if not updates:
                self._log(label, "err")
                return
            self._log(f"Mengubah framebuffer {inst} ke {label} (reset wm + restart MSI)...", "info")
            if self.adb.connect()[0]:
                self.adb.reset_wm_overrides()
            self.vm.stop_emulator_cleanly()
            time.sleep(1.5)
            self.cfg.apply_updates(updates, backup_tag="resolution")
            self._log(f"Framebuffer bluestacks.conf disimpan: {label}.", "ok")
            ok_l, msg_l = self.vm.launch_emulator(inst)
            self._log(f"Launch MSI: {msg_l}", "ok" if ok_l else "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_compile_art(self) -> None:
        def _work():
            self._log("Menjalankan ART speed-profile compile (tunggu ~10-25 detik)...", "info")
            ok, msg = self.adb.compile_game_art_speed_profile()
            self._log(msg, "ok" if ok else "warn")

        self._run_bg(_work)

    def _action_apply_android(self) -> None:
        def _work():
            ok_adb, msg_adb = self.adb.connect()
            if not ok_adb:
                self._log(f"ADB gagal tersambung: {msg_adb}", "err")
                return
            if self.var_and_fixed_perf.get():
                ok, m = self.adb.apply_android_performance_boost()
                self._log(m, "ok" if ok else "warn")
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
            "Kembalikan semua konfigurasi bluestacks.conf, VM .bstk, paket Android, resolusi wm size, EcoQoS, GPU preference, dan CPU affinity ke kondisi bawaan pabrik?",
        ):
            return
        inst = self.active_instance.name if self.active_instance else "Pie64"

        def _work():
            self._log("Memulai Restore All ke pengaturan bawaan...", "warn")
            disable_process_power_throttling(("HD-Player.exe", "BstkSVC.exe"), False)
            if self.adb.connect()[0]:
                ok_a, m_a = self.adb.restore_android_packages()
                self._log(m_a, "ok" if ok_a else "warn")
                self.adb.restore_android_performance_boost()
                self.adb.set_guest_resolution("stock")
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
            self.btn_dash_mon.set_state(text="STOP TESTING", variant="danger", icon="stop")
            self._log("Live SurfaceFlinger FPS Monitor dimulai.", "info")
            self._schedule_monitor()
        else:
            self._monitor_running = False
            self._last_fps = None
            self.btn_mon_toggle.set_state(text="Start Live Monitor", variant="cyan", icon="play")
            self.btn_dash_mon.set_state(text="LIVE FPS PROBE", variant="cyan", icon="activity")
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
            if sample:
                self._last_fps = sample.avg_fps
                cap_scale = float(max(240, live_cap or 240))
                self.speed_gauge.set_reading(sample.avg_fps, min(cap_scale, 360.0), f"REAL FPS (1% LOW {sample.low_1pct_fps:.0f})")
                self.card_fps.update_metric(f"{sample.avg_fps:.1f}", sample.avg_fps, cap_scale, "FPS")
                self.card_lat.update_metric(f"{sample.frame_time_ms:.1f}", max(0.0, 25.0 - sample.frame_time_ms), 25.0, "ms")
                self.lbl_m_fps.configure(text=f"{sample.avg_fps:.0f}")
                self.lbl_m_low.configure(text=f"{sample.low_1pct_fps:.0f}")
                self.lbl_m_ms.configure(text=f"{sample.frame_time_ms:.1f}")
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
    register_bundled_fonts()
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
