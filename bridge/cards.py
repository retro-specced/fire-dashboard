"""Turns a question or a plan into something the tablet can lay out. No input or output, and never raises."""
import re

MAX_QUESTIONS, MAX_OPTIONS, MAX_SECTIONS = 4, 6, 12


def plain(text):
    """Markdown without its symbols, because the tablet shows plain text."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", str(text or ""))       # links become their text
    text = re.sub(r"^\s{0,3}(#{1,6}\s+|>\s?)", "", text, flags=re.M)
    return re.sub(r"```\w*|`|\*\*|__", "", text)


def _option(o):
    if isinstance(o, dict):
        return [o.get("label") or o.get("text") or o.get("title") or o.get("option") or "", o.get("description") or ""]
    return [o, ""]


def question(data, clean):
    """Claude Code and Antigravity both send {"questions": [{"question", "options"}]}. Returns None if there's nothing to show."""
    listed = data.get("questions") if isinstance(data, dict) else None
    out = []
    for q in listed if isinstance(listed, list) else []:
        if not isinstance(q, dict) or not q.get("question"):
            continue
        options = [[clean(plain(part), n) for part, n in zip(_option(o), (90, 320))] for o in (q.get("options") or []) if o]
        shown = [o for o in options if o[0]]
        if len(shown) > MAX_OPTIONS:
            shown = shown[:MAX_OPTIONS - 1] + [[f"{len(shown) - MAX_OPTIONS + 1} more options", "See them on your PC."]]
        out.append({"q": clean(plain(q["question"]), 900), "o": shown})
    if not out:
        return None
    return {"k": "question", "qs": out[:MAX_QUESTIONS], "n": len(out)}


def plan(data, clean):
    """The plan's title, its opening paragraph and its section names."""
    text = data.get("plan") if isinstance(data, dict) else None
    if not isinstance(text, str) or not text.strip():
        return None
    title, intro, sections, code = "", "", [], False
    for block in re.split(r"\n\s*\n", text[:60_000]):
        for line in block.strip().split("\n"):
            if line.lstrip().startswith("```"):
                code = not code
                continue
            heading = None if code else re.match(r"(#{1,2})\s+(.+)", line)
            if heading and len(heading[1]) == 1 and not title:
                title = heading[2]
            elif heading and len(heading[1]) == 2:
                sections.append(clean(plain(heading[2]), 60))
        first = block.strip()
        if not intro and not code and first and not re.match(r"#|[-*+] |\d+[.)] |\||>|```|---", first):
            intro = first
    if not (title or intro or sections):
        return None
    return {"k": "plan", "title": clean(plain(title), 160), "intro": clean(plain(intro), 600), "s": sections[:MAX_SECTIONS], "n": len(sections)}
