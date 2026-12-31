"""Exercise the complete installer without changing a working checkout."""
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SETUP = Path(__file__).resolve().parents[1] / "skills/experimental-log/scripts/setup.py"


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="project's log ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / ".codex/hooks.json"
        self.index = self.root / "log/INDEX.md"

    def install(self, *args, success=True):
        run = subprocess.run([sys.executable, "-I", SETUP, *args, self.root],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode == 0, success, run.stderr + run.stdout)

    def snapshot(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_preview_and_rerun(self):
        agents = self.root / "AGENTS.md"
        ignore = self.root / ".gitignore"
        agents.write_bytes(b"# Existing rules\r\nKeep these")
        ignore.write_bytes(b"cache/\n.codex/\n")
        before = self.snapshot()
        self.install("--dry-run", "--hooks")
        self.assertEqual(self.snapshot(), before)
        self.install("--hooks")
        self.assertTrue(agents.read_bytes().startswith(before[agents] + b"\r\n"))
        self.assertTrue(ignore.read_bytes().startswith(before[ignore]))
        self.assertIn("/log/.pending-*", ignore.read_text())
        self.assertTrue(self.index.is_file())
        self.assertFalse(list(self.index.parent.glob("*.xml")))
        first = self.snapshot()
        self.install("--hooks")
        self.assertEqual(self.snapshot(), first)
        start = json.loads(self.config.read_text())["hooks"]["SessionStart"]
        command = start[0]["hooks"][0]["command"]
        context = subprocess.check_output(shlex.split(command), text=True,
                                          input=json.dumps({"hook_event_name": "SessionStart"}))
        self.assertEqual(json.loads(context)["hookSpecificOutput"]["hookEventName"], "SessionStart")
        subprocess.check_call([sys.executable, "worklog_hooks.py", "--install"], cwd=self.root,
                              stdout=subprocess.DEVNULL)

    def test_installed_project_tests(self):
        self.install()
        self.assertFalse(self.config.exists())
        subprocess.check_call([sys.executable, "-B", "-m", "unittest", "discover",
                               "-s", "tests", "-p", "test_worklog.py"], cwd=self.root)
        self.assertFalse(list(self.index.parent.glob("*.xml")))

    def test_hook_conflict_can_opt_out(self):
        self.config.parent.mkdir()
        self.config.write_text('{"hooks": {"Other": []}}')
        before = self.snapshot()
        self.install("--hooks", success=False)
        self.assertEqual(self.snapshot(), before)
        self.install()
        self.assertEqual(self.config.read_bytes(), before[self.config])
        self.assertTrue(self.index.exists())

    def test_foreign_file_conflict_precedes_writes(self):
        for name in ["worklog.py", "tests/test_worklog.py", "log/INDEX.md", "log/other.xml"]:
            with self.subTest(name=name):
                path = self.root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text("unrelated")
                before = self.snapshot()
                self.install(success=False)
                self.assertEqual(before, self.snapshot())
                path.unlink()

    def test_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as sibling:
            (self.root / "log").symlink_to(sibling, target_is_directory=True)
            self.install(success=False)
            self.assertEqual(list(Path(sibling).iterdir()), [])
            self.assertFalse((self.root / "worklog.py").exists())

    def test_history_and_custom_hook_survive_setup(self):
        self.install()
        key = subprocess.check_output([sys.executable, "worklog.py", "add", "trial",
                                       "Finding", "trial", "Result", "command"],
                                      cwd=self.root, text=True).strip()
        before = self.snapshot()
        self.index.unlink()
        self.install()
        self.assertEqual(before, self.snapshot())
        (self.root / "worklog_hooks.py").write_text("raise SystemExit('custom')")
        before = self.snapshot()
        self.install()
        self.install("--hooks", success=False)
        self.assertEqual(before, self.snapshot())
        self.assertIn(key, self.index.read_text())
