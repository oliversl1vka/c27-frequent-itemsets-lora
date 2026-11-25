"""Unit tests for g2_consensus (provisional marker + research consensus)."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "g2"))
import g2_consensus as C

from test_g226_gate import _build_run


def test_write_consensus_refuses_without_record(tmp_path):
    g2 = tmp_path / "empty"
    g2.mkdir()
    with pytest.raises(RuntimeError):
        C.write_consensus(str(g2))


def test_consensus_round_trip(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / "rt")
    path = C.write_consensus(str(g2))
    assert path.endswith(C.CONS)
    assert C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


def test_tampered_marker_breaks_consensus(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / "tam")
    C.write_consensus(str(g2))
    marker = g2 / C.PROV
    marker.write_text(marker.read_text() + "x")
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)
