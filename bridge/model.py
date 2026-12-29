"""What the dashboard knows. No input or output here, so it can be tested on its own."""
import json, os, re, secrets, unicodedata
from dataclasses import dataclass, field

import antigravity, cards

ANSWER_ON_PC = {"AskUserQuestion", "ExitPlanMode"}
# Commands that could press the tablet's own Approve button or use its secret. Matches the ask rules in scripts/hooks.py.
SELF_PRESS = re.compile(r"adb.*(input|sendevent)|fire-dashboard/(secret|config)|tablet\.sock|scripts/approvals", re.I | re.S)
MAX_TEXT = 1400       # longer requests can only be answered on the PC
MIN_AGE = 0.6         # seconds a request must have existed before it can be approved
DONE_AFTER = 20       # only announce turns that took at least this long
ALERT_SECONDS = {"done": 12, "error": 60, "info": 15, "needs": 600}
KEEP = 1800           # seconds a quiet Antigravity session stays on the home screen
RANK = {"waiting": 0, "error": 1, "working": 2, "done": 3, "idle": 4}


def visible(text, keep_newlines=True):
    """Show hidden characters as codes, so text can't look different from what will run."""
    out = []
    for c in str(text):
        cat = unicodedata.category(c)
        if (c == "\n" and keep_newlines) or c == " ":
            out.append(c)
        elif cat[0] == "C" or cat[0] == "Z":
            out.append({"\n": "\\n", "\t": "\\t", "\r": "\\r"}.get(c, f"\\u{ord(c):04x}"))
        else:
            out.append(c)
    return "".join(out)


def short(text, n):
    text = " ".join(str(text or "").split())
    text = visible(text, False)
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def folder(path, n=64):
    """Keeps the end of a long path, because that's the part that says where a command runs."""
    path = visible(path.replace(os.path.expanduser("~"), "~", 1), False)
    return path if len(path) <= n else "…" + path[-(n - 1):]


def describe(tool, data):
    """Everything that would run, as text. Returns (summary, text)."""
    data = dict(data) if isinstance(data, dict) else {"input": data}
    why, lines = "", []
    if tool == "Bash":
        why = short(data.pop("description", ""), 110)
        lines.append(str(data.pop("command", "")))
    elif tool in ("Edit", "Write"):
        lines.append(str(data.pop("file_path", "")))
        if tool == "Edit":
            lines += ["Remove:", str(data.pop("old_string", "")), "Add:", str(data.pop("new_string", ""))]
            if data.get("replace_all") is False:
                data.pop("replace_all")
        else:
            lines += ["Write:", str(data.pop("content", ""))]
    for k, v in data.items():
        lines.append(f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}")
    return why, visible("\n".join(lines))


@dataclass
class Session:
    id: str
    cwd: str = ""
    title: str = ""
    state: str = "idle"
    since: float = 0
    seen: float = 0
    prompt_at: float = 0
    heard: float = 0        # when the last event arrived, whatever time it carries
    note: str = ""
    prompt: str = ""        # what Claude Code says it is waiting for, if anything
    app: str = "claude"
    said: str = ""          # Antigravity: fingerprint of the last message, to notice a new one
    parts: dict = field(default_factory=dict)     # Antigravity: conversation and subagent ids -> data folder

    @property
    def project(self):
        return short(os.path.basename(self.cwd.rstrip("/")) or {"claude": "Claude Code", "antigravity": "Antigravity"}[self.app], 40)


@dataclass
class Ask:
    session: str
    tool: str
    why: str
    text: str
    ok: bool
    hash: str
    ts: float
    where: str = ""
    mode: str = ""
    pc_only: bool = False
    shown: bool = False     # a real prompt is on the PC's screen for this request
    app: str = "claude"     # an Antigravity request can only be shown, never answered
    card: dict = None       # a question or plan, for the tablet to lay out
    id: str = field(default_factory=lambda: secrets.token_hex(16))
    decision: str = None


@dataclass
class Alert:
    kind: str
    title: str
    body: str
    ts: float
    session: str = ""
    app: str = "claude"
    id: str = field(default_factory=lambda: secrets.token_hex(8))

    @property
    def until(self):
        return self.ts + ALERT_SECONDS[self.kind]


class Model:
    def __init__(self):
        self.sessions, self.asks, self.alerts = {}, {}, {}
        self.calls = {}         # Antigravity: (conversation, step) -> what it is about to do
        self.locked = None      # None means unknown, which counts as locked for approvals
        self.approvals = False  # display only until the owner turns approving on
        self.quiet = False
        self.on_close = lambda ask: None

    # --- helpers ---
    def _set(self, s, state, ts, note=""):
        if s.state != state or note != s.note:
            s.since = ts
        s.state, s.note = state, note

    def _close(self, ask, decision=None):
        if self.asks.pop(ask.id, None):
            ask.decision = decision
            self.on_close(ask)

    def _clear(self, sid):
        for a in [a for a in self.asks.values() if a.session == sid]:
            self._close(a)
        for a in [a for a in self.alerts.values() if a.session == sid]:
            del self.alerts[a.id]

    def alert(self, kind, title, body, ts, session=""):
        s = self.sessions.get(session)
        a = Alert(kind, short(title, 60), short(cards.plain(body), 480), ts, session, s.app if s else "claude")
        self.alerts[a.id] = a
        while len(self.alerts) > 8:
            del self.alerts[next(iter(self.alerts))]
        return a

    # --- Claude Code events ---
    def event(self, e, now):
        """Returns the Ask when the event needs an answer."""
        name, sid = e.get("hook_event_name"), str(e.get("session_id", ""))[:80]
        if not name or not sid:
            return None
        ts = min(float(e.get("ts", now)), now)
        if name == "SessionEnd":
            self._clear(sid)
            self.sessions.pop(sid, None)
            return None
        s = self.sessions.setdefault(sid, Session(sid, since=ts))
        if name != "PermissionRequest" and ts < s.seen:
            return None     # background hooks can arrive late and out of order
        s.seen = max(ts, s.seen)
        s.heard = now
        s.cwd = str(e.get("cwd") or s.cwd)
        if name == "UserPromptSubmit":
            self._clear(sid)
            s.prompt_at = ts
            self._set(s, "working", ts)
        elif name == "PermissionRequest":
            return self._ask(s, e, ts)
        elif name in ("PostToolUse", "PostToolUseFailure"):
            for a in [a for a in self.asks.values() if a.session == sid]:
                if a.tool == e.get("tool_name") and a.hash == e.get("input_hash") and a.ts <= ts:
                    self._close(a)
            if not self._waiting(sid):
                self._clear(sid)
                self._set(s, "working", ts)
        elif name == "Stop":
            self._clear(sid)
            if e.get("background"):
                self._set(s, "working", ts, "In background")
            else:
                self._set(s, "done", ts)
                if s.prompt_at and ts - s.prompt_at >= DONE_AFTER:
                    self.alert("done", s.project, e.get("last_assistant_message"), ts, sid)
        elif name == "StopFailure":
            self._clear(sid)
            self._set(s, "error", ts)
            self.alert("error", s.project, e.get("last_assistant_message") or e.get("error"), ts, sid)
        elif name == "Interrupt":
            self._clear(sid)
            self._set(s, "idle", ts)
        elif name == "Notification":
            self._notification(s, e, ts)
        return None

    def _waiting(self, sid):
        return any(a.session == sid and a.shown for a in self.asks.values())

    def _ask(self, s, e, ts):
        tool = str(e.get("tool_name", ""))
        why, text = describe(tool, e.get("tool_input"))
        pc_only = bool(SELF_PRESS.search(json.dumps(e.get("tool_input"), ensure_ascii=False)))
        ok = tool not in ANSWER_ON_PC and not pc_only and 0 < len(text) <= MAX_TEXT
        if tool == "AskUserQuestion":
            why, text = "Claude has a question for you", ""
        elif tool == "ExitPlanMode":
            why, text = "A plan is ready to review", ""
        card = cards.question(e.get("tool_input"), short) if tool == "AskUserQuestion" else cards.plan(e.get("tool_input"), short) if tool == "ExitPlanMode" else None
        a = Ask(s.id, visible(tool, False)[:80], why, text[:MAX_TEXT], ok, str(e.get("input_hash", "")), ts,
                folder(s.cwd), str(e.get("permission_mode", "")), pc_only, card=card)
        self.asks[a.id] = a
        while len(self.asks) > 20:
            self._close(next(iter(self.asks.values())))
        return a

    def _sync(self, s, f, now):
        """Follows Claude Code's own status, so cards show only while a real prompt is on the PC.

        Claude Code also sends PermissionRequest for calls that auto mode is still reviewing. Approving
        one of those would skip the review, so such a request stays hidden. Returns newly shown requests.
        """
        status, changed = f.get("status"), f.get("statusUpdatedAt", 0) / 1000
        mine = [a for a in self.asks.values() if a.session == s.id]
        if status == "waiting":
            s.prompt = str(f.get("waitingFor") or "")
            fresh = [a for a in mine if not a.shown and changed >= a.ts - 1]
            # Only in these modes is every open request a prompt. In others, two open requests are ambiguous.
            if fresh and (len(mine) == 1 or all(a.mode in ("default", "acceptEdits") for a in mine)):
                for a in fresh:
                    a.shown = True
                self._set(s, "waiting", now)
                return fresh
            if s.state in ("working", "idle", "done") and changed > s.since:
                self._set(s, "waiting", changed)
            return []
        s.prompt = ""
        if status in ("busy", "idle"):
            for a in mine:
                if a.shown:
                    self._close(a)
            for i in [i for i, a in self.alerts.items() if a.session == s.id and a.kind == "needs" and changed > a.ts]:
                del self.alerts[i]
            if s.state == "waiting" and changed > s.since:
                self._set(s, "working" if status == "busy" else "idle", now)
        return []

    def _notification(self, s, e, ts):
        kind = e.get("notification_type", "")
        if kind in ("permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"):
            if not self._waiting(s.id):
                self._set(s, "waiting", ts)
                self.alert("needs", s.project, e.get("message"), ts, s.id)
        elif kind.startswith("quota_"):
            self.alert("info", s.project, e.get("message"), ts, s.id)

    # --- Antigravity ---
    def antigravity_event(self, e, now):
        """Follows an Antigravity session. Subagents count as part of the conversation that started them."""
        cid, root, ts = str(e.get("id", ""))[:80], str(e.get("root", ""))[:80], min(float(e.get("ts", now)), now)
        folder_ = antigravity.data_folder(str(e.get("transcript", "")), cid)
        if not cid or not root:
            return
        sid = "antigravity:" + root
        if e.get("event") == "SessionEnd":      # only the demo sends this, Antigravity has no such event
            self._clear(sid)
            self.sessions.pop(sid, None)
            return
        s = self.sessions.setdefault(sid, Session(sid, since=ts, app="antigravity"))
        s.seen = max(ts, s.seen)
        if folder_:
            s.parts[cid] = folder_
        name, main = e.get("event"), cid == root
        if main:
            s.cwd = str(e.get("cwd") or s.cwd)
        if name == "PreInvocation":
            if main and e.get("num") == 0 and (s.said != e.get("said") or s.state != "working"):
                self._clear(sid)
                s.said, s.prompt_at = str(e.get("said", "")), ts
            self._set(s, "working", ts)
        elif name == "PreToolUse" and isinstance(e.get("step"), int):
            self.calls[cid, e["step"]] = (str(e.get("tool", ""))[:80], e.get("args"), str(e.get("cwd") or s.cwd))
            while len(self.calls) > 100:
                del self.calls[next(iter(self.calls))]
        elif name == "Stop" and main:
            reason = str(e.get("reason", ""))
            self._clear(sid)
            if reason == "ERROR" or reason.startswith("MAX_"):
                self._set(s, "error", ts)
                self.alert("error", s.project, e.get("error") or "Antigravity reached a limit and stopped", ts, sid)
            elif reason == "USER_CANCELED":
                self._set(s, "idle", ts)
            elif not e.get("idle"):
                self._set(s, "working", ts, "In background")
            else:
                self._set(s, "done", ts)
                if s.prompt_at and ts - s.prompt_at >= DONE_AFTER:
                    self.alert("done", s.project, e.get("reply"), ts, sid)

    def antigravity_sync(self, status, now):
        """status is what antigravity.read() found. Returns requests that have just appeared on the PC."""
        new = []
        for sid, s in [(i, s) for i, s in self.sessions.items() if s.app == "antigravity"]:
            root = status.get(sid.split(":", 1)[1], {})
            s.title = short(root.get("title") or s.title, 60)
            waiting = {(c, step) for c in s.parts for step in status.get(c, {}).get("waiting", ())}
            unread = {c for c in s.parts if c not in status}
            mine = {a.hash: a for a in self.asks.values() if a.session == sid}
            for c, step in waiting:
                key = f"{c}:{step}"
                if key not in mine:
                    tool, args, cwd = self.calls.get((c, step), ("", {}, s.cwd))
                    label, why, text = antigravity.describe(tool, args) if tool else ("", "Open Antigravity to see what it needs", "")
                    a = Ask(sid, label, short(why, 110), visible(text)[:MAX_TEXT], False, key, now, folder(cwd), shown=True, app="antigravity",
                            card=cards.question(args, short) if tool in antigravity.QUESTIONS else None)
                    self.asks[a.id] = a
                    new.append(a)
                    self._set(s, "waiting", now)
            for key, a in mine.items():
                c, step = key.rsplit(":", 1)
                if (c, int(step)) not in waiting and c not in unread:
                    self._close(a)
            if s.state == "waiting" and not self._waiting(sid):
                self._set(s, "working", now)
            if s.state == "working" and not s.note and root.get("run") == "IDLE" and now - s.seen > 5 and now - s.since > 5:
                self._set(s, "idle", now)       # it stopped without telling the hook, for example when the app was closed
            if s.state == "working" and not root and now - s.seen > KEEP:
                self._set(s, "idle", s.seen)    # nothing heard and nothing to read, so don't claim it's still busy
            if s.state in ("done", "idle", "error") and now - max(s.seen, s.since) > KEEP:
                self._clear(sid)
                del self.sessions[sid]
        return new

    # --- the tablet ---
    def decide(self, ask_id, decision, now):
        """Applies a tap. Returns True only if it counted."""
        a = self.asks.get(ask_id) if isinstance(ask_id, str) else None
        if a is None or decision not in ("allow", "deny"):
            return False
        s = self.sessions.get(a.session)
        if not a.shown or s is None or a.app != "claude":
            return False
        if decision == "allow" and (self.locked is not False or not a.ok or now - a.ts < MIN_AGE or "permission" not in s.prompt):
            return False
        if a.tool in ANSWER_ON_PC or not self.approvals:
            return False
        self._close(a, decision)
        if not self._waiting(s.id):
            self._set(s, "working", now)
        return True

    def next_expiry(self):
        return min((a.until for a in self.alerts.values()), default=None)

    def restart_alerts(self, now):
        """Gives alerts their full time again, for when the tablet had to wake up to show them."""
        for a in self.alerts.values():
            a.ts = now

    def expire(self, now):
        old = [i for i, a in self.alerts.items() if now >= a.until]
        for i in old:
            del self.alerts[i]
        for s in self.sessions.values():
            if s.state == "done" and now - s.since > 1800:
                self._set(s, "idle", s.since)
        return bool(old)

    def reconcile(self, files, now):
        """Uses Claude Code's own session files for names, real prompts and sessions that vanished.

        Returns requests that have just appeared on the PC's screen.
        """
        new = []
        for f in files:
            sid = str(f.get("sessionId", ""))
            if not sid:
                continue
            s = self.sessions.get(sid)
            if s is None:
                s = self.sessions[sid] = Session(sid, since=f.get("statusUpdatedAt", now * 1000) / 1000)
                s.state = "working" if f.get("status") == "busy" else "idle"
            s.cwd = s.cwd or str(f.get("cwd", ""))
            s.title = short(f.get("name", ""), 60)
            new += self._sync(s, f, now)
            changed = f.get("statusUpdatedAt", 0) / 1000
            if f.get("status") == "idle" and s.state == "working" and not s.note and changed > s.seen and now - changed > 4:
                self._clear(sid)
                self._set(s, "idle", changed)
        alive = {str(f.get("sessionId", "")) for f in files}
        for sid in [i for i, s in self.sessions.items() if s.app == "claude" and i not in alive and now - max(s.heard, s.since) > 60 and not self._waiting(i)]:
            self._clear(sid)
            del self.sessions[sid]
        return new

    def snapshot(self):
        ss = sorted(self.sessions.values(), key=lambda s: (RANK[s.state], -s.since))
        name = lambda sid: self.sessions[sid].project if sid in self.sessions else "Claude Code"
        return {"t": "state", "locked": self.locked is not False, "lockknown": self.locked is not None, "can": self.approvals, "quiet": self.quiet,
                "sessions": [{"id": s.id, "a": s.app, "p": s.project, "n": s.title, "s": s.state, "at": int(s.since), "x": s.note} for s in ss[:12]],
                "asks": [{"id": a.id, "a": a.app, "card": a.card, "p": name(a.session), "tool": a.tool, "why": a.why, "where": a.where, "text": a.text, "ok": a.ok, "pc": a.pc_only} for a in reversed(self.asks.values()) if a.shown],      # newest first
                "alerts": [{"id": a.id, "a": a.app, "k": a.kind, "title": a.title, "body": a.body,
                            "n": self.sessions[a.session].title if a.kind == "needs" and a.session in self.sessions else "",
                            "until": a.until, "for": ALERT_SECONDS[a.kind]} for a in self.alerts.values()]}
