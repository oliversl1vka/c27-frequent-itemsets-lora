"""Cross-check canon A (g2g3_canon) vs independent canon B (g2g3_canon_b) on fixtures (D011-39 #11)."""
import hashlib, os, random, sys
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "src", "g2"))
import g2g3_canon as A  # noqa: E402
import g2g3_canon_b as B  # noqa: E402


def _sha(i):
    return hashlib.sha256(f"fx{i}".encode()).hexdigest()


def _fixtures():
    rng = random.Random(39)
    out = []
    vocab = ["Vitamin C", "zinc ", "ZINC", "Magnesium  Citrate", "É", "e\u0301", "ﬁber", "  ", "", None, "Ca", "b12", "iron"]
    for i in range(300):
        if i % 2:
            cols = [f"Col {k}" for k in range(rng.randint(2, 6))]
            table = [{c: rng.choice(vocab + [str(rng.randint(0, 5))]) for c in cols} for _ in range(rng.randint(5, 20))]
            out.append({"surface": "attribute", "columns": cols, "table": table, "sha256": _sha(i), "family_id": f"f{i}", "source_type": "open"})
        else:
            rows = [[rng.choice(vocab) for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(5, 20))]
            if all(not [x for x in r if x and x.strip()] for r in rows):
                rows[0] = ["a", "b", "c"]
            out.append({"surface": "transaction", "rows": rows, "sha256": _sha(i), "family_id": f"f{i}", "source_type": "dsld"})
    return out


def test_canon_versions_match():
    assert A.CANON_VERSION == B.VERSION


def test_a_b_agree_on_fixtures():
    n = 0
    for case in _fixtures():
        try:
            ra = A.case_record(case)
        except ValueError:
            try:
                B.case_record_b(case)
            except ValueError:
                continue
            raise AssertionError("A refused, B accepted")
        rb = B.case_record_b(case)
        assert B.disagreements(ra, rb) == [], B.disagreements(ra, rb)
        n += 1
    assert n >= 250


def test_b_detects_tamper():
    case = _fixtures()[1]
    ra = A.case_record(case)
    case2 = dict(case, table=[dict(r) for r in case["table"]])
    c0 = case2["columns"][0]
    case2["table"][0][c0] = "tampered value"
    assert B.disagreements(ra, B.case_record_b(case2))


def test_renamed_columns_same_vch_tv():
    case = _fixtures()[1]
    ren = {c: c + " renamed" for c in case["columns"]}
    case2 = dict(case, columns=[ren[c] for c in case["columns"]], table=[{ren[k]: v for k, v in r.items()} for r in case["table"]])
    b1, b2 = B.case_record_b(case), B.case_record_b(case2)
    assert b1["vch"] == b2["vch"] and b1["tv"] == b2["tv"] and b1["ch"] != b2["ch"]


def test_a_b_agree_on_generator_cases():
    sys.path.insert(0, os.path.join(REPO, "src"))
    from c27.gen import make_case
    n = 0
    for seed in range(60):
        for sf in ("attribute", "transaction"):
            c = make_case(seed, surface=sf)
            c = dict(c, sha256=_sha(f"g{seed}{sf}"), family_id=f"g{seed}", source_type="open")
            assert B.disagreements(A.case_record(c), B.case_record_b(c)) == []
            n += 1
    assert n == 120
