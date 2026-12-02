"""Tests for the --check mode of tools/compute-hash.py. Run: python3 -m unittest discover -s tools/tests -t tools"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

from hash_util import compute_hash

TOOLS = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("compute_hash_script", TOOLS / "compute-hash.py")
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)


def run(*args: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = script.main(list(args))
    return code, err.getvalue()


def entity(revision: str = "0") -> str:
    return '{"entity":{"id":"X"},"rule_set":{"hash":null},"rules":[{"id":"X-001","revision":' + revision + "}]}"


class CheckModeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "X.json"

    def write_with_hash(self) -> None:
        data = json.loads(entity())
        data["rule_set"]["hash"] = compute_hash(data)
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_core_passes(self):
        self.assertEqual(run("--check")[0], 0)

    def test_matching_hash_passes_and_writes_nothing(self):
        self.write_with_hash()
        before = self.path.read_bytes()
        self.assertEqual(run("--check", str(self.path))[0], 0)
        self.assertEqual(self.path.read_bytes(), before)

    def test_wrong_hash_fails_and_writes_nothing(self):
        self.path.write_text(entity(), encoding="utf-8")
        before = self.path.read_bytes()
        code, err = run("--check", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("stored hash", err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_wrong_hash_on_a_contained_entity_fails(self):
        # The hash of X takes the hash of XSUB as null, so only XSUB's own comparison shows it.
        sub = {"entity": {"id": "XSUB", "parent": "X"}, "rule_set": {"hash": "blake3:" + "0" * 64}, "rules": []}
        data = json.loads(entity())
        data["sub_entities"] = [sub]
        data["rule_set"]["hash"] = compute_hash(data)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        code, err = run("--check", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("XSUB: stored hash", err)
        sub["rule_set"]["hash"] = compute_hash(sub)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(run("--check", str(self.path))[0], 0)

    def test_number_not_written_as_digits_only_fails(self):
        # -0 has the value and the hash of 0, so only the spelling shows it.
        self.write_with_hash()
        text = self.path.read_text(encoding="utf-8").replace('"revision": 0', '"revision": -0')
        self.assertIn("-0", text)
        self.path.write_text(text, encoding="utf-8")
        code, err = run("--check", str(self.path))
        self.assertEqual(code, 1)
        self.assertIn("RSTHSH-008", err)

    def test_file_with_no_rule_set_is_checked_for_numbers_only(self):
        self.path.write_text('{"realm":{"id":"x","n":1}}', encoding="utf-8")
        self.assertEqual(run("--check", str(self.path))[0], 0)
        self.path.write_text('{"realm":{"id":"x","n":1e1}}', encoding="utf-8")
        self.assertEqual(run("--check", str(self.path))[0], 1)


if __name__ == "__main__":
    unittest.main()
