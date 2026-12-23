# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic fixtures only: no game data is stored in this test suite."""
import json
from pathlib import Path
import struct
import subprocess

import pytest

from builder import native_playstation_ui as ui
from romfs_fixture import make_image


def locres(strings):
    header = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b") + b"\x03" + struct.pack("<q", 25)
    return header + struct.pack("<i", len(strings)) + b"".join(
        struct.pack("<i", len(s.encode()) + 1) + s.encode() + b"\0" + struct.pack("<i", 1)
        for s in strings
    )


def test_localization_changes_tokens_not_words():
    data = locres(["Unrelated Buttons A / B", "Invert Buttons A / B", "Invert Buttons Y / X",
                   "Invert Face Bottom / Face Right", "Invert Face Top / Face Left"])
    result = ui.patch_locres(data)
    assert b"Unrelated Buttons A / B\0" in result
    assert "Invert Buttons ○ / ×\0".encode("utf-16-le") in result
    assert "Invert Buttons □ / △\0".encode("utf-16-le") in result
    assert "×uttons".encode("utf-16-le") not in result
    assert result[:29] == data[:29]


@pytest.mark.parametrize("data", [b"", b"x" * 100, locres(["unrelated"]),
                                  locres(["A/B", "Y/X", "Invert Face Bottom / Face Right"]),
                                  locres(["A/B", "Y/X", "Invert Face Bottom / Face Right",
                                          "Invert Face Top / Face Left"])[:-1]])
def test_bad_localization_is_rejected(data):
    with pytest.raises(ValueError):
        ui.patch_locres(data)


def test_swizzle_known_addresses_and_roundtrip():
    # Independent addresses recovered against the contributor's original PNG.
    for x, y, expected in ((0, 0, 0), (1, 0, 4), (4, 0, 64), (0, 2, 32),
                           (0, 4, 128), (8, 0, 256), (0, 8, 512), (16, 0, 8192)):
        assert ui.pixel_address(x, y, 128) == expected
    data = b"".join(struct.pack("<I", i) for i in range(128 * 128))
    assert ui.swizzle(ui.swizzle(data, 128, 128), 128, 128, decode=True) == data


def test_scalar_patch_rejects_wrong_source():
    data = struct.pack("<3f", 0, 0, 0)
    result = struct.pack("<3f", 0, 0.1, 0.5)
    spec = {"size": len(data), "path": "synthetic", "uexp_sha256": ui.sha256(data),
            "result_sha256": ui.sha256(result),
            "edits": [{"offset": 0, "format": "3f", "value": [0, 0.1, 0.5]}]}
    assert ui.patch_asset(data, spec) == result
    with pytest.raises(ValueError, match="Unsupported"):
        ui.patch_asset(b"x" + data[1:], spec)


def test_texture_preserves_header_tail_and_source_alpha():
    from PIL import Image
    image = Image.new("RGBA", (128, 128), (117, 117, 117, 213))
    header = b"PF_B8G8R8A8\0".ljust(128, b"\0")
    data = header + ui.swizzle(image.tobytes("raw", "BGRA"), 128, 128) + b"t" * 24
    spec = {"width": 128, "height": 128, "offset": 128, "source": "local-overlay:A"}
    result = ui.patch_texture(data, spec)
    assert result[:128] == header and result[-24:] == b"t" * 24
    assert len(result) == len(data)
    linear = ui.swizzle(result[128:-24], 128, 128, decode=True)
    assert linear[3::4] == bytes([213]) * (128 * 128)


@pytest.mark.parametrize("image", [False, True])
def test_separate_game_view_preserves_source(tmp_path, monkeypatch, image):
    game = tmp_path / "dump"
    (game / "exefs").mkdir(parents=True)
    (game / "exefs/main").write_bytes(b"executable fixture")
    rel = "Orbitals/Content/Paks/fixture.pak"
    if image:
        (game / "romfs.bin").write_bytes(make_image({rel: b"source"}, False))
    else:
        path = game / "romfs" / rel
        path.parent.mkdir(parents=True)
        path.write_bytes(b"source")
    before = {p.relative_to(game): p.read_bytes() for p in game.rglob("*") if p.is_file()}
    monkeypatch.setattr(ui, "tool_path", lambda name: name)

    def build(paks, output, **kwargs):
        assert (paks / "fixture.pak").read_bytes() == b"source"
        output.mkdir()
        for name in ui.PATCH_NAMES:
            (output / name).write_bytes(b"synthetic patch")
        return output

    monkeypatch.setattr(ui, "build_patch", build)
    view = ui.prepare_game(game, tmp_path / "work", log=lambda m: None)
    assert (view / ui.PAKS / ui.PATCH_NAMES[0]).read_bytes() == b"synthetic patch"
    assert not (view / "romfs.bin").exists()
    assert before == {p.relative_to(game): p.read_bytes() for p in game.rglob("*") if p.is_file()}
    assert view != game


def test_prepare_failure_cleans_work_and_preserves_source(tmp_path, monkeypatch):
    game = tmp_path / "dump"
    (game / "exefs").mkdir(parents=True)
    (game / "romfs").mkdir()
    monkeypatch.setattr(ui, "tool_path", lambda name: name)
    def fail(*args, **kwargs):
        raise ValueError("unsupported fixture")
    monkeypatch.setattr(ui, "build_patch", fail)
    with pytest.raises(ValueError, match="unsupported"):
        ui.prepare_game(game, tmp_path / "work")
    assert list((tmp_path / "work").iterdir()) == []
    assert (game / "romfs").is_dir()


def test_external_tool_failure_does_not_publish_partial_patch(tmp_path, monkeypatch):
    paks = tmp_path / "paks"
    paks.mkdir()
    for name in ("global.utoc", "global.ucas", "Orbitals-Switch2.utoc", "Orbitals-Switch2.ucas", "Orbitals-Switch2.pak"):
        (paks / name).write_bytes(b"fixture")
    output = tmp_path / "output"
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])
    monkeypatch.setattr(ui.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        ui.build_patch(paks, output, retoc="retoc", repak="repak")
    assert not output.exists()
    assert not list(tmp_path.glob(".native-ui-*"))


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("fast", [False, True])
def test_builder_option_passes_selected_game_to_packager(tmp_path, monkeypatch, enabled, fast):
    from builder import cli
    source, prepared = tmp_path / "source", tmp_path / "prepared"
    monkeypatch.setattr(cli, "_is_valid_sdk", lambda p: True)
    monkeypatch.setattr(cli, "_linux_sdk_on_other_host", lambda p: False)
    monkeypatch.setattr(cli, "_is_valid_upstream", lambda p: True)
    monkeypatch.setattr(cli, "resolve_game_source", lambda *a, **k: source)
    calls = []
    monkeypatch.setattr(ui, "prepare_game", lambda *a, **k: calls.append(a[0]) or prepared)
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: None)
    packages = []
    monkeypatch.setattr(cli, "build_ffpkg", lambda *a, **k: packages.append(k["game_dir"]))
    result = cli.run_full_build(sdk_dir=tmp_path / "sdk", game_dir=source,
                                title_dir=tmp_path / "title", pack_ffpkg=True,
                                native_playstation_ui=enabled, eboot_only=fast)
    prepare = enabled and not fast
    assert calls == ([source] if prepare else [])
    assert result == (prepared if prepare else source)
    assert packages == ([] if fast else [result])
    assert cli.build_parser().parse_args([]).native_playstation_ui is False


def test_recipe_and_artwork_directory_contains_no_cooked_resources():
    recipe = json.loads((ui.ASSETS / "recipe.json").read_text())
    assert len(recipe["assets"]) == 37
    assert len(recipe["languages"]) == 13
    assert {p.suffix for p in ui.ASSETS.iterdir()} <= {".json", ".png", ".md"}


def test_overlay_uses_new_pillow_pixel_api_without_changing_output(monkeypatch):
    from PIL import Image
    source = bytes((20, 80, 160, 213)) * (128 * 128)
    expected = ui.render_overlay(source, 128, 128, 'A')
    calls = []

    def flattened(image):
        calls.append(True)
        return tuple(image.getpixel((x, y))
                     for y in range(image.height) for x in range(image.width))

    def deprecated(image, *args, **kwargs):
        raise AssertionError('Deprecated getdata must not be used with the new API')

    monkeypatch.setattr(Image.Image, 'get_flattened_data', flattened, raising=False)
    monkeypatch.setattr(Image.Image, 'getdata', deprecated)
    assert ui.render_overlay(source, 128, 128, 'A') == expected
    assert calls


def test_previous_localization_only_patch_is_rejected(tmp_path):
    paks = tmp_path / 'paks'
    paks.mkdir()
    for name in ('global.utoc', 'global.ucas', 'Orbitals-Switch2.utoc',
                 'Orbitals-Switch2.ucas', 'Orbitals-Switch2.pak',
                 ui.LEGACY_LOCALIZATION_PATCH):
        (paks / name).write_bytes(b'synthetic')
    with pytest.raises(ValueError, match='previous DualSense patch'):
        ui.build_patch(paks, tmp_path / 'output', retoc='unused', repak='unused')
    assert not (tmp_path / 'output').exists()


def test_french_button_names_are_readable_and_scoped():
    data = locres(["Texte intact A / B", "Inverser les boutons A / B",
                   "Inverser les boutons Y / X", "Invert Face Bottom / Face Right",
                   "Invert Face Top / Face Left"])
    result = ui.patch_locres(data, language="fr-FR")
    assert b"Texte intact A / B\0" in result
    assert "Inverser rond / croix\0".encode("utf-16-le") in result
    assert "Inverser carré / triangle\0".encode("utf-16-le") in result
    assert result[:29] == data[:29]
    english = ui.patch_locres(data, language="en-US")
    assert "Invert Circle / Cross\0".encode("utf-16-le") in english
    assert "Invert Square / Triangle\0".encode("utf-16-le") in english
    other = ui.patch_locres(data, language="de-DE")
    assert "Inverser les boutons ○ / ×\0".encode("utf-16-le") in other

def test_legend_ring_only():
    data = bytes([220,200,190,255])*128*128
    assert not any(ui.render_overlay(data,128,128,"legend-ring"))
    assert any(ui.render_overlay(data,128,128,"ZR")[3::4])


def test_ps_legend_inset_and_colour():
    from PIL import Image
    raw = bytes([80,130,225,255])*128*128
    rgba = ui.render_overlay(raw,128,128,"ps-legend")
    image = Image.frombytes("RGBA",(128,128),rgba,"raw","BGRA")
    assert image.getbbox() == (12,12,116,116)
    assert image.getpixel((64,64)) == (225,130,80,255)


@pytest.mark.parametrize("options, expected", [
    ({}, False),
    ({"native_playstation_ui": False}, False),
    ({"native_playstation_ui": True}, True),
])
def test_headless_ui_option(tmp_path, monkeypatch, options, expected):
    import os
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock
    from builder import wsl_entry as entry

    monkeypatch.setattr(entry.os, "environ", os.environ.copy())
    monkeypatch.setattr(entry.platform, "release", lambda: "WSL2")
    monkeypatch.setattr(entry.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(entry, "_verify_wsl_image_marker", lambda: None)
    monkeypatch.setattr(entry.shutil, "which", lambda name: name)
    monkeypatch.setitem(sys.modules, "compression", SimpleNamespace(zstd=None))
    monkeypatch.setitem(sys.modules, "scripts.build_nvn_ps5", SimpleNamespace(
        verify_vulkan_headers=lambda *args: tmp_path))
    monkeypatch.setattr(entry, "verify_ps5_sdk", lambda sdk: None)
    monkeypatch.setattr(entry, "subprocess", SimpleNamespace(
        check_output=lambda *a, **k: "Microsoft.NETCore.App 10.0.0",
        run=Mock(), DEVNULL=subprocess.DEVNULL))
    monkeypatch.setattr(entry, "convert", lambda direction, path: str(path))
    build = Mock(return_value=tmp_path)
    monkeypatch.setattr(entry.cli, "run_full_build", build)
    entry.dispatch("build", dict(options, sdk_dir=tmp_path, title_dir=tmp_path))
    assert build.call_args.kwargs["native_playstation_ui"] is expected
