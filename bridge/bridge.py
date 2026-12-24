#!/usr/bin/python3
"""Connects Claude Code, Claude Desktop and PC stats to the dashboard tablet over USB."""
import asyncio, contextlib, glob, hmac, json, logging, os, secrets, shutil, signal, subprocess, sys, time

import psutil
from dbus_fast import BusType, Message, MessageType
from dbus_fast.aio import MessageBus

from model import Model

log = logging.getLogger("dashboard")
RUN = os.path.join(os.environ["XDG_RUNTIME_DIR"], "fire-dashboard")
CONF = os.path.expanduser("~/.config/fire-dashboard")
SESSIONS = os.path.expanduser("~/.claude/sessions/*.json")
PKG, ACTIVITY = "local.firedash", "local.firedash/.Main"
CHARGE = "/sys/devices/platform/battery/Charging_Enable"
CHARGE_STOP, CHARGE_START = 80, 65
ANSWER_SECONDS = 585
CPU_SENSORS = ("k10temp", "zenpower", "coretemp")


class Bridge:
    def __init__(self, conf, token):
        self.serial, self.token = conf.get("serial"), token
        self.quiet_default = conf.get("quiet", False)
        self.m = Model()
        self.m.quiet = self.quiet_default
        self.m.approvals = conf.get("approvals") is True
        self.flip = conf.get("flip") is True
        self.has_gpu = shutil.which("nvidia-smi") is not None
        self.m.on_close = self.answered
        self.waiting = {}           # ask id -> future for the hook
        self.tablet = None          # writer of the signed-in tablet
        self.screen = True
        self.woke_for_alert = False
        self.adb_ready = False
        self.charging = None
        self.gpu = None
        self.gpu_proc = None
        self.tasks = set()

    def spawn(self, coro):
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        t.add_done_callback(lambda t: t.cancelled() or not t.exception() or log.error("task failed: %r", t.exception()))
        return t

    # --- Claude Code hooks ---
    def answered(self, ask):
        f = self.waiting.pop(ask.id, None)
        if f and not f.done():
            f.set_result(ask.decision)

    async def hook(self, reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            alerts = set(self.m.alerts)
            event = json.loads(line)
            self.last = event.get("hook_event_name")
            ask = self.m.event(event, time.time())
            if ask:
                self.waiting[ask.id] = f = asyncio.get_running_loop().create_future()
            log.debug("event %s", self.last)
            self.push()
            if set(self.m.alerts) - alerts:
                self.spawn(self.attention())
            if ask:
                gone = asyncio.create_task(reader.read(1))      # ends if Claude Code drops the hook
                await asyncio.wait({f, gone}, timeout=ANSWER_SECONDS, return_when=asyncio.FIRST_COMPLETED)
                gone.cancel()
                decision = f.result() if f.done() else None
                if decision:
                    writer.write(json.dumps({"decision": decision}).encode() + b"\n")
                    await writer.drain()
                elif not f.done():
                    log.debug("Claude Code dropped a request")
                    self.m._close(ask)
                    self.push()
        except (ValueError, KeyError, TypeError, asyncio.TimeoutError, ConnectionError) as e:
            log.warning("ignored a hook event: %s", type(e).__name__)
        finally:
            writer.close()

    # --- tablet connection ---
    def send(self, msg):
        if self.tablet:
            if self.tablet.transport.get_write_buffer_size() > 1_000_000:
                self.tablet.close()
                return
            self.tablet.write(json.dumps(msg, ensure_ascii=False).encode() + b"\n")

    def push(self):
        self.send(self.m.snapshot())

    async def tablet_conn(self, reader, writer):
        nonce = secrets.token_hex(32)
        try:
            writer.write(json.dumps({"t": "nonce", "n": nonce}).encode() + b"\n")
            first = json.loads(await asyncio.wait_for(reader.readline(), 5))
            good = hmac.new(self.token.encode(), nonce.encode(), "sha256").hexdigest()
            if not hmac.compare_digest(good, str(first.get("mac", ""))):
                log.warning("refused a tablet connection with the wrong secret")
                return
            if self.tablet:
                self.tablet.close()
            self.tablet, self.screen = writer, bool(first.get("screen", True))
            log.info("tablet connected")
            self.send({"t": "setup", "flip": self.flip})
            self.push()
            while line := await reader.readline():
                self.from_tablet(json.loads(line))
        except (ValueError, TypeError, AttributeError, asyncio.TimeoutError, ConnectionError) as e:
            log.warning("tablet connection ended: %s", type(e).__name__)
        finally:
            if self.tablet is writer:
                self.tablet = None
                log.info("tablet disconnected")
            writer.close()

    def from_tablet(self, msg):
        t = msg.get("t")
        if t == "decide":
            self.sync()     # make sure the prompt is still on the PC's screen right now
            ok = self.m.decide(msg.get("id"), msg.get("d"), time.time())
            log.info("tablet %s: %s", "deny" if msg.get("d") == "deny" else "approve", "accepted" if ok else "refused")
        elif t == "dismiss":
            self.m.alerts.pop(str(msg.get("id")), None)
        elif t == "quiet":
            self.m.quiet = bool(msg.get("on"))
        elif t == "touch":
            self.woke_for_alert = False
            return
        elif t == "screen":
            self.screen = bool(msg.get("on"))
            if not self.screen:
                self.woke_for_alert = False
            return
        self.push()

    # --- tablet control over adb ---
    async def adb(self, *args, timeout=12):
        p = await asyncio.create_subprocess_exec("adb", "-s", self.serial, *args, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(p.communicate(), timeout)
            return out.decode(errors="replace").strip()
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                p.kill()
            return ""

    async def key(self, on):
        if self.adb_ready and on != self.screen:
            self.screen = on
            await self.adb("shell", "input keyevent 224; wm dismiss-keyguard" if on else "input keyevent 223")

    async def attention(self):
        if not self.screen and self.m.locked is not True and not self.m.quiet:
            self.woke_for_alert = True
            await self.key(True)

    async def charge(self, on):
        if self.adb_ready and on != self.charging:
            await self.adb("shell", f"echo {int(on)} > {CHARGE}")
            self.charging = on

    async def setup(self):
        for _ in range(60):
            if await self.adb("shell", "getprop sys.boot_completed") == "1":
                break
            await asyncio.sleep(1.5)
        now = time.gmtime()
        tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
        await self.adb("reverse", "localabstract:fire-dashboard", f"localfilesystem:{RUN}/tablet.sock")
        await self.adb("shell", f"setprop persist.sys.timezone {tz}; date -u {time.strftime('%m%d%H%M%Y.%S', now)}; am start -n {ACTIVITY}")
        self.adb_ready, self.charging = True, None
        log.info("tablet set up over USB")

    async def watch_adb(self):
        while True:
            p = await asyncio.create_subprocess_exec("adb", "track-devices", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            try:
                while True:
                    size = int(await p.stdout.readexactly(4), 16)
                    listing = (await p.stdout.readexactly(size)).decode()
                    here = any(l.split("\t") == [self.serial, "device"] for l in listing.splitlines())
                    if here and not self.adb_ready:
                        await asyncio.sleep(1)
                        await self.setup()
                    elif not here:
                        self.adb_ready = False
            except (asyncio.IncompleteReadError, ValueError):
                self.adb_ready = False
            finally:
                with contextlib.suppress(ProcessLookupError):
                    p.kill()
            await asyncio.sleep(3)

    async def battery(self):
        while True:
            if self.adb_ready:
                with contextlib.suppress(ValueError):
                    level = int(await self.adb("shell", "cat /sys/class/power_supply/battery/capacity"))
                    if level >= CHARGE_STOP:
                        await self.charge(False)
                    elif level <= CHARGE_START or self.charging is None:
                        await self.charge(True)
            await asyncio.sleep(60)

    # --- PC state ---
    async def buses(self):
        bus = await MessageBus(negotiate_unix_fd=True).connect()
        rule = "type='signal',interface='org.freedesktop.ScreenSaver',member='ActiveChanged',path='/org/freedesktop/ScreenSaver'"
        await bus.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus", interface="org.freedesktop.DBus",
                               member="AddMatch", signature="s", body=[rule]))
        owner = await bus.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus", interface="org.freedesktop.DBus",
                                       member="GetNameOwner", signature="s", body=["org.freedesktop.ScreenSaver"]))
        owner = owner.body[0] if owner.message_type == MessageType.METHOD_RETURN else None
        bus.add_message_handler(lambda m: self.lock(m.body[0]) if m.member == "ActiveChanged" and m.sender == owner else None)
        r = await bus.call(Message(destination="org.freedesktop.ScreenSaver", path="/ScreenSaver", interface="org.freedesktop.ScreenSaver", member="GetActive"))
        if r.message_type == MessageType.METHOD_RETURN:
            self.m.locked = bool(r.body[0])
        else:
            log.warning("can't tell whether this PC is locked, so approving from the tablet stays off")

        system = await MessageBus(bus_type=BusType.SYSTEM, negotiate_unix_fd=True).connect()
        login = dict(destination="org.freedesktop.login1", path="/org/freedesktop/login1", interface="org.freedesktop.login1.Manager")

        async def inhibit():
            r = await system.call(Message(**login, member="Inhibit", signature="ssss",
                                          body=["sleep", "Claude dashboard", "Put the tablet to sleep first", "delay"]))
            return r.unix_fds[0] if r.message_type == MessageType.METHOD_RETURN and r.unix_fds else None
        hold = await inhibit()

        async def suspend(going):
            nonlocal hold
            if going:
                await self.charge(True)     # never leave charging off while nothing is watching the battery
                await self.key(False)
                if hold is not None:
                    os.close(hold)
                    hold = None
            else:
                hold = await inhibit()
                self.charging = None
        system.add_message_handler(lambda m: self.spawn(suspend(m.body[0])) and None if m.member == "PrepareForSleep" else None)
        await system.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus", interface="org.freedesktop.DBus", member="AddMatch",
                                  signature="s", body=["type='signal',sender='org.freedesktop.login1',interface='org.freedesktop.login1.Manager',member='PrepareForSleep'"]))

        monitor = await MessageBus().connect()
        # Returning True stops the library replying: the desktop drops a monitor that sends anything.
        monitor.add_message_handler(lambda m: self.desktop(m) or True)
        await monitor.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus", interface="org.freedesktop.DBus.Monitoring",
                                   member="BecomeMonitor", signature="asu",
                                   body=[["type='method_call',interface='org.freedesktop.Notifications',member='Notify'"], 0]))
        self.keep = (bus, system, monitor)
        self.push()
        ends = [asyncio.create_task(b.wait_for_disconnect()) for b in self.keep]
        await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
        await asyncio.gather(*(e for e in ends if e.done()), return_exceptions=True)
        self.m.locked = True
        raise RuntimeError("lost the desktop connection")      # systemd starts it again

    def lock(self, locked):
        self.m.locked = bool(locked)
        self.push()
        self.spawn(self.key(not locked))

    def desktop(self, m):
        """Only Claude Desktop's own notifications are kept. Everything else is dropped here."""
        if m.member != "Notify" or len(m.body) < 7:
            return
        app, title, body, hints = str(m.body[0]), m.body[3], m.body[4], m.body[6]
        entry = getattr(hints.get("desktop-entry"), "value", "")
        if app.lower() in ("claude", "claude-desktop") or "anthropic.claude" in str(entry).lower():
            title, body = str(title).strip(), str(body).strip()
            if title.lower() in ("", "claude") and 0 < len(body) <= 60:
                title, body = body, ""      # the screen already says it's Claude
            self.m.alert("desktop", title or "Claude", body or "Open Claude on your PC to read it", time.time())
            self.push()
            self.spawn(self.attention())

    async def gpu_reader(self):
        while True:
            if self.has_gpu and self.tablet and self.screen:
                try:
                    self.gpu_proc = p = await asyncio.create_subprocess_exec(
                        "nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits", "-l", "3",
                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
                    while self.tablet and self.screen and (line := await asyncio.wait_for(p.stdout.readline(), 15)):
                        with contextlib.suppress(ValueError):
                            self.gpu = [round(float(x)) for x in line.decode().split(",")]
                except (OSError, asyncio.TimeoutError):
                    pass
                finally:
                    self.gpu = None
                    if self.gpu_proc and self.gpu_proc.returncode is None:
                        self.gpu_proc.kill()
            await asyncio.sleep(3)

    def sync(self):
        """Reads what Claude Code says each session is doing."""
        now, files = time.time(), []
        for f in glob.glob(SESSIONS):
            with contextlib.suppress(OSError, ValueError):
                with open(f) as h:
                    d = json.load(h)
                if isinstance(d, dict) and psutil.pid_exists(int(d.get("pid", 0))):
                    files.append(d)
        before = self.m.snapshot()
        new = self.m.reconcile(files, now)
        self.m.expire(now)
        if self.m.snapshot() != before:
            self.push()
        if new:
            self.spawn(self.attention())

    async def prompts(self):
        """Checks often, but only while a request is open."""
        while True:
            await asyncio.sleep(0.4)
            if self.m.asks:
                self.sync()

    async def ticker(self):
        psutil.cpu_percent()
        while True:
            await asyncio.sleep(3)
            self.sync()
            if self.woke_for_alert and not self.m.asks and not self.m.alerts:
                self.woke_for_alert = False
                await self.key(False)
            if self.tablet and self.screen:
                mem = psutil.virtual_memory()
                sensors = psutil.sensors_temperatures()
                temps = next((sensors[n] for n in CPU_SENSORS if sensors.get(n)), [])
                self.send({"t": "stats", "cpu": round(psutil.cpu_percent()), "temp": round(temps[0].current) if temps else None,
                           "mem": round((mem.total - mem.available) / 2**30, 1), "memt": round(mem.total / 2**30), "gpu": self.gpu, "hasgpu": self.has_gpu})
            else:
                self.send({"t": "ping"})

    async def run(self):
        os.makedirs(RUN, mode=0o700, exist_ok=True)
        os.chmod(RUN, 0o700)
        os.umask(0o177)
        servers = []
        for name, handler, limit in (("hooks", self.hook, 8 << 20), ("tablet", self.tablet_conn, 4096)):
            path = f"{RUN}/{name}.sock"
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
            servers.append(await asyncio.start_unix_server(handler, path, limit=limit))
        os.umask(0o077)
        stop = asyncio.Event()
        for s in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(s, stop.set)
        jobs = [asyncio.create_task(c) for c in (self.ticker(), self.prompts(), self.gpu_reader(), self.buses(),
                                                 *((self.watch_adb(), self.battery()) if self.serial else ()))]
        await asyncio.wait([asyncio.create_task(stop.wait()), *jobs], return_when=asyncio.FIRST_COMPLETED)
        code = 0
        for j in jobs:
            if j.done():
                log.error("stopping: %r", j.exception())
                code = 1
        await self.charge(True)
        for ask in list(self.m.asks.values()):
            self.m._close(ask)
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        return code


def main():
    logging.basicConfig(level=logging.DEBUG if os.environ.get("DASHBOARD_DEBUG") else logging.INFO, format="%(message)s")
    with open(f"{CONF}/config.json") as f:
        conf = json.load(f)
    if sys.argv[1:] == ["--allow-charging"]:     # used by systemd after the bridge stops, however it stopped
        subprocess.run(["adb", "-s", conf["serial"], "shell", f"echo 1 > {CHARGE}"], timeout=8)
        return
    with open(f"{CONF}/secret") as f:
        token = f.read().strip()
    if len(token) < 32:
        sys.exit("the tablet secret is missing or too short")
    sys.exit(asyncio.run(Bridge(conf, token).run()))


if __name__ == "__main__":
    main()
