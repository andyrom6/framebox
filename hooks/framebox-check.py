#!/usr/bin/env python3
"""Claude Code PreToolUse hook: before an agent's first UI edit in a session, make it search framebox.

Denies that one edit with instructions unless the session already searched the registries. Every later edit
passes, so a small tweak costs one retry. Never blocks on errors: any failure exits 0 (no decision).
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

REASON = """Framebox check (once per session, before the first UI edit): look for a ready-made component first.
- Search (run as is from any folder, no cd; it only reads): npx shadcn@latest search @framebox -q "<words>" -c ~/src/framebox  (then @react-bits, @magicui, @shadcn)
- Read a fit: npx shadcn@latest view @<registry>/<item> -c ~/src/framebox
- React project with a shadcn components.json: use the shadcn MCP and install it (see the Components rule).
- Anything else: rebuild the item's markup and styles in this project's own stack. Never add React for it.
Say in your reply which item you used or that none fit. If this edit is a small tweak with no component or effect
involved, just retry it."""


def is_ui(path: Path, cwd: Path) -> bool:
    if path.suffix in UI_EXT:
        return True
    if path.suffix in SCRIPT_EXT and not path.name.endswith((".test.js", ".test.mjs", ".test.ts", ".config.js",
                                                             ".config.mjs", ".config.ts")):
        return any((cwd / f).exists() for f in ("index.html", "components.json"))
    return False


def searched(transcript: str | None) -> bool:
    """True if the agent itself ran a registry search. Only tool calls count: the loaded instructions quote the
    search command too."""
    if not transcript or not Path(transcript).is_file():
        return False
    for line in Path(transcript).read_text(errors="ignore").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") != "assistant":
            continue
        for part in (entry.get("message") or {}).get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                call = part.get("name", "") + json.dumps(part.get("input"))
                if any(s in call for s in SEARCHED):
                    return True
    return False


def decide(data: dict, state: Path = STATE) -> dict | None:
    """Return the hook's JSON output, or None to let the edit through."""
    file_path = (data.get("tool_input") or {}).get("file_path") or ""
    cwd = Path(data.get("cwd") or os.getcwd())
    path = Path(file_path)
    if not file_path or "framebox" in path.parts or not is_ui(path, cwd):
        return None
    if searched(data.get("transcript_path")):
        return None
    marker = state / str(data.get("session_id") or "unknown")
    if marker.exists():
        return None
    state.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": REASON}}


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        st, proj, tr = d / "state", d / "proj", d / "t.jsonl"
        proj.mkdir()
        (proj / "index.html").write_text("")
        tr.write_text("")
        ev = lambda f, s="s1": {"session_id": s, "cwd": str(proj), "transcript_path": str(tr),
                                "tool_input": {"file_path": str(proj / f)}}
        assert decide(ev("server.py"), st) is None, "non-UI file passes"
        assert decide(ev("pay.test.mjs"), st) is None, "test file passes"
        assert decide(ev("app.js"), st)["hookSpecificOutput"]["permissionDecision"] == "deny", "first UI edit denied"
        assert decide(ev("styles.css"), st) is None, "second UI edit in same session passes"
        tr.write_text(json.dumps({"type": "attachment", "content": "npx shadcn@latest search @framebox"}))
        assert decide(ev("app.js", "s2"), st) is not None, "instruction text alone does not count as a search"
        call = {"type": "tool_use", "name": "Bash", "input": {"command": "npx shadcn@latest search @framebox -q x"}}
        tr.write_text(json.dumps({"type": "assistant", "message": {"content": [call]}}))
        assert decide(ev("app.js", "s2b"), st) is None, "a real search passes"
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
