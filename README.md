# Orbitals PS5-Port (`PPSA99201`)

Experimental opt-in [Native PlayStation UI](docs/native-playstation-ui.md) builds
a controller/menu overlay locally from your own dump. It is disabled by default;
PS5 visual validation and settings callout-line alignment remain pending.

[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Target: PlayStation 5 (RADV NAVI21)](https://img.shields.io/badge/Target-PS5%20Fat%2FSlim%20(RADV%20NAVI21)-00439C.svg)](docs/ps5_vk_caps.json)
[![Format: ShadowMountPlus .ffpkg (UFS2)](https://img.shields.io/badge/Format-ShadowMountPlus%20.ffpkg%20(UFS2)-36c98e.svg)](builder/ffpkg.py)

> Unofficial native static recompilation port of ***Orbitals*** (Nintendo Switch 2) for **PlayStation 5 (Fat / Slim / Pro)** using AArch64→C static recompilation + Vulkan 1.3 (`RADV NAVI21`), built on **[OrbitalsPCRecomp](https://github.com/Dimi-Sama/OrbitalsPCRecomp)** and **SwitchRecomp**. Building the title requires a compatible PS5 homebrew SDK, host tools, and your own legally obtained game files. **This repository contains ZERO game files, keys, pre-translated shaders, or extracted game artwork.**

[Open the Builder and prepare your files](#desktop-builder-quick-start) · [Package the Builder from source](#package-the-builder-from-source)

---

## Performance on PS5

- **Native 1080p & 1440p · Locked `30.00 FPS` (`60.0 FG2X` with 2× optical-flow Frame Generation)** in 1P, cutscenes, and 2P split-screen — verified over a **16-minute continuous 1440p 2-zone session** (`29.83 FPS` native / `59.7 FG2X` avg, GPU `8.60 ms/frame` avg, audio **`100.0%` real-time avg / `96.6%` min**, `3.6 GiB` DMEM free, `0` crashes).
- **Automatic Local AOT Discovery (`PACIASP`/`BTI`/Gaps) + Address-Range PGO (`-O3 -mavx2` + Inline Hardware FMA3/SIMD):** automatically discovers ~36k uncovered AArch64 functions (`~398k` total, `4.30M` entry points) from your local executable, eliminates ~93.6% of interpreter calls, and auto-vectorizes the top >82% hot UE5 + Wwise DSP ranges (`vaddps`/`vsubps`/`vmulps`/`vfmadd`).
- **Low-Latency PS5 Audio (`~55 ms` chained, `512`-frame prime, `20 ms` cap, prio `600`) + Fair-Share Wwise Workers (`prio 45 → 695`):** keeps lip-sync tight and prevents PS5 preemptive scheduler starvation during heavy 2-zone co-op audio mixing.
- **Lock-free seqlock `mem_query()`:** eliminates `libkernel` mutex contention in 2P split-screen.
- **Zero-Copy UMA + GPU Writeback Diff + `btex_view` (Upstream `#31` Deep Matter Caves laser fix) + `23,134` Pre-Translated Offline Shaders + `1,656`-Pipeline Background Pre-Warming Seed (`ps5/pipeline_seed.tsv`):** pre-warms pipelines in `40.9 ms` from disk cache for near-zero shader/pipeline stutter.

### Why Locked `30 FPS` + 2× Frame Generation (`60 FG2X`) Is Enforced

- *Orbitals* is an Unreal Engine 5 title designed around a 30 FPS simulation rate on Switch 2.
- Unlocking the UE5 simulation to `ue_fps=60` without Frame Generation pushes PS5's Zen 2 CPU past its single-thread budget during heavy gameplay and 2P split-screen, starving Wwise audio and dropping frames.
- Keeping the simulation locked at **`ue_fps=30`** (`TARGET FPS (LOCKED)` in Control Deck) with native Vulkan **2× Optical-Flow Frame Generation (`ps5_framegen=1`)** delivers a smooth **`60.0 FG2X` HDMI output** with clean audio in both **1080p** and **1440p** (and experimental **`4K / 2160p`** at ~42–52 FG2X in heavy scenes).
- Resolution changes auto-save to `/data/orbitals-ps5/Orbitals.ini`; `540P–1080P` apply live, while **`1440P EXP (RESTART)`** / **`4K EXP (RESTART)`** take effect on restart (reflected immediately in both the **MINI** and **COMPACT** HUDs, with `*` while a restart is pending).

---

## Key Features

| Subsystem | PS5 Implementation |
|---|---|
| **All-in-One `.ffpkg` (ShadowMountPlus)** | Packs the entire read-only title into a single FreeBSD UFS2 image (`PPSA99201.ffpkg`) using bundled **`tools/ufs2tool/UFS2Tool.dll`** (BSD-2-Clause, `newfs -b 65536 -f 65536` + mandatory `fsck_ufs -nf` verification). Mounted read-only at `/app0` (`eboot.bin`, `sce_module/`, `sce_sys/`, `exefs/`, `romfs/`, `ent_table.bin`, `orbitals_shaders.pack`, `pipeline_seed.tsv`, and default `Orbitals.ini`), while `/data/orbitals-ps5/` keeps `saves/`, `radv-shader-cache/`, `logs/`, and `Orbitals.ini` writable. **100% backward-compatible with loose-folder installs.** |
| **In-Game `L3 + R3` 3-Mode HUD** | 100% English ASCII overlay cycling `OFF` → **`MINI`** (ultra-compact 1-line pill: `★ 60.0 FG2X \| AUD OK \| 1440P`) → **`COMPACT`** (frametime graph + DMEM/FMEM + live resolution badge) → **`CONTROL DECK`** (`FrameGen 2×` live, `Resolution` `AUTO/540P–1080P` live + `1440P/4K EXP (RESTART)`, `Upscaler` `Standard/Sharp CAS/FSR1 EASU`, `Sharpness`, `Target FPS (LOCKED)` at `30 FPS (60 FG2X)`), auto-saving to `/data/orbitals-ps5/Orbitals.ini`. |
| **Desktop Builder** | English and Spanish GUI for selecting game files, preparing artwork, checking the SDK, and building or deploying a title. See the [desktop quick start](#desktop-builder-quick-start) for each platform. |
| **Bundled tools** | Includes the recompiler sources, .nup reader, shader translator, UFS2 packager and pipeline seed. The PS5 SDK and host build tools are supplied separately. |
| **Game input** | A decrypted `.nup` or an extracted game folder works without a key file. Raw `.nsp` and `.xci` require a separate extractor and keys. See [Choose your game input](#2-choose-your-game-input). |
| **Auto-Sized 4K PS5 Artwork** | Automatically generates `icon0.png` (512×512), `pic0.dds` & `pic1.dds` (3840×2160 `DX10 BC7_UNORM`), and `param.json` (`PPSA99201`) from your Cover image (local file or URL) and transparent PNG Logo (both required in the Builder GUI). |
| **Static Recompiled Binary** | Fully static link without `dlopen` (`swr_module_static`), `CODE_BASE = 0x40000000` (`1 GiB`), AOT auto-discovery + address-range PGO (`-O3 -mavx2` inline FMA3/SIMD), and offloaded `ent_table.bin` (`32.8 MiB`, 4.30M entries) keeping `eboot.bin` lean (`-85.7 MiB`). |
| **PS5 Virtual Memory & Graphics** | `sceKernelReserveVirtualRange` + 64 KiB DMEM demand-commit with native 16 KiB pages (`ps5/orbitals_vm_ps5.c`). Static NVN2 → Vulkan 1.3 (`libnvn_ps5.a`) with `btex_view` (Niagara ribbon / Deep Matter Caves `#31` fix) linked against `libvulkan_radeon.ps5.a` (`RADV NAVI21`) + `VK_KHR_display` (`1080p` / `1440p` / `4K`). |
| **Controllers, Audio & Per-User Saves** | DualSense 1P/2P (`libScePad`), SixAxis gyro, dual-motor rumble, native PlayStation button prompts (`button_layout=playstation`). Low-latency lock-free 48 kHz stereo `libSceAudioOut` (`ps5/orbitals_audio_ps5.c`). Automatic per-user PS5 save isolation (`sceUserServiceGetInitialUser` → `/data/orbitals-ps5/saves/u_<uid>/`). |

---

## PS5 Storage Layout

### Recommended: All-in-One `.ffpkg` (ShadowMountPlus)

```text
<storage>/homebrew/PPSA99201.ffpkg      (UFS2 image mounted read-only at /app0)
  ├── eboot.bin                         (Signed FSELF -Os + AOT auto-discovery + address-range PGO)
  ├── sce_module/libc.prx
  ├── sce_sys/                          (param.json, icon0.png, pic0.dds, pic1.dds)
  ├── Orbitals.ini                      (default 1080p + 60 FG2X seed)
  ├── Orbitals_data/
  │   ├── ent_table.bin                 (4.30M entry-point table in DMEM)
  │   ├── exefs/                        (decrypted game binaries)
  │   └── romfs/                        (game assets ~9.6 GiB)
  └── Orbitals_nvn/
      ├── pipeline_seed.tsv             (1,656 pre-warmed Vulkan pipelines)
      └── cache/
          └── orbitals_shaders.pack     (23,134 pre-translated shaders)

/data/orbitals-ps5/                     (writable runtime data on PS5)
  ├── Orbitals.ini                      (seeded from /app0 on first launch)
  ├── Orbitals_nvn/vk/                  (Vulkan / RADV pipeline manifests)
  ├── radv-shader-cache/                (persistent RADV NAVI21 ISA cache)
  ├── saves/                            [PROTECTED — never overwritten, per-user PS5 saves]
  └── logs/                             (telemetry & snapshots)
```

*(Unchecking `.ffpkg` in the Builder deploys the classic loose-folder layout `<storage>/homebrew/PPSA99201/` + `<storage>/orbitals-ps5/` with full backward compatibility.)*

---

> [!TIP]
> ### 💙 Enjoying the port?
>
> If you've gotten some enjoyment out of this project, voluntary tips are always appreciated. Every bit helps support ongoing open-source PS5 homebrew and porting work — thank you!
>
> [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/Cloudiny)

---

## Desktop Builder quick start

### 1. Open the Builder

Download the Builder for your platform from **[GitHub Releases](https://github.com/Cloudiny/orb-ps5-recomp/releases)** (or package it from source below).

| Computer | Steps |
|---|---|
| Apple Silicon Mac, macOS 14.4+ | Extract `PS5OrbitalsBuilder-v0.2.5-macos-arm64.zip` (when available, or build from source via `python3 scripts/make_macos_release.py`), move **PS5 Orbitals Builder.app** to Applications, and double-click it. Python and Qt are included. The macOS app is ad-hoc signed, so Gatekeeper may require allowing it locally. |
| Windows x64 | Right-click `PS5OrbitalsBuilder-v0.2.5-windows-x64.zip` and choose **Extract All**. Open the extracted folder and double-click **PS5 Orbitals Builder.exe**. Keep the executable, `runtime`, and `project` together. Python and Qt are included. |
| Linux x86-64 | Install Python 3, PyQt6, and Pillow. Open a terminal in the download folder, run `chmod +x PS5OrbitalsBuilder-v0.2.5-linux-x64.AppImage`, then `./PS5OrbitalsBuilder-v0.2.5-linux-x64.AppImage`. |

You can open the desktop app, review settings, and run **Verify Kit** before connecting a PS5. Linux x86-64 is the documented host for a full title build. A Linux SDK contains Linux executables. If that is the kit you have, run the Linux build instructions on a Linux x86-64 system. Full title builds on native macOS and Windows are unverified.

#### Windows offline preview: quick start

**Requires:** x64 Windows 10/11 with working WSL2, hardware virtualization enabled, and a local writable drive (NTFS recommended). Allow at least 60 GiB of free space for the input, intermediate files, SDK and final package; actual usage varies. The private WSL filesystem is stored under `%LOCALAPPDATA%/OrbitalsBuilder/WSL` unless configured otherwise, so allow free space there as well.

1. Extract the **entire** Windows offline ZIP. Keep `PS5 Orbitals Builder.exe`, `project/` and `runtime/` together. Do not launch the EXE from inside the ZIP.
2. Launch **PS5 Orbitals Builder.exe**. Leave the SDK field empty to use the included Linux SDK. Select a writable output folder.
3. Click **Verify Kit**. The first verification imports the bundled Linux filesystem into a private WSL2 distribution named `OrbitalsBuilder-v2`, checks dependencies, and verifies/extracts the SDK. It may take some time. No personal Ubuntu, Docker or Podman distribution is selected or altered. Later starts reuse the private environment. Previous private Builder distributions are preserved. The bundled environment includes Khronos Vulkan Headers v1.4.321 and all required Linux build dependencies.
4. Choose your decrypted `.nup` or extracted game folder, cover and transparent logo. **Apply Artwork** runs asynchronously using the private Linux native BC7 encoder. Select resolution and other presets; click **Build PS5**.
5. Follow the Activity log, estimated overall bar, current-operation bar, elapsed time and last-output indicator. Extraction and compilation use measured counters; phases with unknown totals are indeterminate. Use **Interrupt build** to keep reusable work or discard Builder-owned incomplete files. To resume, use the same inputs/settings/output and click **Build PS5** again. Some incomplete phases restart; an existing completed `.ffpkg` is protected from cancellation cleanup.
6. After a successful build, use the resulting `PPSA99201.ffpkg` with the compatible mount software on your PS5, or deploy through the Builder. Keep personal game files and packages private.

The archive includes Python/Qt for Windows, a prepared Linux filesystem, Python/Pillow/Zstandard, GCC/G++, Vulkan headers, glslang, SPIR-V tools, .NET 10 and a Linux PS5 SDK. Once WSL2 is operational, the intended build path does not need separate SDK or Linux package downloads. A machine without the Windows WSL engine must enable/install WSL2 first (administrator approval, internet for OS installation and reboot may be required); see [Microsoft's WSL installation guide](https://learn.microsoft.com/windows/wsl/install). Automatic OS feature installation is not included. Do not unregister unrelated WSL distributions to troubleshoot.

**Windows WSL2 Auto-Setup (`v0.2.4+`):** When using the standard `PS5OrbitalsBuilder-v0.2.5-windows-x64.zip` release (without an embedded offline rootfs), clicking **Verify Kit** on first launch automatically downloads the official Ubuntu 24.04 WSL2 base image (SHA-256 verified), provisions the isolated `OrbitalsBuilder-v2` distro with all Linux build dependencies, and downloads/verifies `ps5-kit-v1.tar.zst` from this repository — no personal WSL distros are touched. To package a 100% offline Windows ZIP with the rootfs embedded ahead of time, follow [docs/windows-offline-release.md](docs/windows-offline-release.md).

### 2. Choose your game input

In **1. Build & Shaders**, select one of the first two options below.

| What you have | What to select | Keys |
|---|---|---|
| Your own decrypted `.nup` | Click **Choose file** and pick the `.nup`. | No key file is required. |
| Your own extracted game | Click **Folder** and select the parent directory that contains both `exefs/` and `romfs/`. | No key file is required. |
| A raw `.nsp` or `.xci` | The stock Builder cannot open it directly. Use a decrypted `.nup` or an already-extracted folder. Renaming a file does not convert it. | The optional source-code integration for these formats requires **both** a separate extractor and your own `prod.keys`. The release supplies neither. |

Keep keys, game files and resulting game packages on your own system.

### 3. Install & Configure the PS5 Homebrew SDK (`ps5-kit`)

Users of the new Windows offline package can leave the SDK field
empty and click **Verify Kit**. The private WSL2 environment
provides the bundled SDK and Linux build dependencies.

The manual instructions below remain applicable to native Linux
builds and separately configured SDK installations.

Building `eboot.bin` requires an open-source **PS5 Homebrew SDK** (`x86_64-sie-ps5` Clang/LLD toolchain + `ps5-native-tool` + static Mesa RADV `libvulkan_radeon.ps5.a` + `libps5platform.a`). **No proprietary Sony SDK is required or supported.**

#### Step A — Download & extract the open-source `ps5-kit-v1` (Linux x86-64)

Download the pre-packaged open-source kit (`~123 MiB` compressed, `~512 MiB` extracted) from the [`ps5-kit-v1` release](https://github.com/Cloudiny/orb-ps5-recomp/releases/tag/ps5-kit-v1):

```bash
mkdir -p ~/ps5-kit
curl -fL -o ps5-kit-v1.tar.zst \
  https://github.com/Cloudiny/orb-ps5-recomp/releases/download/ps5-kit-v1/ps5-kit-v1.tar.zst
curl -fL -o ps5-kit-v1.tar.zst.sha256 \
  https://github.com/Cloudiny/orb-ps5-recomp/releases/download/ps5-kit-v1/ps5-kit-v1.tar.zst.sha256
sha256sum -c ps5-kit-v1.tar.zst.sha256
tar --zstd -xf ps5-kit-v1.tar.zst -C ~/ps5-kit
```

*(Verify that `ls ~/ps5-kit` shows `kit/` and `tools/` directly inside `~/ps5-kit`.)*

The kit is assembled exclusively from official open-source projects: [`ps5-payload-dev/sdk`](https://github.com/ps5-payload-dev/sdk), [`ps5-payload-dev/pacbrew-repo`](https://github.com/ps5-payload-dev/pacbrew-repo), [`mihawk-99/PS5_PayloadSDK`](https://github.com/mihawk-99/PS5_PayloadSDK), [`mihawk-99/PS5_Vulkan`](https://github.com/mihawk-99/PS5_Vulkan), [`mihawk-99/PS5_Mesa`](https://github.com/mihawk-99/PS5_Mesa), and LLVM/Clang.

Expected folder layout of the SDK directory you select:

```text
~/ps5-kit/
├── kit/
│   ├── kit.json
│   ├── lib/libvulkan_radeon.ps5.a
│   ├── link/
│   ├── obj/app_crt.o
│   ├── sdk/target/lib/libps5platform.a
│   └── title/sce_module/libc.prx
└── tools/
    └── bin/{clang, ld.lld, llvm-nm, ps5-native-tool}
```

#### Step B — Point the Builder to your `ps5-kit` folder

Choose whichever method matches how you run the Builder:

- **Desktop Builder GUI (easiest):** Open **1. Build & Shaders** → **PS5 homebrew SDK folder** → click **Browse** → select `~/ps5-kit` (the folder containing `kit/` and `tools/`). The Builder remembers this path automatically.
- **Linux AppImage via environment variable:**
  ```bash
  ORBITALS_PS5_SDK_SRC=~/ps5-kit ./PS5OrbitalsBuilder-v0.2.5-linux-x64.AppImage
  ```
- **From a Git source checkout (symlink + full verification):**
  ```bash
  python3 scripts/setup_ps5_sdk.py --sdk-src ~/ps5-kit
  ```

#### Step C — Install Linux host build tools & click Verify Kit

1. On the Linux build host, install a C/C++ toolchain (`gcc` / `g++`), `glslang`, SPIR-V Tools (`spirv-val` / `spirv-opt`), `zstd`, `.NET 10` (`dotnet`), and Python GUI deps (`PyQt6`, `Pillow`):
   - **Arch Linux / CachyOS / SteamOS:**
     ```bash
     sudo pacman -S --needed base-devel python python-pyqt6 python-pillow glslang spirv-tools zstd dotnet-sdk
     ```
   - **Ubuntu / Debian / Mint:**
     ```bash
     sudo apt update && sudo apt install -y build-essential python3 python3-pyqt6 python3-pil glslang-tools spirv-tools zstd
     # .NET 10 runtime/SDK (if not in apt yet):
     curl -fsSL https://dot.net/v1/dotnet-install.sh | bash -s -- --channel 10.0
     ```
   - **Fedora:**
     ```bash
     sudo dnf install -y gcc gcc-c++ python3 python3-pyqt6 python3-pillow glslang spirv-tools zstd dotnet-sdk-10.0
     ```
2. Use a writable **Output Folder** on a drive with enough free space (see table below).
3. Click **Verify Kit** and read the log. Confirm **`[READY] PS5 homebrew SDK`** and **`[READY] Upstream OrbitalsPCRecomp`**. The executable and shaders are generated during the build, so **`[NOT BUILT]`** for those items is normal on first launch.

### 4. Build first, deploy when ready

1. Under **1. Build & Shaders**, enable shader pre-translation and the all-in-one `.ffpkg` option.
2. Under **2. PS5 Layout & Art**, choose a cover image and a transparent PNG logo.
3. Click **Build PS5**. After a successful build, look in your selected output folder for **`PPSA99201.ffpkg`**. This package includes your game data.
4. To deploy later, keep the same output folder and package option selected. Start `ftpsrv` on your PS5, click **Connect to PS5**, enter its local IP and FTP port (default `2121`), choose the storage drive, and click **FTP Upload Only**. Mount the package using ShadowMountPlus on your console.

### Disk Space Requirements

| Stage | Approximate Space | Notes |
|---|---:|---|
| Decrypted `.nup` / extracted `exefs` + `romfs` | ~10.0 GB | Extracted game data under `out/_work/game_data/` |
| Recompiled C, objects & offline shader work | ~7.5 GB | `out/_work/` (reusable incremental cache) |
| Final All-in-One `PPSA99201.ffpkg` (PC output) | ~14.4 GB | Single UFS2 image (can be deleted after FTP deploy) |
| **PS5 Console Storage** | **~14.5 GB** | `<storage>/homebrew/PPSA99201.ffpkg` + `/data/orbitals-ps5/` |

### Package the Builder from source

Run the command for your target from the repository root. Packaging does not require game files or keys. The Windows offline package additionally requires a prepared WSL2 filesystem and a verified redistributable SDK archive. Each command writes its release file under `out/`.

| Target | Packaging host and tools | Command |
|---|---|---|
| macOS ARM64 ZIP | Apple Silicon Mac, Xcode Command Line Tools, Python 3.11+ and Pillow | `python3 scripts/make_macos_release.py` |
| Windows x64 offline ZIP | Windows x64, WSL2, Python 3.13+, Pillow, and `lief==0.17.6` | See [Windows release developer guide](docs/windows-offline-release.md). |
| Linux x64 AppImage | Linux x86-64, Python 3, Pillow, `appimagetool` and `unsquashfs` | `python3 scripts/make_appimage.py` |

The macOS and Windows packaging scripts download pinned runtime dependencies. To verify a download against its accompanying `.sha256`, use `shasum -a 256 -c FILENAME.sha256` on macOS or `sha256sum -c FILENAME.sha256` on Linux. On Windows, use `Get-FileHash .\FILENAME.zip -Algorithm SHA256` in PowerShell and compare the hash with the one in `FILENAME.zip.sha256`.

## Launch the desktop GUI on macOS

The commands below are for developers running a checkout. Users of the macOS ZIP can open the included app directly.

From a source checkout on your Mac, run the following commands to create a
Python environment and generate a Finder launcher.

```bash
python3 -m venv out/macos-venv
out/macos-venv/bin/python -m pip install PyQt6 Pillow
out/macos-venv/bin/python scripts/make_macos_launcher.py
open "out/PS5 Orbitals Builder.app"
```

Keep the app in `out/` and use a Finder alias to launch it from elsewhere.
The GUI and its child scripts use the Python environment you selected during
setup. Use **Verify Kit** to check local dependencies without game files or a
console. Full title builds require a compatible SDK and host tools. The build
pipeline is currently tested on Linux x86-64.

## Command-Line Usage (CLI)

```bash
# Check environment readiness
./out/PS5OrbitalsBuilder-v0.2.5-linux-x64.AppImage --check --lang en

# Full build from scratch + offline shader pre-translation + .ffpkg packaging
python3 -m builder.cli --build \
  --game-dir /path/to/Orbitals.nup \
  --build-shaders \
  --pack-ffpkg \
  --cover-image /path/to/cover.jpg \
  --logo-image /path/to/logo.png \
  --jobs 8

# Deploy only the .ffpkg to PS5 (save-safe)
python3 -m builder.cli --pack-ffpkg \
  --deploy-ftp <PS5_IP> --ftp-port 2121 --storage-root /mnt/ext1
```

---

## Contributing

Contributions and pull requests are very welcome!

- **Desktop Builder testing:** Reports from Windows x64 and Apple Silicon users are welcome. Include the OS version, Builder version, and the step that failed.
- **Vulkan Pipeline Seed (`ps5/pipeline_seed.tsv`):** When playing through later chapters on PS5, the runtime appends device-independent pipeline state hashes to `/data/orbitals-ps5/Orbitals_nvn/vk/pipelines.tsv` (pure hashes, zero game data). PRs merging additional chapter entries into `ps5/pipeline_seed.tsv` help eliminate first-run pipeline stutter for everyone.

---

## Tests

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest -q
```

---

## License & Legal Notices

- The native PS5 layer, Builder GUI/AppImage, and build scripts in this repository are licensed under **`GPL-3.0-or-later`** ([LICENSE](LICENSE)) with **GPLv3 Section 7(b) Author Attribution** ([NOTICE](NOTICE)): the brief PS5 startup boot toast, in-game Control Deck credit (`GITHUB.COM/CLOUDINY`), and Builder repo attribution are designated as *Appropriate Legal Notices* and must be preserved in redistributed or modified builds.
- Upstream recompiler, runtime, and NVN components from **[OrbitalsPCRecomp](https://github.com/Dimi-Sama/OrbitalsPCRecomp)** / **SwitchRecomp** are licensed under **GNU AGPL v3.0** ([NOTICE.txt](NOTICE.txt), [CREDITS.md](CREDITS.md)).
- **`tools/ufs2tool/`** (`SvenGDK/UFS2Tool`) is licensed under **BSD-2-Clause** ([tools/ufs2tool/LICENSE](tools/ufs2tool/LICENSE)).
- *Orbitals* is owned by **Shapefarm Inc.** and **Kepler Interactive Limited**. This project is an unofficial port and is not affiliated with or endorsed by them, Nintendo, or Sony Interactive Entertainment.
