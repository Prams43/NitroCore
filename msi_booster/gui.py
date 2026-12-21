"""ShotBoost: Obsidian Performance Console for MSI App Player (v2.0).

Original multi-page dark console UI built with Tkinter + 4x supersampled Pillow graphics:
- Zero DLL injection, zero fake FPS spoofing, zero game memory/APK modification.
- Clean 5-page sidebar layout with smooth mousewheel scrolling in windowed mode.
"""

from __future__ import annotations

import ctypes
import datetime
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Dict, List, Optional

from . import __version__
from .adb_engine import AdbEngine, FpsSample, GuestBloatSummary
from .config_engine import BlueStacksConfig, InstanceInfo, find_install_dir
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
from .telemetry import CpuLoadSampler, ThermalClockSample, get_ram_usage, query_cpu_clock_and_temp
from .ui_widgets import (
    C_ACCENT,
    C_ACCENT_DIM,
    C_AMBER,
    C_BG,
    C_BORDER,
    C_BORDER_HI,
    C_CARD,
    C_CARD_ALT,
    C_CRIMSON,
    C_EMERALD,
    C_EMERALD_DIM,
    C_SIDEBAR,
    C_TEXT,
    C_TEXT_MUTED,
    C_TEXT_SUB,
    AmbientFieldAnimator,
    AreaPulseChart,
    CoreMapWidget,
    RingGaugeCard,
    ToggleSwitch,
    apply_dark_dwm_chrome,
    make_brand_logo,
)
from .vm_engine import (
    NvidiaGpuStatus,
    VmEngine,
    VmHypervisorStatus,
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


class ShotBoostApp:
    """Main ShotBoost Obsidian Performance Console."""

    PAGES = [
        ("overview", "CONTROL", "Overview", "◈"),
        ("fps", "CONTROL", "FPS & Engine", "⚡"),
        ("hardware", "HARDWARE", "CPU & VM Core", "⬡"),
        ("android", "HARDWARE", "Android Guest", "▣"),
        ("monitor", "DIAGNOSTICS", "Live FPS & Log", "∿"),
    ]

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"ShotBoost v{__version__}")
        self.root.configure(bg=C_BG)
        self.root.geometry("1120x700")
        self.root.minsize(860, 520)

        # Core engines
        self.cfg = BlueStacksConfig()
        self.vm = VmEngine()
        self.instances: List[InstanceInfo] = self.cfg.list_instances() if self.cfg.conf_path else []
        self.selected_instance: Optional[InstanceInfo] = self.instances[0] if self.instances else None
        self.adb = AdbEngine(self.selected_instance.adb_port if self.selected_instance else 5555)
        self.topology: Optional[CpuTopology] = None
        self.timer_guard = TimerResolutionGuard()
        self.cpu_sampler = CpuLoadSampler()

        # Runtime state
        self._active_page = "overview"
        self._pulse_mode = "system"  # 'system' or 'fps'
        self._monitor_running = False
        self._guard_running = False
        self._guard_after_id: Optional[str] = None
        self._monitor_after_id: Optional[str] = None
        self._pulse_after_id: Optional[str] = None
        self._thermal_after_id: Optional[str] = None
        self._last_thermal = ThermalClockSample(None, None)
        self._boost_applied_session = False

        # Image references & ambient background animators
        self._logo_img = make_brand_logo(34)
        self._ambient_animators: List[AmbientFieldAnimator] = []
        self._hero_anim: Optional[AmbientFieldAnimator] = None

        # Tk Variables
        self.var_instance = tk.StringVar(value=self._format_inst(self.selected_instance))
        self.var_target_fps = tk.StringVar(value="300")
        self.var_auto_guard = tk.BooleanVar(value=False)

        self.var_cpu_mode = tk.StringVar(value="p_all")
        self.var_priority = tk.StringVar(value="High")
        self.var_timer_1ms = tk.BooleanVar(value=False)

        self.var_disable_imgd = tk.BooleanVar(value=True)
        self.var_disable_mem_dedup = tk.BooleanVar(value=True)
        self.var_disable_bloat = tk.BooleanVar(value=True)
        self.var_quiet_logs = tk.BooleanVar(value=True)
        self.var_disable_gamepad = tk.BooleanVar(value=True)

        self.var_vcpu = tk.StringVar(value="6")
        self.var_ram = tk.StringVar(value="8192")
        self.var_renderer = tk.StringVar(value="vlcn")
        self.var_astc = tk.StringVar(value="disabled")

        self.var_android_anim_off = tk.BooleanVar(value=True)
        self.var_sf_low_latency = tk.BooleanVar(value=True)
        self.var_guest_kernel_tune = tk.BooleanVar(value=True)

        self.var_vm_spec_ctrl_off = tk.BooleanVar(value=True)
        self.var_vm_paravirt_kvm = tk.BooleanVar(value=False)
        self.var_vm_vpid_hpet = tk.BooleanVar(value=False)
        self.var_force_rtx_pref = tk.BooleanVar(value=True)

        # Navigation & page containers
        self._nav_items: Dict[str, tuple] = {}
        self._page_frames: Dict[str, tk.Frame] = {}
        self._pipeline_rows: Dict[str, tuple] = {}

        self._setup_styles()
        self._build_shell()
        self._build_overview_page()
        self._build_fps_page()
        self._build_hardware_page()
        self._build_android_page()
        self._build_monitor_page()

        self._sync_ui_from_instance()
        self._select_page("overview")
        apply_dark_dwm_chrome(self.root)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Start async hardware scan + lightweight 1 Hz system pulse
        self._run_bg(self._initial_scan)
        self._schedule_system_pulse()
        self._schedule_thermal_poll()

    # =========================================================================
    # STYLING & UI PRIMITIVES
    # =========================================================================
    def _setup_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Obsidian.TCombobox",
            fieldbackground=C_CARD_ALT,
            background=C_CARD_ALT,
            foreground=C_TEXT,
            arrowcolor=C_TEXT_SUB,
            bordercolor=C_BORDER,
            lightcolor=C_BORDER,
            darkcolor=C_BORDER,
            padding=5,
        )
        style.map(
            "Obsidian.TCombobox",
            fieldbackground=[("readonly", C_CARD_ALT)],
            selectbackground=[("readonly", C_CARD_ALT)],
            selectforeground=[("readonly", C_TEXT)],
        )
        style.configure(
            "Obsidian.Vertical.TScrollbar",
            background="#1D2636",
            troughcolor=C_BG,
            bordercolor=C_BG,
            arrowcolor=C_TEXT_MUTED,
            darkcolor="#1D2636",
            lightcolor="#1D2636",
            relief="flat",
        )
        style.map(
            "Obsidian.Vertical.TScrollbar",
            background=[("active", "#2E3B52"), ("pressed", C_ACCENT)],
        )

    @staticmethod
    def _format_inst(inst: Optional[InstanceInfo]) -> str:
        if not inst:
            return "Pie64"
        return f"{inst.name} · ADB:{inst.adb_port}"

    def _get_inst_by_label(self, label: str) -> Optional[InstanceInfo]:
        for inst in self.instances:
            if self._format_inst(inst) == label or inst.name == label:
                return inst
        return self.instances[0] if self.instances else None

    def _card(self, parent: tk.Widget, pad: int = 16) -> tk.Frame:
        outer = tk.Frame(parent, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        inner = tk.Frame(outer, bg=C_CARD)
        inner.pack(fill="both", expand=True, padx=pad, pady=pad)
        outer._inner = inner  # type: ignore[attr-defined]
        return outer

    def _btn(
        self,
        parent: tk.Widget,
        text: str,
        command,
        variant: str = "secondary",
        padx: int = 16,
        pady: int = 8,
        font=("Segoe UI Semibold", 9),
    ) -> tk.Button:
        palettes = {
            "primary": (C_TEXT, "#DCE4EE", "#080A0F", C_TEXT),
            "accent": (C_ACCENT, "#67D1FC", "#061018", C_ACCENT),
            "secondary": (C_CARD_ALT, "#1D2536", C_TEXT, C_BORDER_HI),
            "danger": ("#2A1219", "#3E1924", "#FDA4AF", "#582233"),
            "emerald": (C_EMERALD_DIM, "#123A2C", C_EMERALD, "#1B523F"),
        }
        bg, hov, fg, brd = palettes.get(variant, palettes["secondary"])
        b = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hov,
            activeforeground=fg,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=brd,
            cursor="hand2",
            font=font,
            padx=padx,
            pady=pady,
        )
        b.bind("<Enter>", lambda _e: b.configure(bg=hov))
        b.bind("<Leave>", lambda _e: b.configure(bg=bg))
        return b

    def _toggle_row(
        self,
        parent: tk.Widget,
        title: str,
        subtitle: str,
        var: tk.BooleanVar,
        command=None,
        divider: bool = True,
    ) -> None:
        row = tk.Frame(parent, bg=C_CARD)
        row.pack(fill="x", pady=5)
        left = tk.Frame(row, bg=C_CARD)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text=title, bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 9), anchor="w").pack(fill="x")
        tk.Label(left, text=subtitle, bg=C_CARD, fg=C_TEXT_MUTED, font=("Segoe UI", 8), anchor="w").pack(fill="x")
        sw = ToggleSwitch(row, variable=var, command=command, bg=C_CARD)
        sw.pack(side="right")
        if divider:
            tk.Frame(parent, bg="#151B26", height=1).pack(fill="x", pady=(3, 0))

    # =========================================================================
    # SHELL: SIDEBAR + TOP BREADCRUMB + PAGE HOST
    # =========================================================================
    def _build_shell(self) -> None:
        shell = tk.Frame(self.root, bg=C_BG)
        shell.pack(fill="both", expand=True)

        # ---- LEFT NAVIGATION RAIL ----
        sidebar = tk.Frame(shell, bg=C_SIDEBAR, width=224)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Frame(shell, bg=C_BORDER, width=1).pack(side="left", fill="y")

        # Deepest background ornament strictly in empty lower-middle sidebar space (zero overlap with nav buttons)
        sb_bg = tk.Canvas(sidebar, bg=C_SIDEBAR, bd=0, highlightthickness=0)
        sb_bg.place(x=0, y=0, relwidth=1, relheight=1)
        sb_anim = AmbientFieldAnimator(
            sb_bg,
            bg_hex=C_SIDEBAR,
            node_count=12,
            max_link_dist=90,
            speed=0.25,
            cursor_radius=110,
            bounds_frac=(0.06, 0.56, 0.94, 0.82),
        )
        sb_anim.start()
        self._ambient_animators.append(sb_anim)

        # Brand Header
        brand = tk.Frame(sidebar, bg=C_SIDEBAR)
        brand.pack(fill="x", padx=18, pady=(20, 22))
        tk.Label(brand, image=self._logo_img, bg=C_SIDEBAR, bd=0).pack(side="left", padx=(0, 10))
        b_txt = tk.Frame(brand, bg=C_SIDEBAR)
        b_txt.pack(side="left")
        t_row = tk.Frame(b_txt, bg=C_SIDEBAR)
        t_row.pack(anchor="w")
        tk.Label(t_row, text="Shot", bg=C_SIDEBAR, fg=C_TEXT, font=("Segoe UI Semibold", 13)).pack(side="left")
        tk.Label(t_row, text="Boost", bg=C_SIDEBAR, fg=C_ACCENT, font=("Segoe UI Semibold", 13)).pack(side="left")
        tk.Label(b_txt, text="MSI ENGINE CONSOLE", bg=C_SIDEBAR, fg=C_TEXT_MUTED, font=("Segoe UI", 7)).pack(anchor="w")

        # Navigation Groups
        last_cat = None
        for page_id, cat, label, icon in self.PAGES:
            if cat != last_cat:
                tk.Label(
                    sidebar,
                    text=cat,
                    bg=C_SIDEBAR,
                    fg=C_TEXT_MUTED,
                    font=("Segoe UI Semibold", 7),
                    anchor="w",
                ).pack(fill="x", padx=20, pady=(14 if last_cat else 4, 6))
                last_cat = cat

            item = tk.Frame(sidebar, bg=C_SIDEBAR, cursor="hand2")
            item.pack(fill="x", padx=12, pady=2)
            bar = tk.Frame(item, bg=C_SIDEBAR, width=3, height=28)
            bar.pack(side="left", fill="y")
            lbl_ic = tk.Label(item, text=icon, bg=C_SIDEBAR, fg=C_TEXT_MUTED, font=("Segoe UI", 10), width=3)
            lbl_ic.pack(side="left", pady=6)
            lbl_tx = tk.Label(item, text=label, bg=C_SIDEBAR, fg=C_TEXT_SUB, font=("Segoe UI", 9), anchor="w")
            lbl_tx.pack(side="left", fill="x", expand=True, pady=6)

            for w in (item, bar, lbl_ic, lbl_tx):
                w.bind("<Button-1>", lambda _e, pid=page_id: self._select_page(pid))
            self._nav_items[page_id] = (item, bar, lbl_ic, lbl_tx)

        # Bottom Anti-Cheat Safety Card (Sidebar Footer)
        safe_box = tk.Frame(sidebar, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        safe_box.pack(side="bottom", fill="x", padx=14, pady=(0, 14))
        sb_in = tk.Frame(safe_box, bg=C_CARD)
        sb_in.pack(fill="x", padx=12, pady=10)
        s_top = tk.Frame(sb_in, bg=C_CARD)
        s_top.pack(fill="x")
        tk.Label(s_top, text="●", bg=C_CARD, fg=C_EMERALD, font=("Segoe UI", 8)).pack(side="left", padx=(0, 5))
        tk.Label(s_top, text="ANTI-CHEAT SAFE", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 8)).pack(side="left")
        tk.Label(
            sb_in,
            text="0 DLL Injection · 0 Fake FPS\nFree Fire & GMS Untouched",
            bg=C_CARD,
            fg=C_TEXT_MUTED,
            font=("Segoe UI", 8),
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        tk.Label(
            sidebar,
            text=f"v{__version__} · Real Engine Telemetry",
            bg=C_SIDEBAR,
            fg="#384356",
            font=("Consolas", 8),
            anchor="w",
        ).pack(side="bottom", fill="x", padx=18, pady=(0, 8))

        # ---- RIGHT CONTENT AREA ----
        right = tk.Frame(shell, bg=C_BG)
        right.pack(side="left", fill="both", expand=True)

        # Top Breadcrumb Bar
        topbar = tk.Frame(right, bg=C_BG, height=50)
        topbar.pack(fill="x", padx=22, pady=(10, 4))
        topbar.pack_propagate(False)

        # Top bar ornament strictly in open center-top strip (zero overlap with breadcrumb or dropdown)
        tb_bg = tk.Canvas(topbar, bg=C_BG, bd=0, highlightthickness=0)
        tb_bg.place(x=0, y=0, relwidth=1, relheight=1)
        tb_anim = AmbientFieldAnimator(
            tb_bg,
            bg_hex=C_BG,
            node_count=10,
            max_link_dist=95,
            speed=0.28,
            cursor_radius=105,
            bounds_frac=(0.24, 0.08, 0.54, 0.92),
        )
        tb_anim.start()
        self._ambient_animators.append(tb_anim)

        bc = tk.Frame(topbar, bg=C_BG)
        bc.pack(side="left", pady=12)
        self.lbl_bc_cat = tk.Label(bc, text="CONTROL", bg=C_BG, fg=C_TEXT_MUTED, font=("Segoe UI Semibold", 8))
        self.lbl_bc_cat.pack(side="left")
        tk.Label(bc, text="  /  ", bg=C_BG, fg="#2A3447", font=("Segoe UI", 9)).pack(side="left")
        self.lbl_bc_page = tk.Label(bc, text="Overview", bg=C_BG, fg=C_TEXT, font=("Segoe UI Semibold", 9))
        self.lbl_bc_page.pack(side="left")

        tb_r = tk.Frame(topbar, bg=C_BG)
        tb_r.pack(side="right", pady=8)

        self.lbl_top_pill = tk.Label(
            tb_r,
            text="● Scanning...",
            bg=C_CARD,
            fg=C_TEXT_SUB,
            font=("Consolas", 8),
            padx=10,
            pady=4,
            highlightbackground=C_BORDER,
            highlightthickness=1,
        )
        self.lbl_top_pill.pack(side="left", padx=(0, 8))

        inst_vals = [self._format_inst(i) for i in self.instances] or ["Pie64 · ADB:5555"]
        self.combo_inst = ttk.Combobox(
            tb_r,
            textvariable=self.var_instance,
            values=inst_vals,
            state="readonly",
            width=18,
            style="Obsidian.TCombobox",
        )
        self.combo_inst.pack(side="left", padx=(0, 6))
        self.combo_inst.bind("<<ComboboxSelected>>", self._on_instance_changed)

        self._btn(
            tb_r,
            "↻",
            lambda: self._run_bg(self._refresh_status),
            variant="secondary",
            padx=9,
            pady=3,
            font=("Segoe UI", 10),
        ).pack(side="left")

        # Scrollable Page Host (works smoothly in small windowed mode)
        scroll_wrap = tk.Frame(right, bg=C_BG)
        scroll_wrap.pack(fill="both", expand=True, padx=(22, 8), pady=(4, 14))

        self.page_canvas = tk.Canvas(scroll_wrap, bg=C_BG, bd=0, highlightthickness=0)
        self.page_scrollbar = ttk.Scrollbar(
            scroll_wrap,
            orient="vertical",
            command=self.page_canvas.yview,
            style="Obsidian.Vertical.TScrollbar",
        )
        self.page_canvas.configure(yscrollcommand=self.page_scrollbar.set)
        self.page_canvas.pack(side="left", fill="both", expand=True)
        self.page_scrollbar.pack(side="right", fill="y", padx=(6, 4))

        self.page_host = tk.Frame(self.page_canvas, bg=C_BG)
        self._page_window_id = self.page_canvas.create_window((0, 0), window=self.page_host, anchor="nw")

        def _sync_scrollregion(_e=None):
            self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))

        def _sync_width(e):
            self.page_canvas.itemconfigure(self._page_window_id, width=e.width)

        self.page_host.bind("<Configure>", _sync_scrollregion)
        self.page_canvas.bind("<Configure>", _sync_width)

        def _on_wheel(e):
            # Allow Text widget (Activity Log) to scroll itself when hovered
            w = e.widget
            if isinstance(w, tk.Text):
                return
            bbox = self.page_canvas.bbox("all")
            if not bbox:
                return
            content_h = bbox[3] - bbox[1]
            view_h = self.page_canvas.winfo_height()
            if content_h > view_h:
                self.page_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        self.root.bind_all("<MouseWheel>", _on_wheel)

    def _select_page(self, page_id: str) -> None:
        self._active_page = page_id
        for pid, cat, label, _ic in self.PAGES:
            item, bar, lbl_ic, lbl_tx = self._nav_items[pid]
            active = pid == page_id
            bg = "#131926" if active else C_SIDEBAR
            item.configure(bg=bg)
            bar.configure(bg=C_ACCENT if active else C_SIDEBAR)
            lbl_ic.configure(bg=bg, fg=C_ACCENT if active else C_TEXT_MUTED)
            lbl_tx.configure(bg=bg, fg=C_TEXT if active else C_TEXT_SUB, font=("Segoe UI Semibold" if active else "Segoe UI", 9))
            if active:
                self.lbl_bc_cat.configure(text=cat)
                self.lbl_bc_page.configure(text=label)
        for pid, frame in self._page_frames.items():
            if pid == page_id:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self.page_canvas.yview_moveto(0.0)
        self.root.after_idle(lambda: self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all")))
        if self._hero_anim:
            if page_id == "overview":
                self._hero_anim.start()
            else:
                self._hero_anim.stop()

    # =========================================================================
    # PAGE 1: OVERVIEW (HERO + RING GAUGE + PULSE CHART + PIPELINE + 3 KPIs)
    # =========================================================================
    def _build_overview_page(self) -> None:
        page = tk.Frame(self.page_host, bg=C_BG)
        self._page_frames["overview"] = page

        # ---- ROW 1: HERO (68%) + SYSTEM LOAD RING (32%) ----
        r1 = tk.Frame(page, bg=C_BG)
        r1.pack(fill="x", pady=(0, 12))
        r1.columnconfigure(0, weight=68)
        r1.columnconfigure(1, weight=32)

        # Hero Card with seamless ambient background right behind the typography
        hero_wrap = tk.Frame(r1, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1, height=224)
        hero_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        hero_wrap.pack_propagate(False)

        self.hero_canvas = tk.Canvas(hero_wrap, bg=C_CARD, bd=0, highlightthickness=0)
        self.hero_canvas.pack(fill="both", expand=True)
        # Keep interactive constellation ornament cleanly on the right/bottom-right zone away from buttons!
        self._hero_anim = AmbientFieldAnimator(
            self.hero_canvas,
            bg_hex=C_CARD,
            node_count=18,
            max_link_dist=115,
            speed=0.30,
            cursor_radius=140,
            bounds_frac=(0.56, 0.06, 0.98, 0.94),
        )
        self._ambient_animators.append(self._hero_anim)

        # Render Hero typography directly onto Canvas so particles glide seamlessly behind text
        self.hero_canvas.create_text(24, 24, text="PIPELINE  /  01", anchor="nw", fill=C_ACCENT, font=("Consolas", 8, "bold"))
        self._hero_title_id = self.hero_canvas.create_text(
            24, 46, text="Engine stand-by.", anchor="nw", fill=C_TEXT, font=("Segoe UI Semibold", 22)
        )
        self._hero_sub_id = self.hero_canvas.create_text(
            24, 92, text="● Scanning MSI App Player · Pie64", anchor="nw", fill=C_TEXT_SUB, font=("Segoe UI", 9)
        )
        self._hero_note_id = self.hero_canvas.create_text(
            24, 114, text="Real engine tuning: zero DLL injection, zero fake FPS multiplier.", anchor="nw", fill=C_TEXT_MUTED, font=("Segoe UI", 8)
        )

        h_btns = tk.Frame(self.hero_canvas, bg=C_CARD)
        self._btn(h_btns, "⚡ Boost Engine", self._action_full_boost, variant="primary", padx=18, pady=8).pack(side="left")
        self._btn(
            h_btns, "Smart Launch", self._action_smart_launch, variant="secondary", padx=14, pady=8
        ).pack(side="left", padx=(8, 0))
        self._btn(
            h_btns, "Restore All", self._action_restore_all, variant="secondary", padx=14, pady=8
        ).pack(side="left", padx=(8, 0))
        self.hero_canvas.create_window(24, 152, window=h_btns, anchor="nw")

        # System Load & Thermal Ring Gauge Card
        ring_card = self._card(r1, pad=14)
        ring_card.grid(row=0, column=1, sticky="nsew")
        rc = ring_card._inner  # type: ignore[attr-defined]

        rc_top = tk.Frame(rc, bg=C_CARD)
        rc_top.pack(fill="x")
        tk.Label(rc_top, text="SYSTEM & THERMAL", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8)).pack(side="left")
        self.lbl_ring_rate = tk.Label(rc_top, text="1.0 s", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8))
        self.lbl_ring_rate.pack(side="right")

        self.ring_gauge = RingGaugeCard(rc, size=144, bg=C_CARD)
        self.ring_gauge.pack(pady=(2, 0))

        rc_bot = tk.Frame(rc, bg=C_CARD)
        rc_bot.pack(fill="x", side="bottom")
        tk.Label(rc_bot, text="Memory", bg=C_CARD, fg=C_TEXT_MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.lbl_ram_foot = tk.Label(rc_bot, text="-- / -- GB", bg=C_CARD, fg=C_TEXT_SUB, font=("Consolas", 8))
        self.lbl_ram_foot.pack(side="right")

        # ---- ROW 2: LIVE PULSE CHART (62%) + PIPELINE LEDGER (38%) ----
        r2 = tk.Frame(page, bg=C_BG)
        r2.pack(fill="both", expand=True, pady=(0, 12))
        r2.columnconfigure(0, weight=62)
        r2.columnconfigure(1, weight=38)
        r2.rowconfigure(0, weight=1)

        # Pulse Chart Card
        pulse_card = self._card(r2, pad=16)
        pulse_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        pc = pulse_card._inner  # type: ignore[attr-defined]

        pc_hdr = tk.Frame(pc, bg=C_CARD)
        pc_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(pc_hdr, text="Telemetry Pulse", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 10)).pack(side="left")
        self.lbl_pulse_legend = tk.Label(
            pc_hdr, text="   ● CPU %   ● RAM %", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8)
        )
        self.lbl_pulse_legend.pack(side="left")

        self.lbl_live_tag = tk.Label(pc_hdr, text="● LIVE", bg=C_CARD, fg=C_EMERALD, font=("Consolas", 8, "bold"))
        self.lbl_live_tag.pack(side="right")

        self.btn_mode_fps = self._btn(
            pc_hdr, "Real FPS", lambda: self._set_pulse_mode("fps"), variant="secondary", padx=8, pady=2, font=("Segoe UI", 8)
        )
        self.btn_mode_fps.pack(side="right", padx=(0, 10))
        self.btn_mode_sys = self._btn(
            pc_hdr, "CPU / RAM", lambda: self._set_pulse_mode("system"), variant="accent", padx=8, pady=2, font=("Segoe UI", 8)
        )
        self.btn_mode_sys.pack(side="right", padx=(0, 4))

        self.overview_chart = AreaPulseChart(pc, height=220, bg=C_CARD)
        self.overview_chart.pack(fill="both", expand=True)

        # Pipeline Ledger Card (6 Nodes)
        pipe_card = self._card(r2, pad=16)
        pipe_card.grid(row=0, column=1, sticky="nsew")
        pl = pipe_card._inner  # type: ignore[attr-defined]

        pl_hdr = tk.Frame(pl, bg=C_CARD)
        pl_hdr.pack(fill="x", pady=(0, 10))
        tk.Label(pl_hdr, text="Pipeline", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 10)).pack(side="left")
        tk.Label(pl_hdr, text="6 NODES", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8)).pack(side="right")

        nodes = [
            ("target", "Emulator Target", "HD-Player.exe · ADB Root"),
            ("fps_cap", "SurfaceFlinger Cap", "bst.max_fps · real pacing"),
            ("affinity", "Hybrid P-Core Pin", "SetProcessAffinityMask"),
            ("vm", "VM Hypervisor", "BstkVMMgr · SpecCtrl / KVM"),
            ("guest", "Android Guest", "AppOps + 17 Bloat Stripped"),
            ("gpu", "RTX GPU & Thermal", "nvidia-smi · ACPI TZ"),
        ]
        for idx, (nid, title, mech) in enumerate(nodes):
            row = tk.Frame(pl, bg=C_CARD)
            row.pack(fill="x", pady=5)
            dot = tk.Label(row, text="●", bg=C_CARD, fg=C_TEXT_MUTED, font=("Segoe UI", 7))
            dot.pack(side="left", padx=(0, 8), anchor="n", pady=3)
            txt = tk.Frame(row, bg=C_CARD)
            txt.pack(side="left", fill="x", expand=True)
            tk.Label(txt, text=title, bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 9), anchor="w").pack(fill="x")
            tk.Label(txt, text=mech, bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 7), anchor="w").pack(fill="x")
            val = tk.Label(row, text="--", bg=C_CARD, fg=C_TEXT_SUB, font=("Consolas", 8), anchor="e")
            val.pack(side="right", padx=(6, 0))
            self._pipeline_rows[nid] = (dot, val)
            if idx < len(nodes) - 1:
                tk.Frame(pl, bg="#151B26", height=1).pack(fill="x", pady=(2, 0))

        # ---- ROW 3: 3 BOTTOM KPI TILES ----
        r3 = tk.Frame(page, bg=C_BG)
        r3.pack(fill="x")
        r3.columnconfigure((0, 1, 2), weight=1)

        def _kpi(col, cap, default_v, sub):
            c = self._card(r3, pad=14)
            c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 10, 0))
            inn = c._inner  # type: ignore[attr-defined]
            tk.Label(inn, text=cap, bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8), anchor="w").pack(fill="x")
            v = tk.Label(inn, text=default_v, bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 15), anchor="w")
            v.pack(fill="x", pady=(4, 2))
            s = tk.Label(inn, text=sub, bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8), anchor="w")
            s.pack(fill="x")
            return v, s

        self.kpi_fps_val, self.kpi_fps_sub = _kpi(0, "REAL FPS CAP", "-- FPS", "bst.max_fps · SurfaceFlinger")
        self.kpi_cpu_val, self.kpi_cpu_sub = _kpi(1, "P-CORE AFFINITY", "--", "SetProcessAffinityMask")
        self.kpi_bloat_val, self.kpi_bloat_sub = _kpi(2, "ANDROID BLOAT", "--", "AppOps + 17 disabled")

    # =========================================================================
    # PAGE 2: FPS & ENGINE CONFIG
    # =========================================================================
    def _build_fps_page(self) -> None:
        page = tk.Frame(self.page_host, bg=C_BG)
        self._page_frames["fps"] = page

        # Card 1: FPS Cap Unlocker
        c1 = self._card(page, pad=18)
        c1.pack(fill="x", pady=(0, 12))
        b1 = c1._inner  # type: ignore[attr-defined]

        hdr1 = tk.Frame(b1, bg=C_CARD)
        hdr1.pack(fill="x", pady=(0, 10))
        tk.Label(hdr1, text="Real SurfaceFlinger FPS Cap Unlocker (>240 FPS)", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11)).pack(side="left")
        self.lbl_fps_live = tk.Label(hdr1, text="Config: -- | Live bst.max_fps: --", bg=C_CARD, fg=C_ACCENT, font=("Consolas", 9))
        self.lbl_fps_live.pack(side="right")

        p_row = tk.Frame(b1, bg=C_CARD)
        p_row.pack(fill="x", pady=(0, 12))
        tk.Label(p_row, text="Target FPS:", bg=C_CARD, fg=C_TEXT_SUB, font=("Segoe UI", 9)).pack(side="left", padx=(0, 10))
        for val in ("144", "240", "300", "360", "480", "999"):
            self._btn(
                p_row, val, lambda v=val: self._set_fps_preset(v), variant="secondary", padx=12, pady=5, font=("Consolas", 9, "bold")
            ).pack(side="left", padx=3)

        tk.Entry(
            p_row,
            textvariable=self.var_target_fps,
            width=7,
            bg=C_BG,
            fg=C_ACCENT,
            insertbackground=C_TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=C_BORDER_HI,
            font=("Consolas", 10, "bold"),
            justify="center",
        ).pack(side="left", padx=(10, 12), ipady=4)

        self._btn(p_row, "Unlock FPS (Live + Config)", self._action_unlock_fps, variant="accent", padx=14, pady=6).pack(side="left")

        self._toggle_row(
            b1,
            "Auto-Guard (5s Watchdog)",
            "Otomatis jaga bst.max_fps & P-Core affinity jika ter-reset oleh MSI Settings",
            self.var_auto_guard,
            command=self._toggle_auto_guard,
            divider=False,
        )

        # Card 2: bluestacks.conf Engine Tuning
        c2 = self._card(page, pad=18)
        c2.pack(fill="both", expand=True)
        b2 = c2._inner  # type: ignore[attr-defined]

        tk.Label(b2, text="MSI App Player Engine Configuration (bluestacks.conf)", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 8))

        self._toggle_row(b2, "Matikan Image Detection (IMGD)", "Hapus overhead scan CRC tekstur per-frame (aman untuk keymap manual)", self.var_disable_imgd)
        self._toggle_row(b2, "Matikan VM RAM Deduplication (mem_dedup=0)", "Hilangkan micro-stutter scanning halaman RAM VM di background", self.var_disable_mem_dedup)
        self._toggle_row(b2, "Matikan Bloat Host (Ads, BlueStacksX, Discord, Telemetry)", "Nonaktifkan overlay iklan, store auto-boot, dan telemetry BlueStacks", self.var_disable_bloat)
        self._toggle_row(b2, "Kurangi Verbose Logging (Player.log → *:E)", "Pangkas disk I/O nonstop ke Player.log saat main", self.var_quiet_logs)
        self._toggle_row(b2, "Matikan Gamepad Polling", "Hemat polling controller khusus pemain Keyboard & Mouse", self.var_disable_gamepad, divider=False)

        sel_row = tk.Frame(b2, bg=C_CARD)
        sel_row.pack(fill="x", pady=(14, 14))

        def _drop(lbl, var, vals, w=9):
            f = tk.Frame(sel_row, bg=C_CARD)
            f.pack(side="left", padx=(0, 18))
            tk.Label(f, text=lbl, bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8)).pack(anchor="w")
            ttk.Combobox(f, textvariable=var, values=vals, state="readonly", width=w, style="Obsidian.TCombobox").pack(anchor="w", pady=(3, 0))

        _drop("vCPU CORES", self.var_vcpu, ["4", "6", "8"], 8)
        _drop("RAM (MB)", self.var_ram, ["4096", "6144", "8192"], 9)
        _drop("RENDERER", self.var_renderer, ["vlcn", "gl"], 8)
        _drop("ASTC DECODE (RTX=disabled)", self.var_astc, ["disabled", "hardware", "software"], 12)

        btn_row = tk.Frame(b2, bg=C_CARD)
        btn_row.pack(fill="x", side="bottom")
        self._btn(btn_row, "Simpan Config (Auto-Backup)", self._action_save_config, variant="primary", padx=16, pady=8).pack(side="left")
        self._btn(btn_row, "Restore Backup Asli", self._action_restore_config, variant="secondary", padx=14, pady=8).pack(side="left", padx=(8, 0))
        self._btn(btn_row, "Restart MSI App Player", self._action_restart_emulator, variant="danger", padx=14, pady=8).pack(side="right")

    # =========================================================================
    # PAGE 3: CPU & VM CORE
    # =========================================================================
    def _build_hardware_page(self) -> None:
        page = tk.Frame(self.page_host, bg=C_BG)
        self._page_frames["hardware"] = page

        # Card 1: Hybrid CPU P-Core Pinning + Visual Core Map
        c1 = self._card(page, pad=18)
        c1.pack(fill="x", pady=(0, 12))
        b1 = c1._inner  # type: ignore[attr-defined]

        h1 = tk.Frame(b1, bg=C_CARD)
        h1.pack(fill="x", pady=(0, 6))
        self.lbl_cpu_brand = tk.Label(h1, text="Hybrid CPU Topology", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11))
        self.lbl_cpu_brand.pack(side="left")
        self.lbl_proc_state = tk.Label(h1, text="HD-Player.exe: --", bg=C_CARD, fg=C_ACCENT, font=("Consolas", 8))
        self.lbl_proc_state.pack(side="right")

        self.core_map = CoreMapWidget(b1, height=82, bg=C_CARD)
        self.core_map.pack(fill="x", pady=(4, 10))

        ctrl_row = tk.Frame(b1, bg=C_CARD)
        ctrl_row.pack(fill="x", pady=(0, 8))
        for val, lbl in [
            ("p_all", "P-Core Only (12T · 0x0FFF) [Rekomendasi]"),
            ("p_phys", "P-Core Physical (6T · 0x0555)"),
            ("all", "All Cores (Default)"),
        ]:
            tk.Radiobutton(
                ctrl_row,
                text=lbl,
                variable=self.var_cpu_mode,
                value=val,
                command=self._update_core_map_preview,
                bg=C_CARD,
                fg=C_TEXT_SUB,
                selectcolor=C_BG,
                activebackground=C_CARD,
                activeforeground=C_TEXT,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="left", padx=(0, 14))

        act1 = tk.Frame(b1, bg=C_CARD)
        act1.pack(fill="x", pady=(4, 0))
        tk.Label(act1, text="Priority:", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8)).pack(side="left", padx=(0, 6))
        ttk.Combobox(act1, textvariable=self.var_priority, values=["High", "Above Normal", "Normal"], state="readonly", width=13, style="Obsidian.TCombobox").pack(side="left", padx=(0, 12))
        self._btn(act1, "Pin HD-Player Sekarang", self._action_pin_cpu, variant="accent", padx=14, pady=6).pack(side="left")

        t_wrap = tk.Frame(act1, bg=C_CARD)
        t_wrap.pack(side="right")
        tk.Label(t_wrap, text="1ms Timer Resolution  ", bg=C_CARD, fg=C_TEXT_SUB, font=("Segoe UI", 8)).pack(side="left")
        ToggleSwitch(t_wrap, variable=self.var_timer_1ms, command=self._toggle_timer_res, bg=C_CARD).pack(side="left")

        # Card 2: Deep VirtualBox VM Hypervisor & RTX GPU
        c2 = self._card(page, pad=18)
        c2.pack(fill="both", expand=True)
        b2 = c2._inner  # type: ignore[attr-defined]

        tk.Label(b2, text="VirtualBox Hypervisor & NVIDIA RTX Pipeline", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 6))
        self.lbl_vm_detail = tk.Label(b2, text="VM: memindai...", bg=C_CARD, fg=C_TEXT_SUB, font=("Consolas", 8), anchor="w")
        self.lbl_vm_detail.pack(fill="x")
        self.lbl_gpu_detail = tk.Label(b2, text="GPU: memindai...", bg=C_CARD, fg=C_TEXT_SUB, font=("Consolas", 8), anchor="w")
        self.lbl_gpu_detail.pack(fill="x", pady=(2, 10))

        self._toggle_row(b2, "Matikan VirtualBox SpecCtrl & IBPB-on-VM-Entry", "Pangkas latensi barrier Spectre pada setiap VM-Exit OpenGL/Vulkan", self.var_vm_spec_ctrl_off)
        self._toggle_row(b2, "Force Windows High-Performance GPU (HD-Player.exe)", "Kunci Windows Optimus agar HD-Player.exe selalu memakai RTX 3060", self.var_force_rtx_pref)
        self._toggle_row(b2, "Override Paravirt Provider = KVM (Opsional)", "Aktifkan jika effective paravirt masih terbaca None", self.var_vm_paravirt_kvm, divider=False)

        vm_btns = tk.Frame(b2, bg=C_CARD)
        vm_btns.pack(fill="x", side="bottom", pady=(10, 0))
        self._btn(vm_btns, "⚡ Patch VM Hypervisor", self._action_patch_vm, variant="primary", padx=14, pady=8).pack(side="left")
        self._btn(vm_btns, "Restore VM Backup", self._action_restore_vm, variant="secondary", padx=12, pady=8).pack(side="left", padx=(8, 0))
        self._btn(vm_btns, "Buka NVIDIA Control Panel", self._action_open_nvcp, variant="emerald", padx=12, pady=8).pack(side="right")

    # =========================================================================
    # PAGE 4: ANDROID GUEST
    # =========================================================================
    def _build_android_page(self) -> None:
        page = tk.Frame(self.page_host, bg=C_BG)
        self._page_frames["android"] = page

        # Card 1: Game ABI & Bloat Status
        c1 = self._card(page, pad=18)
        c1.pack(fill="x", pady=(0, 12))
        b1 = c1._inner  # type: ignore[attr-defined]

        tk.Label(b1, text="Android Guest & Free Fire Runtime Diagnostics", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 8))
        self.lbl_abi_detail = tk.Label(b1, text="Free Fire ABI: memindai...", bg=C_CARD, fg=C_AMBER, font=("Consolas", 9, "bold"), anchor="w")
        self.lbl_abi_detail.pack(fill="x", pady=(0, 4))
        self.lbl_bloat_detail = tk.Label(b1, text="Bloat aktif di Android: memindai...", bg=C_CARD, fg=C_TEXT_SUB, font=("Consolas", 9), anchor="w")
        self.lbl_bloat_detail.pack(fill="x")

        # Card 2: Debloat & Compositor Tuning
        c2 = self._card(page, pad=18)
        c2.pack(fill="both", expand=True)
        b2 = c2._inner  # type: ignore[attr-defined]

        tk.Label(b2, text="Guest Compositor, Kernel & Permanent Debloat (100% Reversible)", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 10))

        self._toggle_row(b2, "Matikan Animasi UI Android (0.0x)", "Hanya di dalam emulator Android, tidak menyentuh animasi Windows", self.var_android_anim_off)
        self._toggle_row(b2, "Low-Latency SurfaceFlinger (latch_unsignaled=1)", "Mengurangi antrean komposisi frame di Android SurfaceFlinger", self.var_sf_low_latency)
        self._toggle_row(b2, "Linux Kernel Guest Tuning", "swappiness=10, dirty=10/5, vfs_cache=50, rt_runtime=980ms, matikan WiFi/BLE scan", self.var_guest_kernel_tune, divider=False)

        tk.Label(
            b2,
            text="Daftar Terlindungi (tidak pernah disentuh): com.dts.freefireth, com.dts.freefiremax, Google Play Services (GMS/GSF), Play Store.",
            bg=C_CARD,
            fg=C_EMERALD,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(12, 0))

        btns = tk.Frame(b2, bg=C_CARD)
        btns.pack(fill="x", side="bottom", pady=(12, 0))
        self._btn(btns, "Bersihkan Bloat + Tune Kernel", self._action_strip_guest, variant="emerald", padx=14, pady=8).pack(side="left")
        self._btn(btns, "Deep Debloat Permanen (17 App)", self._action_perma_debloat, variant="primary", padx=14, pady=8).pack(side="left", padx=(8, 0))
        self._btn(btns, "Restore 17 App Android", self._action_restore_android_pkgs, variant="secondary", padx=12, pady=8).pack(side="right")

    # =========================================================================
    # PAGE 5: LIVE SURFACEFLINGER FPS & ACTIVITY LOG
    # =========================================================================
    def _build_monitor_page(self) -> None:
        page = tk.Frame(self.page_host, bg=C_BG)
        self._page_frames["monitor"] = page

        # Card 1: Real SurfaceFlinger FPS Monitor
        c1 = self._card(page, pad=16)
        c1.pack(fill="x", pady=(0, 12))
        b1 = c1._inner  # type: ignore[attr-defined]

        hdr = tk.Frame(b1, bg=C_CARD)
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(hdr, text="Real SurfaceFlinger Frame Telemetry (Read-Only)", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 11), anchor="w").pack(fill="x")
        self.lbl_mon_layer = tk.Label(hdr, text="Layer: --", bg=C_CARD, fg=C_TEXT_MUTED, font=("Consolas", 8), anchor="w")
        self.lbl_mon_layer.pack(fill="x", pady=(2, 0))

        kpis = tk.Frame(b1, bg=C_CARD)
        kpis.pack(fill="x", pady=(0, 10))
        kpis.columnconfigure((0, 1, 2, 3), weight=1)

        def _mbox(col, t, c):
            f = tk.Frame(kpis, bg=C_BG, highlightbackground=C_BORDER, highlightthickness=1)
            f.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
            tk.Label(f, text=t, bg=C_BG, fg=C_TEXT_MUTED, font=("Consolas", 7)).pack(pady=(6, 0))
            v = tk.Label(f, text="--", bg=C_BG, fg=c, font=("Consolas", 16, "bold"))
            v.pack(pady=(0, 6))
            return v

        self.lbl_m_fps = _mbox(0, "AVG FPS (REAL)", C_EMERALD)
        self.lbl_m_low = _mbox(1, "1% LOW FPS", C_AMBER)
        self.lbl_m_ms = _mbox(2, "FRAME TIME (ms)", C_ACCENT)
        self.lbl_m_cap = _mbox(3, "ACTIVE CAP", C_TEXT)

        self.fps_chart = AreaPulseChart(b1, height=170, bg=C_CARD)
        self.fps_chart.configure_series(
            max_y=300.0,
            primary_color=C_EMERALD,
            secondary_color=C_AMBER,
            unit_suffix=" FPS",
            empty_msg="Klik 'Start Live Monitor' atau 'Sample 1x' untuk membaca timestamp asli SurfaceFlinger",
        )
        self.fps_chart.pack(fill="x", pady=(0, 10))

        m_btns = tk.Frame(b1, bg=C_CARD)
        m_btns.pack(fill="x")
        self.btn_toggle_mon = self._btn(m_btns, "▶ Start Live Monitor", self._toggle_monitor, variant="accent", padx=14, pady=6)
        self.btn_toggle_mon.pack(side="left")
        self._btn(m_btns, "Sample 1x", lambda: self._run_bg(self._sample_fps_once), variant="secondary", padx=12, pady=6).pack(side="left", padx=(8, 0))
        self._btn(m_btns, "Reset Grafik", self.fps_chart.clear, variant="secondary", padx=12, pady=6).pack(side="right")

        # Card 2: Activity Log
        c2 = self._card(page, pad=14)
        c2.pack(fill="both", expand=True)
        b2 = c2._inner  # type: ignore[attr-defined]

        lh = tk.Frame(b2, bg=C_CARD)
        lh.pack(fill="x", pady=(0, 6))
        tk.Label(lh, text="Transparent Session Ledger & Activity Log", bg=C_CARD, fg=C_TEXT, font=("Segoe UI Semibold", 10)).pack(side="left")
        self._btn(lh, "Clear Log", self._clear_log, variant="secondary", padx=10, pady=3, font=("Segoe UI", 8)).pack(side="right")

        self.txt_log = tk.Text(
            b2,
            bg=C_BG,
            fg=C_TEXT_SUB,
            font=("Consolas", 8),
            relief="flat",
            bd=0,
            wrap="word",
            state="disabled",
            highlightbackground=C_BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        self.txt_log.pack(fill="both", expand=True)
        self.txt_log.tag_configure("ok", foreground=C_EMERALD)
        self.txt_log.tag_configure("warn", foreground=C_AMBER)
        self.txt_log.tag_configure("err", foreground=C_CRIMSON)
        self.txt_log.tag_configure("info", foreground=C_ACCENT)

    # =========================================================================
    # LOGGING & THREAD HELPERS
    # =========================================================================
    def _log(self, msg: str, tag: str = "") -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")

        def _append():
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", f"[{ts}] {msg}\n", tag)
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")

        self.root.after(0, _append)

    def _clear_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")

    def _run_bg(self, fn) -> None:
        threading.Thread(target=fn, daemon=True).start()

    def _set_pipeline_node(self, nid: str, text: str, color: str) -> None:
        if nid in self._pipeline_rows:
            dot, val = self._pipeline_rows[nid]
            dot.configure(fg=color)
            val.configure(text=text, fg=color if color in (C_EMERALD, C_AMBER, C_CRIMSON) else C_TEXT_SUB)

    # =========================================================================
    # LIVE SYSTEM PULSE (1 Hz LIGHTWEIGHT) & THERMAL POLL (5 s)
    # =========================================================================
    def _set_pulse_mode(self, mode: str) -> None:
        self._pulse_mode = mode
        if mode == "system":
            self.btn_mode_sys.configure(bg=C_ACCENT, fg="#061018")
            self.btn_mode_fps.configure(bg=C_CARD_ALT, fg=C_TEXT)
            self.lbl_pulse_legend.configure(text="   ● CPU %   ● RAM %")
            self.overview_chart.clear()
            self.overview_chart.configure_series(
                max_y=100.0, primary_color=C_ACCENT, secondary_color="#64748B", unit_suffix="%"
            )
        else:
            self.btn_mode_fps.configure(bg=C_ACCENT, fg="#061018")
            self.btn_mode_sys.configure(bg=C_CARD_ALT, fg=C_TEXT)
            self.lbl_pulse_legend.configure(text="   ● REAL AVG FPS   ● 1% LOW")
            self.overview_chart.clear()
            self.overview_chart.configure_series(
                max_y=300.0,
                primary_color=C_EMERALD,
                secondary_color=C_AMBER,
                unit_suffix=" FPS",
                empty_msg="Membaca timestamp SurfaceFlinger asli...",
            )
            if not self._monitor_running:
                self._toggle_monitor()

    def _schedule_system_pulse(self) -> None:
        cpu_pct = self.cpu_sampler.sample()
        used_gb, total_gb, ram_pct = get_ram_usage()

        th = self._last_thermal
        freq_str = f"{th.freq_ghz:.2f} GHz" if th.freq_ghz else "-- GHz"
        temp_str = f"{th.temp_c}°C" if th.temp_c is not None else "--°C"
        accent = C_ACCENT
        if th.temp_c is not None:
            if th.temp_c >= 85:
                accent = C_CRIMSON
            elif th.temp_c >= 76:
                accent = C_AMBER

        self.ring_gauge.update_value(cpu_pct, "CPU LOAD", f"{freq_str} · {temp_str}", accent)
        self.lbl_ram_foot.configure(text=f"{used_gb:.1f} / {total_gb:.1f} GB")

        if self._pulse_mode == "system":
            self.overview_chart.push(cpu_pct, ram_pct)

        self._pulse_after_id = self.root.after(1000, self._schedule_system_pulse)

    def _schedule_thermal_poll(self) -> None:
        def _work():
            self._last_thermal = query_cpu_clock_and_temp()

        self._run_bg(_work)
        self._thermal_after_id = self.root.after(5000, self._schedule_thermal_poll)

    # =========================================================================
    # INITIALIZATION & FULL STATUS REFRESH
    # =========================================================================
    def _sync_ui_from_instance(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        self.adb.set_port(inst.adb_port)
        self.var_target_fps.set(str(inst.max_fps if inst.max_fps >= 144 else 300))
        self.var_renderer.set(inst.graphics_renderer if inst.graphics_renderer in ("vlcn", "gl") else "vlcn")
        self.var_astc.set("disabled")
        self.var_vcpu.set(str(inst.cpus) if str(inst.cpus) in ("4", "6", "8") else "6")
        self.var_ram.set(str(inst.ram_mb) if str(inst.ram_mb) in ("4096", "6144", "8192") else "8192")

    def _on_instance_changed(self, _e=None) -> None:
        self.selected_instance = self._get_inst_by_label(self.var_instance.get())
        self._sync_ui_from_instance()
        self._log(f"Instance aktif: {self.selected_instance.name if self.selected_instance else '-'}", "info")
        self._run_bg(self._refresh_status)

    def _update_core_map_preview(self) -> None:
        if not self.topology:
            return
        mask = self._get_selected_affinity_mask()
        self.core_map.set_topology(self.topology.p_thread_count, self.topology.e_thread_count, mask)

    def _initial_scan(self) -> None:
        self._log(f"ShotBoost v{__version__} dimulai (0 DLL Injection, 0 Fake FPS).", "info")
        self.topology = detect_cpu_topology()
        topo = self.topology

        def _set_cpu():
            if topo.is_hybrid:
                self.lbl_cpu_brand.configure(
                    text=f"{topo.cpu_name}  ·  {topo.p_core_count} P-Core ({topo.p_thread_count}T) + {topo.e_core_count} E-Core"
                )
            else:
                self.lbl_cpu_brand.configure(text=f"{topo.cpu_name}  ·  {topo.physical_core_count}C / {topo.logical_count}T")
            self.core_map.set_topology(topo.p_thread_count, topo.e_thread_count, self._get_selected_affinity_mask())

        self.root.after(0, _set_cpu)
        self._refresh_status()

    def _refresh_status(self) -> None:
        try:
            if self.cfg.conf_path and self.cfg.conf_path.exists():
                self.cfg.reload()
                self.instances = self.cfg.list_instances()
                if self.selected_instance:
                    for i in self.instances:
                        if i.name == self.selected_instance.name:
                            self.selected_instance = i
                            break
        except Exception as exc:
            self._log(f"Gagal baca bluestacks.conf: {exc}", "err")

        procs = find_emulator_processes(("HD-Player.exe",))
        adb_ok, _ = self.adb.connect()
        root_ok = self.adb.check_root() if adb_ok else False
        live_fps = self.adb.get_live_max_fps() if adb_ok else None
        bloat = self.adb.inspect_guest_bloat() if adb_ok else GuestBloatSummary(0, 0.0, [])
        ff_abi, ff_ver = self.adb.detect_game_abi() if adb_ok else (None, None)
        vm_st: Optional[VmHypervisorStatus] = self.vm.inspect_vm(self.selected_instance.name) if self.selected_instance else None
        gpu_st: Optional[NvidiaGpuStatus] = query_nvidia_gpu_status()
        self._last_thermal = query_cpu_clock_and_temp()

        cfg_fps = self.selected_instance.max_fps if self.selected_instance else 0
        inst_name = self.selected_instance.name if self.selected_instance else "Pie64"

        def _apply():
            # Top status pill & Hero
            if procs:
                p = procs[0]
                aff_hex = f"0x{p.affinity_mask:X}" if p.affinity_mask is not None else "N/A"
                on_pcore = bool(
                    self.topology
                    and p.affinity_mask in (self.topology.p_all_threads_mask, self.topology.p_physical_only_mask)
                )
                self.lbl_top_pill.configure(
                    text=f"● HD-Player PID {p.pid} · ADB {'ROOT' if root_ok else ('OK' if adb_ok else 'OFF')}",
                    fg=C_EMERALD if root_ok else C_AMBER,
                )
                ready = on_pcore and (live_fps is not None and live_fps > 240)
                self.hero_canvas.itemconfigure(
                    self._hero_title_id, text="Engine boosted." if (ready or self._boost_applied_session) else "Engine stand-by."
                )
                self.hero_canvas.itemconfigure(
                    self._hero_sub_id, text=f"● MSI App Player · {inst_name} · PID {p.pid} · {bloat.bloat_count} Bloat Active"
                )
                self.lbl_proc_state.configure(
                    text=f"PID {p.pid} · {p.threads}T · {aff_hex} · {p.priority_label}",
                    fg=C_EMERALD if on_pcore else C_AMBER,
                )
                self._set_pipeline_node("target", f"{inst_name} · {p.pid}", C_EMERALD)
                self._set_pipeline_node("affinity", f"{aff_hex} · {p.priority_label}", C_EMERALD if on_pcore else C_AMBER)
                self.kpi_cpu_val.configure(text=f"{aff_hex} · {p.priority_label}")
                self.kpi_cpu_sub.configure(text="P-Core Isolated" if on_pcore else "Belum di-pin (All Cores)")
                if self.topology and p.affinity_mask is not None:
                    self.core_map.set_topology(self.topology.p_thread_count, self.topology.e_thread_count, p.affinity_mask)
            else:
                self.lbl_top_pill.configure(text="● MSI App Player Offline", fg=C_TEXT_MUTED)
                self.hero_canvas.itemconfigure(self._hero_title_id, text="Emulator offline.")
                self.hero_canvas.itemconfigure(
                    self._hero_sub_id, text=f"● Klik 'Smart Launch' untuk membuka {inst_name} + auto-boost"
                )
                self.lbl_proc_state.configure(text="HD-Player.exe tidak berjalan", fg=C_TEXT_MUTED)
                self._set_pipeline_node("target", "Offline", C_TEXT_MUTED)
                self._set_pipeline_node("affinity", "Stand-by", C_TEXT_MUTED)
                self.kpi_cpu_val.configure(text="Offline")

            # FPS Cap
            cap_val = live_fps if live_fps is not None else cfg_fps
            self.lbl_fps_live.configure(text=f"Config: {cfg_fps} FPS  |  Live bst.max_fps: {live_fps if live_fps else 'N/A'}")
            self.kpi_fps_val.configure(text=f"{cap_val} FPS")
            self.kpi_fps_sub.configure(text=f"bst.max_fps · {'Unlocked >240' if cap_val > 240 else 'Stock cap'}")
            self.lbl_m_cap.configure(text=str(cap_val))
            self._set_pipeline_node("fps_cap", f"{cap_val} FPS", C_EMERALD if cap_val > 240 else C_AMBER)

            # VM Hypervisor
            if vm_st:
                sc_ok = vm_st.spec_ctrl_xml is False
                pv_ok = "kvm" in vm_st.effective_paravirt.lower()
                sc_lbl = "SpecCtrl OFF" if sc_ok else "SpecCtrl ON"
                self.lbl_vm_detail.configure(
                    text=f"VM {vm_st.instance}: {sc_lbl} · Paravirt={vm_st.effective_paravirt} · vCPU={vm_st.cpus} · LargePages={vm_st.large_pages}",
                    fg=C_EMERALD if (sc_ok and pv_ok) else C_AMBER,
                )
                self._set_pipeline_node("vm", f"{'OFF' if sc_ok else 'ON'} · {vm_st.effective_paravirt}", C_EMERALD if (sc_ok and pv_ok) else C_AMBER)

            # GPU & Thermal
            th = self._last_thermal
            t_txt = f"{th.temp_c}°C" if th.temp_c is not None else "--°C"
            if gpu_st:
                g_ok = gpu_st.pstate in ("P0", "P2")
                self.lbl_gpu_detail.configure(
                    text=f"GPU: {gpu_st.name} · {gpu_st.util_gpu_pct}% · {gpu_st.clock_mhz} MHz ({gpu_st.pstate}) · {gpu_st.power_w}W",
                    fg=C_EMERALD if g_ok else C_AMBER,
                )
                hot = th.temp_c is not None and th.temp_c >= 85
                self._set_pipeline_node(
                    "gpu",
                    f"{gpu_st.pstate} {gpu_st.clock_mhz}MHz · {t_txt}",
                    C_CRIMSON if hot else (C_EMERALD if g_ok else C_AMBER),
                )

            # Android Guest & ABI
            if adb_ok:
                self.kpi_bloat_val.configure(text=f"{bloat.bloat_count} Running")
                self.kpi_bloat_sub.configure(text=f"{bloat.bloat_ram_mb:.0f} MB bloat · 17 disabled")
                self._set_pipeline_node(
                    "guest",
                    f"{bloat.bloat_count} bloat ({bloat.bloat_ram_mb:.0f}MB)",
                    C_EMERALD if bloat.bloat_count == 0 else C_AMBER,
                )
                top_b = ", ".join(f"{k.split('.')[-1]}({v:.0f}M)" for k, v in bloat.running_packages[:4])
                self.lbl_bloat_detail.configure(
                    text=f"Bloat aktif: {bloat.bloat_count} proses (~{bloat.bloat_ram_mb:.0f} MB){' [' + top_b + ']' if top_b else ' (BERSIH)'}",
                    fg=C_EMERALD if bloat.bloat_count == 0 else C_AMBER,
                )
            else:
                self.kpi_bloat_val.configure(text="ADB Off")
                self._set_pipeline_node("guest", "ADB Offline", C_TEXT_MUTED)
                self.lbl_bloat_detail.configure(text="ADB belum terhubung, buka MSI App Player dulu.", fg=C_TEXT_MUTED)

            if ff_abi:
                is_x86 = "x86" in ff_abi.lower()
                self.lbl_abi_detail.configure(
                    text=f"Free Fire v{ff_ver or '?'} · ABI = {ff_abi}  [{'NATIVE x86' if is_x86 else 'ARM via Houdini'}]",
                    fg=C_EMERALD if is_x86 else C_AMBER,
                )
            else:
                self.lbl_abi_detail.configure(text="Free Fire ABI: tidak terbaca (ADB offline)", fg=C_TEXT_MUTED)

        self.root.after(0, _apply)

    # =========================================================================
    # ENGINE ACTIONS (ALL THREAD-SAFE)
    # =========================================================================
    def _parse_target_fps(self) -> int:
        try:
            v = int(self.var_target_fps.get().strip())
        except ValueError:
            v = 300
        v = max(60, min(999, v))
        self.var_target_fps.set(str(v))
        return v

    def _set_fps_preset(self, val: str) -> None:
        self.var_target_fps.set(val)

    def _get_selected_affinity_mask(self) -> int:
        if not self.topology:
            self.topology = detect_cpu_topology()
        mode = self.var_cpu_mode.get()
        if mode == "p_all":
            return self.topology.p_all_threads_mask
        if mode == "p_phys":
            return self.topology.p_physical_only_mask
        return self.topology.all_mask

    def _get_selected_priority(self) -> int:
        return {
            "High": HIGH_PRIORITY_CLASS,
            "Above Normal": ABOVE_NORMAL_PRIORITY_CLASS,
            "Normal": NORMAL_PRIORITY_CLASS,
        }.get(self.var_priority.get(), HIGH_PRIORITY_CLASS)

    def _snapshot_config_opts(self, inst_name: str, target_fps: int) -> dict:
        return dict(
            instance=inst_name,
            target_fps=target_fps,
            disable_imgd=self.var_disable_imgd.get(),
            disable_mem_dedup=self.var_disable_mem_dedup.get(),
            disable_bloat_features=self.var_disable_bloat.get(),
            quiet_logs=self.var_quiet_logs.get(),
            disable_gamepad=self.var_disable_gamepad.get(),
            cpus=int(self.var_vcpu.get()),
            ram_mb=int(self.var_ram.get()),
            renderer=self.var_renderer.get(),
            astc_mode=self.var_astc.get(),
        )

    def _action_full_boost(self) -> None:
        inst = self.selected_instance
        if not inst:
            messagebox.showerror("Error", "Instance MSI App Player tidak ditemukan.")
            return
        target_fps = self._parse_target_fps()
        mask = self._get_selected_affinity_mask()
        prio = self._get_selected_priority()
        anim_off = self.var_android_anim_off.get()
        low_lat = self.var_sf_low_latency.get()
        kernel_tune = self.var_guest_kernel_tune.get()
        force_rtx = self.var_force_rtx_pref.get()
        opts = self._snapshot_config_opts(inst.name, target_fps)

        def _work():
            self._log("========== SHOTBOOST FULL BOOST ==========", "info")
            outcomes = pin_emulator_processes(mask, prio, include_service=False)
            if outcomes:
                for name, pid, ok, detail in outcomes:
                    self._log(f"[CPU] {name} (PID {pid}): {detail}", "ok" if ok else "err")
            else:
                self._log("[CPU] HD-Player.exe belum berjalan (gunakan 'Smart Launch').", "warn")

            if force_rtx:
                ok_g, msg_g = self.vm.force_hd_player_dedicated_gpu()
                self._log(f"[GPU] {msg_g}", "ok" if ok_g else "warn")

            ok_l, msg_l = self.adb.set_live_max_fps(target_fps)
            self._log(f"[FPS] {msg_l}", "ok" if ok_l else "warn")

            ok_b, msg_b, _ = self.adb.strip_guest_bloat(trim_caches=True)
            self._log(f"[ANDROID] {msg_b}", "ok" if ok_b else "warn")

            ok_a, msg_a = self.adb.set_android_animations(enabled=not anim_off)
            self._log(f"[ANDROID] {msg_a}", "ok" if ok_a else "warn")

            ok_sf, msg_sf = self.adb.tune_surfaceflinger_latency(enable_low_latency=low_lat)
            self._log(f"[ANDROID] {msg_sf}", "ok" if ok_sf else "warn")

            if kernel_tune:
                ok_k, msg_k = self.adb.tune_guest_kernel_vm()
                self._log(f"[KERNEL] {msg_k}", "ok" if ok_k else "warn")

            try:
                updates = self.cfg.build_engine_optimization_map(**opts)
                bak, changes = self.cfg.apply_updates(updates, backup_tag="shotboost")
                self._log(f"[CONFIG] {len(changes)} opsi engine disimpan (backup: {bak.name}).", "ok")
            except Exception as exc:
                self._log(f"[CONFIG] Gagal simpan config: {exc}", "err")

            self._boost_applied_session = True
            self._log("SELESAI! Kamu boleh menutup ShotBoost sebelum mulai match.", "ok")
            self._refresh_status()

        self._run_bg(_work)

    def _action_smart_launch(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        target_fps = self._parse_target_fps()
        mask = self._get_selected_affinity_mask()
        prio = self._get_selected_priority()

        def _work():
            import time

            self._log(f"[SMART LAUNCH] Menyiapkan {inst.name} (SpecCtrl=OFF + Auto-Boost)...", "info")
            running = find_emulator_processes(("HD-Player.exe",))
            if not running:
                self.vm.force_hd_player_dedicated_gpu()
                self.vm._run_vmmgr(["modifyvm", inst.name, "--spec-ctrl=off", "--ibpb-on-vm-entry=off"], timeout=8.0)
                ok_l, msg_l = self.vm.launch_emulator(inst.name)
                self._log(msg_l, "ok" if ok_l else "err")
                if not ok_l:
                    return
                for _ in range(28):
                    ok, _ = self.adb.connect()
                    if ok:
                        rc, out, _ = self.adb.shell("getprop sys.boot_completed", timeout=3.0)
                        if rc == 0 and out.strip() == "1":
                            break
                    time.sleep(1.5)
            for name, pid, ok, detail in pin_emulator_processes(mask, prio):
                self._log(f"[CPU] {name} ({pid}): {detail}", "ok" if ok else "err")
            _, m1 = self.adb.set_live_max_fps(target_fps)
            _, m2 = self.adb.tune_surfaceflinger_latency(True)
            _, m3 = self.adb.tune_guest_kernel_vm()
            _, m4, _ = self.adb.strip_guest_bloat(True)
            for m in (m1, m2, m3, m4):
                self._log(m, "ok")
            self._boost_applied_session = True
            self._refresh_status()

        self._run_bg(_work)

    def _action_unlock_fps(self) -> None:
        target = self._parse_target_fps()
        inst = self.selected_instance
        if not inst:
            return

        def _work():
            ok_live, msg_live = self.adb.set_live_max_fps(target)
            self._log(msg_live, "ok" if ok_live else "warn")
            try:
                pfx = f"bst.instance.{inst.name}."
                bak, changes = self.cfg.apply_updates(
                    {pfx + "max_fps": str(target), pfx + "enable_high_fps": "1", pfx + "enable_vsync": "0"},
                    backup_tag="fps",
                )
                self._log(f"bluestacks.conf diperbarui ({len(changes)} perubahan, backup {bak.name}).", "ok")
            except Exception as exc:
                self._log(f"Gagal tulis bluestacks.conf: {exc}", "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_pin_cpu(self) -> None:
        mask = self._get_selected_affinity_mask()
        prio = self._get_selected_priority()

        def _work():
            outcomes = pin_emulator_processes(mask, prio, include_service=False)
            if not outcomes:
                self._log("HD-Player.exe tidak ditemukan.", "warn")
            for name, pid, ok, detail in outcomes:
                self._log(f"{name} (PID {pid}): {detail}", "ok" if ok else "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_save_config(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        opts = self._snapshot_config_opts(inst.name, self._parse_target_fps())

        def _work():
            try:
                updates = self.cfg.build_engine_optimization_map(**opts)
                bak, changes = self.cfg.apply_updates(updates, backup_tag="engine")
                self._log(f"Config Engine disimpan ({len(changes)} berubah, backup {bak.name}).", "ok")
                self._log("Restart MSI App Player sekali agar perubahan bluestacks.conf aktif.", "warn")
            except Exception as exc:
                self._log(f"Gagal simpan config: {exc}", "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restore_config(self) -> None:
        if not messagebox.askyesno("Restore Backup Asli", "Kembalikan bluestacks.conf ke backup ORIGINAL?"):
            return

        def _work():
            try:
                restored = self.cfg.restore_backup()
                self._log(f"Restore berhasil dari {restored.name}", "ok")
            except Exception as exc:
                self._log(f"Gagal restore: {exc}", "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restore_all(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        if not messagebox.askyesno(
            "Full Restore (Lepas Semua Setting ShotBoost)",
            "Kembalikan SEMUA setting ShotBoost ke 100% bawaan pabrik?\n\n"
            "1. Aktifkan kembali seluruh 17 paket Android, AppOps, & animasi 1.0x\n"
            "2. Restore bluestacks.conf ORIGINAL\n"
            "3. Restore VM Pie64.bstk ORIGINAL (HD-Player akan ditutup)\n"
            "4. Hapus registry GPU Preference HD-Player.exe",
        ):
            return

        def _work():
            self._log("========== FULL RESTORE ALL (STOCK) ==========", "warn")
            ok_adb, _ = self.adb.connect()
            if ok_adb:
                ok_p, msg_p = self.adb.restore_android_packages()
                self._log(f"[ANDROID] {msg_p}", "ok" if ok_p else "err")
            else:
                self._log("[ANDROID] ADB offline: nyalakan MSI dulu jika ingin restore 17 app Android.", "warn")

            ok_vm, msg_vm = self.vm.restore_bstk(inst.name)
            self._log(f"[VM] {msg_vm}", "ok" if ok_vm else "warn")

            try:
                restored = self.cfg.restore_backup()
                self._log(f"[CONFIG] Restore berhasil dari {restored.name}", "ok")
            except Exception as exc:
                self._log(f"[CONFIG] Gagal restore: {exc}", "err")

            ok_g, msg_g = self.vm.clear_hd_player_gpu_preference()
            self._log(f"[GPU] {msg_g}", "ok" if ok_g else "warn")

            self._boost_applied_session = False
            self._log("SELESAI! Semua setting ShotBoost sudah dilepas. Buka MSI App Player manual untuk kondisi 100% stock.", "ok")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restart_emulator(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        if not messagebox.askyesno("Restart MSI App Player", f"Restart HD-Player.exe ({inst.name}) sekarang?"):
            return

        def _work():
            install = find_install_dir()
            exe = (install / "HD-Player.exe") if install else None
            if not exe or not exe.exists():
                self._log("HD-Player.exe tidak ditemukan.", "err")
                return
            subprocess.run(["taskkill", "/F", "/IM", "HD-Player.exe"], capture_output=True, creationflags=0x08000000)
            subprocess.Popen([str(exe), "--instance", inst.name], creationflags=0x00000008)
            self._log(f"MSI App Player ({inst.name}) dijalankan ulang.", "info")
            self.root.after(6000, lambda: self._run_bg(self._refresh_status))

        self._run_bg(_work)

    def _action_patch_vm(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        if not messagebox.askyesno(
            "Patch VM Hypervisor",
            f"Stop sementara HD-Player.exe, patch {inst.name} (SpecCtrl=OFF), lalu jalankan ulang?",
        ):
            return
        sc_off = self.var_vm_spec_ctrl_off.get()
        pv_kvm = self.var_vm_paravirt_kvm.get()
        force_rtx = self.var_force_rtx_pref.get()

        def _work():
            if force_rtx:
                _, mg = self.vm.force_hd_player_dedicated_gpu()
                self._log(mg, "ok")
            ok, logs = self.vm.apply_deep_vm_patch(
                instance=inst.name,
                disable_spec_ctrl=sc_off,
                enable_paravirt_kvm=pv_kvm,
                enable_vpid_ux=False,
                disable_hpet=False,
                stop_if_running=True,
                relaunch_after=True,
            )
            for ln in logs:
                self._log(f"[VM] {ln}", "ok" if ok else "warn")
            self.root.after(7000, lambda: self._run_bg(self._refresh_status))

        self._run_bg(_work)

    def _action_restore_vm(self) -> None:
        inst = self.selected_instance
        if not inst:
            return
        if not messagebox.askyesno("Restore VM Backup", f"Kembalikan {inst.name}.bstk ke ORIGINAL?"):
            return

        def _work():
            ok, msg = self.vm.restore_bstk(inst.name)
            self._log(msg, "ok" if ok else "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_open_nvcp(self) -> None:
        ok, msg = open_nvidia_control_panel()
        self._log(msg, "ok" if ok else "warn")
        messagebox.showinfo(
            "Setting NVIDIA Control Panel (HD-Player.exe)",
            "Program Settings → HD-Player.exe:\n"
            "• Power management mode → Prefer maximum performance\n"
            "• Threaded optimization → On\n"
            "• Vertical sync → Off\n"
            "• Low Latency Mode → Off (JANGAN Ultra!)",
        )

    def _action_strip_guest(self) -> None:
        anim_off = self.var_android_anim_off.get()
        low_lat = self.var_sf_low_latency.get()
        kt = self.var_guest_kernel_tune.get()

        def _work():
            ok, msg, _ = self.adb.strip_guest_bloat(True)
            self._log(msg, "ok" if ok else "err")
            _, ma = self.adb.set_android_animations(enabled=not anim_off)
            self._log(ma, "ok")
            _, msf = self.adb.tune_surfaceflinger_latency(low_lat)
            self._log(msf, "ok")
            if kt:
                _, mk = self.adb.tune_guest_kernel_vm()
                self._log(mk, "ok")
            self._refresh_status()

        self._run_bg(_work)

    def _action_perma_debloat(self) -> None:
        if not messagebox.askyesno(
            "Deep Android Debloat (Reversible)",
            "Nonaktifkan permanen 17 bloatware Android + AppOps background silencer untuk Play Store/Chrome?\n"
            "Free Fire, GMS, & Play Store tetap 100% aman dan bisa dikembalikan kapan saja.",
        ):
            return

        def _work():
            ok, msg = self.adb.apply_permanent_android_debloat()
            self._log(msg, "ok" if ok else "err")
            self._refresh_status()

        self._run_bg(_work)

    def _action_restore_android_pkgs(self) -> None:
        if not messagebox.askyesno("Restore 17 App Android", "Aktifkan kembali seluruh 17 paket Android & AppOps?"):
            return

        def _work():
            ok, msg = self.adb.restore_android_packages()
            self._log(msg, "ok" if ok else "err")
            self._refresh_status()

        self._run_bg(_work)

    # =========================================================================
    # TOGGLES & LIVE SURFACEFLINGER MONITOR
    # =========================================================================
    def _toggle_timer_res(self) -> None:
        if self.var_timer_1ms.get():
            ok = self.timer_guard.enable()
            self._log("1ms Windows multimedia timer AKTIF." if ok else "Gagal set timer.", "ok" if ok else "warn")
        else:
            self.timer_guard.disable()
            self._log("Timer resolution dikembalikan ke default.", "info")

    def _toggle_auto_guard(self) -> None:
        self._guard_running = self.var_auto_guard.get()
        if self._guard_running:
            self._log("Auto-Guard aktif (interval 5 dtk).", "info")
            self._schedule_guard()
        elif self._guard_after_id:
            self.root.after_cancel(self._guard_after_id)
            self._guard_after_id = None

    def _schedule_guard(self) -> None:
        if not self._guard_running:
            return
        target = self._parse_target_fps()
        mask = self._get_selected_affinity_mask()
        prio = self._get_selected_priority()

        def _tick():
            for p in find_emulator_processes(("HD-Player.exe",)):
                if p.affinity_mask != mask:
                    pin_emulator_processes(mask, prio)
                    self._log(f"[Auto-Guard] Re-pinned HD-Player.exe ke 0x{mask:X}", "ok")
            cur = self.adb.get_live_max_fps()
            if cur is not None and cur != target:
                ok, msg = self.adb.set_live_max_fps(target)
                if ok:
                    self._log(f"[Auto-Guard] {msg}", "ok")

        self._run_bg(_tick)
        self._guard_after_id = self.root.after(5000, self._schedule_guard)

    def _toggle_monitor(self) -> None:
        self._monitor_running = not self._monitor_running
        if self._monitor_running:
            self.btn_toggle_mon.configure(text="⏹ Stop Live Monitor", bg="#2A1219", fg="#FDA4AF")
            self._log("Live SurfaceFlinger FPS Monitor aktif (1.2 dtk, read-only).", "info")
            self._schedule_monitor()
        else:
            self.btn_toggle_mon.configure(text="▶ Start Live Monitor", bg=C_ACCENT, fg="#061018")
            if self._monitor_after_id:
                self.root.after_cancel(self._monitor_after_id)
                self._monitor_after_id = None
            self._log("Live FPS Monitor dihentikan.", "info")

    def _schedule_monitor(self) -> None:
        if not self._monitor_running:
            return
        self._run_bg(self._sample_fps_once)
        self._monitor_after_id = self.root.after(1200, self._schedule_monitor)

    def _sample_fps_once(self) -> None:
        sample: Optional[FpsSample] = self.adb.measure_surfaceflinger_fps()
        live_cap = self.adb.get_live_max_fps()

        def _update():
            if live_cap is not None:
                self.lbl_m_cap.configure(text=str(live_cap))
            if sample:
                self.lbl_m_fps.configure(text=f"{sample.avg_fps:.0f}")
                self.lbl_m_low.configure(text=f"{sample.low_1pct_fps:.0f}")
                self.lbl_m_ms.configure(text=f"{sample.frame_time_ms:.1f}")
                short = sample.layer_name if len(sample.layer_name) <= 52 else sample.layer_name[:49] + "..."
                self.lbl_mon_layer.configure(text=f"Layer: {short}")
                self.fps_chart.push(sample.avg_fps, sample.low_1pct_fps)
                if self._pulse_mode == "fps":
                    self.overview_chart.push(sample.avg_fps, sample.low_1pct_fps)
            else:
                self.lbl_mon_layer.configure(text="Layer: belum ada frame aktif (buka game di emulator)")

        self.root.after(0, _update)

    def _on_close(self) -> None:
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
        import sys
        from pathlib import Path
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico = base / "ShotBoost.ico"
        if ico.exists():
            root.iconbitmap(default=str(ico))
    except Exception:
        pass
    ShotBoostApp(root)
    root.mainloop()
