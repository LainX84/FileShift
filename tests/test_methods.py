"""Test unitari dei 14 metodi di rinomina (ognuno testabile singolarmente)."""
from datetime import datetime

import pytest

from fileshift.core.models import FileItem
from fileshift.core.rules import METHODS, RuleChain, RuleError, make_rule

NOW = datetime(2025, 1, 2, 3, 4, 5)


def items(*names, directory="/data/foto", is_dir=False):
    return [FileItem(directory, n, 100, 1720777000.0, 1720777000.0, 1720777000.0, is_dir)
            for n in names]


def run(rules, names, **kw):
    if not isinstance(rules, list):
        rules = [rules]
    return RuleChain(rules).compute(items(*names, **kw), now=NOW)


def full(rules, its):
    return RuleChain(rules if isinstance(rules, list) else [rules]).compute_full(its, now=NOW)


def test_all_14_methods_registered_in_order():
    numbers = sorted(c.NUMBER for c in METHODS.values())
    assert numbers == list(range(1, 15))
    for cls in METHODS.values():
        assert cls.LABEL and cls.DESCRIPTION and cls.FIELDS


# 1 ---------------------------------------------------------------- newname
class TestNewName:
    def test_tags(self):
        tpl = "<Dir> <Counter:001> <DirCounter:01> <Name> <Ext> <NumItems>"
        assert run(make_rule("newname", template=tpl), ["a.jpg", "b.png"]) == [
            "foto 001 01 a jpg 2.jpg", "foto 002 02 b png 2.png"]

    def test_advanced_renamer_aliases(self):
        assert run(make_rule("newname", template="<Inc NrDir:001>"), ["01.webp"]) == ["001.webp"]
        assert run(make_rule("newname", template="<Folder>-<IncNr:1>"), ["x.txt"]) == ["foto-1.txt"]

    def test_apply_to_full_and_ext(self):
        assert run(make_rule("newname", template="<Name>.bak", apply_to="full"), ["a.txt"]) == ["a.bak"]
        assert run(make_rule("newname", template="md", apply_to="ext"), ["a.txt"]) == ["a.md"]

    def test_folders_have_no_extension(self):
        its = items("Vol.1", is_dir=True)
        assert RuleChain([make_rule("newname", template="<Name> (ok)")]).compute(its) == ["Vol.1 (ok)"]


# 2 ------------------------------------------------------------------- case
class TestCase:
    @pytest.mark.parametrize("mode,expected", [
        ("lower", "mio file.JPG"), ("upper", "MIO FILE.JPG"), ("title", "Mio File.JPG"),
        ("sentence", "Mio file.JPG"), ("first", "MIO fiLE.JPG"), ("invert", "Mio FIle.JPG"),
    ])
    def test_modes(self, mode, expected):
        assert run(make_rule("case", mode=mode), ["mIO fiLE.JPG"]) == [expected]

    def test_title_separators(self):
        assert run(make_rule("case", mode="title"), ["it's a_new-day.txt"]) == ["It's A_New-Day.txt"]

    def test_extension_handling(self):
        assert run(make_rule("case", mode="lower", apply_to="ext"), ["Foto.JPG"]) == ["Foto.jpg"]
        assert run(make_rule("case", mode="upper", ext_mode="lower"), ["foto.JPG"]) == ["FOTO.jpg"]

    def test_unicode(self):
        assert run(make_rule("case", mode="upper"), ["città è.txt"]) == ["CITTÀ È.txt"]


# 3 ----------------------------------------------------------------- remove
class TestRemove:
    def test_count(self):
        assert run(make_rule("remove", position=0, count=4), ["IMG_001.jpg"]) == ["001.jpg"]
        rule = make_rule("remove", position=0, count=2, from_end=True)
        assert run(rule, ["file01.txt"]) == ["file.txt"]
        assert run(make_rule("remove", position=50, count=3), ["abc.txt"]) == ["abc.txt"]

    def test_range(self):
        assert run(make_rule("remove", mode="range", position=1, end=3), ["abcdef.txt"]) == ["adef.txt"]


# 4 --------------------------------------------------------- remove_pattern
class TestRemovePattern:
    def test_literal_wildcard_regex(self):
        assert run(make_rule("remove_pattern", pattern=" (copia)"), ["foto (copia).jpg"]) == ["foto.jpg"]
        assert run(make_rule("remove_pattern", pattern="[*]", match_mode="wildcard"),
                   ["film [1080p] ita.mkv"]) == ["film ita.mkv"]
        assert run(make_rule("remove_pattern", pattern=r"\s*\(\d+\)", match_mode="regex"),
                   ["doc (2).pdf"]) == ["doc.pdf"]

    def test_wildcard_question_mark(self):
        assert run(make_rule("remove_pattern", pattern="v?", match_mode="wildcard",
                             occurrence="last"), ["file v1 v2.txt"]) == ["file v1.txt"]


# 5 ---------------------------------------------------------------- replace
class TestReplace:
    def test_literal(self):
        assert run(make_rule("replace", find="img", replace="Foto"), ["IMG_001.jpg"]) == ["Foto_001.jpg"]
        assert run(make_rule("replace", find="img", replace="X", case_sensitive=True),
                   ["IMG_img.jpg"]) == ["IMG_X.jpg"]

    def test_regex_groups(self):
        for repl in (r"\3.\2.\1", "$3.$2.$1"):
            rule = make_rule("replace", find=r"(\d{4})-(\d{2})-(\d{2})", replace=repl,
                             match_mode="regex")
            assert run(rule, ["2024-07-12 mare.jpg"]) == ["12.07.2024 mare.jpg"]
        rule = make_rule("replace", find=r"(?P<y>\d{4})", replace="${y}!", match_mode="regex")
        assert run(rule, ["2024.jpg"]) == ["2024!.jpg"]

    def test_wildcard(self):
        rule = make_rule("replace", find="IMG_*", replace="Foto", match_mode="wildcard")
        assert run(rule, ["IMG_1234.jpg"]) == ["Foto.jpg"]

    def test_occurrences(self):
        first = make_rule("replace", find="a", replace="X", occurrence="first")
        last = make_rule("replace", find="a", replace="X", occurrence="last")
        assert run(first, ["banana.t"]) == ["bXnana.t"]
        assert run(last, ["banana.t"]) == ["bananX.t"]

    def test_tags_in_replacement_are_escaped_in_regex(self):
        its = [FileItem(r"C:\dati\a\1", "x.txt")]
        rule = make_rule("replace", find="(x)", replace=r"<Dir>-\1", match_mode="regex")
        assert RuleChain([rule]).compute(its) == ["1-x.txt"]

    def test_invalid_regex(self):
        with pytest.raises(RuleError):
            run(make_rule("replace", find="([a", match_mode="regex"), ["a.txt"])
        with pytest.raises(RuleError):
            run(make_rule("replace", find="(a)", replace=r"\2", match_mode="regex"), ["a.txt"])



# 6 ----------------------------------------------------------------- insert
class TestInsert:
    def test_positions(self):
        assert run(make_rule("insert", text="X"), ["abc.txt"]) == ["Xabc.txt"]
        assert run(make_rule("insert", text="X", where="end"), ["abc.txt"]) == ["abcX.txt"]
        assert run(make_rule("insert", text="X", where="index", position=1), ["abc.txt"]) == ["aXbc.txt"]
        assert run(make_rule("insert", text="X", where="index", position=1, from_end=True),
                   ["abc.txt"]) == ["abXc.txt"]

    def test_before_after_anchor(self):
        rule = make_rule("insert", text="_", where="before", anchor="2024")
        assert run(rule, ["foto2024.j"]) == ["foto_2024.j"]
        assert run(make_rule("insert", text="!", where="after", anchor="zz"), ["abc.t"]) == ["abc.t"]



# 7 ------------------------------------------------------------------- move
class TestMove:
    def test_move_date_to_end(self):
        rule = make_rule("move", pattern=r"\d{4}-\d{2}-\d{2}", target="end", separator=" ")
        assert run(rule, ["2024-07-12 - Mare.jpg"]) == ["Mare 2024-07-12.jpg"]

    def test_move_by_position_to_start(self):
        rule = make_rule("move", source="position", start=4, count=3, target="start", separator="_",
                         clean=False)
        assert run(rule, ["foo_bar.txt"]) == ["bar_foo_.txt"]

    def test_no_match_unchanged(self):
        assert run(make_rule("move", pattern=r"\d+"), ["abc.txt"]) == ["abc.txt"]


# 8 ------------------------------------------------------------- list_names
class TestListNames:
    def test_assign_in_order_and_warn(self):
        rule = make_rule("list_names", names="Uno\nDue\n\nTre")
        res = full(rule, items("a.jpg", "b.jpg"))
        assert res.names == ["Uno.jpg", "Due.jpg"]
        assert res.warnings and "3 nomi per 2" in res.warnings[0]

    def test_fewer_names_flags_items(self):
        res = full(make_rule("list_names", names="Solo"), items("a.jpg", "b.jpg"))
        assert res.names == ["Solo.jpg", "b.jpg"]
        assert 1 in res.errors

    def test_from_file_and_full(self, tmp_path):
        f = tmp_path / "nomi.txt"
        f.write_text("città.txt\nnaïve.md\n", encoding="utf-8")
        rule = make_rule("list_names", file=str(f), apply_to="full")
        assert full(rule, items("a.x", "b.y")).names == ["città.txt", "naïve.md"]

    def test_missing_file(self):
        with pytest.raises(RuleError):
            run(make_rule("list_names", file="/non/esiste.txt"), ["a.txt"])


# 9 ----------------------------------------------------------- replace_list
class TestReplaceList:
    def test_pairs(self):
        rule = make_rule("replace_list", pairs='_ -> " "\nà => a\n# commento\né\te')
        assert run(rule, ["perché_città.txt"]) == ["perche citta.txt"]

    def test_regex_pairs(self):
        rule = make_rule("replace_list", pairs=r"(\d+)x(\d+) -> \2x\1", match_mode="regex")
        assert run(rule, ["s01x02.mkv"]) == ["s02x01.mkv"]

    def test_bad_line(self):
        with pytest.raises(RuleError):
            run(make_rule("replace_list", pairs="senza separatore"), ["a.txt"])


# 10 ------------------------------------------------------------- timestamp
class TestTimestamp:
    def test_fixed_date_offset(self):
        rule = make_rule("timestamp", source="fixed", fixed="2020-05-06 07:08:09",
                         offset_minutes=60, set_created=True)
        res = full(rule, items("a.jpg"))
        expected = datetime(2020, 5, 6, 8, 8, 9).timestamp()
        assert res.names == ["a.jpg"]
        assert res.timestamps == [(expected, None, expected)]

    def test_template_source(self):
        rule = make_rule("timestamp", source="tag", template="<Name>", template_format="%Y%m%d")
        res = full(rule, items("20231225.jpg"))
        assert res.timestamps[0][0] == datetime(2023, 12, 25).timestamp()

    def test_missing_exif(self):
        assert full(make_rule("timestamp", source="exif"), items("x.jpg")).timestamps == [None]
        res = full(make_rule("timestamp", source="exif", if_missing="error"), items("x.jpg"))
        assert 0 in res.errors

    def test_invalid_config(self):
        with pytest.raises(RuleError):
            run(make_rule("timestamp", source="fixed", fixed="ieri"), ["a"])
        with pytest.raises(RuleError):
            run(make_rule("timestamp", source="now", set_modified=False), ["a"])


# 11 ------------------------------------------------------------------- trim
class TestTrim:
    def test_spaces_and_chars(self):
        rule = make_rule("trim", strip_chars="-_", remove_chars="#%")
        assert run(rule, ["  -_mio   #file%_-  .txt"]) == ["mio file.txt"]

    def test_max_length_keeps_extension(self):
        assert run(make_rule("trim", max_length=8), ["abcdefghijkl.txt"]) == ["abcd.txt"]

    def test_max_path(self):
        rule = make_rule("trim", max_path=len("/data/foto/") + 9)
        assert run(rule, ["abcdefghijkl.txt"]) == ["abcde.txt"]


# 12 --------------------------------------------------------------- renumber
class TestRenumber:
    def test_sequence(self):
        rule = make_rule("renumber", placement="prefix", start=1, step=2, padding=3, separator="-")
        assert run(rule, ["a.t", "b.t", "c.t"]) == ["001-a.t", "003-b.t", "005-c.t"]

    def test_reset_per_folder_and_prefix_suffix_text(self):
        rule = make_rule("renumber", placement="replace", padding=2, reset="folder",
                         prefix_text="p", suffix_text="s")
        its = items("x.jpg", "y.jpg", directory="/d/A") + items("z.jpg", directory="/d/B")
        assert RuleChain([rule]).compute(its) == ["p01s.jpg", "p02s.jpg", "p01s.jpg"]

    def test_existing_numbers(self):
        rule = make_rule("renumber", mode="existing", padding=3, which="last", offset=-1)
        assert run(rule, ["cap 2 pag 10.webp"]) == ["cap 2 pag 009.webp"]
        assert run(make_rule("renumber", mode="existing", padding=2, which="all"),
                   ["1-2-3.t"]) == ["01-02-03.t"]

    def test_skips_disabled(self):
        its = items("a.t", "b.t", "c.t")
        its[1].enabled = False
        rule = make_rule("renumber", placement="suffix", padding=1)
        assert RuleChain([rule]).compute(its) == ["a_1.t", "b.t", "c_2.t"]


# 13 ------------------------------------------------------------------- swap
class TestSwap:
    def test_parts(self):
        assert run(make_rule("swap"), ["Artista - Titolo.mp3"]) == ["Titolo - Artista.mp3"]
        assert run(make_rule("swap", separator=", ", new_separator=" "), ["Rossi, Mario.txt"]) == \
            ["Mario Rossi.txt"]

    def test_pairs(self):
        res = run(make_rule("swap", mode="pairs"), ["a.jpg", "b.png", "c.gif"])
        assert res == ["b.jpg", "a.png", "c.gif"]


# 14 ----------------------------------------------------------------- script
class TestScript:
    def test_python_return_and_state(self):
        code = "state['n'] = state.get('n', 0) + 1\nreturn f\"{state['n']}-{name.upper()}\""
        assert run(make_rule("script", code=code), ["a.txt", "b.txt"]) == ["1-A.txt", "2-B.txt"]

    def test_python_tuple_and_tag(self):
        code = "return tag('<Dir>') + '_' + name, 'md'"
        assert run(make_rule("script", code=code), ["a.txt"]) == ["foto_a.md"]

    def test_python_error_is_per_item(self):
        code = "if name == 'b':\n    raise ValueError('no')\nreturn name + '!'"
        res = full(make_rule("script", code=code), items("a.t", "b.t"))
        assert res.names == ["a!.t", "b.t"]
        assert "ValueError" in res.errors[1]

    def test_python_timeout(self):
        rule = make_rule("script", code="while True:\n    pass", timeout_ms=50, max_errors=5)
        res = full(rule, items("a.t"))
        assert "tempo massimo" in res.errors[0]

    def test_python_too_many_errors_aborts(self):
        rule = make_rule("script", code="raise RuntimeError('x')", max_errors=2)
        with pytest.raises(RuleError):
            full(rule, items("a", "b", "c"))

    def test_python_syntax_error(self):
        with pytest.raises(RuleError):
            run(make_rule("script", code="return ("), ["a"])

    def test_javascript(self):
        from fileshift.core.scripting import js_engine
        if js_engine() is None:
            pytest.skip("nessun motore JavaScript (node o quickjs)")
        code = ("state.n = (state.n || 0) + 1;"
                "return name.toUpperCase() + '-' + state.n + '-' + info.index;")
        rule = make_rule("script", language="javascript", code=code)
        assert run(rule, ["a.txt", "b.txt"]) == ["A-1-0.txt", "B-2-1.txt"]
        rule = make_rule("script", language="javascript", code="return {name: 'x', ext: 'md'};")
        assert run(rule, ["a.txt"]) == ["x.md"]
        bad = make_rule("script", language="javascript", code="throw new Error('boom');")
        assert "boom" in full(bad, items("a.t")).errors[0]


# ------------------------------------------------------------------ catena
def test_chain_json_roundtrip_all_methods(tmp_path):
    chain = RuleChain([make_rule(t) for t in sorted(METHODS)], name="tutti")
    chain.rules[3].enabled = False
    path = tmp_path / "chain.json"
    chain.save(str(path))
    assert RuleChain.load(str(path)).to_dict() == chain.to_dict()


def test_example_presets_load_and_compute():
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / "examples" / "presets"
    presets = sorted(folder.rglob("*.json"))
    for lang in ("it", "en"):
        assert len(list((folder / lang / "methods").glob("*.json"))) >= 14
    for sub in ("methods", "recipes"):
        assert len(list((folder / "it" / sub).glob("*.json"))) == \
            len(list((folder / "en" / sub).glob("*.json")))
    for p in presets:
        chain = RuleChain.load(str(p))
        assert len(chain) > 0, p
        res = chain.compute_full(items("IMG_0001.JPG", "02 - Titolo.mp3", "2024-07-12 nota.txt"))
        assert res is not None
