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

In the desktop Builder, select **Native PlayStation UI (experimental)** before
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
temporary directory, selects exactly 24, checks source hashes, preserves their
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
both current and historical patch filenames. This packaging change is under
console investigation, not a confirmed fix for the unchanged menu labels.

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

- Eleven colour resources and ten highlight positions in one settings widget
  reproduce the v0.4 numeric changes byte for byte.
- Four lobby textures and the settings texture are encoded from the authorized
  source PNGs. Their complete legacy exports reproduce v0.4 byte for byte.
- Seven small button/stick/shoulder textures are transformed from local game
  geometry. Face symbols are drawn from geometric primitives; no original button
  artwork is included. This implementation regenerates those textures and is
  **not a byte-identical copy of the seven v0.4 overlays**. It needs a new visual test.
- The two button-inversion labels are patched in `de-DE`, `en-US`, `es-419`,
  `es-ES`, `fr-FR`, `it-IT`, `ja-JP`, `ko-KR`, `pl-PL`, `pt-BR`, `ru-RU`, `zh-CN`
  and `zh-Hant`. All 13 outputs matched the corrected v0.4 files. Token matching
  avoids the earlier English `Buttons` → `×uttons` error.

Animation graphs, durations, masks and player-identification colours outside the
explicit recipe are left untouched. This does not establish that every transition
or animation renders correctly on the console.

## Validation status and known limitations

The historical prototype had 24/24 IoStore assets verified, 13 localization
members compared, and a clean UFS2 filesystem check. The user reported that v0.3
worked with minor visual issues. These observations are not a PS5 pass for this PR.

**Still pending on PS5 Pro:**

- Lobby: both controllers, local/online menu backgrounds and animation timing.
- Menu transitions: rush, star and chapter transitions; unintended remaining reds.
- Settings: all ten highlights, stick and shoulder overlays, button glyph alignment.
- Localization: archive load priority and font coverage for `○ × □ △`, especially
  French/English and the other 11 languages; inverted-button settings behaviour.
- Full Builder → FFPKG → console path, including image-based RomFS input.

**Console evidence, 11 December 2026:** contributor screenshots of the private
v0.4.1 calibration candidate show the lobby idle/ready states, settings highlights,
and changed action legends when inversion options are toggled. They do not prove
in-game input behaviour, animation timing, or the full Builder pipeline. The old
A/B and Y/X menu labels remain visible; successful LocRes archive comparisons did
not establish that the translations load on console.

**Callout calibration in progress:** v0.4.2 extends the left-stick line to its
visible rim and shifts the right-stick vertical line onto the observed stick axis.
It retains the prior left-line height and Options/Pause translation. These are
numeric edits to the existing widget, not a replacement illustration. The shared
MOVE/SPRINT label grouping and remaining face/shoulder routes still need visual
review; no complete alignment pass is claimed. Apparent doubled L2/R2 legend icons
in selected screenshots also need a stationary screenshot or video to distinguish
an animation frame from a persistent defect.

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
