"""Exercise the generated commands in an isolated copy of the project."""
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET


class WorkLogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="work log ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("worklog.py", "worklog_hooks.py"):
            shutil.copy(Path(__file__).resolve().parents[1] / name, self.root)
        self.install = ["python3", "worklog_hooks.py", "--install"]
        subprocess.check_output(self.install, cwd=self.root)
        self.config = self.root / ".codex/hooks.json"
        self.hooks = json.loads(self.config.read_text())["hooks"]

    def event(self, name, **kwargs):
        data = dict(hook_event_name=name, session_id="alice", turn_id="one")
        data.update(kwargs)
        command = self.hooks[name][0]["hooks"][0]["command"]
        return json.loads(subprocess.check_output(shlex.split(command), cwd=self.root,
                                                  input=json.dumps(data), text=True))

    def add(self, session):
        return subprocess.check_output(
            ["python3", "worklog.py", "add", "check", "Title", "test",
             "A < B", "run & verify", "--next", "repeat?"],
            cwd=self.root, text=True, env=dict(os.environ, CODEX_THREAD_ID=session)
        ).strip()

    def test_parallel_writes_and_rebuild(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            keys = list(pool.map(self.add, [f"session-{i}" for i in range(12)]))
        log = self.root / "log"
        self.assertEqual(len(set(keys)), 12)
        self.assertEqual(set(keys), {path.stem for path in log.glob("*.xml")})
        entry = ET.parse(log / (keys[0] + ".xml")).getroot()
        self.assertEqual(entry.get("session"), "session-0")
        self.assertEqual(entry.findtext("result"), "A < B")
        self.assertEqual(entry.findtext("evidence"), "run & verify")
        self.assertEqual(entry.findtext("next"), "repeat?")
        index = log / "INDEX.md"
        before = index.read_text()
        rows = [line for line in before.splitlines() if line.startswith("- ")]
        self.assertEqual(len(rows), len(keys))
        for key, row in zip(sorted(keys, reverse=True), rows):
            self.assertIn(f"[{key}]({key}.xml)", row)
        index.unlink()
        subprocess.check_call(["python3", "worklog.py", "index"], cwd=self.root)
        self.assertEqual(index.read_text(), before)

    def test_invalid_input_does_not_publish(self):
        for slug, result in [("../escape", "valid"), ("ok", "two\nlines"), ("ok", " ")]:
            proc = subprocess.run(["python3", "worklog.py", "add", slug, "Title",
                                   "test", result, "command"], cwd=self.root, capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(list(self.root.rglob("*.xml")), [])

    def test_start_and_compaction(self):
        for _ in range(11):
            self.add("bob")
        context = self.event("SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(context.count("Title"), 10)
        self.assertIn("milestone", context)

    def test_peer_cannot_satisfy_stop(self):
        self.add("alice")
        self.event("PostToolUse", tool_name="apply_patch")
        self.add("bob")
        self.assertEqual(self.event("Stop")["decision"], "block")
        self.assertEqual(self.event("Stop"), {})

    def test_logged_and_read_only(self):
        self.add("bob")
        self.event("PostToolUse", tool_input={"command": "head log/INDEX.md"})
        self.assertEqual(self.event("Stop"), {})
        self.event("PostToolUse", tool_input={"command": "python3 -m unittest"})
        self.add("alice")
        self.assertEqual(self.event("Stop"), {})

    def test_interrupted_and_continued(self):
        self.add("alice")
        self.event("PostToolUse", tool_name="apply_patch")
        self.assertEqual(self.event("Stop", turn_id="two"), {})
        self.assertEqual(self.event("Stop", stop_hook_active=True), {})

    def test_preserve_existing_config(self):
        subprocess.check_output(self.install, cwd=self.root)
        self.config.write_text("{}")
        result = subprocess.run(self.install, cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.config.read_text(), "{}")
