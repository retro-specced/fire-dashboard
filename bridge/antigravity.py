"""Reads what Antigravity records about its own sessions. Read only, and only status numbers and titles."""
import os, re, sqlite3

HOME = os.path.expanduser("~/.gemini")
ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
WAITING = 9        # CORTEX_STEP_STATUS_WAITING: the step is waiting for an answer on the PC
QUESTIONS = {"ask_question"}


def data_folder(transcript, conversation):
    """The app, the IDE and the command-line tool each keep their own folder. Returns None for anything unexpected."""
    if not ID.fullmatch(conversation):
        return None
    folder = transcript.split("/brain/" + conversation + "/")[0]
    if folder == transcript or os.path.dirname(folder) != HOME or ".." in folder:
        return None
    return folder


def _open(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=0.2)


def read(folder, conversations):
    """Returns {conversation: {"waiting": [step, ...], "run": status, "title": title}}. Leaves out what it can't read."""
    out = {}
    for c in conversations:
        try:
            db = _open(f"{folder}/conversations/{c}.db")
            try:
                out[c] = {"waiting": [r[0] for r in db.execute("select idx from steps where status = ?", (WAITING,))]}
            finally:
                db.close()
        except sqlite3.Error:
            pass
    try:
        db = _open(f"{folder}/conversation_summaries.db")
        try:
            for c in out:
                row = db.execute("select status, title from conversation_summaries where conversation_id = ?", (c,)).fetchone()
                if row:
                    out[c].update(run=str(row[0]).replace("CASCADE_RUN_STATUS_", ""), title=str(row[1]))
        finally:
            db.close()
    except sqlite3.Error:
        pass
    return out


def describe(tool, args):
    """Returns (label, summary, text) for the request card."""
    args = dict(args) if isinstance(args, dict) else {}
    why = args.pop("toolSummary", "")
    if tool in QUESTIONS:
        return "Question", "Antigravity has a question for you", ""
    if tool == "run_command":
        label = "Command outside the sandbox" if args.pop("BypassSandbox", False) else "Command"
        lines = [str(args.pop("CommandLine", ""))]
        for timing in ("WaitMsBeforeAsync", "NotificationTimeoutSeconds"):     # no effect on what runs
            args.pop(timing, None)
    elif tool == "write_file":
        label, lines = "Write a file", [str(args.pop("Path", "")), "Write:", str(args.pop("Content", ""))]
    elif tool == "edit_file":
        label, lines = "Edit a file", [str(args.pop("Path", "")), "Remove:", str(args.pop("Target", "")), "Add:", str(args.pop("Replacement", ""))]
    elif tool == "call_mcp_tool":
        label, lines = "MCP tool", [f"{args.pop('ServerName', '')}/{args.pop('ToolName', '')}"]
    else:
        label, lines = tool.replace("_", " ").capitalize() or "Action", []
    return label, why, "\n".join(lines + [f"{k}: {v}" for k, v in args.items()])
