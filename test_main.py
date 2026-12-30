"""Run with python -m unittest. Only temporary folders are cleaned."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main


class CleanupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.target = self.project / main.TARGET
        self.target.mkdir()
        self.outside = self.project / "keep"
        self.outside.write_text("untouched")
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()

    def invoke(self, *args):
        with (
            patch.object(main, "PROJECT", self.project),
            patch.object(sys, "argv", ["main.py", *args]),
            redirect_stdout(self.stdout),
            redirect_stderr(self.stderr),
        ):
            return main.main()

    def test_real_cli_from_another_working_directory_and_repeat(self):
        script = shutil.copy(main.__file__, self.project)
        working = self.project / "other"
        decoy = working / main.TARGET / "keep"
        decoy.parent.mkdir(parents=True)
        decoy.touch()
        nested = self.target / ".hidden" / "sub"
        nested.mkdir(parents=True)
        (nested / "data").write_text("test")
        (nested / "back").symlink_to(self.project)
        (self.target / ".env").touch()
        (self.target / "link").symlink_to(self.outside)
        (self.target / "broken").symlink_to("missing")
        (self.target / "empty").mkdir()
        os.mkfifo(self.target / "pipe")
        inode = self.target.stat().st_ino
        for _ in range(2):
            result = subprocess.run(
                [sys.executable, script], cwd=working, capture_output=True, timeout=10
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.target.stat().st_ino, inode)
            self.assertEqual(list(self.target.iterdir()), [])
            self.assertTrue(decoy.exists())
            self.assertEqual(self.outside.read_text(), "untouched")

    def test_preview_and_policy_choice(self):
        (self.target / "empty").mkdir()
        self.assertEqual(self.invoke("--dry-run"), 0)
        self.assertIn("remove_empty_dirs", self.stdout.getvalue())
        nested = self.target / "nested"
        nested.mkdir()
        (nested / "data").touch()
        self.stdout.truncate(0)
        self.assertEqual(self.invoke("--dry-run"), 0)
        self.assertIn("remove_trees", self.stdout.getvalue())
        self.assertNotIn("remove_empty_dirs", self.stdout.getvalue())
        self.assertTrue((nested / "data").exists())
        self.assertTrue((self.target / "empty").exists())

    def test_refuse_target_symlink(self):
        self.target.rmdir()
        self.target.symlink_to(self.project)
        self.assertEqual(self.invoke(), 1)
        self.assertTrue(self.outside.exists())

    def test_refuse_mount(self):
        (self.target / "data").touch()
        with patch.object(main, "mount_id", side_effect=[1, 2]):
            self.assertEqual(self.invoke(), 1)
        self.assertTrue((self.target / "data").exists())

    def test_failure_does_not_claim_success_or_block_other_tools(self):
        (self.target / "locked").touch()
        (self.target / "empty").mkdir()
        with patch.object(os, "unlink", side_effect=PermissionError("denied")):
            self.assertEqual(self.invoke(), 1)
        self.assertIn("locked", self.stderr.getvalue())
        self.assertNotIn("Verified", self.stdout.getvalue())
        self.assertFalse((self.target / "empty").exists())

    def test_observe_again_after_action(self):
        (self.target / "first").touch()
        unlink = os.unlink

        def arrive(name, **kwargs):
            unlink(name, **kwargs)
            (self.target / "new").mkdir()

        with patch.object(os, "unlink", arrive):
            self.assertEqual(self.invoke(), 0)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_ollama_choices_are_checked_and_names_stay_private(self):
        secret = self.target / "private-name"
        secret.write_text("private-content")
        with patch("main.http.client.HTTPConnection") as connection:
            client = connection.return_value
            for tool, expected in [("../keep", 1), ("unlink_files", 0)]:
                content = json.dumps({"tool": tool})
                response = io.StringIO(json.dumps({"message": {"content": content}}))
                response.status = 200
                client.getresponse.return_value = response
                self.assertEqual(self.invoke("--ollama", "test-model"), expected)
                self.assertEqual(secret.exists(), expected == 1)
                body = client.request.call_args.args[2]
                self.assertNotIn("private-", body)
                self.assertIn("file_or_link", body)
                self.assertTrue(self.outside.exists())


if __name__ == "__main__":
    unittest.main()
