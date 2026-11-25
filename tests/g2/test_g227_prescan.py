"""D011-27 B4: g2_prescan summarise / merge unit tests (no Hub data)."""
import json
import os
import subprocess
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
PY = "/workspace/.venv-test/bin/python"


def _import_prescan():
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_prescan as m

    return m


@pytest.fixture()
def prescan():
    return _import_prescan()


def _base_rec(**kw):
    d = {
        "id12": "abc123def456",
        "side": "H",
        "family": "famA",
        "status": "ok",
        "elapsed": 1.0,
        "reader_fail": 0,
        "rc_checked": 1,
        "rc_short": 0,
        "rc_class_checked": {"csv": 1},
        "rc_class_unchecked": {},
        "rc_path_class": ["csv"],
        "reader_outcomes": {"w2": 1},
        "reader_log": [[{"reader": "w2", "applicable": True, "outcome": "ok", "covered_by": None}]],
    }
    d.update(kw)
    return d


def test_issue_kinds_each(prescan):
    ps = prescan
    assert ps.record_issue_kinds(_base_rec()) == []
    assert "reader_fail" in ps.record_issue_kinds(_base_rec(reader_fail=2))
    assert "rc_short" in ps.record_issue_kinds(_base_rec(rc_short=1))
    assert "status" in ps.record_issue_kinds(_base_rec(status="timeout"))
    assert "rc_unchecked" in ps.record_issue_kinds(_base_rec(rc_class_unchecked={"zip": 1}))


def test_issue_entries_bad_readers(prescan):
    log = [
        [
            {"reader": "tbl", "applicable": True, "outcome": "exc:ValueError", "covered_by": "tol"},
            {"reader": "tol", "applicable": True, "outcome": "ok", "covered_by": None},
        ]
    ]
    rec = _base_rec(reader_fail=1, reader_log=log)
    issues = prescan.issue_entries_for_record(rec)
    assert len(issues) == 1
    assert issues[0]["kind"] == "reader_fail"
    assert issues[0]["bad_readers"]["tbl"] == "exc:ValueError"
    assert issues[0]["covered"]["tbl"] == "tol"


def test_trainside_family_drop(prescan):
    trainside = {"tf1", "tf2"}
    recs = [
        _base_rec(id12="a1", side="T", family="tf1", status="ok"),
        _base_rec(id12="a2", side="T", family="tf1", reader_fail=1),
        _base_rec(id12="b1", side="T", family="tf2", status="ok"),
    ]
    dropped = prescan.trainside_dropped_families(recs, trainside)
    by_fam = {d["family"]: d["reasons"] for d in dropped}
    assert "tf1" in by_fam
    assert "reader_fail" in by_fam["tf1"]
    assert "tf2" not in by_fam


def test_summarize_counts_and_issues(prescan):
    recs = [
        _base_rec(id12="h1", side="H"),
        _base_rec(id12="t1", side="T", status="timeout"),
    ]
    summary = prescan.summarize_records(recs, [], 0.5, "det5", {"g2_det5.py": "x"}, {"tf1"})
    assert summary["counts_by_side"]["H"]["ok"] == 1
    assert summary["counts_by_side"]["T"]["timeout"] == 1
    kinds = {i["kind"] for i in summary["issues"]}
    assert "status" in kinds


def test_forbidden_keys_guard(prescan):
    with pytest.raises(ValueError):
        prescan.assert_record_safe({"id12": "x", "rows": []})


def test_merge_disagree_and_clean_line(prescan, tmp_path):
    ps = prescan

    def write_run(name, issues, deferred=None, rec=None):
        d = tmp_path / name
        d.mkdir(exist_ok=True)
        os.chmod(d, 0o700)
        if rec is None:
            rec = _base_rec(id12="same00000001", reader_fail=0)
        with open(d / "records.jsonl", "w") as f:
            f.write(json.dumps(rec) + "\n")
        summ = {
            "engine": name,
            "issues": issues,
            "deferred": deferred or [],
        }
        with open(d / "summary.json", "w") as f:
            json.dump(summ, f)

    write_run("det5", [])
    write_run("v4", [])
    merged = ps.merge_prescan(str(tmp_path / "det5"), str(tmp_path / "v4"))
    assert merged["clean"] is True
    assert merged["status_line"] == "PRESCAN_CLEAN"

    write_run("det5", [], deferred=[{"id12": "d1", "side": "H"}])
    write_run("v4", [])
    merged = ps.merge_prescan(str(tmp_path / "det5"), str(tmp_path / "v4"))
    assert merged["clean"] is False
    assert "deferred_hold=1" in merged["status_line"]

    write_run("det5", [{"id12": "x", "side": "H", "family": "f", "kind": "status", "classes": ["timeout"]}])
    write_run("v4", [])
    merged = ps.merge_prescan(str(tmp_path / "det5"), str(tmp_path / "v4"))
    assert "PRESCAN_ISSUES" in merged["status_line"]

    write_run("det5", [])
    write_run("v4", [])
    # disagree on reader_fail flag
    det_dir = tmp_path / "det5"
    v4_dir = tmp_path / "v4"
    with open(det_dir / "records.jsonl", "w") as f:
        f.write(json.dumps(_base_rec(id12="z1", reader_fail=0)) + "\n")
    with open(v4_dir / "records.jsonl", "w") as f:
        f.write(json.dumps(_base_rec(id12="z1", reader_fail=2)) + "\n")
    merged = ps.merge_prescan(str(det_dir), str(v4_dir))
    assert len(merged["disagree"]) == 1
    assert merged["disagree"][0]["id12"] == "z1"


def test_combined_issues_engines_tag(prescan, tmp_path):
    ps = prescan
    for name in ("det5", "v4"):
        d = tmp_path / name
        d.mkdir()
        iss = {
            "id12": "i1",
            "side": "H",
            "family": "f",
            "kind": "reader_fail",
            "classes": [],
            "bad_readers": {},
            "covered": {},
        }
        with open(d / "records.jsonl", "w") as f:
            f.write(json.dumps(_base_rec()) + "\n")
        with open(d / "summary.json", "w") as f:
            json.dump({"issues": [iss], "deferred": []}, f)
    merged = ps.merge_prescan(str(tmp_path / "det5"), str(tmp_path / "v4"))
    assert merged["combined_issues"][0]["engines"] == ["det5", "verify4"]


def test_refuse_nonempty_outdir(prescan, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "x").write_text("y")
    with pytest.raises(SystemExit) as exc:
        prescan.refuse_nonempty_outdir(str(out))
    assert exc.value.code == 2


def test_cli_merge_prints_line(prescan, tmp_path):
    for name in ("d5", "v4"):
        d = tmp_path / name
        d.mkdir()
        with open(d / "records.jsonl", "w") as f:
            f.write(json.dumps(_base_rec()) + "\n")
        with open(d / "summary.json", "w") as f:
            json.dump({"issues": [], "deferred": []}, f)
    out_json = tmp_path / "merged.json"
    proc = subprocess.run(
        [
            PY,
            os.path.join(G2, "g2_prescan.py"),
            "--merge",
            str(tmp_path / "d5"),
            str(tmp_path / "v4"),
            "--out",
            str(out_json),
        ],
        capture_output=True,
        text=True,
        cwd=G2,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == "PRESCAN_CLEAN"
    assert out_json.is_file()
