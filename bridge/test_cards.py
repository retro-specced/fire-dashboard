"""Question and plan cards: right content, bounded size, and no change to what can be approved."""
import json, unittest
import antigravity, cards
from model import Model, short

Q = {"questions": [{"question": "Which **episodes** should `download`?", "header": "Episodes", "multiSelect": False,
                    "options": [{"label": "Newest only", "description": "Saves space."}, {"label": "None", "description": ""}]}]}
PLAN = "# Greeting page\n\n## Context\n\nYou asked for a [simple](http://x) `hello.html`.\nIt goes here.\n\n## Steps\n\n1. Do it\n\n```sh\n## not a section\n\n# not a title\n```\n\n## Checks\n\nLook at it."


class T(unittest.TestCase):
    def ask(self, m, tool, data, waiting="question"):
        a = m.event(dict(hook_event_name="PermissionRequest", session_id="s", ts=1000, cwd="/x/app", tool_name=tool, tool_input=data, permission_mode="default"), 1000)
        m.reconcile([{"sessionId": "s", "status": "waiting", "waitingFor": waiting, "statusUpdatedAt": 1000500, "cwd": "/x/app", "name": "Add dark mode"}], 1001)
        return a
    def model(self):
        m = Model(); m.locked = False; m.approvals = True; return m

    def test_question(self):
        self.assertEqual(cards.question(Q, short), {"k": "question", "n": 1, "qs": [{"q": "Which episodes should download?", "o": [["Newest only", "Saves space."], ["None", ""]]}]})
    def test_antigravity_option_shapes(self):
        c = cards.question({"questions": [{"question": "Which?", "options": ["Cards", {"text": "PayPal"}, "", None]}]}, short); self.assertEqual(c["qs"][0]["o"], [["Cards", ""], ["PayPal", ""]])
    def test_plan(self):
        self.assertEqual(cards.plan({"plan": PLAN}, short), {"k": "plan", "title": "Greeting page", "intro": "You asked for a simple hello.html. It goes here.", "s": ["Context", "Steps", "Checks"], "n": 3})
    def test_odd_input_gives_no_card(self):
        for f in (cards.question, cards.plan):
            for d in (None, "x", [], {}, {"questions": None}, {"questions": "x"}, {"questions": [1, {}, {"question": ""}]}, {"plan": 5}, {"plan": "  "}): self.assertIsNone(f(d, short))
        self.assertEqual(cards.question({"questions": [{"question": "Q", "options": None}]}, short)["qs"][0]["o"], [])
    def test_size_is_limited(self):
        big = {"questions": [{"question": "q" * 9000, "options": [{"label": "l" * 900, "description": "d" * 9000}] * 30}] * 30}
        c = cards.question(big, short); self.assertLess(len(json.dumps(c)), 14_000); self.assertEqual((len(c["qs"]), c["n"], len(c["qs"][0]["o"])), (4, 30, 6)); self.assertEqual(c["qs"][0]["o"][-1][0], "25 more options")
        c = cards.plan({"plan": "# " + "t" * 999 + "\n\n" + "i " * 9000 + "\n\n## s\n\n" * 500}, short); self.assertLess(len(json.dumps(c)), 2000)
    def test_hidden_characters_still_show(self):
        self.assertIn("\\u202e", cards.question({"questions": [{"question": "a\u202eb", "options": []}]}, short)["qs"][0]["q"])

    def test_reaches_the_tablet_but_cannot_be_approved(self):
        for tool, data, kind in (("AskUserQuestion", Q, "question"), ("ExitPlanMode", {"plan": PLAN}, "plan")):
            m = self.model(); a = self.ask(m, tool, data, "permission prompt"); shown, = m.snapshot()["asks"]
            self.assertEqual((shown["card"]["k"], shown["text"], shown["ok"]), (kind, "", False))
            for d in ("allow", "deny"): self.assertFalse(m.decide(a.id, d, 2000))
    def test_ordinary_request_has_no_card_and_still_works(self):
        m = self.model(); a = self.ask(m, "Bash", {"command": "ls", "questions": Q["questions"], "plan": PLAN}, "permission prompt")
        shown, = m.snapshot()["asks"]; self.assertIsNone(shown["card"]); self.assertIn("plan:", shown["text"]); self.assertTrue(m.decide(a.id, "allow", 2000))
    def test_needs_you_says_what_it_was_doing(self):
        m = self.model(); m.reconcile([{"sessionId": "s", "status": "idle", "statusUpdatedAt": 1, "cwd": "/x/app", "name": "Add dark mode"}], 1000)
        m.event(dict(hook_event_name="Notification", session_id="s", ts=1001, cwd="/x/app", notification_type="agent_needs_input", message="Waiting"), 1001)
        self.assertEqual(m.snapshot()["alerts"][0]["n"], "Add dark mode")
    def test_longer_reply(self):
        m = self.model(); m.sessions.clear(); a = m.alert("done", "app", "**Done.** " + "word " * 300, 1); self.assertTrue(a.body.startswith("Done. word")); self.assertTrue(400 < len(a.body) <= 480)


if __name__ == "__main__": unittest.main()
