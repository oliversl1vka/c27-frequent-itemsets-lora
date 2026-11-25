"""Append-only hash-chained JSONL ledger for DEV/DEV2/TEST split usage."""
import argparse
import fcntl
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

_SPLITS = frozenset({"DEV", "DEV2", "TEST"})
_ZERO64 = "0" * 64


class LedgerRefusal(Exception):
    """Raised when a ledger record is refused (e.g. duplicate TEST question_id)."""


def default_path():
    p = os.environ.get("C27_DEVTEST_LEDGER")
    if p:
        return os.path.expanduser(p)
    return os.path.expanduser("~/c27_data/ledger/devtest_usage.jsonl")


def _canonical_entry_body(entry):
    return json.dumps(entry, sort_keys=True, separators=(",", ":"))


def _entry_sha256(entry_without_hash):
    return hashlib.sha256(_canonical_entry_body(entry_without_hash).encode("utf-8")).hexdigest()


def _ensure_ledger_file(path):
    d = os.path.dirname(path) or "."
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    if not os.path.isfile(path):
        open(path, "a").close()
        os.chmod(path, 0o600)
    else:
        os.chmod(path, 0o600)


def _read_all_lines(path):
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as f:
        return f.read().splitlines(keepends=True)


def _parse_entries(path):
    lines = _read_all_lines(path)
    entries = []
    for i, raw in enumerate(lines):
        if not raw.strip():
            return None, f"empty line at {i}"
        try:
            obj = json.loads(raw.decode("utf-8").rstrip("\n\r"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            return None, f"malformed json at line {i}: {e}"
        entries.append((raw, obj))
    return entries, None


def record(
    split,
    purpose,
    decision_id,
    n_cases,
    cases_sha256,
    code_sha256,
    question_id=None,
    path=None,
):
    split = split.upper() if isinstance(split, str) else split
    if split not in _SPLITS:
        raise ValueError(f"split must be one of {_SPLITS}, got {split!r}")
    if split == "TEST":
        if not question_id or not str(question_id).strip():
            raise ValueError("split TEST requires a non-empty question_id")
    path = path or default_path()
    _ensure_ledger_file(path)
    with open(path, "a+b") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0)
            existing = f.read().splitlines(keepends=True)
            seq = len([x for x in existing if x.strip()])
            prev_sha256 = _ZERO64
            if existing:
                for raw in reversed(existing):
                    if raw.strip():
                        prev_sha256 = hashlib.sha256(raw).hexdigest()
                        break
            if split == "TEST":
                for raw in existing:
                    if not raw.strip():
                        continue
                    try:
                        prior = json.loads(raw.decode("utf-8").rstrip("\n\r"))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        continue
                    if prior.get("split") == "TEST" and prior.get("question_id") == question_id:
                        raise LedgerRefusal(
                            f"TEST question_id already used: {question_id!r}"
                        )
            ts_utc = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            body = {
                "seq": seq,
                "ts_utc": ts_utc,
                "split": split,
                "purpose": purpose,
                "decision_id": decision_id,
                "n_cases": n_cases,
                "cases_sha256": cases_sha256,
                "code_sha256": code_sha256,
                "question_id": question_id,
                "prev_sha256": prev_sha256,
            }
            entry_sha256 = _entry_sha256(body)
            body["entry_sha256"] = entry_sha256
            line = _canonical_entry_body(body) + "\n"
            f.seek(0, os.SEEK_END)
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    os.chmod(path, 0o600)
    return body


def verify(path=None):
    path = path or default_path()
    if not os.path.isfile(path):
        return True, 0, None
    parsed, err = _parse_entries(path)
    if err:
        return False, 0, err
    prev_expected = _ZERO64
    for i, (raw, obj) in enumerate(parsed):
        if obj.get("seq") != i:
            return False, len(parsed), f"seq discontinuity at line {i}: expected {i}, got {obj.get('seq')}"
        if obj.get("prev_sha256") != prev_expected:
            return False, len(parsed), f"prev_sha256 mismatch at line {i}"
        if "entry_sha256" not in obj:
            return False, len(parsed), f"missing entry_sha256 at line {i}"
        stored = obj["entry_sha256"]
        body = {k: v for k, v in obj.items() if k != "entry_sha256"}
        if _entry_sha256(body) != stored:
            return False, len(parsed), f"entry_sha256 mismatch at line {i}"
        prev_expected = hashlib.sha256(raw).hexdigest()
    return True, len(parsed), None


def count(split, path=None):
    split = split.upper()
    return uses(split, path=path)


def uses(split, purpose=None, path=None):
    split = split.upper()
    path = path or default_path()
    if not os.path.isfile(path):
        return 0
    parsed, err = _parse_entries(path)
    if err:
        return 0
    n = 0
    for _, obj in parsed:
        if obj.get("split") != split:
            continue
        if purpose is not None and obj.get("purpose") != purpose:
            continue
        n += 1
    return n


def _cli_record(args):
    entry = record(
        args.split,
        args.purpose,
        args.decision_id,
        int(args.n_cases),
        args.cases_sha256,
        args.code_sha256,
        question_id=args.question_id or None,
        path=args.path or None,
    )
    print(entry["seq"])


def main(argv=None):
    p = argparse.ArgumentParser(description="DEV/TEST usage ledger")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    cp = sub.add_parser("count")
    cp.add_argument("split")
    cp.add_argument("--purpose", default=None)
    rp = sub.add_parser("record")
    rp.add_argument("split")
    rp.add_argument("purpose")
    rp.add_argument("decision_id")
    rp.add_argument("n_cases", type=int)
    rp.add_argument("cases_sha256")
    rp.add_argument("code_sha256")
    rp.add_argument("--question-id", default=None)
    rp.add_argument("--path", default=None)
    args = p.parse_args(argv)
    path = getattr(args, "path", None) or default_path()
    if args.cmd == "verify":
        ok, n, problem = verify(path)
        if not ok:
            print(problem or "verify failed", file=sys.stderr)
            sys.exit(1)
        print(n)
    elif args.cmd == "count":
        print(uses(args.split.upper(), purpose=args.purpose, path=path))
    elif args.cmd == "record":
        _cli_record(args)


if __name__ == "__main__":
    main()
