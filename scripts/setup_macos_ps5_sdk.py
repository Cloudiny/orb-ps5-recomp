#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage a Darwin-native PS5 SDK overlay for Apple Silicon hosts.

The published ps5-kit-v1 host tools are Linux x86-64 ELFs. This helper keeps the
kit sysroot/libraries and replaces tools/bin with Mach-O clang/lld/llvm-nm/llvm-ar
plus a locally built ps5-native-tool.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KIT = PROJECT_ROOT.parent / "ps5-kit"
DEFAULT_DEST = PROJECT_ROOT.parent / "ps5-kit-macos"
DEFAULT_LLVM = PROJECT_ROOT.parent / "macos-toolchain" / "llvm" / "LLVM-23.1.1-macOS-ARM64"
DEFAULT_NATIVE = PROJECT_ROOT.parent / "macos-toolchain" / "bin" / "ps5-native-tool"

HOST_TOOLS = ("clang", "clang++", "ld.lld", "llvm-nm", "llvm-ar")


def _require_macho(path: Path) -> None:
    data = path.read_bytes()[:4]
    if data not in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe"):
        raise SystemExit(f"{path} is not a Mach-O host binary")


def stage_macos_sdk(
    *,
    kit_src: Path,
    dest: Path,
    llvm_root: Path,
    native_tool: Path,
) -> Path:
    if sys.platform != "darwin":
        raise SystemExit("setup_macos_ps5_sdk.py is only needed on macOS")
    kit_json = kit_src / "kit" / "kit.json"
    if not kit_json.is_file():
        raise SystemExit(f"PS5 kit sysroot not found at {kit_src}")
    for name in HOST_TOOLS:
        tool = llvm_root / "bin" / name
        if not tool.is_file():
            raise SystemExit(f"Missing Darwin LLVM tool: {tool}")
        _require_macho(tool)
    if not native_tool.is_file():
        raise SystemExit(f"Missing Darwin ps5-native-tool: {native_tool}")
    _require_macho(native_tool)

    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)
    dest.mkdir(parents=True)
    (dest / "tools" / "bin").mkdir(parents=True)
    os.symlink(kit_src / "kit", dest / "kit", target_is_directory=True)
    for name in HOST_TOOLS:
        os.symlink(llvm_root / "bin" / name, dest / "tools" / "bin" / name)
    shutil.copy2(native_tool, dest / "tools" / "bin" / "ps5-native-tool")
    (dest / "tools" / "bin" / "ps5-native-tool").chmod(0o755)
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit-src", type=Path, default=DEFAULT_KIT)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--llvm-root", type=Path, default=DEFAULT_LLVM)
    parser.add_argument("--native-tool", type=Path, default=DEFAULT_NATIVE)
    args = parser.parse_args(argv)
    staged = stage_macos_sdk(
        kit_src=args.kit_src.expanduser().resolve(),
        dest=args.dest.expanduser(),
        llvm_root=args.llvm_root.expanduser().resolve(),
        native_tool=args.native_tool.expanduser().resolve(),
    )
    print(f"[ok] Darwin PS5 SDK ready at {staged}")
    print("Point the builder at it with:")
    print(f"  export ORBITALS_PS5_SDK_SRC={staged}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
