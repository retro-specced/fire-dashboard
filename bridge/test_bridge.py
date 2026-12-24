"""Runs the real bridge and hook client against a fake tablet. No tablet or Claude Code needed."""
import asyncio, contextlib, hmac, json, os, stat, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SECRET = "t" * 64

class T(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.d = tempfile.TemporaryDirectory(); d = self.d.name
        os.makedirs(f"{d}/.config/fire-dashboard"); os.makedirs(f"{d}/.claude/sessions")
        for name, text in (("config.json", '{"approvals": true, "serial": "fake"}' if isinstance(self, Wake) else '{"approvals": true}'), ("secret", SECRET)):
            with open(f"{d}/.config/fire-dashboard/{name}", "w") as f: f.write(text)
        self.run = f"{d}/fire-dashboard"
        self.env = {**os.environ, "HOME": d, "XDG_RUNTIME_DIR": d, "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")}
        self.log = open(f"{d}/log", "w+")
        self.p = await asyncio.create_subprocess_exec(sys.executable, f"{HERE}/bridge.py", env=self.env, stderr=self.log)
        for _ in range(100):
            if os.path.exists(f"{self.run}/tablet.sock"): break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.4)
    async def asyncTearDown(self):
        if self.p.returncode is None: self.p.terminate()
        await asyncio.wait_for(self.p.wait(), 10); self.log.close(); self.d.cleanup()

    async def tablet(self, secret=SECRET):
        r, w = await asyncio.open_unix_connection(f"{self.run}/tablet.sock"); n = json.loads(await r.readline())["n"]
        w.write(json.dumps({"mac": hmac.new(secret.encode(), n.encode(), "sha256").hexdigest(), "screen": True}).encode() + b"\n"); return r, w
    async def until(self, r, test):
        while True:
            line = await asyncio.wait_for(r.readline(), 8); assert line, "closed"
            m = json.loads(line)
            if m["t"] == "state" and test(m): return m
    async def hook(self, name, sid="s1", **k):
        p = await asyncio.create_subprocess_exec(f"{HERE}/hook.py", env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdin.write(json.dumps({"hook_event_name": name, "session_id": sid, "cwd": "/x/Demo", **k}).encode()); p.stdin.close(); return p
    def status(self, status, sid="s1"):
        import time
        path = f"{self.d.name}/.claude/sessions/1.json"
        with open(path + ".tmp", "w") as f: json.dump({"pid": os.getpid(), "sessionId": sid, "status": status, "cwd": "/x/Demo", "statusUpdatedAt": time.time() * 1000, "waitingFor": "permission prompt" if status == "waiting" else None}, f)
        os.replace(path + ".tmp", path)
    async def ask(self, cmd="touch a", prompt=True):
        self.status("waiting" if prompt else "busy")
        return await self.hook("PermissionRequest", tool_name="Bash", tool_input={"command": cmd}, permission_mode="default" if prompt else "auto")
    async def out(self, p):
        o = await asyncio.wait_for(p.stdout.read(), 8); e = await p.stderr.read(); assert (await p.wait(), e) == (0, b""); return o

    async def test_allow_deny_replay(self):
        r, w = await self.tablet()
        for d in ("allow", "deny"):
            p = await self.ask(); a = (await self.until(r, lambda m: m["asks"]))["asks"][0]; self.assertEqual(a["text"], "touch a")
            await asyncio.sleep(0.7); msg = json.dumps({"t": "decide", "id": a["id"], "d": d}).encode() + b"\n"; w.write(msg * 2)
            o = json.loads(await self.out(p)); self.assertEqual(o["hookSpecificOutput"]["decision"]["behavior"], d); await self.until(r, lambda m: not m["asks"])
        p = await self.ask(); await self.until(r, lambda m: m["asks"]); w.write(msg); await asyncio.sleep(0.5); self.assertIsNone(p.returncode); p.kill()
        await self.until(r, lambda m: not m["asks"])        # card goes away when Claude Code drops the hook
    async def test_auto_mode_review_is_never_shown(self):
        r, w = await self.tablet(); await self.until(r, lambda m: True); p = await self.ask(prompt=False); await asyncio.sleep(1.2)
        with self.assertRaises(asyncio.TimeoutError):
            while True:
                m = json.loads(await asyncio.wait_for(r.readline(), 1)); self.assertFalse(m.get("asks"))
        self.assertIsNone(p.returncode); p.kill()
    async def test_wrong_secret_gets_nothing(self):
        r, w = await self.tablet("wrong"); self.assertEqual(await asyncio.wait_for(r.read(), 5), b"")
    async def test_pc_answer_first(self):
        r, w = await self.tablet(); p = await self.ask(); a = (await self.until(r, lambda m: m["asks"]))["asks"][0]
        await self.out(await self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "touch a"}, tool_response="x" * 300000))
        await self.until(r, lambda m: not m["asks"]); w.write(json.dumps({"t": "decide", "id": a["id"], "d": "allow"}).encode() + b"\n"); self.assertEqual(await self.out(p), b"")
    async def test_tablet_unplugged_midway(self):
        r, w = await self.tablet(); p = await self.ask(); a = (await self.until(r, lambda m: m["asks"]))["asks"][0]; w.close(); await asyncio.sleep(0.3); self.assertIsNone(p.returncode)
        r, w = await self.tablet(); b = (await self.until(r, lambda m: m["asks"]))["asks"][0]; self.assertEqual(a["id"], b["id"]); p.kill()
    async def test_bridge_stops_midway(self):
        p = await self.ask(); await asyncio.sleep(0.4); self.p.terminate(); self.assertEqual(await self.out(p), b""); self.assertEqual(await self.p.wait(), 0)
        t = asyncio.get_running_loop().time(); self.assertEqual(await self.out(await self.ask()), b""); self.assertLess(asyncio.get_running_loop().time() - t, 0.5)
    async def test_junk_and_permissions(self):
        for path, junk in (("hooks", b"nonsense\n"), ("hooks", b"[1]\n"), ("hooks", b'{"hook_event_name":"Stop","session_id":"a","ts":"x"}\n'), ("tablet", b"[]\n"), ("tablet", b"x" * 9000 + b"\n")):
            r, w = await asyncio.open_unix_connection(f"{self.run}/{path}.sock"); w.write(junk)
            with contextlib.suppress(ConnectionError): await asyncio.wait_for(r.read(), 7)
        r, w = await self.tablet(); await self.until(r, lambda m: True)
        for j in (b"[]\n", b"\xff\n"): w.write(j); await asyncio.sleep(0.2); r, w = await self.tablet(); await self.until(r, lambda m: True)
        self.assertEqual(stat.S_IMODE(os.stat(self.run).st_mode), 0o700)
        for s in ("hooks", "tablet"): self.assertEqual(stat.S_IMODE(os.stat(f"{self.run}/{s}.sock").st_mode), 0o600)
    async def test_alert_leaves_when_its_time_is_up(self):
        import time
        r, w = await self.tablet(); await self.out(await self.hook("Notification", notification_type="quota_auto_resume_fired", message="Continuing"))
        m = await self.until(r, lambda m: m["alerts"]); a = m["alerts"][0]; self.assertEqual(a["for"], 15); self.assertAlmostEqual(a["until"] - m["now"], 15, delta=0.5)
        while (m := json.loads(await asyncio.wait_for(r.readline(), 17)))["t"] != "state" or m["alerts"]: pass
        self.assertAlmostEqual(time.time(), a["until"], delta=0.4)

class Wake(T):
    """A stand-in adb whose tablet takes 1.5 seconds to wake up."""
    async def asyncSetUp(self):
        self.fake = tempfile.TemporaryDirectory(); self.addCleanup(self.fake.cleanup); self.path = os.environ["PATH"]; self.addCleanup(os.environ.__setitem__, "PATH", self.path)
        with open(f"{self.fake.name}/adb", "w") as f:
            f.write("""#!/bin/sh
case "$*" in track-devices) printf '000bfake\\tdevice'; exec sleep 60;; *boot_completed*) echo 1;; *capacity*) echo 70;; *"keyevent 224"*) sleep 1.5;; esac
""")
        os.chmod(f"{self.fake.name}/adb", 0o755); os.environ["PATH"] = f"{self.fake.name}:{self.path}"
        await super().asyncSetUp()

    async def test_countdown_starts_when_the_screen_is_on(self):
        import time
        r, w = await self.tablet(); await self.until(r, lambda m: True); await asyncio.sleep(2.5); w.write(b'{"t": "screen", "on": false}\n'); await asyncio.sleep(0.2)
        start = time.time(); await self.out(await self.hook("Notification", notification_type="quota_auto_resume_fired", message="Continuing"))
        first = (await self.until(r, lambda m: m["alerts"]))["alerts"][0]
        again = (await self.until(r, lambda m: m["alerts"] and m["alerts"][0]["until"] > first["until"] + 1))["alerts"][0]
        self.assertEqual(first["id"], again["id"]); self.assertGreater(again["until"], start + 15 + 1.4)


for name in [n for n in dir(T) if n.startswith("test_")]:      # Wake only runs its own test
    setattr(Wake, name, None)

if __name__ == "__main__": unittest.main()
