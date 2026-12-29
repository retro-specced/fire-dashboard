#!/usr/bin/python3 -IS
"""Antigravity hook: tells the dashboard bridge what an Antigravity session is doing.

Antigravity waits for this before it carries on, so it has to be quick. It always answers "{}", which means
"no opinion": Antigravity makes its own permission checks exactly as it would without the dashboard. Any problem
ends the same way.
"""
import hashlib, json, os, re, socket, sys, time


def clip(value, n=2000):
    """Long text is cut, because the tablet only shows it."""
    if isinstance(value, str):
        return value if len(value) <= n else value[:n] + "…"
    if isinstance(value, dict):
        return {k: clip(v, n) for k, v in list(value.items())[:40]}
    if isinstance(value, list):
        return [clip(v, n) for v in value[:40]]
    return value


def last_reply(path):
    """The reply that ended the turn. Antigravity's Stop event doesn't include it, but its log does."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 300_000))
        lines = f.read().split(b"\n")
    for line in reversed(lines):
        try:
            step = json.loads(line)
        except ValueError:
            continue
        if step.get("type") == "USER_INPUT":
            return ""
        if step.get("type") == "PLANNER_RESPONSE" and step.get("content"):
            text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", str(step["content"])[:3000])     # links become their text
            return re.sub(r"```\w*|[`*]|^#+ ", "", text, flags=re.M)[:600]
    return ""


def main():
    now = time.time()
    e = json.load(sys.stdin)
    name, conversation = e.get("hookEventName"), str(e.get("conversationId") or "")
    out = {"app": "antigravity", "event": name, "id": conversation, "root": str(e.get("rootConversationId") or conversation), "ts": now,
           "cwd": str(e.get("cwd") or next(iter(e.get("workspacePaths") or []), "")), "transcript": str(e.get("transcriptPath") or "")}
    if name == "PreInvocation":
        out["num"] = e.get("invocationNum", 0)
        out["said"] = hashlib.sha256(str(e.get("lastUserInput", "")).encode()).hexdigest()
    elif name == "PreToolUse":
        call = e.get("toolCall") or {}
        out.update(step=e.get("stepIdx"), tool=str(call.get("name", "")), args=clip(call.get("args") or {}))
    elif name == "Stop":
        out.update(reason=str(e.get("terminationReason", "")), error=str(e.get("error") or "")[:600], idle=e.get("fullyIdle") is not False)
        if out["idle"] and out["transcript"]:
            try:
                out["reply"] = last_reply(out["transcript"])
            except OSError:
                pass
    else:
        return
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "fire-dashboard", "hooks.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        s.connect(path)
        s.sendall(json.dumps(out).encode() + b"\n")


try:
    main()
except BaseException:
    pass
try:
    print("{}", flush=True)
except BaseException:
    pass
os._exit(0)
