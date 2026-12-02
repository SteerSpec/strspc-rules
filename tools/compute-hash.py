#!/usr/bin/env python3
"""Compute and update Blake3 hashes for SteerSpec entity JSON files.

Usage:
  python3 tools/compute-hash.py [--check] [FILE...]

If no files are given, processes all rules/core/*.json files.
Sets rule_set.hash to "blake3:<hex>" computed over canonical JSON
(sorted keys, minified) with the hash field set to null.
Refuses a file with a number not written as decimal digits only (RSTHSH-008).

With --check, writes nothing: exits 1 when a file holds such a number or a
stored hash that is not the computed one. If no files are given, it also
reads rules/core/realm.json, which has numbers and no rule_set.
"""

import json
import sys
from pathlib import Path

from hash_util import compute_hash, load_file


def process_file(path: Path) -> bool:
    """Compute and update hash in a single entity file. Returns True if changed."""
    data = load_file(path)

    if "rule_set" not in data:
        print(f"  {path.name}: skipped (no rule_set)")
        return False

    new_hash = compute_hash(data)
    old_hash = data.get("rule_set", {}).get("hash")

    if old_hash == new_hash:
        print(f"  {path.name}: unchanged ({new_hash[:20]}...)")
        return False

    data["rule_set"]["hash"] = new_hash
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"  {path.name}: {new_hash[:20]}...")
    return True


def check_file(path: Path) -> bool:
    """Read a file and compare its stored hash, writing nothing. Returns True when it complies."""
    try:
        data = load_file(path)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return False

    if "rule_set" not in data:
        return True

    stored_hash = data["rule_set"].get("hash")
    computed_hash = compute_hash(data)
    if stored_hash != computed_hash:
        print(f"error: {path}: stored hash {stored_hash} is not the computed {computed_hash}", file=sys.stderr)
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    check = "--check" in args
    paths = [a for a in args if a != "--check"]

    if paths:
        files = [Path(p) for p in paths]
    else:
        root = Path(__file__).parent.parent / "rules" / "core"
        files = sorted(f for f in root.glob("*.json") if f.name != "realm.json")
        if check and (root / "realm.json").exists():
            files.append(root / "realm.json")

    if not files:
        print("No JSON files found.", file=sys.stderr)
        return 1

    if check:
        failed = [path for path in files if not check_file(path)]
        print(f"Checked {len(files)} file(s), {len(failed)} failed.")
        return 1 if failed else 0

    changed = 0
    for path in files:
        try:
            if process_file(path):
                changed += 1
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1

    print(f"\nProcessed {len(files)} file(s), {changed} updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
