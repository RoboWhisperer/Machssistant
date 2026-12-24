"""The event bus between the daemon, the bridge, the microphone and the screen."""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from typing import Any

from .state import State


class Bus:
    """One place where state changes and UI events are published.

    The bridge, the microphone and the speaker run in threads, so publish() must be safe
    to call from any of them.
    """

    def __init__(self, history: int = 200) -> None:
        self._lock = threading.Lock()
        self._subs: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._history: deque[dict] = deque(maxlen=history)
        self.state: State = State.IDLE
        self.detail: str = ""
        self.level: float = 0.0

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        with self._lock:
            self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs.discard(q)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            history = list(self._history)
        return {
            "type": "snapshot",
            "state": self.state.value,
            "word": self.state.word,
            "detail": self.detail,
            "history": history,
        }

    def publish(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind in ("ask", "answer", "action", "notice", "actions_done"):
            with self._lock:
                self._history.append(event)
        loop = self._loop
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(self._fanout, event)
        except RuntimeError:
            pass

    def _fanout(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def set_state(self, state: State, detail: str = "") -> None:
        changed = state != self.state or detail != self.detail
        self.state = state
        self.detail = detail
        if changed:
            self.publish({"type": "state", "state": state.value, "word": state.word, "detail": detail})

    def set_level(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        # Only publish when it moves enough to be seen; the dial must not drown the socket.
        if abs(value - self.level) < 0.012:
            return
        self.level = value
        self.publish({"type": "level", "v": round(value, 3)})

    def notice(self, text: str, level: str = "info") -> None:
        self.publish({"type": "notice", "level": level, "text": text})
