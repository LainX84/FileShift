#!/usr/bin/env python3
"""Note della release GitHub dal CHANGELOG (usato dal workflow sui tag v*).

Uso: python tools/release_notes.py v1.0.0 > notes.md
Esce con errore se il tag non coincide con ``__version__`` o manca la voce nel CHANGELOG.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/LainX84/FileShift"


def section(path: Path, version: str) -> str:
    text = path.read_text(encoding="utf-8")
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)",
                  text, re.S | re.M)
    if not m:
        sys.exit(f"{path.name}: nessuna voce per la versione {version}")
    return m.group(1).strip()


def main() -> None:
    tag = sys.argv[1] if len(sys.argv) > 1 else ""
    version = tag.removeprefix("v")
    init = (ROOT / "src" / "fileshift" / "__init__.py").read_text(encoding="utf-8")
    current = re.search(r'__version__\s*=\s*"([^"]+)"', init).group(1)
    if version != current:
        sys.exit(f"Il tag {tag!r} non coincide con __version__ = {current!r}")
    v = version

    def link(name: str) -> str:
        return f"[{name}]({REPO}/releases/download/{tag}/{name})"

    base = f"FileShift-{v}"
    rows = [
        ("**Windows** x64", f"{base}-windows-x64-setup.exe", f"{base}-windows-x64-portable.zip"),
        ("**macOS** Apple Silicon", f"{base}-macos-arm64.dmg", f"{base}-macos-arm64-portable.zip"),
        ("**Linux** x64", f"fileshift_{v}_amd64.deb", f"{base}-linux-x64-portable.tar.gz"),
    ]
    table = "\n".join(f"| {os_name} | {link(inst)} | {link(port)} |" for os_name, inst, port in rows)
    print(f"""## Download

| | Installed / Installata | Portable |
|---|---|---|
{table}

macOS: the app is not signed — on first launch right-click → *Open*.
L'app per macOS non è firmata: al primo avvio clic destro → *Apri*.

## 🇬🇧 What's new

{section(ROOT / "CHANGELOG.en.md", v)}

<details>
<summary>🇮🇹 Novità</summary>

{section(ROOT / "CHANGELOG.md", v)}

</details>
""")


if __name__ == "__main__":
    main()
