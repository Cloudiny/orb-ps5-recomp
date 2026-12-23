# Native PlayStation UI (experimental)

This opt-in visual overlay adapts the lobby controllers, settings controller,
button symbols, selected menu colours/transitions, and two settings labels in
13 languages. It is based on the contributor's DualSense v0.4 prototype.
It does not add controller input, adaptive triggers, haptics, or other runtime
DualSense features; the port already handles controller input.

The Builder checkbox and `--native-playstation-ui` flag are **off by default**.
With the option off, the existing build path is unchanged. With it on, the builder
creates a separate local game view and packages/deploys that view. It never writes
into the selected dump. An unsupported asset hash stops the build before PS5 code
compilation rather than applying offsets to an unknown game version.

## Prerequisites

- Your own compatible, legally obtained, decrypted dump. No extraction keys,
  game downloads, or decryption bypass are supplied by this feature.
- Python with Pillow. The validation environment used Python 3.9 and Pillow 11.3.0.
- `retoc_cli` 0.1.5, tested at commit
  `885a8dae740cb1ce1e41ff2e74f67f9f0c118237` of
  [trumank/retoc](https://github.com/trumank/retoc).
- `repak_cli` 0.2.3, tested at commit
  `355b5f62f51959c7cc6dd5a51708646ef483065d` of
  [trumank/repak](https://github.com/trumank/repak).

Install the tools separately and put them on PATH, or set `ORBITALS_RETOC` and
`ORBITALS_REPAK` to their executable paths. The optional feature does not download
or bundle these executables. On Windows, install them in the Builder's Linux/WSL
environment; Windows-side PATH entries are not sufficient. Packaged-app and WSL
end-to-end operation remain untested.

Only the exact legacy asset hashes in `builder/assets/native_playstation_ui/recipe.json`
are supported. They were checked against the local v0.4 source dump labelled
`v327680`; that filename is not a general compatibility guarantee. Conversion uses
Unreal Engine `UE5_6`. A different retoc revision can also produce different legacy
headers and will be rejected. Do not remove the hash checks to force compatibility.

## Build

PS5RecompHub drives the headless AppImage, which excludes `builder/gui.py`.
The WSL entry point accepts the JSON boolean `"native_playstation_ui": true`
for full builds. It defaults to false. Install the external CLI tools
`retoc` and `repak` in the build environment before enabling it.
Fast Update (`--eboot-only`) skips UI preparation even when enabled, leaving
`romfs.bin` and existing UI archives untouched by the overlay step.

In the standalone desktop Builder, select **Native PlayStation UI (experimental)** before
starting the build. The option is independent of the existing button-accept preset.

For an existing CLI build, add `--native-playstation-ui`, for example:

```sh
python3 -m builder.cli --build --game-dir /path/to/dump \
  --native-playstation-ui --pack-ffpkg
```

All ordinary SDK, artwork and build prerequisites still apply. The selected game
may use loose `romfs/` or a decrypted `romfs.bin`. Image input is expanded into a
private build directory because the runtime prioritizes `romfs.bin` over loose
files. This needs additional disk space roughly equal to the expanded RomFS.
No overlay is silently placed beside an image the runtime would prefer.

Each enabled build gets a new directory under the build work root's `native_ui/`.
Keep the returned prepared game view while using loose-file deployment; it contains
the patched files. Old prepared views can be removed manually after they are no
longer needed. They are never automatically selected by a later disabled build.
Disabling the option affects newly built packages, not an already installed title.

To prepare just the three local patch files without building a PS5 executable:

```sh
python3 -m builder.native_playstation_ui \
  --paks /path/to/unmodified/romfs/Orbitals/Content/Paks \
  --output /path/to/private/new-patch-directory
```

The destination must not exist. The script extracts only matching assets into a
temporary directory, selects exactly 37, checks source hashes, preserves their
headers, applies the recipe, builds the IoStore overlay, runs `retoc verify`, packs
the 13 LocRes files in V11 format, and compares every localization archive member
with its staged source. A failed operation does not publish a partial destination.

The private output consists of:

- `Orbitals-DualSense_P.pak`
- `Orbitals-DualSense_P.ucas`
- `Orbitals-DualSense_P.utoc`

The localization files now live in `Orbitals-DualSense_P.pak`, alongside its
matching `.utoc` and `.ucas`. The separate localization PAK from earlier candidates
is no longer generated. Always build from an unmodified dump; the builder rejects
both current and historical patch filenames. The v0.4.7 console captures show the updated labels in English and French.

These outputs contain locally derived game resources. **Do not commit, attach to
the PR, upload as a release, or redistribute them.** The same applies to FFPKGs,
extracted Unreal files, localization files, `scriptobjects.bin`, and game screenshots
used for private validation. The contribution includes no such files.

## Reproducibility and scope

The recipe stores resource names, SHA-256 fingerprints and short numeric edits,
not cooked headers, serialized exports, texture payloads, or binary game deltas.
The two PNG source illustrations were created for this project and supplied with
the contributor's permission; see their [provenance](../builder/assets/native_playstation_ui/ARTWORK.md).

Packaging runs retoc without parallel conversion and limits repak to one worker
to avoid completion-order differences. Two clean builds with the pinned tools
produced byte-identical copies of all four historical output archives. This check is local
to the tested toolchain; cross-platform byte reproducibility is not yet verified.

## DualSense v0.4.7

The 37 resources cover the original 24 lobby, settings, highlight and colour
resources plus four shared text widgets, four legacy legend rings, four
PlayStation glyphs and a confirmation dialog. The recipe reduces 28 font
sizes from 32 to 30. The renderer clears the old rings and centres each
104 × 104 glyph inside its 128 × 128 texture. The dialog uses a more opaque
background for contrast.

The two inversion labels use button names in English and French. The other
11 locales retain symbol substitution. Only the two target entries change.

## Console validation

Private v0.4.7 captures show readable selected rows and updated button names
in English and French. The diagram swaps trigger actions, the emote button
and both face-button pairs. Camera direction arrows reverse on each axis.
These checks cover the settings screen. Gameplay, transitions, lobby timing,
the reset confirmation, the other locales and a full Builder deployment
still need separate checks.

Pillow 12.1+ uses `get_flattened_data()`; older Pillow versions retain the legacy
iterator. A synthetic regression test checks identical rendered output without
calling the deprecated API when the replacement is available.

Run the host checks with:

```sh
python3 -m pytest -q tests/test_native_playstation_ui.py \
  tests/test_ffpkg_romfs.py tests/test_build_presets.py \
  tests/test_builder_gui_and_storage.py tests/test_private_windows_backend.py
```

The tests use synthetic fixtures only. A successful host test or `retoc verify`
checks structure and build behaviour, not PS5 visual correctness.
