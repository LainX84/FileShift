from conftest import make_files

from fileshift.core.models import ScanOptions, split_name
from fileshift.core.scanner import natural_key, scan, sort_items


def tree(tmp_path):
    make_files(tmp_path, ["a.jpg", "b.PNG", "c.txt", ".hidden.jpg"])
    make_files(tmp_path / "sub", ["d.jpg", "e.tmp"])
    make_files(tmp_path / "sub" / "deep", ["f.jpg"])
    return tmp_path


def names(res):
    return sorted(i.name for i in res.items)


def test_recursive_default(tmp_path):
    res = scan([str(tree(tmp_path))])
    assert names(res) == ["a.jpg", "b.PNG", "c.txt", "d.jpg", "e.tmp", "f.jpg"]
    assert not res.cancelled and not res.errors


def test_non_recursive(tmp_path):
    res = scan([str(tree(tmp_path))], ScanOptions(recursive=False))
    assert names(res) == ["a.jpg", "b.PNG", "c.txt"]


def test_extension_filter_case_insensitive(tmp_path):
    res = scan([str(tree(tmp_path))], ScanOptions(extensions=("jpg", ".png")))
    assert names(res) == ["a.jpg", "b.PNG", "d.jpg", "f.jpg"]


def test_include_exclude_patterns(tmp_path):
    res = scan([str(tree(tmp_path))], ScanOptions(include_pattern="*.jpg;*.tmp",
                                                  exclude_pattern="d*"))
    assert names(res) == ["a.jpg", "e.tmp", "f.jpg"]


def test_hidden_files(tmp_path):
    res = scan([str(tree(tmp_path))], ScanOptions(include_hidden=True))
    assert ".hidden.jpg" in names(res)


def test_dir_entries_include_filtered_files(tmp_path):
    res = scan([str(tree(tmp_path))], ScanOptions(extensions=("jpg",)))
    entries = res.dir_entries[str(tmp_path)]
    assert any(e.lower() == "c.txt" for e in entries)   # filtrato ma presente su disco


def test_known_paths_avoid_duplicates(tmp_path):
    tree(tmp_path)
    known: set[str] = set()
    first = scan([str(tmp_path)], known_paths=known)
    second = scan([str(tmp_path)], known_paths=known)
    assert len(first.items) == 6 and len(second.items) == 0


def test_single_files_and_cancel(tmp_path):
    tree(tmp_path)
    res = scan([str(tmp_path / "a.jpg")])
    assert names(res) == ["a.jpg"]
    res = scan([str(tmp_path)], cancel=lambda: True)
    assert res.cancelled


def test_natural_sort(tmp_path):
    make_files(tmp_path, ["10.webp", "2.webp", "1.webp"])
    res = scan([str(tmp_path)])
    sort_items(res.items)
    assert [i.name for i in res.items] == ["1.webp", "2.webp", "10.webp"]
    assert natural_key("file2") < natural_key("file10")


def test_split_name():
    assert split_name("a.tar.gz") == ("a.tar", "gz")
    assert split_name(".bashrc") == (".bashrc", "")
    assert split_name("noext") == ("noext", "")
    assert split_name("trailing.") == ("trailing", "")


def test_folders_and_both(tmp_path):
    tree(tmp_path)
    folders = scan([str(tmp_path)], ScanOptions(item_types="folders"))
    assert sorted(i.name for i in folders.items) == ["deep", "sub"]
    assert all(i.is_dir and i.root == str(tmp_path) for i in folders.items)
    both = scan([str(tmp_path)], ScanOptions(item_types="both", extensions=("jpg",)))
    assert sorted(i.name for i in both.items) == ["a.jpg", "d.jpg", "deep", "f.jpg", "sub"]


def test_split_name_folders():
    assert split_name("Vol.1", is_dir=True) == ("Vol.1", "")


def test_unicode_paths(tmp_path):
    make_files(tmp_path / "Città 日本", ["è 🎉.txt"])
    res = scan([str(tmp_path)])
    assert [i.name for i in res.items] == ["è 🎉.txt"]
