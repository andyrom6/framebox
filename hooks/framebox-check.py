#!/usr/bin/env python3
"""Hook for Claude Code and Codex: UI work goes through the design skill, with proof.

PreToolUse, once per session, before the first UI edit (edit tools, apply_patch or a shell command that writes UI
files): deny it and list what has not been done yet. Stop, once per session: after a new look was built, send the agent
back if the page was never judged beside real sites. Every later call passes, so a small tweak costs one retry.
Never blocks on errors: any failure exits 0 (no decision).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

UI_EXT = {".tsx", ".jsx", ".vue", ".svelte", ".astro", ".html", ".css", ".scss"}
SCRIPT_EXT = {".js", ".mjs", ".ts"}  # UI only in a front-end project
SEARCHED = ("shadcn@latest search", "shadcn search", "search_items_in_registries", "list_items_in_registries",
            "view_items_in_registries")
PARTS = ("taste-skill/SKILL.md", "hallmark/SKILL.md", "impeccable/SKILL.md", "impeccable/reference/", "astryx ")
STATE = Path.home() / ".cache" / "framebox-hook"

# "design" with its usual misspellings, but not the file name DESIGN.md.
ASKED = re.compile(r"\b(re)?de[isgn]{3,5}(ed|ing)?\b(?!\.md)|\bnew look\b|\blanding page\b|\bnew (web)?(site|page)\b"
                   r"|\blooks? (so |like |really )*(\w+ )?(ass|bad|ugly|plain|better|modern)\b", re.I)
UI_NAME = r"[\w./~@()\[\]-]+\.(?:tsx|jsx|vue|svelte|astro|html|css|scss|mjs|js|ts)\b"
SHELL_TARGET = re.compile(r"(?:>>?|\btee(?: -a)?)\s*[\"']?(" + UI_NAME + ")")
SHELL_IN_PLACE = re.compile(r"\bsed\s+(?:-\w+\s+)*-i|\bperl\s+-\w*i|write_text\(|writeFile|open\([^)]*,\s*[\"'][wa]")
PATCH_TARGET = re.compile(r"^\*\*\* (?:Add|Update) File: (.+)$", re.M)

INTRO = "Design check (once per session, before the first UI edit). Still to do:"
SKILL_STEP = """- Read ~/.agents/skills/design-workflow/SKILL.md. For a new page, a new look or a redesign, follow its section
  "The order for a new look or a redesign", also when the job sounds quick."""
SEARCH_STEP = """- Framebox check: search every library for each section you need, one plain word or two per search (hero,
  testimonial, empty state), not the whole brief. Run it exactly like this, with no cd in front; it only reads:
  npx shadcn@latest search -q "<words>" -c ~/src/framebox -l 20
  Read two or three fits: npx shadcn@latest view @<registry>/<item> -c ~/src/framebox
  React project with a shadcn components.json: install the best one. Anything else: rebuild its markup and styles in
  this project's own stack, never add React for it. Say in your reply which item you used or that none fit."""
REFS_STEP = """- New look: photograph three real, well-designed sites in the same trade or with the same job, then open the sheet:
  ~/.agents/skills/design-workflow/scripts/design-refs shot <project> <url> <url> <url>
  For an app screen, real apps: design-refs app <project> "<app name>" "<app name>" "<app name>"
  A site you only remember or read about is not a reference."""
PART_STEP = """- New look: read the design part the skill's table names for this job (shop, company or marketing site: Taste,
  ~/.claude/skills/taste-skill/SKILL.md; new app screen: Hallmark or Astryx; existing screens: Impeccable) and use
  its picture and type rules."""
DESIGN_STEP = """- New look: render three different directions as throwaway pages outside the project and look at their pictures.
  Show them to the user and let them pick; if they are away or told you to choose, pick one and say why. Then write
  the choice, the reasons and what was turned down in DESIGN.md, and build the page.
  Reading about these steps is not doing them. A page you could finish quickly is not a reason to skip them."""
OUTRO = "If this edit is a small tweak with no new component, effect or look, just retry it."
STOP_STEP = """Not finished: this session built a new look, and nobody has judged it beside real sites yet.
- Line it up without saying which page is ours:
  ~/.agents/skills/design-workflow/scripts/design-refs blind <project> <local url or png of our page>
- Give the sheet to a fresh subagent with the brief that command prints. Fix our three biggest gaps, then do it once
  more with another fresh subagent. If ours is still last, say so plainly in your reply.
If a tool or the browser is not available here, or the user asked for no browser, say that this check was skipped."""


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


def written_files(tool: str, args: dict, cwd: Path) -> list[Path]:
    """The UI files a tool call writes, in the project."""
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
    paths = [Path(os.path.normpath(base / os.path.expanduser(n.strip()))) for n in names]
    return [p for p in paths if is_ui(p, cwd)]


def read_session(transcript: str | None) -> tuple[list[tuple[str, dict]], str]:
    """(the agent's own calls that worked, what the user typed), from a Claude Code or Codex transcript. Instructions
    quote the commands, and a refused search found nothing, so neither counts."""
    calls, failed, said = {}, set(), []
    if not transcript or not Path(transcript).is_file():
        return [], ""
    for line in Path(transcript).read_text(errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        item = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if item.get("type") in ("function_call", "custom_tool_call"):  # Codex
            calls[item.get("call_id")] = (item.get("name") or "", {"command": item.get("input") or item.get("arguments") or ""})
            continue
        if row.get("isMeta"):
            continue
        message = item if item.get("type") == "message" else row.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        parts = [{"type": "text", "text": content}] if isinstance(content, str) else content
        for part in parts if isinstance(parts, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use":
                calls[part.get("id")] = (part.get("name") or "", part.get("input") or {})
            elif part.get("type") == "tool_result" and part.get("is_error"):
                failed.add(part.get("tool_use_id"))
            elif part.get("type") in ("text", "input_text") and message.get("role") == "user":
                text = part.get("text") or ""
                if not text.lstrip().startswith(("<", "# AGENTS", "This session is being continued")):
                    said.append(text)
    return [c for i, c in calls.items() if i not in failed], "\n".join(said)


def has_design_md(path: Path) -> bool:
    """A DESIGN.md beside the file or above it, up to the repository root or the home folder."""
    for folder in path.parents:
        if (folder / "DESIGN.md").is_file():
            return True
        if (folder / ".git").exists() or folder == Path.home():
            return False
    return False


def first_time(state: Path, name: str) -> bool:
    if (state / name).exists():
        return False
    state.mkdir(parents=True, exist_ok=True)
    (state / name).touch()
    return True


def before_edit(data: dict, state: Path) -> dict | None:
    cwd = Path(data.get("cwd") or os.getcwd())
    files = written_files(data.get("tool_name") or "", data.get("tool_input") or {}, cwd)
    if not files:
        return None
    calls, said = read_session(data.get("transcript_path"))
    text = [name + json.dumps(args) for name, args in calls]
    did = lambda *marks: any(m in t for t in text for m in marks)
    settled = has_design_md(files[0])
    new_look = not settled or bool(ASKED.search(said))
    todo = [SKILL_STEP] * (not did("design-workflow/SKILL.md", '"design-workflow"'))
    todo += [SEARCH_STEP] * (not did(*SEARCHED))
    if new_look:
        todo += [PART_STEP] * (not did(*PARTS)) + [REFS_STEP] * (not did("design-refs shot", "design-refs app"))
        todo += [DESIGN_STEP] * (not settled)
    if not todo or not first_time(state, str(data.get("session_id") or "unknown")):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "\n".join([INTRO] + todo + [OUTRO])}}


def at_stop(data: dict, state: Path) -> dict | None:
    if data.get("stop_hook_active"):
        return None
    cwd = Path(data.get("cwd") or os.getcwd())
    calls, said = read_session(data.get("transcript_path"))
    text = [name + json.dumps(args) for name, args in calls]
    built = any(written_files(name, args, cwd) for name, args in calls)
    new_look = ASKED.search(said) or any("DESIGN.md" in json.dumps(args) for name, args in calls if name == "Write")
    judged = any("design-refs blind" in t for t in text)
    if not built or not new_look or judged or not first_time(state, f"{data.get('session_id') or 'unknown'}-stop"):
        return None
    return {"decision": "block", "reason": STOP_STEP}


def decide(data: dict, state: Path = STATE) -> dict | None:
    """Return the hook's JSON output, or None to let the call through."""
    return (at_stop if data.get("hook_event_name") == "Stop" else before_edit)(data, state)


def self_test() -> None:
    import itertools
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        st, proj, tr, ids = d / "state", d / "proj", d / "t.jsonl", itertools.count()
        (proj / ".git").mkdir(parents=True)
        (proj / "index.html").write_text("")
        (proj / "DESIGN.md").write_text("")

        def run(tool="Write", session=None, event="PreToolUse", **args):
            if "file" in args:
                args = {"file_path": str(proj / args["file"])}
            out = decide({"session_id": session or f"s{next(ids)}", "cwd": str(proj), "transcript_path": str(tr),
                          "hook_event_name": event, "tool_name": tool, "tool_input": args}, st)
            return out and (out.get("reason") or out["hookSpecificOutput"]["permissionDecisionReason"])

        def log(*calls, user="fix the total", bad=()):
            rows = [{"message": {"role": "user", "content": user}}]
            for i, (name, args) in enumerate(calls):
                rows.append({"message": {"role": "assistant", "content": [
                    {"type": "tool_use", "id": str(i), "name": name, "input": args}]}})
                rows.append({"message": {"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": str(i), "is_error": i in bad}]}})
            tr.write_text("\n".join(map(json.dumps, rows)))

        bash = lambda c: ("Bash", {"command": c})
        search, skill = bash("npx shadcn@latest search -q x"), ("Read", {"file_path": "/x/design-workflow/SKILL.md"})
        part, refs = ("Read", {"file_path": "/x/taste-skill/SKILL.md"}), bash("design-refs shot p https://a.b https://c.d")
        page = ("Write", {"file_path": str(proj / "index.html")})

        log()
        assert run(file="server.py") is None and run(file="pay.test.mjs") is None, "non-UI and test files pass"
        assert run(file="app.js", session="a") and run(file="styles.css", session="a") is None, "stops once a session"
        assert run("Read", file="app.js") is None, "reading passes"
        log(search, skill)
        assert run(file="app.js") is None, "small change with a DESIGN.md: skill and search are enough"
        log(search, skill, bad=(0,))
        assert SEARCH_STEP in run(file="app.js"), "a refused search does not count"
        for ask in ("redesign it", "i need a whoel redeisgn", "that looks straight ass", "make a landing page"):
            log(search, skill, user=ask)
            assert REFS_STEP in run(file="app.js"), ask
        log(search, skill, user="follow DESIGN.md and fix the total")
        assert run(file="app.js") is None, "naming DESIGN.md is not asking for a new look"
        log(search, skill, part, refs, user="redesign it")
        assert run(file="app.js") is None, "every step done passes"

        log()
        for cmd in ("cat > app.js <<'EOF'\nx\nEOF", "sed -i '' 's/a/b/' styles.css", "cd src && echo x >> a.css",
                    "python3 - <<'E'\np='app.js'; open(p,'w').write(s)\nE", "echo x | tee index.html"):
            assert run("Bash", command=cmd), "shell write caught: " + cmd
        for cmd in ("cat app.js", "git diff app.js > /tmp/x.txt", f"cat > {d}/mock.html <<'E'\nE",
                    f"cd {d} && cat > a.html <<'E'\nE", "node --check app.js 2>&1 | tail -3"):
            assert run("Bash", command=cmd) is None, "shell read or throwaway passes: " + cmd
        assert run("apply_patch", command="*** Begin Patch\n*** Update File: app.js\n+x\n*** End Patch"), "Codex patch"
        rows = [{"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "call_id": str(i),
                                                     "input": c}} for i, c in enumerate((search[1]["command"], "cat /x/design-workflow/SKILL.md"))]
        tr.write_text("\n".join(map(json.dumps, rows)))
        assert run("apply_patch", command="*** Begin Patch\n*** Update File: app.js\n+x") is None, "Codex log is read"

        log(page, user="redesign it")
        assert run(event="Stop", session="z") and run(event="Stop", session="z") is None, "unjudged new look: once"
        log(page, bash("design-refs blind p http://localhost:1"), user="redesign it")
        assert run(event="Stop") is None, "judged passes"
        log(page)
        assert run(event="Stop") is None, "a small change is not sent back"
        log(user="redesign it")
        assert run(event="Stop") is None, "no edit yet, such as showing three directions, passes"

        log(search, skill)
        (proj / "DESIGN.md").unlink()
        assert DESIGN_STEP in run(file="app.js"), "no DESIGN.md asks for the directions"
        (proj / "index.html").unlink()
        assert run(file="app.js") is None and run(file="Page.tsx"), "plain JS outside a front-end project passes"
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
