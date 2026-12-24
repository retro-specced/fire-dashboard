import unittest
from model import Model, visible, describe, folder, MAX_TEXT

def ev(name, ts, sid="s1", **k): return dict(hook_event_name=name, session_id=sid, ts=ts, cwd="/home/x/my-app", **k)
def pc(m, status, ts, sid="s1", what="permission prompt"):
    return m.reconcile([{"sessionId": i, "cwd": "/home/x/my-app", "status": status if i == sid else "busy", "statusUpdatedAt": ts * 1000,
                         "waitingFor": what if status == "waiting" and i == sid else None} for i in {sid, *m.sessions}], ts)
def ask(m, ts=100, cmd="ls", sid="s1", tool="Bash", h="h1", mode="default", prompt=True, **k):
    a = m.event(ev("PermissionRequest", ts, sid, tool_name=tool, tool_input={"command": cmd, **k}, input_hash=h, permission_mode=mode), ts)
    if prompt: pc(m, "waiting", ts, sid)
    return a

class T(unittest.TestCase):
    def setUp(self):
        self.m = Model(); self.m.locked = False; self.m.approvals = True
    def state(self, sid="s1"): return self.m.sessions[sid].state

    def test_approve_once_only(self):
        a = ask(self.m)
        self.assertTrue(self.m.decide(a.id, "allow", 101)); self.assertEqual(a.decision, "allow")
        self.assertFalse(self.m.decide(a.id, "allow", 102)); self.assertEqual(self.state(), "working")
    def test_hidden_until_pc_really_prompts(self):
        a = ask(self.m, mode="auto", prompt=False); pc(self.m, "busy", 101)
        self.assertEqual(self.m.snapshot()["asks"], []); self.assertFalse(self.m.decide(a.id, "allow", 200)); self.assertFalse(self.m.decide(a.id, "deny", 200))
        self.assertEqual(pc(self.m, "waiting", 103), [a]); self.assertEqual(len(self.m.snapshot()["asks"]), 1); self.assertTrue(self.m.decide(a.id, "allow", 104))
    def test_older_prompt_does_not_reveal_new_request(self):
        pc(self.m, "waiting", 90); a = ask(self.m, prompt=False, mode="auto")
        self.m.reconcile([{"sessionId": "s1", "status": "waiting", "waitingFor": "permission prompt", "statusUpdatedAt": 90000}], 101); self.assertFalse(a.shown)
    def test_two_open_requests_in_auto_mode_stay_on_pc(self):
        a, b = ask(self.m, mode="auto", prompt=False), ask(self.m, mode="auto", h="h2", prompt=False); pc(self.m, "waiting", 102)
        self.assertFalse(self.m.decide(a.id, "allow", 200) or self.m.decide(b.id, "allow", 200)); self.assertEqual(self.state(), "waiting")
    def test_answered_on_pc_closes_at_once(self):
        a = ask(self.m); closed = []; self.m.on_close = closed.append; pc(self.m, "busy", 105)
        self.assertEqual(closed, [a]); self.assertIsNone(a.decision); self.assertEqual(self.state(), "working")
    def test_other_kinds_of_prompt_cannot_be_approved(self):
        a = ask(self.m, prompt=False); pc(self.m, "waiting", 101, what="something new"); self.assertFalse(self.m.decide(a.id, "allow", 200))
    def test_display_only_until_turned_on(self):
        m = Model(); m.locked = False; a = ask(m)
        self.assertFalse(m.snapshot()["can"]); self.assertFalse(m.decide(a.id, "allow", 200)); self.assertFalse(m.decide(a.id, "deny", 200)); self.assertIn(a.id, m.asks)
    def test_starts_locked(self):
        m = Model(); m.approvals = True; a = ask(m); self.assertFalse(m.decide(a.id, "allow", 200))
    def test_locked_refuses_allow_but_not_deny(self):
        a = ask(self.m); self.m.locked = True
        self.assertFalse(self.m.decide(a.id, "allow", 200)); self.assertIn(a.id, self.m.asks)
        self.assertTrue(self.m.decide(a.id, "deny", 200))
    def test_too_new(self):
        a = ask(self.m); self.assertFalse(self.m.decide(a.id, "allow", 100.3)); self.assertTrue(self.m.decide(a.id, "allow", 101))
    def test_bad_decisions(self):
        a = ask(self.m)
        for i, d in ((a.id, "yes"), (a.id, None), (a.id, ["allow"]), ("nope", "allow"), (None, "allow"), ([a.id], "allow"), ({}, "deny")):
            self.assertFalse(self.m.decide(i, d, 200))
        self.assertIsNone(a.decision)
    def test_oversized(self):
        a = ask(self.m, cmd="x" * (MAX_TEXT + 1)); self.assertFalse(a.ok); self.assertFalse(self.m.decide(a.id, "allow", 200))
    def test_questions_and_plans_stay_on_pc(self):
        for t in ("AskUserQuestion", "ExitPlanMode"):
            a = ask(self.m, tool=t); self.assertFalse(self.m.decide(a.id, "allow", 200)); self.assertFalse(self.m.decide(a.id, "deny", 200))
    def test_pc_answer_clears_only_that_request(self):
        a, b = ask(self.m, prompt=False), ask(self.m, h="h2")
        self.m.event(ev("PostToolUse", 105, tool_name="Bash", input_hash="h1"), 105)
        self.assertNotIn(a.id, self.m.asks); self.assertIn(b.id, self.m.asks); self.assertEqual(self.state(), "waiting")
    def test_turn_end_clears(self):
        for n in ("Stop", "StopFailure", "Interrupt", "UserPromptSubmit", "SessionEnd"):
            a = ask(self.m, ts=100); closed = []; self.m.on_close = closed.append
            self.m.event(ev(n, 110), 110); self.assertEqual(closed, [a]); self.assertIsNone(a.decision); self.m.sessions.clear()
    def test_other_session_unaffected(self):
        a = ask(self.m, sid="s2"); self.m.event(ev("Stop", 110), 110); self.assertIn(a.id, self.m.asks)
    def test_late_event_ignored(self):
        self.m.event(ev("Stop", 110), 110); self.m.event(ev("PostToolUse", 109, tool_name="Bash"), 111); self.assertEqual(self.state(), "done")
    def test_done_alert_only_after_long_turn(self):
        self.m.event(ev("UserPromptSubmit", 100), 100); self.m.event(ev("Stop", 105), 105); self.assertFalse(self.m.alerts)
        self.m.event(ev("UserPromptSubmit", 200), 200); self.m.event(ev("Stop", 260, last_assistant_message="All good"), 260)
        self.assertEqual([a.title for a in self.m.alerts.values()], ["my-app"])
    def test_background_is_not_done(self):
        self.m.event(ev("Stop", 100, background=1), 100); self.assertEqual(self.state(), "working")
    def test_hidden_characters_shown(self):
        self.assertEqual(visible("a\u202eb\u200bc\x1b[0m\u00a0d\r"), "a\\u202eb\\u200bc\\u001b[0m\\u00a0d\\r")
    def test_every_field_shown(self):
        _, t = describe("Bash", {"command": "ls", "description": "x", "dangerouslyDisableSandbox": True, "run_in_background": True})
        self.assertIn("dangerouslyDisableSandbox: true", t); self.assertIn("run_in_background: true", t)
        _, t = describe("Edit", {"file_path": "/a", "old_string": "1", "new_string": "2", "replace_all": True})
        self.assertIn("replace_all: true", t); self.assertIn("/a", t)
        _, t = describe("mcp__x__send", {"to": "a@b", "n": {"k": 1}}); self.assertEqual(t, 'to: a@b\nn: {"k": 1}')
    def test_long_folder_keeps_its_end(self):
        self.assertTrue(folder("/a" * 60 + "/work").endswith("/a/work")); self.assertEqual(len(folder("/a" * 60)), 64)
    def test_tablet_cannot_approve_pressing_itself(self):
        for c in ("adb shell input tap 850 650", "adb -s X shell 'true; input swipe 1 1 1 1 1200'", "adb shell \\\n input tap 1 1", "ADB=adb; $ADB shell sendevent /dev/input/event2",
                  "cat ~/.config/fire-dashboard/secret", "sed -i s/false/true/ ~/.config/fire-dashboard/config.json", "scripts/approvals on", "socat - UNIX:/run/user/1000/fire-dashboard/tablet.sock"):
            m = Model(); m.locked = False; m.approvals = True; a = ask(m, cmd=c)
            self.assertTrue(a.shown and a.pc_only, c); self.assertFalse(m.decide(a.id, "allow", 200)); self.assertTrue(m.decide(a.id, "deny", 200))
        for c in ("adb get-state", "adb install app.apk", "npm run test:input", "cat tablet/README"):
            m = Model(); m.locked = False; m.approvals = True; self.assertTrue(m.decide(ask(m, cmd=c).id, "allow", 200), c)
    def test_alert_times(self):
        self.m.alert("done", "a", "", 100); self.m.alert("error", "b", "", 100); self.assertEqual(self.m.next_expiry(), 112)
        self.assertFalse(self.m.expire(111.9)); self.assertTrue(self.m.expire(112)); self.assertEqual(self.m.next_expiry(), 160)
        self.m.restart_alerts(150); self.assertEqual(self.m.next_expiry(), 210); self.m.expire(210); self.assertIsNone(self.m.next_expiry())
    def test_junk_events(self):
        for e in ({}, {"hook_event_name": "Stop"}, ev("Nope", 1), ev("Stop", 1, sid=None), ev("PermissionRequest", 1), ev("PermissionRequest", 1, tool_name="X", tool_input="str")):
            self.m.event(e, 100)
        self.m.snapshot()
    def test_session_stays_while_events_arrive(self):
        self.m.event(ev("UserPromptSubmit", 100), 1000); self.m.reconcile([], 1003); self.m.event(ev("Stop", 1005), 1005)
        self.assertEqual(len(self.m.alerts), 1); self.m.reconcile([], 1100); self.assertFalse(self.m.sessions)
    def test_reconcile(self):
        self.m.reconcile([{"sessionId": "n", "cwd": "/a/B", "name": "Fix it", "status": "busy", "statusUpdatedAt": 90000}], 100)
        s = self.m.snapshot()["sessions"][0]; self.assertEqual((s["p"], s["n"], s["s"]), ("B", "Fix it", "working"))
        self.m.reconcile([], 300); self.assertFalse(self.m.sessions)

if __name__ == "__main__": unittest.main()
