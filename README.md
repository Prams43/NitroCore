# ShotBoost

**Console optimasi khusus MSI App Player (BlueStacks 5 OEM) untuk Windows.**  
Fokus 100% pada engine emulator (bukan placebo debloat Windows), tanpa DLL injection, tanpa fake FPS multiplier, dan **aman untuk akun Free Fire**.

![Version](https://img.shields.io/badge/version-2.0.0-38BDF8?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-1E293B?style=flat-square)
![Safety](https://img.shields.io/badge/Free%20Fire-Anti--Cheat%20Safe-10B981?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-64748B?style=flat-square)

---

## Kenapa ShotBoost?

Banyak "booster emulator" hanya menjalankan tweak Windows umum atau bahkan menyuntikkan DLL untuk mengalikan angka counter FPS secara palsu (misalnya 100 FPS asli ditampilkan jadi 200 FPS). **ShotBoost tidak melakukan itu.**

ShotBoost langsung mengoptimalkan 4 lapisan asli MSI App Player:
1. **SurfaceFlinger & Engine Config (`bluestacks.conf`):** Menghapus batas slider 240 FPS bawaan emulator (`bst.max_fps` di SurfaceFlinger bisa diset ke `300 / 360 / 480 / 999`), mematikan `Image Detection (IMGD)`, `mem_dedup`, iklan/telemetry host, dan logging verbose `Player.log`. *(Catatan jujur: fitur ini hanya melepas batas cap 240 FPS dari sisi emulator, misalnya saat di lobby/menu ringan atau di PC desktop kencang. FPS asli di dalam match tetap bergantung pada kekuatan single-core CPU dan arsitektur ARM game, bukan otomatis jadi 300+ FPS di semua PC.)*
2. **Penjadwalan CPU Hybrid (P-Core Pinning):** Mendeteksi otomatis P-Core vs E-Core (Intel Gen 12/13/14) lewat Win32 `GetLogicalProcessorInformationEx` dan mengunci `HD-Player.exe` khusus di P-Core (`0x0FFF`) + `High Priority` agar vCPU tidak pernah loncat ke E-Core.
3. **Hypervisor VirtualBox (`BstkVMMgr.exe`):** Menurunkan latensi VM-Exit dengan menonaktifkan `SpecCtrl` & `IBPB-on-VM-Entry`, mengaktifkan `Paravirt KVM`, serta mengunci preferensi GPU dedicated (RTX) khusus `HD-Player.exe`.
4. **Android Guest Debloat & Kernel Tuning (via `HD-Adb.exe` resmi):** Menonaktifkan permanen (100% reversible) 17 bloatware Android + AppOps background silencer untuk Play Store/Chrome, plus tuning sysctl kernel Linux Android.

---

## Jaminan Keamanan Free Fire (Anti-Cheat Safe)

- **0 DLL Injection, 0 Hook, 0 Baca/Tulis Memory Game**
- **0 Modifikasi APK, OBB, atau file `com.dts.freefireth` / `com.dts.freefiremax`**
- **0 Aplikasi atau Daemon Diinstal ke Android** (murni memakai `HD-Adb.exe` bawaan resmi MSI App Player)
- **Free Fire, Google Play Services (`gms`/`gsf`), dan Play Store masuk daftar terlindungi**
- **Boleh ditutup total** setelah boost sebelum mulai match (0 proses tambahan berjalan saat main)

---

## Hasil Benchmark Nyata (Before vs After)

Diukur langsung dari timestamp asli **Android SurfaceFlinger (`frameReadyTime`, read-only)** pada laptop HP Victus 16 (Intel Core i7-12700H + RTX 3060 Laptop, Free Fire `armeabi-v7a`, MSI App Player 5 `Pie64`):

| Metrik (Real SurfaceFlinger) | BEFORE (Stock MSI) | AFTER (ShotBoost) | Peningkatan Nyata |
|---|---:|---:|---:|
| **AVG FPS (Real)** | **98 FPS** | **120 FPS** | **+22 FPS (+22.4%)** |
| **1% LOW FPS (Anti-Drop)** | **36 FPS** | **45 FPS** | **+9 FPS (+25.0%)** |
| **Frame Time** | **10.2 ms** | **8.3 ms** | **-1.9 ms (-18.6% lebih cepat)** |
| **Active FPS Cap** | **240 FPS** | **360 FPS** | **Unlocked (>240 FPS)** |

---

## Fitur Utama per Halaman

1. **Overview:**
   - Tombol cepat **`Boost Engine`**, **`Smart Launch`**, dan **`Restore All`** (1 klik kembali ke stock).
   - **System & Thermal Ring Gauge:** Menampilkan beban CPU, clock (GHz), suhu CPU (°C) secara live (otomatis berubah merah jika thermal throttling >= 85°C), dan penggunaan RAM.
   - **Telemetry Pulse:** Grafik live yang bisa diganti antara `CPU / RAM` dan `Real FPS` SurfaceFlinger.
   - **Pipeline 6 Nodes:** Status real-time target emulator, cap FPS, P-Core affinity, VM hypervisor, Android guest, dan RTX GPU.
2. **FPS & Engine:**
   - Hapus batas slider 240 FPS emulator (`144 / 240 / 300 / 360 / 480 / 999` di `bluestacks.conf` + live `bst.max_fps`, hasil in-game tetap mengikuti kemampuan CPU) + opsi **Auto-Guard**.
   - Toggle `bluestacks.conf`: matikan IMGD (manual keymap), `mem_dedup`, bloat host, logging verbose, gamepad polling, plus pilihan `vCPU`, `RAM`, `Renderer (vlcn / gl)`, dan `ASTC Decode`.
   - Auto-backup `backups/bluestacks.conf.ORIGINAL.bak` sebelum perubahan pertama.
3. **CPU & VM Core:**
   - Peta visual **P-Core vs E-Core** yang menunjukkan core mana yang sedang terkunci.
   - Pinning `HD-Player.exe` + `1ms Timer Resolution`.
   - Deep VirtualBox Hypervisor (`SpecCtrl OFF`, `Paravirt KVM`, `Restore VM Backup`) dan shortcut **NVIDIA Control Panel**.
4. **Android Guest:**
   - Detektor ABI Free Fire / Free Fire MAX (`armeabi-v7a`, `arm64-v8a`, `x86`).
   - Tombol **`Bersihkan Bloat + Tune Kernel`**, **`Deep Debloat Permanen (17 App)`**, dan **`Restore 17 App Android`**.
5. **Live FPS & Log:**
   - Pembaca FPS asli dari SurfaceFlinger (`AVG FPS`, `1% LOW`, `Frame Time ms`, `Active Cap`) tanpa pengali palsu + Activity Log transparan.

---

## Cara Download & Install

### Opsi 1: Langsung Pakai `ShotBoost.exe` (Paling Mudah)
1. Buka halaman **[Releases](https://github.com/Prams43/ShotBoost/releases)** di repository ini.
2. Download **`ShotBoost.exe`** versi terbaru.
3. Taruh di folder mana saja (misalnya `D:\ShotBoost\`), lalu double-click **`ShotBoost.exe`**. *(Folder `backups/` otomatis dibuat di sebelah file `.exe`.)*

### Opsi 2: Jalankan dari Source Code Python
Pastikan sudah menginstall **Python 3.10+** (beserta `tkinter`):
```powershell
git clone https://github.com/Prams43/ShotBoost.git
cd ShotBoost
pip install -r requirements.txt
python run_msi_booster.pyw
```

### Opsi 3: Build `ShotBoost.exe` Sendiri
```powershell
pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ShotBoost --icon ShotBoost.ico --add-data "ShotBoost.ico;." --exclude-module numpy --exclude-module setuptools --exclude-module pkg_resources --exclude-module unittest --exclude-module pydoc --distpath . run_msi_booster.pyw
```

---

## Prasyarat di MSI App Player

Sebelum mulai, pastikan 2 opsi ini aktif di MSI App Player kamu:
1. **Settings > Advanced > Android Debug Bridge (ADB):** **ON**
2. **Root Access** pada instance (misalnya `Pie64`): **ON** (dibutuhkan untuk mengubah live `bst.max_fps`, tuning kernel Linux Android, dan Deep Debloat permanen).

---

## Langkah-Langkah Pemakaian

### A. Pemakaian Pertama Kali (Cukup Sekali)
1. Buka **MSI App Player** sampai masuk layar Home Android.
2. Buka **`ShotBoost.exe`** dan pastikan status di pojok kanan atas berwarna hijau (`HD-Player PID ... | ADB ROOT`).
3. Masuk tab **Android Guest** -> klik **`Deep Debloat Permanen (17 App)`** -> pilih **Yes**.
4. Masuk tab **FPS & Engine**:
   - Pilih Target FPS **`300`** atau **`360`**.
   - Setting rekomendasi untuk GPU NVIDIA RTX + Intel Hybrid 6 P-Core: `vCPU = 6`, `RAM = 8192`, `Renderer = vlcn`, `ASTC = disabled`, semua 5 toggle **ON**.
   - Klik **`Simpan Config (Auto-Backup)`**.
5. Masuk tab **CPU & VM Core** -> klik **`Patch VM Hypervisor`** (`SpecCtrl=OFF`) -> pilih **Yes**. MSI App Player akan restart otomatis.
6. Setelah MSI App Player masuk Home Android lagi, buka tab **Overview** -> klik **`Boost Engine`** -> tunggu sampai selesai -> **tutup `ShotBoost.exe`** dan langsung main!

### B. Pemakaian Harian (Cuma 1 Klik!)
Kamu tidak perlu membuka MSI App Player manual lalu mengklik banyak menu lagi:
- **Lewat GUI:** Buka `ShotBoost.exe` -> di tab **Overview** klik **`Smart Launch`** -> tunggu ~10 detik sampai selesai -> tutup `ShotBoost.exe` dan langsung main.
- **Lewat Batch Launcher (jika pakai source):** Double-click **`Play_MSI_Boosted.bat`**, otomatis menjalankan MSI App Player + menerapkan semua boost lalu menutup dirinya sendiri.

### C. Setting Tambahan NVIDIA Control Panel (Disarankan untuk GPU NVIDIA)
Di **NVIDIA Control Panel > Manage 3D Settings > Program Settings > Add `HD-Player.exe`**:
- **Power management mode:** `Prefer maximum performance`
- **Threaded optimization:** `On`
- **Vertical sync:** `Off`
- **Low Latency Mode:** `Off` *(jangan pakai Ultra, karena pada emulator bisa memicu drop ke 60 FPS)*

### D. Cara Mengembalikan Semua Setting ke Bawaan Pabrik (Restore 100% Stock)
1. Pastikan **MSI App Player sedang menyala** (agar 17 app Android bisa diaktifkan kembali lewat ADB).
2. Buka **`ShotBoost.exe`** -> di tab **Overview** klik **`Restore All`** -> pilih **Yes**.
3. Seluruh 17 aplikasi Android, aturan AppOps, animasi `1.0x`, `bluestacks.conf`, `Pie64.bstk`, dan registry GPU Preference akan kembali 100% seperti semula.

---

## Troubleshooting & Catatan Penting

- **Kenapa di GPU NVIDIA RTX `ASTC Decode` harus `disabled`?**  
  GPU desktop/laptop NVIDIA tidak memiliki decoder hardware ASTC khusus (fitur itu untuk GPU mobile). Memilih `hardware` di RTX justru memicu fallback/stall dan membuat FPS anjlok.
- **Jangan klik Save di menu Settings > Performance > FPS bawaan MSI App Player** setelah unlock >240 FPS, karena slider bawaan MSI hanya mentok di 240 dan akan menimpa balik `max_fps`. Jika kepencet, cukup klik **`Unlock FPS`** lagi di ShotBoost.
- **Kenapa FPS masih ketahan walau GPU santai (<20%)?**  
  Game Android ARM (`armeabi-v7a` / `arm64-v8a`) di emulator sangat bergantung pada **kecepatan single-core CPU**. Cek Ring Gauge di halaman **Overview**: jika suhu CPU sudah >= 85°C dan clock turun di bawah 3.0 GHz, artinya laptop sedang mengalami **thermal throttling fisik** (perlu bersihkan kipas / repaste / aktifkan mode kipas Max).

---

## Lisensi

Proyek ini dirilis dengan lisensi [MIT](LICENSE). Tidak berafiliasi dengan MSI, BlueStacks, maupun Garena.
