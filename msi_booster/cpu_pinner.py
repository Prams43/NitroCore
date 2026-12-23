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
TH32CS_SNAPTHREAD = 0x00000004
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

THREAD_SET_INFORMATION = 0x0020
THREAD_QUERY_INFORMATION = 0x0040
THREAD_SET_LIMITED_INFORMATION = 0x0400
THREAD_QUERY_LIMITED_INFORMATION = 0x0800
THREAD_PRIORITY_ABOVE_NORMAL = 1
THREAD_PRIORITY_NORMAL = 0

PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
ProcessPowerThrottling = 4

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


class THREADENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ThreadID", wintypes.DWORD),
        ("th32OwnerProcessID", wintypes.DWORD),
        ("tpBasePri", wintypes.LONG),
        ("tpDeltaPri", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
    ]


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


def disable_process_power_throttling(
    target_names: Tuple[str, ...] = ("HD-Player.exe", "BstkSVC.exe"),
    disable_ecoqos: bool = True,
) -> List[Tuple[str, int, bool, str]]:
    """Disables (or restores) Windows 11 EcoQoS Power Throttling on emulator processes.

    Uses standard Win32 SetProcessInformation(ProcessPowerThrottling) and
    SetProcessPriorityBoost. Zero DLL injection, zero memory access.
    """
    procs = find_emulator_processes(target_names)
    outcomes: List[Tuple[str, int, bool, str]] = []
    state = PROCESS_POWER_THROTTLING_STATE(
        Version=PROCESS_POWER_THROTTLING_CURRENT_VERSION,
        ControlMask=PROCESS_POWER_THROTTLING_EXECUTION_SPEED if disable_ecoqos else 0,
        StateMask=0,
    )

    for proc in procs:
        h = kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, proc.pid)
        if not h:
            err = ctypes.get_last_error()
            outcomes.append((proc.name, proc.pid, False, f"OpenProcess gagal (err={err})"))
            continue
        try:
            ok_pt = bool(
                kernel32.SetProcessInformation(
                    h,
                    ctypes.c_int(ProcessPowerThrottling),
                    ctypes.byref(state),
                    ctypes.sizeof(state),
                )
            )
            # bDisablePriorityBoost=False enables Windows dynamic priority boost
            kernel32.SetProcessPriorityBoost(h, wintypes.BOOL(not disable_ecoqos))
            label = "EcoQoS OFF + PriorityBoost ON" if disable_ecoqos else "EcoQoS dikembalikan ke default"
            if ok_pt:
                outcomes.append((proc.name, proc.pid, True, label))
            else:
                err = ctypes.get_last_error()
                outcomes.append((proc.name, proc.pid, False, f"SetProcessInformation gagal (err={err})"))
        finally:
            kernel32.CloseHandle(h)

    return outcomes


def spread_emulator_vcpu_threads(
    topo: CpuTopology,
    target_name: str = "HD-Player.exe",
) -> Tuple[bool, str]:
    """Spreads the hottest EMT/render threads 1-to-1 across physical P-Cores.

    Reads kernel+user CPU time via GetThreadTimes (zero memory access), assigns
    each top active thread its own physical P-Core via SetThreadIdealProcessor +
    THREAD_PRIORITY_ABOVE_NORMAL, and nudges idle helper threads to secondary
    P-Core SMT siblings to reduce L1/L2 cache contention.
    """
    procs = find_emulator_processes((target_name,))
    if not procs:
        return False, f"{target_name} belum berjalan."

    pid = procs[0].pid
    phys_mask = topo.p_physical_only_mask or topo.all_mask
    all_p_mask = topo.p_all_threads_mask or topo.all_mask

    phys_cores = [i for i in range(topo.logical_count) if phys_mask & (1 << i)]
    smt_siblings = [i for i in range(topo.logical_count) if (all_p_mask & (1 << i)) and (i not in phys_cores)]
    if not phys_cores:
        return False, "Tidak ada core target untuk thread spreading."

    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if snap == INVALID_HANDLE_VALUE:
        return False, "CreateToolhelp32Snapshot(THREAD) gagal."

    thread_times: List[Tuple[int, int]] = []  # (cpu_time_100ns, tid)
    try:
        te = THREADENTRY32()
        te.dwSize = ctypes.sizeof(THREADENTRY32)
        ok = kernel32.Thread32First(snap, ctypes.byref(te))
        while ok:
            if te.th32OwnerProcessID == pid:
                tid = int(te.th32ThreadID)
                ht = kernel32.OpenThread(THREAD_QUERY_LIMITED_INFORMATION, False, tid)
                if ht:
                    try:
                        ct, et, kt, ut = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
                        if kernel32.GetThreadTimes(ht, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                            total = (
                                ((kt.dwHighDateTime << 32) | kt.dwLowDateTime)
                                + ((ut.dwHighDateTime << 32) | ut.dwLowDateTime)
                            )
                            thread_times.append((total, tid))
                    finally:
                        kernel32.CloseHandle(ht)
            ok = kernel32.Thread32Next(snap, ctypes.byref(te))
    finally:
        kernel32.CloseHandle(snap)

    if not thread_times:
        return False, "Tidak dapat membaca thread HD-Player.exe."

    thread_times.sort(key=lambda item: item[0], reverse=True)
    hot_count = min(len(phys_cores), len(thread_times))
    assigned_hot = 0
    assigned_bg = 0

    for idx, (_tcpu, tid) in enumerate(thread_times):
        ht = kernel32.OpenThread(THREAD_SET_INFORMATION | THREAD_SET_LIMITED_INFORMATION, False, tid)
        if not ht:
            continue
        try:
            if idx < hot_count:
                core_id = phys_cores[idx]
                kernel32.SetThreadIdealProcessor(ht, wintypes.DWORD(core_id))
                kernel32.SetThreadPriority(ht, ctypes.c_int(THREAD_PRIORITY_ABOVE_NORMAL))
                kernel32.SetThreadPriorityBoost(ht, wintypes.BOOL(False))
                assigned_hot += 1
            elif smt_siblings:
                sib_id = smt_siblings[(idx - hot_count) % len(smt_siblings)]
                kernel32.SetThreadIdealProcessor(ht, wintypes.DWORD(sib_id))
                assigned_bg += 1
        finally:
            kernel32.CloseHandle(ht)

    return (
        assigned_hot > 0,
        f"Smart Thread Spread: {assigned_hot} thread vCPU/render disebar 1-ke-1 ke P-Core fisik {phys_cores[:assigned_hot]} ({assigned_bg} helper -> SMT).",
    )
