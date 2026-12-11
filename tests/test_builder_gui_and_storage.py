# orbitals-ps5-recomp — Tests for PS5 storage auto-detection and Retro-Anime Builder GUI.
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from pathlib import Path

import pytest

from builder.ffpkg import build_ffpkg, resolve_ufs2tool_dll
from builder.ftp_deploy import (
    ProtectedSavePathError,
    _assert_writable_remote,
    deploy_ffpkg,
    deploy_full_title,
    detect_ps5_storage,
)
from builder.gui import UI_STRINGS, format_ps5_structure_tree


class _FakeFtp:
    def __init__(self, existing_dirs: set[str]) -> None:
        self.existing = existing_dirs
        self.connected = False

    def connect(self, host: str, port: int, timeout: float = 8.0) -> None:
        self.connected = True

    def login(self) -> None:
        pass

    def set_pasv(self, on: bool) -> None:
        pass

    def cwd(self, path: str) -> None:
        if path not in self.existing:
            raise OSError(f"550 {path} not found")

    def quit(self) -> None:
        pass


def test_detect_ps5_storage_finds_internal_m2_and_usb() -> None:
    targets = detect_ps5_storage(
        "192.0.2.10",
        2121,
        ftp_factory=lambda: _FakeFtp({"/data", "/mnt/ext1", "/mnt/usb0"}),
    )
    roots = [t.root for t in targets]
    assert roots == ["/data", "/mnt/ext1", "/mnt/usb0"]
    assert targets[1].title_root == "/mnt/ext1/homebrew/PPSA99201"
    assert targets[1].data_root == "/mnt/ext1/orbitals-ps5"


def test_storage_root_m2_deploy_and_save_protection(tmp_path: Path) -> None:
    title = tmp_path / "PPSA99201"
    (title / "sce_module").mkdir(parents=True)
    (title / "sce_sys").mkdir(parents=True)
    (title / "eboot.bin").write_bytes(b"eboot")
    (title / "sce_module" / "libc.prx").write_bytes(b"libc")
    (title / "sce_sys" / "param.json").write_text("{}", encoding="utf-8")

    res = deploy_full_title(
        "192.0.2.10",
        2121,
        title,
        storage_root="/mnt/ext1",
        dry_run=True,
    )
    assert res.uploaded[0] == "/mnt/ext1/homebrew/PPSA99201/eboot.bin"
    assert res.uploaded[-1] == "/mnt/ext1/homebrew/PPSA99201/sce_sys/param.json"

    with pytest.raises(ProtectedSavePathError):
        _assert_writable_remote("/mnt/ext1/orbitals-ps5/saves/slot0.sav")


def test_gui_strings_bilingual_and_no_xci_keys_or_mods() -> None:
    assert set(UI_STRINGS["en"].keys()) == set(UI_STRINGS["es"].keys())
    for lang in ("en", "es"):
        joined = "\n".join(UI_STRINGS[lang].values()).lower()
        assert "prod.keys" not in joined
        assert "gamebanana" not in joined
    tree = format_ps5_structure_tree("/mnt/ext1", "es")
    assert "/mnt/ext1/homebrew/PPSA99201/" in tree
    assert "/mnt/ext1/orbitals-ps5/" in tree
    assert "saves/" in tree


def test_gui_verify_kit_and_connected_reconnect_labels(monkeypatch) -> None:
    import os

    pyqt6 = pytest.importorskip("PyQt6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from builder.gui import PS5OrbitalsBuilderWindow

    app = pyqt6.QApplication.instance() or pyqt6.QApplication([])
    win = PS5OrbitalsBuilderWindow(lang="en", auto_connect_modal=False)
    if os.name == "nt":
        from builder import cli, wsl_backend

        def invoke(action, options, progress=None, cancel_file=None):
            assert action == "check"
            return cli.collect_readiness(**options)

        monkeypatch.setattr(wsl_backend, "_invoke", invoke)

    win._on_verify()
    _wait_for_verification(win)
    assert "SDK" in win.log_box.toPlainText() or "kit" in win.log_box.toPlainText().lower()

    win._connected = True
    win._refresh_status_card()
    assert "Connected" in win.btn_connect_sb.text()
    assert "Reconnect" in win.btn_connect_page.text()

    win.set_language("es")
    assert "Conectado" in win.btn_connect_sb.text()
    assert "Reconectar" in win.btn_connect_page.text()
    win.close()
    app.processEvents()


def test_gui_apply_artwork_reports_unusable_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtGui import QImage
    from builder.gui import PS5OrbitalsBuilderWindow

    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = PS5OrbitalsBuilderWindow(lang="en", auto_connect_modal=False)
    try:
        cover = tmp_path / "cover.png"
        image = QImage(1, 1, QImage.Format.Format_RGB32)
        image.fill(0)
        assert image.save(str(cover))
        target = tmp_path / "existing-file"
        target.write_bytes(b"keep")
        window.cover_edit.setText(str(cover))
        window.out_edit.setText(str(target))

        window._on_apply_artwork()
        _wait_for_artwork_result(window)

        log = window.log_box.toPlainText()
        assert "[err] Artwork failed:" in log and str(target) in log
        assert target.read_bytes() == b"keep"
    finally:
        window.close()
        app.processEvents()


@pytest.mark.parametrize("pack", [False, True])
def test_build_reads_settings_on_the_gui_thread(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pack: bool) -> None:
    from threading import get_ident
    from unittest.mock import Mock

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    from builder import gui

    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = gui.PS5OrbitalsBuilderWindow(lang="en", auto_connect_modal=False)
    build = Mock(return_value=tmp_path)
    send_package, send_title = Mock(), Mock()
    monkeypatch.setattr(gui, "run_full_build", build)
    monkeypatch.setattr(gui, "deploy_ffpkg", send_package)
    monkeypatch.setattr(gui, "deploy_full_title", send_title)
    gui_thread = get_ident()
    off_thread = []

    def watch(widget, method):
        value = getattr(widget, method)()

        def read():
            if get_ident() != gui_thread:
                off_thread.append(method)
            return value

        monkeypatch.setattr(widget, method, read)

    try:
        artwork = tmp_path / "cover.png"
        artwork.touch()
        window.game_edit.setText(str(tmp_path))
        window.cover_edit.setText(str(artwork))
        window.logo_edit.setText(str(artwork))
        window.chk_ffpkg.setChecked(pack)
        assert not window.chk_native_ui.isChecked()
        window.chk_native_ui.setChecked(True)
        window.chk_pretranslate.setChecked(False)
        window.res_combo.setCurrentIndex(window.res_combo.findData("1440"))
        window.ip_edit.setText(" 192.0.2.1 ")
        window.port_spin.setValue(3456)
        watch(window.chk_ffpkg, "isChecked")
        watch(window.chk_native_ui, "isChecked")
        watch(window.chk_pretranslate, "isChecked")
        watch(window.res_combo, "currentData")
        watch(window.ip_edit, "text")
        watch(window.port_spin, "value")

        window.btn_build_deploy.click()
        assert window._worker.wait(3000)
        app.processEvents()

        assert off_thread == []
        build.assert_called_once()
        assert build.call_args.kwargs["build_shaders"] is False
        assert build.call_args.kwargs["pack_ffpkg"] is pack
        assert build.call_args.kwargs["native_playstation_ui"] is True
        assert build.call_args.kwargs["resolution"] == "1440"
        sent, unused = (send_package, send_title) if pack else (send_title, send_package)
        unused.assert_not_called()
        sent.assert_called_once()
        assert sent.call_args.args[:2] == ("192.0.2.1", 3456)
        assert sent.call_args.kwargs["storage_root"] == window._active_storage.root
    finally:
        window.close()

def test_build_and_dry_deploy_ffpkg_shadowmountplus(tmp_path: Path) -> None:
    import shutil
    import subprocess

    dll = resolve_ufs2tool_dll()
    assert dll.is_file()
    if shutil.which("dotnet") is None:
        pytest.skip("dotnet runtime not available")

    title = tmp_path / "PPSA99201"
    (title / "sce_module").mkdir(parents=True)
    (title / "sce_sys").mkdir(parents=True)
    (title / "eboot.bin").write_bytes(b"ELF_DUMMY")
    (title / "sce_module" / "libc.prx").write_bytes(b"LIBC")
    (title / "sce_sys" / "param.json").write_text('{"titleId":"PPSA99201"}', encoding="utf-8")
    (title / "Orbitals.ini").write_text("[Video]\nHeight=1080\n", encoding="utf-8")

    game = tmp_path / "game"
    (game / "exefs").mkdir(parents=True)
    (game / "romfs").mkdir(parents=True)
    (game / "exefs" / "main.npdm").write_bytes(b"META")
    (game / "romfs" / "asset.pak").write_bytes(b"ROMFS_DATA")
    (game / "ent_table.bin").write_bytes(b"ENT0")

    sc = tmp_path / "shader_cache"
    sc.mkdir()
    (sc / "orbitals_shaders.pack").write_bytes(b"SHPK")

    out_ffpkg = tmp_path / "out" / "PPSA99201.ffpkg"
    res_path = build_ffpkg(
        title,
        game_dir=game,
        shader_cache_dir=sc,
        out_ffpkg=out_ffpkg,
    )
    assert res_path == out_ffpkg
    assert out_ffpkg.is_file() and out_ffpkg.stat().st_size > 65536

    info = subprocess.run(
        ["dotnet", str(dll), "info", str(out_ffpkg)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "0x19540119" in info.stdout

    dep = deploy_ffpkg("192.0.2.10", 2121, out_ffpkg, storage_root="/mnt/ext1", dry_run=True)
    assert dep.uploaded == ["/mnt/ext1/homebrew/PPSA99201.ffpkg"]

    # Also test real upload codepath with a mock FTP client (catches upload_file signature mismatches)
    stored: list[str] = []
    renamed: list[tuple[str, str]] = []

    class _MockUploadFtp(_FakeFtp):
        def mkd(self, path: str) -> None:
            pass

        def delete(self, path: str) -> None:
            pass

        def storbinary(self, cmd: str, fp: object, blocksize: int = 8192) -> None:
            stored.append(cmd)

        def rename(self, source: str, destination: str) -> None:
            renamed.append((source, destination))

        def sendcmd(self, cmd: str) -> str:
            return "200 OK"

    dep_live = deploy_ffpkg(
        "192.0.2.10",
        2121,
        out_ffpkg,
        storage_root="/mnt/ext1",
        dry_run=False,
        ftp_factory=lambda: _MockUploadFtp({"/mnt/ext1", "/mnt/ext1/homebrew"}),
    )
    assert dep_live.uploaded == ["/mnt/ext1/homebrew/PPSA99201.ffpkg"]
    assert len(renamed) == 1
    temporary, published = renamed[0]
    assert stored == [f"STOR {temporary}"]
    assert temporary.endswith(".part") and published == dep_live.uploaded[0]

    tree = format_ps5_structure_tree("/mnt/ext1", "es", ffpkg=True)
    assert "/mnt/ext1/homebrew/PPSA99201.ffpkg" in tree
    assert "/app0" in tree
    assert "/data/orbitals-ps5/" in tree


def test_gui_blocks_build_without_cover_and_logo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    pyqt6 = pytest.importorskip("PyQt6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from builder.gui import PS5OrbitalsBuilderWindow

    warnings: list[str] = []
    monkeypatch.setattr(pyqt6.QMessageBox, "warning", lambda _p, _t, msg: warnings.append(msg))

    app = pyqt6.QApplication.instance() or pyqt6.QApplication([])
    win = PS5OrbitalsBuilderWindow(lang="es", auto_connect_modal=False)
    win.game_edit.setText(str(tmp_path))
    win._on_build(deploy_after=False)
    assert win._worker is None
    assert win.stack.currentIndex() == 1
    assert any("Cover" in w and "Logo" in w for w in warnings)
    assert not win.windowIcon().isNull()
    win.close()
    app.processEvents()


@pytest.mark.parametrize(("lang", "fail"), [("en", False), ("es", True)])
def test_window_waits_for_build_before_closing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lang: str, fail: bool
) -> None:
    from threading import Event

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    from builder import gui

    release = Event()

    def build(**_kwargs: object) -> Path:
        if not release.wait(5):
            raise RuntimeError("test timed out")
        if fail:
            raise RuntimeError("build failed")
        return tmp_path

    monkeypatch.setattr(gui, "run_full_build", build)
    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = gui.PS5OrbitalsBuilderWindow(lang=lang, auto_connect_modal=False)
    artwork = tmp_path / "cover.png"
    artwork.touch()
    window.game_edit.setText(str(tmp_path))
    window.cover_edit.setText(str(artwork))
    window.logo_edit.setText(str(artwork))
    window.show()
    window.btn_build.click()
    try:
        assert not window.close()
        assert window.isVisible()
        assert UI_STRINGS[lang]["close_while_busy"] in window.log_box.toPlainText()
        release.set()
        assert window._worker.wait(3000)
        assert not window.close()  # The result is still queued on the GUI thread.
        app.processEvents()
        assert ("[err] build failed" if fail else "[ok] PS5 build") in window.log_box.toPlainText()
        assert window.close()
    finally:
        release.set()
        window._worker.wait(3000)
        app.processEvents()
        window.close()


def test_resolve_sdk_from_appimage_out_dir_and_apply_artwork(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os
    from PIL import Image

    from builder import cli as cli_mod

    # Simulate double-clicking AppImage inside <repo>/out/
    fake_repo = tmp_path / "repo"
    fake_sdk = fake_repo / "third_party" / "ps5-sdk"
    for rel in ("kit/kit.json", "tools/bin/clang", "tools/bin/ld.lld", "tools/bin/ps5-native-tool"):
        p = fake_sdk / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    fake_out = fake_repo / "out"
    fake_out.mkdir(parents=True, exist_ok=True)
    fake_ai = fake_out / "PS5OrbitalsBuilder.AppImage"
    fake_ai.write_bytes(b"AI")

    monkeypatch.setenv("ORBITALS_APPIMAGE_ROOT", str(tmp_path / "ro_mount"))
    monkeypatch.setenv("APPIMAGE", str(fake_ai))
    monkeypatch.delenv("ORBITALS_PS5_SDK_SRC", raising=False)
    monkeypatch.setattr(cli_mod, "SDK_DIR", tmp_path / "ro_mount" / "third_party" / "ps5-sdk")
    monkeypatch.chdir(fake_out)

    assert cli_mod.resolve_sdk_dir() == fake_sdk
    assert cli_mod.default_title_dir() == fake_out / "PPSA99201"

    # Also test GUI _on_apply_artwork() with real PNG cover + logo
    pyqt6 = pytest.importorskip("PyQt6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from builder.gui import PS5OrbitalsBuilderWindow

    cov = tmp_path / "cover.png"
    log = tmp_path / "logo.png"
    Image.new("RGBA", (64, 64), (20, 40, 80, 255)).save(cov)
    Image.new("RGBA", (32, 32), (240, 80, 60, 255)).save(log)

    app = pyqt6.QApplication.instance() or pyqt6.QApplication([])
    win = PS5OrbitalsBuilderWindow(lang="en", auto_connect_modal=False)
    win.out_edit.setText(str(tmp_path / "out_art"))
    win.cover_edit.setText(str(cov))
    win.logo_edit.setText(str(log))
    win._on_apply_artwork()
    _wait_for_artwork_result(win)
    sce_sys = tmp_path / "out_art" / "PPSA99201" / "sce_sys"
    assert (sce_sys / "icon0.png").is_file()
    assert (sce_sys / "pic0.dds").is_file()
    assert (sce_sys / "pic1.dds").is_file()
    assert "[err]" not in win.log_box.toPlainText()

    # Verify progress bar + strict button & stack locking while busy and unlock on finish/fail
    win._set_busy(True, label="PS5 Build...")
    assert not win.progress_bar.isHidden()
    for w in (
        win.stack,
        win.btn_es,
        win.btn_en,
        win.btn_connect_sb,
        win.btn_verify,
        win.btn_ftp_only,
        win.btn_build,
        win.btn_build_deploy,
        win.btn_apply_art,
    ):
        assert not w.isEnabled()
    win._on_progress(55, "[4/7] Linking eboot.bin...")
    assert win.progress_bar.value() == 55
    assert "Linking eboot.bin" in win.log_box.toPlainText()
    win._on_task_failed("simulated error")
    for w in (
        win.stack,
        win.btn_es,
        win.btn_en,
        win.btn_connect_sb,
        win.btn_verify,
        win.btn_ftp_only,
        win.btn_build,
        win.btn_build_deploy,
        win.btn_apply_art,
    ):
        assert w.isEnabled()
    assert win.progress_bar.isHidden()
    win.close()
    app.processEvents()





def test_appimage_desktop_icon_matches_gui_master(tmp_path):
    from PIL import Image
    from builder import BUILDER_ICON
    from scripts.make_appimage import _write_icon

    path = _write_icon(tmp_path)
    assert path.read_bytes() == (tmp_path / ".DirIcon").read_bytes()
    with Image.open(BUILDER_ICON) as master, Image.open(path) as linux_icon:
        assert master.size == (1024, 1024)
        assert master.getpixel((0, 0))[3] == 0
        expected = master.resize((256, 256), Image.Resampling.LANCZOS)
        assert linux_icon.tobytes() == expected.tobytes()


def _wait_for_artwork_result(window):
    import time
    from PyQt6.QtTest import QTest

    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        log = window.log_box.toPlainText()
        if (
            "Applied auto-sized PS5 artwork" in log
            or "[err] Artwork failed:" in log
        ):
            return
        QTest.qWait(25)

    raise AssertionError("Artwork worker did not report completion.")


def _wait_for_verification(window):
    import time
    from PyQt6.QtTest import QTest

    deadline = time.monotonic() + 10
    while window._is_busy():
        if time.monotonic() >= deadline:
            raise AssertionError("Verify Kit worker timed out")
        QTest.qWait(20)

    assert "[err]" not in window.log_box.toPlainText()
