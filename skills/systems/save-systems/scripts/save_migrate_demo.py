#!/usr/bin/env python3
"""Reference implementation of a versioned save file: migration chain, atomic write, checksum.

File layout (JSON envelope):
  {
    "format": "gamecraft-save",
    "version": 3,                      # schema version of "data"
    "checksum": "sha256:<hex>",        # over canonical JSON of {"version", "data"}
    "data": { ... game state ... }
  }

Commands:
  demo  --dir DIR    write a sample v1 save, load it (migrates v1 -> v3), save atomically,
                     corrupt the main file, and show the loader falling back to the .bak copy
  load  FILE         load and validate a save, migrating if older; prints the data
  check FILE         validate only; exit 0 if the file is intact and loadable
  self-test          run built-in tests in a temporary directory

The checksum detects accidental corruption (truncated writes, bad sectors, sync bugs).
It is NOT tamper protection: anything the game can compute, a player can recompute.
Standard library only (Python 3.9+).
"""
import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional

FORMAT = "gamecraft-save"
CURRENT_VERSION = 3


class SaveError(Exception):
    pass


# ---------------------------------------------------------------- migrations
# One function per step. Each takes data at version N and returns data at N+1.
# Never edit a shipped migration; add a new one and bump CURRENT_VERSION.

def _v1_to_v2(d: Dict[str, Any]) -> Dict[str, Any]:
    # v1 stored a flat "hp"; v2 groups player stats and adds max_hp.
    d = copy.deepcopy(d)
    hp = d.pop("hp", 100)
    d["player"] = {"hp": hp, "max_hp": max(hp, 100), "pos": d.pop("pos", [0, 0])}
    return d


def _v2_to_v3(d: Dict[str, Any]) -> Dict[str, Any]:
    # v2 stored inventory as a list of names; v3 stores stacks with item ids and counts.
    d = copy.deepcopy(d)
    counts: Dict[str, int] = {}
    for name in d.pop("inventory", []):
        item_id = name.strip().lower().replace(" ", "_")
        counts[item_id] = counts.get(item_id, 0) + 1
    d["inventory"] = [{"id": k, "count": v} for k, v in sorted(counts.items())]
    d.setdefault("settings", {"difficulty": "normal"})
    return d


MIGRATIONS: Dict[int, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    1: _v1_to_v2,
    2: _v2_to_v3,
}


def migrate(version: int, data: Dict[str, Any], log: Optional[List[str]] = None) -> Dict[str, Any]:
    if version > CURRENT_VERSION:
        raise SaveError("save is version %d, newer than this build (%d); refusing to load"
                        % (version, CURRENT_VERSION))
    while version < CURRENT_VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise SaveError("no migration from version %d" % version)
        data = step(data)
        if log is not None:
            log.append("migrated v%d -> v%d" % (version, version + 1))
        version += 1
    return data


# ---------------------------------------------------------------- checksum

def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def checksum(version: int, data: Dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonical({"version": version, "data": data})).hexdigest()


# ---------------------------------------------------------------- write / read

def atomic_write_bytes(path: str, payload: bytes) -> None:
    """Write to a temp file in the same folder, fsync, keep the old file as .bak, then rename."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".save", dir=folder)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())          # data is on disk before the rename
        if os.path.exists(path):
            os.replace(path, path + ".bak")  # previous good save becomes the fallback
        os.replace(tmp, path)              # atomic on POSIX and on Windows (same volume)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    if hasattr(os, "O_DIRECTORY"):         # POSIX: persist the rename itself
        dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)


def write_save(path: str, data: Dict[str, Any]) -> None:
    envelope = {
        "format": FORMAT,
        "version": CURRENT_VERSION,
        "checksum": checksum(CURRENT_VERSION, data),
        "data": data,
    }
    atomic_write_bytes(path, json.dumps(envelope, indent=2, sort_keys=True).encode("utf-8"))


def read_one(path: str, log: Optional[List[str]] = None) -> Dict[str, Any]:
    try:
        with open(path, "rb") as fh:
            env = json.loads(fh.read().decode("utf-8"))
    except FileNotFoundError:
        raise SaveError("%s: missing" % path)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SaveError("%s: not valid JSON (%s)" % (path, exc))
    if not isinstance(env, dict) or env.get("format") != FORMAT:
        raise SaveError("%s: not a %s file" % (path, FORMAT))
    version, data, stored = env.get("version"), env.get("data"), env.get("checksum")
    if not isinstance(version, int) or not isinstance(data, dict):
        raise SaveError("%s: envelope missing version or data" % path)
    if stored != checksum(version, data):
        raise SaveError("%s: checksum mismatch (file corrupted)" % path)
    return migrate(version, data, log)


def load_save(path: str, log: Optional[List[str]] = None) -> Dict[str, Any]:
    """Try the main file, then the .bak. Raise SaveError only if both are unusable."""
    errors = []
    for candidate in (path, path + ".bak"):
        try:
            data = read_one(candidate, log)
            if candidate != path and log is not None:
                log.append("main save unusable, recovered from %s" % os.path.basename(candidate))
            return data
        except SaveError as exc:
            errors.append(str(exc))
    raise SaveError("; ".join(errors))


# ---------------------------------------------------------------- commands

SAMPLE_V1 = {"hp": 72, "pos": [14, 3], "inventory": ["Potion", "Potion", "Iron Sword"]}


def write_legacy_v1(path: str) -> None:
    env = {"format": FORMAT, "version": 1, "checksum": checksum(1, SAMPLE_V1), "data": SAMPLE_V1}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(env, fh, indent=2)


def cmd_demo(folder: str) -> int:
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "slot1.save")
    for p in (path, path + ".bak"):
        if os.path.exists(p):
            os.unlink(p)
    write_legacy_v1(path)
    print("1. wrote sample v1 save:", path)
    log: List[str] = []
    data = load_save(path, log)
    for line in log:
        print("   " + line)
    print("2. loaded and migrated to v%d:" % CURRENT_VERSION)
    print("   " + json.dumps(data, sort_keys=True))
    data["player"]["hp"] -= 10
    write_save(path, data)
    print("3. saved atomically (old file kept as slot1.save.bak)")
    data["player"]["hp"] -= 5
    write_save(path, data)
    print("4. saved again, player hp now", data["player"]["hp"])
    with open(path, "r+b") as fh:          # simulate a torn write / bit rot
        fh.seek(-20, os.SEEK_END)
        fh.write(b"\x00\x00\x00")
    print("5. corrupted the main file on purpose")
    log = []
    recovered = load_save(path, log)
    for line in log:
        print("   " + line)
    print("6. recovered player hp:", recovered["player"]["hp"], "(one save older, nothing lost but 1 step)")
    return 0


def cmd_load(path: str, check_only: bool) -> int:
    log: List[str] = []
    try:
        data = load_save(path, log)
    except SaveError as exc:
        print("error:", exc, file=sys.stderr)
        return 1
    for line in log:
        print(line)
    if check_only:
        print("ok")
    else:
        print(json.dumps(data, indent=2, sort_keys=True))
    return 0


def self_test() -> int:
    results = []

    def check(name: str, ok: bool):
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + name)

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "s.save")
        write_legacy_v1(path)
        d = load_save(path)
        check("v1 migrates to v3 shape", d["player"]["hp"] == 72 and
              {"id": "potion", "count": 2} in d["inventory"] and "settings" in d)
        write_save(path, d)
        check("round trip is lossless", load_save(path) == d)
        check("no temp files left behind", not [f for f in os.listdir(tmp) if f.startswith(".tmp-")])
        d2 = copy.deepcopy(d)
        d2["player"]["hp"] = 1
        write_save(path, d2)
        with open(path, "r+b") as fh:
            fh.truncate(30)
        check("truncated main falls back to .bak", load_save(path) == d)
        with open(path + ".bak", "w") as fh:
            fh.write("{}")
        try:
            load_save(path)
            check("both broken raises SaveError", False)
        except SaveError:
            check("both broken raises SaveError", True)
        env = {"format": FORMAT, "version": 99, "checksum": checksum(99, {}), "data": {}}
        with open(path, "w") as fh:
            json.dump(env, fh)
        os.unlink(path + ".bak")
        try:
            load_save(path)
            check("newer-version save is refused", False)
        except SaveError as exc:
            check("newer-version save is refused", "newer" in str(exc))
        tampered = {"format": FORMAT, "version": 3, "checksum": checksum(3, d), "data": dict(d, extra=1)}
        with open(path, "w") as fh:
            json.dump(tampered, fh)
        try:
            read_one(path)
            check("edited data fails checksum", False)
        except SaveError:
            check("edited data fails checksum", True)
    ok = all(results)
    print("all tests passed" if ok else "tests failed")
    return 0 if ok else 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Versioned save files: migration chain, atomic write, checksum, .bak fallback.")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("demo", help="run the walkthrough in a folder")
    p.add_argument("--dir", required=True, help="folder to write demo saves into")
    p = sub.add_parser("load", help="load, validate and migrate a save; print its data")
    p.add_argument("file")
    p = sub.add_parser("check", help="validate a save; exit 0 if loadable")
    p.add_argument("file")
    sub.add_parser("self-test", help="run built-in tests")
    args = ap.parse_args(argv)
    if args.cmd == "demo":
        return cmd_demo(args.dir)
    if args.cmd in ("load", "check"):
        return cmd_load(args.file, args.cmd == "check")
    if args.cmd == "self-test":
        return self_test()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
