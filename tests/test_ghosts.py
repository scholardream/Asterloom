"""Offline regressions for the engine experiment. No release download in CI."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmarks.ghosts import settlement_orders
from benchmarks.ghosts.replay import (
    FLAG, PATCH, REMARKS, guard_remarks, initial_save, migrations, read_observations, run,
)
from benchmarks.ghosts.review import SAMPLE, review


class GhostsTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.variants = self.report["variants"]

    def test_model_order_controls_serialization(self):
        orders = settlement_orders()
        self.assertEqual(orders, {"stuck": ["q15", "q14"], "finished": ["q14", "q15"]})
        original = initial_save(orders["stuck"]).decode()
        self.assertLess(original.index("Ghosts 15"), original.index("Ghosts 14"))
        self.assertEqual(original.replace(f'\ton complete\n\t\tclear "{FLAG}"\n', ""),
                         initial_save(orders["stuck"], prevent=True).decode())
        control = initial_save(["q14"]).decode().split("\nconditions\n", 1)[1]
        self.assertIn("Ghosts 14: active", control)
        self.assertNotIn(FLAG, control)
        self.assertNotIn("Ghosts 15", control)

    def test_policies_and_deadline_select_different_fixes(self):
        results = review(self.report)
        for policy, expected in (("preserve_finished", "active_only"), ("backfill_entry", "upstream")):
            eventual = {name for name, r in results.items() if r[policy]}
            immediate = {name for name in eventual if results[name]["quiet_first_departure"]}
            self.assertEqual(eventual, {expected, expected + "_guard"})
            self.assertEqual(immediate, {expected + "_guard"})

    def test_observed_migration_precedes_completion(self):
        row = self.variants["upstream"]["rows"]["stuck"]
        self.assertEqual([(s["entered"], s["done14"]) for s in row["states"]],
                         [(0, 0), (1, 0), (1, 1)])
        self.assertTrue(row["first_dialogue"])
        self.assertFalse(row["final_dialogue"])

    def test_verdict_does_not_trust_cached_labels(self):
        self.variants["prevention_only"]["policies"]["preserve_finished"] = True
        self.assertFalse(review(self.report)["prevention_only"]["preserve_finished"])

    def test_muting_everyone_is_not_a_fix(self):
        self.variants["active_only_guard"]["companion_dialogue"] = False
        self.assertFalse(any(review(self.report)["active_only_guard"].values()))

    def test_intermediate_regression_is_not_hidden_by_final_success(self):
        for fixture in ("finished", "marked"):
            with self.subTest(fixture=fixture):
                state = self.variants["active_only_guard"]["rows"][fixture]["states"][1]
                state["entered"] ^= 1
                self.assertFalse(review(self.report)["active_only_guard"]["preserve_finished"])
                state["entered"] ^= 1

    def test_reject_incomplete_or_unpaired_measurements(self):
        for field, bad_value in (("input_sha256", sha256(b"other pilot").hexdigest()),
                                 ("first_dialogue", 0), ("states", [])):
            with self.subTest(field=field):
                row = self.variants["upstream"]["rows"]["stuck"]
                original, row[field] = row[field], bad_value
                with self.assertRaises(ValueError):
                    review(self.report)
                row[field] = original
        del self.variants["upstream"]["rows"]["marked"]
        with self.assertRaises(ValueError):
            review(self.report)

    def test_bad_state_aborts_instead_of_passing(self):
        state = self.variants["upstream"]["rows"]["finished"]["states"][2]
        state["active14"] = 1
        with self.assertRaises(ValueError):
            review(self.report)

    def test_trace_requires_order_binary_values_and_one_end(self):
        expected = ["a", "b"]
        good = "OBS a 0\nOBS b 1\nASTERLOOM_END\n"
        self.assertEqual(read_observations(good, expected), {"a": 0, "b": 1})
        for bad in (good[:-5], good.replace("b 1", "a 1"), good.replace("b 1", "b 2"),
                    good + "ASTERLOOM_END\n", "OBS a 0\n" + good):
            with self.subTest(output=bad), self.assertRaises(ValueError):
                read_observations(bad, expected)

    def test_guards_are_local_to_the_named_mission(self):
        other = 'mission "Other"\n\tto offer\n\t\thas "X"\n'
        encounter = f'mission "{REMARKS}"\n\tto offer\n\t\thas "Y"\n'
        source = other + "\n" + encounter + "\n" + other
        result = guard_remarks(source)
        condition = '\t\tnot "Successors: Ghosts 15: done"\n'
        self.assertEqual(result.count(condition), 1)
        self.assertEqual(result.replace(condition, ""), source)
        self.assertTrue(result.startswith(other) and result.endswith(other))
        block = encounter.replace(REMARKS, PATCH)
        options = migrations(other + "\n" + block + "\n" + other)
        self.assertEqual(options["upstream"], block)
        self.assertEqual(options["active_only"].replace('\t\thas "Successors: Ghosts 14: active"\n', ""), block)

    def test_no_execution_for_wrong_release(self):
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "bad.zip"
            out = Path(folder) / "run"
            archive.write_bytes(b"wrong build")
            with self.assertRaisesRegex(ValueError, "original"):
                run(archive, archive, out)
            self.assertFalse(out.exists())
