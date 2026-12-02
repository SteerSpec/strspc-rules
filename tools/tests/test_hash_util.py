"""Tests for tools/hash_util.py. Run: python3 -m unittest discover -s tools/tests -t tools"""

import json
import tempfile
import unittest
from pathlib import Path

from hash_util import NumberFormError, canonical_json, compute_hash, load_file, loads

CORE_DIR = Path(__file__).resolve().parents[2] / "rules" / "core"


class LoadsTest(unittest.TestCase):
    def test_digits_only_is_read(self):
        self.assertEqual(loads('{"a":10,"b":[0,{"c":7}]}'), {"a": 10, "b": [0, {"c": 7}]})

    def test_refuses_a_number_not_written_as_digits_only(self):
        for written in ("10.0", "1e1", "1E1", "-0", "-1", "-0.0", "NaN", "Infinity", "-Infinity"):
            with self.subTest(written=written):
                with self.assertRaises(NumberFormError) as cm:
                    loads('{"a":[{"b":' + written + "}]}")
                self.assertIn("RSTHSH-008", str(cm.exception))
                self.assertIn(written, str(cm.exception))

    def test_a_number_inside_a_string_is_text(self):
        self.assertEqual(loads('{"a":"-0 and 1e1"}'), {"a": "-0 and 1e1"})


class LoadFileTest(unittest.TestCase):
    def test_error_names_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "X.json"
            path.write_text('{"rule_set":{"hash":null},"rules":[{"revision":1e1}]}', encoding="utf-8")
            with self.assertRaises(ValueError) as cm:
                load_file(path)
        self.assertIn("X.json", str(cm.exception))
        self.assertIn("RSTHSH-008", str(cm.exception))

    def test_every_core_file_is_read_and_keeps_its_hash(self):
        files = sorted(f for f in CORE_DIR.glob("*.json") if f.name != "realm.json")
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                data = load_file(path)
                self.assertEqual(data, json.loads(path.read_text(encoding="utf-8")))
                self.assertEqual(compute_hash(data), data["rule_set"]["hash"])
        load_file(CORE_DIR / "realm.json")


class CanonicalJsonTest(unittest.TestCase):
    def test_integer_keeps_its_digits(self):
        self.assertEqual(canonical_json({"b": 10, "a": 0}), b'{"a":0,"b":10}')

    def test_refuses_a_float_or_a_negative_integer_in_parsed_data(self):
        for value in (10.0, -1, float("nan"), [{"x": 1.5}]):
            with self.subTest(value=value), self.assertRaises(NumberFormError):
                canonical_json({"a": value})

    def test_booleans_and_null_are_not_numbers(self):
        self.assertEqual(canonical_json({"a": True, "b": False, "c": None}), b'{"a":true,"b":false,"c":null}')

    def test_hash_is_nulled_before_hashing(self):
        one = {"rule_set": {"hash": "blake3:aa"}, "rules": []}
        two = {"rule_set": {"hash": None}, "rules": []}
        self.assertEqual(compute_hash(one), compute_hash(two))


if __name__ == "__main__":
    unittest.main()
