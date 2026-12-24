"""Read what the Freebuff CLI already wrote down.

The CLI has no JSON mode. It does, however, persist the whole exchange next to its own
state, one directory per chat:

    <config>/projects/<project>/chats/<timestamp>/chat-messages.json

That file is an array of messages:

    {"variant": "user", "blocks": [{"type": "text", "content": "..."}]}
    {"variant": "ai",   "isComplete": true,
     "blocks": [{"type": "text", "content": "..."},
                {"type": "tool", "toolName": "run_terminal_command",
                 "input": {"command": "ls"}, "output": "..."}]}

So Mach reads the answer and the tool calls from disk. It never parses the terminal screen.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable

# Tool name -> (verb shown on screen, which input keys carry the target)
TOOL_VERBS: dict[str, tuple[str, tuple[str, ...]]] = {
    "read_files": ("read", ("paths", "path", "file")),
    "read_file": ("read", ("path", "file")),
    "write_file": ("wrote", ("path", "file")),
    "str_replace": ("edited", ("path", "file")),
    "create_file": ("wrote", ("path", "file")),
    "run_terminal_command": ("ran", ("command", "cmd")),
    "bash": ("ran", ("command", "cmd")),
    "code_search": ("searched", ("pattern", "query")),
    "glob": ("found files", ("pattern",)),
    "list_directory": ("listed", ("path",)),
    "web_search": ("looked up", ("query", "q")),
    "read_url": ("fetched", ("url",)),
    "spawn_agents": ("briefed agents", ("agents", "prompt")),
    "skill": ("loaded skill", ("name", "skill")),
    "ask_user": ("asked", ("question",)),
    "think": ("thought", ()),
    "todo": ("planned", ()),
}

VERB_TEXT = {
    "read": "read",
    "wrote": "wrote",
    "edited": "edited",
    "ran": "ran",
    "searched": "searched",
    "found files": "found files",
    "listed": "listed",
    "looked up": "looked up",
    "fetched": "fetched",
    "briefed agents": "briefed agents",
    "loaded skill": "loaded skill",
    "asked": "asked",
    "thought": "thought",
    "planned": "planned",
}


def chats_dir(config_dir: Path) -> Path:
    return config_dir / "projects"


def chat_files(config_dir: Path) -> list[Path]:
    root = chats_dir(config_dir)
    if not root.exists():
        return []
    return list(root.glob("*/chats/*/chat-messages.json"))


def newest_chat(config_dir: Path, since: float | None = None) -> Path | None:
    """Newest chat file by modification time, optionally only ones touched at or after `since`."""
    best: tuple[float, Path] | None = None
    for p in chat_files(config_dir):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if since is not None and mtime < since - 2.0:
            continue
        if best is None or mtime > best[0]:
            best = (mtime, p)
    return best[1] if best else None


def read_messages(path: Path | None) -> list[dict]:
    """Tolerant read: the CLI rewrites this file while a run is going."""
    if path is None:
        return []
    for _ in range(3):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            time.sleep(0.04)
            continue
        if isinstance(data, list):
            return [m for m in data if isinstance(m, dict)]
        if isinstance(data, dict) and isinstance(data.get("messages"), list):
            return [m for m in data["messages"] if isinstance(m, dict)]
        return []
    return []


def _blocks(msg: dict) -> list[dict]:
    blocks = msg.get("blocks")
    if isinstance(blocks, list):
        return [b for b in blocks if isinstance(b, dict)]
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return [{"type": "text", "content": content, "textType": "text"}]
    return []


def is_reasoning(block: dict) -> bool:
    return bool(block.get("thinkingId")) or block.get("textType") in ("reasoning", "thinking")


def message_text(msg: dict) -> str:
    """Visible assistant prose only: no thinking, no tool chatter."""
    parts = []
    for b in _blocks(msg):
        if b.get("type") != "text" or is_reasoning(b):
            continue
        text = b.get("content")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    return "\n\n".join(parts).strip()


def last_ai(messages: Iterable[dict]) -> dict | None:
    found = None
    for m in messages:
        if m.get("variant") == "ai":
            found = m
    return found


def question_of(msg: dict) -> str:
    if msg.get("variant") != "user":
        return ""
    return message_text(msg)


def _target(block: dict) -> str:
    name = str(block.get("toolName") or "")
    _, keys = TOOL_VERBS.get(name, ("", ()))
    data = block.get("input")
    if not isinstance(data, dict):
        return ""
    for key in keys or tuple(data.keys()):
        value = data.get(key)
        if value is None or value == "":
            continue
        if isinstance(value, (list, tuple)):
            head = ", ".join(str(v) for v in value[:2])
            more = f" +{len(value) - 2}" if len(value) > 2 else ""
            return _short(head) + more
        return _short(str(value))
    for value in data.values():
        if isinstance(value, str) and value.strip():
            return _short(value)
    return ""


def _short(text: str, limit: int = 52) -> str:
    text = " ".join(text.split())
    if text in ("", ".", "./", "/"):
        return "this folder"
    return text if len(text) <= limit else text[: limit - 1] + "…"


def actions(msg: dict | None) -> list[dict]:
    """Tool calls, in order, as the screen shows them."""
    if not msg:
        return []
    out: list[dict] = []
    for b in _blocks(msg):
        if b.get("type") != "tool":
            continue
        name = str(b.get("toolName") or "tool")
        verb = TOOL_VERBS.get(name, (name, ()))[0]
        output = b.get("output")
        status = "run"
        if isinstance(output, str):
            status = "fail" if output.lstrip()[:1].lower() == "e" and "error" in output[:80].lower() else "ok"
        elif output is not None:
            status = "ok"
        out.append(
            {
                "id": str(b.get("toolCallId") or f"{name}-{len(out)}"),
                "verb": verb,
                "name": name,
                "target": _target(b),
                "status": status,
            }
        )
    return out


def pending(messages: list[dict]) -> bool:
    """True while a tool call has no output yet."""
    ai = last_ai(messages)
    if not ai:
        return False
    for b in _blocks(ai):
        if b.get("type") == "tool" and b.get("output") is None:
            return True
    return False


def question_block(msg: dict | None) -> dict | None:
    """An ask-user block means Freebuff wants an answer before it can continue."""
    if not msg:
        return None
    for b in _blocks(msg):
        if b.get("type") == "ask-user":
            return b
    return None


def complete(messages: list[dict]) -> bool:
    """Is the answer finished?

    `isComplete` on the assistant message is authoritative. A tool block without output can
    survive a finished turn (a thinking step, for example), so it never blocks the answer.
    """
    ai = last_ai(messages)
    return bool(ai and ai.get("isComplete"))
