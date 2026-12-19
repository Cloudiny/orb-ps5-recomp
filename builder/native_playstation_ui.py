# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a local UI overlay from the user's dump; never ship cooked game assets."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from builder import PROJECT_ROOT

ASSETS = PROJECT_ROOT / "builder/assets/native_playstation_ui"
PAKS = Path("romfs/Orbitals/Content/Paks")
PATCH_NAMES = ("Orbitals-DualSense_P.pak", "Orbitals-DualSense_P.ucas",
               "Orbitals-DualSense_P.utoc")
LEGACY_LOCALIZATION_PATCH = "Orbitals-DualSense-Localization_P.pak"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pixel_address(x: int, y: int, width: int, block_height: int = 16) -> int:
    """Byte address for the observed BGRA8 Switch 2 UI layout (not generic Tegra)."""
    xb = x * 4
    gob = ((y // (8 * block_height)) * 512 * block_height * ((width * 4 + 63) // 64)
           + (xb // 64) * 512 * block_height + ((y % (8 * block_height)) // 8) * 512)
    return (gob + ((xb % 64) // 32) * 256 + ((y % 8) // 4) * 128
            + ((xb % 32) // 16) * 64 + ((y % 4) // 2) * 32 + (y % 2) * 16 + xb % 16)


def swizzle(data: bytes, width: int, height: int, *, decode: bool = False) -> bytes:
    if len(data) != width * height * 4 or width % 16 or height % 128:
        raise ValueError("Unsupported UI texture dimensions")
    result = bytearray(len(data))
    for y in range(height):
        for x in range(width):
            linear = (y * width + x) * 4
            tiled = pixel_address(x, y, width)
            src, dst = (tiled, linear) if decode else (linear, tiled)
            result[dst:dst + 4] = data[src:src + 4]
    return bytes(result)


def render_overlay(original: bytes, width: int, height: int, kind: str) -> bytes:
    """Recolour local geometry and draw geometric face symbols; no shipped game pixels."""
    from PIL import Image, ImageDraw
    if kind == "legend-ring":
        # Old platform silhouettes overlap PS glyphs. Keep controller highlights.
        return bytes(len(original))
    im = Image.frombytes("RGBA", (width, height), original, "raw", "BGRA")
    if kind == "ps-legend":
        if (width, height) != (128, 128):
            raise ValueError("Unexpected PS icon size")
        padded = Image.new("RGBA", im.size)
        padded.paste(im.resize((104, 104), Image.Resampling.LANCZOS), (12, 12))
        return padded.tobytes("raw", "BGRA")
    pixels = []
    # Pillow >= 12.1 replaces getdata(); retain support for older builders.
    get_pixels = getattr(im, "get_flattened_data", None)
    for r, g, b, a in (get_pixels() if get_pixels is not None else im.getdata()):
        grey = min(255, int((0.299 * r + 0.587 * g + 0.114 * b) * 0.85 + 30))
        pixels.append((grey, grey, grey, a))
    im.putdata(pixels)
    if kind in ("A", "B", "X", "Y"):
        # Replace the complete old glyph region. Preserve the local silhouette/alpha.
        alpha = im.getchannel("A")
        draw = ImageDraw.Draw(im)
        draw.ellipse((41, 41, 87, 87), fill=(128, 128, 128, 255))
        colour = (240, 240, 240, 255)
        if kind == "A":
            draw.ellipse((50, 50, 78, 78), outline=colour, width=4)
        elif kind == "B":
            draw.line((49, 49, 79, 79), fill=colour, width=4)
            draw.line((79, 49, 49, 79), fill=colour, width=4)
        elif kind == "X":
            draw.line((64, 49, 49, 79, 79, 79, 64, 49), fill=colour, width=4)
        else:
            draw.rectangle((50, 50, 78, 78), outline=colour, width=4)
        im.putalpha(alpha)
    return im.tobytes("raw", "BGRA")


def patch_texture(data: bytes, spec: dict) -> bytes:
    from PIL import Image
    width, height, start = spec["width"], spec["height"], spec["offset"]
    end = start + width * height * 4
    if end + 24 != len(data) or b"PF_B8G8R8A8\0" not in data[:start]:
        raise ValueError("Unexpected texture layout")
    source = spec["source"]
    if source.startswith("local-overlay:"):
        linear = swizzle(data[start:end], width, height, decode=True)
        linear = render_overlay(linear, width, height, source.split(":", 1)[1])
    else:
        with Image.open(ASSETS / source) as image:
            if image.size != (width, height) or image.mode != "RGBA":
                raise ValueError(f"Unexpected artwork format: {source}")
            linear = image.tobytes("raw", "BGRA")
    return data[:start] + swizzle(linear, width, height) + data[end:]


def patch_asset(data: bytes, recipe: dict) -> bytes:
    if len(data) != recipe["size"] or sha256(data) != recipe["uexp_sha256"]:
        raise ValueError(f"Unsupported or modified game asset: {recipe['path']}")
    if "texture" in recipe:
        return patch_texture(data, recipe["texture"])
    result = bytearray(data)
    for edit in recipe["edits"]:
        struct.pack_into("<" + edit["format"], result, edit["offset"], *edit["value"])
    if sha256(result) != recipe["result_sha256"]:
        raise ValueError(f"Numeric edit verification failed: {recipe['path']}")
    return bytes(result)


def patch_locres(data: bytes, *, language: str | None = None) -> bytes:
    """Change only isolated button letters in two v3 string-table entries."""
    magic = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
    if len(data) < 29 or data[:16] != magic or data[16] != 3:
        raise ValueError("Expected LocRes version 3")
    offset = struct.unpack_from("<q", data, 17)[0]
    if not 25 <= offset <= len(data) - 4:
        raise ValueError("Invalid LocRes table offset")
    count = struct.unpack_from("<i", data, offset)[0]
    if not 0 <= count <= (len(data) - offset - 4) // 8:
        raise ValueError("Invalid LocRes string count")
    pos, entries = offset + 4, []
    for _ in range(count):
        if pos + 4 > len(data):
            raise ValueError("Truncated LocRes string")
        start = pos
        n = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        size = n if n >= 0 else -n * 2
        if not size or pos + size + 4 > len(data):
            raise ValueError("Invalid LocRes string length")
        raw = data[pos:pos + size]
        terminator = b"\0" if n > 0 else b"\0\0"
        if not raw.endswith(terminator):
            raise ValueError("Unterminated LocRes string")
        text = raw[:-len(terminator)].decode("utf-8" if n > 0 else "utf-16-le")
        pos += size
        refs = data[pos:pos + 4]
        pos += 4
        entries.append((text, refs, data[start:pos]))
    if pos != len(data):
        raise ValueError("Unexpected LocRes trailing data")
    matches = [i for i, e in enumerate(entries) if e[0] == "Invert Face Bottom / Face Right"]
    if len(matches) != 1:
        raise ValueError("Unsupported localization table")
    i = matches[0]
    if i < 2 or i + 1 >= len(entries) or entries[i + 1][0] != "Invert Face Top / Face Left":
        raise ValueError("Unsupported localization entry order")
    changes = {}
    for j, mapping in ((i - 2, {"A": "○", "B": "×"}), (i - 1, {"Y": "□", "X": "△"})):
        text, refs, _ = entries[j]
        for old, new in mapping.items():
            text, replaced = re.subn(r"(?<![A-Za-z])" + old + r"(?![A-Za-z])", new, text)
            if replaced != 1:
                raise ValueError("Unexpected button label; refusing broad text replacement")
        if language == "fr-FR":
            # Native font renders geometric Unicode glyphs too small on console.
            # Short button names remain readable without enlarging the whole row.
            text = "Inverser rond / croix" if j == i - 2 else "Inverser carré / triangle"
        elif language == "en-US":
            text = "Invert Circle / Cross" if j == i - 2 else "Invert Square / Triangle"
        raw = (text + "\0").encode("utf-16-le")
        changes[j] = struct.pack("<i", -len(raw) // 2) + raw + refs
    return data[:offset + 4] + b"".join(changes.get(j, e[2]) for j, e in enumerate(entries))


def tool_path(name: str) -> str:
    value = os.environ.get("ORBITALS_" + name.upper(), name)
    found = shutil.which(value)
    if not found:
        raise RuntimeError(f"Native PlayStation UI requires {name}; see docs/native-playstation-ui.md")
    return found


def build_patch(paks: Path, output: Path, *, retoc: str | None = None,
                repak: str | None = None, log=print) -> Path:
    """Publish a complete three-file patch directory only after all verification succeeds."""
    retoc, repak = retoc or tool_path("retoc"), repak or tool_path("repak")
    paks, output = paks.resolve(), output.resolve()
    if output.is_relative_to(paks):
        raise ValueError("Patch output must be outside the source Paks directory")
    if output.exists():
        raise FileExistsError(f"Output must be new: {output}")
    for name in ("global.utoc", "global.ucas", "Orbitals-Switch2.utoc", "Orbitals-Switch2.ucas", "Orbitals-Switch2.pak"):
        if not (paks / name).is_file():
            raise FileNotFoundError(paks / name)
    if any((paks / name).exists() for name in (*PATCH_NAMES, LEGACY_LOCALIZATION_PATCH)):
        raise ValueError("Use an unmodified dump without a previous DualSense patch")
    recipe = json.loads((ASSETS / "recipe.json").read_text())
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".native-ui-", dir=output.parent) as temp:
        root = Path(temp)
        legacy, stage, localized, packed = (root / n for n in ("legacy", "stage", "localized", "packed"))
        packed.mkdir()
        cmd = [retoc, "to-legacy", str(paks), str(legacy), "--version", recipe["engine"], "--no-shaders"]
        for asset in recipe["assets"]:
            cmd += ["--filter", Path(asset["path"]).stem]
        log("[native-ui] Extracting selected assets locally...")
        subprocess.run(cmd, check=True)
        for asset in recipe["assets"]:
            rel = Path(asset["path"])
            header = (legacy / rel).read_bytes()
            if sha256(header) != asset["uasset_sha256"]:
                raise ValueError(f"Unsupported game/header version: {rel}")
            result = patch_asset((legacy / rel.with_suffix(".uexp")).read_bytes(), asset)
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(header)
            target.with_suffix(".uexp").write_bytes(result)
        shutil.copyfile(legacy / "scriptobjects.bin", stage / "scriptobjects.bin")
        for language in recipe["languages"]:
            rel = Path(f"Orbitals/Content/Localization/Game/{language}/Game.locres")
            data = subprocess.check_output([repak, "get", str(paks / "Orbitals-Switch2.pak"), rel.as_posix()])
            target = localized / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(patch_locres(data, language=language))
        subprocess.run([retoc, "to-zen", "--no-parallel", "--version", recipe["engine"], str(stage), str(packed / PATCH_NAMES[2])], check=True)
        subprocess.run([retoc, "verify", str(packed / PATCH_NAMES[2])], check=True)
        # Keep localization in the companion PAK of the mounted IoStore overlay.
        # The pinned retoc emits an empty companion; never discard future contents.
        members = subprocess.check_output([repak, "list", str(packed / PATCH_NAMES[0])])
        if members.strip():
            raise ValueError("Unexpected retoc companion PAK contents")
        (packed / PATCH_NAMES[0]).unlink()
        # repak's parallel producer otherwise writes entries in completion order.
        subprocess.run([repak, "pack", "--version", "V11", "--mount-point", "../../../", str(localized), str(packed / PATCH_NAMES[0])],
                       check=True, env=dict(os.environ, RAYON_NUM_THREADS="1"))
        for path in sorted(localized.rglob("*.locres")):
            actual = subprocess.check_output([repak, "get", str(packed / PATCH_NAMES[0]), path.relative_to(localized).as_posix()])
            if actual != path.read_bytes():
                raise ValueError("Localization archive round-trip failed")
        if {p.name for p in packed.iterdir()} != set(PATCH_NAMES):
            raise ValueError("Unexpected patch file set")
        for name in PATCH_NAMES:
            if not (packed / name).stat().st_size:
                raise ValueError(f"Empty patch output: {name}")
        packed.rename(output)
    log("[native-ui] 37 assets and 13 localization files prepared; PS5 visual tests pending.")
    return output


def prepare_game(game: Path, work: Path, *, log=print) -> Path:
    """Prepare a separate loose game view. Source files are never modified."""
    from builder.ffpkg import _link_or_copy_tree
    from builder.romfs_image import iter_romfs_files
    from PIL import Image  # noqa: F401 -- fail before copying a large dump
    retoc, repak = tool_path("retoc"), tool_path("repak")
    game, work = game.resolve(), work.resolve()
    if work == game or work.is_relative_to(game):
        raise ValueError("Native UI work directory must be outside the source dump")
    work.mkdir(parents=True, exist_ok=True)
    # A unique directory prevents an enabled build from contaminating a later disabled build.
    root = Path(tempfile.mkdtemp(prefix="native-ui-", dir=work))
    try:
        view = root / "game"
        _link_or_copy_tree(game / "exefs", view / "exefs")
        image = game / "romfs.bin"
        if image.is_file():
            log("[native-ui] Expanding RomFS into a separate local build directory...")
            with image.open("rb") as stream:
                files = list(iter_romfs_files(stream))
                for name, offset, size in files:
                    target = view / "romfs" / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    stream.seek(offset)
                    with target.open("xb") as out:
                        remaining = size
                        while remaining:
                            data = stream.read(min(remaining, 1024 * 1024))
                            if not data:
                                raise ValueError("Truncated RomFS member")
                            out.write(data)
                            remaining -= len(data)
        else:
            _link_or_copy_tree(game / "romfs", view / "romfs")
        if (game / "ent_table.bin").is_file():
            shutil.copyfile(game / "ent_table.bin", view / "ent_table.bin")
        patch = build_patch(view / PAKS, root / "patch", retoc=retoc, repak=repak, log=log)
        for name in PATCH_NAMES:
            shutil.copyfile(patch / name, view / PAKS / name)
        return view
    except BaseException:
        shutil.rmtree(root)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paks", type=Path, required=True, help="Unmodified local romfs/Orbitals/Content/Paks")
    parser.add_argument("--output", type=Path, required=True, help="New private output directory; never commit it")
    args = parser.parse_args()
    build_patch(args.paks, args.output)


if __name__ == "__main__":
    main()
