"""Linux worker for the Windows GUI. Requests arrive as JSON over stdin."""

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

from scripts.setup_ps5_sdk import verify_ps5_sdk
from builder import cli
from builder.bundled_sdk import installed_sdk
from builder.wsl_backend import MARKER, MARKER_PATH, PROGRESS, RESULT


def _verify_wsl_image_marker():
    candidates = [
        (
            Path(os.environ.get("PS5_UNIVERSAL_WSL_MARKER_PATH", "").strip() or MARKER_PATH),
            os.environ.get("PS5_UNIVERSAL_WSL_MARKER", "").strip() or MARKER,
        ),
        (Path("/etc/ps5recomp-hub-v2"), "ps5recomp-hub-v2"),
        (Path("/etc/orbitals-builder-image"), "orbitals-builder-image-v2"),
    ]
    for marker_file, expected in candidates:
        if marker_file.is_file():
            try:
                if marker_file.read_text(encoding="ascii").strip() == expected:
                    return
            except OSError:
                continue
    raise RuntimeError(
        "Unexpected Linux environment; use PS5RecompHub-v2 or the private OrbitalsBuilder image."
    )


def convert(direction, path):
    if direction == "-u":
        win = PureWindowsPath(path)
        share = win.drive.split(chr(92))
        if len(share) == 4 and share[2].lower() in ("wsl$", "wsl.localhost"):
            if share[3].casefold() != os.environ.get("WSL_DISTRO_NAME", "").casefold():
                raise ValueError(f"Select the SDK and files from the active WSL distribution: {win}")
            return str(PurePosixPath("/", *win.parts[1:]))
    return subprocess.check_output(["wslpath", direction, str(path)], encoding="utf-8").rstrip("\r\n")


_RES_MAP = {
    "3840x2160": "2160",
    "2560x1440": "1440",
    "1920x1080": "1080",
    "1280x720": "720",
}


def dispatch(action, options):
    if action not in ("check", "build", "ffpkg", "artwork"):
        raise ValueError("Unknown WSL operation")
    if "wsl2" not in platform.release().lower() or platform.machine() != "x86_64":
        raise RuntimeError("Select an x86-64 WSL2 distribution for the Linux PS5 SDK.")
    options = dict(options or {})
    pack_ffpkg = bool(options.get("pack_ffpkg", False) or action == "ffpkg")
    if action == "ffpkg":
        action = "build"
    for key in (
        "sdk_dir",
        "game_input",
        "game_dir",
        "title_dir",
        "shader_cache_dir",
        "cover_image",
        "logo_image",
        "out_ffpkg",
        "ffpkg_out",
    ):
        val = options.get(key)
        if val is not None and not isinstance(val, Path):
            options[key] = Path(convert("-u", val))
    title_dir = options.get("title_dir") or cli.DEFAULT_TITLE_DIR
    options["title_dir"] = title_dir
    os.environ["ORBITALS_DESKTOP_OUTPUT"] = str(title_dir.parent)
    if str(title_dir).startswith("/mnt/"):
        os.environ.setdefault("ORBITALS_WORK_ROOT", str(Path.home() / ".cache" / "orbitals-ps5-work"))
    # The private image uses its own native Ubuntu packages, not foreign Debian binaries.
    _verify_wsl_image_marker()
    if action == "artwork":
        from builder.artwork_task import generate_artwork
        def artwork_progress(pct, message):
            print(PROGRESS + json.dumps([pct, message]), flush=True)
        result = generate_artwork(
            title_dir,
            cover_image=options.get("cover_image"),
            logo_image=options.get("logo_image"),
            progress_cb=artwork_progress,
            require_native=True,
        )
        return convert("-w", result)
    required = ("gcc", "g++", "zstd", "tar", "glslangValidator", "spirv-val", "spirv-opt", "dotnet")
    missing = [tool for tool in required if not shutil.which(tool)]
    if missing:
        raise RuntimeError("Offline Linux image is missing: " + ", ".join(missing))
    from PIL import Image  # noqa: F401
    try:
        from compression import zstd  # noqa: F401
    except ImportError:
        from backports import zstd  # noqa: F401
    runtimes = subprocess.check_output(["dotnet", "--list-runtimes"], text=True)
    if not any(line.startswith("Microsoft.NETCore.App 10.") for line in runtimes.splitlines()):
        raise RuntimeError("Offline Linux image is missing .NET 10 runtime.")
    subprocess.run(["glslangValidator", "--version"], check=True, stdout=subprocess.DEVNULL)
    universal_sdk = os.environ.get("PS5_UNIVERSAL_SDK_DIR", "").strip()
    shared_hub_sdk = Path("/home/ps5builder/.cache/ps5-kit-v1")
    sdk = (
        options.get("sdk_dir")
        or (Path(universal_sdk) if universal_sdk else None)
        or (shared_hub_sdk if shared_hub_sdk.is_dir() else None)
        or installed_sdk()
    )
    if sdk is None:
        raise RuntimeError("Bundled PS5 SDK is missing. Use PS5RecompHub or extract the complete release ZIP.")
    options["sdk_dir"] = sdk
    verify_ps5_sdk(sdk)
    if not (shutil.which("glslangValidator") or shutil.which("glslang")):
        raise RuntimeError("Install glslang-tools inside WSL.")
    from scripts.build_nvn_ps5 import verify_vulkan_headers
    vk_root = verify_vulkan_headers(cli.resolve_upstream_root(), sdk)
    os.environ["ORBITALS_VULKAN_INCLUDE"] = str(vk_root)
    print(f"[ok] Compatible Vulkan headers verified: {vk_root}", flush=True)
    if action == "check":
        return cli.collect_readiness(
            title_dir=title_dir,
            shader_cache_dir=options.get("shader_cache_dir"),
            sdk_dir=sdk,
        )

    def progress(pct, message):
        print(PROGRESS + json.dumps([pct, message]), flush=True)

    raw_res = options.get("resolution") or options.get("res") or "1080"
    orb_res = _RES_MAP.get(str(raw_res).strip().lower(), str(raw_res))
    if "framegen" in options and options["framegen"] is not None:
        framegen = bool(options["framegen"])
    else:
        framegen = str(options.get("frame_gen", "on")).strip().lower() != "off"

    # Also unbuffer Python subprocesses launched by the build pipeline.
    os.environ["PYTHONUNBUFFERED"] = "1"
    game = cli.run_full_build(
        sdk_dir=sdk,
        game_dir=options.get("game_dir"),
        game_input=options.get("game_input"),
        title_dir=title_dir,
        shader_cache_dir=options.get("shader_cache_dir"),
        build_shaders=bool(options.get("build_shaders", options.get("include_shaders", False))),
        pack_ffpkg=pack_ffpkg,
        native_playstation_ui=bool(options.get("native_playstation_ui", False)),
        eboot_only=bool(options.get("eboot_only", False)),
        out_ffpkg=options.get("out_ffpkg") or options.get("ffpkg_out"),
        storage_root=str(options.get("storage_root") or "/data"),
        cover_image=options.get("cover_image"),
        logo_image=options.get("logo_image"),
        resolution=orb_res,
        ue_fps=int(options.get("ue_fps") or 30),
        framegen=framegen,
        accept_bottom=bool(options.get("accept_bottom", True)),
        game_language=options.get("game_language"),
        jobs=int(options.get("jobs") or 8),
        lang=str(options.get("lang") or "en"),
        progress_cb=progress,
    )
    return convert("-w", game)


if __name__ == "__main__":
    try:
        result = dispatch(sys.argv[1], json.loads(sys.stdin.readline()))
        print(RESULT + json.dumps(result), flush=True)
    except Exception as exc:
        sys.exit(str(exc))
