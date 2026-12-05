"""Metadati di immagini (EXIF, XMP, GPS), audio (ID3 & co.) e video.

Principi per i grandi volumi (50.000+ file):

* **lazy**: un gruppo di metadati viene letto solo quando un tag o una colonna
  dell'anteprima lo richiede davvero (``<EXIF:...>``, ``<Video:...>``...);
  una catena puramente testuale non apre mai i file;
* **cache**: i risultati sono messi in cache per (percorso, dimensione, data di
  modifica, gruppo), quindi ricalcoli dell'anteprima non rileggono i file;
* **fallback sicuro**: librerie facoltative mancanti, file corrotti o privi di
  metadati producono un dizionario vuoto, mai un'eccezione.

Librerie facoltative: ``Pillow`` (EXIF/GPS), ``mutagen`` (audio, durata MP4),
``pymediainfo`` o l'eseguibile ``ffprobe`` (video). L'XMP è letto direttamente
dal pacchetto XML incorporato nel file, senza dipendenze.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import xml.etree.ElementTree as ET
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime

try:  # pragma: no cover - dipende dall'ambiente
    from PIL import ExifTags, Image
    _HAS_PIL = True
except Exception:  # pragma: no cover
    _HAS_PIL = False

try:  # pragma: no cover
    import mutagen
    _HAS_MUTAGEN = True
except Exception:  # pragma: no cover
    _HAS_MUTAGEN = False

try:  # pragma: no cover
    from pymediainfo import MediaInfo
    _HAS_MEDIAINFO = MediaInfo.can_parse()
except Exception:  # pragma: no cover
    _HAS_MEDIAINFO = False

IMAGE_EXTS = {"jpg", "jpeg", "jpe", "tif", "tiff", "png", "webp", "heic", "heif", "dng",
              "cr2", "nef", "arw", "orf", "rw2", "gif"}
AUDIO_EXTS = {"mp3", "flac", "ogg", "oga", "opus", "m4a", "aac", "wma", "wav", "aiff", "aif",
              "ape", "wv", "mpc"}
VIDEO_EXTS = {"mp4", "m4v", "mov", "mkv", "avi", "wmv", "webm", "mts", "m2ts", "3gp", "flv",
              "mpg", "mpeg", "ts"}
XMP_SCAN_BYTES = 4 * 1024 * 1024

_AUDIO_ALIASES = {
    "artist": "artist", "artista": "artist", "title": "title", "titolo": "title",
    "album": "album", "albumartist": "albumartist", "track": "tracknumber",
    "tracknumber": "tracknumber", "traccia": "tracknumber", "disc": "discnumber",
    "discnumber": "discnumber", "year": "year", "anno": "year", "date": "date",
    "genre": "genre", "genere": "genre", "composer": "composer", "compositore": "composer",
    "comment": "comment", "duration": "duration", "durata": "duration",
    "bitrate": "bitrate", "samplerate": "samplerate", "channels": "channels",
}
EXIF_DATE_KEYS = {"datetimeoriginal", "datetimedigitized", "datetime"}


def availability() -> dict[str, bool]:
    return {
        "exif": _HAS_PIL,
        "gps": _HAS_PIL,
        "xmp": True,
        "audio": _HAS_MUTAGEN,
        "video": _HAS_MEDIAINFO or bool(shutil.which("ffprobe")) or _HAS_MUTAGEN,
    }


# --------------------------------------------------------------------------- #
#  Cache LRU thread-safe                                                       #
# --------------------------------------------------------------------------- #
class MetaCache:
    def __init__(self, capacity: int = 120_000) -> None:
        self.capacity = capacity
        self._data: OrderedDict[tuple, dict] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: tuple, loader: Callable[[], dict]) -> dict:
        with self._lock:
            value = self._data.get(key)
            if value is not None:
                self._data.move_to_end(key)
                self.hits += 1
                return value
        value = loader() or {}
        with self._lock:
            self.misses += 1
            self._data[key] = value
            if len(self._data) > self.capacity:
                self._data.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = 0


CACHE = MetaCache()


def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lower().lstrip(".")


def get(group: str, path: str, size: int = -1, mtime: float = -1.0) -> dict:
    """Metadati del gruppo (``exif``/``gps``/``xmp``/``audio``/``video``) con cache."""
    loader = _LOADERS.get(group)
    if loader is None:
        return {}
    if size < 0:
        try:
            st = os.stat(path)
            size, mtime = st.st_size, st.st_mtime
        except OSError:
            return {}
    return CACHE.get((group, path, size, mtime), lambda: _safe(loader, path))


def _safe(loader: Callable[[str], dict], path: str) -> dict:
    try:
        return loader(path)
    except Exception:  # file corrotto/permessi: nessun metadato
        return {}


# --------------------------------------------------------------------------- #
#  EXIF + GPS (Pillow)                                                         #
# --------------------------------------------------------------------------- #
def _exif_raw(path: str) -> tuple[dict, dict]:
    if not _HAS_PIL or _ext(path) not in IMAGE_EXTS:
        return {}, {}
    out: dict[str, object] = {}
    gps: dict[str, object] = {}
    with Image.open(path) as img:
        exif = img.getexif()
        out["width"], out["height"] = img.width, img.height
        if not exif:
            return out, {}
        for tag_id, value in exif.items():
            out[ExifTags.TAGS.get(tag_id, str(tag_id)).lower()] = value
        for ifd_id in (0x8769, 0xA005):          # Exif, Interop
            try:
                for tag_id, value in exif.get_ifd(ifd_id).items():
                    out[ExifTags.TAGS.get(tag_id, str(tag_id)).lower()] = value
            except Exception:
                pass
        try:
            for tag_id, value in exif.get_ifd(0x8825).items():
                gps[ExifTags.GPSTAGS.get(tag_id, str(tag_id)).lower()] = value
        except Exception:
            pass
    return out, gps


def read_exif(path: str) -> dict:
    return _exif_raw(path)[0]


def _ratio(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        try:
            return v[0] / v[1]
        except Exception:
            return 0.0


def _dms_to_deg(dms, ref) -> float | None:
    try:
        d, m, s = (_ratio(x) for x in dms)
    except Exception:
        return None
    deg = d + m / 60 + s / 3600
    if str(ref).upper().startswith(("S", "W")):
        deg = -deg
    return round(deg, 6)


def read_gps(path: str) -> dict:
    out: dict[str, object] = {}
    try:
        _exif, gps = _exif_raw(path)
    except Exception:
        gps = {}
    if gps:
        lat = _dms_to_deg(gps.get("gpslatitude"), gps.get("gpslatituderef", "N"))
        lon = _dms_to_deg(gps.get("gpslongitude"), gps.get("gpslongituderef", "E"))
        if lat is not None:
            out["lat"], out["latref"] = lat, str(gps.get("gpslatituderef", "N"))
        if lon is not None:
            out["lon"], out["lonref"] = lon, str(gps.get("gpslongituderef", "E"))
        if "gpsaltitude" in gps:
            alt = _ratio(gps["gpsaltitude"])
            if gps.get("gpsaltituderef") in (1, b"\x01"):
                alt = -alt
            out["alt"] = round(alt, 1)
        if "gpsdatestamp" in gps:
            out["date"] = str(gps["gpsdatestamp"]).replace(":", "-")
    if "lat" not in out:                         # fallback: GPS nell'XMP
        xmp = get("xmp", path)
        for key, target in (("gpslatitude", "lat"), ("gpslongitude", "lon")):
            value = _xmp_coord(xmp.get(key, ""))
            if value is not None:
                out[target] = value
    return out


def _xmp_coord(text: str) -> float | None:
    """Formato XMP "45,27.853N" -> 45.464217."""
    m = re.match(r"^\s*(\d+),(\d+(?:\.\d+)?)(?:,(\d+(?:\.\d+)?))?([NSEW])\s*$", text or "")
    if not m:
        return None
    deg = int(m.group(1)) + float(m.group(2)) / 60 + float(m.group(3) or 0) / 3600
    return round(-deg if m.group(4) in "SW" else deg, 6)


# --------------------------------------------------------------------------- #
#  XMP (pacchetto XML incorporato, nessuna dipendenza)                         #
# --------------------------------------------------------------------------- #
_XMP_START = b"<x:xmpmeta"
_XMP_END = b"</x:xmpmeta>"


def read_xmp(path: str) -> dict:
    ext = _ext(path)
    if ext == "xmp":                              # file sidecar
        with open(path, "rb") as fh:
            data = fh.read(XMP_SCAN_BYTES)
    else:
        if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS and ext not in ("pdf", "psd", "ai"):
            return {}
        with open(path, "rb") as fh:
            data = fh.read(XMP_SCAN_BYTES)
    start = data.find(_XMP_START)
    if start < 0:
        sidecar = os.path.splitext(path)[0] + ".xmp"
        if ext != "xmp" and os.path.exists(sidecar):
            return read_xmp(sidecar)
        return {}
    end = data.find(_XMP_END, start)
    if end < 0:
        return {}
    return parse_xmp(data[start:end + len(_XMP_END)])


def parse_xmp(packet: bytes) -> dict:
    """Appiattisce l'XMP in ``{nome_locale_minuscolo: valore}``."""
    root = ET.fromstring(packet)
    out: dict[str, str] = {}

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    for desc in root.iter():
        if local(desc.tag) != "description":
            continue
        for attr, value in desc.attrib.items():          # forma compatta (attributi)
            name = local(attr)
            if name not in ("about",):
                out.setdefault(name, value)
        for child in desc:                               # forma estesa (elementi)
            name = local(child.tag)
            items = [li.text or "" for li in child.iter() if local(li.tag) == "li"]
            if items:
                out.setdefault(name, ", ".join(i.strip() for i in items if i.strip()))
            elif child.text and child.text.strip():
                out.setdefault(name, child.text.strip())
    return out


# --------------------------------------------------------------------------- #
#  Audio (mutagen)                                                             #
# --------------------------------------------------------------------------- #
def read_audio(path: str) -> dict:
    if not _HAS_MUTAGEN or _ext(path) not in AUDIO_EXTS | {"mp4", "m4v"}:
        return {}
    f = mutagen.File(path, easy=True)
    if f is None:
        return {}
    out: dict[str, str] = {}
    for key, value in (f.tags or {}).items():
        if isinstance(value, list):
            value = value[0] if value else ""
        out[str(key).lower()] = str(value)
    for key in ("tracknumber", "discnumber"):            # "3/12" -> "3"
        if key in out:
            out[key] = out[key].split("/")[0].strip()
    if "date" in out:
        out.setdefault("year", out["date"][:4])
    info = getattr(f, "info", None)
    if info is not None:
        if getattr(info, "length", None):
            out["duration"] = f"{info.length:.3f}"
        if getattr(info, "bitrate", None):
            out["bitrate"] = str(int(info.bitrate // 1000))
        if getattr(info, "sample_rate", None):
            out["samplerate"] = str(info.sample_rate)
        if getattr(info, "channels", None):
            out["channels"] = str(info.channels)
    return out


# --------------------------------------------------------------------------- #
#  Video (pymediainfo -> ffprobe -> mutagen)                                   #
# --------------------------------------------------------------------------- #
def _video_mediainfo(path: str) -> dict:
    mi = MediaInfo.parse(path)
    out: dict[str, object] = {}
    for track in mi.tracks:
        if track.track_type == "General":
            if track.duration:
                out["duration"] = float(track.duration) / 1000
            out["created"] = track.encoded_date or track.tagged_date or ""
            if track.overall_bit_rate:
                out["bitrate"] = int(track.overall_bit_rate) // 1000
        elif track.track_type == "Video" and "width" not in out:
            out["width"], out["height"] = track.width, track.height
            out["codec"] = (track.format or "").lower()
            if track.frame_rate:
                out["fps"] = float(track.frame_rate)
            if track.rotation:
                out["rotation"] = int(float(track.rotation))
        elif track.track_type == "Audio" and "audio_codec" not in out:
            out["audio_codec"] = (track.format or "").lower()
    return out


def _video_ffprobe(path: str) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        return {}
    proc = subprocess.run(
        [exe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, timeout=15, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        return {}
    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format", {})
    out: dict[str, object] = {}
    if fmt.get("duration"):
        out["duration"] = float(fmt["duration"])
    if fmt.get("bit_rate"):
        out["bitrate"] = int(fmt["bit_rate"]) // 1000
    out["created"] = (fmt.get("tags") or {}).get("creation_time", "")
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and "width" not in out:
            out["width"], out["height"] = st.get("width"), st.get("height")
            out["codec"] = st.get("codec_name", "")
            rate = st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"
            num, _, den = rate.partition("/")
            if den and float(den):
                out["fps"] = float(num) / float(den)
        elif st.get("codec_type") == "audio" and "audio_codec" not in out:
            out["audio_codec"] = st.get("codec_name", "")
    return out


def read_video(path: str) -> dict:
    if _ext(path) not in VIDEO_EXTS:
        return {}
    for reader, enabled in ((_video_mediainfo, _HAS_MEDIAINFO), (_video_ffprobe, True)):
        if not enabled:
            continue
        try:
            out = reader(path)
        except Exception:
            out = {}
        if out:
            break
    else:
        out = {}
    if not out and _HAS_MUTAGEN:                 # almeno la durata (MP4/M4V)
        audio = read_audio(path)
        if "duration" in audio:
            out = {"duration": float(audio["duration"])}
    if out.get("width") and out.get("height"):
        out["resolution"] = f"{out['width']}x{out['height']}"
    return out


_LOADERS: dict[str, Callable[[str], dict]] = {
    "exif": read_exif,
    "gps": read_gps,
    "xmp": read_xmp,
    "audio": read_audio,
    "video": read_video,
}


# --------------------------------------------------------------------------- #
#  Formattazione dei valori per i tag                                          #
# --------------------------------------------------------------------------- #
def parse_date(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    text = str(value or "").strip("\x00 ").replace("UTC ", "")
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M", "%Y:%m:%d", "%Y-%m-%d", "%Y"):
        try:
            return datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt)
        except ValueError:
            continue
    m = re.match(r"(\d{4})[-:](\d{2})[-:](\d{2})[T ](\d{2}):(\d{2}):(\d{2})", text)
    if m:
        return datetime(*map(int, m.groups()))
    return None


def format_date(value, fmt: str | None) -> str:
    dt = parse_date(value)
    if dt is None:
        return str(value or "")
    try:
        return dt.strftime(fmt or "%Y-%m-%d_%H%M%S")
    except ValueError:
        return dt.strftime("%Y-%m-%d_%H%M%S")


def format_duration(seconds, fmt: str | None = None) -> str:
    try:
        total = float(seconds)
    except (TypeError, ValueError):
        return ""
    f = (fmt or "hms").lower()
    if f == "s":
        return str(int(round(total)))
    if f == "m":
        return str(int(total // 60))
    h, rem = divmod(int(round(total)), 3600)
    m, s = divmod(rem, 60)
    if f == "ms":
        return f"{h * 60 + m:02d}-{s:02d}"
    return f"{h:02d}-{m:02d}-{s:02d}"


def exif_value(meta: dict, key: str, fmt: str | None) -> str:
    value = meta.get(key.lower())
    if value is None:
        return ""
    if key.lower() in EXIF_DATE_KEYS:
        return format_date(value, fmt)
    if isinstance(value, bytes):
        value = value.decode(errors="ignore")
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, int) for v in value):
        value = value[0] / value[1] if value[1] else value[0]
    if hasattr(value, "numerator") and hasattr(value, "denominator"):   # IFDRational
        value = float(value)
        value = int(value) if value.is_integer() else round(value, 4)
    return str(value).strip("\x00 ")


def audio_value(meta: dict, key: str, arg: str | None = None) -> str:
    k = _AUDIO_ALIASES.get(key.lower(), key.lower())
    value = meta.get(k, "")
    if k == "duration":
        return format_duration(value, arg)
    if arg and arg.isdigit() and str(value).isdigit():
        return str(value).zfill(int(arg))
    return str(value)


def video_value(meta: dict, key: str, arg: str | None = None) -> str:
    k = key.lower()
    aliases = {"durata": "duration", "risoluzione": "resolution", "framerate": "fps",
               "larghezza": "width", "altezza": "height", "date": "created", "data": "created"}
    k = aliases.get(k, k)
    value = meta.get(k)
    if value in (None, ""):
        return ""
    if k == "duration":
        return format_duration(value, arg)
    if k == "created":
        return format_date(value, arg or "%Y-%m-%d_%H%M%S")
    if k == "fps":
        return f"{float(value):.{int(arg) if arg and arg.isdigit() else 0}f}"
    return str(value)


def gps_value(meta: dict, key: str, arg: str | None = None) -> str:
    k = key.lower()
    digits = int(arg) if arg and arg.isdigit() else 6
    if k in ("lat", "latitude", "latitudine"):
        return f"{meta['lat']:.{digits}f}" if "lat" in meta else ""
    if k in ("lon", "lng", "longitude", "longitudine"):
        return f"{meta['lon']:.{digits}f}" if "lon" in meta else ""
    if k in ("latlon", "coords", "coordinate"):
        if "lat" in meta and "lon" in meta:
            return f"{meta['lat']:.{digits}f},{meta['lon']:.{digits}f}"
        return ""
    if k in ("alt", "altitude", "altitudine"):
        return f"{meta['alt']:.0f}" if "alt" in meta else ""
    value = meta.get(k, "")
    return str(value)


def xmp_value(meta: dict, key: str, arg: str | None = None) -> str:
    value = meta.get(key.lower(), "")
    if arg and value and any(t in key.lower() for t in ("date", "time")):
        return format_date(value, arg)
    return str(value)
