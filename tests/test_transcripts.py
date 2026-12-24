"""The one risky parser: what the Freebuff CLI writes while a run is going."""

from __future__ import annotations

import json
from pathlib import Path

from mach.brain import speech, transcripts

FIXTURE = {
    "user": {
        "variant": "user",
        "blocks": [{"type": "text", "content": "Which python version is here?"}],
    },
    "ai_complete": {
        "variant": "ai",
        "isComplete": True,
        "blocks": [
            {"type": "text", "content": "Let me check.", "textType": "text", "thinkingId": "t1"},
            {"type": "text", "content": "Checking the interpreter.", "textType": "text"},
            {
                "type": "tool",
                "toolCallId": "a1",
                "toolName": "run_terminal_command",
                "input": {"command": "python3 --version"},
                "output": "Python 3.11.2",
            },
            {"type": "text", "content": "It is Python 3.11.2.", "textType": "text"},
        ],
    },
    "ai_pending": {
        "variant": "ai",
        "isComplete": False,
        "blocks": [
            {
                "type": "tool",
                "toolCallId": "a2",
                "toolName": "read_files",
                "input": {"paths": ["pyproject.toml", "README.md", "config.toml"]},
            }
        ],
    },
}


def test_message_text_skips_thinking():
    assert transcripts.message_text(FIXTURE["ai_complete"]) == (
        "Checking the interpreter.\n\nIt is Python 3.11.2."
    )


def test_actions_map_tool_to_verb_and_target():
    actions = transcripts.actions(FIXTURE["ai_complete"])
    assert len(actions) == 1
    assert actions[0]["verb"] == "ran"
    assert actions[0]["target"] == "python3 --version"
    assert actions[0]["status"] == "ok"


def test_pending_tool_blocks_completion():
    messages = [FIXTURE["user"], FIXTURE["ai_pending"]]
    assert transcripts.pending(messages) is True
    assert transcripts.complete(messages) is False


def test_complete_when_finished():
    messages = [FIXTURE["user"], FIXTURE["ai_complete"]]
    assert transcripts.complete(messages) is True
    assert transcripts.actions(messages[-1])[0]["id"] == "a1"


def test_target_lists_paths_with_overflow_marker():
    actions = transcripts.actions(FIXTURE["ai_pending"])
    assert actions[0]["target"] == "pyproject.toml, README.md +1"
    assert actions[0]["status"] == "run"


def test_read_tolerates_a_torn_file(tmp_path: Path):
    path = tmp_path / "chat-messages.json"
    path.write_text(json.dumps([FIXTURE["user"]])[:-3])
    assert transcripts.read_messages(path) == []


def test_newest_chat_finds_the_recent_one(tmp_path: Path):
    old = tmp_path / "projects" / "work" / "chats" / "2026-01-01T00-00-00.000Z"
    new = tmp_path / "projects" / "work" / "chats" / "2026-02-02T00-00-00.000Z"
    for folder, body in ((old, [FIXTURE["user"]]), (new, [FIXTURE["user"], FIXTURE["ai_complete"]])):
        folder.mkdir(parents=True)
        (folder / "chat-messages.json").write_text(json.dumps(body))
    found = transcripts.newest_chat(tmp_path)
    assert found is not None and found.parent == new


def test_speech_strips_markdown_and_caps_length():
    long_answer = (
        "## Result\n\n**Python 3.11.2** is installed.\n\n- point one\n- point two\n\n"
        "See [the docs](https://example.com/page) for more, and `pip install vosk`.\n\n"
        + "This sentence is padding. " * 40
    )
    spoken = speech.to_speech(long_answer, max_words=30)
    assert "#" not in spoken and "*" not in spoken and "`" not in spoken
    assert "example.com" not in spoken
    assert len(spoken.split()) <= 34
    assert spoken.endswith((".", "!", "?"))
    assert "on screen" in spoken


def test_strip_wake_drops_the_name():
    assert speech.strip_wake("mach what is the time", "mach") == "what is the time"
    assert speech.strip_wake("Mach, read the log", "mach") == "read the log"
    assert speech.strip_wake("the mach number", "mach") == "the mach number"


def test_says_stop_only_at_the_start():
    assert speech.says_stop("stop") is True
    assert speech.says_stop("Stop it now") is True
    assert speech.says_stop("do not stop the service") is False
