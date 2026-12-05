#!/usr/bin/env python3
"""Compila FileShift per il sistema operativo corrente.

Produce due distribuzioni **separate**, a scelta dell'utente finale:

* ``--installer``: versione da installare. Impostazioni e log nella cartella
  dati dell'utente.
    - Windows: ``FileShift-<ver>-windows-x64-setup.exe`` (Inno Setup)
    - macOS:   ``FileShift-<ver>-macos-arm64.dmg`` (trascina in Applicazioni)
    - Linux:   ``fileshift_<ver>_amd64.deb`` (Debian/Ubuntu e derivate)
* ``--portable``: archivio da estrarre ovunque (anche su chiavetta USB), con
  ``portable.txt``: impostazioni, log e traduzioni restano nella stessa cartella.
    - ``FileShift-<ver>-<os>-<arch>-portable.zip`` (``.tar.gz`` su Linux)

In entrambe c'è anche ``FileShift-cli`` (riga di comando, senza Qt).

Esempi:
    python build/build.py --installer --portable --onefile   # come la CI
    python build/build.py --portable --onefile               # solo portable, un eseguibile
    python build/build.py                                    # solo la cartella in dist/
    python build/build.py --tool nuitka --portable           # Nuitka (codice compilato in C)

Windows: per ``--installer`` serve Inno Setup 6.3+ (``winget install JRSoftware.InnoSetup``).
Output in ./dist/ . I file temporanei vanno in ./.build-cache/ (ignorata da git).
La cross-compilazione non è supportata: compila su ogni sistema (o usa GitHub Actions).
"""
from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "FileShift.pyw"
CLI_ENTRY = ROOT / "src" / "fileshift" / "__main__.py"
CLI_APP = "FileShift-cli"
ASSETS = ROOT / "assets"
LANG_DIR = ROOT / "src" / "fileshift" / "lang"
LANG_README = ROOT / "lang" / "README.md"
DIST = ROOT / "dist"
CACHE = ROOT / ".build-cache"
APP = "FileShift"
PORTABLE_MARKER = "portable.txt"

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = not IS_WIN and not IS_MAC
OS_NAME = "windows" if IS_WIN else "macos" if IS_MAC else "linux"


def version() -> str:
    text = (ROOT / "src" / "fileshift" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def arch() -> str:
    m = platform.machine().lower()
    return {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(m, m)


def run(cmd: list[str], env: dict | None = None) -> None:
    print("\n$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, env=env)


def ensure_icons() -> None:
    needed = [ASSETS / "icon.png", ASSETS / "icon.ico", ASSETS / "icon.icns"]
    if not all(p.exists() for p in needed):
        print("Icone mancanti: le genero…")
        run([sys.executable, str(ASSETS / "generate_icons.py")])


def icon_for_platform() -> Path:
    return ASSETS / ("icon.ico" if IS_WIN else "icon.icns" if IS_MAC else "icon.png")


# ------------------------------------------------------------------ PyInstaller
def lang_data_args() -> list[str]:
    """Catalogo inglese incluso nell'eseguibile (fileshift/lang/*.json)."""
    return [arg for path in sorted(LANG_DIR.glob("*.json"))
            for arg in ("--add-data", f"{path}{os.pathsep}fileshift/lang")]


def build_pyinstaller(onefile: bool, dist: Path) -> Path:
    work = CACHE / ("pyinstaller-onefile" if onefile else "pyinstaller")
    cmd = [
        sys.executable, "-m", "PyInstaller", str(ENTRY),
        "--name", APP, "--windowed", "--noconfirm", "--clean",
        "--paths", str(ROOT / "src"),
        "--distpath", str(dist), "--workpath", str(work / "work"), "--specpath", str(work),
        "--icon", str(icon_for_platform()),
        "--add-data", f"{ASSETS / 'icon.png'}{os.pathsep}assets",
        *lang_data_args(),
        "--exclude-module", "tkinter",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQml",
    ]
    if onefile and not IS_MAC:          # su macOS si distribuisce l'.app
        cmd.append("--onefile")
    if IS_MAC:
        cmd += ["--osx-bundle-identifier", "io.github.fileshift"]
    run(cmd)
    if IS_MAC:
        return dist / f"{APP}.app"
    if onefile:
        return dist / (f"{APP}.exe" if IS_WIN else APP)
    return dist / APP


def build_pyinstaller_cli() -> Path:
    """Eseguibile console a file singolo per la CLI (stessi sorgenti della GUI)."""
    work = CACHE / "pyinstaller-cli"
    cmd = [
        sys.executable, "-m", "PyInstaller", str(CLI_ENTRY),
        "--name", CLI_APP, "--console", "--onefile", "--noconfirm", "--clean",
        "--paths", str(ROOT / "src"),
        "--distpath", str(DIST), "--workpath", str(work / "work"), "--specpath", str(work),
        *lang_data_args(),
        "--exclude-module", "tkinter",
        # la CLI non usa Qt: eseguibile molto più leggero
        "--exclude-module", "PySide6", "--exclude-module", "shiboken6",
        "--exclude-module", "fileshift.app", "--exclude-module", "fileshift.main_window",
    ]
    if IS_WIN:
        cmd += ["--icon", str(ASSETS / "icon.ico")]
    run(cmd)
    return DIST / (f"{CLI_APP}.exe" if IS_WIN else CLI_APP)


# ----------------------------------------------------------------------- Nuitka
def build_nuitka(onefile: bool, dist: Path) -> Path:
    out = CACHE / ("nuitka-onefile" if onefile else "nuitka")
    v = version()
    cmd = [
        sys.executable, "-m", "nuitka", str(ENTRY),
        "--standalone", "--enable-plugin=pyside6", "--assume-yes-for-downloads",
        f"--output-dir={out}", f"--output-filename={APP}",
        "--include-package=fileshift", "--include-package-data=fileshift",
        f"--include-data-files={ASSETS / 'icon.png'}=assets/icon.png",
        "--nofollow-import-to=tkinter",
        f"--company-name={APP}", f"--product-name={APP}",
        f"--file-version={v}", f"--product-version={v}",
    ]
    if onefile and not IS_MAC:
        cmd.append("--onefile")
    if IS_WIN:
        cmd += ["--windows-console-mode=disable", f"--windows-icon-from-ico={ASSETS / 'icon.ico'}"]
    elif IS_MAC:
        cmd += ["--macos-create-app-bundle", f"--macos-app-icon={ASSETS / 'icon.icns'}",
                f"--macos-app-name={APP}"]
    else:
        cmd += [f"--linux-icon={ASSETS / 'icon.png'}"]
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    run(cmd, env=env)
    dist.mkdir(parents=True, exist_ok=True)
    stem = ENTRY.stem
    if IS_MAC:
        src, dst = out / f"{stem}.app", dist / f"{APP}.app"
    elif onefile:
        name = f"{APP}.exe" if IS_WIN else (f"{APP}.bin" if (out / f"{APP}.bin").exists() else APP)
        src, dst = out / name, dist / (f"{APP}.exe" if IS_WIN else APP)
    else:
        src, dst = out / f"{stem}.dist", dist / APP
    remove(dst)
    shutil.move(str(src), str(dst))
    return dst


def build_nuitka_cli() -> Path:
    out = CACHE / "nuitka-cli"
    cmd = [
        sys.executable, "-m", "nuitka", str(CLI_ENTRY), "--onefile", "--assume-yes-for-downloads",
        f"--output-dir={out}", f"--output-filename={CLI_APP}",
        "--include-package=fileshift.core", "--include-module=fileshift.cli",
        "--include-package-data=fileshift",
        "--nofollow-import-to=tkinter", "--nofollow-import-to=PySide6",
        "--nofollow-import-to=fileshift.app", "--nofollow-import-to=fileshift.main_window",
    ]
    if IS_WIN:
        cmd += ["--windows-console-mode=force", f"--windows-icon-from-ico={ASSETS / 'icon.ico'}"]
    run(cmd, env=dict(os.environ, PYTHONPATH=str(ROOT / "src")))
    name = f"{CLI_APP}.exe" if IS_WIN else (f"{CLI_APP}.bin" if (out / f"{CLI_APP}.bin").exists()
                                            else CLI_APP)
    dst = DIST / (f"{CLI_APP}.exe" if IS_WIN else CLI_APP)
    dst.unlink(missing_ok=True)
    shutil.move(str(out / name), str(dst))
    return dst


# ---------------------------------------------------------------------- utilità
def remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def copy_into(src: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / src.name
    remove(dst)
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)
    return dst


def add_lang_examples(folder: Path) -> None:
    """lang/ con il catalogo inglese come esempio e le istruzioni per tradurre."""
    lang = folder / "lang"
    lang.mkdir(parents=True, exist_ok=True)
    for path in LANG_DIR.glob("*.json"):
        shutil.copy2(path, lang / path.name)
    if LANG_README.exists():
        shutil.copy2(LANG_README, lang / "README.md")


def artifact_base() -> str:
    return f"{APP}-{version()}-{OS_NAME}-{arch()}"


# --------------------------------------------------------------------- portable
PORTABLE_TEXT = (
    "FileShift portable\n\n"
    "IT: questo file attiva la modalità portable. Impostazioni, log di rollback e\n"
    "    traduzioni restano in questa cartella (data/ e lang/): nulla viene scritto\n"
    "    altrove. Eliminalo per usare le cartelle standard dell'utente.\n\n"
    "EN: this file enables portable mode. Settings, rollback logs and translations\n"
    "    stay in this folder (data/ and lang/): nothing is written elsewhere.\n"
    "    Delete it to use the standard user folders.\n"
)


def make_portable(gui: Path, cli: Path | None) -> Path:
    """Archivio con una cartella FileShift/ pronta all'uso: app, CLI, portable.txt, lang/."""
    stage = CACHE / "portable" / APP
    remove(stage)
    stage.mkdir(parents=True)
    if gui.is_dir() and gui.suffix != ".app":       # PyInstaller/Nuitka "cartella"
        for item in gui.iterdir():
            copy_into(item, stage)
    else:                                           # onefile o FileShift.app
        copy_into(gui, stage)
    if cli:
        copy_into(cli, stage)
    (stage / PORTABLE_MARKER).write_text(PORTABLE_TEXT, encoding="utf-8")
    add_lang_examples(stage)
    base = DIST / f"{artifact_base()}-portable"
    if IS_LINUX:
        archive = base.parent / f"{base.name}.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            tf.add(stage, arcname=APP)
        return archive
    archive = base.parent / f"{base.name}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(stage.rglob("*")):
            arc = str(Path(APP) / path.relative_to(stage))
            if path.is_symlink():                   # framework Qt dentro l'.app
                info = zipfile.ZipInfo(arc)
                info.external_attr = 0o120755 << 16
                zf.writestr(info, os.readlink(path))
            elif path.is_file():
                info = zipfile.ZipInfo.from_file(path, arc)
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(path, "rb") as fh:
                    zf.writestr(info, fh.read())
    return archive


# -------------------------------------------------------------------- installer
def find_iscc() -> str:
    candidates = [shutil.which("iscc"), shutil.which("ISCC")]
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            candidates += [str(Path(base) / "Inno Setup 6" / "ISCC.exe"),
                           str(Path(base) / "Programs" / "Inno Setup 6" / "ISCC.exe")]
    for c in candidates:
        if c and Path(c).exists():
            return c
    sys.exit("Inno Setup 6 non trovato: winget install JRSoftware.InnoSetup "
             "(oppure https://jrsoftware.org/isdl.php)")


def make_windows_installer(gui_dir: Path, cli: Path | None) -> Path:
    stage = CACHE / "installer" / APP
    remove(stage)
    shutil.copytree(gui_dir, stage)
    if cli:
        copy_into(cli, stage)
    add_lang_examples(stage)
    out_base = f"{artifact_base()}-setup"
    run([find_iscc(), "/Qp",
         f"/DAppVersion={version()}", f"/DSourceDir={stage}", f"/DRepoRoot={ROOT}",
         f"/DOutputDir={DIST}", f"/DOutputBase={out_base}",
         str(ROOT / "build" / "windows" / "FileShift.iss")])
    return DIST / f"{out_base}.exe"


def make_dmg(app_bundle: Path, cli: Path | None) -> Path:
    """Immagine disco con FileShift.app e il collegamento ad Applicazioni."""
    stage = CACHE / "dmg"
    remove(stage)
    stage.mkdir(parents=True)
    copy_into(app_bundle, stage)
    (stage / "Applications").symlink_to("/Applications")
    if cli:
        copy_into(cli, stage)
    dmg = DIST / f"{artifact_base()}.dmg"
    dmg.unlink(missing_ok=True)
    run(["hdiutil", "create", "-volname", f"{APP} {version()}", "-srcfolder", str(stage),
         "-ov", "-format", "UDZO", str(dmg)])
    return dmg


def deb_arch() -> str:
    return {"x64": "amd64", "arm64": "arm64"}.get(arch(), arch())


def make_deb(gui_dir: Path, cli: Path | None) -> Path:
    """Pacchetto .deb: /opt/fileshift, comandi fileshift-gui e fileshift, voce di menu."""
    pkg = APP.lower()
    root = CACHE / "deb" / pkg
    remove(root.parent)
    opt = root / "opt" / pkg
    shutil.copytree(gui_dir, opt, symlinks=True)
    if cli:
        copy_into(cli, opt)
    add_lang_examples(opt)
    bin_dir = root / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / f"{pkg}-gui").symlink_to(f"/opt/{pkg}/{APP}")
    if cli:
        (bin_dir / pkg).symlink_to(f"/opt/{pkg}/{CLI_APP}")
    apps = root / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    desktop = (ROOT / "build" / "linux" / f"{pkg}.desktop").read_text(encoding="utf-8")
    desktop = re.sub(r"(?m)^Exec=.*$", f"Exec={pkg}-gui %F", desktop)
    (apps / f"{pkg}.desktop").write_text(desktop, encoding="utf-8")
    try:                                            # icone hicolor (Pillow è in requirements-dev)
        from PIL import Image
        img = Image.open(ASSETS / "icon.png")
        for size in (48, 128, 256, 512):
            d = root / "usr" / "share" / "icons" / "hicolor" / f"{size}x{size}" / "apps"
            d.mkdir(parents=True)
            img.resize((size, size), Image.LANCZOS).save(d / f"{pkg}.png")
    except ImportError:
        d = root / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps"
        d.mkdir(parents=True)
        shutil.copy2(ASSETS / "icon.png", d / f"{pkg}.png")
    doc = root / "usr" / "share" / "doc" / pkg
    doc.mkdir(parents=True)
    shutil.copy2(ROOT / "LICENSE", doc / "copyright")
    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    control = root / "DEBIAN"
    control.mkdir()
    (control / "control").write_text(
        f"Package: {pkg}\n"
        f"Version: {version()}\n"
        "Section: utils\n"
        "Priority: optional\n"
        f"Architecture: {deb_arch()}\n"
        "Maintainer: LainX84 <LainX84@users.noreply.github.com>\n"
        f"Installed-Size: {size_kb // 1024 + 1}\n"
        "Depends: libegl1, libgl1, libxkbcommon-x11-0, libxcb-cursor0, libfontconfig1, libdbus-1-3\n"
        "Homepage: https://github.com/LainX84/FileShift\n"
        "Description: Batch file and folder renamer (50,000+ files)\n"
        " FileShift renames, copies or moves large numbers of files and folders with\n"
        " a live preview, 14 renaming methods, metadata tags (EXIF, ID3, video) and\n"
        " full undo. Includes the fileshift command line tool.\n", encoding="utf-8")
    for path in [root, *root.rglob("*")]:            # permessi standard per dpkg
        if path.is_symlink():
            continue
        if path.is_dir() or os.access(path, os.X_OK) and path.is_file():
            path.chmod(0o755)
        else:
            path.chmod(0o644)
    deb = DIST / f"{pkg}_{version()}_{deb_arch()}.deb"
    deb.unlink(missing_ok=True)
    run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(root), str(deb)])
    return deb


def make_installer(gui: Path, cli: Path | None) -> Path:
    if IS_WIN:
        return make_windows_installer(gui, cli)
    if IS_MAC:
        return make_dmg(gui, cli)
    return make_deb(gui, cli)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tool", choices=("pyinstaller", "nuitka"), default="pyinstaller")
    ap.add_argument("--onefile", action="store_true",
                    help="portable con un singolo eseguibile (Win/Linux); l'installer usa sempre "
                         "la cartella, che si avvia più in fretta")
    ap.add_argument("--portable", action="store_true", help="crea l'archivio portable")
    ap.add_argument("--installer", action="store_true",
                    help="crea l'installer (setup.exe / .dmg / .deb)")
    ap.add_argument("--clean", action="store_true", help="svuota dist/ e .build-cache/ prima")
    ap.add_argument("--no-cli", action="store_true", help="non compilare FileShift-cli")
    args = ap.parse_args()

    if args.clean:
        shutil.rmtree(DIST, ignore_errors=True)
        shutil.rmtree(CACHE, ignore_errors=True)
    CACHE.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    ensure_icons()
    build = build_nuitka if args.tool == "nuitka" else build_pyinstaller
    print(f"== {APP} {version()} — {args.tool} — {OS_NAME}/{arch()}")

    cli = None
    if not args.no_cli:
        cli = build_nuitka_cli() if args.tool == "nuitka" else build_pyinstaller_cli()
        print(f"✔ CLI: {cli}")

    onefile_portable = args.onefile and not IS_MAC
    folder_build = None
    if args.installer or not args.portable or not onefile_portable:
        # cartella (o .app): per l'installer, per il portable non-onefile e per la build semplice
        folder_build = build(False, DIST)
        print(f"✔ Build: {folder_build}")
    if args.portable:
        gui = build(True, CACHE / "onefile-dist") if onefile_portable else folder_build
        print(f"✔ Portable: {make_portable(gui, cli)}")
    if args.installer:
        print(f"✔ Installer: {make_installer(folder_build, cli)}")


if __name__ == "__main__":
    main()
