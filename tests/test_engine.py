from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from asterloom.explorer import analyze
from asterloom.model import ModelError, load_json, parse_world
from .helpers import shrine, simple


class EngineTests(unittest.TestCase):
    def test_shrine_has_replayable_shortest_softlock_witness(self):
        world = parse_world(shrine())
        report = analyze(world)
        self.assertTrue(report.complete)
        softlock = next(f for f in report.findings if f["code"] == "SOFTLOCK")
        self.assertEqual(softlock["witness"], ["find_key", "light_shrine"])
        state = world.initial
        for action in softlock["witness"]:
            state = world.step(state, next(q for q in world.quests if q.id == action))
            self.assertIsNotNone(state)
        self.assertEqual(world.describe(state), softlock["state"])
        # Independent recursive path enumeration checks the witness's losing state.
        def can_finish(current):
            if world.is_goal(current):
                return True
            for quest in world.quests:
                successor = world.step(current, quest)
                if successor is not None and can_finish(successor):
                    return True
            return False
        self.assertFalse(can_finish(state))
        self.assertTrue(can_finish(world.initial))

    def test_recovery_prevents_false_softlock(self):
        data = shrine()
        data["quests"].append({"id": "recover_key", "requires": {"completed": ["light_shrine"]},
                               "effects": {"items": {"silver_key": 1}}})
        report = analyze(parse_world(data))
        self.assertFalse(report.findings)

    def test_still_playable_side_branch_can_be_softlocked(self):
        data = shrine()
        data["quests"].append({"id": "read_poem", "requires": {"completed": ["light_shrine"]}})
        report = analyze(parse_world(data))
        finding = next(f for f in report.findings if f["code"] == "SOFTLOCK")
        self.assertEqual(finding["witness"], ["find_key", "light_shrine"])
        self.assertIn("read_poem", report.reachable_quests)

    def test_search_limit_never_claims_softlock_or_unreachability(self):
        report = analyze(parse_world(shrine()), max_states=2)
        self.assertFalse(report.complete)
        self.assertEqual([f["code"] for f in report.findings], ["SEARCH_LIMIT_REACHED"])
        self.assertEqual(report.to_dict()["status"], "inconclusive")
        self.assertTrue(all(n["can_reach_goal"] is None for n in report.to_dict()["graph"]["nodes"]))

    def test_ending_remains_observable_with_limit(self):
        data = simple(quests=[{"id": "finish"}, {"id": "side"}])
        report = analyze(parse_world(data), max_states=2)
        self.assertFalse(report.complete)
        self.assertTrue(report.to_dict()["goal_reachable"])

    def test_exact_limit_is_complete_when_no_new_state_is_needed(self):
        report = analyze(parse_world(simple()), max_states=2)
        self.assertTrue(report.complete)
        self.assertFalse(report.findings)

    def test_unreachable_goal_and_quest_are_reported(self):
        data = simple(quests=[{"id": "finish", "requires": {"flags": {"ready": True}}}], flags={"ready": False})
        report = analyze(parse_world(data))
        self.assertEqual({f["code"] for f in report.findings}, {"UNREACHABLE_QUEST", "GOAL_UNREACHABLE"})

    def test_circular_prerequisites_are_unreachable(self):
        data = simple(quests=[{"id": "a", "requires": {"completed": ["finish"]}},
                              {"id": "finish", "requires": {"completed": ["a"]}}])
        self.assertNotIn(0, analyze(parse_world(data)).winning)

    def test_multiple_goals_are_conjunctive(self):
        data = simple(quests=[{"id": "a"}, {"id": "b"}], goals=["a", "b"])
        report = analyze(parse_world(data))
        self.assertEqual(len(report.to_dict()["goal_witness"]), 2)
        self.assertEqual(len(report.states), 4)

    def test_boolean_flags_can_change_and_block_an_ending(self):
        data = simple(flags={"open": True}, quests=[
            {"id": "close", "effects": {"flags": {"open": False}}},
            {"id": "finish", "requires": {"flags": {"open": True}}},
        ])
        finding = next(f for f in analyze(parse_world(data)).findings if f["code"] == "SOFTLOCK")
        self.assertEqual(finding["witness"], ["close"])

    def test_inventory_effects_never_overflow_or_go_negative(self):
        data = simple(items={"key": {"initial": 0, "max": 1}}, quests=[
            {"id": "overfill", "effects": {"items": {"key": 2}}},
            {"id": "underflow", "effects": {"items": {"key": -1}}}, {"id": "finish"},
        ])
        report = analyze(parse_world(data))
        self.assertEqual(report.reachable_quests, {"finish"})
        self.assertEqual(len(report.states), 2)

    def test_commuting_quests_merge_into_one_state(self):
        data = simple(quests=[{"id": "a"}, {"id": "b"},
                              {"id": "finish", "requires": {"completed": ["a", "b"]}}])
        report = analyze(parse_world(data))
        self.assertEqual(len(report.states), 5)
        self.assertEqual(len(report.edges), 5)

    def test_declared_ending_is_terminal(self):
        data = simple(quests=[{"id": "finish"}, {"id": "epilogue", "requires": {"completed": ["finish"]}}])
        report = analyze(parse_world(data))
        self.assertNotIn("epilogue", report.reachable_quests)

    def test_input_document_is_not_mutated(self):
        data = shrine()
        original = deepcopy(data)
        analyze(parse_world(data))
        self.assertEqual(data, original)

    def test_rejects_ambiguous_or_unsupported_documents(self):
        cases = []
        data = shrine(); data["quests"][0]["repeatable"] = True; cases.append(data)
        data = shrine(); data["quests"][1]["requires"]["items"]["silver_key"] = True; cases.append(data)
        data = shrine(); data["flags"]["shrine_lit"] = 0; cases.append(data)
        data = shrine(); data["items"]["silver_key"]["initial"] = 2; cases.append(data)
        data = shrine(); data["quests"][1]["requires"]["completed"] = ["missing"]; cases.append(data)
        data = shrine(); data["quests"][1]["id"] = "find_key"; cases.append(data)
        data = shrine(); data["goals"] = ["missing"]; cases.append(data)
        data = shrine(); data["schema_version"] = "2.0"; cases.append(data)
        data = shrine(); data["quests"][0]["effects"]["items"]["missing"] = 1; cases.append(data)
        for index, data in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ModelError):
                parse_world(data)

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "world.json"
            path.write_text('{"title":"one","title":"two"}', encoding="utf-8")
            with self.assertRaisesRegex(ModelError, "Duplicate JSON key"):
                load_json(path)

    def test_deterministic_report(self):
        self.assertEqual(analyze(parse_world(shrine())).to_dict(), analyze(parse_world(shrine())).to_dict())


if __name__ == "__main__":
    unittest.main()
