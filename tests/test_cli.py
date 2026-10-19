from contextlib import redirect_stderr, redirect_stdout
from html import escape
import io
import json
from pathlib import Path
import tempfile
import unittest

from asterloom.cli import main
from asterloom.explorer import analyze
from asterloom.model import parse_world
from asterloom.repair import make_proposal
from asterloom.report import render_html
from .helpers import shrine, simple


class CliTests(unittest.TestCase):
    def invoke(self, args):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(args)
        return code, output.getvalue(), errors.getvalue()

    def write_world(self, root, data=None):
        path = Path(root) / "world.json"
        path.write_text(json.dumps(data or shrine()), encoding="utf-8")
        return str(path)

    def test_demo_writes_reproducible_before_and_after(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "demo"
            code, output, _ = self.invoke(["demo", "--output-dir", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("not a model-generated repair", output)
            self.assertEqual(len(list(target.iterdir())), 8)
            before = json.loads((target / "before.json").read_text(encoding="utf-8"))
            after = json.loads((target / "after.json").read_text(encoding="utf-8"))
            self.assertEqual(before["status"], "issues")
            self.assertEqual(after["status"], "passed")
            self.assertEqual(self.invoke(["demo", "--output-dir", str(target)])[0], 2)

    def test_check_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as temp:
            source = self.write_world(temp)
            code, output, _ = self.invoke(["check", source, "--json"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(output)["status"], "issues")
            self.assertEqual(self.invoke(["check", source, "--max-states", "1"])[0], 3)
            self.assertEqual(self.invoke(["check", source, "--max-states", "0"])[0], 2)
            source = self.write_world(temp, simple())
            self.assertEqual(self.invoke(["check", source])[0], 0)

    def test_input_error_is_readable(self):
        with tempfile.TemporaryDirectory() as temp:
            source = self.write_world(temp, {"unknown": True})
            code, _, errors = self.invoke(["check", source])
            self.assertEqual(code, 2)
            self.assertIn("missing fields", errors)
            self.assertNotIn("Traceback", errors)

    def test_repair_writes_separate_file_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            source = self.write_world(temp)
            original = Path(source).read_bytes()
            patch = Path(temp) / "patch.json"
            patch.write_text(json.dumps(make_proposal(shrine(), [{"op": "replace",
                "path": "/quests/1/effects/items/silver_key", "value": 0}])), encoding="utf-8")
            target = Path(temp) / "fixed.json"
            args = ["repair", source, "--patch", str(patch), "--allow-path",
                    "/quests/1/effects/items/silver_key", "--output", str(target)]
            self.assertEqual(self.invoke(args)[0], 0)
            self.assertEqual(Path(source).read_bytes(), original)
            self.assertEqual(self.invoke(args)[0], 2)
            self.assertEqual(self.invoke(args[:-1] + [source])[0], 2)

    def test_rejected_repair_does_not_write_output(self):
        with tempfile.TemporaryDirectory() as temp:
            source = self.write_world(temp)
            patch = Path(temp) / "patch.json"
            patch.write_text(json.dumps(make_proposal(shrine(), [{"op": "replace",
                "path": "/quests/1/requires/items/silver_key", "value": 2}])), encoding="utf-8")
            target = Path(temp) / "rejected.json"
            code, _, _ = self.invoke(["repair", source, "--patch", str(patch), "--allow-path",
                                     "/quests/1/requires/items/silver_key", "--output", str(target)])
            self.assertEqual(code, 2)
            self.assertFalse(target.exists())

    def test_html_escapes_untrusted_titles(self):
        data = shrine()
        data["title"] = '<script>alert("world")</script>'
        html = render_html(analyze(parse_world(data)))
        self.assertNotIn(data["title"], html)
        self.assertIn(escape(data["title"]), html)
        self.assertNotIn("<script", html)
        self.assertIn("find_key", html)
        self.assertIn('href="#state-', html)

    def test_incomplete_html_does_not_say_no_ending_exists(self):
        html = render_html(analyze(parse_world(shrine()), max_states=1))
        self.assertIn("Unknown", html)
        self.assertIn("conclusions are withheld", html)


if __name__ == "__main__":
    unittest.main()
