# Changelog

[🇮🇹 Italiano](CHANGELOG.md) · 🇬🇧 English

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
the project follows [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-05

First public release.

### Interface
- PySide6 GUI with a virtual preview built for **50,000+ files**: filtering, natural sorting
  (1, 2, … 10), per-row status (OK, conflict, invalid name, …) and background work with a
  progress bar and cancellation.
- **Light / Dark / Auto** themes (follows the operating system theme).
- **Italian and English** interface (GUI, CLI, methods, tags and messages), chosen from
  *Options → Language* or with `--lang` / `FILESHIFT_LANG`.
- **More languages with a JSON file** (`lang/FileShift-i18n-<code>.json`), no rebuild needed:
  the English catalog is the template, missing texts fall back to English and the menu shows
  how much is translated. *New translation…* in the menu and
  `fileshift languages --new/--check` for translators.
- The **last method chain** is restored on reopen; *Recently used chains* menu.
- **Counter** of files renamed in the current session in the status bar.
- **Info** (any tag), **New date** and **Destination** preview columns.

### Renaming methods
- **14 methods**: New name with tags, Case, Remove part, Remove pattern, Replace, Insert,
  Move part, Names from list, Replace from list, Date/time, Clean/shorten, Numbering, Swap,
  Script.
- **Literal / wildcard (`*` `?`) / Regex** matching in pattern-based methods.
- Python (with a per-file timeout) and JavaScript (Node.js or `quickjs`) **scripts**.
- Method chains can be saved and loaded as JSON; sample presets in `examples/presets/`.

### Tags and metadata
- Tags for files, folders, counters, dates, **EXIF**, **XMP** (sidecars too), **GPS**,
  **ID3/audio** and **video** (pymediainfo or ffprobe), read only on demand with an LRU cache.

### Execution and safety
- Handles **collisions** and name swaps (A↔B), using temporary names only when needed;
  files and/or **folders** (renamed bottom-up).
- Batch modes **Rename**, **Copy**, **Move** (optionally keeping the structure) and
  **Timestamps only** (modified, accessed and created).
- **Undo** and **History** based on a JSON log of operations, with recovery after a crash.
- Full **Unicode** support (NFC on macOS, long paths on Windows, UTF-8 logs).

### Command line and build
- **CLI** (`run`, `preview`, `undo`, `history`, `methods`, `tags`) with `--json` output;
  `pip install .` creates the `fileshift` and `fileshift-gui` commands.
- Single launcher in the project root: `FileShift.pyw`.
- Two separate distributions per system: **installed** (Windows setup built with Inno Setup,
  per user or for all users, optional folder context menu and PATH; `.dmg` for macOS; `.deb`
  for Linux) and **portable** (archive with `portable.txt`, data and translations next to the
  executable).
- PyInstaller or Nuitka builds (GUI + `FileShift-cli`) and a GitHub Actions workflow on
  **Node 24** for Windows, Linux and macOS.

[1.0.0]: https://github.com/LainX84/FileShift/releases/tag/v1.0.0
