"""Wires the pieces together: ears, brain, voice, screen."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Callable

from . import config as config_mod
from .audio.tts import Speaker
from .brain import bridge as bridge_mod
from .brain import speech
from .events import Bus
from .state import State
from .wake.listener import Listener


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Controller:
    def __init__(self, cfg: config_mod.Config, bus: Bus, log: Callable[[str], None] | None = None) -> None:
        self.cfg = cfg
        self.bus = bus
        self.log = log or (lambda msg: None)
        self.bridge = bridge_mod.FreebuffBridge(cfg, log=self.log)
        self.speaker = Speaker(cfg, bus, log=self.log)
        self.listener: Listener | None = None
        self._run_lock = threading.Lock()
        self._busy = threading.Event()
        self._pending_question: str | None = None

    # ------------------------------------------------------------------ life

    def start_ears(self) -> None:
        self.listener = Listener(self.cfg, self.bus, self.on_utterance, log=self.log)
        self.listener.start()

    def shutdown(self) -> None:
        if self.listener:
            self.listener.stop()
        self.speaker.stop()
        self.bridge.stop()
        self.speaker.cleanup()

    # --------------------------------------------------------------- speech in

    def on_utterance(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if speech.says_stop(text):
            self.stop()
            return
        if self._pending_question:
            answer, self._pending_question = text, None
            self.ask(f"Answer to your question: {answer}", source="voice")
            return
        self.ask(text, source="voice")

    def push_to_talk(self, on: bool) -> None:
        if self.listener:
            self.listener.push_to_talk(on)

    # --------------------------------------------------------------- one turn

    def ask(self, text: str, source: str = "voice") -> None:
        if self._busy.is_set():
            self.bus.notice("Still working on the last question.", "warn")
            return
        threading.Thread(target=self._turn, args=(text, source), name="turn", daemon=True).start()

    def _turn(self, text: str, source: str) -> None:
        if not self._run_lock.acquire(blocking=False):
            return
        self._busy.set()
        qid = uuid.uuid4().hex[:8]
        actions = 0
        self.bus.publish({"type": "ask", "id": qid, "text": text, "at": _stamp(), "source": source})
        self.bus.set_state(State.THINKING)

        def on_event(event: dict) -> None:
            nonlocal actions
            kind = event.get("type")
            if kind == "action":
                actions += 1
                self.bus.set_state(State.ACTING)
                self.bus.publish(
                    {
                        "type": "action",
                        "id": qid,
                        "index": actions,
                        "verb": event.get("verb", ""),
                        "name": event.get("name", ""),
                        "target": event.get("target", ""),
                        "status": event.get("status", "run"),
                    }
                )
            elif kind == "answer":
                self.bus.publish(
                    {
                        "type": "answer",
                        "id": qid,
                        "text": event.get("text", ""),
                        "complete": bool(event.get("complete")),
                        "at": _stamp(),
                    }
                )
            elif kind == "question":
                self._pending_question = event.get("text") or ""
                self.bus.publish({"type": "notice", "level": "info", "text": "Freebuff asked a question."})
            elif kind == "notice":
                self.bus.notice(str(event.get("text", "")), str(event.get("level", "warn")))

        result: dict = {}
        try:
            result = self.bridge.run(text, on_event)
        except bridge_mod.BridgeError as exc:
            self.log(f"bridge error: {exc}")
            self.bus.publish({"type": "notice", "level": "error", "text": str(exc)})
            self.bus.set_state(State.ERROR)
        except Exception as exc:  # noqa: BLE001 - the appliance must keep running
            self.log(f"turn failed: {exc!r}")
            self.bus.publish({"type": "notice", "level": "error", "text": f"Mach failed: {exc}"})
            self.bus.set_state(State.ERROR)
        finally:
            self._run_lock.release()
            self._busy.clear()
            self.bus.publish({"type": "actions_done", "id": qid, "count": actions})

        answer = (result.get("text") or "").strip()
        if not answer and not result.get("cancelled"):
            answer = "No answer came back. Check the connection on the Pi."
            self.bus.publish({"type": "answer", "id": qid, "text": answer, "complete": True, "at": _stamp()})

        spoken = speech.to_speech(answer, self.cfg.max_speech_words)
        if spoken and not result.get("cancelled"):
            self.bus.set_state(State.SPEAKING)
            if not self.speaker.say(spoken):
                self.bus.notice("Voice unavailable. The answer is on screen.", "warn")

        if result.get("cancelled"):
            # Leave the tmux session up: someone may be watching it, and the CLI is idle.
            self.bus.notice("Stopped.", "info")

        self._guard_memory()
        if self.bus.state in (State.SPEAKING, State.THINKING, State.ACTING):
            self.bus.set_state(State.IDLE)

    def stop(self) -> None:
        self.speaker.stop()
        self.bridge.cancel()
        self._pending_question = None
        self.bus.set_state(State.IDLE)

    # ----------------------------------------------------------------- memory

    def _guard_memory(self) -> None:
        rss = self.bridge.rss_mb()
        if rss > self.cfg.warn_rss_mb:
            self.bus.notice(
                f"Freebuff is using {rss:.0f} MB of memory. Restarting it to free RAM.", "warn"
            )
            if rss > self.cfg.max_rss_mb:
                self.bridge.stop(force=True)

    def screen_text(self, limit: int = 2400) -> str:
        """The Freebuff terminal as it is now. Read-only, for /api/screen and debugging."""
        return self.bridge.screen(limit)

    def status(self) -> dict:
        return {
            "state": self.bus.state.value,
            "word": self.bus.state.word,
            "busy": self._busy.is_set(),
            "freebuff_mb": round(self.bridge.rss_mb(), 1),
            "bridge_alive": self.bridge.is_alive(),
            "mic": bool(self.listener and self.listener._thread and self.listener._thread.is_alive()),
            "at": _stamp(),
            "uptime_s": int(time.monotonic() - _START),
        }


_START = time.monotonic()
