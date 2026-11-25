"""D011-45: guarded canary re-plant workflows and plan-sourced vault pins."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WF_DIR = ROOT / "vault-staging/d011_45/.github/workflows"
PLANT_WF = WF_DIR / "canary-plant.yml"
KEYCHECK_WF = WF_DIR / "canary-keycheck.yml"
PLAN_PINS = ROOT / "manifests/plan_g2_pins.json"
EXPECTED_G2G3 = ROOT / "vault-staging/d011_37/pins/g2g3_pins.json"
MAKE_PINS = ROOT / "tools/make_vault_pins.py"

ENV_EXPECT = {
    "ORIG_RUN": "40182582903",
    "ORIG_ADDENDUM_SHA256": "53a573c15fd10fd871c3f1004803d0afc43880869c1c7eb224dd2466c6d8e8b5",
    "PLANT_PY_SHA256": "f67d03dccb2562e3a964ad938d83ec45ecd1bfea797950899379ea06cc5121f9",
    "RECIPIENT_SHA256": "d0603049caefb80a37bbc7c351fcc1e54e1d8437d5eb47a283cf6a58c8719b94",
    "ORIG_N_TRAIN": "40",
    "ORIG_N_HOLD": "35",
}


def _load_yaml(path: Path):
    try:
        import yaml
    except ImportError:
        return None
    return yaml.safe_load(path.read_text())


def _run_blocks(text: str) -> list[str]:
    return re.findall(r"^\s+run:\s*\|\s*\n((?:\s+.*\n)+)", text, re.MULTILINE)


@pytest.fixture(scope="module")
def plant_doc():
    doc = _load_yaml(PLANT_WF)
    if doc is None:
        pytest.skip("PyYAML unavailable")
    return doc


@pytest.fixture(scope="module")
def keycheck_doc():
    doc = _load_yaml(KEYCHECK_WF)
    if doc is None:
        pytest.skip("PyYAML unavailable")
    return doc


def test_canary_plant_name_and_filename(plant_doc):
    assert plant_doc["name"] == "canary-plant"
    assert PLANT_WF.name == "canary-plant.yml"


def test_canary_keycheck_filename(keycheck_doc):
    assert KEYCHECK_WF.name == "canary-keycheck.yml"


def test_run_attempt_guard_is_first_in_plant_guard(plant_doc):
    guard = plant_doc["jobs"]["plant"]["steps"][0]["run"]
    lines = [ln.strip() for ln in guard.splitlines() if ln.strip()]
    assert lines[1] == '[ "$GITHUB_RUN_ATTEMPT" = "1" ]'
    assert lines[0] == "set -euo pipefail"


def test_total_count_guard_present(plant_doc):
    guard = plant_doc["jobs"]["plant"]["steps"][0]["run"]
    assert '.total_count)" = "2"' in guard or ".total_count)" in guard
    assert "total_count" in guard


def test_plant_env_pins(plant_doc):
    env = plant_doc["env"]
    for k, v in ENV_EXPECT.items():
        assert env[k] == v


def test_keycheck_recipient_pin(keycheck_doc):
    assert keycheck_doc["env"]["RECIPIENT_SHA256"] == ENV_EXPECT["RECIPIENT_SHA256"]


def test_python3_isolated_plant_step(plant_doc):
    plant_run = plant_doc["jobs"]["plant"]["steps"][2]["run"]
    assert "python3 -I vault/vault-src/canary_plant.py > /dev/null" in plant_run


def test_every_run_block_has_set_euo_pipefail():
    for wf in (PLANT_WF, KEYCHECK_WF):
        for block in _run_blocks(wf.read_text()):
            assert block.lstrip().startswith("set -euo pipefail"), wf.name


def test_all_uses_pinned_by_sha():
    for wf in (PLANT_WF, KEYCHECK_WF):
        for m in re.finditer(r"uses:\s*(\S+)", wf.read_text()):
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", m.group(1)), (wf.name, m.group(1))


def test_upload_if_no_files_found_error(plant_doc):
    upload = next(s for s in plant_doc["jobs"]["plant"]["steps"] if "upload-artifact" in s.get("uses", ""))
    assert upload["with"]["if-no-files-found"] == "error"


def test_persist_continue_on_error_and_write_only_on_persist(plant_doc):
    persist = plant_doc["jobs"]["persist"]
    assert persist["continue-on-error"] is True
    assert persist["permissions"] == {"actions": "read", "contents": "write"}
    plant_perms = plant_doc["permissions"]
    assert plant_perms == {"actions": "read", "contents": "read"}
    assert "write" not in str(plant_doc["jobs"]["plant"].get("permissions", {}))


def test_no_seed_or_answer_leaks_in_plant():
    text = PLANT_WF.read_text()
    assert 'echo "$CANARY_SEED"' not in text
    assert "cat canary_answer.json" not in text


def test_keycheck_no_canary_seed(keycheck_doc):
    blob = json.dumps(keycheck_doc)
    assert "CANARY_SEED" not in blob


def test_actor_ref_guard_on_both_plant_jobs(plant_doc):
    guard = (
        "github.actor == 'oliversl1vka' && github.triggering_actor == 'oliversl1vka' "
        "&& github.ref == 'refs/heads/main'"
    )
    assert plant_doc["jobs"]["plant"]["if"] == guard
    assert plant_doc["jobs"]["persist"]["if"] == guard


def test_concurrency_group(plant_doc):
    assert plant_doc["concurrency"] == {"group": "canary-plant", "cancel-in-progress": False}


def test_mismatch_message_only(plant_doc):
    run = plant_doc["jobs"]["plant"]["steps"][2]["run"]
    assert 'echo "mismatch"' in run


def test_make_vault_pins_matches_plan_and_reference(tmp_path):
    out = tmp_path / "pins.json"
    subprocess.run(
        [sys.executable, str(MAKE_PINS), "--out", str(out), "--plan-pins", str(PLAN_PINS)],
        check=True,
        cwd=ROOT,
    )
    assert out.read_bytes() == EXPECTED_G2G3.read_bytes()
    plan_canary = json.loads(PLAN_PINS.read_text())["canary"]
    got_canary = json.loads(out.read_text())["canary"]
    assert got_canary == plan_canary


def test_make_vault_pins_refuses_missing_plant_run_id(tmp_path):
    bad = tmp_path / "bad_plan.json"
    plan = json.loads(PLAN_PINS.read_text())
    del plan["canary"]["plant_run_id"]
    bad.write_text(json.dumps(plan, sort_keys=True) + "\n")
    out = tmp_path / "out.json"
    r = subprocess.run(
        [sys.executable, str(MAKE_PINS), "--out", str(out), "--plan-pins", str(bad)],
        cwd=ROOT,
    )
    assert r.returncode != 0
