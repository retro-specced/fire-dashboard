#!/usr/bin/python3
"""Manages the dashboard's entry in Antigravity's ~/.gemini/config/hooks.json and leaves everything else alone.

  antigravity.py show     print what "add" would change, without changing it
  antigravity.py add      connect Antigravity to the dashboard (backs up an existing file first)
  antigravity.py remove   disconnect it again
"""
import difflib, json, os, shutil, sys, tempfile, time

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bridge", "antigravity_hook.py")
FOLDER = os.path.expanduser("~/.gemini/config")
PATH = os.path.join(FOLDER, "hooks.json")
NAME = "fire-dashboard"


def entry():
    run = {"type": "command", "command": f'"{HOOK}"', "timeout": 5}
    return {"PreInvocation": [run], "PreToolUse": [{"matcher": "*", "hooks": [run]}], "Stop": [run]}


def main(action):
    if any(c in HOOK for c in '"$`\\\n'):
        sys.exit("This folder's path contains characters that aren't safe in a hook command. Move it somewhere simpler.")
    if not os.path.isdir(FOLDER):
        return print("Antigravity isn't set up on this PC, so there's nothing to do.")
    try:
        with open(PATH) as f:
            old = f.read()
    except FileNotFoundError:
        old = None
    try:
        before = json.loads(old) if old and old.strip() else {}
        assert isinstance(before, dict)
    except (ValueError, AssertionError):
        sys.exit(f"{PATH} isn't in the expected format, so nothing was changed.")
    after = {k: v for k, v in before.items() if k != NAME}
    if action != "remove":
        after[NAME] = entry()
    if after == before:
        return print("Nothing to change.")
    text = lambda d: json.dumps(d, indent=2, ensure_ascii=False) + "\n"
    if action == "show":
        return print("".join(difflib.unified_diff(text(before).splitlines(True), text(after).splitlines(True), "now", "after", n=1)))
    if old is not None and before:
        backup = f"{PATH}.before-{NAME}-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(PATH, backup)
        print("Backup:", backup)
    if not after:
        os.unlink(PATH)         # it only ever held our entry
        return print("Removed", PATH)
    fd, tmp = tempfile.mkstemp(dir=FOLDER)
    with os.fdopen(fd, "w") as f:
        f.write(text(after))
    os.chmod(tmp, 0o600 if old is None else os.stat(PATH).st_mode & 0o777)
    os.replace(tmp, PATH)
    print("Updated", PATH)


if len(sys.argv) != 2 or sys.argv[1] not in ("show", "add", "remove"):
    sys.exit(__doc__)
main(sys.argv[1])
