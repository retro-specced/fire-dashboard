#!/usr/bin/python3
"""Manages the dashboard's part of ~/.claude/settings.json and leaves everything else alone.

  hooks.py show     print what "add" would change, without changing it
  hooks.py add      add the hooks and ask rules (makes a backup first)
  hooks.py remove   take them out again (makes a backup first)
"""
import difflib, json, os, shutil, sys, tempfile, time

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bridge", "hook.py")
PATH = os.path.realpath(os.path.expanduser("~/.claude/settings.json"))
MARK = " --fire-dashboard"      # lets us find our own hooks again, even if this folder has moved
EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest", "PostToolUse", "PostToolUseFailure",
          "Notification", "Stop", "StopFailure", "Interrupt")

# Claude Code asks before these, even in auto mode, because they could press the tablet's own Approve button,
# use its secret or turn approving on. Matches SELF_PRESS in bridge/model.py.
ASK = ("Bash(*adb*input*)", "Bash(*adb*sendevent*)", "Bash(*fire-dashboard/secret*)", "Bash(*fire-dashboard/config*)",
       "Bash(*tablet.sock*)", "Bash(*scripts/approvals*)", "Edit(~/.config/fire-dashboard/**)")


ADDED = os.path.expanduser("~/.config/fire-dashboard/added-rules.json")     # so we never remove a rule you already had


def ours():
    try:
        with open(ADDED) as f:
            return [r for r in json.load(f) if r in ASK]
    except (OSError, ValueError):
        return []


def change(data, add):
    hooks = data.pop("hooks", {})
    for name in list(hooks):
        for group in hooks[name]:
            group["hooks"] = [h for h in group.get("hooks", []) if not h.get("command", "").endswith(MARK)]
        hooks[name] = [g for g in hooks[name] if g["hooks"]]
        if not hooks[name]:
            del hooks[name]
    if add:
        for name in EVENTS:
            h = {"type": "command", "command": f'"{HOOK}"{MARK}', "timeout": 600 if name == "PermissionRequest" else 5}
            if name not in ("PermissionRequest", "SessionEnd"):
                h["async"] = True
            hooks.setdefault(name, []).append({"hooks": [h]})
    if hooks:
        data["hooks"] = hooks
    perms = data.get("permissions", {})
    ask = [r for r in perms.pop("ask", []) if r not in ours()]
    added = [r for r in ASK if r not in ask] if add else []
    ask += added
    if ask:
        perms["ask"] = ask
    if perms:
        data["permissions"] = perms
    else:
        data.pop("permissions", None)
    return data, added


def main(action):
    if any(c in HOOK for c in '"$`\\\n'):
        sys.exit("This folder's path contains characters that aren't safe in a hook command. Move it somewhere simpler.")
    try:
        with open(PATH) as f:
            old = f.read()
    except FileNotFoundError:
        old = "{}\n"
    try:
        before = json.loads(old)
    except ValueError:
        sys.exit(f"{PATH} isn't valid JSON, so nothing was changed. Fix that first.")
    text = lambda d: json.dumps(d, indent=2, ensure_ascii=False) + "\n"
    data, added = change(json.loads(old), action != "remove")
    new = text(data)
    if json.loads(new) == before:
        return print("Nothing to change.")
    if action == "show":
        return print("".join(difflib.unified_diff(text(before).splitlines(True), new.splitlines(True), "now", "after", n=1)))
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH))
    with os.fdopen(fd, "w") as f:
        f.write(new)
    if os.path.exists(PATH):
        backup = f"{PATH}.before-fire-dashboard-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(PATH, backup)
        shutil.copymode(PATH, tmp)
        print("Backup:", backup)
    os.makedirs(os.path.dirname(ADDED), mode=0o700, exist_ok=True)
    with open(ADDED, "w") as f:
        json.dump(added, f)
    os.replace(tmp, PATH)
    print("Updated", PATH)


if len(sys.argv) != 2 or sys.argv[1] not in ("show", "add", "remove"):
    sys.exit(__doc__)
main(sys.argv[1])
