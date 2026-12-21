# ShotBoost (v2.0.0)

Console optimasi khusus **MSI App Player (BlueStacks 5 OEM)** untuk membuka batas 240 FPS secara nyata, melakukan Hybrid CPU P-Core pinning, memangkas bloatware Android secara permanen (reversible), dan memantau suhu/clock CPU tanpa tweak Windows placebo. **100% aman untuk Free Fire** (0 DLL injection, 0 fake FPS multiplier, 0 edit memory/APK game).

## Benchmark Nyata (Before vs After)
Diukur langsung dari timestamp asli **Android SurfaceFlinger (`frameReadyTime`, read-only)** pada HP Victus 16 (i7-12700H + RTX 3060, Free Fire `armeabi-v7a`, MSI App Player 5 `Pie64`):

| Metrik (Real SurfaceFlinger) | BEFORE (Stock MSI) | AFTER (ShotBoost) | Selisih Nyata |
|---|---:|---:|---:|
| **AVG FPS (Real)** | **98 FPS** | **120 FPS** | **+22 FPS (+22.4%)** |
| **1% LOW FPS (Anti-Drop)** | **36 FPS** | **45 FPS** | **+9 FPS (+25.0%)** |
| **Frame Time** | **10.2 ms** | **8.3 ms** | **-1.9 ms (-18.6%)** |
| **Active FPS Cap** | **240 FPS** | **360 FPS** | **Unlocked (>240 FPS)** |

## Cara Menjalankan
- **Standalone EXE:** Double-click **`ShotBoost.exe`** (bisa langsung di-download dari GitHub Releases, tidak perlu install Python).
- **1-Click Smart Launch (buka MSI + boost otomatis lalu tutup sendiri):** Double-click **`Play_MSI_Boosted.bat`**.
- **Dari Source Python:**
  ```powershell
  pip install -r requirements.txt
  python run_msi_booster.pyw
  ```

## Fitur Utama
1. **Overview & Thermal Ring Gauge:** Monitoring CPU load, clock GHz, suhu CPU (°C), RAM, Telemetry Pulse (switch `CPU / RAM` dan `Real FPS`), serta tombol 1-klik **`Boost Engine`**, **`Smart Launch`**, dan **`Restore All`**.
2. **FPS & Engine (`bluestacks.conf`):** Buka cap >240 FPS (`300 / 360 / 480 / 999 FPS`) via config + live `bst.max_fps`, matikan IMGD, `mem_dedup`, iklan/telemetry, dan auto-backup/restore.
3. **CPU & VM Core:** Peta visual P-Core vs E-Core, P-Core pinning (`0x0FFF`) + High Priority, 1ms Timer Resolution, VirtualBox `SpecCtrl=OFF` + `KVM`, dan shortcut NVIDIA RTX Control Panel.
4. **Android Guest:** Detektor ABI Free Fire, pembersih bloat + Linux kernel tuning, **Deep Debloat Permanen (17 App)** + AppOps background silencer, dan tombol **Restore 17 App**.
5. **Live FPS & Log:** Pembaca timestamp SurfaceFlinger asli (read-only) + Activity Log transparan.
