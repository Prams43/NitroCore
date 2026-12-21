"""Lightweight native Win32 system telemetry (CPU %, RAM GB, clock GHz, thermal °C).

Uses direct Win32 ctypes APIs (GetSystemTimes, GlobalMemoryStatusEx) for <0.1ms
CPU/RAM sampling with zero subprocess overhead.
"""

from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes
from dataclasses import dataclass
from typing import Optional, Tuple


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
CREATE_NO_WINDOW = 0x08000000


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _ft_to_int(ft: FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


class CpuLoadSampler:
    """Zero-overhead Win32 GetSystemTimes CPU utilization sampler."""

    def __init__(self) -> None:
        self._prev_idle = 0
        self._prev_kernel = 0
        self._prev_user = 0
        self._initialized = False
        self.sample()

    def sample(self) -> float:
        idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
        if not kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return 0.0
        i, k, u = _ft_to_int(idle), _ft_to_int(kernel), _ft_to_int(user)
        if not self._initialized:
            self._prev_idle, self._prev_kernel, self._prev_user = i, k, u
            self._initialized = True
            return 0.0
        di = i - self._prev_idle
        dk = k - self._prev_kernel
        du = u - self._prev_user
        self._prev_idle, self._prev_kernel, self._prev_user = i, k, u
        total = dk + du
        if total <= 0:
            return 0.0
        busy = max(0.0, min(100.0, ((total - di) / total) * 100.0))
        return round(busy, 1)


def get_ram_usage() -> Tuple[float, float, float]:
    """Returns (used_gb, total_gb, percent)."""
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
        return 0.0, 16.0, 0.0
    total_gb = ms.ullTotalPhys / (1024 ** 3)
    used_gb = (ms.ullTotalPhys - ms.ullAvailPhys) / (1024 ** 3)
    pct = float(ms.dwMemoryLoad)
    return round(used_gb, 1), round(total_gb, 1), pct


@dataclass
class ThermalClockSample:
    freq_ghz: Optional[float]
    temp_c: Optional[int]


def query_cpu_clock_and_temp() -> ThermalClockSample:
    """Reads live CPU frequency (GHz) and ACPI thermal zone (°C) safely."""
    freq_ghz: Optional[float] = None
    temp_c: Optional[int] = None
    try:
        cmd = (
            "$f = (Get-Counter '\\Processor Information(_Total)\\Processor Frequency' -ErrorAction SilentlyContinue).CounterSamples[0].CookedValue; "
            "$t = (Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation -ErrorAction SilentlyContinue | Select-Object -First 1).Temperature; "
            "Write-Output \"$f|$t\""
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", cmd],
            creationflags=CREATE_NO_WINDOW,
            stderr=subprocess.DEVNULL,
            timeout=4,
            text=True,
        ).strip()
        if "|" in out:
            f_s, t_s = out.split("|", 1)
            if f_s.strip():
                val = float(f_s.strip())
                if val > 100:
                    freq_ghz = round(val / 1000.0, 2)
            if t_s.strip():
                t_val = int(float(t_s.strip())) - 273
                if 20 <= t_val <= 120:
                    temp_c = t_val
    except Exception:
        pass
    return ThermalClockSample(freq_ghz=freq_ghz, temp_c=temp_c)
