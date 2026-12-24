#!/usr/bin/python3 -IS
"""Claude Code hook: hands an event to the dashboard bridge.

It must never slow down or break Claude Code. Any problem ends silently with
exit code 0 and no output, so Claude Code carries on as if no hook existed.
"""
import hashlib, json, os, socket, sys, time

KEEP = ("session_id", "hook_event_name", "cwd", "notification_type", "message", "title", "error",
        "source", "reason", "tool_name", "last_assistant_message", "agent_id", "agent_type", "permission_mode")


def main():
    now = time.time()
    event = json.load(sys.stdin)
    out = {k: event[k] for k in KEEP if k in event}
    out["ts"] = now
    asking = event.get("hook_event_name") == "PermissionRequest"
    if isinstance(out.get("last_assistant_message"), str):
        out["last_assistant_message"] = out["last_assistant_message"][:600]
    if "tool_input" in event:
        raw = json.dumps(event["tool_input"], sort_keys=True).encode()
        out["input_hash"] = hashlib.sha256(raw).hexdigest()
        if asking:
            out["tool_input"] = event["tool_input"]
    if event.get("background_tasks"):
        out["background"] = len(event["background_tasks"])
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "fire-dashboard", "hooks.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        s.connect(path)
        s.sendall(json.dumps(out).encode() + b"\n")
        if not asking:
            return
        s.settimeout(590)
        reply = s.makefile("rb").readline(65536)
    decision = json.loads(reply)["decision"]
    if decision not in ("allow", "deny"):
        return
    answer = {"behavior": decision}
    if decision == "deny":
        answer["message"] = "Denied from the dashboard tablet."
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": answer}}))


try:
    main()
    sys.stdout.flush()
except BaseException:
    pass
os._exit(0)
