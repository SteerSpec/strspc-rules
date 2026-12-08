"""Tests for the config schema of tools/build-schema.py.

Needs the packages of requirements.txt, as build-schema.py does.
Run: python3 -m unittest discover -s tools/tests -t tools
"""

import contextlib
import importlib.util
import io
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

TOOLS = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("build_schema", TOOLS / "build-schema.py")
build_schema = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_schema)


def rules(prefix: str, *bodies: str) -> list[dict]:
    return [{"id": f"{prefix}-{n:03d}", "body": body} for n, body in enumerate(bodies, 1)]


COVERAGE = ("SPCFG", "SPCFGCOV")

COVERAGE_RULES = rules(
    "SPCFGCOV",
    "IS an entry in the `coverage` array of the `refs` object in config.yaml.",
    "MUST have an `entities` property holding an array of at least one Entity Unique Identifier.",
    "MUST have a `files` property holding an array of at least one file pattern.",
    "MAY have a `states` property holding an array of at least one rule lifecycle state code.",
    "Each Rule in a state that `states` names, owned by an Entity in `entities` or by an Entity it contains at "
    "any depth, MUST be cited in at least one file that a pattern in `files` matches.",
    "An absent `states` IS equivalent to the state codes D, P and I.",
    "A citation in an Entity file or a Realm manifest MUST NOT count toward a coverage entry.",
    "Each Entity Unique Identifier in `entities` MUST name an Entity of a local Realm that is a rule source "
    "(SPCFG-005), or of one of its sub-realms.",
)


EVALUATOR = ("SPCFG", "SPCFGEVAL")
TRIAGE = ("SPCFG", "SPCFGTRIAGE")

EVALUATOR_RULES = rules(
    "SPCFGEVAL",
    "IS the `evaluator` object in config.yaml.",
    "MUST have a `provider` property of type string or null.",
    "MAY have a `model` property of type string.",
    "MAY have a `triage` property holding a triage object.",
)

TRIAGE_RULES = rules(
    "SPCFGTRIAGE",
    "IS the `triage` object of the `evaluator` object in config.yaml.",
    "MUST have a `provider` property of type string.",
    "MAY have a `model` property of type string.",
    "MAY have a `threshold` property of type number, at least 0 and at most 1.",
)


def base_rules() -> dict:
    return {
        ("SPCFG", None): rules(
            "SPCFG",
            "MAY declare an `evaluate_on` array of rule lifecycle state codes restricting which rules are evaluated.",
        ),
        ("SPCFG", "SPCFGSRC"): rules(
            "SPCFGSRC",
            "MUST have a `source` property of type string.",
            "MUST have a `scope` property with allowed values: global, local.",
        ),
        ("SPCFG", "SPCFGFAIL"): rules(
            "SPCFGFAIL",
            "Each item MUST be a valid rule lifecycle state code: Draft (D), Abandoned (A), Published (P), "
            "Implemented (I), Retired (R), Terminated (T).",
        ),
        ("ENT", "ENTUQID"): rules(
            "ENTUQID",
            "MUST have a length of at least 3 and at most 18 characters.",
            "IS a string of letters or numbers only.",
        ),
    }


def build(rules_by_entity: dict) -> dict:
    with contextlib.redirect_stdout(io.StringIO()):
        return build_schema.build_config_schema(rules_by_entity)


def with_coverage(coverage_rules: list[dict] = COVERAGE_RULES) -> dict:
    return build({**base_rules(), COVERAGE: coverage_rules})


def config(**sections) -> dict:
    return {"rules": [{"source": "./rules", "scope": "global"}], **sections}


def entry(**overrides) -> dict:
    item = {"entities": ["README", "CLAIM", "BRAND"], "files": [".claude/agents/*.md"]}
    item.update(overrides)
    return {key: value for key, value in item.items() if value is not None}


def refs(*entries: dict) -> dict:
    return config(refs={"coverage": list(entries)})


def with_triage(evaluator_rules: list[dict] = EVALUATOR_RULES, triage_rules: list[dict] | None = TRIAGE_RULES) -> dict:
    rules_by_entity = {**base_rules(), EVALUATOR: evaluator_rules}
    if triage_rules is not None:
        rules_by_entity[TRIAGE] = triage_rules
    return build(rules_by_entity)


def triage(*drop: str, **overrides) -> dict:
    item = {"provider": "first", "model": "first-1", "threshold": 0.2}
    item.update(overrides)
    return config(evaluator={"provider": "claude", "triage": {k: v for k, v in item.items() if k not in drop}})


class CoverageSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = with_coverage()
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def accepts(self, instance: dict) -> None:
        self.assertEqual([e.message for e in self.validator.iter_errors(instance)], [])

    def rejects(self, instance: dict) -> None:
        self.assertNotEqual(list(self.validator.iter_errors(instance)), [])

    def test_accepts_the_example_of_the_issue(self):
        self.accepts(refs(entry()))

    def test_accepts_states(self):
        self.accepts(refs(entry(states=["D", "P", "I"])))

    def test_accepts_several_entries(self):
        self.accepts(refs(entry(), entry(entities=["SPCFG"], files=["docs/**"])))

    def test_accepts_a_config_with_no_refs(self):
        self.accepts(config())

    def test_refs_is_not_required(self):
        self.assertEqual(self.schema["required"], ["rules"])

    def test_rejects_an_unknown_key_in_refs(self):
        self.rejects(config(refs={"coverage": [entry()], "strict": True}))

    def test_rejects_an_unknown_key_in_an_entry(self):
        self.rejects(refs(entry(exclude=["x.md"])))

    def test_rejects_an_entry_with_no_entities(self):
        self.rejects(refs(entry(entities=None)))

    def test_rejects_an_entry_with_no_files(self):
        self.rejects(refs(entry(files=None)))

    def test_rejects_empty_entities(self):
        self.rejects(refs(entry(entities=[])))

    def test_rejects_empty_files(self):
        self.rejects(refs(entry(files=[])))

    def test_rejects_an_empty_coverage(self):
        self.rejects(config(refs={"coverage": []}))

    def test_rejects_an_unknown_state_code(self):
        self.rejects(refs(entry(states=["X"])))

    def test_rejects_empty_states(self):
        self.rejects(refs(entry(states=[])))

    def test_accepts_an_entry_with_no_states(self):
        self.assertNotIn("states", entry())
        self.accepts(refs(entry()))

    def test_rejects_an_entity_id_the_entity_schema_rejects(self):
        for bad in ("AB", "CLAIM-009", "A" * 19):
            with self.subTest(bad=bad):
                self.rejects(refs(entry(entities=[bad])))

    def test_rejects_a_file_pattern_that_is_not_a_string(self):
        self.rejects(refs(entry(files=[1])))

    def test_entry_shape(self):
        item = self.schema["properties"]["refs"]["properties"]["coverage"]["items"]
        self.assertEqual(item["required"], ["entities", "files"])
        self.assertEqual(sorted(item["properties"]), ["entities", "files", "states"])
        self.assertIs(item["additionalProperties"], False)
        self.assertIs(self.schema["properties"]["refs"]["additionalProperties"], False)

    def test_states_share_the_items_of_fail_on(self):
        item = self.schema["properties"]["refs"]["properties"]["coverage"]["items"]
        self.assertEqual(item["properties"]["states"]["items"], self.schema["properties"]["fail_on"]["items"])

    def test_entities_take_the_entity_id_constraints(self):
        item = self.schema["properties"]["refs"]["properties"]["coverage"]["items"]
        self.assertEqual(
            item["properties"]["entities"]["items"],
            {"type": "string", "minLength": 3, "maxLength": 18, "pattern": "^[a-zA-Z0-9]+$"},
        )


class CoverageGenerationTest(unittest.TestCase):
    def test_no_coverage_rules_means_no_refs_section(self):
        schema = build(base_rules())
        self.assertNotIn("refs", schema["properties"])
        self.assertNotEqual(list(Draft202012Validator(schema).iter_errors(refs(entry()))), [])

    def test_coverage_rules_with_no_property_fail(self):
        with self.assertRaises(RuntimeError):
            with_coverage(COVERAGE_RULES[:1])

    def test_an_unknown_kind_of_array_item_fails(self):
        unknown = rules("SPCFGCOV", "MUST have a `files` property holding an array of at least one widget.")
        with self.assertRaises(RuntimeError):
            with_coverage(unknown)

    def test_entity_ids_with_no_constraints_fail(self):
        rules_by_entity = {**base_rules(), COVERAGE: COVERAGE_RULES}
        del rules_by_entity[("ENT", "ENTUQID")]
        with self.assertRaises(RuntimeError):
            build(rules_by_entity)

    def test_an_array_without_at_least_one_may_be_empty(self):
        loose = [dict(r) for r in COVERAGE_RULES]
        loose[3]["body"] = "MAY have a `states` property holding an array of rule lifecycle state codes."
        states = with_coverage(loose)["properties"]["refs"]["properties"]["coverage"]["items"]["properties"]["states"]
        self.assertNotIn("minItems", states)

    def test_a_string_property_keeps_its_type(self):
        schema = build(base_rules())
        self.assertEqual(schema["properties"]["rules"]["items"]["properties"]["source"], {"type": "string"})


class TriageSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = with_triage()
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def accepts(self, instance: dict) -> None:
        self.assertEqual([e.message for e in self.validator.iter_errors(instance)], [])

    def rejects(self, instance: dict) -> None:
        self.assertNotEqual(list(self.validator.iter_errors(instance)), [])

    def test_accepts_a_full_triage(self):
        self.accepts(triage())

    def test_accepts_a_triage_with_a_provider_only(self):
        self.accepts(triage("model", "threshold"))

    def test_accepts_an_evaluator_with_no_triage(self):
        self.accepts(config(evaluator={"provider": "claude"}))

    def test_accepts_the_bounds_of_the_threshold(self):
        self.accepts(triage(threshold=0))
        self.accepts(triage(threshold=1))

    def test_rejects_a_triage_with_no_provider(self):
        self.rejects(triage("provider"))

    def test_rejects_a_null_provider(self):
        self.rejects(triage(provider=None))

    def test_rejects_an_unknown_key(self):
        self.rejects(triage(endpoint="https://example.org"))

    def test_rejects_a_threshold_out_of_bounds(self):
        self.rejects(triage(threshold=-0.1))
        self.rejects(triage(threshold=1.1))

    def test_rejects_a_threshold_that_is_not_a_number(self):
        self.rejects(triage(threshold="0.2"))
        self.rejects(triage(threshold=True))

    def test_rejects_a_triage_that_is_not_an_object(self):
        self.rejects(config(evaluator={"provider": "claude", "triage": "first"}))

    def test_rejects_a_triage_outside_the_evaluator(self):
        self.rejects(config(triage={"provider": "first"}))

    def test_triage_shape(self):
        shape = self.schema["properties"]["evaluator"]["properties"]["triage"]
        self.assertEqual(shape["type"], "object")
        self.assertIs(shape["additionalProperties"], False)
        self.assertEqual(shape["required"], ["provider"])
        self.assertEqual(shape["properties"]["provider"], {"type": "string"})
        self.assertEqual(shape["properties"]["threshold"], {"type": "number", "minimum": 0, "maximum": 1})


class TriageGenerationTest(unittest.TestCase):
    def test_triage_rules_with_no_property_of_the_evaluator_fail(self):
        with self.assertRaises(RuntimeError):
            with_triage(evaluator_rules=EVALUATOR_RULES[:3])

    def test_triage_rules_with_no_property_of_their_own_or_of_the_evaluator_fail(self):
        with self.assertRaises(RuntimeError):
            with_triage(evaluator_rules=EVALUATOR_RULES[:3], triage_rules=TRIAGE_RULES[:1])

    def test_a_triage_property_with_no_triage_rules_fails(self):
        with self.assertRaises(RuntimeError):
            with_triage(triage_rules=None)

    def test_triage_rules_that_declare_no_property_fail(self):
        with self.assertRaises(RuntimeError):
            with_triage(triage_rules=TRIAGE_RULES[:1])

    def test_an_object_no_rules_describe_fails(self):
        unknown = [
            *EVALUATOR_RULES,
            {"id": "SPCFGEVAL-005", "body": "MAY have a `widget` property holding a widget object."},
        ]
        with self.assertRaises(RuntimeError):
            with_triage(evaluator_rules=unknown)

    def test_a_number_without_bounds_has_none(self):
        loose = [dict(r) for r in TRIAGE_RULES]
        loose[3]["body"] = "MAY have a `threshold` property of type number."
        schema = with_triage(triage_rules=loose)
        threshold = schema["properties"]["evaluator"]["properties"]["triage"]["properties"]["threshold"]
        self.assertEqual(threshold, {"type": "number"})

    def test_a_decimal_bound_is_kept(self):
        loose = [dict(r) for r in TRIAGE_RULES]
        loose[3]["body"] = "MAY have a `threshold` property of type number, at least 0.5 and at most 1."
        schema = with_triage(triage_rules=loose)
        threshold = schema["properties"]["evaluator"]["properties"]["triage"]["properties"]["threshold"]
        self.assertEqual(threshold, {"type": "number", "minimum": 0.5, "maximum": 1})


class CoreConfigSchemaTest(unittest.TestCase):
    """The schema built from the rules of dev.steerspec.core themselves."""

    @classmethod
    def setUpClass(cls):
        with contextlib.redirect_stdout(io.StringIO()):
            files = build_schema.load_core_files()
            cls.schema = build_schema.build_config_schema(build_schema.collect_rules_by_entity(files))
        cls.validator = Draft202012Validator(cls.schema)

    def test_accepts_the_example_of_the_issue(self):
        self.assertEqual([e.message for e in self.validator.iter_errors(refs(entry(states=["D", "P", "I"])))], [])

    def test_rejects_an_unknown_key_in_an_entry(self):
        self.assertNotEqual(list(self.validator.iter_errors(refs(entry(exclude=["x.md"])))), [])

    def test_rejects_empty_states(self):
        # SPCFGCOV-004: `states` holds at least one state code.
        self.assertNotEqual(list(self.validator.iter_errors(refs(entry(states=[])))), [])

    def test_accepts_an_entry_with_no_states(self):
        # SPCFGCOV-006: an absent `states` stands for D, P and I.
        self.assertNotIn("states", entry())
        self.assertEqual([e.message for e in self.validator.iter_errors(refs(entry()))], [])

    def test_accepts_the_configuration_of_this_repository(self):
        # .strspc/config.yaml, as a mapping.
        own = config(evaluator={"provider": "claude"}, cache={"ttl": "24h"}, fail_on=["I"])
        self.assertEqual([e.message for e in self.validator.iter_errors(own)], [])

    def test_accepts_a_triage(self):
        # SPCFGEVAL-006 and SPCFGTRIAGE-002 to SPCFGTRIAGE-004.
        self.assertEqual([e.message for e in self.validator.iter_errors(triage())], [])

    def test_rejects_a_triage_with_no_provider(self):
        # SPCFGTRIAGE-002: `provider` is required and is a string.
        self.assertNotEqual(list(self.validator.iter_errors(triage("provider"))), [])
        self.assertNotEqual(list(self.validator.iter_errors(triage(provider=None))), [])

    def test_rejects_a_threshold_out_of_bounds(self):
        # SPCFGTRIAGE-004: at least 0 and at most 1.
        self.assertNotEqual(list(self.validator.iter_errors(triage(threshold=1.5))), [])

    def test_rejects_an_unknown_key_in_a_triage(self):
        self.assertNotEqual(list(self.validator.iter_errors(triage(endpoint="https://example.org"))), [])

    def test_keeps_the_sections_it_had(self):
        self.assertLessEqual({"rules", "evaluator", "cache", "fail_on", "evaluate_on"}, set(self.schema["properties"]))


if __name__ == "__main__":
    unittest.main()
