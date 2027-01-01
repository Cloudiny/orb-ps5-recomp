# orbitals-ps5-recomp — Bilingual ES/EN CLI for PS5OrbitalsBuilder.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command-line interface for PS5OrbitalsBuilder (check, layout, build, and safe FTP deploy)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from builder import DATA_SLUG, PROJECT_ROOT, REMOTE_DATA_ROOT, REMOTE_TITLE_ROOT, TITLE_ID, __version__, bundled_pipeline_seed
from builder.artwork import ArtworkOptions, generate_orbitals_artwork
from builder.bc7_dds import generate_ps5_home_dds
from builder.ffpkg import build_ffpkg
from builder.ftp_deploy import (
    DEFAULT_SHADER_CACHE_DIR,
    DEFAULT_TITLE_DIR,
    DeployResult,
    deploy_ffpkg,
    deploy_full_title,
)
from builder.game_source import resolve_game_source

UPSTREAM_ROOT = PROJECT_ROOT / "third_party" / "upstream"
SDK_DIR = PROJECT_ROOT / "third_party" / "ps5-sdk"
CAPS_PATH = PROJECT_ROOT / "docs" / "ps5_vk_caps.json"


def is_appimage_mode() -> bool:
    """Return True when running inside the PS5OrbitalsBuilder AppImage."""
    return bool(os.environ.get("ORBITALS_APPIMAGE_ROOT", "").strip())


def _build_work_root(title_dir: Path) -> Path:
    if work_env := (os.environ.get("ORBITALS_WORK_ROOT") or os.environ.get("PORT_WORK_ROOT")):
        return Path(work_env)
    if is_appimage_mode() or os.environ.get("ORBITALS_DESKTOP_OUTPUT"):
        return title_dir.parent / "_work"
    return PROJECT_ROOT / "build"


def _stage_file_link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_st = src.stat()
    if dst.is_file():
        dst_st = dst.stat()
        if dst_st.st_size == src_st.st_size and dst_st.st_mtime_ns == src_st.st_mtime_ns:
            return
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def _stage_tree_link_or_copy(src_dir: Path, dst_dir: Path) -> None:
    for root, _dirs, files in os.walk(src_dir):
        rel_root = Path(root).relative_to(src_dir)
        for fname in files:
            _stage_file_link_or_copy(Path(root) / fname, dst_dir / rel_root / fname)


def _stage_loose_data_dir(
    title_dir: Path,
    *,
    game_dir: Path,
    shader_cache_dir: Path | None = None,
    eboot_only: bool = False,
) -> Path:
    """Stage sibling data_orbitals_ps5/ beside title_dir for loose-folder FTP deploy."""
    data_dir = title_dir.parent / f"data_{DATA_SLUG.replace('-', '_')}"
    game_out = data_dir / "Orbitals_data"
    ent_bin = game_dir / "ent_table.bin"
    if ent_bin.is_file():
        _stage_file_link_or_copy(ent_bin, game_out / "ent_table.bin")
    if eboot_only:
        return data_dir

    exefs_dir = game_dir / "exefs"
    if exefs_dir.is_dir():
        _stage_tree_link_or_copy(exefs_dir, game_out / "exefs")
    romfs_bin = game_dir / "romfs.bin"
    romfs_dir = game_dir / "romfs"
    if romfs_bin.is_file():
        _stage_file_link_or_copy(romfs_bin, game_out / "romfs.bin")
    elif romfs_dir.is_dir():
        _stage_tree_link_or_copy(romfs_dir, game_out / "romfs")

    nvn_out = data_dir / "Orbitals_nvn"
    seed = bundled_pipeline_seed()
    if seed is not None and seed.is_file():
        _stage_file_link_or_copy(seed, nvn_out / "pipeline_seed.tsv")
    sc_dir = shader_cache_dir if shader_cache_dir is not None else default_shaders_dir()
    pack = sc_dir / "orbitals_shaders.pack"
    if pack.is_file():
        _stage_file_link_or_copy(pack, nvn_out / "cache" / "orbitals_shaders.pack")
    return data_dir


def default_title_dir() -> Path:
    """Return mutable default PPSA99201 output directory (writable path in AppImage mode)."""
    if desktop_output := os.environ.get("ORBITALS_DESKTOP_OUTPUT"):
        return Path(desktop_output) / TITLE_ID
    if is_appimage_mode():
        cwd = Path.cwd()
        if str(cwd).startswith("/tmp/.mount_") or not os.access(cwd, os.W_OK):
            return Path.home() / "PS5OrbitalsBuilder-out" / TITLE_ID
        if cwd.name == "out":
            return cwd / TITLE_ID
        return cwd / "out" / TITLE_ID
    return DEFAULT_TITLE_DIR


def default_shaders_dir() -> Path:
    """Return mutable default PS5 shader cache directory (cwd in AppImage mode)."""
    if desktop_output := os.environ.get("ORBITALS_DESKTOP_OUTPUT"):
        return Path(desktop_output) / "shader_cache"
    if is_appimage_mode():
        cwd = Path.cwd()
        if str(cwd).startswith("/tmp/.mount_") or not os.access(cwd, os.W_OK):
            return Path.home() / "PS5OrbitalsBuilder-out" / "shader_cache"
        if cwd.name == "out":
            return cwd.parent / "build" / "shader_cache"
        return cwd / "build" / "shader_cache"
    return DEFAULT_SHADER_CACHE_DIR


def _is_valid_sdk(sdk_dir: Path) -> bool:
    return all(
        (sdk_dir / rel).is_file()
        for rel in (
            "kit/kit.json",
            "tools/bin/clang",
            "tools/bin/ld.lld",
            "tools/bin/ps5-native-tool",
        )
    )


def _macho_magic(header: bytes) -> bool:
    return header[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca")


def _linux_sdk_on_other_host(sdk_dir: Path) -> bool:
    """Identify the Linux kit before attempting to execute its compiler on a desktop host."""
    if sys.platform not in ("darwin", "win32"):
        return False
    try:
        with (sdk_dir / "tools/bin/clang").open("rb") as compiler:
            header = compiler.read(4)
    except OSError:
        return False
    if sys.platform == "darwin" and _macho_magic(header):
        return False
    return header == b"\x7fELF"


def _is_valid_upstream(upstream_root: Path) -> bool:
    return (upstream_root / "switchrecomp.py").is_file() and (upstream_root / "runtime").is_dir()


def resolve_sdk_dir() -> Path:
    """Resolve PS5 SDK directory via ORBITALS_PS5_SDK_SRC, bundled path, cwd, or APPIMAGE location."""
    env_sdk = os.environ.get("ORBITALS_PS5_SDK_SRC", "").strip()
    if env_sdk:
        return Path(env_sdk).expanduser()
    if _is_valid_sdk(SDK_DIR):
        return SDK_DIR
    candidates: list[Path] = []
    cwd = Path.cwd()
    candidates.extend(
        [
            cwd / "third_party" / "ps5-sdk",
            cwd.parent / "third_party" / "ps5-sdk",
        ]
    )
    appimage_env = os.environ.get("APPIMAGE", "").strip()
    if appimage_env:
        ai_dir = Path(appimage_env).expanduser().resolve().parent
        candidates.extend(
            [
                ai_dir / "third_party" / "ps5-sdk",
                ai_dir.parent / "third_party" / "ps5-sdk",
            ]
        )
    for cand in candidates:
        if _is_valid_sdk(cand):
            return cand
    return SDK_DIR


def resolve_upstream_root() -> Path:
    """Resolve upstream orbitals-pc-recomp via ORBITALS_UPSTREAM_SRC or sibling path."""
    env_up = os.environ.get("ORBITALS_UPSTREAM_SRC", "").strip()
    if env_up:
        return Path(env_up).expanduser()
    if UPSTREAM_ROOT.exists():
        return UPSTREAM_ROOT
    if is_appimage_mode():
        cwd_up = Path.cwd().parent / "orbitals-pc-recomp"
        if cwd_up.exists():
            return cwd_up
    return UPSTREAM_ROOT


MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "check_header": f"PS5OrbitalsBuilder v{__version__} ({TITLE_ID}) — Readiness Check",
        "sdk": "PS5 homebrew SDK",
        "upstream": "Upstream OrbitalsPCRecomp",
        "caps": "Locked Vulkan caps (docs/ps5_vk_caps.json)",
        "runtime": "Static PS5 runtime (liborbitals_rt_ps5.a)",
        "nvn": "Static NVN Vulkan backend (libnvn_ps5.a)",
        "code": "Recompiled guest code (liborbitals_code_ps5.a)",
        "shaders": "Indexed shader pack (orbitals_shaders.pack)",
        "eboot": "Signed FSELF (eboot.bin)",
        "dotnet": "dotnet executable on PATH (runtime version unchecked)",
        "pyqt6": "PyQt6 (desktop GUI)",
        "ready": "READY",
        "missing": "MISSING",
        "built": "BUILT",
        "not_built": "NOT BUILT",
        "available": "AVAILABLE",
        "layout_header": f"PS5 Target Layout ({TITLE_ID}):",
        "need_game_dir": "ERROR: --game-dir (or ORBITALS_GAME_DIR env var) is required for --build.",
        "linux_sdk": "This SDK contains a Linux compiler. Run this build on Linux x86-64 or select a kit built for this host.",
        "need_sdk_env": "ERROR: Valid PS5 SDK not found at {path}. Select the SDK folder in Build & Shaders or set ORBITALS_PS5_SDK_SRC.",
        "need_upstream_env": "ERROR: Valid OrbitalsPCRecomp repo not found at {path}. Set ORBITALS_UPSTREAM_SRC.",
        "build_done": "Build + artwork + Orbitals.ini completed:",
        "deploy_done": "Deploy summary",
        "no_action": "Specify --check, --show-layout, --build, or --deploy-ftp <IP>. Use --help.",
    },
    "es": {
        "check_header": f"PS5OrbitalsBuilder v{__version__} ({TITLE_ID}) — Verificación de Entorno",
        "sdk": "SDK de PS5",
        "upstream": "Repositorio base OrbitalsPCRecomp",
        "caps": "Capacidades Vulkan bloqueadas (docs/ps5_vk_caps.json)",
        "runtime": "Runtime estático PS5 (liborbitals_rt_ps5.a)",
        "nvn": "Backend NVN Vulkan estático (libnvn_ps5.a)",
        "code": "Código recompilado (liborbitals_code_ps5.a)",
        "shaders": "Paquete indexado de shaders (orbitals_shaders.pack)",
        "eboot": "FSELF firmado (eboot.bin)",
        "dotnet": "Ejecutable dotnet en PATH (versión del entorno de ejecución sin verificar)",
        "pyqt6": "PyQt6 (interfaz gráfica)",
        "ready": "LISTO",
        "missing": "FALTANTE",
        "built": "COMPILADO",
        "not_built": "NO COMPILADO",
        "available": "DISPONIBLE",
        "layout_header": f"Estructura de Rutas en PS5 ({TITLE_ID}):",
        "need_game_dir": "ERROR: --game-dir (o ORBITALS_GAME_DIR) es obligatorio para --build.",
        "linux_sdk": "Este SDK contiene un compilador de Linux. Compila en Linux x86-64 o elige un SDK para este sistema.",
        "need_sdk_env": "ERROR: No se encontró un SDK de PS5 válido en {path}. Elige la carpeta del SDK en Compilar y shaders o define ORBITALS_PS5_SDK_SRC.",
        "need_upstream_env": "ERROR: No se encontró OrbitalsPCRecomp válido en {path}. Define ORBITALS_UPSTREAM_SRC.",
        "build_done": "Compilación + arte + Orbitals.ini completados:",
        "deploy_done": "Resumen de despliegue",
        "no_action": "Indica --check, --show-layout, --build o --deploy-ftp <IP>. Usa --help.",
    },
}


def _file_status(path: Path) -> dict[str, Any]:
    return {"ok": path.is_file(), "path": str(path)}


def collect_readiness(
    title_dir: Path | None = None, shader_cache_dir: Path | None = None, *, sdk_dir: Path | None = None
) -> dict[str, Any]:
    title_dir = title_dir or default_title_dir()
    shader_cache_dir = shader_cache_dir or default_shaders_dir()
    shader_pack = shader_cache_dir if shader_cache_dir.is_file() else shader_cache_dir / "orbitals_shaders.pack"
    work_root = _build_work_root(title_dir)
    sdk_dir = sdk_dir or resolve_sdk_dir()
    upstream_root = resolve_upstream_root()
    sdk_status = {"ok": _is_valid_sdk(sdk_dir), "path": str(sdk_dir)}
    if _linux_sdk_on_other_host(sdk_dir):
        sdk_status.update(ok=False, reason="linux_sdk")
    return {
        "sdk": sdk_status,
        "upstream": {"ok": _is_valid_upstream(upstream_root), "path": str(upstream_root)},
        "caps": _file_status(CAPS_PATH),
        "runtime": _file_status(work_root / "runtime_ps5" / "liborbitals_rt_ps5.a"),
        "nvn": _file_status(work_root / "nvn_ps5" / "libnvn_ps5.a"),
        "code": _file_status(work_root / "game_obj_ps5" / "liborbitals_code_ps5.a"),
        "shaders": _file_status(shader_pack),
        "eboot": _file_status(title_dir / "eboot.bin"),
        "dotnet": {"ok": bool(shutil.which("dotnet")), "path": shutil.which("dotnet") or ""},
        "pyqt6": {"ok": importlib.util.find_spec("PyQt6") is not None, "path": "PyQt6"},
    }


def format_readiness(status: dict[str, Any], lang: str = "en") -> str:
    msg = MESSAGES["es" if lang == "es" else "en"]
    lines = [msg["check_header"], "=" * len(msg["check_header"])]
    for key in ("sdk", "upstream", "caps", "runtime", "nvn", "code", "shaders", "eboot", "dotnet", "pyqt6"):
        info = status[key]
        if key in ("runtime", "nvn", "code", "shaders", "eboot"):
            tag = msg["built"] if info["ok"] else msg["not_built"]
        elif key in ("dotnet", "pyqt6"):
            tag = msg["available"] if info["ok"] else msg["missing"]
        else:
            tag = msg["ready"] if info["ok"] else msg["missing"]
        label = msg.get(info.get("reason"), msg[key])
        lines.append(f"  [{tag:12s}] {label}")
    return "\n".join(lines)


def format_ps5_layout(lang: str = "en") -> str:
    msg = MESSAGES["es" if lang == "es" else "en"]
    return "\n".join(
        [
            msg["layout_header"],
            f"{REMOTE_TITLE_ROOT}/",
            "├── eboot.bin",
            "├── sce_module/",
            "│   └── libc.prx",
            "└── sce_sys/",
            "    ├── icon0.png       (512x512)",
            "    ├── pic0.dds        (3840x2160 DX10 BC7_UNORM)",
            "    ├── pic1.dds        (3840x2160 DX10 BC7_UNORM)",
            "    └── param.json      (1 GiB FMEM, uploaded strictly LAST)",
            f"{REMOTE_DATA_ROOT}/",
            "├── Orbitals.ini",
            "├── Orbitals_data/",
            "│   ├── exefs/",
            "│   ├── romfs/",
            "│   └── ent_table.bin   (28.5 MiB DMEM entry table)",
            "├── Orbitals_nvn/",
            "│   ├── cache/",
            "│   │   └── orbitals_shaders.pack  (NXSPACK1 indexed SPIR-V)",
            "│   └── vk/",
            "├── logs/",
            "└── saves/              (PROTECTED — per-user PS5 save isolation)",
        ]
    )


def run_full_build(
    *,
    sdk_dir: Path | None = None,
    game_dir: Path | None = None,
    game_input: Path | None = None,
    title_dir: Path = DEFAULT_TITLE_DIR,
    shader_cache_dir: Path | None = None,
    build_shaders: bool = False,
    pack_ffpkg: bool = False,
    eboot_only: bool = False,
    out_ffpkg: Path | None = None,
    storage_root: str = "/data",
    native_playstation_ui: bool = False,
    cover_image: Path | None = None,
    logo_image: Path | None = None,
    resolution: str = "1080",
    ue_fps: int = 30,
    framegen: bool = True,
    accept_bottom: bool = True,
    game_language: int | None = None,
    jobs: int = 8,
    artwork_options: ArtworkOptions | None = None,
    lang: str = "en",
    progress_cb: Callable[[int, str], None] | None = None,
    **_ignored: Any,
) -> Path:
    """Run full Orbitals PS5-Port pipeline: extract -> code (-Os + AOT hints) -> nvn -> link -> assets -> shaders."""
    msg = MESSAGES["es" if lang == "es" else "en"]
    emit = progress_cb or (lambda _pct, _txt: None)
    sdk_dir = sdk_dir or resolve_sdk_dir()
    upstream_root = resolve_upstream_root()
    if not _is_valid_sdk(sdk_dir):
        raise RuntimeError(msg["need_sdk_env"].format(path=sdk_dir))
    if _linux_sdk_on_other_host(sdk_dir):
        raise RuntimeError(msg["linux_sdk"])
    if not _is_valid_upstream(upstream_root):
        raise RuntimeError(msg["need_upstream_env"].format(path=upstream_root))

    src_path = game_dir if game_dir is not None else game_input
    if src_path is None:
        raise ValueError("game_dir / game_input is required")

    work_root = _build_work_root(title_dir)
    emit(5, "[1/7] Extracting / verifying game dump (.nup / exefs + romfs)...")
    resolved_game = resolve_game_source(
        src_path,
        work_dir=work_root / "game_data",
        upstream_root=upstream_root,
        log_cb=lambda m: emit(8, m),
    )
    if native_playstation_ui and not eboot_only:
        from builder.native_playstation_ui import prepare_game
        resolved_game = prepare_game(
            resolved_game, work_root / "native_ui", log=lambda m: emit(10, m)
        )
    title_dir.mkdir(parents=True, exist_ok=True)

    emit(15, "[2/7] Recompiling AArch64 -> C & cross-compiling (-Os + AOT auto-discovery)...")
    try:
        # Rule 12c: run C generation and clang compilation as separate subprocesses so the OS
        # reclaims 100% of the Python lifter's RAM before spawning parallel clang workers.
        codegen_base = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "gen_orbitals_code_ps5.py"),
            "--upstream",
            str(upstream_root),
            "--game-data",
            str(resolved_game),
            "--gen-dir",
            str(work_root / "game_gen_ps5"),
            "--obj-dir",
            str(work_root / "game_obj_ps5"),
            "--sdk",
            str(sdk_dir),
            "-O",
            "s",
            "--jobs",
            str(jobs),
        ]
        subprocess.run([*codegen_base, "--phase", "generate"], check=True)
        emit(28, "[2/7] Cross-compiling generated C chunks (fresh low-RAM process)...")
        subprocess.run([*codegen_base, "--phase", "compile"], check=True)
    except subprocess.CalledProcessError as exc:
        if exc.returncode in (-9, 137):
            raise RuntimeError(
                "Code generation / cross-compilation was terminated by the Linux out-of-memory killer (SIGKILL). "
                "On Windows WSL2, increase VM memory/swap in %USERPROFILE%\\.wslconfig "
                "(e.g. [wsl2]\\nmemory=12GB\\nswap=8GB), run 'wsl --shutdown', and click Build PS5 again to resume."
            ) from exc
        raise
    emit(45, "[3/7] Building PS5 NVN2 Vulkan backend (libnvn_ps5.a)...")
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "build_nvn_ps5.py"),
            "--upstream",
            str(upstream_root),
            "--sdk",
            str(sdk_dir),
            "--out-dir",
            str(work_root / "nvn_ps5"),
            "--jobs",
            str(jobs),
        ],
        check=True,
    )
    emit(55, "[4/7] Compiling PS5 runtime, linking & signing eboot.bin (FSELF)...")
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "build_orbitals_ps5.py"),
            "--upstream",
            str(upstream_root),
            "--sdk",
            str(sdk_dir),
            "--nvn-lib",
            str(work_root / "nvn_ps5" / "libnvn_ps5.a"),
            "--code-lib",
            str(work_root / "game_obj_ps5" / "liborbitals_code_ps5.a"),
            "--out-dir",
            str(title_dir),
            "--build-dir",
            str(work_root),
            "--jobs",
            str(jobs),
        ],
        check=True,
    )

    emit(65, "[5/7] Generating param.json, Orbitals.ini & 4K BC7 PS5 artwork...")
    asset_cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "prepare_ps5_assets.py"),
        "--sdk",
        str(sdk_dir),
        "--out-dir",
        str(title_dir),
        "--resolution",
        resolution,
        "--ue-fps",
        str(ue_fps),
        "--framegen",
        str(int(framegen)),
        "--accept-bottom",
        str(int(accept_bottom)),
    ]
    if game_language is not None:
        asset_cmd += ["--game-language", str(game_language)]
    cov = cover_image or (artwork_options.cover_image if artwork_options else None)
    log = logo_image or (artwork_options.logo_image if artwork_options else None)
    if cov:
        asset_cmd += ["--cover", str(cov)]
    if log:
        asset_cmd += ["--logo", str(log)]
    subprocess.run(asset_cmd, check=True)

    if build_shaders and not eboot_only:
        emit(72, "[6/7] Pre-translating 23,134 shaders offline -> orbitals_shaders.pack...")
        sc_dir = shader_cache_dir if shader_cache_dir is not None else default_shaders_dir()
        sc_dir.mkdir(parents=True, exist_ok=True)
        nx_dir = upstream_root / "tools" / "nxshader"
        kraken_dir = work_root / "kraken"
        kraken_dir.mkdir(parents=True, exist_ok=True)
        kraken_cmd = [sys.executable, str(nx_dir / "nxs_kraken.py"), "--out", str(kraken_dir)]
        local_kraken = nx_dir / "kraken" / "kraken.cpp"
        if local_kraken.is_file():
            kraken_cmd += ["--source", str(local_kraken)]
        subprocess.run(kraken_cmd, check=True)
        decoder = kraken_dir / ("ooz_kraken.dll" if os.name == "nt" else "libooz_kraken.so")
        nxs_cache = work_root / "nxs_cache"
        nxs_work = work_root / "nxs_work"
        romfs = resolved_game / "romfs"
        image = resolved_game / "romfs.bin"
        prepare = nx_dir / "nxs_prepare.py"
        prep_env = None
        if image.is_file():
            from builder.romfs_shaders import image_version
            romfs = image
            # Use the image-aware driver with the selected upstream translator and decoder.
            prepare = PROJECT_ROOT / "third_party/upstream/tools/nxshader/nxs_prepare.py"
            prep_env = dict(os.environ, ORBITALS_SHADER_TOOL_DIR=str(nx_dir.resolve()))
            version = image_version(image, image.stat())
            # The loose shader driver clears its entire cache when its translator changes.
            image_root = work_root / "nxs_images" / version
            nxs_cache = image_root / "cache"
            nxs_work = image_root / "work"
        prep_res = subprocess.run(
            [
                sys.executable,
                str(prepare),
                "--romfs",
                str(romfs),
                "--cache",
                str(nxs_cache),
                "--work",
                str(nxs_work),
                "--decoder",
                str(decoder),
                "--workers",
                str(max(1, min(8, jobs))),
            ],
            check=False, env=prep_env,
        )
        # nxs_prepare.py exits 0 (all translated) or 2 (partial: e.g. 23,134/23,144 valid, 10 unsupported Ampere ops).
        if prep_res.returncode not in (0, 2) or not any((nxs_cache / "vk").glob("*.spv")):
            raise subprocess.CalledProcessError(prep_res.returncode, prep_res.args)
        if romfs == image and image_version(image, image.stat()) != version:
            raise ValueError(f"RomFS image changed during shader preparation: {image}")
        subprocess.run(
            [
                sys.executable,
                str(PROJECT_ROOT / "scripts" / "pack_nxs_cache.py"),
                "--cache",
                str(nxs_cache),
                "--out",
                str(sc_dir / "orbitals_shaders.pack"),
            ],
            check=True,
        )

    if pack_ffpkg and not eboot_only:
        emit(88, "[7/7] Packing All-in-One UFS2 PPSA99201.ffpkg for ShadowMountPlus...")
        sc_dir = shader_cache_dir if shader_cache_dir is not None else default_shaders_dir()
        build_ffpkg(
            title_dir,
            game_dir=resolved_game,
            shader_cache_dir=sc_dir,
            out_ffpkg=out_ffpkg or (title_dir.parent / f"{TITLE_ID}.ffpkg"),
            progress_cb=lambda m: emit(92, m),
        )
    elif not pack_ffpkg:
        emit(90, "[7/7] Staging loose PS5 data folder (data_orbitals_ps5/)...")
        _stage_loose_data_dir(
            title_dir,
            game_dir=resolved_game,
            shader_cache_dir=shader_cache_dir,
            eboot_only=eboot_only,
        )

    emit(100, "[ok] Build stage complete.")
    return resolved_game


def deploy_title_from_input(
    host: str, port: int, title_dir: Path, *, game_input: Path | None, **options: Any
) -> DeployResult:
    game_dir = None
    if game_input is not None:
        work_root = _build_work_root(title_dir)
        game_dir = resolve_game_source(
            game_input, work_dir=work_root / "game_data", upstream_root=resolve_upstream_root(),
            allow_partial_upload=True,
        )
    return deploy_full_title(host, port, title_dir, game_dir=game_dir, **options)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ps5-orbitals-builder",
        description=f"PS5OrbitalsBuilder v{__version__} — Bilingual ES/EN CLI for Orbitals PS5-Port ({TITLE_ID}).",
    )
    p.add_argument("--lang", choices=("es", "en"), default="en")
    p.add_argument("--check", action="store_true", help="Verify PS5 SDK, upstream repo, and build artifacts.")
    p.add_argument("--json", action="store_true", help="Emit --check output as JSON.")
    p.add_argument("--show-layout", action="store_true", help="Print on-console PS5 paths.")
    p.add_argument("--build", action="store_true", help="Run full Orbitals PS5 build + artwork + Orbitals.ini.")
    p.add_argument("--artwork-only", action="store_true", help="Generate icon0.png + 4K BC7 pic0/pic1.dds only.")
    p.add_argument("--game-dir", type=Path, default=None, help="Decrypted .nup or extracted folder containing exefs/ and romfs/.")
    p.add_argument("--title-dir", type=Path, default=default_title_dir(), help="Output PPSA99201 directory.")
    p.add_argument("--resolution", choices=("1080", "1440", "2160"), default="1080")
    p.add_argument("--ue-fps", type=int, default=60)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--cover-image", type=Path, default=None)
    p.add_argument("--logo-image", type=Path, default=None)
    p.add_argument("--build-shaders", action="store_true", help="Pre-translate all 23,134 shaders into orbitals_shaders.pack.")
    p.add_argument("--pack-ffpkg", action="store_true", help="Pack all-in-one UFS2 PPSA99201.ffpkg for ShadowMountPlus.")
    p.add_argument("--eboot-only", action="store_true", help="Fast update: rebuild eboot.bin/libc.prx without rebuilding shaders or .ffpkg.")
    p.add_argument("--native-playstation-ui", action="store_true", help="Build an experimental native PlayStation UI overlay locally (requires retoc, repak and Pillow).")
    p.add_argument("--deploy-ftp", metavar="PS5_IP", default=None, help="Deploy safely via FTP (saves protected).")
    p.add_argument("--storage-root", default="/data", help="PS5 storage root (/data, /mnt/ext1, /mnt/usb0).")
    p.add_argument("--ftp-port", type=int, default=2121)
    p.add_argument("--include-shaders", action="store_true", help="Also upload orbitals_shaders.pack.")
    p.add_argument("--shader-cache-dir", type=Path, default=default_shaders_dir())
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    msg = MESSAGES[args.lang]
    did_any = False

    if args.check:
        did_any = True
        st = collect_readiness(args.title_dir, args.shader_cache_dir)
        print(json.dumps(st, indent=2) if args.json else format_readiness(st, args.lang))

    if args.show_layout:
        did_any = True
        print(format_ps5_layout(args.lang))

    art_opts = (
        ArtworkOptions(cover_image=args.cover_image, logo_image=args.logo_image)
        if (args.cover_image or args.logo_image)
        else None
    )

    if args.artwork_only:
        did_any = True
        sce_sys = args.title_dir / "sce_sys"
        generate_orbitals_artwork(sce_sys, options=art_opts)
        if args.cover_image and args.cover_image.is_file():
            generate_ps5_home_dds(sce_sys, options=art_opts)
        print(f"[ok] Artwork written to {sce_sys}")

    deploy_input = args.game_dir
    if args.build:
        did_any = True
        game_dir = args.game_dir or (
            Path(os.environ["ORBITALS_GAME_DIR"]) if os.environ.get("ORBITALS_GAME_DIR") else None
        )
        if game_dir is None:
            print(msg["need_game_dir"], file=sys.stderr)
            return 2
        deploy_input = run_full_build(
            game_dir=game_dir,
            title_dir=args.title_dir,
            shader_cache_dir=args.shader_cache_dir,
            build_shaders=args.build_shaders,
            pack_ffpkg=args.pack_ffpkg,
            eboot_only=args.eboot_only,
            native_playstation_ui=args.native_playstation_ui,
            resolution=args.resolution,
            ue_fps=args.ue_fps,
            jobs=args.jobs,
            artwork_options=art_opts,
            lang=args.lang,
        )
        print(f"{msg['build_done']} {deploy_input}")

    if args.deploy_ftp:
        did_any = True
        ffpkg_path = args.title_dir.parent / f"{TITLE_ID}.ffpkg"
        if args.pack_ffpkg and ffpkg_path.is_file():
            res = deploy_ffpkg(
                args.deploy_ftp,
                port=args.ftp_port,
                ffpkg_path=ffpkg_path,
                storage_root=args.storage_root,
                dry_run=args.dry_run,
                progress_cb=print,
            )
        else:
            res = deploy_title_from_input(
                args.deploy_ftp,
                port=args.ftp_port,
                title_dir=args.title_dir,
                shader_cache_dir=args.shader_cache_dir,
                game_input=deploy_input,
                include_shaders=args.include_shaders,
                storage_root=args.storage_root,
                force=args.force,
                dry_run=args.dry_run,
                progress_cb=print,
            )
        print(f"{msg['deploy_done']}: uploaded={len(res.uploaded)} skipped={len(res.skipped)}")

    if not did_any:
        print(msg["no_action"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
