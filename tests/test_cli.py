"""Runner da riga di comando."""
import json

from conftest import make_files, read_tree

from fileshift.cli import main, parse_rule


def test_parse_rule_forms():
    r = parse_rule(r"replace:find=a\;b;replace=c;match_mode=regex")
    assert (r.find, r.replace, r.match_mode) == ("a;b", "c", "regex")
    r = parse_rule('{"type": "case", "mode": "upper"}')
    assert r.mode == "upper"


def test_preview_does_not_touch_files(tmp_path, capsys):
    folder = make_files(tmp_path / "f", ["a.txt", "b.txt"])
    assert main(["preview", str(folder), "--template", "x_<Counter:01>", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "x_01.txt" in out and "x_02.txt" in out
    assert sorted(read_tree(folder)) == ["a.txt", "b.txt"]


def test_run_json_and_undo(tmp_path, capsys):
    folder = make_files(tmp_path / "f", ["a.txt", "b.txt"])
    assert main(["run", str(folder), "--rule", "swap:mode=pairs", "--yes", "--json"]) == 0
    assert read_tree(folder) == {"a.txt": "b.txt", "b.txt": "a.txt"}
    data = json.loads(capsys.readouterr().out)
    assert data["stats"]["ok"] == 2 and data["result"]["done"] == 2
    assert main(["history", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["mode"] == "rename"
    assert main(["undo", "--last", "--yes"]) == 0
    assert read_tree(folder) == {"a.txt": "a.txt", "b.txt": "b.txt"}


def test_copy_and_move_modes(tmp_path):
    src = make_files(tmp_path / "src" / "sub", ["uno.txt"])
    out = tmp_path / "out"
    assert main(["run", str(tmp_path / "src"), "--mode", "copy", "--dest", str(out),
                 "--keep-structure", "--template", "<Name>_copia", "--yes", "-q"]) == 0
    assert (out / "sub" / "uno_copia.txt").read_text(encoding="utf-8") == "uno.txt"
    assert (src / "uno.txt").exists()
    assert main(["run", str(src), "--mode", "move", "--dest", str(tmp_path / "moved"),
                 "--template", "<Name>", "--yes", "-q"]) == 0
    assert not (src / "uno.txt").exists() and (tmp_path / "moved" / "uno.txt").exists()
    assert main(["undo", "--yes", "-q"]) == 0
    assert (src / "uno.txt").exists() and not (tmp_path / "moved").exists()


def test_timestamps_mode(tmp_path):
    folder = make_files(tmp_path / "f", ["a.txt"])
    code = main(["run", str(folder), "--mode", "timestamps", "--rule",
                 "timestamp:source=fixed;fixed=2001-02-03 04:05:06", "--yes", "-q"])
    assert code == 0
    import datetime
    assert (folder / "a.txt").stat().st_mtime == datetime.datetime(2001, 2, 3, 4, 5, 6).timestamp()


def test_usage_errors(tmp_path, capsys):
    assert main(["run", str(tmp_path)]) == 2                      # nessun metodo
    assert main(["run", str(tmp_path), "--mode", "copy", "-t", "x"]) == 2   # manca --dest
    assert main(["run", str(tmp_path), "--rule", "boh:x=1"]) == 2
    assert main(["methods"]) == 0 and "14. script" in capsys.readouterr().out
    assert main(["tags"]) == 0
