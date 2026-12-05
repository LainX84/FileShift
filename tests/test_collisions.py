"""Collisioni, catene, scambi, cartelle annidate, modalità ed esecuzione reale + undo."""
import os
import unicodedata
from datetime import datetime

import pytest
from conftest import make_files, read_tree

from fileshift.core import rollback
from fileshift.core.models import CASE_INSENSITIVE_FS, Operation, ScanOptions, Status
from fileshift.core.renamer import (
    analyze,
    apply_results,
    build_operations,
    execute,
    plan,
    validate_name,
)
from fileshift.core.rules import RuleChain, make_rule
from fileshift.core.scanner import scan, sort_items


def load(folder, **opts):
    res = scan([str(folder)], ScanOptions(**opts))
    sort_items(res.items)
    return res


def by_name(items):
    return {it.name: it for it in items}


def run_batch(folder, mapping=None, chain=None, mode="rename", dest="", keep=False, **scan_opts):
    res = load(folder, **scan_opts)
    if chain is not None:
        computed = chain.compute_full(res.items)
        names, stamps, errors = computed.names, computed.timestamps, computed.errors
    else:
        names, stamps, errors = [mapping.get(i.name, i.name) for i in res.items], None, None
    analyze(res.items, names, res.dir_entries, mode=mode, dest_dir=dest, keep_structure=keep,
            timestamps=stamps, item_errors=errors)
    ops = build_operations(res.items, mode)
    log = rollback.RollbackLog(mode=mode)
    result = execute(ops, log)
    log.finish(result)
    apply_results(res.items, result, res.dir_entries)
    return result, res


# ------------------------------------------------------------------ analisi
def test_duplicate_targets(tmp_path):
    res = load(make_files(tmp_path, ["a.txt", "b.txt", "c.txt"]))
    analyze(res.items, ["x.txt", "x.txt", "c.txt"], res.dir_entries)
    s = by_name(res.items)
    assert s["a.txt"].status == s["b.txt"].status == Status.COLLISION
    assert s["c.txt"].status == Status.UNCHANGED


def test_collision_with_filtered_file_on_disk(tmp_path):
    make_files(tmp_path, ["a.txt", "existing.txt"])
    res = load(tmp_path, include_pattern="a.*")
    analyze(res.items, ["existing.txt"], res.dir_entries)
    assert res.items[0].status == Status.COLLISION and "Esiste" in res.items[0].message


def test_cycle_is_ok(tmp_path):
    res = load(make_files(tmp_path, ["a.txt", "b.txt", "c.txt"]))
    stats = analyze(res.items, ["b.txt", "c.txt", "a.txt"], res.dir_entries)
    assert stats.to_rename == 3 and stats.collisions == 0


def test_collision_cascade_fixpoint(tmp_path):
    make_files(tmp_path, ["a.txt", "b.txt", "x.txt"])
    res = load(tmp_path, exclude_pattern="x.txt")
    analyze(res.items, ["b.txt", "x.txt"], res.dir_entries)
    s = by_name(res.items)
    assert s["b.txt"].status == Status.COLLISION and s["a.txt"].status == Status.COLLISION


def test_suffix_mode(tmp_path):
    res = load(make_files(tmp_path, ["a.txt", "b.txt", "c.txt"]))
    analyze(res.items, ["x.txt"] * 3, res.dir_entries, collision_mode="suffix")
    assert sorted(i.new_name for i in res.items) == ["x (2).txt", "x (3).txt", "x.txt"]


def test_invalid_names():
    assert validate_name("") and validate_name("a/b") and validate_name("x" * 300)
    assert validate_name("ok.txt") is None
    assert validate_name("a:b.txt", windows=True) and validate_name("CON.txt", windows=True)
    assert validate_name("fine. ", windows=True) and validate_name("a:b.txt", windows=False) is None
    assert validate_name("città 日本 🎉.txt") is None


def test_item_errors_become_invalid(tmp_path):
    res = load(make_files(tmp_path, ["a.txt"]))
    analyze(res.items, ["b.txt"], res.dir_entries, item_errors={0: "Script: boom"})
    assert res.items[0].status == Status.INVALID and "boom" in res.items[0].message


def test_plan_routes_via_temp_only_when_needed():
    ops = [Operation("rename", "/d", "a", "/d", "b"), Operation("rename", "/d", "b", "/d", "c"),
           Operation("rename", "/d", "x", "/d", "y")]
    [(_depth, direct, temp)] = plan(ops)
    assert [o.src_name for o in direct] == ["b", "x"]
    assert [o.src_name for o in temp] == ["a"]


# --------------------------------------------------------------- esecuzione
def test_swap_and_cycle_keep_contents(tmp_path):
    make_files(tmp_path, ["1.txt", "2.txt", "3.txt", "4.txt"])
    result, _ = run_batch(tmp_path, {"1.txt": "2.txt", "2.txt": "3.txt", "3.txt": "1.txt",
                                     "4.txt": "5.txt"})
    assert result.done == 4 and not result.errors
    assert read_tree(tmp_path) == {"2.txt": "1.txt", "3.txt": "2.txt", "1.txt": "3.txt",
                                   "5.txt": "4.txt"}
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".tmp")]


def test_case_only_rename(tmp_path):
    make_files(tmp_path, ["foto.JPG"])
    result, res = run_batch(tmp_path, {"foto.JPG": "foto.jpg"})
    assert result.done == 1 and os.listdir(tmp_path) == ["foto.jpg"]
    assert res.items[0].status == Status.DONE


def test_never_overwrites(tmp_path):
    make_files(tmp_path, ["a.txt", "b.txt"])
    result = execute([Operation("rename", str(tmp_path), "a.txt", str(tmp_path), "b.txt")])
    assert result.done == 0 and result.errors
    assert read_tree(tmp_path) == {"a.txt": "a.txt", "b.txt": "b.txt"}


def test_missing_source_reports_error(tmp_path):
    make_files(tmp_path, ["a.txt"])
    d = str(tmp_path)
    result = execute([Operation("rename", d, "nope.txt", d, "x.txt"),
                      Operation("rename", d, "a.txt", d, "b.txt")])
    assert result.done == 1 and len(result.errors) == 1


def test_cancel_during_temp_phase_restores(tmp_path):
    make_files(tmp_path, ["a.txt", "b.txt"])
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 1

    d = str(tmp_path)
    result = execute([Operation("rename", d, "a.txt", d, "b.txt"),
                      Operation("rename", d, "b.txt", d, "a.txt")], cancel=cancel)
    assert result.cancelled and result.done == 0
    assert read_tree(tmp_path) == {"a.txt": "a.txt", "b.txt": "b.txt"}


def test_nested_folders_renamed_bottom_up_with_files(tmp_path):
    make_files(tmp_path / "alpha" / "beta" / "gamma", ["f.txt"])
    make_files(tmp_path / "alpha", ["g.txt"])
    chain = RuleChain([make_rule("case", mode="upper")])
    result, res = run_batch(tmp_path, chain=chain, item_types="both")
    assert not result.errors and result.done == 5
    assert (tmp_path / "ALPHA" / "BETA" / "GAMMA" / "F.txt").read_text(encoding="utf-8") == "f.txt"
    paths = sorted(os.path.relpath(it.path, tmp_path) for it in res.items)
    assert paths == sorted(["ALPHA", os.path.join("ALPHA", "BETA"),
                            os.path.join("ALPHA", "BETA", "GAMMA"),
                            os.path.join("ALPHA", "BETA", "GAMMA", "F.txt"),
                            os.path.join("ALPHA", "G.txt")])
    rollback.undo(rollback.last_undoable())
    assert (tmp_path / "alpha" / "beta" / "gamma" / "f.txt").exists()


def test_folders_only(tmp_path):
    make_files(tmp_path / "uno", ["x.txt"])
    make_files(tmp_path / "due", ["y.txt"])
    chain = RuleChain([make_rule("renumber", placement="prefix", padding=2, separator=" ")])
    result, res = run_batch(tmp_path, chain=chain, item_types="folders")
    assert sorted(os.listdir(tmp_path)) == ["01 due", "02 uno"]
    assert all(it.is_dir for it in res.items)


def test_copy_mode_and_collision_with_source(tmp_path):
    src = make_files(tmp_path / "src", ["a.txt", "b.txt"])
    res = load(src)
    analyze(res.items, ["a.txt", "c.txt"], res.dir_entries, mode="copy")
    s = by_name(res.items)
    assert s["a.txt"].status == Status.COLLISION          # copia su sé stesso
    assert s["b.txt"].status == Status.OK
    out = tmp_path / "out"
    result, _ = run_batch(src, {"a.txt": "a1.txt"}, mode="copy", dest=str(out))
    assert sorted(os.listdir(out)) == ["a1.txt", "b.txt"] and sorted(os.listdir(src)) == ["a.txt", "b.txt"]
    log = rollback.last_undoable()
    assert log.copies == 2
    rollback.undo(log)
    assert not out.exists()


def test_move_with_structure_and_existing_target(tmp_path):
    src = make_files(tmp_path / "src" / "sub", ["a.txt", "b.txt"])
    dest = make_files(tmp_path / "dest" / "sub", ["b.txt"], content="già qui")
    res = load(tmp_path / "src")
    analyze(res.items, None, res.dir_entries, mode="move", dest_dir=str(tmp_path / "dest"),
            keep_structure=True)
    s = by_name(res.items)
    assert s["a.txt"].status == Status.OK and s["a.txt"].dest_dir == str(dest)
    assert s["b.txt"].status == Status.COLLISION
    result = execute(build_operations(res.items, "move"))
    assert result.done == 1 and not (src / "a.txt").exists()
    assert (dest / "b.txt").read_text(encoding="utf-8") == "già qui"


def test_timestamps_applied_and_undone(tmp_path):
    make_files(tmp_path, ["a.txt"])
    before = os.stat(tmp_path / "a.txt").st_mtime
    chain = RuleChain([make_rule("timestamp", source="fixed", fixed="2001-02-03 04:05:06"),
                       make_rule("newname", template="<Name>_x")])
    result, res = run_batch(tmp_path, chain=chain)
    target = datetime(2001, 2, 3, 4, 5, 6).timestamp()
    assert os.stat(tmp_path / "a_x.txt").st_mtime == target
    assert res.items[0].status == Status.DONE
    rollback.undo(rollback.last_undoable())
    assert os.stat(tmp_path / "a.txt").st_mtime == pytest.approx(before, abs=1)


def test_timestamps_only_mode(tmp_path):
    make_files(tmp_path, ["a.txt"])
    chain = RuleChain([make_rule("timestamp", source="fixed", fixed="2010-01-01 00:00:00")])
    result, res = run_batch(tmp_path, chain=chain, mode="timestamps")
    assert result.done == 1 and os.listdir(tmp_path) == ["a.txt"]
    assert os.stat(tmp_path / "a.txt").st_mtime == datetime(2010, 1, 1).timestamp()


def test_unicode_names_and_log(tmp_path):
    names = ["città.txt", "日本語.txt", "emoji 🎉.txt", unicodedata.normalize("NFD", "perché.txt")]
    make_files(tmp_path, names)
    chain = RuleChain([make_rule("insert", text="★ ")])
    result, _ = run_batch(tmp_path, chain=chain)
    assert result.done == 4 and not result.errors
    assert all(n.startswith("★ ") for n in os.listdir(tmp_path))
    raw = open(result.log_path, encoding="utf-8").read()
    assert "★ città.txt" in raw                       # UTF-8 leggibile, non \\u escape
    rollback.undo(rollback.last_undoable())
    assert sorted(unicodedata.normalize("NFC", n) for n in os.listdir(tmp_path)) == sorted(
        unicodedata.normalize("NFC", n) for n in names)


def test_undo_twice_is_refused(tmp_path):
    make_files(tmp_path, ["a.txt", "b.txt"])
    run_batch(tmp_path, {"a.txt": "b.txt", "b.txt": "a.txt"})
    log = rollback.last_undoable()
    rollback.undo(log)
    again = rollback.undo(rollback.load_log(log.path))
    assert again.errors and again.done == 0
    assert read_tree(tmp_path) == {"a.txt": "a.txt", "b.txt": "b.txt"}


def test_undo_skips_entries_restored_by_hand(tmp_path):
    make_files(tmp_path, ["a.txt", "c.txt"])
    run_batch(tmp_path, {"a.txt": "b.txt", "c.txt": "d.txt"})
    os.rename(tmp_path / "b.txt", tmp_path / "a.txt")          # ripristinato a mano
    result = rollback.undo(rollback.last_undoable())
    assert not result.errors
    assert sorted(os.listdir(tmp_path)) == ["a.txt", "c.txt"]


def test_interrupted_journal_recovery(tmp_path):
    make_files(tmp_path, ["a.txt", "b.txt"])
    log = rollback.RollbackLog()
    os.rename(tmp_path / "a.txt", tmp_path / "x.txt")
    log.record({"t": "mv", "src": str(tmp_path / "a.txt"), "dst": str(tmp_path / "x.txt")})
    log.close()
    [journal] = rollback.incomplete_journals()
    count, errors = rollback.recover_journal(journal, revert=True)
    assert count == 1 and not errors
    assert read_tree(tmp_path) == {"a.txt": "a.txt", "b.txt": "b.txt"}
    assert rollback.incomplete_journals() == []


def test_interrupted_journal_keep(tmp_path):
    make_files(tmp_path, ["a.txt"])
    log = rollback.RollbackLog()
    os.rename(tmp_path / "a.txt", tmp_path / "x.txt")
    log.record({"t": "mv", "src": str(tmp_path / "a.txt"), "dst": str(tmp_path / "x.txt")})
    log.close()
    rollback.recover_journal(rollback.incomplete_journals()[0], revert=False)
    saved = rollback.last_undoable()
    assert saved is not None and saved.count == 1
    rollback.undo(saved)
    assert read_tree(tmp_path) == {"a.txt": "a.txt"}


@pytest.mark.skipif(not CASE_INSENSITIVE_FS, reason="solo file system case-insensitive")
def test_case_insensitive_duplicates(tmp_path):
    res = load(make_files(tmp_path, ["a.txt", "b.txt"]))
    analyze(res.items, ["X.txt", "x.txt"], res.dir_entries)
    assert all(i.status == Status.COLLISION for i in res.items)
