#!/usr/bin/env python3
"""Genera l'icona di FileShift in modo programmatico.

Produce:
  assets/icon.png   1024x1024 (sorgente ad alta risoluzione)
  assets/icon.ico   Windows (16…256 px)
  assets/icon.icns  macOS (16…1024 px)
  assets/icon.svg   versione vettoriale equivalente

Uso:  python assets/generate_icons.py
Richiede: pip install Pillow
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
SIZE = 1024
SS = 4                     # supersampling per bordi morbidi
TOP = (59, 130, 246)       # blu
BOTTOM = (124, 58, 237)    # viola


def _gradient(w: int, h: int) -> Image.Image:
    grad = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        grad.putpixel((0, y), tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3)))
    return grad.resize((w, h))


def draw_icon(size: int = SIZE) -> Image.Image:
    S = size * SS
    u = S / 1024  # unità di disegno: coordinate pensate su 1024

    def box(x0, y0, x1, y1):
        return [x0 * u, y0 * u, x1 * u, y1 * u]

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # sfondo: quadrato arrotondato con gradiente
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box(48, 48, 976, 976), radius=210 * u, fill=255)
    img.paste(_gradient(S, S), (0, 0), mask)

    # ombra morbida dei documenti
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(box(232, 222, 612, 742), radius=48 * u, fill=(20, 10, 60, 110))
    sd.rounded_rectangle(box(422, 312, 802, 832), radius=48 * u, fill=(20, 10, 60, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22 * u))
    img.alpha_composite(shadow)

    # documento "originale" (dietro, semitrasparente): layer separato per
    # comporre correttamente la trasparenza
    back = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(back)
    bd.rounded_rectangle(box(222, 200, 602, 720), radius=48 * u, fill=(255, 255, 255, 110))
    img.alpha_composite(back)
    lines = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lines)
    for i, w in enumerate((250, 210, 150)):
        y = 270 + i * 70
        ld.rounded_rectangle(box(262, y, 262 + w, y + 28), radius=14 * u,
                             fill=(255, 255, 255, 150))
    img.alpha_composite(lines)

    d = ImageDraw.Draw(img)

    # documento "rinominato" (davanti)
    d.rounded_rectangle(box(412, 290, 792, 810), radius=48 * u, fill=(255, 255, 255, 255))
    # etichetta del nome evidenziata
    d.rounded_rectangle(box(462, 360, 742, 430), radius=22 * u, fill=(*TOP, 255))
    for i, w in enumerate((240, 190, 260)):
        y = 480 + i * 70
        d.rounded_rectangle(box(472, y, 472 + w, y + 28), radius=14 * u, fill=(203, 213, 225, 255))

    # badge con freccia "flow"
    d.ellipse(box(600, 600, 900, 900), fill=(255, 255, 255, 255))
    d.ellipse(box(625, 625, 875, 875), fill=(*BOTTOM, 255))
    # freccia →
    d.rounded_rectangle(box(680, 733, 800, 767), radius=17 * u, fill=(255, 255, 255, 255))
    d.polygon([(770 * u, 690 * u), (840 * u, 750 * u), (770 * u, 810 * u)],
              fill=(255, 255, 255, 255))

    return img.resize((size, size), Image.LANCZOS)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#7c3aed"/></linearGradient></defs>
  <rect x="48" y="48" width="928" height="928" rx="210" fill="url(#g)"/>
  <rect x="222" y="200" width="380" height="520" rx="48" fill="#fff" fill-opacity=".43"/>
  <rect x="262" y="270" width="250" height="28" rx="14" fill="#fff" fill-opacity=".6"/>
  <rect x="262" y="340" width="210" height="28" rx="14" fill="#fff" fill-opacity=".6"/>
  <rect x="262" y="410" width="150" height="28" rx="14" fill="#fff" fill-opacity=".6"/>
  <rect x="412" y="290" width="380" height="520" rx="48" fill="#fff"/>
  <rect x="462" y="360" width="280" height="70" rx="22" fill="#3b82f6"/>
  <rect x="472" y="480" width="240" height="28" rx="14" fill="#cbd5e1"/>
  <rect x="472" y="550" width="190" height="28" rx="14" fill="#cbd5e1"/>
  <rect x="472" y="620" width="260" height="28" rx="14" fill="#cbd5e1"/>
  <circle cx="750" cy="750" r="150" fill="#fff"/><circle cx="750" cy="750" r="125" fill="#7c3aed"/>
  <rect x="680" y="733" width="120" height="34" rx="17" fill="#fff"/>
  <polygon points="770,690 840,750 770,810" fill="#fff"/>
</svg>
"""


def make_icns(src: Image.Image, out: Path) -> None:
    """Usa ``iconutil`` su macOS se disponibile, altrimenti il writer di Pillow."""
    if sys.platform == "darwin" and shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "icon.iconset"
            iconset.mkdir()
            for s in (16, 32, 128, 256, 512):
                src.resize((s, s), Image.LANCZOS).save(iconset / f"icon_{s}x{s}.png")
                src.resize((s * 2, s * 2), Image.LANCZOS).save(iconset / f"icon_{s}x{s}@2x.png")
            subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
            return
    src.save(out, format="ICNS")


def main() -> None:
    icon = draw_icon(SIZE)
    png = HERE / "icon.png"
    icon.save(png, optimize=True)
    icon.save(HERE / "icon.ico", format="ICO",
              sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48),
                     (64, 64), (128, 128), (256, 256)])
    make_icns(icon, HERE / "icon.icns")
    (HERE / "icon.svg").write_text(SVG, encoding="utf-8")
    for name in ("icon.png", "icon.ico", "icon.icns", "icon.svg"):
        p = HERE / name
        print(f"  {p.relative_to(HERE.parent)}  ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
