"""Antigravity: replays a recorded session and checks that requests are shown but can never be answered."""
import asyncio, json, os, sqlite3, subprocess, sys, tempfile, time, unittest
import antigravity
from model import Model
from test_bridge import T as Bridge

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "antigravity.py")
C, SUB = "b4f5bafb-4a65-4691-8733-05cea3bc23ea", "0a0a0a0a-1111-4222-8333-444444444444"
SID = "antigravity:" + C


class Rules(unittest.TestCase):
    def setUp(self):
        self.m = Model(); self.m.locked = False; self.m.approvals = True
    def ev(self, name, t, id=C, **k):
        t += 1000           # a real clock never reads zero
        self.m.antigravity_event(dict(app="antigravity", event=name, id=id, root=C, ts=t, cwd="/x/my-shop", transcript=f"{antigravity.HOME}/antigravity/brain/{id}/x/t.jsonl", **k), t)
    def sync(self, t, waiting=(), run="RUNNING", conv=C):
        return self.m.antigravity_sync({C: {"waiting": [], "run": run, "title": "Add payments"}, conv: {"waiting": list(waiting), "run": run, "title": "Add payments"}}, t + 1000)
    @property
    def s(self): return self.m.sessions[SID]

    def test_recorded_session(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.sync(0.6); self.assertEqual((self.s.state, self.s.project, self.s.title), ("working", "my-shop", "Add payments"))
        self.ev("PreToolUse", 13.7, step=4, tool="run_command", args={"CommandLine": "sleep 22"})
        self.ev("Stop", 29.4, reason="NO_TOOL_CALL", idle=False); self.assertEqual((self.s.state, self.s.note), ("working", "In background")); self.assertFalse(self.m.alerts)
        self.sync(35, run="IDLE"); self.assertEqual(self.s.state, "working")
        self.ev("PreInvocation", 35.9, num=0, said="a"); self.ev("Stop", 40.9, reason="NO_TOOL_CALL", idle=True, reply="Done!")
        a, = self.m.alerts.values(); self.assertEqual((a.kind, a.title, a.body, a.app), ("done", "my-shop", "Done!", "antigravity"))
        self.ev("PreInvocation", 47.4, num=0, said="b"); self.assertFalse(self.m.alerts)
        self.ev("PreToolUse", 55.6, step=10, tool="run_command", args={"BypassSandbox": True, "CommandLine": "curl -sI https://example.com", "WaitMsBeforeAsync": 10000, "toolSummary": "Fetch headers"})
        self.assertFalse(self.m.asks)                       # nothing until Antigravity really asks
        ask, = self.sync(55.7, [10]); self.assertEqual(self.s.state, "waiting"); self.assertEqual(self.sync(56, [10]), [])
        shown, = self.m.snapshot()["asks"]
        self.assertEqual((shown["a"], shown["tool"], shown["why"], shown["text"], shown["ok"]), ("antigravity", "Command outside the sandbox", "Fetch headers", "curl -sI https://example.com", False))
        self.sync(83); self.assertFalse(self.m.asks); self.assertEqual(self.s.state, "working")
        self.ev("Stop", 90.2, reason="NO_TOOL_CALL", idle=True, reply="Ran it"); self.assertEqual(len(self.m.alerts), 1)

    def test_can_never_be_answered_from_the_tablet(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("PreToolUse", 1, step=3, tool="run_command", args={"CommandLine": "ls"}); ask, = self.sync(2, [3])
        self.s.prompt = "permission prompt"; ask.ok = True      # even if everything else said yes
        for d in ("allow", "deny"): self.assertFalse(self.m.decide(ask.id, d, 2000))
        self.assertIn(ask.id, self.m.asks)
    def test_newest_request_comes_first(self):
        self.m.event(dict(hook_event_name="PermissionRequest", session_id="c", ts=1000, cwd="/x/app", tool_name="AskUserQuestion", tool_input={}, permission_mode="default"), 1000)
        self.m.reconcile([{"sessionId": "c", "status": "waiting", "waitingFor": "question", "statusUpdatedAt": 1000500, "cwd": "/x/app"}], 1001)
        self.ev("PreInvocation", 5, num=0, said="a"); self.ev("PreToolUse", 6, step=3, tool="run_command", args={"CommandLine": "ls"}); self.sync(7, [3])
        self.assertEqual([a["a"] for a in self.m.snapshot()["asks"]], ["antigravity", "claude"]); self.sync(8); self.assertEqual([a["a"] for a in self.m.snapshot()["asks"]], ["claude"])
    def test_question_and_unknown_requests(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("PreToolUse", 1, step=3, tool="ask_question", args={"questions": []}); self.sync(2, [3, 7])
        self.assertEqual({(a.why, a.text) for a in self.m.asks.values()}, {("Antigravity has a question for you", ""), ("Open Antigravity to see what it needs", "")})
    def test_subagent_belongs_to_its_conversation(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("PreInvocation", 1, id=SUB, num=0, said="z"); self.ev("PreToolUse", 2, id=SUB, step=1, tool="run_command", args={"CommandLine": "rm x"})
        self.sync(3, [1], conv=SUB); self.assertEqual(len(self.m.sessions), 1); self.assertEqual([a.text for a in self.m.asks.values()], ["rm x"])
        self.ev("Stop", 40, id=SUB, reason="NO_TOOL_CALL", idle=True); self.assertFalse(self.m.alerts); self.assertEqual(self.s.state, "waiting")
    def test_error_and_cancel(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("Stop", 2, reason="ERROR", error="Model overloaded", idle=True); a, = self.m.alerts.values(); self.assertEqual((a.kind, a.body), ("error", "Model overloaded"))
        self.ev("PreInvocation", 5, num=0, said="b"); self.ev("Stop", 60, reason="USER_CANCELED", idle=True); self.assertFalse(self.m.alerts); self.assertEqual(self.s.state, "idle")
    def test_app_closed_and_old_sessions_leave(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.sync(3, run="IDLE"); self.assertEqual(self.s.state, "working"); self.sync(20, run="IDLE"); self.assertEqual(self.s.state, "idle")
        self.sync(1700, run="IDLE"); self.assertIn(SID, self.m.sessions); self.sync(1900, run="IDLE"); self.assertNotIn(SID, self.m.sessions)
    def test_silent_unreadable_session_leaves(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.m.antigravity_sync({}, 1000 + 1700); self.assertEqual(self.s.state, "working"); self.m.antigravity_sync({}, 1000 + 1900); self.assertNotIn(SID, self.m.sessions)
        self.ev("PreInvocation", 2000, num=0, said="a"); self.ev("SessionEnd", 2001); self.assertFalse(self.m.sessions)
    def test_unreadable_record_keeps_the_card(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("PreToolUse", 1, step=3, tool="run_command", args={"CommandLine": "ls"}); self.sync(2, [3])
        self.m.antigravity_sync({}, 1003); self.assertEqual(len(self.m.asks), 1)
    def test_claude_code_is_left_alone(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.m.reconcile([], 1500); self.assertIn(SID, self.m.sessions)
        self.m.event(dict(hook_event_name="UserPromptSubmit", session_id="c", ts=1501, cwd="/x/app"), 1501); self.sync(502); self.assertEqual(self.m.sessions["c"].state, "working")
        self.assertEqual({s["a"] for s in self.m.snapshot()["sessions"]}, {"claude", "antigravity"})
    def test_hidden_characters_and_junk(self):
        self.ev("PreInvocation", 0, num=0, said="a"); self.ev("PreToolUse", 1, step=3, tool="run_command", args={"CommandLine": "rm \u202egpj.x"}); self.sync(2, [3])
        self.assertIn("\\u202e", next(iter(self.m.asks.values())).text)
        for e in ({}, {"event": "Stop"}, {"id": C, "root": C}, {"id": C, "root": C, "event": "PreToolUse", "step": "x", "args": 4}, {"id": "../../etc", "root": "x", "event": "PreInvocation", "transcript": "/etc/passwd"}):
            self.m.antigravity_event(e, 1005)
        self.m.antigravity_sync({}, 1006); self.m.snapshot()

    def test_only_reads_antigravity_folders(self):
        ok = f"{antigravity.HOME}/antigravity-ide/brain/{C}/a"
        self.assertEqual(antigravity.data_folder(ok, C), f"{antigravity.HOME}/antigravity-ide")
        for t, c in ((ok, "x"), (f"/etc/brain/{C}/a", C), (f"{antigravity.HOME}/../x/brain/{C}/a", C), (f"{antigravity.HOME}/a/b/brain/{C}/a", C), ("", C), (ok, C + "/../..")):
            self.assertIsNone(antigravity.data_folder(t, c))


class Settings(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = d.name; self.path = f"{d.name}/.gemini/config/hooks.json"
    def go(self, action): return subprocess.run([sys.executable, SCRIPT, action], env={**os.environ, "HOME": self.home}, capture_output=True, text=True)
    def read(self):
        with open(self.path) as f: return json.load(f)
    def test_no_antigravity(self):
        self.assertIn("isn't set up", self.go("add").stdout); self.assertFalse(os.path.exists(self.path))
    def test_add_and_remove(self):
        os.makedirs(os.path.dirname(self.path)); self.go("show"); self.assertFalse(os.path.exists(self.path)); self.go("add"); once = self.read(); self.go("add"); self.assertEqual(self.read(), once)
        self.assertEqual(list(once), ["fire-dashboard"]); self.go("remove"); self.assertFalse(os.path.exists(self.path))
    def test_other_hooks_stay(self):
        os.makedirs(os.path.dirname(self.path)); mine = {"lint": {"Stop": [{"command": "x.sh"}]}}
        with open(self.path, "w") as f: json.dump(mine, f)
        self.go("add"); self.assertEqual(self.read()["lint"], mine["lint"]); self.go("remove"); self.assertEqual(self.read(), mine)
        with open(self.path, "w") as f: f.write("{ broken")
        self.assertNotEqual(self.go("add").returncode, 0)
        with open(self.path) as f: self.assertEqual(f.read(), "{ broken")


class EndToEnd(Bridge):
    """The real hook, a stand-in Antigravity record and the real bridge."""
    def record(self, status, run="RUNNING"):
        folder = f"{self.d.name}/.gemini/antigravity"; os.makedirs(f"{folder}/conversations", exist_ok=True); os.makedirs(f"{folder}/brain/{C}", exist_ok=True)
        with sqlite3.connect(f"{folder}/conversations/{C}.db") as db: db.executescript(f"pragma journal_mode=wal; create table if not exists steps (idx integer primary key, status integer); insert or replace into steps values (10, {status});")
        with sqlite3.connect(f"{folder}/conversation_summaries.db") as db: db.executescript(f"pragma journal_mode=wal; create table if not exists conversation_summaries (conversation_id text primary key, status text, title text); insert or replace into conversation_summaries values ('{C}', 'CASCADE_RUN_STATUS_{run}', 'Add payments');")
        self.log_path = f"{folder}/brain/{C}/transcript.jsonl"
    async def fire(self, name, env=None, raw=None, **k):
        p = await asyncio.create_subprocess_exec(f"{HERE}/antigravity_hook.py", env=env or self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        body = raw if raw is not None else json.dumps(dict(hookEventName=name, conversationId=C, rootConversationId=C, cwd="/x/my-shop", transcriptPath=self.log_path, lastUserInput="go", **k)).encode()
        out, err = await asyncio.wait_for(p.communicate(body), 5); self.assertEqual((p.returncode, out, err), (0, b"{}\n", b""))
    async def test_request_appears_and_leaves(self):
        self.record(2); r, w = await self.tablet(); await self.fire("PreInvocation", invocationNum=0)
        await self.fire("PreToolUse", stepIdx=10, toolCall={"name": "run_command", "args": {"CommandLine": "npm install x", "BypassSandbox": True}})
        self.record(9); m = await self.until(r, lambda m: m["asks"]); a = m["asks"][0]; self.assertEqual((a["a"], a["text"]), ("antigravity", "npm install x"))
        self.assertEqual((m["sessions"][0]["s"], m["sessions"][0]["n"]), ("waiting", "Add payments"))
        w.write((json.dumps({"t": "decide", "id": a["id"], "d": "allow"}) + "\n").encode()); m = await self.until(r, lambda m: True); self.assertTrue(m["asks"])
        self.record(3); await self.until(r, lambda m: not m["asks"] and m["sessions"][0]["s"] == "working")
        with open(self.log_path, "w") as f:
            for x in ({"type": "PLANNER_RESPONSE", "content": "old"}, {"type": "USER_INPUT", "content": "go"}, {"type": "PLANNER_RESPONSE", "tool_calls": []}, {"type": "PLANNER_RESPONSE", "content": "Added **cards** to [pay.ts](file:///x/pay.ts)."}): f.write(json.dumps(x) + "\n")
        self.record(3, "IDLE"); await self.fire("Stop", terminationReason="ERROR", error="Quota reached", fullyIdle=True)
        m = await self.until(r, lambda m: m["alerts"]); self.assertEqual((m["alerts"][0]["a"], m["alerts"][0]["k"], m["alerts"][0]["body"]), ("antigravity", "error", "Quota reached"))
    async def test_hook_reads_only_the_last_reply(self):
        self.record(3); sys.path.insert(0, HERE)
        with open(self.log_path, "w") as f:
            for x in ({"type": "PLANNER_RESPONSE", "content": "old"}, {"type": "USER_INPUT", "content": "go"}, {"type": "PLANNER_RESPONSE", "content": "Added **cards** to [pay.ts](file:///x/pay.ts)."}): f.write(json.dumps(x) + "\n")
        src = open(f"{HERE}/antigravity_hook.py").read().split("\ntry:\n    main()")[0]; ns = {}; exec(compile(src, "hook", "exec"), ns)
        self.assertEqual(ns["last_reply"](self.log_path), "Added cards to pay.ts.")
        with open(self.log_path, "a") as f: f.write(json.dumps({"type": "USER_INPUT", "content": "next"}) + "\n")
        self.assertEqual(ns["last_reply"](self.log_path), "")
    async def test_hook_never_gets_in_the_way(self):
        self.record(2)
        for raw in (b"", b"nonsense", b"[]", b'{"hookEventName": "Stop"}', b'{"hookEventName": "PreToolUse", "toolCall": 5}'): await self.fire("", raw=raw)
        t = time.time(); await self.fire("PreToolUse", env={**self.env, "XDG_RUNTIME_DIR": "/nowhere"}, stepIdx=1, toolCall={"name": "write_file", "args": {"Content": "x" * 3_000_000}}); self.assertLess(time.time() - t, 1)
        self.assertIsNone(self.p.returncode)


for name in [n for n in dir(Bridge) if n.startswith("test_")]:
    setattr(EndToEnd, name, None)
del Bridge

if __name__ == "__main__": unittest.main()
