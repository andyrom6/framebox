#!/usr/bin/env python3
"""Claude Code PreToolUse hook: before an agent's first UI edit in a session, make it read the design skill,
search the component libraries and, for a new look, settle a DESIGN.md first.

Denies that one edit, naming what is missing. Every later edit passes, so a small tweak costs one retry. Never
blocks on errors: any failure exits 0 (no decision).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

UI_EXT = {".tsx", ".jsx", ".vue", ".svelte", ".astro", ".html", ".css", ".scss"}
SCRIPT_EXT = {".js", ".mjs", ".ts"}  # UI only in a front-end project
SEARCHED = ("shadcn@latest search", "shadcn search", "search_items_in_registries", "list_items_in_registries",
            "view_items_in_registries")
STATE = Path.home() / ".cache" / "framebox-hook"

INTRO = "Design check (once per session, before the first UI edit). Still to do:"
SKILL_STEP = """- Read ~/.agents/skills/design-workflow/SKILL.md. For a new page, a new look or a redesign, follow its section
  "The order for a new look or a redesign", also when the job sounds quick: references, three rendered directions,
  DESIGN.md, build, then compare with a fresh subagent."""
SEARCH_STEP = """- Framebox check: search every library for each section you need, one plain word or two per search (hero,
  testimonial, empty state), not the whole brief. Run it exactly like this, with no cd in front; it only reads:
  npx shadcn@latest search -q "<words>" -c ~/src/framebox -l 20
  Read two or three fits: npx shadcn@latest view @<registry>/<item> -c ~/src/framebox
  React project with a shadcn components.json: install the best one. Anything else: rebuild its markup and styles in
  this project's own stack, never add React for it. Say in your reply which item you used or that none fit."""
DESIGN_STEP = """- This project has no DESIGN.md. For a new page, a new look or a redesign, stop before writing the real page:
  1. Name two or three real reference sites or pictures and what each is for.
  2. Render three different directions as throwaway pages outside the project and look at their screenshots.
     Show them to the user and let them pick; if they are away or told you to choose, pick one and say why.
  3. Write DESIGN.md with the choice, the reasons and what was turned down. Then build the page.
  4. After building, give a fresh subagent the screenshots beside the references, fix its three biggest gaps.
  Reading about these steps is not doing them. A page you could finish quickly is not a reason to skip them."""
OUTRO = "If this edit is a small tweak with no new component, effect or look, just retry it."


def is_ui(path: Path, cwd: Path) -> bool:
    if path.suffix in UI_EXT:
        return True
    if path.suffix in SCRIPT_EXT and not path.name.endswith((".test.js", ".test.mjs", ".test.ts", ".config.js",
                                                             ".config.mjs", ".config.ts")):
        return any((cwd / f).exists() for f in ("index.html", "components.json"))
    return False


def done_steps(transcript: str | None) -> tuple[bool, bool]:
    """(read the design skill, searched the libraries). Only the agent's own calls that worked count: the loaded
    instructions quote the search command, and a search the user or a permission rule refused found nothing."""
    calls, failed = {}, set()
    if transcript and Path(transcript).is_file():
        for line in Path(transcript).read_text(errors="ignore").splitlines():
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use":
                    calls[part.get("id")] = part.get("name", "") + json.dumps(part.get("input"))
                elif part.get("type") == "tool_result" and part.get("is_error"):
                    failed.add(part.get("tool_use_id"))
    worked = [c for i, c in calls.items() if i not in failed]
    return any("design-workflow" in c for c in worked), any(s in c for c in worked for s in SEARCHED)


def has_design_md(path: Path) -> bool:
    """A DESIGN.md beside the file or above it, up to the repository root or the home folder."""
    for folder in path.parents:
        if (folder / "DESIGN.md").is_file():
            return True
        if (folder / ".git").exists() or folder == Path.home():
            return False
    return False


def decide(data: dict, state: Path = STATE) -> dict | None:
    """Return the hook's JSON output, or None to let the edit through."""
    file_path = (data.get("tool_input") or {}).get("file_path") or ""
    cwd = Path(data.get("cwd") or os.getcwd())
    path = Path(file_path)
    if not file_path or "framebox" in path.parts or not is_ui(path, cwd):
        return None
    read_skill, searched = done_steps(data.get("transcript_path"))
    has_design = has_design_md(path)
    if read_skill and searched and has_design:
        return None
    marker = state / str(data.get("session_id") or "unknown")
    if marker.exists():
        return None
    state.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "\n".join(
                                       [INTRO] + [SKILL_STEP] * (not read_skill) + [SEARCH_STEP] * (not searched)
                                       + [DESIGN_STEP] * (not has_design) + [OUTRO])}}


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        st, proj, tr = d / "state", d / "proj", d / "t.jsonl"
        proj.mkdir()
        (proj / ".git").mkdir()
        (proj / "index.html").write_text("")
        (proj / "DESIGN.md").write_text("")
        tr.write_text("")
        ev = lambda f, s="s1": {"session_id": s, "cwd": str(proj), "transcript_path": str(tr),
                                "tool_input": {"file_path": str(proj / f)}}
        assert decide(ev("server.py"), st) is None, "non-UI file passes"
        assert decide(ev("pay.test.mjs"), st) is None, "test file passes"
        assert decide(ev("app.js"), st)["hookSpecificOutput"]["permissionDecision"] == "deny", "first UI edit denied"
        assert decide(ev("styles.css"), st) is None, "second UI edit in same session passes"
        tr.write_text(json.dumps({"type": "attachment", "content": "npx shadcn@latest search @framebox"}))
        assert decide(ev("app.js", "s2"), st) is not None, "instruction text alone does not count as a search"
        search = {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "npx shadcn@latest search -q x"}}
        read = {"type": "tool_use", "id": "b", "name": "Read", "input": {"file_path": "/x/design-workflow/SKILL.md"}}
        refused = {"type": "tool_result", "tool_use_id": "a", "is_error": True}
        log = lambda *parts: tr.write_text(json.dumps({"message": {"content": list(parts)}}))
        why = lambda out: out["hookSpecificOutput"]["permissionDecisionReason"]
        log(search, read)
        assert decide(ev("app.js", "s2b"), st) is None, "both steps done passes"
        log(search)
        assert SKILL_STEP in why(decide(ev("app.js", "s2c"), st)), "asks for the skill only"
        assert SEARCH_STEP not in why(decide(ev("app.js", "s2d"), st))
        log(search, read, refused)
        assert SEARCH_STEP in why(decide(ev("app.js", "s2e"), st)), "a refused search does not count"
        log(search, read)
        (proj / "DESIGN.md").unlink()
        only_design = why(decide(ev("app.js", "s2f"), st))
        assert DESIGN_STEP in only_design and SEARCH_STEP not in only_design, "no DESIGN.md asks for the directions"
        tr.write_text("")
        (proj / "index.html").unlink()
        assert decide(ev("app.js", "s3"), st) is None, "plain JS outside a front-end project passes"
        assert decide(ev("Page.tsx", "s3"), st) is not None, "tsx always counts"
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
