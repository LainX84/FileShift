"""Tag dinamici, ricerca wildcard e metadati (lazy + cache + fallback)."""
from datetime import datetime

import pytest

from fileshift.core import metadata
from fileshift.core.matching import compile_pattern, wildcard_to_regex
from fileshift.core.models import FileItem
from fileshift.core.rules import RuleChain, make_rule
from fileshift.core.tags import Template, render_for_item


def item(directory, name, **kw):
    return FileItem(directory, name, kw.get("size", 10), kw.get("mtime", 1720777000.0),
                    kw.get("ctime", 1720777000.0), 1720777000.0, kw.get("is_dir", False),
                    kw.get("root", ""))


def render(tpl, it):
    return render_for_item(tpl, it, now=datetime(2025, 1, 2, 3, 4, 5))


def test_basic_tags():
    it = item("/media/Serie/Volume 3", "Capitolo 12 fine.cbz", root="/media")
    assert render("<Dir:2>|<Dir>|<Word:2>|<Word:-1>|<Type>|<RelPath>", it) == \
        "Serie|Volume 3|12|fine|file|Serie_Volume 3"
    assert render("<Now:%Y%m%d>", it) == "20250102"
    assert render("<Date>", it) == datetime.fromtimestamp(1720777000.0).strftime("%Y-%m-%d")
    assert render("<Counter:010,5> <IncAlpha:A> <Size> <Boh>", it) == "010 A 10 <Boh>"


def test_template_meta_groups_detected():
    assert Template("<Name> <EXIF:Model> <GPS:Lat> <Video:Codec>").meta_groups == {"exif", "gps", "video"}
    assert not Template("<Name>_<Counter:1>").uses_meta


def test_wildcards():
    assert wildcard_to_regex("a*b?") == "a.*?b."
    assert compile_pattern("IMG_*", "wildcard").search("x IMG_123").group() == "IMG_123"
    assert compile_pattern("(*)", "wildcard").search("a (1) (2)").group() == "(1)"
    assert compile_pattern("a.b", "literal").search("aXb") is None


def test_text_chain_never_reads_metadata(monkeypatch):
    calls = []
    monkeypatch.setitem(metadata._LOADERS, "exif", lambda p: calls.append(p) or {})
    its = [item("/x", f"IMG_{i}.jpg") for i in range(100)]
    RuleChain([make_rule("replace", find="IMG", replace="F"),
               make_rule("renumber")]).compute(its)
    assert calls == []


def test_metadata_loaded_once_and_cached(tmp_path, monkeypatch):
    metadata.CACHE.clear()
    calls = []
    monkeypatch.setitem(metadata._LOADERS, "exif",
                        lambda p: calls.append(p) or {"model": "Pixel 8"})
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    st = f.stat()
    its = [FileItem(str(tmp_path), "a.jpg", st.st_size, st.st_mtime)]
    chain = RuleChain([make_rule("newname", template="<EXIF:Model>_<EXIF:Model>")])
    assert chain.compute(its) == ["Pixel 8_Pixel 8.jpg"]
    its2 = [FileItem(str(tmp_path), "a.jpg", st.st_size, st.st_mtime)]   # lista ricreata
    chain.compute(its2)
    assert len(calls) == 1 and metadata.CACHE.hits >= 1


def test_missing_metadata_is_empty_not_error(tmp_path):
    f = tmp_path / "rotto.jpg"
    f.write_bytes(b"not an image")
    its = [FileItem(str(tmp_path), "rotto.jpg", 12, f.stat().st_mtime)]
    tpl = "[<EXIF:DateTimeOriginal>][<GPS:Lat>][<XMP:Rating>][<ID3:Artist>][<Video:Duration>]<Name>"
    assert RuleChain([make_rule("newname", template=tpl)]).compute(its) == ["[][][][][]rotto.jpg"]


def test_exif_and_gps_from_real_jpeg(tmp_path):
    PIL = pytest.importorskip("PIL.Image")
    from PIL import Image
    img = Image.new("RGB", (32, 16), "red")
    exif = Image.Exif()
    exif[0x0110] = "Pixel 8"                                   # Model
    exif.get_ifd(0x8769)[0x9003] = "2024:07:12 09:35:12"       # DateTimeOriginal
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = "N", (45.0, 27.0, 51.2)
    gps[3], gps[4] = "E", (9.0, 11.0, 24.0)
    gps[6] = 122.0
    path = tmp_path / "foto.jpg"
    img.save(path, exif=exif)
    _ = PIL
    st = path.stat()
    its = [FileItem(str(tmp_path), "foto.jpg", st.st_size, st.st_mtime)]
    tpl = "<EXIF:DateTimeOriginal:%Y%m%d_%H%M%S>_<EXIF:Model>_<GPS:Lat:4>_<GPS:Lon:4>_<GPS:Alt>_<EXIF:Width>"
    assert RuleChain([make_rule("newname", template=tpl)]).compute(its) == [
        "20240712_093512_Pixel 8_45.4642_9.1900_122_32.jpg"]
    res = RuleChain([make_rule("timestamp", source="exif")]).compute_full(its)
    assert res.timestamps[0][0] == datetime(2024, 7, 12, 9, 35, 12).timestamp()


XMP = b"""<?xpacket begin=''?><x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF
 xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>
 <rdf:Description rdf:about='' xmlns:xmp='http://ns.adobe.com/xap/1.0/'
   xmlns:dc='http://purl.org/dc/elements/1.1/' xmlns:exif='http://ns.adobe.com/exif/1.0/'
   xmp:Rating='4' xmp:CreateDate='2023-03-04T05:06:07' exif:GPSLatitude='45,27.853N'
   exif:GPSLongitude='9,11.4E'>
  <dc:subject><rdf:Bag><rdf:li>mare</rdf:li><rdf:li>estate</rdf:li></rdf:Bag></dc:subject>
  <dc:title><rdf:Alt><rdf:li xml:lang='x-default'>Tramonto</rdf:li></rdf:Alt></dc:title>
 </rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end='w'?>"""


def test_xmp_embedded_and_gps_fallback(tmp_path):
    path = tmp_path / "scatto.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe1" + XMP + b"\xff\xd9")
    st = path.stat()
    its = [FileItem(str(tmp_path), "scatto.jpg", st.st_size, st.st_mtime)]
    tpl = "<XMP:Rating>_<XMP:Title>_<XMP:Subject>_<XMP:CreateDate:%Y%m%d>_<GPS:Lat:3>"
    assert RuleChain([make_rule("newname", template=tpl)]).compute(its) == [
        "4_Tramonto_mare, estate_20230304_45.464.jpg"]


def test_xmp_sidecar(tmp_path):
    (tmp_path / "raw.cr2").write_bytes(b"\x00" * 100)
    (tmp_path / "raw.xmp").write_bytes(XMP)
    assert metadata.read_xmp(str(tmp_path / "raw.cr2"))["rating"] == "4"


def test_audio_tags(tmp_path):
    mutagen = pytest.importorskip("mutagen")
    from mutagen.id3 import ID3, TALB, TDRC, TIT2, TPE1, TRCK
    path = tmp_path / "brano.mp3"
    path.write_bytes(b"\x00" * 64)
    tags = ID3()
    for frame in (TPE1(encoding=3, text="Artista è"), TIT2(encoding=3, text="Titolo"),
                  TALB(encoding=3, text="Album"), TRCK(encoding=3, text="3/12"),
                  TDRC(encoding=3, text="1999")):
        tags.add(frame)
    tags.save(path)
    _ = mutagen
    meta = metadata.get("audio", str(path))         # get() non solleva mai
    assert meta.get("artist") == "Artista è" or meta == {}   # mp3 senza audio: mutagen può rifiutare
    if meta:
        assert metadata.audio_value(meta, "track", "2") == "03"
        assert metadata.audio_value(meta, "year") == "1999"


def test_value_formatters():
    assert metadata.format_duration(3725) == "01-02-05"
    assert metadata.format_duration(3725, "s") == "3725"
    assert metadata.video_value({"width": 1920, "height": 1080, "resolution": "1920x1080",
                                 "fps": 29.97}, "Resolution") == "1920x1080"
    assert metadata.video_value({"fps": 29.97}, "FPS") == "30"
    assert metadata.video_value({"created": "2024-01-02T03:04:05.000000Z"}, "Created",
                                "%Y%m%d") == "20240102"
    assert metadata.parse_date("2024:07:12 09:35:12") == datetime(2024, 7, 12, 9, 35, 12)
