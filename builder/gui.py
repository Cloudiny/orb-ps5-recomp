# orbitals-ps5-recomp — Bilingual ES/EN PyQt6 GUI for PS5OrbBuilder (Retro-Anime Cosmic HUD theme).
# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop GUI (PS5OrbitalsBuilderWindow) for building and safely deploying PPSA99201."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from builder import BUILDER_ICON, PROJECT_ROOT, TITLE_ID, __version__
from builder.build_cancel import BuildCancelled, CancelRequest
from builder.artwork import ArtworkOptions, generate_orbitals_artwork
from builder.bc7_dds import generate_ps5_home_dds
from builder.progress_detail import detail_from_message
from builder.artwork_task import generate_artwork as run_artwork
from builder.cli import (
    collect_readiness,
    default_shaders_dir,
    default_title_dir,
    deploy_title_from_input,
    format_readiness,
    run_full_build,
)
from builder.ftp_deploy import (
    PS5StorageTarget,
    default_storage_targets,
    deploy_ffpkg,
    deploy_full_title,
    detect_ps5_storage,
)

if sys.platform == "win32":
    from builder.wsl_backend import collect_readiness, run_full_build, generate_artwork as run_artwork

# Retro-anime cosmic HUD palette (exact match to ps5/orbitals_hud_ps5.c)
THEME_QSS = """
QMainWindow, QDialog {
    background-color: #101820;
    color: #edf2f7;
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget#Sidebar {
    background-color: #111d28;
    border-right: 1px solid #1e4268;
}
QFrame#BrandHeader {
    background: transparent;
}
QLabel#BrandTitle {
    color: #edf2f7;
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 1px;
}
QLabel#BrandSub {
    color: #76c8ff;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.6px;
}
QFrame#LangPill {
    background-color: #1a2837;
    border: 1px solid #35485a;
    border-radius: 8px;
}
QPushButton#LangBtn {
    background: transparent;
    color: #afbfce;
    border: none;
    border-radius: 6px;
    padding: 6px 10px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton#LangBtn[active="true"] {
    background: #b9d8f1;
    color: #111d28;
}
QPushButton#NavCard {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    text-align: left;
    padding: 11px 12px;
    color: #afbfce;
}
QPushButton#NavCard:hover {
    background-color: #0e2236;
    border: 1px solid #35485a;
    color: #edf2f7;
}
QPushButton#NavCard[active="true"] {
    background: #21364b;
    border: 1px solid #76c8ff;
    border-left: 3px solid #88c5fb;
    color: #edf2f7;
}
QFrame#StatusCard {
    background-color: #1a2837;
    border: 1px solid #35485a;
    border-radius: 10px;
}
QLabel#ConsoleStatus {
    color: #a4b7ca;
    font-weight: 600;
}
QLabel#ConsoleStatus[connected="true"] { color: #81d8b8; }
QLabel#PageTitle {
    color: #edf2f7;
    font-size: 24px;
    font-weight: 800;
}
QLabel#PageDesc {
    color: #afbfce;
    font-size: 12px;
}
QFrame#Card {
    background: #182433;
    border: 1px solid #334456;
    border-radius: 12px;
}
QFrame#ModalFrame {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0d2036, stop:1 #101820);
    border: 2px solid #4ca8ff;
    border-radius: 14px;
}
QLabel#CardTitle {
    color: #edf2f7;
    font-size: 15px;
    font-weight: 700;
}
QLabel#CardHint {
    color: #afbfce;
    font-size: 12px;
}
QLabel#FieldLabel {
    color: #c8ddf0;
    font-size: 12px;
    font-weight: 600;
}
QLineEdit, QComboBox, QSpinBox {
    background-color: #111b27;
    color: #edf2f7;
    border: 1px solid #42576c;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #4ca8ff;
    selection-color: #111d28;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #76c8ff;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: url(orbicons:chevron.png);
    width: 14px;
    height: 14px;
}
QComboBox QAbstractItemView {
    background-color: #1a2837;
    color: #edf2f7;
    border: 1px solid #4ca8ff;
    selection-background-color: #184276;
    selection-color: #edf2f7;
}
QCheckBox {
    color: #edf2f7;
    spacing: 8px;
    font-size: 12px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #4ca8ff;
    background-color: #111b27;
}
QCheckBox::indicator:checked {
    background-color: #88c5fb;
    border: 1px solid #88c5fb;
    image: url(orbicons:check.png);
}
QPushButton {
    background-color: #233345;
    color: #edf2f7;
    border: 1px solid #43586b;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:focus, QCheckBox:focus {
    border: 1px solid #88c5fb;
}
QPushButton:hover {
    background-color: #183a61;
    border-color: #76c8ff;
}
QPushButton:disabled {
    background-color: #0b1827;
    color: #55708a;
    border-color: #1a334e;
}
QPushButton#PrimaryBtn, QPushButton#EmeraldBtn {
    background: #88c5fb;
    color: #06101c;
    border: 1px solid #9ad9ff;
    font-weight: 800;
    padding: 8px 18px;
}
QPushButton#PrimaryBtn:hover, QPushButton#EmeraldBtn:hover {
    background: #a8d7ff;
}
QPushButton#PrimaryBtn:disabled, QPushButton#EmeraldBtn:disabled {
    background: #102033;
    color: #55708a;
    border: 1px solid #1a334e;
}
QProgressBar#BuildProgress {
    background-color: #060d17;
    color: #fff4e6;
    border: 1px solid #35485a;
    border-radius: 8px;
    text-align: center;
    font-weight: 700;
    font-size: 11.5px;
    min-height: 22px;
    max-height: 22px;
}
QProgressBar#BuildProgress::chunk {
    background: #345b81;
    border-radius: 7px;
}
QPlainTextEdit#LogBox {
    background-color: #060d17;
    color: #c8ddf0;
    border: 1px solid #1e4268;
    border-radius: 10px;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11.5px;
    padding: 8px;
}
QPlainTextEdit#TreeBox {
    background-color: #060d17;
    color: #edf2f7;
    border: 1px solid #35485a;
    border-radius: 10px;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 11.5px;
    padding: 10px;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: #101820;
    border: none;
    margin: 0;
}
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle {
    background: #526579;
    border: 2px solid #101820;
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::handle:hover { background: #7993ad; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollArea, QWidget#BuilderPage {
    border: none;
    background-color: #101820;
}
"""

UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "window_title": f"PS5 Orb Builder — {TITLE_ID} (v{__version__})",
        "brand_title": "Orbitals",
        "brand_sub": "PS5 Builder",
        "nav_1_title": "1. Build & Shaders",
        "nav_1_sub": "Game files and shaders",
        "nav_2_title": "2. PS5 Layout & Art",
        "nav_2_sub": "Cover, logo and files",
        "nav_3_title": "3. Deploy to PS5",
        "nav_3_sub": "Connection and storage",
        "status_ready": "Console offline",
        "btn_connect_sidebar": "Connect to PS5",
        "btn_connected_sidebar": "Connected",
        "btn_reconnect_page": "Reconnect",
        # Modal
        "modal_title": "Connect to your PS5",
        "modal_heading": "Connect to your PS5",
        "modal_desc": "Start ftpsrv on your PS5 to detect Internal SSD, M.2 NVMe, or USB storage and deploy directly.",
        "ip_label": "PS5 Local IP",
        "port_label": "FTP Port",
        "storage_detected_label": "Storage detected — choose where to install game and saves:",
        "btn_offline": "Continue Offline",
        "btn_connect_now": "Connect Now",
        "btn_use_storage": "Use selected storage",
        "modal_connecting": "Connecting to PS5 ftpsrv...",
        "modal_connected": "PS5 connected ({n} storage drive(s) detected).",
        "modal_failed": "Connection failed: {err}",
        # Page 1: Build & Shaders
        "p1_title": "Build a PS5 package",
        "p1_desc": "Choose your game files and build tools, then add a cover and logo in Layout & Art.",
        "card_src_title": "Files and tools",
        "card_src_hint": "Use your own decrypted .nup or the folder containing exefs/ and romfs/. Both work without keys.",
        "lbl_game_input": "Game source",
        "archive_filter": "Game archives",
        "lbl_sdk": "PS5 homebrew SDK folder",
        "ph_sdk": "Choose the folder containing kit/ and tools/",
        "ph_game_input": "Choose a .nup file or an extracted game folder",
        "btn_browse_file": "Choose file",
        "btn_browse_folder": "Folder",
        "lbl_output_dir": "Output folder",
        "btn_browse": "Browse",
        "card_preset_title": "Build settings",
        "lbl_res": "Resolution",
        "lbl_fg": "Frame generation",
        "lbl_layout": "Controller Layout",
        "lbl_game_lang": "Game Language",
        "chk_pretranslate": "Pre-translate shaders",
        "chk_ffpkg": "Create an all-in-one .ffpkg for ShadowMountPlus",
        "chk_native_ui": "Native PlayStation UI (experimental; requires retoc and repak)",
        # Page 2: Layout & Art
        "p2_title": "Artwork and layout",
        "p2_desc": "Choose a cover and a transparent logo for the PS5 home screen.",
        "card_art_title": "Home screen artwork",
        "card_art_hint": "The Builder sizes both images for PS5.",
        "lbl_cover_url": "Cover / Icon URL (optional PNG/JPG)",
        "btn_fetch_url": "Fetch Image",
        "lbl_cover_file": "Cover image (PNG or JPG)",
        "lbl_logo_file": "Logo (transparent PNG)",
        "btn_apply_art": "Apply PS5 Artwork",
        "card_tree_title": "Console file layout",
        "card_tree_hint": "Target layout for the selected PS5 storage drive.",
        # Page 3: Deploy
        "p3_title": "Deploy to PS5",
        "p3_desc": "Only writes inside {title_root} and {data_root}. Never touches other titles or saves/.",
        "card_conn_title": "Console connection",
        "card_conn_hint": "Start ftpsrv on your PS5, connect, and choose Internal SSD, M.2 NVMe, or USB.",
        "lbl_storage": "PS5 Storage Target",
        "btn_connect_page": "Connect to PS5",
        "deploy_auto_note": "Incremental safe deploy automatically sends everything required (eboot.bin, ent_table.bin, sce_sys, pre-translated shader cache, Orbitals.ini, and exefs/romfs — unchanged large files are skipped automatically). Your saves/ folder is strictly protected.",
        # Bottom bar
        "activity": "Activity",
        "btn_verify": "Verify Kit",
        "btn_ftp_only": "FTP Upload Only",
        "btn_build": "Build PS5",
        "btn_build_deploy": "Build + Deploy to PS5",
        "close_while_busy": "Wait for the current task to finish before closing the window.",
        "log_ready": "Builder started.",
        "err_no_game": "Choose a decrypted .nup or an extracted game folder first.",
        "err_no_ip": "Enter your PS5 Local IP first.",
        "err_no_art": "Select a cover image (or fetch one from URL) first.",
        "err_need_cover_logo": "Both Cover and Logo images are required before building. Select both in tab '2. PS5 Layout & Art'.",
    },
    "es": {
        "window_title": f"PS5 Orb Builder — {TITLE_ID} (v{__version__})",
        "brand_title": "Orbitals",
        "brand_sub": "PS5 Builder",
        "nav_1_title": "1. Build y Shaders",
        "nav_1_sub": "Archivos del juego y shaders",
        "nav_2_title": "2. Layout y Arte PS5",
        "nav_2_sub": "Portada, logotipo y archivos",
        "nav_3_title": "3. Deploy a PS5",
        "nav_3_sub": "Conexión y almacenamiento",
        "status_ready": "Consola sin conexión",
        "btn_connect_sidebar": "Conectar a PS5",
        "btn_connected_sidebar": "Conectado",
        "btn_reconnect_page": "Reconectar",
        # Modal
        "modal_title": "Conectar a tu PS5",
        "modal_heading": "Conectar a tu PS5",
        "modal_desc": "Inicia ftpsrv en tu PS5 para detectar SSD Interno, M.2 NVMe o USB e instalar directamente.",
        "ip_label": "IP Local de PS5",
        "port_label": "Puerto FTP",
        "storage_detected_label": "Almacenamiento detectado — elige dónde instalar juego y partidas:",
        "btn_offline": "Seguir sin conexión",
        "btn_connect_now": "Conectar ahora",
        "btn_use_storage": "Usar disco seleccionado",
        "modal_connecting": "Conectando con ftpsrv en PS5...",
        "modal_connected": "PS5 conectado ({n} unidad(es) detectada(s)).",
        "modal_failed": "Error al conectar: {err}",
        # Page 1: Build & Shaders
        "p1_title": "Crear un paquete para PS5",
        "p1_desc": "Elige el juego y las herramientas. Después, añade una portada y un logotipo en Diseño y arte.",
        "card_src_title": "Archivos y herramientas",
        "card_src_hint": "Usa tu .nup descifrado o la carpeta que contiene exefs/ y romfs/. Ambos funcionan sin claves.",
        "lbl_game_input": "Archivos del juego",
        "archive_filter": "Archivos del juego",
        "lbl_sdk": "Carpeta del SDK de PS5",
        "ph_sdk": "Elige la carpeta que contiene kit/ y tools/",
        "ph_game_input": "Elige un archivo .nup o una carpeta extraída",
        "btn_browse_file": "Elegir archivo",
        "btn_browse_folder": "Carpeta",
        "lbl_output_dir": "Carpeta de salida",
        "btn_browse": "Explorar",
        "card_preset_title": "Opciones de compilación",
        "lbl_res": "Resolución",
        "lbl_fg": "Generación de fotogramas",
        "lbl_layout": "Botones / Control",
        "lbl_game_lang": "Idioma del Juego",
        "chk_pretranslate": "Pretraducir los shaders",
        "chk_ffpkg": "Crear un paquete .ffpkg para ShadowMountPlus",
        "chk_native_ui": "Interfaz PlayStation nativa (experimental; requiere retoc y repak)",
        # Page 2: Layout & Art
        "p2_title": "Arte y diseño",
        "p2_desc": "Elige una portada y un logotipo transparente para la pantalla de inicio de PS5.",
        "card_art_title": "Arte de la pantalla de inicio",
        "card_art_hint": "La aplicación ajusta ambas imágenes para PS5.",
        "lbl_cover_url": "URL de Cover / Icono (PNG/JPG opcional)",
        "btn_fetch_url": "Descargar",
        "lbl_cover_file": "Portada (PNG o JPG)",
        "lbl_logo_file": "Logotipo (PNG transparente)",
        "btn_apply_art": "Aplicar Arte PS5",
        "card_tree_title": "Archivos en la consola",
        "card_tree_hint": "Árbol de carpetas para el disco seleccionado en tu PS5.",
        # Page 3: Deploy
        "p3_title": "Transferir a PS5",
        "p3_desc": "Solo escribe en {title_root} y {data_root}. Nunca toca otros juegos ni tus partidas (saves/).",
        "card_conn_title": "Conexión a la consola",
        "card_conn_hint": "Inicia ftpsrv en tu PS5, conecta y elige SSD Interno, M.2 NVMe o USB.",
        "lbl_storage": "Almacenamiento destino en PS5",
        "btn_connect_page": "Conectar a PS5",
        "deploy_auto_note": "El despliegue incremental seguro envía automáticamente todo lo necesario (eboot.bin, ent_table.bin, sce_sys, caché de shaders pre-traducidos, Orbitals.ini y exefs/romfs — los archivos grandes sin cambios se omiten automáticamente). Tu carpeta saves/ está protegida.",
        # Bottom bar
        "activity": "Actividad",
        "btn_verify": "Verificar Kit",
        "btn_ftp_only": "Solo Subir FTP",
        "btn_build": "Compilar PS5",
        "btn_build_deploy": "Compilar + Subir a PS5",
        "close_while_busy": "Espera a que termine la tarea antes de cerrar la ventana.",
        "log_ready": "Aplicación iniciada.",
        "err_no_game": "Elige primero un archivo .nup descifrado o la carpeta del juego extraído.",
        "err_no_ip": "Escribe primero la IP local de tu PS5.",
        "err_no_art": "Selecciona primero una imagen de portada (o descárgala por URL).",
        "err_need_cover_logo": "Debes seleccionar Portada (Cover) y Logo PNG antes de compilar. Elígelos en la pestaña '2. Layout PS5 y Arte de Portada'.",
    },
}


def format_ps5_structure_tree(
    storage_root: str = "/data",
    lang: str = "en",
    *,
    ffpkg: bool = False,
) -> str:
    """Render the exact PS5 folder layout tree for the selected storage mount."""
    t_root = f"{storage_root}/homebrew/{TITLE_ID}"
    d_root = f"{storage_root}/orbitals-ps5"
    if ffpkg:
        ffpkg_path = f"{storage_root}/homebrew/{TITLE_ID}.ffpkg"
        if lang == "es":
            return (
                "========================================================================\n"
                f"  ESTRUCTURA ALL-IN-ONE .FFPKG ({storage_root}) — {TITLE_ID}\n"
                "========================================================================\n\n"
                f"{ffpkg_path}   (Imagen UFS2 ShadowMountPlus -> montada como /app0)\n"
                "  ├── eboot.bin                  (FSELF firmado -Os + 28,175 hints AOT)\n"
                "  ├── sce_module/libc.prx\n"
                "  ├── sce_sys/                   (param.json, icon0.png, pic0/pic1.dds)\n"
                "  ├── Orbitals.ini               (plantilla inicial 1080p + 60 FG2X)\n"
                "  ├── Orbitals_data/\n"
                "  │   ├── ent_table.bin          (tabla de 3.93M entry points en DMEM)\n"
                "  │   ├── exefs/                 (binarios desencriptados del juego)\n"
                "  │   └── romfs/                 (recursos del juego ~9.6 GiB)\n"
                "  └── Orbitals_nvn/cache/\n"
                "      └── orbitals_shaders.pack  (23,134 shaders pre-traducidos)\n\n"
                "/data/orbitals-ps5/              (datos escribibles en la PS5)\n"
                "  ├── Orbitals.ini               (copiado desde /app0 en primer arranque)\n"
                "  ├── Orbitals_nvn/vk/           (pipelines Vulkan / RADV)\n"
                "  ├── radv-shader-cache/         (caché ISA persistente RADV NAVI21)\n"
                "  ├── saves/                     [PROTEGIDO — por usuario PS5]\n"
                "  └── logs/                      (telemetría y capturas)\n"
            )
        return (
            "========================================================================\n"
            f"  ALL-IN-ONE .FFPKG LAYOUT ({storage_root}) — {TITLE_ID}\n"
            "========================================================================\n\n"
            f"{ffpkg_path}   (ShadowMountPlus UFS2 image -> mounted as /app0)\n"
            "  ├── eboot.bin                  (Signed FSELF -Os + 28,175 AOT hints)\n"
            "  ├── sce_module/libc.prx\n"
            "  ├── sce_sys/                   (param.json, icon0.png, pic0/pic1.dds)\n"
            "  ├── Orbitals.ini               (default 1080p + 60 FG2X seed)\n"
            "  ├── Orbitals_data/\n"
            "  │   ├── ent_table.bin          (3.93M entry-point table in DMEM)\n"
            "  │   ├── exefs/                 (decrypted game binaries)\n"
            "  │   └── romfs/                 (game assets ~9.6 GiB)\n"
            "  └── Orbitals_nvn/cache/\n"
            "      └── orbitals_shaders.pack  (23,134 pre-translated shaders)\n\n"
            "/data/orbitals-ps5/              (writable runtime data on PS5)\n"
            "  ├── Orbitals.ini               (seeded from /app0 on first launch)\n"
            "  ├── Orbitals_nvn/vk/           (Vulkan / RADV pipeline manifests)\n"
            "  ├── radv-shader-cache/         (persistent RADV NAVI21 ISA cache)\n"
            "  ├── saves/                     [PROTECTED — per-user PS5 saves]\n"
            "  └── logs/                      (telemetry & snapshots)\n"
        )
    if lang == "es":
        return (
            "========================================================================\n"
            f"  ESTRUCTURA EXACTA EN PS5 ({storage_root}) — {TITLE_ID}\n"
            "========================================================================\n\n"
            f"{t_root}/\n"
            "  ├── eboot.bin                  (FSELF firmado -Os + 28,175 hints AOT)\n"
            "  ├── sce_module/\n"
            "  │   └── libc.prx\n"
            "  └── sce_sys/\n"
            "      ├── icon0.png              (icono 512x512 auto-ajustado)\n"
            "      ├── pic0.dds               (logo 4K BC7)\n"
            "      ├── pic1.dds               (fondo 4K BC7)\n"
            f"      └── param.json             (metadata {TITLE_ID} — se sube al final)\n\n"
            f"{d_root}/\n"
            "  ├── Orbitals.ini               (1080p nativo, 60 FG2X, layout PlayStation)\n"
            "  ├── Orbitals_data/\n"
            "  │   ├── ent_table.bin          (tabla de 3.93M entry points en DMEM)\n"
            "  │   ├── exefs/                 (binarios desencriptados del juego)\n"
            "  │   └── romfs/                 (recursos del juego ~9.6 GiB)\n"
            "  ├── Orbitals_nvn/\n"
            "  │   ├── cache/\n"
            "  │   │   └── orbitals_shaders.pack  (23,134 shaders pre-traducidos)\n"
            "  │   └── vk/                    (pipelines Vulkan / RADV)\n"
            "  ├── radv-shader-cache/         (caché ISA persistente RADV NAVI21)\n"
            "  ├── saves/                     [PROTEGIDO — nunca se sobrescribe]\n"
            "  └── logs/                      (telemetría y capturas)\n"
        )
    return (
        "========================================================================\n"
        f"  EXACT PS5 FOLDER STRUCTURE ({storage_root}) — {TITLE_ID}\n"
        "========================================================================\n\n"
        f"{t_root}/\n"
        "  ├── eboot.bin                  (Signed FSELF -Os + 28,175 AOT hints)\n"
        "  ├── sce_module/\n"
        "  │   └── libc.prx\n"
        "  └── sce_sys/\n"
        "      ├── icon0.png              (512x512 auto-fitted icon)\n"
        "      ├── pic0.dds               (4K BC7 logo)\n"
        "      ├── pic1.dds               (4K BC7 backdrop)\n"
        f"      └── param.json             ({TITLE_ID} metadata — uploaded last)\n\n"
        f"{d_root}/\n"
        "  ├── Orbitals.ini               (Native 1080p, 60 FG2X, PlayStation icons)\n"
        "  ├── Orbitals_data/\n"
        "  │   ├── ent_table.bin          (3.93M entry-point table in DMEM)\n"
        "  │   ├── exefs/                 (decrypted game binaries)\n"
        "  │   └── romfs/                 (game assets ~9.6 GiB)\n"
        "  ├── Orbitals_nvn/\n"
        "  │   ├── cache/\n"
        "  │   │   └── orbitals_shaders.pack  (23,134 pre-translated shaders)\n"
        "  │   └── vk/                    (Vulkan / RADV pipeline manifests)\n"
        "  ├── radv-shader-cache/         (persistent RADV NAVI21 ISA cache)\n"
        "  ├── saves/                     [PROTECTED — never overwritten]\n"
        "  └── logs/                      (telemetry & snapshots)\n"
    )


def _build_qt_classes() -> Any:
    from PyQt6.QtCore import QDir, QSettings, Qt, QThread, QTimer, pyqtSignal
    from PyQt6.QtGui import QCloseEvent, QIcon, QPixmap
    from PyQt6.QtWidgets import (
        QApplication,
        QBoxLayout,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QStackedWidget,
        QVBoxLayout,
        QWidget,
    )

    QDir.setSearchPaths("orbicons", [str(BUILDER_ICON.parent)])

    class TaskWorker(QThread):
        log_line = pyqtSignal(str)
        progress = pyqtSignal(int, str)
        finished_ok = pyqtSignal(object)
        failed = pyqtSignal(str)
        cancelled = pyqtSignal(str)

        def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
            super().__init__()
            self._fn = fn
            self._args = args
            self._kwargs = kwargs

        def emit_progress(self, pct: int, msg: str) -> None:
            self.progress.emit(max(0, min(100, int(pct))), str(msg))

        def run(self) -> None:
            try:
                res = self._fn(*self._args, **self._kwargs)
                self.finished_ok.emit(res)
            except BuildCancelled as exc:
                self.cancelled.emit(str(exc))
            except Exception as exc:
                self.failed.emit(str(exc))

    class PS5ConnectDialog(QDialog):
        """Startup & reconnect modal: connects to PS5 ftpsrv and auto-detects storage drives."""

        def __init__(
            self,
            host: str,
            port: int,
            lang: str,
            parent: QWidget | None = None,
        ) -> None:
            super().__init__(parent)
            self._lang = lang
            self._targets: list[PS5StorageTarget] = []
            self._worker: TaskWorker | None = None
            self.selected_host = host
            self.selected_port = port
            self.selected_target: PS5StorageTarget | None = None
            self.detected_targets: list[PS5StorageTarget] = []

            t = UI_STRINGS[lang]
            self.setWindowTitle(t["modal_title"])
            self.setModal(True)
            self.setMinimumWidth(470)

            outer = QVBoxLayout(self)
            outer.setContentsMargins(14, 14, 14, 14)

            frame = QFrame()
            frame.setObjectName("ModalFrame")
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(24, 22, 24, 22)
            lay.setSpacing(12)

            heading = QLabel(t["modal_heading"])
            heading.setObjectName("PageTitle")
            lay.addWidget(heading)

            desc = QLabel(t["modal_desc"])
            desc.setObjectName("PageDesc")
            desc.setWordWrap(True)
            lay.addWidget(desc)

            row = QHBoxLayout()
            row.setSpacing(12)
            ip_col = QVBoxLayout()
            ip_lbl = QLabel(t["ip_label"])
            ip_lbl.setObjectName("FieldLabel")
            self.ip_edit = QLineEdit(host)
            ip_col.addWidget(ip_lbl)
            ip_col.addWidget(self.ip_edit)
            row.addLayout(ip_col, 3)

            port_col = QVBoxLayout()
            port_lbl = QLabel(t["port_label"])
            port_lbl.setObjectName("FieldLabel")
            self.port_spin = QSpinBox()
            self.port_spin.setRange(1, 65535)
            self.port_spin.setValue(port)
            port_col.addWidget(port_lbl)
            port_col.addWidget(self.port_spin)
            row.addLayout(port_col, 1)
            lay.addLayout(row)

            self.storage_lbl = QLabel(t["storage_detected_label"])
            self.storage_lbl.setObjectName("FieldLabel")
            self.storage_lbl.hide()
            lay.addWidget(self.storage_lbl)

            self.storage_combo = QComboBox()
            self.storage_combo.hide()
            lay.addWidget(self.storage_combo)

            self.status_lbl = QLabel("")
            self.status_lbl.setWordWrap(True)
            self.status_lbl.hide()
            lay.addWidget(self.status_lbl)

            btns = QHBoxLayout()
            btns.addStretch(1)
            self.btn_offline = QPushButton(t["btn_offline"])
            self.btn_offline.clicked.connect(self.reject)
            self.btn_connect = QPushButton(t["btn_connect_now"])
            self.btn_connect.setObjectName("EmeraldBtn")
            self.btn_connect.clicked.connect(self._on_primary_click)
            btns.addWidget(self.btn_offline)
            btns.addWidget(self.btn_connect)
            lay.addLayout(btns)

            outer.addWidget(frame)

        def _on_primary_click(self) -> None:
            if self._targets:
                idx = self.storage_combo.currentIndex()
                self.selected_host = self.ip_edit.text().strip()
                self.selected_port = int(self.port_spin.value())
                self.selected_target = self._targets[max(0, idx)]
                self.detected_targets = list(self._targets)
                self.accept()
                return

            host = self.ip_edit.text().strip()
            port = int(self.port_spin.value())
            t = UI_STRINGS[self._lang]
            if not host:
                self.status_lbl.setStyleSheet("color: #f65c5c;")
                self.status_lbl.setText(t["err_no_ip"])
                self.status_lbl.show()
                return

            self.btn_connect.setEnabled(False)
            self.status_lbl.setStyleSheet("color: #76c8ff;")
            self.status_lbl.setText(t["modal_connecting"])
            self.status_lbl.show()

            self._worker = TaskWorker(detect_ps5_storage, host, port)
            self._worker.finished_ok.connect(self._on_connected)
            self._worker.failed.connect(self._on_failed)
            self._worker.start()

        def _on_connected(self, targets: list[PS5StorageTarget]) -> None:
            t = UI_STRINGS[self._lang]
            self._targets = targets
            self.storage_combo.clear()
            for st in targets:
                self.storage_combo.addItem(st.label(self._lang), st.root)
            # Prefer M.2 NVMe (/mnt/ext1) when present, otherwise /data
            for i, st in enumerate(targets):
                if st.root == "/mnt/ext1":
                    self.storage_combo.setCurrentIndex(i)
                    break
            self.storage_lbl.show()
            self.storage_combo.show()
            self.status_lbl.setStyleSheet("color: #52e8a8; font-weight: 700;")
            self.status_lbl.setText(t["modal_connected"].format(n=len(targets)))
            self.btn_connect.setText(f"✓ {t['btn_use_storage']}")
            self.btn_connect.setEnabled(True)

        def _on_failed(self, err: str) -> None:
            t = UI_STRINGS[self._lang]
            self.status_lbl.setStyleSheet("color: #f65c5c;")
            self.status_lbl.setText(t["modal_failed"].format(err=err))
            self.btn_connect.setEnabled(True)

    class PS5OrbitalsBuilderWindow(QMainWindow):
        """Main desktop builder window for PPSA99201 with Retro-Anime Cosmic HUD styling."""

        def __init__(self, lang: str = "en", *, auto_connect_modal: bool = False) -> None:
            super().__init__()
            self._lang = "es" if lang == "es" else "en"
            self._worker: TaskWorker | None = None
            self._connected = False
            self._task_result_pending = False
            self._cancel_request = None
            self._ps5_host = os.environ.get("PS5_HOST", "")
            self._ps5_port = int(os.environ.get("PS5_PORT", "2121"))
            self._storage_targets: list[PS5StorageTarget] = default_storage_targets()
            self._active_storage: PS5StorageTarget = self._storage_targets[0]

            self.settings = QSettings("Orbitals", "PS5 Orbitals Builder")
            self.setMinimumSize(800, 540)
            screen = self.screen() or QApplication.primaryScreen()
            if screen is None:
                self.resize(1024, 680)
            else:
                available = screen.availableGeometry()
                self.resize(min(1340, available.width()), min(820, available.height() - 40))
            self.setWindowIcon(QIcon(str(BUILDER_ICON)))
            self._build_ui()
            self._activity_started = 0.0
            self._activity_last_output = 0.0
            self._activity_timer = QTimer(self)
            self._activity_timer.setInterval(1000)
            self._activity_timer.timeout.connect(self._refresh_activity_clock)
            self._apply_lang()
            self._refresh_tree()
            self._refresh_status_card()
            if auto_connect_modal:
                QTimer.singleShot(180, self._open_connect_dialog)

        def set_language(self, lang: str) -> None:
            self._set_lang("es" if lang == "es" else "en")

        def _build_ui(self) -> None:
            root = QWidget()
            self.setCentralWidget(root)
            outer = QHBoxLayout(root)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)

            # ---- Left Sidebar (PlayStation icon buttons + ES/EN toggle) ----
            sidebar = QWidget()
            sidebar.setObjectName("Sidebar")
            sidebar.setFixedWidth(226)
            sb = QVBoxLayout(sidebar)
            sb.setContentsMargins(16, 18, 16, 16)
            sb.setSpacing(14)

            brand = QFrame()
            brand.setObjectName("BrandHeader")
            bh = QHBoxLayout(brand)
            bh.setContentsMargins(2, 0, 2, 0)
            bh.setSpacing(10)
            logo = QLabel()
            logo.setPixmap(self.windowIcon().pixmap(46, 46))
            bh.addWidget(logo)
            bt_col = QVBoxLayout()
            bt_col.setSpacing(1)
            self.lbl_brand = QLabel()
            self.lbl_brand.setObjectName("BrandTitle")
            self.lbl_brand_sub = QLabel()
            self.lbl_brand_sub.setObjectName("BrandSub")
            bt_col.addWidget(self.lbl_brand)
            bt_col.addWidget(self.lbl_brand_sub)
            bh.addLayout(bt_col, 1)
            sb.addWidget(brand)

            # Language pill toggle
            lang_pill = QFrame()
            lang_pill.setObjectName("LangPill")
            lp = QHBoxLayout(lang_pill)
            lp.setContentsMargins(4, 4, 4, 4)
            lp.setSpacing(4)
            self.btn_es = QPushButton("Español")
            self.btn_es.setObjectName("LangBtn")
            self.btn_es.clicked.connect(lambda: self._set_lang("es"))
            self.btn_en = QPushButton("English")
            self.btn_en.setObjectName("LangBtn")
            self.btn_en.clicked.connect(lambda: self._set_lang("en"))
            lp.addWidget(self.btn_es)
            lp.addWidget(self.btn_en)
            sb.addWidget(lang_pill)

            # PlayStation symbol navigation cards (Triangle, Square, Cross — no Mods)
            self.nav_buttons: list[QPushButton] = []
            nav_icons = ("△", "□", "✕")
            self._nav_titles: list[QLabel] = []
            self._nav_subs: list[QLabel] = []
            for idx, sym in enumerate(nav_icons):
                btn = QPushButton()
                btn.setObjectName("NavCard")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setMinimumHeight(60)
                bl = QHBoxLayout(btn)
                bl.setContentsMargins(12, 8, 10, 8)
                bl.setSpacing(12)
                ic = QLabel(sym)
                ic.setStyleSheet("color: #8ebce8; font-size: 20px; font-weight: 800; background: transparent;")
                ic.setFixedWidth(24)
                ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
                bl.addWidget(ic)
                tc = QVBoxLayout()
                tc.setSpacing(1)
                nt = QLabel()
                nt.setStyleSheet("color: #edf2f7; font-size: 13px; font-weight: 700; background: transparent;")
                nt.setWordWrap(True)
                ns = QLabel()
                ns.setWordWrap(True)
                ns.setStyleSheet("color: #afbfce; font-size: 11px; background: transparent;")
                tc.addWidget(nt)
                tc.addWidget(ns)
                bl.addLayout(tc, 1)
                btn.clicked.connect(lambda _checked=False, i=idx: self._select_page(i))
                sb.addWidget(btn)
                self.nav_buttons.append(btn)
                self._nav_titles.append(nt)
                self._nav_subs.append(ns)

            sb.addStretch(1)

            # Bottom PS5 status card (clean, no clipped spec clutter)
            scard = QFrame()
            scard.setObjectName("StatusCard")
            sl = QVBoxLayout(scard)
            sl.setContentsMargins(12, 12, 12, 12)
            sl.setSpacing(8)
            self.lbl_status_dot = QLabel()
            self.lbl_status_dot.setObjectName("ConsoleStatus")
            self.lbl_status_dot.setWordWrap(True)
            self.btn_connect_sb = QPushButton()
            self.btn_connect_sb.clicked.connect(self._open_connect_dialog)
            sl.addWidget(self.lbl_status_dot)
            sl.addWidget(self.btn_connect_sb)
            sb.addWidget(scard)

            outer.addWidget(sidebar)

            # ---- Right Main Area (Stacked Pages + Persistent Log + Action Bar) ----
            right = QWidget()
            rl = QVBoxLayout(right)
            rl.setContentsMargins(24, 18, 24, 16)
            rl.setSpacing(14)

            self.stack = QStackedWidget()
            self.stack.addWidget(self._build_page_1())
            self.stack.addWidget(self._build_page_2())
            self.stack.addWidget(self._build_page_3())
            rl.addWidget(self.stack, 1)

            # Live Log Console
            self.activity_label = QLabel()
            self.activity_label.setObjectName("FieldLabel")
            rl.addWidget(self.activity_label)
            self.log_box = QPlainTextEdit()
            self.activity_label.setBuddy(self.log_box)
            self.log_box.setObjectName("LogBox")
            self.log_box.setReadOnly(True)
            self.log_box.setFixedHeight(86)
            rl.addWidget(self.log_box)

            # Retro-Anime Cosmic HUD Progress Bar
            self.progress_bar = QProgressBar()
            self.progress_bar.setObjectName("BuildProgress")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("%p%")
            self.progress_bar.hide()
            rl.addWidget(self.progress_bar)
            self.detail_label = QLabel()
            self.detail_label.setWordWrap(True)
            self.detail_label.hide()
            rl.addWidget(self.detail_label)
            self.detail_bar = QProgressBar()
            self.detail_bar.setObjectName("BuildProgress")
            self.detail_bar.setRange(0, 100)
            self.detail_bar.setFormat("%p%")
            self.detail_bar.hide()
            rl.addWidget(self.detail_bar)
            self.activity_clock = QLabel()
            self.activity_clock.setWordWrap(True)
            self.activity_clock.hide()
            rl.addWidget(self.activity_clock)

            # Bottom Action Bar
            self.action_bar = QBoxLayout(QBoxLayout.Direction.LeftToRight)
            tools_row = QHBoxLayout()
            build_row = QHBoxLayout()
            self.btn_verify = QPushButton()
            self.btn_verify.clicked.connect(self._on_verify)
            self.btn_ftp_only = QPushButton()
            self.btn_ftp_only.clicked.connect(self._on_deploy_only)
            self.btn_build = QPushButton()
            self.btn_build.setObjectName("PrimaryBtn")
            self.btn_build.clicked.connect(lambda: self._on_build(deploy_after=False))
            self.btn_build_deploy = QPushButton()
            self.btn_build_deploy.clicked.connect(lambda: self._on_build(deploy_after=True))
            tools_row.addWidget(self.btn_verify)
            tools_row.addWidget(self.btn_ftp_only)
            build_row.addWidget(self.btn_build_deploy)
            build_row.addWidget(self.btn_build)
            self.btn_cancel_build = QPushButton("Interrupt build")
            self.btn_cancel_build.clicked.connect(self._on_cancel_build)
            self.btn_cancel_build.hide()
            build_row.addWidget(self.btn_cancel_build)
            self.action_bar.addLayout(tools_row)
            self.action_bar.addLayout(build_row)
            rl.addLayout(self.action_bar)

            outer.addWidget(right, 1)
            self._select_page(0)

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if hasattr(self, "action_bar"):
                direction = QBoxLayout.Direction
                compact = event.size().width() < 1050
                self.action_bar.setDirection(direction.TopToBottom if compact else direction.LeftToRight)
                self._layout_presets(2 if compact else 4)

        def _layout_presets(self, columns: int) -> None:
            if getattr(self, "_preset_columns", 0) == columns:
                return
            self._preset_columns = columns
            for index, (label, combo) in enumerate((
                (self.lbl_res, self.res_combo), (self.lbl_fg, self.fg_combo),
                (self.lbl_layout, self.layout_combo), (self.lbl_game_lang, self.lang_game_combo),
            )):
                row, col = divmod(index, columns)
                self.preset_grid.addWidget(label, 2 * row, col)
                self.preset_grid.addWidget(combo, 2 * row + 1, col)

        def _build_page_1(self) -> QWidget:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            page = QWidget()
            page.setObjectName("BuilderPage")
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 6, 0)
            lay.setSpacing(14)

            self.p1_title = QLabel()
            self.p1_title.setObjectName("PageTitle")
            self.p1_desc = QLabel()
            self.p1_desc.setObjectName("PageDesc")
            self.p1_desc.setWordWrap(True)
            lay.addWidget(self.p1_title)
            lay.addWidget(self.p1_desc)

            # Card 1: Decrypted Game Source + Output Folder
            c1 = QFrame()
            c1.setObjectName("Card")
            c1l = QVBoxLayout(c1)
            c1l.setContentsMargins(18, 16, 18, 16)
            c1l.setSpacing(10)

            hdr1 = QVBoxLayout()
            hdr1.setSpacing(3)
            self.card_src_title = QLabel()
            self.card_src_title.setObjectName("CardTitle")
            self.card_src_hint = QLabel()
            self.card_src_hint.setObjectName("CardHint")
            self.card_src_hint.setWordWrap(True)
            hdr1.addWidget(self.card_src_title)
            hdr1.addWidget(self.card_src_hint)
            c1l.addLayout(hdr1)

            self.lbl_game_input = QLabel()
            self.lbl_game_input.setObjectName("FieldLabel")
            c1l.addWidget(self.lbl_game_input)
            r1 = QHBoxLayout()
            self.game_edit = QLineEdit()
            self.btn_browse_game = QPushButton()
            self.btn_browse_game.clicked.connect(self._browse_game_file)
            self.btn_browse_gdir = QPushButton()
            self.btn_browse_gdir.clicked.connect(self._browse_game_folder)
            r1.addWidget(self.game_edit, 1)
            r1.addWidget(self.btn_browse_game)
            r1.addWidget(self.btn_browse_gdir)
            c1l.addLayout(r1)

            self.lbl_sdk = QLabel()
            self.lbl_sdk.setObjectName("FieldLabel")
            c1l.addWidget(self.lbl_sdk)
            sdk_row = QHBoxLayout()
            self.sdk_edit = QLineEdit(os.environ.get("ORBITALS_PS5_SDK_SRC") or self.settings.value("sdkDirectory", "", type=str))
            self.lbl_sdk.setBuddy(self.sdk_edit)
            self.sdk_edit.editingFinished.connect(self._save_sdk)
            self.btn_sdk = QPushButton()
            self.btn_sdk.clicked.connect(self._browse_sdk)
            sdk_row.addWidget(self.sdk_edit, 1)
            sdk_row.addWidget(self.btn_sdk)
            c1l.addLayout(sdk_row)

            self.lbl_output_dir = QLabel()
            self.lbl_output_dir.setObjectName("FieldLabel")
            c1l.addWidget(self.lbl_output_dir)
            r2 = QHBoxLayout()
            self.out_edit = QLineEdit(str(default_title_dir().parent))
            self.btn_browse_out = QPushButton()
            self.btn_browse_out.clicked.connect(self._browse_output_dir)
            r2.addWidget(self.out_edit, 1)
            r2.addWidget(self.btn_browse_out)
            c1l.addLayout(r2)
            lay.addWidget(c1)

            # Card 2: PS5 Presets & Shader Pre-translation
            c2 = QFrame()
            c2.setObjectName("Card")
            c2l = QVBoxLayout(c2)
            c2l.setContentsMargins(18, 16, 18, 16)
            c2l.setSpacing(12)

            hdr2 = QHBoxLayout()
            self.card_preset_title = QLabel()
            self.card_preset_title.setObjectName("CardTitle")
            hdr2.addWidget(self.card_preset_title)
            c2l.addLayout(hdr2)

            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            self.lbl_res = QLabel()
            self.lbl_res.setObjectName("FieldLabel")
            self.res_combo = QComboBox()
            self.res_combo.addItem("1920x1080 (Native)", "1080")
            self.res_combo.addItem("2560x1440", "1440")
            self.res_combo.addItem("3840x2160 (4K)", "2160")

            self.lbl_fg = QLabel()
            self.lbl_fg.setObjectName("FieldLabel")
            self.fg_combo = QComboBox()
            self.fg_combo.addItem("2x Optical-Flow (60 FG2X)", "1")
            self.fg_combo.addItem("Off (30 FPS Native)", "0")

            self.lbl_layout = QLabel()
            self.lbl_layout.setObjectName("FieldLabel")
            self.layout_combo = QComboBox()
            self.layout_combo.addItem("PlayStation (✕ Accept)", "playstation")
            self.layout_combo.addItem("PlayStation (○ Accept)", "playstation_jp")

            self.lbl_game_lang = QLabel()
            self.lbl_game_lang.setObjectName("FieldLabel")
            self.lang_game_combo = QComboBox()
            for label, code in (
                ("Español (es-419)", "14"),
                ("English (US)", "1"),
                ("日本語", "0"),
                ("Français", "2"),
                ("Deutsch", "3"),
                ("Italiano", "4"),
            ):
                self.lang_game_combo.addItem(label, code)

            self.preset_grid = grid
            self._layout_presets(4)
            c2l.addLayout(grid)

            self.chk_pretranslate = QCheckBox()
            self.chk_pretranslate.setChecked(True)
            c2l.addWidget(self.chk_pretranslate)
            self.chk_ffpkg = QCheckBox()
            self.chk_ffpkg.setChecked(True)
            self.chk_ffpkg.toggled.connect(lambda _v: self._refresh_tree())
            c2l.addWidget(self.chk_ffpkg)
            self.chk_native_ui = QCheckBox()
            self.chk_native_ui.setChecked(False)
            c2l.addWidget(self.chk_native_ui)
            lay.addWidget(c2)
            lay.addStretch(1)

            scroll.setWidget(page)
            return scroll

        def _build_page_2(self) -> QWidget:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            page = QWidget()
            page.setObjectName("BuilderPage")
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 6, 0)
            lay.setSpacing(14)

            self.p2_title = QLabel()
            self.p2_title.setObjectName("PageTitle")
            self.p2_desc = QLabel()
            self.p2_desc.setObjectName("PageDesc")
            self.p2_desc.setWordWrap(True)
            lay.addWidget(self.p2_title)
            lay.addWidget(self.p2_desc)

            # Card: Auto-sized Cover & Icon Art (no margin/zoom sliders)
            c1 = QFrame()
            c1.setObjectName("Card")
            c1_outer = QHBoxLayout(c1)
            c1_outer.setContentsMargins(18, 16, 18, 16)
            c1_outer.setSpacing(18)

            left_col = QVBoxLayout()
            left_col.setSpacing(10)
            hdr = QHBoxLayout()
            self.card_art_title = QLabel()
            self.card_art_title.setObjectName("CardTitle")
            self.card_art_hint = QLabel()
            self.card_art_hint.setObjectName("CardHint")
            hdr.addWidget(self.card_art_title)
            hdr.addWidget(self.card_art_hint, 1)
            left_col.addLayout(hdr)

            self.lbl_cover_url = QLabel()
            self.lbl_cover_url.setObjectName("FieldLabel")
            left_col.addWidget(self.lbl_cover_url)
            u_row = QHBoxLayout()
            self.art_url_edit = QLineEdit()
            self.art_url_edit.setPlaceholderText("https://.../cover.png")
            self.btn_fetch_url = QPushButton()
            self.btn_fetch_url.setObjectName("EmeraldBtn")
            self.btn_fetch_url.clicked.connect(self._on_fetch_art_url)
            u_row.addWidget(self.art_url_edit, 1)
            u_row.addWidget(self.btn_fetch_url)
            left_col.addLayout(u_row)

            self.lbl_cover_file = QLabel()
            self.lbl_cover_file.setObjectName("FieldLabel")
            left_col.addWidget(self.lbl_cover_file)
            cf_row = QHBoxLayout()
            self.cover_edit = QLineEdit()
            self.btn_browse_cover = QPushButton()
            self.btn_browse_cover.clicked.connect(self._browse_cover_file)
            cf_row.addWidget(self.cover_edit, 1)
            cf_row.addWidget(self.btn_browse_cover)
            left_col.addLayout(cf_row)

            self.lbl_logo_file = QLabel()
            self.lbl_logo_file.setObjectName("FieldLabel")
            left_col.addWidget(self.lbl_logo_file)
            lf_row = QHBoxLayout()
            self.logo_edit = QLineEdit()
            self.btn_browse_logo = QPushButton()
            self.btn_browse_logo.clicked.connect(self._browse_logo_file)
            lf_row.addWidget(self.logo_edit, 1)
            lf_row.addWidget(self.btn_browse_logo)
            left_col.addLayout(lf_row)

            act_row = QHBoxLayout()
            self.btn_apply_art = QPushButton()
            self.btn_apply_art.setObjectName("PrimaryBtn")
            self.btn_apply_art.clicked.connect(self._on_apply_artwork)
            act_row.addWidget(self.btn_apply_art)
            act_row.addStretch(1)
            left_col.addLayout(act_row)
            c1_outer.addLayout(left_col, 1)

            # Right preview box (140x140 icon0 preview)
            self.art_preview = QLabel("512×512\nicon0.png")
            self.art_preview.setFixedSize(140, 140)
            self.art_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.art_preview.setStyleSheet(
                "background-color: #060d17; border: 1px solid #4ca8ff; border-radius: 10px; color: #afbfce; font-size: 11px;"
            )
            c1_outer.addWidget(self.art_preview, 0, Qt.AlignmentFlag.AlignVCenter)
            lay.addWidget(c1)

            # Card: Exact PS5 Folder Structure
            c2 = QFrame()
            c2.setObjectName("Card")
            c2l = QVBoxLayout(c2)
            c2l.setContentsMargins(18, 16, 18, 16)
            c2l.setSpacing(8)
            h2 = QHBoxLayout()
            self.card_tree_title = QLabel()
            self.card_tree_title.setObjectName("CardTitle")
            self.card_tree_hint = QLabel()
            self.card_tree_hint.setObjectName("CardHint")
            h2.addWidget(self.card_tree_title)
            h2.addWidget(self.card_tree_hint, 1)
            c2l.addLayout(h2)
            self.tree_box = QPlainTextEdit()
            self.tree_box.setObjectName("TreeBox")
            self.tree_box.setReadOnly(True)
            self.tree_box.setMinimumHeight(255)
            c2l.addWidget(self.tree_box)
            lay.addWidget(c2)
            lay.addStretch(1)

            scroll.setWidget(page)
            return scroll

        def _build_page_3(self) -> QWidget:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            page = QWidget()
            page.setObjectName("BuilderPage")
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 6, 0)
            lay.setSpacing(14)

            self.p3_title = QLabel()
            self.p3_title.setObjectName("PageTitle")
            self.p3_desc = QLabel()
            self.p3_desc.setObjectName("PageDesc")
            self.p3_desc.setWordWrap(True)
            lay.addWidget(self.p3_title)
            lay.addWidget(self.p3_desc)

            c1 = QFrame()
            c1.setObjectName("Card")
            c1l = QVBoxLayout(c1)
            c1l.setContentsMargins(18, 16, 18, 16)
            c1l.setSpacing(12)

            h1 = QHBoxLayout()
            self.card_conn_title = QLabel()
            self.card_conn_title.setObjectName("CardTitle")
            self.card_conn_hint = QLabel()
            self.card_conn_hint.setObjectName("CardHint")
            h1.addWidget(self.card_conn_title)
            h1.addWidget(self.card_conn_hint, 1)
            c1l.addLayout(h1)

            conn_row = QHBoxLayout()
            conn_row.setSpacing(12)
            c_ip = QVBoxLayout()
            self.lbl_p3_ip = QLabel()
            self.lbl_p3_ip.setObjectName("FieldLabel")
            self.ip_edit = QLineEdit(self._ps5_host)
            c_ip.addWidget(self.lbl_p3_ip)
            c_ip.addWidget(self.ip_edit)
            conn_row.addLayout(c_ip, 3)

            c_port = QVBoxLayout()
            self.lbl_p3_port = QLabel()
            self.lbl_p3_port.setObjectName("FieldLabel")
            self.port_spin = QSpinBox()
            self.port_spin.setRange(1, 65535)
            self.port_spin.setValue(self._ps5_port)
            c_port.addWidget(self.lbl_p3_port)
            c_port.addWidget(self.port_spin)
            conn_row.addLayout(c_port, 1)

            self.btn_connect_page = QPushButton()
            self.btn_connect_page.setObjectName("EmeraldBtn")
            self.btn_connect_page.clicked.connect(self._open_connect_dialog)
            conn_row.addWidget(self.btn_connect_page, 0, Qt.AlignmentFlag.AlignBottom)
            c1l.addLayout(conn_row)

            self.lbl_storage = QLabel()
            self.lbl_storage.setObjectName("FieldLabel")
            c1l.addWidget(self.lbl_storage)
            self.storage_combo = QComboBox()
            self.storage_combo.currentIndexChanged.connect(self._on_storage_changed)
            c1l.addWidget(self.storage_combo)

            self.lbl_deploy_auto = QLabel()
            self.lbl_deploy_auto.setWordWrap(True)
            self.lbl_deploy_auto.setStyleSheet(
                "background-color: #111b27; border: 1px solid #35485a; border-radius: 8px; "
                "padding: 10px 12px; color: #c8ddf0; font-size: 12px;"
            )
            c1l.addWidget(self.lbl_deploy_auto)
            lay.addWidget(c1)
            lay.addStretch(1)

            scroll.setWidget(page)
            return scroll

        def _select_page(self, idx: int) -> None:
            self.stack.setCurrentIndex(idx)
            for i, btn in enumerate(self.nav_buttons):
                btn.setProperty("active", i == idx)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        def _set_lang(self, lang: str) -> None:
            self._lang = lang
            self._apply_lang()
            self._refresh_tree()
            self._refresh_status_card()

        def _apply_lang(self) -> None:
            t = UI_STRINGS[self._lang]
            self.setWindowTitle(t["window_title"])
            self.lbl_brand.setText(t["brand_title"])
            self.lbl_brand_sub.setText(t["brand_sub"])

            for btn, active in ((self.btn_es, self._lang == "es"), (self.btn_en, self._lang == "en")):
                btn.setProperty("active", active)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

            for i in range(3):
                self.nav_buttons[i].setAccessibleName(t[f"nav_{i + 1}_title"])
                self._nav_titles[i].setText(t[f"nav_{i + 1}_title"])
                self._nav_subs[i].setText(t[f"nav_{i + 1}_sub"])

            # Page 1
            self.p1_title.setText(t["p1_title"])
            self.p1_desc.setText(t["p1_desc"])
            self.card_src_title.setText(t["card_src_title"])
            self.card_src_hint.setText(t["card_src_hint"])
            self.lbl_game_input.setText(t["lbl_game_input"])
            self.game_edit.setPlaceholderText(t["ph_game_input"])
            self.lbl_sdk.setText(t["lbl_sdk"])
            self.btn_sdk.setText(t["btn_browse"])
            hint = t["ph_sdk"]
            if sys.platform == "win32" and (PROJECT_ROOT / "ps5-kit-v1.tar.zst").is_file():
                hint = ("Deja el campo vacío para usar el SDK incluido" if self._lang == "es"
                        else "Leave blank to use the included SDK")
            self.sdk_edit.setPlaceholderText(hint)
            self.btn_browse_game.setText(t["btn_browse_file"])
            self.btn_browse_gdir.setText(t["btn_browse_folder"])
            self.lbl_output_dir.setText(t["lbl_output_dir"])
            self.btn_browse_out.setText(t["btn_browse"])
            self.card_preset_title.setText(t["card_preset_title"])
            self.lbl_res.setText(t["lbl_res"])
            self.lbl_fg.setText(t["lbl_fg"])
            self.lbl_layout.setText(t["lbl_layout"])
            self.lbl_game_lang.setText(t["lbl_game_lang"])
            self.chk_pretranslate.setText(t["chk_pretranslate"])
            self.chk_ffpkg.setText(t["chk_ffpkg"])
            self.chk_native_ui.setText(t["chk_native_ui"])

            # Page 2
            self.p2_title.setText(t["p2_title"])
            self.p2_desc.setText(t["p2_desc"])
            self.card_art_title.setText(t["card_art_title"])
            self.card_art_hint.setText(t["card_art_hint"])
            self.lbl_cover_url.setText(t["lbl_cover_url"])
            self.btn_fetch_url.setText(t["btn_fetch_url"])
            self.lbl_cover_file.setText(t["lbl_cover_file"])
            self.btn_browse_cover.setText(t["btn_browse"])
            self.lbl_logo_file.setText(t["lbl_logo_file"])
            self.btn_browse_logo.setText(t["btn_browse"])
            self.btn_apply_art.setText(t["btn_apply_art"])
            self.card_tree_title.setText(t["card_tree_title"])
            self.card_tree_hint.setText(t["card_tree_hint"])

            # Page 3
            self.p3_title.setText(t["p3_title"])
            self.p3_desc.setText(
                t["p3_desc"].format(
                    title_root=self._active_storage.title_root,
                    data_root=self._active_storage.data_root,
                )
            )
            self.card_conn_title.setText(t["card_conn_title"])
            self.card_conn_hint.setText(t["card_conn_hint"])
            self.lbl_p3_ip.setText(t["ip_label"])
            self.lbl_p3_port.setText(t["port_label"])
            self.lbl_storage.setText(t["lbl_storage"])
            self.lbl_deploy_auto.setText(t["deploy_auto_note"])
            self._refresh_status_card()

            # Refresh storage dropdown labels in active language
            cur_root = self._active_storage.root
            self.storage_combo.blockSignals(True)
            self.storage_combo.clear()
            sel = 0
            for i, st in enumerate(self._storage_targets):
                self.storage_combo.addItem(st.label(self._lang), st.root)
                if st.root == cur_root:
                    sel = i
            self.storage_combo.setCurrentIndex(sel)
            self.storage_combo.blockSignals(False)

            # Bottom bar
            self.activity_label.setText(t["activity"])
            self.log_box.setAccessibleName(t["activity"])
            self.btn_verify.setText(t["btn_verify"])
            self.btn_ftp_only.setText(t["btn_ftp_only"])
            self.btn_build.setText(t["btn_build"])
            self.btn_cancel_build.setText("Interrumpir compilación" if self._lang == "es" else "Interrupt build")
            self.btn_build_deploy.setText(t["btn_build_deploy"])
            if not self.log_box.toPlainText().strip():
                self._log(t["log_ready"])

        def _log(self, msg: str) -> None:
            self.log_box.appendPlainText(msg)

        def _refresh_tree(self) -> None:
            self.tree_box.setPlainText(
                format_ps5_structure_tree(
                    self._active_storage.root,
                    self._lang,
                    ffpkg=self.chk_ffpkg.isChecked(),
                )
            )

        def _refresh_status_card(self) -> None:
            t = UI_STRINGS[self._lang]
            if self._connected:
                self.lbl_status_dot.setText(f"● PS5 ({self._ps5_host} · {self._active_storage.root})")
                self.btn_connect_sb.setText(f"✓ {t['btn_connected_sidebar']}")
                self.btn_connect_sb.setObjectName("EmeraldBtn")
                self.btn_connect_page.setText(t["btn_reconnect_page"])
            else:
                self.lbl_status_dot.setText(f"● {t['status_ready']}")
                self.btn_connect_sb.setText(t["btn_connect_sidebar"])
                self.btn_connect_sb.setObjectName("")
                self.btn_connect_page.setText(t["btn_connect_page"])
            self.lbl_status_dot.setProperty("connected", self._connected)
            self.lbl_status_dot.style().unpolish(self.lbl_status_dot)
            self.lbl_status_dot.style().polish(self.lbl_status_dot)
            self.btn_connect_sb.style().unpolish(self.btn_connect_sb)
            self.btn_connect_sb.style().polish(self.btn_connect_sb)

        def _on_storage_changed(self, idx: int) -> None:
            if 0 <= idx < len(self._storage_targets):
                self._active_storage = self._storage_targets[idx]
                self._refresh_tree()
                self._refresh_status_card()
                t = UI_STRINGS[self._lang]
                self.p3_desc.setText(
                    t["p3_desc"].format(
                        title_root=self._active_storage.title_root,
                        data_root=self._active_storage.data_root,
                    )
                )

        def _open_connect_dialog(self) -> None:
            dlg = PS5ConnectDialog(
                self.ip_edit.text().strip() or self._ps5_host,
                int(self.port_spin.value()),
                self._lang,
                self,
            )
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_target is not None:
                self._connected = True
                self._ps5_host = dlg.selected_host
                self._ps5_port = dlg.selected_port
                self._storage_targets = dlg.detected_targets or default_storage_targets()
                self._active_storage = dlg.selected_target
                self.ip_edit.setText(self._ps5_host)
                self.port_spin.setValue(self._ps5_port)
                self._apply_lang()
                self._refresh_tree()
                self._refresh_status_card()
                self._log(
                    f"[ok] PS5 connected at {self._ps5_host}:{self._ps5_port} "
                    f"[storage: {self._active_storage.root}] ({len(self._storage_targets)} drives)"
                )

        def _browse_game_file(self) -> None:
            path, _ = QFileDialog.getOpenFileName(
                self,
                UI_STRINGS[self._lang]["lbl_game_input"],
                "",
                f"{UI_STRINGS[self._lang]['archive_filter']} (*.nup *.nx *.zip *.tar *.tar.gz *.tgz *.tar.xz *.7z)",
            )
            if path:
                self.game_edit.setText(path)

        def _browse_game_folder(self) -> None:
            path = QFileDialog.getExistingDirectory(self, UI_STRINGS[self._lang]["lbl_game_input"])
            if path:
                self.game_edit.setText(path)

        def _browse_sdk(self) -> None:
            folder = QFileDialog.getExistingDirectory(self, UI_STRINGS[self._lang]["lbl_sdk"], self.sdk_edit.text())
            if folder:
                self.sdk_edit.setText(folder)
                self._save_sdk()

        def _save_sdk(self) -> None:
            self.settings.setValue("sdkDirectory", self.sdk_edit.text().strip())

        def _selected_sdk(self) -> Path | None:
            value = self.sdk_edit.text().strip()
            return Path(value).expanduser() if value else None

        def _browse_output_dir(self) -> None:
            path = QFileDialog.getExistingDirectory(self, UI_STRINGS[self._lang]["lbl_output_dir"])
            if path:
                self.out_edit.setText(path)

        def _browse_cover_file(self) -> None:
            path, _ = QFileDialog.getOpenFileName(
                self,
                UI_STRINGS[self._lang]["lbl_cover_file"],
                "",
                "Images (*.png *.jpg *.jpeg *.webp);;All Files (*)",
            )
            if path:
                self.cover_edit.setText(path)
                self._update_art_preview(Path(path))

        def _browse_logo_file(self) -> None:
            path, _ = QFileDialog.getOpenFileName(
                self,
                UI_STRINGS[self._lang]["lbl_logo_file"],
                "",
                "PNG Images (*.png);;All Files (*)",
            )
            if path:
                self.logo_edit.setText(path)

        def _update_art_preview(self, img_path: Path) -> None:
            if img_path.is_file():
                pm = QPixmap(str(img_path))
                if not pm.isNull():
                    self.art_preview.setPixmap(
                        pm.scaled(
                            136,
                            136,
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )

        def _on_fetch_art_url(self) -> None:
            url = self.art_url_edit.text().strip()
            if not url.startswith(("http://", "https://")):
                self._log("[warn] Enter a valid http(s) image URL.")
                return
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "PS5OrbBuilder/1.0"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = resp.read()
                tmp = Path(tempfile.gettempdir()) / "orb_ps5_cover_fetched.png"
                tmp.write_bytes(data)
                self.cover_edit.setText(str(tmp))
                self._update_art_preview(tmp)
                self._log(f"[art] Downloaded cover image -> {tmp}")
            except Exception as exc:
                self._log(f"[err] Fetch failed: {exc}")

        def _bundle_paths(self) -> tuple[Path, Path]:
            out_root = Path(self.out_edit.text().strip() or str(default_title_dir().parent)).expanduser()
            title_dir = out_root if out_root.name == TITLE_ID else (out_root / TITLE_ID)
            shader_dir = out_root / "shader_cache"
            return title_dir, shader_dir

        def _on_apply_artwork(self) -> None:
            if self._is_busy():
                return
            cover_txt = self.cover_edit.text().strip()
            if not cover_txt or not Path(cover_txt).is_file():
                QMessageBox.warning(self, TITLE_ID, UI_STRINGS[self._lang]["err_no_art"])
                return
            title_dir, _ = self._bundle_paths()
            cover_path = Path(cover_txt)
            logo_txt = self.logo_edit.text().strip()
            logo_path = Path(logo_txt) if logo_txt and Path(logo_txt).is_file() else None
            self._set_busy(True, label="Artwork / Arte...")
            self._log(f"[art] Generating artwork -> {title_dir / 'sce_sys'}")

            def work():
                return run_artwork(title_dir, cover_path, logo_path,
                                   progress_cb=worker.emit_progress)

            worker = TaskWorker(work)
            self._worker = worker
            worker.progress.connect(self._on_progress)
            worker.finished_ok.connect(self._on_artwork_done)
            worker.failed.connect(self._on_artwork_failed)
            worker.start()

        def _on_artwork_done(self, sce_sys: Any) -> None:
            # QPixmap and every widget update stay on the GUI thread.
            self._update_art_preview(Path(sce_sys) / "icon0.png")
            self.progress_bar.setValue(100)
            self.progress_bar.setFormat("100% · OK")
            self._set_busy(False)
            self._log(f"[ok] Applied auto-sized PS5 artwork -> {sce_sys} (icon0.png + pic0.dds + pic1.dds)")

        def _on_artwork_failed(self, err: str) -> None:
            self._on_task_failed(f"Artwork failed: {err}")

        def _is_busy(self) -> bool:
            return self._task_result_pending or (self._worker is not None and self._worker.isRunning())

        def closeEvent(self, event: QCloseEvent) -> None:
            if self._is_busy():
                event.ignore()
                self._log(UI_STRINGS[self._lang]["close_while_busy"])
                return
            super().closeEvent(event)

        def _set_busy(self, busy: bool, *, label: str = "") -> None:
            self._task_result_pending = busy
            if not busy:
                self.btn_cancel_build.hide()
                self._cancel_request = None
            self.detail_label.hide()
            self.detail_bar.hide()
            self._overall_stage = ""
            for w in (
                self.stack,
                self.btn_es,
                self.btn_en,
                self.btn_connect_sb,
                self.btn_verify,
                self.btn_ftp_only,
                self.btn_build,
                self.btn_build_deploy,
                self.btn_apply_art,
            ):
                w.setEnabled(not busy)
            if busy:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(2)
                self.progress_bar.setFormat(f"%p% · {label}" if label else "%p%")
                self.progress_bar.show()
                self._activity_started = self._activity_last_output = time.monotonic()
                self._refresh_activity_clock()
                self.activity_clock.show()
                self._activity_timer.start()
            else:
                self._activity_timer.stop()
                self.activity_clock.hide()

        def _refresh_activity_clock(self) -> None:
            now = time.monotonic()
            def duration(seconds):
                seconds = max(0, int(seconds))
                return f"{seconds // 3600:02d}:{(seconds // 60) % 60:02d}:{seconds % 60:02d}"
            elapsed = duration(now - self._activity_started)
            quiet = duration(now - self._activity_last_output)
            if self._lang == "es":
                text = f"Tiempo: {elapsed} | Última salida: hace {quiet} | Progreso estimado"
            else:
                text = f"Elapsed: {elapsed} | Last output: {quiet} ago | Estimated progress"
            self.activity_clock.setText(text)

        def _on_progress(self, pct: int, msg: str) -> None:
            if msg.startswith("[ftp]"):
                self.btn_cancel_build.hide()
            self.progress_bar.show()
            self._activity_last_output = time.monotonic()
            self._refresh_activity_clock()
            self.progress_bar.setValue(max(self.progress_bar.value(), min(100, pct)))
            detail = detail_from_message(msg)
            stage = msg.strip()
            if stage.startswith(tuple(f"[{i}/7]" for i in range(1, 8))):
                self._overall_stage = stage
            if detail is not None:
                done, total, description = detail
                self.detail_label.setText(description)
                if total > 0:
                    self.detail_bar.setRange(0, 1000)
                    self.detail_bar.setTextVisible(True)
                    self.detail_bar.setValue(int(1000 * done / total))
                    self.detail_bar.setFormat(f"{100 * done / total:.1f}%")
                else:
                    self.detail_bar.setRange(0, 0)
                    self.detail_bar.setTextVisible(False)
                self.detail_label.show()
                self.detail_bar.show()
                if "[detail] " in msg:
                    msg = description
            if pct >= 100:
                self.detail_label.hide()
                self.detail_bar.hide()
            text = self._overall_stage or msg
            short = text if len(text) <= 78 else (text[:75] + "...")
            self.progress_bar.setFormat(f"%p% · {short}")
            if msg:
                self._log(msg)

        def _on_verify(self) -> None:
            if self._is_busy():
                return
            if os.name == "nt":
                title_dir, shader_dir = self._bundle_paths()
                sdk_dir = self._selected_sdk()
                self._set_busy(True, label="Verify / initialize private WSL2...")
                self._log("[WSL2] Checking private build environment; first use may import the bundled filesystem.")
                def check_private():
                    return collect_readiness(title_dir, shader_dir, sdk_dir=sdk_dir,
                                             progress_cb=worker.emit_progress)
                worker = TaskWorker(check_private)
                self._worker = worker
                worker.progress.connect(self._on_progress)
                worker.finished_ok.connect(self._on_verify_done)
                worker.failed.connect(self._on_task_failed)
                worker.start()
                return
            try:
                report = collect_readiness(*self._bundle_paths(), sdk_dir=self._selected_sdk())
                self._log(format_readiness(report, lang=self._lang))
            except Exception as exc:
                self._log(f"[err] Verify Kit failed: {exc}")

        def _on_verify_done(self, report: Any) -> None:
            self.progress_bar.hide()
            self._set_busy(False)
            self._log(format_readiness(report, lang=self._lang))
            self._log("[ok] Private WSL2 environment verified.")

        def _on_deploy_only(self) -> None:
            if self._is_busy():
                return
            host = self.ip_edit.text().strip()
            port = int(self.port_spin.value())
            if not host:
                QMessageBox.warning(self, TITLE_ID, UI_STRINGS[self._lang]["err_no_ip"])
                return
            title_dir, shader_dir = self._bundle_paths()
            if (title_dir.parent / ".orbitals-build-session.json").is_file():
                QMessageBox.warning(self, TITLE_ID, "This output has an incomplete build. Resume the build or select a verified output folder before deployment.")
                return
            ffpkg_path = title_dir.parent / f"{TITLE_ID}.ffpkg"
            game_txt = self.game_edit.text().strip()
            game_input = Path(game_txt) if game_txt else None
            self._set_busy(True, label="FTP Deploy...")
            if self.chk_ffpkg.isChecked() and ffpkg_path.is_file():
                self._log(f"[ftp] Deploying {ffpkg_path.name} -> {host}:{port} ({self._active_storage.root}/homebrew/)...")
                worker = TaskWorker(
                    deploy_ffpkg,
                    host,
                    port,
                    ffpkg_path,
                    storage_root=self._active_storage.root,
                )
            else:
                self._log(f"[ftp] Deploying {TITLE_ID} -> {host}:{port} ({self._active_storage.root})...")
                worker = TaskWorker(
                    deploy_title_from_input,
                    host,
                    port,
                    title_dir,
                    shader_cache_dir=shader_dir,
                    game_input=game_input,
                    include_shaders=True,
                    include_ini=True,
                    include_romfs=True,
                    storage_root=self._active_storage.root,
                )
            self._worker = worker
            worker.progress.connect(self._on_progress)
            worker.finished_ok.connect(self._on_deploy_done)
            worker.failed.connect(self._on_task_failed)
            worker.start()

        def _on_deploy_done(self, res: Any) -> None:
            self.progress_bar.setValue(100)
            self.progress_bar.setFormat("100% · OK")
            self._set_busy(False)
            self._log(
                f"[ok] PS5 FTP deploy complete ({self._active_storage.root}): "
                f"{len(res.uploaded)} uploaded, {len(res.skipped)} skipped (saves/ protected)."
            )

        def _on_build(self, *, deploy_after: bool) -> None:
            if self._is_busy():
                return
            game_txt = self.game_edit.text().strip()
            if not game_txt:
                QMessageBox.warning(self, TITLE_ID, UI_STRINGS[self._lang]["err_no_game"])
                return
            sdk_dir = self._selected_sdk()
            language = self._lang
            framegen = self.fg_combo.currentData() == "1"
            accept_bottom = self.layout_combo.currentData() == "playstation"
            game_language = int(self.lang_game_combo.currentData())
            cover_txt = self.cover_edit.text().strip()
            logo_txt = self.logo_edit.text().strip()
            if not (cover_txt and Path(cover_txt).is_file() and logo_txt and Path(logo_txt).is_file()):
                self._select_page(1)
                self._log(f"[warn] {UI_STRINGS[self._lang]['err_need_cover_logo']}")
                QMessageBox.warning(self, TITLE_ID, UI_STRINGS[self._lang]["err_need_cover_logo"])
                return
            host = self.ip_edit.text().strip()
            if deploy_after and not host:
                QMessageBox.warning(self, TITLE_ID, UI_STRINGS[self._lang]["err_no_ip"])
                return
            title_dir, shader_dir = self._bundle_paths()
            port = int(self.port_spin.value())
            storage_root = self._active_storage.root
            build_shaders = self.chk_pretranslate.isChecked()
            use_ffpkg = self.chk_ffpkg.isChecked()
            use_native_ui = self.chk_native_ui.isChecked()
            resolution = str(self.res_combo.currentData())
            self._set_busy(True, label="PS5 Build...")
            cancel_request = CancelRequest() if sys.platform == "win32" else None
            self._cancel_request = cancel_request
            if cancel_request is not None:
                self.btn_cancel_build.setEnabled(True)
                self.btn_cancel_build.show()
            if (title_dir.parent / ".orbitals-build-session.json").is_file():
                self._log("[resume] Checking reusable build files; incomplete stages will be retried.")
            self._log(f"[build] Starting PS5 build -> {title_dir} (shaders={build_shaders})...")

            worker_ref: list[TaskWorker] = []

            def _do_build() -> Any:
                w = worker_ref[0]
                scale = 0.88 if deploy_after else 1.0
                resolved_game = run_full_build(
                    game_input=Path(game_txt),
                    sdk_dir=sdk_dir,
                    title_dir=title_dir,
                    shader_cache_dir=shader_dir,
                    build_shaders=build_shaders,
                    pack_ffpkg=use_ffpkg,
                    native_playstation_ui=use_native_ui,
                    cover_image=Path(cover_txt) if cover_txt and Path(cover_txt).is_file() else None,
                    logo_image=Path(logo_txt) if logo_txt and Path(logo_txt).is_file() else None,
                    resolution=resolution,
                    ue_fps=30,
                    framegen=framegen,
                    accept_bottom=accept_bottom,
                    game_language=game_language,
                    lang=language,
                    progress_cb=lambda pct, msg: w.emit_progress(int(pct * scale), msg),
                    **({"cancel_request": cancel_request} if cancel_request is not None else {}),
                )
                if cancel_request is not None and not cancel_request.finish_build():
                    w.emit_progress(100, "[ok] Build finished before interruption; FTP deployment skipped.")
                    return resolved_game
                if deploy_after:
                    w.emit_progress(90, f"[ftp] Uploading to PS5 ({storage_root})...")
                    if use_ffpkg:
                        deploy_ffpkg(
                            host,
                            port,
                            title_dir.parent / f"{TITLE_ID}.ffpkg",
                            storage_root=storage_root,
                            progress_cb=lambda m: w.emit_progress(95, m),
                        )
                    else:
                        deploy_full_title(
                            host,
                            port,
                            title_dir,
                            shader_cache_dir=shader_dir,
                            game_dir=resolved_game,
                            include_shaders=True,
                            include_ini=True,
                            include_romfs=True,
                            storage_root=storage_root,
                            progress_cb=lambda m: w.emit_progress(95, m),
                        )
                    w.emit_progress(100, "[ok] FTP deploy complete.")
                return resolved_game

            worker = TaskWorker(_do_build)
            worker_ref.append(worker)
            self._worker = worker
            worker.progress.connect(self._on_progress)
            worker.finished_ok.connect(self._on_build_done)
            worker.cancelled.connect(self._on_build_cancelled)
            worker.failed.connect(self._on_task_failed)
            worker.start()

        def _on_cancel_build(self) -> None:
            request = self._cancel_request
            if request is None:
                return
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Interrupt build")
            dialog.setText("Stop the current build?")
            dialog.setInformativeText(
                "Keep progress: reuse verified extraction and completed compilation work next time. "
                "Interrupted operations may need to restart.\n\n"
                "Discard progress: remove incomplete folders owned by this build session. "
                "Pre-existing files and published packages are not selected for deletion. "
                "The build must stop before cleanup begins.")
            keep = dialog.addButton("Stop and keep progress", QMessageBox.ButtonRole.AcceptRole)
            discard = dialog.addButton("Stop and discard progress", QMessageBox.ButtonRole.DestructiveRole)
            cont = dialog.addButton("Continue building", QMessageBox.ButtonRole.RejectRole)
            dialog.setDefaultButton(cont)
            dialog.setEscapeButton(cont)
            dialog.exec()
            clicked = dialog.clickedButton()
            if clicked not in (keep, discard):
                return
            try:
                accepted = request.request("keep" if clicked is keep else "discard")
            except OSError as exc:
                self._log(f"[err] Unable to request interruption: {exc}")
                return
            if accepted:
                self.btn_cancel_build.setEnabled(False)
                self._log("[cancel] Interruption requested. Waiting for build processes to stop...")
            else:
                self._log("[cancel] Build already finished or interruption already requested.")

        def _on_build_cancelled(self, message: str) -> None:
            self.progress_bar.hide()
            self._set_busy(False)
            self._log(f"[cancel] {message}")

        def _on_build_done(self, _res: Any) -> None:
            self.progress_bar.setValue(100)
            self.progress_bar.setFormat("100% · OK")
            self._set_busy(False)
            self._log("[ok] PS5 build pipeline finished cleanly!")

        def _on_task_failed(self, err: str) -> None:
            self.progress_bar.hide()
            self._set_busy(False)
            self._log(f"[err] {err}")

    return PS5OrbitalsBuilderWindow


ORBITALS_STYLESHEET = THEME_QSS


def _get_window_cls() -> Any:
    return _build_qt_classes()


try:
    PS5OrbitalsBuilderWindow = _get_window_cls()
except Exception:  # pragma: no cover - headless environments without PyQt6
    PS5OrbitalsBuilderWindow = None  # type: ignore[assignment]


def _launch_qt(lang: str = "en") -> int:
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    from PyQt6.QtGui import QIcon

    app.setApplicationName("PS5 Orbitals Builder")
    app.setWindowIcon(QIcon(str(BUILDER_ICON)))
    app.setStyleSheet(THEME_QSS)
    cls = PS5OrbitalsBuilderWindow or _get_window_cls()
    win = cls(lang=lang)
    win.show()
    return app.exec()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"PS5 Orb Builder GUI ({TITLE_ID})")
    ap.add_argument("--lang", choices=("es", "en"), default="en")
    args = ap.parse_args(argv)
    return _launch_qt(lang=args.lang)


if __name__ == "__main__":
    raise SystemExit(main())
