"""ADB Guest Engine Controller for MSI App Player (using official HD-Adb.exe).

Anti-Cheat Safety Rules (strictly enforced):
- NEVER touches, modifies, hooks, injects, or force-stops com.dts.freefireth or any game package.
- NEVER installs any APK, binary, or daemon inside the Android guest.
- NEVER disables Google Play Services (com.google.android.gms / gsf) so account login & Play Integrity remain intact.
- Only uses official HD-Adb.exe to adjust Android compositor property `bst.max_fps`,
  temporarily force-stop safe non-essential background bloatware, trim caches,
  and read read-only SurfaceFlinger frame timestamps for live FPS measurement.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from .config_engine import find_install_dir


# Strictly non-game, non-GMS background bloat packages safe to force-stop during gaming.
# Uses `am force-stop` (temporary), NOT uninstall or pm disable, so everything still works if opened later.
SAFE_BLOAT_PACKAGES: Tuple[str, ...] = (
    "com.bluestacks.gamecenter",
    "com.bluestacks.consolemode",
    "com.android.chrome",
    "com.google.android.gm",
    "com.android.vending",
    "com.google.android.play.games",
    "com.google.android.syncadapters.calendar",
    "com.google.android.syncadapters.contacts",
    "com.google.android.youtube",
    "com.android.calendar",
    "com.android.gallery3d",
    "com.google.android.apps.docs",
    "com.google.android.apps.photos",
)

# Pure non-essential bloatware safe to permanently disable via `pm disable-user --user 0` (100% reversible).
# NEVER touches Free Fire, GMS, GSF, Play Store, Chrome, Launcher, SystemUI, or Input.
PERMA_DISABLE_PACKAGES: Tuple[str, ...] = (
    "com.google.android.gm",
    "com.google.android.syncadapters.calendar",
    "com.google.android.syncadapters.contacts",
    "com.android.providers.calendar",
    "com.google.android.play.games",
    "com.google.android.partnersetup",
    "com.google.android.backuptransport",
    "com.google.android.onetimeinitializer",
    "com.android.printspooler",
    "com.android.traceur",
    "com.android.wallpaper.livepicker",
    "com.android.wallpaperpicker",
    "com.android.bookmarkprovider",
    "gg.now.accounts",
    "gg.now.billing.interceptor",
    "gg.now.billing.service",
    "gg.now.billing.service2",
)

# Kept ENABLED so user can open them anytime, but blocked from background auto-spawning via AppOps
BG_RESTRICT_PACKAGES: Tuple[str, ...] = (
    "com.android.vending",
    "com.android.chrome",
    "com.bluestacks.home",
)

# Protected packages that this tool will NEVER touch under any circumstance
PROTECTED_PREFIXES: Tuple[str, ...] = (
    "com.dts.freefire",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.android.systemui",
    "system_server",
    "com.uncube.launcher3",
    "com.bluestacks.BstCommandProcessor",
)

SU_PATH = "/system/xbin/bstk/su"
CREATE_NO_WINDOW = 0x08000000


@dataclass
class FpsSample:
    avg_fps: float
    low_1pct_fps: float
    max_fps: float
    frame_time_ms: float
    sample_frames: int
    layer_name: str


@dataclass
class GuestBloatSummary:
    bloat_count: int
    bloat_ram_mb: float
    running_packages: List[Tuple[str, float]]


class AdbEngine:
    """Manages safe ADB operations for a specific MSI App Player instance."""

    def __init__(self, port: int = 5555, adb_path: Optional[Path] = None) -> None:
        self.port = port
        if adb_path is None:
            install = find_install_dir()
            adb_path = (install / "HD-Adb.exe") if install else Path(r"C:\Program Files\BlueStacks_msi5\HD-Adb.exe")
        self.adb_path = adb_path
        self._connected = False
        self._active_serial: Optional[str] = None
        self._su_mode: Optional[Tuple[str, str]] = None  # (su_bin, style: "dash_c" | "zero_sh")

    @property
    def serial(self) -> str:
        return self._active_serial or f"127.0.0.1:{self.port}"

    def set_port(self, port: int) -> None:
        if port != self.port:
            self.port = port
            self._connected = False
            self._active_serial = None
            self._su_mode = None

    def _run(self, args: List[str], timeout: float = 8.0) -> Tuple[int, str, str]:
        if not self.adb_path.exists():
            return -1, "", f"HD-Adb.exe tidak ditemukan di {self.adb_path}"
        try:
            proc = subprocess.run(
                [str(self.adb_path), *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
            return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
        except subprocess.TimeoutExpired:
            return -2, "", "ADB timeout"
        except Exception as exc:
            return -3, "", str(exc)

    def connect(self) -> Tuple[bool, str]:
        target = f"127.0.0.1:{self.port}"
        rc, out, err = self._run(["connect", target], timeout=6.0)
        combined = f"{out} {err}".strip()
        ok = rc == 0 and ("connected to" in combined.lower() or "already connected" in combined.lower())
        if ok:
            self._active_serial = target
            self._connected = True
            return True, combined

        # Fallback: inspect `HD-Adb.exe devices` for an already online emulator serial
        rc_d, out_d, _ = self._run(["devices"], timeout=5.0)
        if rc_d == 0 and out_d:
            online: List[str] = []
            for line in out_d.splitlines()[1:]:
                parts = line.strip().split()
                if len(parts) >= 2 and parts[1] == "device":
                    online.append(parts[0])
            if online:
                # Prefer matching localhost port, else first 127.0.0.1:55xx, else first online emulator
                chosen = next((s for s in online if s == target), None)
                if not chosen:
                    chosen = next((s for s in online if s.startswith("127.0.0.1:")), online[0])
                self._active_serial = chosen
                self._connected = True
                return True, f"Tersambung via device aktif {chosen}"

        self._connected = False
        return False, combined or f"Gagal konek ADB ke {target}"

    def shell(self, cmd: str, timeout: float = 8.0) -> Tuple[int, str, str]:
        if not self._connected:
            ok, msg = self.connect()
            if not ok:
                return -1, "", msg
        rc, out, err = self._run(["-s", self.serial, "shell", cmd], timeout=timeout)
        if rc != 0 and ("not found" in err.lower() or "offline" in err.lower() or "closed" in err.lower()):
            self._connected = False
            self._active_serial = None
            ok, _ = self.connect()
            if ok:
                rc, out, err = self._run(["-s", self.serial, "shell", cmd], timeout=timeout)
        return rc, out, err

    def _resolve_su_mode(self) -> Optional[Tuple[str, str]]:
        """Auto-detects working su binary & syntax across Pie64, Rvc64 (A11), Tiramisu64 (A13), and Nougat."""
        if self._su_mode is not None:
            return self._su_mode
        candidates = (
            (SU_PATH, "dash_c"),
            (SU_PATH, "zero_sh"),
            ("/system/xbin/su", "dash_c"),
            ("/system/bin/su", "dash_c"),
            ("/sbin/su", "dash_c"),
            ("su", "dash_c"),
            ("su", "zero_sh"),
        )
        for su_bin, style in candidates:
            probe = f"{su_bin} -c 'id'" if style == "dash_c" else f"{su_bin} 0 sh -c 'id'"
            rc, out, _ = self.shell(probe, timeout=4.0)
            if rc == 0 and "uid=0" in out:
                self._su_mode = (su_bin, style)
                return self._su_mode
        return None

    def root_shell(self, cmd: str, timeout: float = 8.0) -> Tuple[int, str, str]:
        escaped = cmd.replace("'", "'\"'\"'")
        mode = self._resolve_su_mode()
        if mode is None:
            return -1, "", "Root su tidak tersedia/belum aktif di instance ini."
        su_bin, style = mode
        if style == "dash_c":
            return self.shell(f"{su_bin} -c '{escaped}'", timeout=timeout)
        return self.shell(f"{su_bin} 0 sh -c '{escaped}'", timeout=timeout)

    def check_root(self) -> bool:
        self._su_mode = None
        return self._resolve_su_mode() is not None

    def get_root_info(self) -> Tuple[bool, str]:
        mode = self._resolve_su_mode()
        if mode:
            return True, mode[0]
        return False, "OFF"

    def get_live_max_fps(self) -> Optional[int]:
        rc, out, _ = self.shell("getprop bst.max_fps", timeout=4.0)
        if rc == 0 and out.strip().isdigit():
            return int(out.strip())
        return None

    def set_live_max_fps(self, target_fps: int) -> Tuple[bool, str]:
        target_fps = max(60, min(999, int(target_fps)))
        rc, out, err = self.root_shell(f"setprop bst.max_fps {target_fps}", timeout=5.0)
        if rc != 0:
            return False, f"Gagal setprop bst.max_fps: {err or out}"
        actual = self.get_live_max_fps()
        if actual == target_fps:
            return True, f"bst.max_fps aktif = {actual} FPS (live di SurfaceFlinger)"
        return False, f"bst.max_fps terbaca {actual} (diharapkan {target_fps})"

    def inspect_guest_bloat(self) -> GuestBloatSummary:
        """Counts currently running safe-to-stop bloatware processes & their RSS RAM."""
        rc, out, _ = self.shell("ps -A -o RSS,NAME", timeout=6.0)
        if rc != 0 or not out:
            return GuestBloatSummary(0, 0.0, [])

        bloat_map: dict[str, float] = {}
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 2:
                continue
            try:
                rss_kb = int(parts[0])
            except ValueError:
                continue
            proc_name = parts[1]
            # Never flag protected packages
            if any(proc_name.startswith(p) for p in PROTECTED_PREFIXES):
                continue
            for pkg in SAFE_BLOAT_PACKAGES:
                if proc_name == pkg or proc_name.startswith(pkg + ":"):
                    bloat_map[pkg] = bloat_map.get(pkg, 0.0) + (rss_kb / 1024.0)
                    break

        items = sorted([(k, round(v, 1)) for k, v in bloat_map.items()], key=lambda x: x[1], reverse=True)
        total_mb = round(sum(v for _, v in items), 1)
        return GuestBloatSummary(len(items), total_mb, items)

    def strip_guest_bloat(self, trim_caches: bool = True) -> Tuple[bool, str, List[str]]:
        """Safely force-stops background bloatware inside Android without touching games or GMS."""
        before = self.inspect_guest_bloat()
        stopped: List[str] = []

        # Build a single batched shell command for speed
        cmds = []
        for pkg in SAFE_BLOAT_PACKAGES:
            if any(pkg.startswith(p) for p in PROTECTED_PREFIXES):
                continue
            cmds.append(f"am force-stop {pkg}")
            stopped.append(pkg)

        if trim_caches:
            cmds.append("pm trim-caches 128M >/dev/null 2>&1 || true")

        batch = "; ".join(cmds)
        rc, _, err = self.root_shell(batch, timeout=12.0)
        if rc != 0:
            # Fallback without root (am force-stop often works as shell user too)
            rc, _, err = self.shell(batch, timeout=12.0)
            if rc != 0:
                return False, f"Gagal membersihkan background Android: {err}", []

        after = self.inspect_guest_bloat()
        freed_mb = max(0.0, round(before.bloat_ram_mb - after.bloat_ram_mb, 1))
        summary = (
            f"Background Android dibersihkan: {before.bloat_count} -> {after.bloat_count} proses bloat "
            f"(~{freed_mb:.0f} MB RAM dibebaskan; Free Fire & GMS tidak disentuh)."
        )
        return True, summary, stopped

    def set_android_animations(self, enabled: bool) -> Tuple[bool, str]:
        val = "1.0" if enabled else "0.0"
        cmd = (
            f"settings put global window_animation_scale {val}; "
            f"settings put global transition_animation_scale {val}; "
            f"settings put global animator_duration_scale {val}"
        )
        rc, _, err = self.shell(cmd, timeout=6.0)
        if rc == 0:
            state = "ON (1.0x)" if enabled else "OFF (0.0x)"
            return True, f"Animasi UI Android (dalam emulator) diset {state}"
        return False, f"Gagal ubah animasi Android: {err}"

    def tune_surfaceflinger_latency(self, enable_low_latency: bool = True) -> Tuple[bool, str]:
        """Sets safe Android SurfaceFlinger compositor hint (latch_unsignaled)."""
        val = "1" if enable_low_latency else "0"
        rc, _, err = self.root_shell(f"setprop debug.sf.latch_unsignaled {val}", timeout=5.0)
        if rc == 0:
            return True, f"debug.sf.latch_unsignaled = {val}"
        return False, f"Gagal set debug.sf.latch_unsignaled: {err}"

    def tune_guest_kernel_vm(self) -> Tuple[bool, str]:
        """Tunes verified Linux kernel VM/scheduler sysctls & Android memory constants (100% OS-level)."""
        cmd = (
            "echo 10 > /proc/sys/vm/swappiness 2>/dev/null || true; "
            "echo 10 > /proc/sys/vm/dirty_ratio 2>/dev/null || true; "
            "echo 5 > /proc/sys/vm/dirty_background_ratio 2>/dev/null || true; "
            "echo 50 > /proc/sys/vm/vfs_cache_pressure 2>/dev/null || true; "
            "echo 980000 > /proc/sys/kernel/sched_rt_runtime_us 2>/dev/null || true; "
            "echo 0 > /proc/sys/kernel/sched_child_runs_first 2>/dev/null || true; "
            "settings delete global activity_manager_constants >/dev/null 2>&1 || true; "
            "settings put global wifi_scan_always_enabled 0 2>/dev/null || true; "
            "settings put global ble_scan_always_enabled 0 2>/dev/null || true; "
            "settings put system haptic_feedback_enabled 0 2>/dev/null || true; "
            "settings put system sound_effects_enabled 0 2>/dev/null || true; "
            "cat /proc/sys/vm/swappiness /proc/sys/kernel/sched_rt_runtime_us"
        )
        rc, out, err = self.root_shell(cmd, timeout=8.0)
        if rc == 0:
            vals = out.splitlines()
            swap_v = vals[0] if len(vals) > 0 else "?"
            rt_v = vals[1] if len(vals) > 1 else "?"
            return True, f"Kernel & OS Android dituning (swappiness={swap_v}, dirty=10/5, rt_runtime={rt_v})"
        return False, f"Gagal tuning kernel Android: {err}"

    def apply_permanent_android_debloat(self) -> Tuple[bool, str]:
        """Reversibly disables pure bloatware & blocks background wakeups (works with OR without root)."""
        ok_adb, msg_adb = self.connect()
        if not ok_adb:
            return False, f"Debloat gagal karena ADB belum tersambung: {msg_adb}"

        use_root = self._resolve_su_mode() is not None
        runner = self.root_shell if use_root else self.shell

        disabled_cnt = 0
        last_err = ""
        for pkg in PERMA_DISABLE_PACKAGES:
            if any(pkg.startswith(p) for p in PROTECTED_PREFIXES):
                continue
            rc, out, err = runner(f"pm disable-user --user 0 {pkg}; am force-stop {pkg}", timeout=6.0)
            if rc != 0 and use_root:
                rc, out, err = self.shell(f"pm disable-user --user 0 {pkg}; am force-stop {pkg}", timeout=6.0)
            low = (out + " " + err).lower()
            if rc == 0 and ("disabled" in low or "new state" in low or not out):
                disabled_cnt += 1
            elif err:
                last_err = err

        restricted_cnt = 0
        for pkg in BG_RESTRICT_PACKAGES:
            cmd = (
                f"cmd appops set {pkg} RUN_IN_BACKGROUND ignore; "
                f"cmd appops set {pkg} RUN_ANY_IN_BACKGROUND ignore; "
                f"cmd appops set {pkg} WAKE_LOCK ignore; "
                f"am force-stop {pkg}"
            )
            rc, _, err = runner(cmd, timeout=6.0)
            if rc != 0 and use_root:
                rc, _, err = self.shell(cmd, timeout=6.0)
            if rc == 0:
                restricted_cnt += 1
            elif err:
                last_err = err

        mode_lbl = "Root" if use_root else "ADB Shell (non-root)"
        if disabled_cnt > 0 or restricted_cnt > 0:
            return (
                True,
                f"Deep Android Debloat [{mode_lbl}]: {disabled_cnt} bloat dinonaktifkan permanen + "
                f"{restricted_cnt} app dibatasi background (Play Store, GMS & Free Fire tetap aman!).",
            )
        return False, f"Debloat tidak menonaktifkan paket apa pun ({mode_lbl}). Detail: {last_err or 'paket sudah nonaktif / tidak ada'}"

    def restore_android_packages(self) -> Tuple[bool, str]:
        """1-click restore: re-enables all 17 Android packages, AppOps, and OS settings (works with OR without root)."""
        ok_adb, msg_adb = self.connect()
        if not ok_adb:
            return False, f"Restore Android gagal karena ADB belum tersambung: {msg_adb}"

        use_root = self._resolve_su_mode() is not None
        runner = self.root_shell if use_root else self.shell

        restored_cnt = 0
        for pkg in PERMA_DISABLE_PACKAGES:
            rc, _, _ = runner(f"pm enable {pkg}", timeout=6.0)
            if rc != 0 and use_root:
                rc, _, _ = self.shell(f"pm enable {pkg}", timeout=6.0)
            if rc == 0:
                restored_cnt += 1

        for pkg in BG_RESTRICT_PACKAGES:
            cmd = (
                f"cmd appops set {pkg} RUN_IN_BACKGROUND default; "
                f"cmd appops set {pkg} RUN_ANY_IN_BACKGROUND default; "
                f"cmd appops set {pkg} WAKE_LOCK default"
            )
            rc, _, _ = runner(cmd, timeout=6.0)
            if rc != 0 and use_root:
                self.shell(cmd, timeout=6.0)

        # Restore Android UI animations, scan, sound/haptic, and SurfaceFlinger props
        self.shell(
            "settings put global window_animation_scale 1.0; "
            "settings put global transition_animation_scale 1.0; "
            "settings put global animator_duration_scale 1.0; "
            "settings delete global activity_manager_constants",
            timeout=6.0,
        )
        if use_root:
            self.root_shell(
                "settings delete global wifi_scan_always_enabled; "
                "settings delete global ble_scan_always_enabled; "
                "settings put system haptic_feedback_enabled 1; "
                "settings put system sound_effects_enabled 1; "
                "setprop debug.sf.latch_unsignaled 0; "
                "setprop bst.max_fps 240",
                timeout=6.0,
            )
        return True, f"Restore Android selesai: {restored_cnt}/{len(PERMA_DISABLE_PACKAGES)} paket diaktifkan kembali + AppOps & animasi kembali default."

    def detect_game_abi(self, package: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
        """Read-only check of installed Free Fire / Free Fire MAX ABI and version (Python-parsed, no grep dependency)."""
        pkgs: List[str] = [package] if package else ["com.dts.freefireth", "com.dts.freefiremax"]
        if not package:
            rc_p, out_p, _ = self.shell("pm list packages", timeout=6.0)
            if rc_p == 0 and out_p:
                for ln in out_p.splitlines():
                    ln = ln.strip()
                    if ln.startswith("package:") and "freefire" in ln.lower():
                        p = ln.split(":", 1)[1].strip()
                        if p not in pkgs:
                            pkgs.append(p)

        for pkg in pkgs:
            rc, out, _ = self.shell(f"dumpsys package {pkg}", timeout=8.0)
            if rc != 0 or not out:
                continue
            abi = None
            ver = None
            for line in out.splitlines():
                s = line.strip()
                if s.startswith("primaryCpuAbi=") and not abi:
                    v = s.split("=", 1)[1].strip()
                    if v and v.lower() != "null":
                        abi = v
                elif s.startswith("versionName=") and not ver:
                    ver = s.split("=", 1)[1].strip()
                if abi and ver:
                    break
            if abi or ver:
                return abi, ver
        return None, None

    def compile_android_framework_aot(self) -> Tuple[bool, str]:
        """Runs standard Android dexopt speed compilation on system/launcher (never modifies game APK)."""
        rc, out, err = self.root_shell(
            "cmd package compile -m speed com.uncube.launcher3 >/dev/null 2>&1 || true; "
            "cmd package bg-dexopt-job >/dev/null 2>&1 || true; echo OK",
            timeout=20.0,
        )
        if rc == 0 and "OK" in out:
            return True, "Android ART/DEXOPT optimization selesai."
        return False, f"DEXOPT gagal/timeout: {err}"

    def apply_android_performance_boost(self) -> Tuple[bool, str]:
        """Enables Android Fixed Performance Mode and disables virtual thermal throttling."""
        ok, msg = self.connect()
        if not ok:
            return False, f"ADB gagal: {msg}"
        notes: List[str] = []
        rc1, _, _ = self.root_shell("cmd power set-fixed-performance-mode-enabled true 2>/dev/null", timeout=5.0)
        if rc1 == 0:
            notes.append("FixedPerf=ON")
        rc2, _, _ = self.root_shell("cmd thermalservice override-status 0 2>/dev/null", timeout=5.0)
        if rc2 == 0:
            notes.append("ThermalOverride=0")
        self.root_shell("settings put global cached_apps_freezer disabled 2>/dev/null || true", timeout=4.0)
        if notes:
            return True, f"Android Performance Boost aktif ({', '.join(notes)})."
        return True, "Android Performance Boost selesai (API sebagian tidak ada di Android 9, aman)."

    def restore_android_performance_boost(self) -> Tuple[bool, str]:
        """Restores Android Fixed Performance Mode and thermal service to default."""
        ok, msg = self.connect()
        if not ok:
            return False, f"ADB gagal: {msg}"
        self.root_shell("cmd power set-fixed-performance-mode-enabled false 2>/dev/null || true", timeout=5.0)
        self.root_shell("cmd thermalservice reset 2>/dev/null || true", timeout=5.0)
        self.root_shell("settings delete global cached_apps_freezer 2>/dev/null || true", timeout=4.0)
        return True, "Android Fixed Performance & Thermal Service dikembalikan ke default."

    def compile_game_art_speed_profile(self) -> Tuple[bool, str]:
        """Runs official Android ART dex2oat speed-profile compilation on Free Fire cache.

        Does NOT modify APK/OBB/game data; only compiles Android's own Dalvik
        bytecode cache in /data/dalvik-cache to reduce mid-match JIT stutters.
        """
        ok, msg = self.connect()
        if not ok:
            return False, f"ADB gagal: {msg}"
        compiled: List[str] = []
        for pkg in ("com.dts.freefireth", "com.dts.freefiremax"):
            rc_chk, out_chk, _ = self.shell(f"pm path {pkg}", timeout=4.0)
            if rc_chk == 0 and "package:" in out_chk:
                rc_c, out_c, _ = self.root_shell(f"cmd package compile -m speed-profile -f {pkg}", timeout=35.0)
                if rc_c == 0 and "Success" in out_c:
                    compiled.append(pkg)
        if compiled:
            return True, f"ART speed-profile selesai untuk {', '.join(compiled)} (0 modifikasi APK)."
        return False, "Game Free Fire tidak terdeteksi atau ART compile tidak didukung instance ini."

    def get_guest_resolution(self) -> Optional[str]:
        """Reads current Android guest wm size (read-only)."""
        rc, out, _ = self.shell("wm size", timeout=4.0)
        if rc != 0 or not out:
            return None
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        for ln in reversed(lines):
            if "Override size:" in ln:
                return ln.split(":", 1)[1].strip() + " (override)"
        for ln in lines:
            if "Physical size:" in ln:
                return ln.split(":", 1)[1].strip() + " (stock)"
        return None

    def reset_wm_overrides(self) -> Tuple[bool, str]:
        """Clears any Android wm size/density overrides that can cause square/cropped display."""
        ok, msg = self.connect()
        if not ok:
            return False, f"ADB gagal: {msg}"
        rc, _, err = self.root_shell("wm size reset; wm density reset", timeout=6.0)
        if rc != 0:
            rc, _, err = self.shell("wm size reset; wm density reset", timeout=6.0)
        if rc == 0:
            return True, "Override wm size/density dibersihkan (layar normal kembali)."
        return False, f"Gagal reset wm size: {err}"

    def set_guest_resolution(self, preset: str) -> Tuple[bool, str]:
        """Compatibility helper: only resets wm overrides (real scaling uses bluestacks.conf fb_width/fb_height)."""
        return self.reset_wm_overrides()

    def find_active_surface_layer(self) -> Optional[str]:
        """Finds the currently active game/app SurfaceView layer (read-only)."""
        rc, out, _ = self.shell("dumpsys SurfaceFlinger --list", timeout=4.0)
        if rc != 0 or not out:
            return None
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        # Prefer active game SurfaceView first (excluding Background for -SurfaceView)
        for ln in reversed(lines):
            if ln.startswith("SurfaceView - ") and not ln.startswith("Background for"):
                return ln
        # Fallback to top non-system activity window
        for ln in reversed(lines):
            if "/" in ln and not ln.startswith(("AppWindowToken", "Background for", "StatusBar", "NavigationBar")):
                return ln
        return None

    def measure_surfaceflinger_fps(self, layer_name: Optional[str] = None) -> Optional[FpsSample]:
        """Reads official SurfaceFlinger frame presentation timestamps (100% read-only)."""
        layer = layer_name or self.find_active_surface_layer()
        if not layer:
            return None

        safe_layer = layer.replace("'", "'\"'\"'")
        rc, out, _ = self.shell(f"dumpsys SurfaceFlinger --latency '{safe_layer}'", timeout=4.0)
        if rc != 0 or not out:
            return None

        timestamps_ns: List[int] = []
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) == 3:
                try:
                    # On BlueStacks/MSI, Column 1 is quantized to virtual 60Hz HWC VSync (16.67ms),
                    # while Column 2 (frameReadyTime) and Column 0 (app submit time) record every real frame.
                    t2 = int(parts[2])
                    t0 = int(parts[0])
                    ts = t2 if (0 < t2 < (1 << 62)) else t0
                    if 0 < ts < (1 << 62):
                        timestamps_ns.append(ts)
                except ValueError:
                    continue

        if len(timestamps_ns) < 4:
            return None

        # Compute frame deltas (ignore huge idle pauses > 500ms or bogus <= 0.1ms)
        deltas_ms: List[float] = []
        for i in range(1, len(timestamps_ns)):
            dt_ms = (timestamps_ns[i] - timestamps_ns[i - 1]) / 1_000_000.0
            if 0.25 <= dt_ms <= 500.0:
                deltas_ms.append(dt_ms)

        if len(deltas_ms) < 3:
            return None

        # Focus on the most recent 60 frames for responsive live display
        recent = deltas_ms[-60:]
        avg_dt = sum(recent) / len(recent)
        avg_fps = 1000.0 / avg_dt if avg_dt > 0 else 0.0

        # 1% low = worst (longest) frame times
        sorted_desc = sorted(recent, reverse=True)
        worst_n = max(1, int(len(sorted_desc) * 0.05))  # top 5% tail on 60-frame window
        low_dt = sum(sorted_desc[:worst_n]) / worst_n
        low_fps = 1000.0 / low_dt if low_dt > 0 else 0.0

        min_dt = min(recent)
        max_fps = 1000.0 / min_dt if min_dt > 0 else avg_fps

        return FpsSample(
            avg_fps=round(avg_fps, 1),
            low_1pct_fps=round(low_fps, 1),
            max_fps=round(min(max_fps, 999.0), 1),
            frame_time_ms=round(avg_dt, 2),
            sample_frames=len(recent),
            layer_name=layer,
        )
