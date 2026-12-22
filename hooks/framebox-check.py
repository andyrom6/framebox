#!/usr/bin/env python3
"""Hook for Claude Code and Codex: a new look starts from the design skill.

PreToolUse, once per session: when the user asked for a new page, look or redesign and the design skill was not read,
deny the first UI edit and say so. Everything else passes: small UI fixes, throwaway pages, and any failure in here.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

UI_EXT = {".tsx", ".jsx", ".vue", ".svelte", ".astro", ".html", ".css", ".scss"}
SCRIPT_EXT = {".js", ".mjs", ".ts"}  # UI only in a front-end project
STATE = Path.home() / ".cache" / "framebox-hook"

# "redesign" with its usual misspellings. Plain "design" is left out: it is in most UI requests, small ones too.
ASKED = re.compile(r"\bre-?de[isgn]{3,5}(ed|ing)?\b|\bnew (look|design)\b|\blanding page\b|\bnew (web)?(site|page)\b"
                   r"|\bdesign (me )?(a|an|the) (new )?(\w+ )?(page|site|website|app|screen|dashboard)\b"
                   r"|\blooks? (so |like |really )*(\w+ )?(ass|bad|ugly|plain|better|modern)\b", re.I)
UI_NAME = r"[\w./~@()\[\]-]+\.(?:tsx|jsx|vue|svelte|astro|html|css|scss|mjs|js|ts)\b"
SHELL_TARGET = re.compile(r"(?:>>?|\btee(?: -a)?)\s*[\"']?(" + UI_NAME + ")")
SHELL_IN_PLACE = re.compile(r"\bsed\s+(?:-\w+\s+)*-i|\bperl\s+-\w*i|write_text\(|writeFile|open\([^)]*,\s*[\"'][wa]")
PATCH_TARGET = re.compile(r"^\*\*\* (?:Add|Update) File: (.+)$", re.M)

REASON = """Design check (once per session): Andy asked for a new look and the design skill was not read yet.
Read ~/.agents/skills/design-workflow/SKILL.md, follow "New page, new look or redesign", then retry this edit.
If this edit is only a small fix, just retry it."""


def is_ui(path: Path, cwd: Path) -> bool:
    """A UI file of a project. A page outside the working folder and outside any repository is a throwaway."""
    inside = cwd in path.parents and "node_modules" not in path.parts
    if "framebox" in path.parts or not (inside or any((p / ".git").exists() for p in path.parents)):
        return False
    if path.suffix in UI_EXT:
        return True
    if path.suffix in SCRIPT_EXT and not re.search(r"\.(test|config)\.\w+$", path.name):
        return any((cwd / f).exists() for f in ("index.html", "components.json"))
    return False


def writes_ui(tool: str, args: dict, cwd: Path) -> bool:
    """Whether a tool call writes a UI file of the project."""
    command = args.get("command") if isinstance(args.get("command"), str) else ""
    if args.get("file_path"):
        names = [args["file_path"]] if tool in ("Edit", "Write", "MultiEdit") else []
    elif "*** Begin Patch" in command:
        names = PATCH_TARGET.findall(command)
    else:
        names = SHELL_TARGET.findall(command)
        if SHELL_IN_PLACE.search(command):
            names += re.findall(UI_NAME, command)
    moved = re.search(r"(?:^|&&|;|\n)\s*cd\s+[\"']?([^\s\"';&]+)", command)
    base = cwd / os.path.expanduser(moved.group(1)) if moved else cwd
    return any(is_ui(Path(os.path.normpath(base / os.path.expanduser(n.strip()))), cwd) for n in names)


def read_session(transcript: str | None) -> tuple[str, str]:
    """(the agent's own calls, what the user typed), from a Claude Code or Codex transcript. Instructions name the
    skill too, so only calls count as reading it."""
    calls, said = [], []
    if not transcript or not Path(transcript).is_file():
        return "", ""
    for line in Path(transcript).read_text(errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("isMeta"):
            continue
        item = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if item.get("type") in ("function_call", "custom_tool_call"):  # Codex
            calls.append(str(item.get("input") or item.get("arguments") or ""))
            continue
        message = item if item.get("type") == "message" else row.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        parts = [{"type": "text", "text": content}] if isinstance(content, str) else content
        for part in parts if isinstance(parts, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use":
                calls.append(json.dumps(part.get("input") or {}))
            elif part.get("type") in ("text", "input_text") and message.get("role") == "user":
                text = part.get("text") or ""
                if not text.lstrip().startswith(("<", "# AGENTS", "This session is being continued")):
                    said.append(text)
    return "\n".join(calls), "\n".join(said)


def decide(data: dict, state: Path = STATE) -> dict | None:
    """Return the hook's JSON output, or None to let the call through."""
    cwd = Path(data.get("cwd") or os.getcwd())
    if data.get("hook_event_name") == "Stop" or not writes_ui(data.get("tool_name") or "", data.get("tool_input") or {}, cwd):
        return None
    seen = state / str(data.get("session_id") or "unknown")
    if seen.exists():
        return None
    calls, said = read_session(data.get("transcript_path"))
    if not ASKED.search(said) or "design-workflow/SKILL.md" in calls or '"design-workflow"' in calls:
        return None
    state.mkdir(parents=True, exist_ok=True)
    seen.touch()
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": REASON}}


def self_test() -> None:
    import itertools
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        st, proj, tr, ids = d / "state", d / "proj", d / "t.jsonl", itertools.count()
        (proj / ".git").mkdir(parents=True)
        (proj / "index.html").write_text("")

        def run(tool="Write", session=None, event="PreToolUse", **args):
            if "file" in args:
                args = {"file_path": str(proj / args["file"])}
            return decide({"session_id": session or f"s{next(ids)}", "cwd": str(proj), "transcript_path": str(tr),
                           "hook_event_name": event, "tool_name": tool, "tool_input": args}, st) is not None

        def log(*calls, user):
            rows = [{"message": {"role": "user", "content": user}}]
            rows += [{"message": {"role": "assistant", "content": [{"type": "tool_use", "name": n, "input": a}]}} for n, a in calls]
            tr.write_text("\n".join(map(json.dumps, rows)))

        for ask in ("fix the total", "the design of this button is off, fix the padding", "follow DESIGN.md"):
            log(user=ask)
            assert not run(file="app.js") and not run(file="styles.css"), "small job passes: " + ask
        for ask in ("redesign it", "i need a whoel redeisgn", "that looks straight ass", "make a landing page",
                    "design me a pricing page", "give it a new look"):
            log(user=ask)
            assert run(file="app.js"), "new look is stopped: " + ask
        assert run(file="app.js", session="a") and not run(file="styles.css", session="a"), "once a session"
        assert not run(file="server.py") and not run(file="pay.test.mjs") and not run("Read", file="app.js"), "not a UI edit"
        assert not run(event="Stop"), "never at the end of a turn"
        for cmd in ("cat > app.js <<'EOF'\nx\nEOF", "sed -i '' 's/a/b/' styles.css", "cd src && echo x >> a.css",
                    "python3 - <<'E'\np='app.js'; open(p,'w').write(s)\nE", "echo x | tee index.html"):
            assert run("Bash", command=cmd), "shell write caught: " + cmd
        for cmd in ("cat app.js", "git diff app.js > /tmp/x.txt", f"cat > {d}/mock.html <<'E'\nE",
                    f"cd {d} && cat > a.html <<'E'\nE", "node --check app.js 2>&1 | tail -3"):
            assert not run("Bash", command=cmd), "shell read or throwaway passes: " + cmd
        patch = "*** Begin Patch\n*** Update File: app.js\n+x\n*** End Patch"
        assert run("apply_patch", command=patch), "Codex patch"
        log(("Read", {"file_path": "/x/design-workflow/SKILL.md"}), user="redesign it")
        assert not run(file="app.js"), "skill read passes"
        rows = [{"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "redesign it"}]}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": "cat /x/design-workflow/SKILL.md"}}]
        tr.write_text(json.dumps(rows[0]))
        assert run("apply_patch", command=patch), "Codex request is read"
        tr.write_text("\n".join(map(json.dumps, rows)))
        assert not run("apply_patch", command=patch), "Codex log is read"
    print("self-test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        sys.exit(0)
    try:
        out = decide(json.load(sys.stdin))
        if out:
            print(json.dumps(out))
    except Exception:
        pass
    sys.exit(0)
