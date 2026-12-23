"""Parser, optimizer, and backup manager for MSI App Player bluestacks.conf."""

from __future__ import annotations

import datetime
import os
import re
import shutil
import sys
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def get_app_base_dir() -> Path:
    """Returns persistent directory next to NitroCore.exe when frozen, or repo root in dev."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


REGISTRY_SUBKEYS = (
    r"SOFTWARE\BlueStacks_msi5",
    r"SOFTWARE\BlueStacks_msi2",
    r"SOFTWARE\BlueStacks_nxt",
)

DEFAULT_CONF_PATHS = [
    Path(r"C:\ProgramData\BlueStacks_msi5\bluestacks.conf"),
    Path(r"C:\ProgramData\BlueStacks_msi2\bluestacks.conf"),
    Path(r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf"),
]

DEFAULT_INSTALL_PATHS = [
    Path(r"C:\Program Files\BlueStacks_msi5"),
    Path(r"C:\Program Files\BlueStacks_msi2"),
    Path(r"C:\Program Files\BlueStacks_nxt"),
]


def _query_registry_paths() -> Tuple[List[Path], List[Path]]:
    """Discovers MSI App Player / BlueStacks DataDir & InstallDir from Windows Registry (supports D:/E: installs)."""
    conf_paths: List[Path] = []
    inst_paths: List[Path] = []
    for sub in REGISTRY_SUBKEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as k:
                for val_name in ("UserDefinedDir", "DataDir"):
                    try:
                        v, _ = winreg.QueryValueEx(k, val_name)
                        if v:
                            p = Path(str(v).strip())
                            cand = p if p.name.lower() == "bluestacks.conf" else (p / "bluestacks.conf")
                            if cand not in conf_paths:
                                conf_paths.append(cand)
                    except OSError:
                        pass
                try:
                    v, _ = winreg.QueryValueEx(k, "InstallDir")
                    if v:
                        ip = Path(str(v).strip())
                        if ip not in inst_paths:
                            inst_paths.append(ip)
                except OSError:
                    pass
        except OSError:
            continue
    return conf_paths, inst_paths


@dataclass
class InstanceInfo:
    name: str
    display_name: str
    adb_port: int
    max_fps: int
    cpus: int
    ram_mb: int
    graphics_renderer: str
    graphics_engine: str
    astc_mode: str
    enable_high_fps: bool
    enable_vsync: bool
    enable_root: bool


def find_bluestacks_conf() -> Optional[Path]:
    reg_confs, _ = _query_registry_paths()
    for p in reg_confs + DEFAULT_CONF_PATHS:
        if p.exists():
            return p
    return None


def find_install_dir() -> Optional[Path]:
    _, reg_insts = _query_registry_paths()
    for p in reg_insts + DEFAULT_INSTALL_PATHS:
        if (p / "HD-Player.exe").exists():
            return p
    return None


class BlueStacksConfig:
    """Safely reads, updates, backs up, and restores bluestacks.conf."""

    LINE_RE = re.compile(r'^([A-Za-z0-9_.\-]+)\s*=\s*"(.*)"\s*$')

    def __init__(self, conf_path: Optional[Path] = None, backup_dir: Optional[Path] = None):
        self.conf_path = conf_path or find_bluestacks_conf()
        if backup_dir is None:
            backup_dir = get_app_base_dir() / "backups"
        self.backup_dir = backup_dir
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._lines: List[str] = []
        self._data: Dict[str, str] = {}
        if self.conf_path and self.conf_path.exists():
            self.reload()

    def reload(self) -> None:
        if not self.conf_path or not self.conf_path.exists():
            raise FileNotFoundError(f"bluestacks.conf tidak ditemukan: {self.conf_path}")
        text = self.conf_path.read_text(encoding="utf-8", errors="replace")
        self._lines = text.splitlines()
        self._data.clear()
        for line in self._lines:
            m = self.LINE_RE.match(line.strip())
            if m:
                self._data[m.group(1)] = m.group(2)

    def get(self, key: str, default: str = "") -> str:
        return self._data.get(key, default)

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self._data.get(key, str(default)))
        except ValueError:
            return default

    def list_instances(self) -> List[InstanceInfo]:
        names = set()
        for k in self._data:
            if k.startswith("bst.instance."):
                parts = k.split(".")
                if len(parts) >= 4:
                    names.add(parts[2])
        instances: List[InstanceInfo] = []
        for name in sorted(names):
            pfx = f"bst.instance.{name}."
            instances.append(
                InstanceInfo(
                    name=name,
                    display_name=self.get(pfx + "display_name", name),
                    adb_port=self.get_int(pfx + "adb_port", self.get_int(pfx + "status.adb_port", 5555)),
                    max_fps=self.get_int(pfx + "max_fps", 60),
                    cpus=self.get_int(pfx + "cpus", 4),
                    ram_mb=self.get_int(pfx + "ram", 4096),
                    graphics_renderer=self.get(pfx + "graphics_renderer", "vlcn"),
                    graphics_engine=self.get(pfx + "graphics_engine", "aga"),
                    astc_mode=self.get(pfx + "astc_decoding_mode", "disabled"),
                    enable_high_fps=self.get(pfx + "enable_high_fps", "0") == "1",
                    enable_vsync=self.get(pfx + "enable_vsync", "0") == "1",
                    enable_root=self.get(pfx + "enable_root_access", "0") == "1",
                )
            )
        return instances

    def create_backup(self, tag: str = "auto") -> Path:
        if not self.conf_path or not self.conf_path.exists():
            raise FileNotFoundError("bluestacks.conf tidak ditemukan.")
        # Keep an untouched 'original' baseline backup on first ever run
        orig = self.backup_dir / "bluestacks.conf.ORIGINAL.bak"
        if not orig.exists():
            shutil.copy2(self.conf_path, orig)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.backup_dir / f"bluestacks.conf.{tag}_{ts}.bak"
        shutil.copy2(self.conf_path, dest)
        return dest

    def list_backups(self) -> List[Path]:
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("bluestacks.conf.*.bak"), key=lambda p: p.stat().st_mtime, reverse=True)

    def restore_backup(self, backup_path: Optional[Path] = None) -> Path:
        if backup_path is None:
            orig = self.backup_dir / "bluestacks.conf.ORIGINAL.bak"
            if orig.exists():
                backup_path = orig
            else:
                backups = self.list_backups()
                if not backups:
                    raise FileNotFoundError("Belum ada file backup bluestacks.conf.")
                backup_path = backups[0]
        if not self.conf_path:
            raise FileNotFoundError("Lokasi bluestacks.conf tidak diketahui.")
        shutil.copy2(backup_path, self.conf_path)
        self.reload()
        return backup_path

    def apply_updates(self, updates: Dict[str, str], backup_tag: str = "boost") -> Tuple[Path, List[str]]:
        """Updates keys in-place, preserves ordering, creates backup first."""
        self.reload()
        backup_path = self.create_backup(tag=backup_tag)
        applied_keys = set()
        changes: List[str] = []
        new_lines: List[str] = []

        for line in self._lines:
            m = self.LINE_RE.match(line.strip())
            if m and m.group(1) in updates:
                k = m.group(1)
                old_v = m.group(2)
                new_v = str(updates[k])
                applied_keys.add(k)
                new_lines.append(f'{k}="{new_v}"')
                if old_v != new_v:
                    changes.append(f'{k}: "{old_v}" -> "{new_v}"')
            else:
                new_lines.append(line)

        for k, v in updates.items():
            if k not in applied_keys:
                new_v = str(v)
                new_lines.append(f'{k}="{new_v}"')
                changes.append(f'{k}: (new) -> "{new_v}"')

        # Atomic-ish write via temp file in same directory
        tmp_path = self.conf_path.with_suffix(".conf.tmp")
        tmp_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        os.replace(tmp_path, self.conf_path)
        self.reload()
        return backup_path, changes

    def build_engine_optimization_map(
        self,
        instance: str,
        target_fps: int = 360,
        disable_imgd: bool = True,
        disable_mem_dedup: bool = True,
        disable_bloat_features: bool = True,
        quiet_logs: bool = True,
        disable_gamepad: bool = True,
        cpus: Optional[int] = None,
        ram_mb: Optional[int] = None,
        renderer: Optional[str] = None,
        astc_mode: Optional[str] = None,
    ) -> Dict[str, str]:
        """Builds a clean dictionary of 100% emulator-internal settings."""
        pfx = f"bst.instance.{instance}."
        updates: Dict[str, str] = {
            pfx + "max_fps": str(max(60, min(999, int(target_fps)))),
            pfx + "enable_high_fps": "1",
            pfx + "enable_vsync": "0",
            "bst.enable_adb_access": "1",
            "bst.prefer_dedicated_gpu": "1",
        }

        if disable_imgd:
            # Disables per-frame framebuffer CRC texture scanning (safe for manual keymap users)
            updates["bst.enable_image_detection"] = "0"

        if disable_mem_dedup:
            # Disables periodic VM RAM page hashing/deduplication that causes micro-stutters
            updates["bst.enable_mem_dedup"] = "0"

        if disable_bloat_features:
            updates.update(
                {
                    "bst.enable_programmatic_ads": "0",
                    "bst.enable_discord_integration": "0",
                    "bst.enable_boot_banner": "0",
                    "bst.launch_store_on_boot": "0",
                    "bst.feature.bluestacksX": "0",
                    "bst.feature.show_gp_ads": "0",
                    "bst.feature.usage_stats": "0",
                    "bst.feature.app_install_stats": "0",
                    "bst.feature.programmatic_ads": "0",
                    "bst.feature.nowbux": "0",
                    "bst.feature.show_moments": "0",
                    "bst.feature.auto_upload_nowgg_moments": "0",
                    "bst.feature.live_stream": "0",
                    "bst.feature.ai_chat": "0",
                    "bst.feature.popout_ai_chat": "0",
                    pfx + "split_ad_enabled": "0",
                }
            )

        if quiet_logs:
            # Reduces nonstop disk I/O to Player.log (only log errors)
            updates["bst.log_levels"] = "*:E"
            updates[pfx + "enable_logcat_redirection"] = "0"

        if disable_gamepad:
            updates["bst.enable_gamepad_detection"] = "0"
            updates["bst.enable_gamepad_vibration"] = "0"
            updates["bst.enable_native_gamepad"] = "0"

        if cpus is not None:
            updates[pfx + "cpus"] = str(int(cpus))
        if ram_mb is not None:
            updates[pfx + "ram"] = str(int(ram_mb))
        if renderer in ("gl", "vlcn", "dx"):
            updates[pfx + "graphics_renderer"] = renderer
        if astc_mode in ("disabled", "software", "hardware"):
            updates[pfx + "astc_decoding_mode"] = astc_mode

        return updates

    def get_instance_resolution(self, instance: str) -> Tuple[int, int, int]:
        """Returns (fb_width, fb_height, dpi) configured for the instance."""
        pfx = f"bst.instance.{instance}."
        return (
            self.get_int(pfx + "fb_width", 1920),
            self.get_int(pfx + "fb_height", 1080),
            self.get_int(pfx + "dpi", 240),
        )

    def get_original_resolution(self, instance: str) -> Optional[Tuple[int, int, int]]:
        """Reads original (fb_width, fb_height, dpi) from ORIGINAL backup if present."""
        orig = self.backup_dir / "bluestacks.conf.ORIGINAL.bak"
        if not orig.exists():
            return None
        data: Dict[str, str] = {}
        for line in orig.read_text(encoding="utf-8", errors="replace").splitlines():
            m = self.LINE_RE.match(line.strip())
            if m:
                data[m.group(1)] = m.group(2)
        pfx = f"bst.instance.{instance}."
        try:
            w = int(data[pfx + "fb_width"])
            h = int(data[pfx + "fb_height"])
            d = int(data.get(pfx + "dpi", "240"))
            return (w, h, d)
        except (KeyError, ValueError):
            return None

    def build_resolution_update_map(self, instance: str, preset: str) -> Tuple[Optional[Dict[str, str]], str]:
        """Builds safe bluestacks.conf framebuffer updates (keeps 16:9 & keymap aligned)."""
        presets: Dict[str, Tuple[int, int, int]] = {
            "1080p": (1920, 1080, 240),
            "900p": (1600, 900, 240),
            "720p": (1280, 720, 240),
        }
        pfx = f"bst.instance.{instance}."
        if preset == "stock":
            orig = self.get_original_resolution(instance)
            if not orig:
                w, h, d = 1920, 1080, 240
                label = "1920x1080 (default)"
            else:
                w, h, d = orig
                label = f"{w}x{h} (backup original)"
        elif preset in presets:
            w, h, d = presets[preset]
            label = f"{w}x{h} ({preset})"
        else:
            return None, f"Preset resolusi tidak dikenal: {preset}"

        return {
            pfx + "fb_width": str(w),
            pfx + "fb_height": str(h),
            pfx + "dpi": str(d),
        }, label
