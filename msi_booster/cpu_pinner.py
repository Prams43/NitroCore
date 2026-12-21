"""Windows Hybrid CPU (P-Core / E-Core) detector & emulator process pinner.

Uses 100% standard Win32 OS scheduling APIs (identical to Task Manager):
- GetLogicalProcessorInformationEx (detects P-Cores vs E-Cores via EfficiencyClass)
- SetProcessAffinityMask / SetPriorityClass on HD-Player.exe
- Zero DLL injection, zero hooking, zero memory read/write.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
from ctypes import wintypes
from dataclasses import dataclass
from typing import List, Optional, Tuple


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_INFORMATION = 0x0200
PROCESS_VM_READ = 0x0010

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

NORMAL_PRIORITY_CLASS = 0x00000020
ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
HIGH_PRIORITY_CLASS = 0x00000080

PRIORITY_LABELS = {
    NORMAL_PRIORITY_CLASS: "Normal",
    ABOVE_NORMAL_PRIORITY_CLASS: "Above Normal",
    HIGH_PRIORITY_CLASS: "High",
}

RelationProcessorCore = 0
ERROR_INSUFFICIENT_BUFFER = 122


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class GROUP_AFFINITY(ctypes.Structure):
    _fields_ = [
        ("Mask", ctypes.c_size_t),
        ("Group", wintypes.WORD),
        ("Reserved", wintypes.WORD * 3),
    ]


class PROCESSOR_RELATIONSHIP(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.BYTE),
        ("EfficiencyClass", wintypes.BYTE),
        ("Reserved", wintypes.BYTE * 20),
        ("GroupCount", wintypes.WORD),
        ("GroupMask", GROUP_AFFINITY * 1),
    ]


class SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX_HEADER(ctypes.Structure):
    _fields_ = [
        ("Relationship", wintypes.DWORD),
        ("Size", wintypes.DWORD),
    ]


@dataclass
class CpuTopology:
    cpu_name: str
    logical_count: int
    physical_core_count: int
    is_hybrid: bool
    p_core_count: int
    p_thread_count: int
    e_core_count: int
    e_thread_count: int
    all_mask: int
    p_all_threads_mask: int
    p_physical_only_mask: int
    e_cores_mask: int


@dataclass
class EmulatorProcessInfo:
    name: str
    pid: int
    threads: int
    ram_mb: float
    affinity_mask: Optional[int]
    priority_label: str


def _get_cpu_brand_name() -> str:
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
            creationflags=0x08000000,
            timeout=4,
            text=True,
        ).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    return os.environ.get("PROCESSOR_IDENTIFIER", "x64 CPU")


def detect_cpu_topology() -> CpuTopology:
    """Detects physical cores, P-Cores, and E-Cores using Win32 EfficiencyClass."""
    logical_count = os.cpu_count() or 8
    all_mask = (1 << min(logical_count, 64)) - 1

    buf_len = wintypes.DWORD(0)
    kernel32.GetLogicalProcessorInformationEx(RelationProcessorCore, None, ctypes.byref(buf_len))
    cores: List[Tuple[int, int]] = []  # (efficiency_class, bitmask)

    if buf_len.value > 0:
        buf = (ctypes.c_ubyte * buf_len.value)()
        ok = kernel32.GetLogicalProcessorInformationEx(
            RelationProcessorCore, ctypes.byref(buf), ctypes.byref(buf_len)
        )
        if ok:
            offset = 0
            base_addr = ctypes.addressof(buf)
            while offset < buf_len.value:
                hdr = SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX_HEADER.from_address(base_addr + offset)
                if hdr.Size == 0:
                    break
                if hdr.Relationship == RelationProcessorCore:
                    rel = PROCESSOR_RELATIONSHIP.from_address(base_addr + offset + 8)
                    mask = int(rel.GroupMask[0].Mask)
                    eff = int(rel.EfficiencyClass)
                    cores.append((eff, mask))
                offset += hdr.Size

    if not cores:
        return CpuTopology(
            cpu_name=_get_cpu_brand_name(),
            logical_count=logical_count,
            physical_core_count=max(1, logical_count // 2),
            is_hybrid=False,
            p_core_count=max(1, logical_count // 2),
            p_thread_count=logical_count,
            e_core_count=0,
            e_thread_count=0,
            all_mask=all_mask,
            p_all_threads_mask=all_mask,
            p_physical_only_mask=all_mask,
            e_cores_mask=0,
        )

    eff_classes = sorted({eff for eff, _ in cores})
    is_hybrid = len(eff_classes) > 1
    max_eff = eff_classes[-1]

    p_all_mask = 0
    p_phys_mask = 0
    e_mask = 0
    p_cores = 0
    e_cores = 0

    for eff, mask in cores:
        if not is_hybrid or eff == max_eff:
            p_cores += 1
            p_all_mask |= mask
            # Lowest set bit = primary hardware thread of that physical P-core
            lowest_bit = mask & -mask
            p_phys_mask |= lowest_bit
        else:
            e_cores += 1
            e_mask |= mask

    return CpuTopology(
        cpu_name=_get_cpu_brand_name(),
        logical_count=logical_count,
        physical_core_count=len(cores),
        is_hybrid=is_hybrid,
        p_core_count=p_cores,
        p_thread_count=bin(p_all_mask).count("1"),
        e_core_count=e_cores,
        e_thread_count=bin(e_mask).count("1"),
        all_mask=all_mask,
        p_all_threads_mask=p_all_mask or all_mask,
        p_physical_only_mask=p_phys_mask or all_mask,
        e_cores_mask=e_mask,
    )


def find_emulator_processes(target_names: Tuple[str, ...] = ("HD-Player.exe", "BstkSVC.exe")) -> List[EmulatorProcessInfo]:
    """Lists running MSI App Player host processes via Win32 Toolhelp32."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return []

    lower_targets = {n.lower() for n in target_names}
    results: List[EmulatorProcessInfo] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            exe = entry.szExeFile
            if exe.lower() in lower_targets:
                pid = int(entry.th32ProcessID)
                ram_mb = 0.0
                aff_mask: Optional[int] = None
                prio_label = "N/A"
                h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
                if not h:
                    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                if h:
                    try:
                        pmc = PROCESS_MEMORY_COUNTERS()
                        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
                        if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                            ram_mb = pmc.WorkingSetSize / (1024 * 1024)
                        p_aff = ctypes.c_size_t(0)
                        s_aff = ctypes.c_size_t(0)
                        if kernel32.GetProcessAffinityMask(h, ctypes.byref(p_aff), ctypes.byref(s_aff)):
                            aff_mask = int(p_aff.value)
                        prio = kernel32.GetPriorityClass(h)
                        prio_label = PRIORITY_LABELS.get(prio, f"0x{prio:X}" if prio else "N/A")
                    finally:
                        kernel32.CloseHandle(h)

                results.append(
                    EmulatorProcessInfo(
                        name=exe,
                        pid=pid,
                        threads=int(entry.cntThreads),
                        ram_mb=round(ram_mb, 1),
                        affinity_mask=aff_mask,
                        priority_label=prio_label,
                    )
                )
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)

    return results


def pin_emulator_processes(
    affinity_mask: int,
    priority_class: int = HIGH_PRIORITY_CLASS,
    include_service: bool = False,
) -> List[Tuple[str, int, bool, str]]:
    """Sets CPU affinity and priority on HD-Player.exe (standard OS API)."""
    names = ("HD-Player.exe", "BstkSVC.exe") if include_service else ("HD-Player.exe",)
    procs = find_emulator_processes(names)
    outcomes: List[Tuple[str, int, bool, str]] = []

    for proc in procs:
        h = kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, proc.pid)
        if not h:
            err = ctypes.get_last_error()
            outcomes.append((proc.name, proc.pid, False, f"OpenProcess gagal (err={err}, butuh Admin untuk service)"))
            continue
        try:
            ok_aff = bool(kernel32.SetProcessAffinityMask(h, ctypes.c_size_t(affinity_mask)))
            ok_prio = bool(kernel32.SetPriorityClass(h, wintypes.DWORD(priority_class)))
            if ok_aff and ok_prio:
                outcomes.append(
                    (
                        proc.name,
                        proc.pid,
                        True,
                        f"Affinity=0x{affinity_mask:X}, Priority={PRIORITY_LABELS.get(priority_class, priority_class)}",
                    )
                )
            else:
                err = ctypes.get_last_error()
                outcomes.append((proc.name, proc.pid, False, f"aff={ok_aff}, prio={ok_prio} (err={err})"))
        finally:
            kernel32.CloseHandle(h)

    return outcomes


class TimerResolutionGuard:
    """Requests 1ms Windows multimedia timer resolution while active for smoother frame pacing."""

    def __init__(self) -> None:
        self._active = False

    def enable(self) -> bool:
        if not self._active:
            res = winmm.timeBeginPeriod(1)
            self._active = (res == 0)
        return self._active

    def disable(self) -> None:
        if self._active:
            winmm.timeEndPeriod(1)
            self._active = False
