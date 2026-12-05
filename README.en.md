<p align="center">
  <img src="assets/icon.png" width="112" alt="FileShift icon">
</p>

<h1 align="center">FileShift</h1>

<p align="center">
  <b>Bulk renaming of files and folders (50,000+): fast, safe and undoable.</b><br>
  14 methods · EXIF/XMP/GPS/ID3/Video tags · Python/JS scripts · Copy/Move · CLI<br>
  Open source, cross-platform, free.
</p>

<p align="center">
  <a href="https://github.com/LainX84/FileShift/releases/latest"><img src="https://img.shields.io/github/v/release/LainX84/FileShift?label=version" alt="Latest version"></a>
  <a href="https://github.com/LainX84/FileShift/releases"><img src="https://img.shields.io/github/downloads/LainX84/FileShift/total?label=downloads" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/GUI-PySide6%20(Qt%206)-41cd52.svg" alt="PySide6">
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg" alt="Windows | Linux | macOS">
  <a href="https://github.com/LainX84/FileShift/actions/workflows/build.yml"><img src="https://github.com/LainX84/FileShift/actions/workflows/build.yml/badge.svg" alt="Build"></a>
</p>

<p align="center">
  <a href="https://github.com/LainX84/FileShift/releases/latest"><b>⬇ Download FileShift</b></a> ·
  <a href="https://github.com/LainX84/FileShift/issues">Report an issue</a>
</p>

<p align="center"><a href="README.md">🇮🇹 Italiano</a> · <b>🇬🇧 English</b></p>

<p align="center">
  <img src="assets/screenshots/en/main-window.png" alt="FileShift main window (light theme)" width="100%">
</p>

---

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [The 14 renaming methods](#the-14-renaming-methods)
- [Dynamic tags and metadata](#dynamic-tags-and-metadata)
- [Batch modes, folders and dates](#batch-modes-folders-and-dates)
- [Python and JavaScript scripts](#python-and-javascript-scripts)
- [Command line (CLI)](#command-line-cli)
- [Safe execution, logs and Undo](#safe-execution-logs-and-undo)
- [Download: installed or portable](#download-installed-or-portable)
- [Quick start](#quick-start)
- [Languages and translations](#languages-and-translations)
- [Building for Windows, Linux and macOS](#building-for-windows-linux-and-macos)
- [Icons and screenshots](#icons-and-screenshots)
- [Tests](#tests)
- [Project structure](#project-structure)
- [Why PySide6](#why-pyside6)

## Features

- **Live preview**: original name → new name, status, destination and new dates. It updates
  on every change to methods, filters or options and is computed in the background.
- **14 renaming methods** in a sortable **chain**, with enable/disable, duplicate and JSON
  import/export.
- **Text, wildcards (`*` `?`) and Regex** (groups `\1`, `$1`, `${name}`) in every
  pattern-based method.
- **Dynamic tags**: `<Name>`, `<Ext>`, `<Dir>`, `<Date>`, `<Counter>`, `<EXIF:…>`,
  `<XMP:…>`, `<GPS:…>`, `<ID3:…>`, `<Video:…>`…
- **Metadata read only when needed and cached**: a text-only chain never opens the files,
  even with 50,000+ items.
- **Scripts** in Python (native) and JavaScript (Node.js or `quickjs`), with a per-file time
  limit and error handling.
- **Files, folders or both**: nested folders are renamed bottom-up.
- **Batch modes**: *Rename in place*, *Copy with new name*, *Move to folder* (optionally
  keeping subfolders) and *Timestamps only*.
- **Timestamps**: modified, accessed and created dates from a fixed date, the current time,
  EXIF or tags.
- **Collisions**: duplicates, files already in the destination, chains `a→b→c`, swaps
  `a↔b`, case-only changes. Choose between *Report and skip* and *Suffix (2)*.
- **History with Undo/Rollback** of any batch (renames, moves, copies, dates) and crash
  recovery.
- **CLI** to automate presets and modes without the GUI, with a `FileShift-cli` executable.
- **Full Unicode/UTF-8 support**: emoji, accents, CJK, NFC normalization on macOS, long paths
  on Windows, UTF-8 logs.
- **Italian and English interface**: GUI, CLI and messages. Choose the language from
  *Options → Language*, or let it follow the system.
- **Resume the last chain**: when you reopen the app you get back the methods you were using,
  even after an unexpected shutdown, and the *Recently used chains* menu offers the ones you
  already ran.
- **Light / Dark / Automatic theme**.
- **Installed or portable version**, your choice: a setup for Windows, a `.dmg` for macOS, a
  `.deb` for Linux, or an archive you can even run from a USB stick.
- **Italian and English built in**; more languages can be added with a JSON file, no rebuild
  needed.
- **Performance** on 50,000 files: preview with 5 methods ≈ 0.5 s, 11 text methods
  ≈ 0.7 s, collision analysis ≈ 0.1 s (`tests/test_performance.py`).

<p align="center">
  <img src="assets/screenshots/en/rules-preview.png" alt="Regex with capture groups and collisions (dark theme)" width="100%">
  <br><i>Dark theme: regex with capture groups, Title Case and highlighted collisions.</i>
</p>

## How it works

```mermaid
flowchart LR
    A[Folders / files] -->|os.scandir<br>worker thread| B[FileItem<br>dataclass slots]
    B --> C[Method chain<br>core/methods]
    M[(Lazy metadata<br>+ LRU cache)] -.only if requested.-> C
    C --> D[Analysis<br>collisions + validity]
    D --> E[Virtual preview<br>QAbstractTableModel]
    D -->|Start| F[Plan: bottom-up levels,<br>direct + via temp name]
    F --> G[Rename / Copy / Move / Dates<br>worker + Cancel]
    G --> H[(Journal .jsonl<br>→ log .json)]
    H -->|Undo / crash| I[Restore]
```

1. **Scan** (`core/scanner.py`): iterative walk with `os.scandir()` in a separate thread. It
   also keeps the full list of entries of every folder, filtered ones included, to detect
   collisions.
2. **Methods** (`core/rules.py` + `core/methods/`): every method is a subclass of
   `RenameMethod` that declares its fields (`FIELDS`). The GUI panel, the CLI help and the
   JSON format are all built automatically from these fields.
3. **Analysis** (`core/renamer.py`): for every destination folder it works out which names
   will be taken at the end (those already on disk, minus the ones leaving, plus the ones
   arriving) and repeats the calculation until the result stops changing.
4. **Execution**: copies first; then renames and moves level by level, from the deepest
   folder outwards, going through a temporary `~fs…tmp` name only when needed; dates last.
   An existing file is never overwritten.
5. **Rollback** (`core/rollback.py`): every physical operation is written to the journal
   immediately. Undo replays the sequence backwards.

## The 14 renaming methods

| # | Method | JSON/CLI `type` | Main options |
|---|---|---|---|
| 1 | **New name with tags** | `newname` | tag template; apply to name/extension/both |
| 2 | **Change case** | `case` | lowercase, UPPERCASE, Title Case, Sentence case, first letter, iNVERT; extension: unchanged/lowercase/UPPERCASE |
| 3 | **Remove part** | `remove` | position + length or from…to range, also from the end |
| 4 | **Remove pattern** | `remove_pattern` | text/wildcard/regex, all/first/last occurrence, collapse spaces |
| 5 | **Replace** | `replace` | text/wildcard/regex with groups; tags in the replacement |
| 6 | **Add / insert text** | `insert` | at the beginning, at the end, at an index, before/after a text; accepts tags |
| 7 | **Move part** | `move` | part by pattern or position → start/end/index, separator, clean-up |
| 8 | **Names from list** | `list_names` | text or UTF-8 file, global or per-folder order, warnings when the list is shorter or longer than the files |
| 9 | **Replace from list** | `replace_list` | `old -> new` table (also `=>` or TAB), text/wildcard/regex |
| 10 | **File timestamp** | `timestamp` | modified/accessed/created from EXIF, fixed date, current time, tags, offset |
| 11 | **Trim / shorten** | `trim` | leading/trailing spaces, characters to remove, double spaces, maximum name or path length |
| 12 | **Renumbering** | `renumber` | start, step, zero padding, prefix/suffix/index, global or per-folder reset, renumbering of existing numbers |
| 13 | **Swap** | `swap` | swaps the two parts around a separator, or names between files in pairs (1↔2) |
| 14 | **Script** | `script` | Python or JavaScript, per-file time limit, stop after N errors |

Every method has an example in [`examples/presets/en/methods/`](examples/presets/en/methods) and its
own tests in `tests/test_methods.py`. `fileshift methods <type>` shows all the fields of a
method.

**Wildcards**: `*` = any sequence of characters, `?` = exactly one character. A `*` in the
middle of a pattern stops at the first possible match (`(*)` takes only the first
parenthesis); a trailing `*` runs to the end.

## Dynamic tags and metadata

Tags can be used in *New name*, *Insert*, *Replace with*, in the source of the *File
timestamp* method and in the preview's **Info column**. To insert one: double-click it in
the *Tags* tab or use the `</>` button. Spaces in the tag name are ignored, so
`<Inc NrDir:001>` is the same as `<IncNrDir:001>`.

| Tag | Meaning |
|---|---|
| `<Name>` `<Ext>` `<FullName>` `<Current>` `<Word:n>` `<Type>` | name, extension, full name, result of previous methods, n-th word, file or folder |
| `<Dir>` `<Dir:2>` `<RelPath>` | parent folder, two levels up, path relative to the scanned folder |
| `<Counter:001>` `<Counter:10,5>` `<DirCounter:001>` `<IncAlpha>` | counters (start, padding, step); per folder; letters |
| `<NumFiles>` `<NumItems>` `<Size:KB>` | counts and size |
| `<Date:%Y-%m-%d>` `<Created:…>` `<Accessed:…>` `<Now:…>` | dates (`strftime` format) |
| `<EXIF:DateTimeOriginal:%Y%m%d_%H%M%S>` `<EXIF:Model>` `<EXIF:Width>` | EXIF (**Pillow**) |
| `<XMP:Rating>` `<XMP:Title>` `<XMP:Subject>` `<XMP:CreateDate:%Y>` | embedded XMP or `.xmp` sidecar files (no dependencies) |
| `<GPS:Lat>` `<GPS:Lon>` `<GPS:LatLon:4>` `<GPS:Alt>` | decimal coordinates from EXIF or XMP |
| `<ID3:Artist>` `<ID3:Album>` `<ID3:Title>` `<ID3:Year>` `<ID3:Track:2>` `<ID3:Genre>` `<ID3:Duration>` | MP3/FLAC/OGG/M4A audio (**mutagen**) |
| `<Video:Duration>` `<Video:Resolution>` `<Video:Codec>` `<Video:FPS>` `<Video:Created:%Y-%m-%d>` | video (**pymediainfo** or `ffprobe` in PATH; MP4 duration also with mutagen) |

`fileshift tags` prints the full list.

**Metadata at scale.** A file is opened only if an active method uses a metadata tag, or if
the Info column shows one; in that case only the files of the visible rows are read. Each
metadata group (EXIF, XMP, GPS, audio, video) is read once per file and kept in an LRU cache
keyed by path, size and date, so preview recalculations read nothing again. If an optional
library is missing, a file is corrupted or has no metadata, the tag returns an empty string
and the program keeps working. GPS location is available as coordinates only, because
reverse geocoding would require an online service.

## Batch modes, folders and dates

| Mode | What it does | Undo |
|---|---|---|
| **Rename in place** | renames inside the same folder | restores the names |
| **Copy with new name** | copies, with file dates and metadata, to the destination (or the same folder) | deletes the copies created |
| **Move to folder** | moves and renames, even to another drive | moves the files back |
| **Timestamps only** | applies only the *File timestamp* method | restores the dates |

- **Destination** + **Keep subfolders**: recreates in the destination the structure relative
  to the added folder. Missing folders are created and, on Undo, removed if empty.
- **Items: Files only / Folders / Files and folders**: folders have no extension. Operations
  go from the deepest folder outwards, so files are renamed before the folders that contain
  them; after the run the list is updated with the new paths.
- **Dates**: the creation date can be set on Windows and, if `SetFile` (Xcode Command Line
  Tools) is installed, on macOS. On Linux the operating system does not allow it and
  FileShift shows a warning.

## Python and JavaScript scripts

The **Script** method runs your code for each item. Available variables: `name` (name
without extension), `ext`, `info` and `state` (a dictionary or object shared across the whole
batch). `info` contains `original`, `stem`, `folder`, `dir`, `path`, `relpath`, `index`,
`folder_index`, `total`, `folder_count`, `size`, `modified`, `created` and `is_dir`.

```python
# Python: return a string, (name, ext), or modify name/ext
name = re.sub(r"[_.]+", " ", name).strip()
year = tag("<EXIF:DateTimeOriginal:%Y>") or info["modified"][:4]
return f"{year} - {name}"
```

```javascript
// JavaScript: return a string or {name, ext}
return name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
```

- **Python**: native. `re`, `datetime`, `math`, `unicodedata`, `json`, `os` and
  `tag("<…>")` (to use any tag) are available. A watchdog stops code that exceeds the
  per-file time limit, infinite loops included.
- **JavaScript**: uses the `quickjs` package (`pip install quickjs`) or **Node.js** in PATH.
  Node is started **once per batch** and receives the files one at a time as JSON, with a
  time limit and automatic restart.
- An error affects only that file, which is marked *Invalid* with the message. After N errors
  (configurable) the batch stops. Scripts run with your user's permissions: only run code
  you trust.

## Command line (CLI)

```bash
python FileShift.pyw preview ./Photos --preset examples/presets/en/recipes/photos-date-taken.json
python FileShift.pyw run ./Manga --template "<DirCounter:001>" --ext webp --yes
python FileShift.pyw run ./Music --rule "replace:find=_;replace= " --rule "case:mode=title" -y
python FileShift.pyw run ./Scans --mode copy --dest ./Archive --keep-structure -t "<Name>" -y
python FileShift.pyw run ./Photos --mode timestamps --rule "timestamp:source=exif" -y
python FileShift.pyw history --lang en
python FileShift.pyw undo --last --yes
```

| Command | Description |
|---|---|
| `run PATHS…` | runs the batch; asks for confirmation without `--yes`, `--dry-run` = preview |
| `preview PATHS…` | preview only |
| `undo [ID] [--last]` | undoes a batch (the last one by default) |
| `history` | batch history (`--json` for JSON output) |
| `methods [type]` | the 14 methods and their fields |
| `tags` | all tags |
| `languages` | available languages; `--new CODE` and `--check FILE` for translators |

Options of `run`/`preview`:
- **Methods**: `--preset FILE` (repeatable), `--template`, `--rule "type:field=value;…"`
  (or JSON).
- **Mode**: `--mode rename|copy|move|timestamps`, `--dest`, `--keep-structure`,
  `--collisions skip|suffix`.
- **Selection**: `--items files|folders|both`, `--ext`, `--include`, `--exclude`,
  `--no-recursive`, `--hidden`.
- **Output**: `--json`, `--limit`, `--all`, `--quiet`, `--no-color`, `--lang it|en|…`.

Exit codes: `0` ok, `1` errors, `2` wrong usage, `3` cancelled.

Ways to start the CLI:
- from source: `python FileShift.pyw <command>` (or `python -m fileshift` with `src` in
  `PYTHONPATH`);
- after `pip install .`: the `fileshift` and `fileshift-gui` commands;
- with the compiled builds: the **`FileShift-cli`** console executable, which has no Qt and is
  therefore lighter.

More examples in [`examples/README.en.md`](examples/README.en.md).

<p align="center">
  <img src="assets/screenshots/en/script-copy.png" alt="Script method in Copy mode" width="100%">
  <br><i>Script method (Python) in Copy mode with destination and kept subfolders.</i>
</p>

## Safe execution, logs and Undo

- **Statuses**: `OK`, `Unchanged`, `Collision`, `Invalid` (forbidden characters, names
  reserved by Windows, more than 255 characters, script error or list too short),
  `Permission error`. After the run you also see `Done` and `Failed`.
- **Only** items with OK status are processed. *Start* stays disabled while a method is
  misconfigured (for example an invalid regex or a missing destination).
- **Cancel** during execution: the operations already done stay in the log and can be undone.
  If you cancel during the temporary phase, the files go back to their original names.
- **Undo** (Ctrl+Z) and **History**: undo any batch that has not been undone yet. Undoing a
  copy deletes the copies created, after a confirmation.

| System | Log folder |
|---|---|
| Windows | `%APPDATA%\FileShift\logs` |
| macOS | `~/Library/Application Support/FileShift/logs` |
| Linux | `~/.local/share/fileshift/logs` (or `$XDG_DATA_HOME`) |
| Portable | `data/logs` next to the executable |

Example of a log (UTF-8):

```json
{
  "format": "fileshift-log", "version": 1, "id": "20261205_101502_123456_ab12",
  "kind": "rename", "mode": "move", "status": "completed", "undone": false, "count": 2,
  "ops": [
    {"t": "mkdir", "path": "D:\\Archive\\2024"},
    {"t": "mv", "src": "D:\\Photos\\IMG_1.jpg", "dst": "D:\\Archive\\2024\\Città 001.jpg", "dir": false},
    {"t": "ts", "path": "D:\\Archive\\2024\\Città 001.jpg", "old": [1720777000.0, 1720777000.0, 1720777000.0], "new": [1720700000.0, null, null]}
  ]
}
```

## Download: installed or portable

Download from the [**Releases**](https://github.com/LainX84/FileShift/releases/latest) page.
Every release contains two **separate** versions for each system: pick the one you prefer
(or both: they do not interfere with each other).

| | Installed | Portable |
|---|---|---|
| Windows | `FileShift-1.0.0-windows-x64-setup.exe` | `FileShift-1.0.0-windows-x64-portable.zip` |
| macOS | `FileShift-1.0.0-macos-arm64.dmg` | `FileShift-1.0.0-macos-arm64-portable.zip` |
| Linux | `fileshift_1.0.0_amd64.deb` | `FileShift-1.0.0-linux-x64-portable.tar.gz` |
| Settings, logs, languages | the user's data folder (see below) | `data/` and `lang/` next to the executable |
| Start menu / Applications | yes | no (on Linux: `build/linux/install-desktop-entry.sh`) |
| Command line | `FileShift-cli` (Windows: "add to PATH" option), `fileshift` on Linux | `FileShift-cli` in the folder |
| Updating | install over the previous version | replace the folder, keeping `data/` |

- **Windows**: the setup asks whether to install *for the current user only* (no
  administrator rights) or *for all users*. Optional: desktop icon, *Rename with FileShift* in
  the folder context menu, `FileShift-cli` on the PATH. Uninstall from *Settings → Apps*;
  settings and logs stay in `%APPDATA%\FileShift`.
- **macOS**: open the `.dmg` and drag FileShift to *Applications*. The app is not signed: on
  first launch right-click → *Open* (or `xattr -dr com.apple.quarantine
  /Applications/FileShift.app`).
- **Linux**: `sudo apt install ./fileshift_1.0.0_amd64.deb` installs to `/opt/fileshift` and adds
  the menu entry and the `fileshift-gui` (graphical) and `fileshift` (command line) commands.
- **Portable**: extract the archive anywhere. The `portable.txt` file next to the executable
  keeps everything in that folder: delete it and FileShift uses the standard user folders like
  the installed version.

## Quick start

To run FileShift from the sources (development, or systems without a ready-made build).

Requirements: **Python 3.10+**.

```bash
git clone https://github.com/LainX84/FileShift.git
cd FileShift
python -m venv .venv
# Windows:  .venv\Scripts\activate      Linux/macOS:  source .venv/bin/activate
pip install -r requirements.txt
python FileShift.pyw
```

On Windows you can also double-click `FileShift.pyw`, which opens without a console. You can
drag files and folders onto the window. On Linux some system libraries may be needed:
`sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1`.

Optional dependencies: `pymediainfo` or `ffprobe` for video, `quickjs` or Node.js for
JavaScript scripts.

| Keys | Action |
|---|---|
| Ctrl+O / Ctrl+Shift+O | add folder / files |
| Del | remove from the list |
| Ctrl+F | search the preview |
| F5 | recalculate the preview |
| Ctrl+Enter | start the batch |
| Ctrl+Z | undo the last batch |

**Theme**: *Theme* menu → *Automatic (system)*, *Light* or *Dark*. In automatic mode it
follows the Windows, macOS or GNOME/KDE theme in real time.

**Language**: *Options* → *Language*; see [Languages and translations](#languages-and-translations).

**Last method chain**: the chain is saved automatically on every change, together with the
selected method, and restored when you reopen the app, even after an unexpected shutdown. You
can turn this off with *Options → Reopen with the last method chain*. Every chain you run ends
up in *Options → Recently used chains* (up to 10), where one click loads it again.

## Languages and translations

*Options* → *Language*: *Automatic (system)*, *Italiano*, *English* and any added
languages. In automatic mode FileShift uses the system language when it is available,
otherwise English. After a change FileShift restarts to apply it. In the CLI use
`--lang <code>` or the `FILESHIFT_LANG` environment variable.

**Adding a language** needs no code changes and no rebuild: just a
`FileShift-i18n-<code>.json` file (e.g. `FileShift-i18n-fr.json`) in the `lang/` folder.

1. Create the template with the English texts: *Options → Language → New translation…* or
   `FileShift-cli languages --new fr`. Or copy
   [`FileShift-i18n-en.json`](src/fileshift/lang/FileShift-i18n-en.json), which serves as the
   example.
2. Translate the values of `strings` (the keys are the original texts: do not change them)
   and fill in `name`, `authors` and `thousands_separator`.
3. Restart FileShift and choose the language. Missing texts are shown in English and the menu
   shows how much is translated; `FileShift-cli languages --check FILE` lists what is missing.

| Version | Translations folder |
|---|---|
| Portable | `lang/` next to the executable |
| Installed – Windows | `%APPDATA%\FileShift\lang` |
| Installed – macOS | `~/Library/Application Support/FileShift/lang` |
| Installed – Linux | `~/.local/share/fileshift/lang` |

Full instructions (English and Italian) in [`lang/README.md`](lang/README.md). A translation
added to `src/fileshift/lang/` with a pull request becomes part of the program.

## Building for Windows, Linux and macOS

Build on the target system, or use GitHub Actions. Every build produces the **FileShift** GUI
app and the **FileShift-cli** console runner, and can create the two distributions described
in [Download](#download-installed-or-portable).

| System | Command | Result in `dist/` |
|---|---|---|
| Windows | `build\build_windows.bat --installer --portable --onefile` | `…-setup.exe`, `…-portable.zip` |
| Linux | `./build/build_linux.sh --installer --portable --onefile` | `fileshift_…_amd64.deb`, `…-portable.tar.gz` |
| macOS | `./build/build_macos.sh --installer --portable` | `….dmg`, `…-portable.zip` |

```bash
python build/build.py                               # just the dist/FileShift folder
python build/build.py --portable --onefile          # portable with a single executable
python build/build.py --installer                   # installer only
python build/build.py --tool nuitka --portable      # Nuitka (compiled to C)
python build/build.py --no-cli                      # without FileShift-cli
```

- The **installer** always uses the folder build, which starts faster; `--onefile` only
  applies to the portable version.
- **Windows**: the installer needs [Inno Setup](https://jrsoftware.org/isinfo.php) 6.3 or
  later (`winget install JRSoftware.InnoSetup`); the script is `build/windows/FileShift.iss`.
- **Linux**: the `.deb` is built with `dpkg-deb` (available on Debian, Ubuntu and derivatives).
- **Portable**: `portable.txt`, the sample English catalog and the translation instructions
  are added to the archive automatically.

**GitHub Actions** (`.github/workflows/build.yml`): runs the tests on Windows, Linux and
macOS, builds all three systems and publishes a Release for every `v*` tag. All actions run
on **Node 24**: checkout v6, setup-python v6, upload-artifact v7, download-artifact v8,
action-gh-release v3; `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24` is also set.

## Icons and screenshots

```bash
pip install Pillow
python assets/generate_icons.py          # icon.png 1024px, icon.ico, icon.icns, icon.svg
python assets/generate_screenshots.py    # IT screenshots (assets/screenshots/) and EN (…/en/)
```

Screenshots are generated from the real window, opened in *offscreen* mode when there is no
display. The sample files are real JPEGs with EXIF, created in a temporary folder; your
settings and logs are not touched.

## Tests

```bash
pip install -r requirements-dev.txt
pytest                    # everything: methods, tags/metadata, collisions, CLI, GUI, i18n, performance
pytest -m "not perf"      # skips the 50,000-item tests
pytest -m perf -s         # performance only, with timings printed
ruff check .
```

## Project structure

```
fileshift/
├── FileShift.pyw                # SINGLE entry point: GUI, or CLI when given a command
├── src/fileshift/
│   ├── core/                     # no Qt dependency
│   │   ├── models.py             # FileItem, Operation, Status (slots dataclasses)
│   │   ├── scanner.py            # os.scandir, filters, files/folders
│   │   ├── rules.py              # RenameMethod (base), FieldSpec, RuleChain
│   │   ├── methods/              # the 14 methods, one module each
│   │   ├── matching.py           # text / wildcard / regex
│   │   ├── tags.py               # tag engine
│   │   ├── metadata.py           # lazy EXIF/XMP/GPS/ID3/Video + LRU cache
│   │   ├── scripting.py          # Python (watchdog) and JavaScript (quickjs/Node)
│   │   ├── renamer.py            # validation, collisions, plan, execution
│   │   ├── fsutil.py             # long paths, copy/move, timestamps
│   │   ├── rollback.py           # journal, log, undo, crash recovery
│   │   ├── paths.py              # data folders: installed or portable
│   │   └── i18n.py               # _(), languages, JSON translation files
│   ├── lang/                     # FileShift-i18n-en.json (English, template for other languages)
│   ├── cli.py  __main__.py       # command line
│   └── main_window.py  widgets.py  preview_model.py  theme.py  workers.py  app.py
├── lang/README.md                # how to translate FileShift
├── build/                        # build.py, per-system scripts, windows/FileShift.iss, linux/
├── assets/  examples/  tests/  tools/i18n_extract.py  .github/workflows/build.yml
├── pyproject.toml  requirements.txt  requirements-dev.txt
└── CHANGELOG.md  CHANGELOG.en.md  README.md  README.en.md  LICENSE  .gitignore
```

## Why PySide6

- **Virtual Model/View**: `QTableView` and `QAbstractTableModel` request data only for the
  visible rows, so the Info column also reads metadata only for those. Drawing 50 or 500,000
  rows costs the same. Fixed row heights avoid measuring rows one by one, and filtering and
  sorting work on a plain array of indexes.
- **Real threads**: `QThread` and *queued* signals keep scanning, preview and execution off
  the GUI thread, with cancellation at any time.
- **Cross-platform and native**: HiDPI, drag & drop, system dialogs and system theme
  detection (`QStyleHints.colorScheme`).
- **LGPL license**, compatible with an MIT app. PySide6 packages well with PyInstaller and
  Nuitka.
- Alternatives considered: Tkinter (its `Treeview` is not virtual), wxPython (less consistent
  dark theme and HiDPI), Electron or pywebview (much heavier).

## Contributing

Pull requests are welcome. Before sending one, run `ruff check .` and `pytest`.

**Interface texts**: source texts are in Italian and go through `_()` (or `N_()` for labels
evaluated at import time). `python tools/i18n_extract.py` lists the texts missing from the
English catalog `src/fileshift/lang/FileShift-i18n-en.json` (`--prune` removes unused ones),
and `tests/test_i18n.py` checks that it is complete and that the `{...}` placeholders match.
To translate into another language see [`lang/README.md`](lang/README.md).

To add a method: create a module in `core/methods/` with a `RenameMethod` subclass decorated
with `@register`, declare its `FIELDS` and implement `apply()`. The GUI, CLI and JSON support
it with no other changes.

## License

Released under the [MIT](LICENSE) license. © 2026 [LainX84](https://github.com/LainX84).
