import importlib.util
from pathlib import Path
import pytest

P = Path(__file__).resolve().parents[2] / "audit" / "d050" / "d50_assemble_reviews.py"

def _m():
    s = importlib.util.spec_from_file_location("d50asm", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def test_parse_requires_all_12_verbatim():
    m = _m()
    txt = "\n".join(f"{f} distinct" for f in m.R5)
    assert m.parse_oliver(txt + "\n# c\n") == {f: "distinct" for f in m.R5}
    with pytest.raises(SystemExit):
        m.parse_oliver("\n".join(f"{f} distinct" for f in m.R5[:11]))
    with pytest.raises(SystemExit):
        m.parse_oliver(txt + "\n" + m.R5[0] + " unsure")
    with pytest.raises(SystemExit):
        m.parse_oliver(txt.replace("distinct", "ok", 1))

def test_assemble_keeps_sonnet_entries_unchanged():
    m = _m()
    son = {"packet_sha256": "p", "reviews": [{"family_hash": "71e373fcd5568ff5", "reviewer": "sonnet-5.5", "verdict": "unsure", "x": 1}]}
    d = m.assemble(son, {f: "distinct" for f in m.R5}, "p")
    assert d["reviews"][0] == son["reviews"][0]
    assert len(d["reviews"]) == 13
    with pytest.raises(SystemExit):
        m.assemble(son, {f: "distinct" for f in m.R5}, "q")
