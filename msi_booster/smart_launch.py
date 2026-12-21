"""One-Click Smart Launcher for MSI App Player (v1.2).

Flow:
1. If HD-Player.exe is NOT running: applies SpecCtrl=OFF & FMA CPU ISA to VM, then launches Pie64.
2. Waits cleanly for Android boot_completed via HD-Adb.exe.
3. Pins HD-Player.exe to Hybrid P-Cores (0x0FFF, Zero E-Cores) + High Priority.
4. Applies live bst.max_fps=999, SurfaceFlinger low-latency, guest Linux kernel tuning, and bloat cleanup.
5. Exits immediately with ZERO extra background process left running while you play!
"""

from __future__ import annotations

import sys
import time

from .adb_engine import AdbEngine
from .config_engine import BlueStacksConfig
from .cpu_pinner import HIGH_PRIORITY_CLASS, detect_cpu_topology, find_emulator_processes, pin_emulator_processes
from .vm_engine import VmEngine


def smart_launch(instance: str = "Pie64", target_fps: int = 300) -> int:
    print(f"=== MSI App Player Smart Booster Launcher ({instance}) ===")
    cfg = BlueStacksConfig()
    vm = VmEngine()
    topo = detect_cpu_topology()

    adb_port = 5555
    for inst in cfg.list_instances():
        if inst.name == instance:
            adb_port = inst.adb_port
            if inst.max_fps > 240:
                target_fps = inst.max_fps
            break

    running = find_emulator_processes(("HD-Player.exe",))
    if not running:
        print("[1/4] Memastikan VM SpecCtrl=OFF & GPU RTX aktif sebelum boot...")
        vm.force_hd_player_dedicated_gpu()
        vm._run_vmmgr(["modifyvm", instance, "--spec-ctrl=off", "--ibpb-on-vm-entry=off"], timeout=8.0)
        ok_l, msg_l = vm.launch_emulator(instance)
        print(f"      {msg_l}")
        if not ok_l:
            return 1
    else:
        print(f"[1/4] HD-Player.exe sudah berjalan (PID {running[0].pid}).")

    print(f"[2/4] Menunggu Android ({instance} / ADB:{adb_port}) siap...")
    adb = AdbEngine(adb_port)
    booted = False
    for i in range(30):
        ok, _ = adb.connect()
        if ok:
            rc, out, _ = adb.shell("getprop sys.boot_completed", timeout=3.0)
            if rc == 0 and out.strip() == "1":
                booted = True
                break
        time.sleep(1.5)

    print("[3/4] Mengunci HD-Player.exe ke P-Core Only (0x0FFF) + High Priority...")
    for name, pid, ok, detail in pin_emulator_processes(topo.p_all_threads_mask, HIGH_PRIORITY_CLASS):
        print(f"      {name} (PID {pid}): {detail}")

    if booted:
        print("[4/4] Menerapkan live FPS unlock, kernel tuning & bersihkan background Android...")
        _, m1 = adb.set_live_max_fps(target_fps)
        _, m2 = adb.tune_surfaceflinger_latency(True)
        _, m3 = adb.tune_guest_kernel_vm()
        _, m4, _ = adb.strip_guest_bloat(True)
        print(f"      {m1}")
        print(f"      {m2}")
        print(f"      {m3}")
        print(f"      {m4}")
        print("\nSELESAI! Jendela ini akan menutup otomatis (0 proses tambahan saat main).")
        time.sleep(2.0)
        return 0
    else:
        print("[!] Timeout menunggu ADB, coba buka ShotBoost setelah Android selesai boot.")
        time.sleep(3.0)
        return 2


if __name__ == "__main__":
    inst_arg = sys.argv[1] if len(sys.argv) > 1 else "Pie64"
    sys.exit(smart_launch(inst_arg))
