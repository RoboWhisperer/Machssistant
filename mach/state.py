"""The one state Mach is in, and the words the screen uses for it."""

from __future__ import annotations

from enum import Enum


class State(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    ACTING = "acting"
    SPEAKING = "speaking"
    ERROR = "error"
    OFFLINE = "offline"

    @property
    def word(self) -> str:
        """What the instrument says. Short, because the dial is narrow."""
        return {
            State.IDLE: "READY",
            State.LISTENING: "LISTENING",
            State.THINKING: "WORKING",
            State.ACTING: "WORKING",
            State.SPEAKING: "SPEAKING",
            State.ERROR: "ERROR",
            State.OFFLINE: "OFFLINE",
        }[self]

    @property
    def busy(self) -> bool:
        return self in (State.THINKING, State.ACTING, State.SPEAKING)
