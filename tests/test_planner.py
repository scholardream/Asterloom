import json
from urllib.error import HTTPError, URLError
from unittest.mock import MagicMock, patch
import unittest

from asterloom.explorer import analyze
from asterloom.model import parse_world
from asterloom.planner import propose
from asterloom.repair import PatchError, verify_patch
from .helpers import shrine

PATH = "/quests/1/effects/items/silver_key"


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.document = shrine()
        self.analysis = analyze(parse_world(self.document))
        self.kwargs = {"instruction": "The shrine must not consume the key", "model": "test-model",
                       "allowed_paths": [PATH]}

    def mocked_response(self, output, *, done=True):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "done": done, "message": {"content": json.dumps(output)}
        }).encode()
        opener = MagicMock()
        opener.open.return_value = response
        return opener

    def test_ollama_contract_and_independent_verification(self):
        output = {"rationale": "Keep the key", "patch": [{"op": "replace", "path": PATH, "value": 0}]}
        opener = self.mocked_response(output)
        with patch("asterloom.planner.build_opener", return_value=opener):
            proposal = propose(self.document, self.analysis, **self.kwargs)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://localhost:11434/api/chat")
        payload = json.loads(request.data)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["format"]["type"], "object")
        self.assertEqual(payload["model"], "test-model")
        result = verify_patch(self.document, proposal, allowed_paths=[PATH])
        self.assertFalse(result.after.findings)

    def test_out_of_scope_model_output_is_rejected(self):
        opener = self.mocked_response({"rationale": "Change the ending", "patch": [
            {"op": "replace", "path": "/goals/0", "value": "find_key"}]})
        with patch("asterloom.planner.build_opener", return_value=opener), self.assertRaises(PatchError):
            propose(self.document, self.analysis, **self.kwargs)

    def test_incomplete_response_and_invalid_json_are_rejected(self):
        output = {"rationale": "Keep the key", "patch": [{"op": "replace", "path": PATH, "value": 0}]}
        with patch("asterloom.planner.build_opener", return_value=self.mocked_response(output, done=False)):
            with self.assertRaisesRegex(PatchError, "incomplete"):
                propose(self.document, self.analysis, **self.kwargs)
        opener = self.mocked_response(output)
        opener.open.return_value.__enter__.return_value.read.return_value = b"not JSON"
        with patch("asterloom.planner.build_opener", return_value=opener), self.assertRaisesRegex(PatchError, "malformed"):
            propose(self.document, self.analysis, **self.kwargs)

    def test_connection_errors_do_not_expose_server_response(self):
        for error in (URLError("secret proxy text"), HTTPError("url", 500, "secret text", {}, None)):
            opener = MagicMock()
            opener.open.side_effect = error
            with patch("asterloom.planner.build_opener", return_value=opener):
                with self.assertRaises(PatchError) as result:
                    propose(self.document, self.analysis, **self.kwargs)
            self.assertNotIn("secret", str(result.exception))

    def test_rejects_incomplete_search_before_network_request(self):
        with patch("asterloom.planner.build_opener") as network, self.assertRaises(PatchError):
            propose(self.document, analyze(parse_world(self.document), max_states=1), **self.kwargs)
        network.assert_not_called()

    def test_rejects_unsafe_endpoint_and_invalid_scope_before_network(self):
        for endpoint in ("http://example.com", "file:///tmp/model", "https://user:password@example.com", "http://localhost:11434/other"):
            with self.subTest(endpoint=endpoint), self.assertRaises(PatchError):
                propose(self.document, self.analysis, endpoint=endpoint, **self.kwargs)
        with patch("asterloom.planner.build_opener") as network, self.assertRaises(PatchError):
            propose(self.document, self.analysis, **{**self.kwargs, "allowed_paths": ["/goals/0"]})
        network.assert_not_called()

    def test_syntactically_valid_but_ineffective_model_patch_is_not_a_verified_fix(self):
        path = "/quests/1/requires/items/silver_key"
        opener = self.mocked_response({"rationale": "Hide the broken quest", "patch": [
            {"op": "replace", "path": path, "value": 2}]})
        with patch("asterloom.planner.build_opener", return_value=opener):
            proposal = propose(self.document, self.analysis, **{**self.kwargs, "allowed_paths": [path]})
        with self.assertRaises(PatchError):
            verify_patch(self.document, proposal, allowed_paths=[path])


if __name__ == "__main__":
    unittest.main()
