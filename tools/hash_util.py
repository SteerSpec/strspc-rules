"""Shared Blake3 hashing utilities for SteerSpec entity JSON files."""

import json
import re
from pathlib import Path

import blake3 as _blake3

_DIGITS_ONLY = re.compile(r"[0-9]+")


class NumberFormError(ValueError):
    """A number is not written as decimal digits only (RSTHSH-008)."""

    def __init__(self, written: str):
        super().__init__(
            f"number {written} is not written as decimal digits only, with no sign, fraction or exponent (RSTHSH-008)"
        )


def _parse_int(written: str) -> int:
    if not _DIGITS_ONLY.fullmatch(written):
        raise NumberFormError(written)
    return int(written)


def _refuse_number(written: str):
    raise NumberFormError(written)


def loads(text: str):
    """Parse the JSON of an Entity file or a Realm manifest.

    Refuses a number not written as decimal digits only (RSTHSH-008). The check reads each
    number as written: json.loads turns -0 into 0 before a check on the value can see it.
    """
    return json.loads(text, parse_int=_parse_int, parse_float=_refuse_number, parse_constant=_refuse_number)


def load_file(path: Path):
    """Read and parse an Entity file or a Realm manifest; see loads."""
    try:
        return loads(path.read_text(encoding="utf-8"))
    except NumberFormError as e:
        raise ValueError(f"{path}: {e}") from e


def _refuse_number_values(value) -> None:
    """Refuse a float or a negative integer anywhere in already-parsed data."""
    if isinstance(value, dict):
        for item in value.values():
            _refuse_number_values(item)
    elif isinstance(value, list):
        for item in value:
            _refuse_number_values(item)
    elif isinstance(value, bool):
        return
    elif isinstance(value, float) or (isinstance(value, int) and value < 0):
        raise NumberFormError(repr(value))


def _null_rule_hash(entity: dict) -> None:
    """Recursively null out rule_set.hash on an entity and all sub_entities."""
    rule_set = entity.get("rule_set")
    if isinstance(rule_set, dict) and "hash" in rule_set:
        rule_set["hash"] = None
    for sub in entity.get("sub_entities", []):
        if isinstance(sub, dict):
            _null_rule_hash(sub)


def canonical_json(data: dict) -> bytes:
    """Serialize to canonical JSON: sorted keys, no whitespace, hash nulled.

    Parsed data no longer shows how a number was written, so a file is read with loads or
    load_file. This check on the values catches data that was parsed another way.
    """
    _refuse_number_values(data)
    obj = json.loads(json.dumps(data, sort_keys=True))
    _null_rule_hash(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def compute_hash(data: dict) -> str:
    """Compute Blake3 hash of canonical JSON."""
    return "blake3:" + _blake3.blake3(canonical_json(data)).hexdigest()
