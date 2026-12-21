"""VirtualBox Hypervisor (BstkVMMgr.exe) & GPU Optimus Optimizer for MSI App Player.

100% Emulator VM layer: zero game modification, zero DLL injection:
- Disables VirtualBox SpecCtrl & IBPB-on-VM-entry mitigation barriers (reduces VM-exit latency)
- Enables KVM paravirtualization provider & VT-x VPID (faster guest<->host IPC)
- Forces Windows Optimus High-Performance GPU preference strictly for HD-Player.exe
- Queries live NVIDIA GPU clock/P-state/utilization via nvidia-smi (read-only)
- Full automatic .bstk backup & restore support.
"""

from __future__ import annotations

import datetime
import re
import shutil
import subprocess
import time
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from .config_engine import find_bluestacks_conf, find_install_dir, get_app_base_dir


CREATE_NO_WINDOW = 0x08000000


@dataclass
class VmHypervisorStatus:
    instance: str
    paravirt_provider: str
    effective_paravirt: str
    spec_ctrl_xml: Optional[bool]
    large_pages: str
    nested_paging: str
    cpus: int
    vram_mb: int


@dataclass
class NvidiaGpuStatus:
    name: str
    util_gpu_pct: int
    clock_mhz: int
    temp_c: int
    power_w: float
    pstate: str


class VmEngine:
    """Safely inspects and optimizes MSI App Player VirtualBox VM instances."""

    def __init__(self, backup_dir: Optional[Path] = None) -> None:
        self.install_dir = find_install_dir() or Path(r"C:\Program Files\BlueStacks_msi5")
        self.vmmgr_exe = self.install_dir / "BstkVMMgr.exe"
        self.player_exe = self.install_dir / "HD-Player.exe"
        conf = find_bluestacks_conf()
        self.data_dir = conf.parent if conf else Path(r"C:\ProgramData\BlueStacks_msi5")
        if backup_dir is None:
            backup_dir = get_app_base_dir() / "backups"
        self.backup_dir = backup_dir
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def bstk_path(self, instance: str) -> Path:
        return self.data_dir / "Engine" / instance / f"{instance}.bstk"

    def _run_vmmgr(self, args: List[str], timeout: float = 12.0) -> Tuple[int, str, str]:
        if not self.vmmgr_exe.exists():
            return -1, "", f"BstkVMMgr.exe tidak ditemukan di {self.vmmgr_exe}"
        try:
            proc = subprocess.run(
                [str(self.vmmgr_exe), *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
            return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
        except Exception as exc:
            return -2, "", str(exc)

    def inspect_vm(self, instance: str) -> Optional[VmHypervisorStatus]:
        rc, out, _ = self._run_vmmgr(["showvminfo", instance], timeout=8.0)
        if rc != 0 or not out:
            return None

        def _extract(pattern: str, default: str = "unknown") -> str:
            m = re.search(pattern, out, re.IGNORECASE | re.MULTILINE)
            return m.group(1).strip() if m else default

        paravirt = _extract(r"^Paravirt\.\s*Provider:\s*(.+)$")
        eff_pv = _extract(r"^Effective Paravirt\.\s*Prov\.:\s*(.+)$")
        large_pg = _extract(r"^Large Pages:\s*(.+)$")
        nested_pg = _extract(r"^Nested Paging:\s*(.+)$")
        cpus_s = _extract(r"^Number of CPUs:\s*(\d+)$", "4")
        vram_s = _extract(r"^VRAM size:\s*(\d+)MB$", "12")

        spec_ctrl: Optional[bool] = None
        bstk = self.bstk_path(instance)
        if bstk.exists():
            txt = bstk.read_text(encoding="utf-8", errors="replace")
            if '<SpecCtrl enabled="true"/>' in txt:
                spec_ctrl = True
            elif '<SpecCtrl enabled="false"/>' in txt or "<SpecCtrl" not in txt:
                spec_ctrl = False

        return VmHypervisorStatus(
            instance=instance,
            paravirt_provider=paravirt,
            effective_paravirt=eff_pv,
            spec_ctrl_xml=spec_ctrl,
            large_pages=large_pg,
            nested_paging=nested_pg,
            cpus=int(cpus_s),
            vram_mb=int(vram_s),
        )

    def backup_bstk(self, instance: str, tag: str = "vm") -> Optional[Path]:
        bstk = self.bstk_path(instance)
        if not bstk.exists():
            return None
        orig = self.backup_dir / f"{instance}.bstk.ORIGINAL.bak"
        if not orig.exists():
            shutil.copy2(bstk, orig)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.backup_dir / f"{instance}.bstk.{tag}_{ts}.bak"
        shutil.copy2(bstk, dest)
        return dest

    def restore_bstk(self, instance: str) -> Tuple[bool, str]:
        orig = self.backup_dir / f"{instance}.bstk.ORIGINAL.bak"
        bstk = self.bstk_path(instance)
        if not orig.exists():
            return False, f"Belum ada backup ORIGINAL untuk {instance}.bstk."
        self.stop_emulator_cleanly()
        shutil.copy2(orig, bstk)
        return True, f"Berhasil restore {instance}.bstk dari {orig.name}"

    def stop_emulator_cleanly(self) -> None:
        subprocess.run(
            ["taskkill", "/F", "/IM", "HD-Player.exe"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
        )
        # Wait briefly for VirtualBox session lock to release
        time.sleep(1.5)

    def launch_emulator(self, instance: str) -> Tuple[bool, str]:
        if not self.player_exe.exists():
            return False, f"HD-Player.exe tidak ditemukan di {self.player_exe}"
        subprocess.Popen(
            [str(self.player_exe), "--instance", instance],
            creationflags=0x00000008,  # DETACHED_PROCESS
        )
        return True, f"MSI App Player ({instance}) dijalankan ulang."

    def apply_deep_vm_patch(
        self,
        instance: str,
        disable_spec_ctrl: bool = True,
        enable_paravirt_kvm: bool = True,
        enable_vpid_ux: bool = True,
        disable_hpet: bool = True,
        stop_if_running: bool = True,
        relaunch_after: bool = True,
    ) -> Tuple[bool, List[str]]:
        """Applies low-latency VirtualBox VM hypervisor flags via BstkVMMgr.exe."""
        logs: List[str] = []
        if stop_if_running:
            logs.append("Menghentikan HD-Player.exe agar sesi VirtualBox bebas lock...")
            self.stop_emulator_cleanly()

        bak = self.backup_bstk(instance, tag="deepvm")
        if bak:
            logs.append(f"Backup VM dibuat: {bak.name}")

        args = ["modifyvm", instance]
        if disable_spec_ctrl:
            args.extend(["--spec-ctrl=off", "--ibpb-on-vm-entry=off"])
        if enable_paravirt_kvm:
            args.append("--paravirt-provider=kvm")
        if enable_vpid_ux:
            args.extend(["--vtx-vpid=on", "--vtx-ux=on", "--large-pages=on", "--nested-paging=on"])
        if disable_hpet:
            args.append("--hpet=off")

        rc, out, err = self._run_vmmgr(args, timeout=15.0)
        if rc != 0:
            # Retry with minimal universally supported flag set if a specific flag is rejected
            logs.append(f"Batch modifyvm gagal ({err or out}), mencoba per-flag...")
            single_flags = []
            if disable_spec_ctrl:
                single_flags.extend(["--spec-ctrl=off", "--ibpb-on-vm-entry=off"])
            if enable_paravirt_kvm:
                single_flags.append("--paravirt-provider=kvm")
            if enable_vpid_ux:
                single_flags.extend(["--vtx-vpid=on", "--vtx-ux=on"])
            if disable_hpet:
                single_flags.append("--hpet=off")

            any_ok = False
            for fl in single_flags:
                r1, _, e1 = self._run_vmmgr(["modifyvm", instance, fl], timeout=10.0)
                if r1 == 0:
                    any_ok = True
                    logs.append(f"  ✓ {fl}")
                else:
                    logs.append(f"  ✗ {fl} ({e1.splitlines()[0] if e1 else 'unsupported'})")
            if not any_ok:
                return False, logs
        else:
            logs.append(
                "VM Hypervisor patched: "
                + ", ".join(a for a in args[2:])
            )

        if relaunch_after:
            ok_l, msg_l = self.launch_emulator(instance)
            logs.append(msg_l)

        return True, logs

    def force_hd_player_dedicated_gpu(self) -> Tuple[bool, str]:
        """Sets Windows DirectX GPU preference strictly for HD-Player.exe -> High Performance (RTX)."""
        exe_str = str(self.player_exe)
        reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, exe_str, 0, winreg.REG_SZ, "GpuPreference=2;")
            return True, f"Windows GPU Preference untuk HD-Player.exe diset ke High Performance (GpuPreference=2)."
        except Exception as exc:
            return False, f"Gagal set GPU Preference: {exc}"

    def clear_hd_player_gpu_preference(self) -> Tuple[bool, str]:
        """Removes the custom DirectX GPU preference entry for HD-Player.exe."""
        exe_str = str(self.player_exe)
        reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, exe_str)
            return True, "Windows GPU Preference untuk HD-Player.exe dihapus (kembali default)."
        except FileNotFoundError:
            return True, "Windows GPU Preference sudah default."
        except Exception as exc:
            return False, f"Gagal hapus GPU Preference: {exc}"


def query_nvidia_gpu_status() -> Optional[NvidiaGpuStatus]:
    """Queries live RTX/NVIDIA GPU clock, P-state, and utilization (read-only)."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,clocks.gr,temperature.gpu,power.draw,pstate",
                "--format=csv,noheader,nounits",
            ],
            capture_output=False,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=3,
            text=True,
        ).strip()
        if not out:
            return None
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 6:
            return None
        return NvidiaGpuStatus(
            name=parts[0],
            util_gpu_pct=int(float(parts[1])),
            clock_mhz=int(float(parts[2])),
            temp_c=int(float(parts[3])),
            power_w=round(float(parts[4]), 1),
            pstate=parts[5],
        )
    except Exception:
        return None


def open_nvidia_control_panel() -> Tuple[bool, str]:
    """Opens NVIDIA Control Panel so user can set Prefer Maximum Performance for HD-Player.exe."""
    candidates = [
        Path(r"C:\Program Files\NVIDIA Corporation\Control Panel Client\nvcplui.exe"),
    ]
    for c in candidates:
        if c.exists():
            subprocess.Popen([str(c)], creationflags=0x00000008)
            return True, "NVIDIA Control Panel dibuka."
    # Windows Store UWP NVIDIA Control Panel fallback
    try:
        subprocess.Popen(
            ["explorer.exe", "shell:AppsFolder\\NVIDIACorp.NVIDIAControlPanel_56jybvy8sckqj!NVIDIACorp.NVIDIAControlPanel"],
            creationflags=CREATE_NO_WINDOW,
        )
        return True, "NVIDIA Control Panel (UWP) dibuka."
    except Exception as exc:
        return False, f"Gagal buka NVIDIA Control Panel: {exc}"
