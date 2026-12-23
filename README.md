# NitroCore

**Console optimasi dan diagnostik untuk MSI App Player (BlueStacks 5 OEM) di Windows.**  
Fokus pada konfigurasi engine emulator, penjadwalan proses `HD-Player.exe`, flag VM VirtualBox, dan pembersihan background Android guest (bukan skrip debloat Windows menyeluruh, tanpa DLL injection, dan tanpa fake FPS multiplier).

![Version](https://img.shields.io/badge/version-5.2.0-22D3EE?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-1E293B?style=flat-square)
![Method](https://img.shields.io/badge/Method-No%20DLL%20Injection-10B981?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-64748B?style=flat-square)

---

## Apa yang Dilakukan NitroCore?

Alih-alih menjalankan tweak Windows umum atau menyuntikkan DLL untuk mengalikan angka counter FPS secara palsu, NitroCore hanya mengubah pengaturan di 4 lapisan emulator:

1. **Konfigurasi Engine & Cap FPS (`bluestacks.conf` + `bst.max_fps`):**
   - Mengubah batas slider 240 FPS bawaan MSI App Player di `bluestacks.conf` dan property `bst.max_fps` Android (pilihan `240 / 300 / 360 / 480 / 999`).
   - Mematikan overhead internal emulator yang tidak dipakai pemain keymap manual: `Image Detection (IMGD)`, `mem_dedup`, iklan/BlueStacksX/Discord/telemetry host, gamepad polling, serta mengurangi logging `Player.log` ke error saja (`*:E`).
2. **Penjadwalan Proses & Thread `HD-Player.exe` (Win32 API Standar):**
   - Mendeteksi P-Core vs E-Core pada CPU Intel Hybrid lewat `GetLogicalProcessorInformationEx`, mengatur `SetProcessAffinityMask` (P-Core only `0x0FFF`) dan `SetPriorityClass` khusus untuk `HD-Player.exe`.
   - **Smart Per-Thread P-Core Spreading:** Membaca beban CPU per-thread (`GetThreadTimes`, 0 baca/tulis memory) lalu menyebar thread vCPU/render terberat 1-ke-1 ke P-Core fisik berbeda (`SetThreadIdealProcessor`) agar tidak saling berebut cache L1/L2.
   - **Disable Windows 11 EcoQoS (`ProcessPowerThrottling` OFF):** Mencegah Windows 11 menurunkan kecepatan daya pada `HD-Player.exe` & `BstkSVC.exe`.
   - Opsi `1ms Timer Resolution` (`timeBeginPeriod(1)`) selama aplikasi terbuka, dan pengaturan `DirectX\UserGpuPreferences` khusus untuk `HD-Player.exe` agar memakai GPU dedicated.
3. **Pengaturan VM VirtualBox (`BstkVMMgr.exe`):**
   - Menonaktifkan `SpecCtrl` dan `IBPB-on-VM-Entry` (dengan backup `Pie64.bstk.ORIGINAL.bak`), serta opsi `Paravirt KVM` dan `VT-x VPID + HPET Off`.
   - Catatan: MSI App Player terkadang mereset flag `SpecCtrl` jika di-restart manual, sehingga fitur **`Smart Launch MSI`** menerapkannya ulang tepat sebelum boot.
4. **Pembersihan Android Guest, ART & Resolusi (via `HD-Adb.exe` resmi):**
   - Menonaktifkan sementara/permanen (dapat dikembalikan kapan saja lewat **`Restore Semua Paket`**) 17 aplikasi bloatware Android non-esensial (seperti Gmail, Calendar/Contacts Sync, Play Games, Now.gg Billing, Print Spooler, Traceur) serta membatasi background wakeup Play Store/Chrome lewat `appops`.
   - **Fixed Performance Mode & Thermal Override:** Mengaktifkan `cmd power set-fixed-performance-mode-enabled true` dan `cmd thermalservice override-status 0`.
   - **ART Speed-Profile Compile:** Menjalankan kompilasi cache Dalvik resmi Android (`cmd package compile -m speed-profile -f`) untuk mengurangi stutter JIT tanpa menyentuh APK/OBB game.
   - **Display Resolution (Framebuffer Safe):** Mengubah `fb_width`, `fb_height`, dan `dpi` asli di `bluestacks.conf` (`Stock / 1080p / 900p / 720p`) + restart MSI otomatis (disertai tombol **Fix Layar Kotak** untuk membersihkan override `wm size`) agar rasio 16:9 dan keymap selalu akurat.
   - Menyesuaikan parameter OS/kernel Android (`swappiness`, `dirty_ratio`, `vfs_cache_pressure`, `sched_rt_runtime_us`, `debug.sf.latch_unsignaled`, animasi UI Android `0.0x`).

---

## Batasan Jujur (Apa yang TIDAK Bisa Dilakukan NitroCore)

Supaya ekspektasi realistis dan tidak terasa clickbait:
- **Tidak otomatis membuat in-game menjadi 240 atau 300+ FPS.** Melepas cap 240 FPS hanya menghilangkan limit dari sisi emulator (biasanya terlihat di menu/lobby ringan atau pada PC desktop dengan single-core CPU sangat cepat). FPS asli di dalam match tetap dibatasi oleh kemampuan single-core CPU dan arsitektur game.
- **Tidak bisa mengubah game ARM (`armeabi-v7a` / `arm64-v8a`) menjadi native `x86`.** Translasi ARM tetap dilakukan oleh Houdini (`libnb.so`) bawaan emulator.
- **Tidak bisa memperbaiki thermal throttling fisik.** Jika laptop kepanasan (suhu CPU >= 85 C dan clock turun jauh dari boost normalnya), pembersihan kipas dan repaste tetap jauh lebih berpengaruh dibanding optimasi software apa pun.
- **Tidak ada manipulasi angka FPS.** Grafik Live FPS membaca langsung timestamp `frameReadyTime` milik Android SurfaceFlinger secara read-only.

---

## Prinsip Keamanan & Transparansi

- **0 DLL Injection, 0 Hook, 0 Baca/Tulis Memory Game.**
- **0 Modifikasi APK, OBB, atau data game (`com.dts.freefireth` / `com.dts.freefiremax`).**
- **0 Aplikasi atau Daemon Diinstal ke Android** (hanya memanggil `HD-Adb.exe` bawaan MSI App Player).
- Free Fire, Google Play Services (`gms`/`gsf`), dan Play Store tidak pernah dihapus atau dinonaktifkan.
- `NitroCore.exe` boleh ditutup total sebelum mulai match agar tidak ada proses tambahan yang berjalan.
- *Disclaimer:* Beberapa fitur live (`bst.max_fps`, tuning kernel, dan debloat permanen) memanfaatkan **Root Access** bawaan MSI App Player. Karena kebijakan anti-cheat game sepenuhnya wewenang developer game dan dapat berubah sewaktu-waktu, segala risiko penggunaan tetap menjadi tanggung jawab pengguna.

---

## Contoh Hasil Pengujian (Before vs After)

Contoh pengukuran pada satu perangkat uji: **HP Victus 16** (Intel Core i7-12700H + RTX 3060 Laptop, Free Fire `armeabi-v7a`, MSI App Player 5 `Pie64`), dibaca langsung dari timestamp `frameReadyTime` Android SurfaceFlinger selama 60 detik:

| Metrik (SurfaceFlinger Read-Only) | BEFORE (Stock MSI) | AFTER (NitroCore) | Selisih pada Perangkat Uji |
|---|---:|---:|---:|
| **AVG FPS** | 98 FPS | 120 FPS | +22 FPS (+22.4%) |
| **1% LOW FPS** | 36 FPS | 45 FPS | +9 FPS (+25.0%) |
| **Frame Time** | 10.2 ms | 8.3 ms | -1.9 ms |
| **Cap `bst.max_fps`** | 240 | 360 | Limit slider dilepas |

*Catatan: Hasil di setiap komputer pasti berbeda tergantung spesifikasi CPU, suhu/thermal throttling, jumlah background app awal, versi emulator, dan skenario in-game. Angka di atas adalah dokumentasi satu perangkat uji, bukan jaminan kenaikan yang sama di semua PC.*

---

## Fitur per Tab (v5.1 Finex Void Console)

1. **Dashboard:** Header kapsul mengambang (`Dashboard`, `Engine`, `Hardware`, `Android`, `Telemetry`), status pill `Online / Standby`, kokpit 3 kolom dengan **Speedometer Cyan Arc 270 derajat**, 3 kartu sparkline (`FPS / CPU`, `HOST MEMORY`, `FRAME / TEMP`), tombol full-pill (`Boost Engine Live`, `Smart Launch`, `LIVE FPS PROBE`, `Restore All`), Quick FPS Cap (`240` sampai `999`), serta grafik interaktif hover crosshair.
2. **Engine:** Toggle optimasi aman `bluestacks.conf`, pilihan `Renderer` (`Vulkan / OpenGL / DirectX`), `ASTC`, `vCPU`, `RAM VM`, serta tombol simpan & restart MSI otomatis dengan auto-backup (`backups/bluestacks.conf.ORIGINAL.bak`).
3. **Hardware:** Peta visual Intel Hybrid CPU (P-Core vs E-Core), preset affinity & prioritas `HD-Player.exe`, **Smart Per-Thread P-Core Spread**, **Disable Windows 11 EcoQoS**, `1ms Timer Resolution`, `Auto-Guard 3s`, patch VirtualBox VM (`SpecCtrl OFF`, backup `Pie64.bstk.ORIGINAL.bak`), dan shortcut NVIDIA Control Panel.
4. **Android:** Indikator status **ADB + Root live**, detektor ABI Free Fire / Free Fire MAX, **Debloat Permanen (17 Paket, otomatis jalan via Root maupun ADB Shell non-root)**, **Strip RAM**, tombol 1-klik **Aktifkan Root + Restart**, **Restore Paket**, **Display Resolution (Framebuffer Safe + Fix Layar Kotak)**, **Fixed Performance & Thermal Override**, **ART Speed-Profile Compile**, serta tuning SurfaceFlinger dan kernel Linux guest.
5. **Telemetry:** Monitor FPS read-only SurfaceFlinger (`AVG FPS`, `1% LOW FPS`, `FRAME TIME`, `ACTIVE CAP`) dengan hover crosshair dan Activity Log lengkap.

---

## Cara Download & Install

### Opsi 1: Pakai `NitroCore.exe` (Standalone)
1. Buka halaman **[Releases](https://github.com/Prams43/NitroCore/releases)**.
2. Download **`NitroCore.exe`**.
3. Simpan di folder pilihan kamu (misalnya `D:\NitroCore\`) lalu double-click **`NitroCore.exe`**. Folder `backups/` otomatis dibuat di sebelah file `.exe`.

### Opsi 2: Jalankan dari Source Code Python
Membutuhkan **Python 3.10+** (dengan `tkinter`):
```powershell
git clone https://github.com/Prams43/NitroCore.git
cd NitroCore
pip install -r requirements.txt
python run_msi_booster.pyw
```

### Opsi 3: Build `NitroCore.exe` Sendiri
```powershell
pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --windowed --name NitroCore --icon NitroCore.ico --add-data "NitroCore.ico;." --add-data "NitroCore_logo.png;." --add-data "msi_booster\fonts;msi_booster\fonts" --exclude-module numpy --exclude-module setuptools --exclude-module pkg_resources --exclude-module unittest --exclude-module pydoc --distpath . run_msi_booster.pyw
```

---

## Prasyarat di MSI App Player

1. **Settings > Advanced > Android Debug Bridge (ADB):** **ON**
2. **Root Access** pada instance (misalnya `Pie64`): **ON** *(opsional, tetapi diperlukan untuk live `bst.max_fps`, tuning kernel Linux Android, dan debloat permanen)*.

---

## Langkah-Langkah Pemakaian

### A. Pemakaian Pertama Kali
1. Buka **MSI App Player** sampai masuk Home Android.
2. Buka **`NitroCore.exe`** dan pastikan status pill di kanan atas terbaca **`Online`**.
3. Tab **Android** -> klik **`Debloat Permanen (17 Paket)`**.
4. Tab **Engine**:
   - Pilih contoh setelan stabil untuk GPU NVIDIA RTX + CPU 6 P-Core: `Renderer = Vulkan`, `ASTC = Disabled`, `vCPU = 6 Core`, `RAM VM = 8 GB`.
   - Klik **`Simpan Konfigurasi`**.
5. Tab **Hardware** -> klik **`Patch VM & Launch`** (MSI App Player akan restart otomatis dengan `SpecCtrl OFF`).
6. Setelah masuk Home Android, buka tab **Dashboard** -> pilih target FPS (`300` atau `360`) -> klik **`Boost Engine Live`** -> tunggu selesai -> **tutup `NitroCore.exe`** lalu mulai main.

### B. Pemakaian Harian
- **Lewat GUI:** Buka `NitroCore.exe` -> tab **Dashboard** -> klik **`Smart Launch`** -> tunggu selesai -> tutup `NitroCore.exe` dan langsung main.
- **Lewat Batch Launcher (jika pakai source):** Double-click **`Play_MSI_Boosted.bat`** (otomatis menjalankan MSI App Player, menerapkan boost live, lalu menutup sendiri).

### C. Pengaturan Tambahan NVIDIA Control Panel (Untuk GPU NVIDIA)
Di **NVIDIA Control Panel > Manage 3D Settings > Program Settings > Add `HD-Player.exe`**:
- **Power management mode:** `Prefer maximum performance`
- **Threaded optimization:** `On`
- **Vertical sync:** `Off`
- **Low Latency Mode:** `Off` *(mode Ultra pada emulator sering menurunkan FPS ke ~60)*

### D. Mengembalikan Semua Pengaturan ke Default (Stock)
1. Pastikan **MSI App Player sedang menyala** (agar ADB dapat mengaktifkan kembali 17 paket Android).
2. Buka **`NitroCore.exe`** -> tab **Dashboard** (kartu status kiri bawah) -> klik **`Restore All (Stock)`** -> pilih **Yes**.
3. Semua paket Android, aturan AppOps, animasi `1.0x`, `bluestacks.conf`, `Pie64.bstk`, dan registry GPU Preference akan dikembalikan ke kondisi semula.

---

## Catatan Troubleshooting

- **GPU NVIDIA RTX + `ASTC Decode`:** Gunakan **`Disabled`**. GPU desktop/laptop NVIDIA tidak memiliki decoder hardware ASTC khusus, sehingga opsi `Hardware` dapat memicu stutter/drop FPS.
- **Jangan klik Save di menu Settings > Performance > FPS bawaan MSI App Player** setelah mengubah `max_fps` di atas 240, karena slider bawaan MSI hanya sampai 240 dan akan menimpa balik nilai config.
- **Suhu CPU tinggi di Telemetry Dock (>= 85 C):** Jika clock CPU turun di bawah 3.0 GHz saat main, berarti laptop terkena thermal throttling fisik; prioritaskan mode kipas Max, sirkulasi udara bawah laptop, atau pembersihan kipas/repaste.

---

## Lisensi

Dirilis di bawah lisensi [MIT](LICENSE). Proyek independen, tidak berafiliasi dengan MSI, BlueStacks, maupun Garena.
