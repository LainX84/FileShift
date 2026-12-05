"""Test di performance: 50.000+ elementi.

Le soglie sono volutamente larghe per non fallire su runner CI lenti; il tempo
reale viene stampato (``pytest -s -m perf``).
"""
import time

import pytest

from fileshift.core.models import FileItem, Status
from fileshift.core.renamer import analyze, build_operations, execute
from fileshift.core.rules import RuleChain, make_rule
from fileshift.core.scanner import scan

N = 50_000


def synthetic_items(n=N, per_dir=250):
    return [FileItem(f"/virtual/dir{i // per_dir:04d}", f"IMG_{i:06d} copia.JPG", 1000 + i,
                     1_700_000_000 + i) for i in range(n)]


def heavy_chain():
    return RuleChain([
        make_rule("replace", find=r"^IMG_(\d+)\s+copia$", replace=r"Foto-\1", match_mode="regex"),
        make_rule("case", mode="lower", apply_to="ext"),
        make_rule("insert", text="<Folder>_", position=0),
        make_rule("renumber", placement="suffix", padding=4, reset="folder"),
        make_rule("newname", template="<Current>_<Date:%Y%m%d>"),
    ])


@pytest.mark.perf
def test_compute_and_analyze_50k_in_memory():
    items = synthetic_items()
    t0 = time.perf_counter()
    names = heavy_chain().compute(items)
    t1 = time.perf_counter()
    # cartelle "virtuali": nessuna voce su disco, nessun controllo permessi
    entries = {it.directory: set() for it in items}
    stats = analyze(items, names, entries, check_permissions=False)
    t2 = time.perf_counter()
    print(f"\n compute 50k: {t1 - t0:.2f}s   analyze 50k: {t2 - t1:.2f}s")
    assert stats.to_rename == N and stats.collisions == 0
    assert items[0].new_name == "dir0000_Foto-000000_0001_" + \
        time.strftime("%Y%m%d", time.localtime(1_700_000_000)) + ".jpg"
    assert t1 - t0 < 20 and t2 - t1 < 10


@pytest.mark.perf
def test_collisions_detected_at_scale():
    items = synthetic_items(20_000)
    names = ["same.txt" if i % 1000 == 0 else it.name.lower() for i, it in enumerate(items)]
    entries = {it.directory: set() for it in items}
    stats = analyze(items, names, entries, check_permissions=False)
    assert stats.collisions == 0   # 1 solo "same.txt" per cartella (250 file/cartella)
    names = ["same.txt" if i % 2 == 0 else it.name for i, it in enumerate(items)]
    stats = analyze(items, names, entries, check_permissions=False)
    assert stats.collisions == 10_000


@pytest.mark.perf
def test_real_disk_scan_rename_undo(tmp_path):
    from fileshift.core import rollback

    n_dirs, per_dir = 20, 250          # 5.000 file reali
    for d in range(n_dirs):
        folder = tmp_path / f"cartella {d:02d}"
        folder.mkdir()
        for i in range(per_dir):
            (folder / f"{i + 1:02d}.webp").write_bytes(b"")
    t0 = time.perf_counter()
    res = scan([str(tmp_path)])
    t1 = time.perf_counter()
    assert len(res.items) == n_dirs * per_dir
    chain = RuleChain([make_rule("newname", template="<IncNrDir:001>")])
    names = chain.compute(res.items)
    analyze(res.items, names, res.dir_entries)
    ops = build_operations(res.items)
    log = rollback.RollbackLog()
    result = execute(ops, log)
    log.finish(result)
    t2 = time.perf_counter()
    assert result.done == len(ops) and not result.errors
    undo = rollback.undo(rollback.last_undoable())
    t3 = time.perf_counter()
    assert undo.done == len(ops)
    print(f"\n scan 5k: {t1 - t0:.2f}s  rename: {t2 - t1:.2f}s  undo: {t3 - t2:.2f}s")
    assert all(it.status in (Status.OK, Status.UNCHANGED) for it in res.items)


@pytest.mark.perf
def test_all_text_methods_50k():
    """Catena con tutti i metodi testuali: niente I/O sui metadati."""
    items = synthetic_items()
    chain = RuleChain([
        make_rule("newname", template="<Name>"), make_rule("case", mode="title"),
        make_rule("remove", position=0, count=0), make_rule("remove_pattern", pattern=" copia"),
        make_rule("replace", find="Img", replace="Foto"), make_rule("insert", text="<Dir>_"),
        make_rule("move", pattern=r"\d+", target="start"),
        make_rule("replace_list", pairs="_ -> -\n"), make_rule("trim", max_length=60),
        make_rule("renumber", mode="existing", padding=7), make_rule("swap", separator="-"),
    ])
    t0 = time.perf_counter()
    names = chain.compute(items)
    dt = time.perf_counter() - t0
    print(f"\n 11 metodi su 50k: {dt:.2f}s")
    assert len(names) == N and dt < 30
