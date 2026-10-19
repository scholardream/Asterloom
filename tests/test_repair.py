from copy import deepcopy
import unittest

from asterloom.repair import PatchError, fingerprint, make_proposal, verify_patch
from .helpers import shrine, simple

PATH = "/quests/1/effects/items/silver_key"


class RepairTests(unittest.TestCase):
    def proposal(self, document=None, value=0, path=PATH):
        return make_proposal(document or shrine(), [{"op": "replace", "path": path, "value": value}])

    def test_valid_repair_removes_softlock_and_keeps_input_unchanged(self):
        data = shrine()
        original = deepcopy(data)
        result = verify_patch(data, self.proposal(data), allowed_paths=[PATH])
        self.assertEqual(data, original)
        self.assertFalse(result.after.findings)
        self.assertTrue(result.before.reachable_quests <= result.after.reachable_quests)
        self.assertEqual(result.document["goals"], data["goals"])

    def test_stale_proposal_is_rejected(self):
        proposal = self.proposal()
        data = shrine(); data["title"] = "Changed after planning"
        with self.assertRaisesRegex(PatchError, "Stale"):
            verify_patch(data, proposal, allowed_paths=[PATH])

    def test_scope_is_exact_not_a_prefix(self):
        with self.assertRaises(PatchError):
            verify_patch(shrine(), self.proposal(), allowed_paths=["/quests/1"])
        with self.assertRaisesRegex(PatchError, "outside"):
            verify_patch(shrine(), self.proposal(), allowed_paths=["/quests/2/effects/items/silver_key"])

    def test_goal_rewriting_is_rejected(self):
        proposal = self.proposal(path="/goals/0", value="find_key")
        with self.assertRaisesRegex(PatchError, "Unsupported patch path"):
            verify_patch(shrine(), proposal, allowed_paths=["/goals/0"])

    def test_delete_add_noop_wrong_type_and_duplicate_edits_are_rejected(self):
        proposals = []
        for operation in (
            {"op": "remove", "path": PATH, "value": 0},
            {"op": "add", "path": PATH, "value": 0},
            {"op": "replace", "path": PATH, "value": -1},
            {"op": "replace", "path": PATH, "value": False},
            {"op": "replace", "path": PATH, "value": 0, "extra": "ignored?"},
        ):
            proposals.append(make_proposal(shrine(), [operation]))
        proposals.append(make_proposal(shrine(), []))
        proposals.append(make_proposal(shrine(), self.proposal()["patch"] * 2))
        for proposal in proposals:
            with self.subTest(proposal=proposal), self.assertRaises(PatchError):
                verify_patch(shrine(), proposal, allowed_paths=[PATH])

    def test_no_scope_is_rejected(self):
        with self.assertRaises(PatchError):
            verify_patch(shrine(), self.proposal(), allowed_paths=[])

    def test_partial_search_never_accepts_patch(self):
        with self.assertRaisesRegex(PatchError, "Baseline search is incomplete"):
            verify_patch(shrine(), self.proposal(), allowed_paths=[PATH], max_states=2)
        with self.assertRaisesRegex(PatchError, "Patched search is incomplete"):
            verify_patch(shrine(), self.proposal(), allowed_paths=[PATH], max_states=5)

    def test_fix_cannot_hide_an_optional_branch(self):
        path = "/quests/1/requires/items/silver_key"
        proposal = self.proposal(path=path, value=2)
        with self.assertRaisesRegex(PatchError, "previously reachable"):
            verify_patch(shrine(), proposal, allowed_paths=[path])

    def test_exchanging_one_blocker_for_another_is_not_an_improvement(self):
        data = shrine()
        data["flags"]["gate_enabled"] = True
        data["quests"][1]["effects"]["flags"]["gate_enabled"] = True
        data["quests"][2]["requires"]["flags"] = {"gate_enabled": True}
        other = "/quests/1/effects/flags/gate_enabled"
        proposal = make_proposal(data, [{"op": "replace", "path": PATH, "value": 0},
                                        {"op": "replace", "path": other, "value": False}])
        with self.assertRaisesRegex(PatchError, "does not remove"):
            verify_patch(data, proposal, allowed_paths=[PATH, other])

    def test_complete_unreachable_world_can_be_repaired(self):
        data = simple(flags={"ready": False}, quests=[{"id": "finish", "requires": {"flags": {"ready": True}}}])
        path = "/quests/0/requires/flags/ready"
        proposal = make_proposal(data, [{"op": "replace", "path": path, "value": False}])
        self.assertFalse(verify_patch(data, proposal, allowed_paths=[path]).after.findings)

    def test_key_order_does_not_change_semantic_fingerprint(self):
        data = shrine()
        self.assertEqual(fingerprint(data), fingerprint(dict(reversed(list(data.items())))))

    def test_fingerprint_changes_with_semantics(self):
        data = shrine()
        data["quests"][1]["effects"]["items"]["silver_key"] = 0
        self.assertNotEqual(fingerprint(shrine()), fingerprint(data))


if __name__ == "__main__":
    unittest.main()
