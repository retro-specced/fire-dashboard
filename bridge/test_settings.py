"""Checks scripts/hooks.py against a throwaway home folder."""
import json, os, subprocess, sys, tempfile, unittest
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "hooks.py")

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); self.path = f"{self.d.name}/.claude/settings.json"; os.makedirs(os.path.dirname(self.path))
    def run_(self, action): return subprocess.run([sys.executable, SCRIPT, action], env={**os.environ, "HOME": self.d.name}, capture_output=True, text=True)
    def write(self, data):
        with open(self.path, "w") as f: f.write(data if isinstance(data, str) else json.dumps(data))
    def read(self):
        with open(self.path) as f: return json.load(f)

    def test_undo_gives_back_exactly_what_was_there(self):
        for before in ({}, {"model": "x"}, {"permissions": {"deny": ["Read(a)"]}}, {"permissions": {"ask": ["Bash(git push *)", "Bash(*tablet.sock*)"]}},
                       {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine.sh"}]}], "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "http", "url": "http://x"}]}]}}):
            self.write(before); self.run_("add"); once = self.read(); self.run_("add"); self.assertEqual(self.read(), once); self.assertEqual(len(once["hooks"]["Stop"][-1]["hooks"]), 1)
            self.run_("remove"); self.assertEqual(self.read(), before)
    def test_show_changes_nothing(self):
        self.write({"model": "x"}); self.assertIn("hook.py", self.run_("show").stdout); self.assertEqual(self.read(), {"model": "x"})
    def test_broken_settings_are_left_alone(self):
        self.write("{ not json"); r = self.run_("add"); self.assertNotEqual(r.returncode, 0)
        with open(self.path) as f: self.assertEqual(f.read(), "{ not json")
    def test_no_settings_file_yet(self):
        self.assertEqual(self.run_("add").returncode, 0); self.assertIn("hooks", self.read())
    def test_backup_is_made(self):
        self.write({"model": "x"}); self.run_("add"); self.assertTrue([f for f in os.listdir(os.path.dirname(self.path)) if ".before-fire-dashboard-" in f])

if __name__ == "__main__": unittest.main()
