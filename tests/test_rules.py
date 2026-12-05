"""Catena di metodi: JSON, validazione dei campi e casi limite."""
import json

import pytest

from fileshift.core.models import FileItem
from fileshift.core.rules import CHAIN_FORMAT, RuleChain, RuleError, make_rule


def test_chain_accepts_plain_list_and_bom(tmp_path):
    rules = [{"type": "replace", "find": "a", "replace": "b"}, {"type": "renumber", "padding": 2}]
    assert len(RuleChain.from_json(json.dumps(rules))) == 2
    path = tmp_path / "chain.json"
    data = {"format": CHAIN_FORMAT, "version": 1, "rules": rules}
    path.write_text(json.dumps(data), encoding="utf-8-sig")       # BOM di Blocco note
    chain = RuleChain.load(str(path))
    assert chain.compute([FileItem("/d", "a.txt")]) == ["01_b.txt"]


def test_chain_rejects_bad_input():
    with pytest.raises(RuleError):
        RuleChain.from_json("{non json")
    with pytest.raises(RuleError):
        RuleChain.from_dict({"format": "altro", "rules": []})
    with pytest.raises(RuleError):
        RuleChain.from_dict({"rules": [{"type": "renumber", "padding": "tanti"}]})


def test_make_rule_rejects_unknown_fields():
    with pytest.raises(RuleError):
        make_rule("replace", fnd="typo")
    with pytest.raises(RuleError):
        make_rule("boh")


def test_missing_fields_take_defaults():
    chain = RuleChain.from_dict({"rules": [{"type": "insert", "text": "X"}]})
    assert chain.rules[0].where == "start"
    assert chain.compute([FileItem("/d", "a.txt")]) == ["Xa.txt"]
