"""Drive the Freebuff CLI inside one tmux session.

The CLI has no headless or JSON mode: it is a full-screen terminal UI and nothing else. So
Mach does what a person would do. It starts the CLI in a tmux session, types the question
with `tmux send-keys`, presses Enter, and reads the answer from the transcript the CLI
writes to disk.

tmux is also the remote door. A person attaches to the same session over SSH, sees the real
terminal, and can type into it. Mach reads the transcript, not the screen, so how the
terminal looks cannot mislead it. A person and Mach do share one input line and one chat,
though: text a person is still typing is joined to Mach's question, and a message a person
sends in that session can become the answer Mach speaks.

The window is a fixed 140x45 and tmux does not resize it for a client, so a laptop joining
the session cannot reflow the UI under Mach's feet.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from .. import config as config_mod
from ..brain import transcripts

WIDTH = 140
HEIGHT = 45
# Marks a session as Mach's. A session with the same name that lacks it may be a person's
# shell, and typing a question into a shell would run it.
MARKER = "@mach_workspace"


class BridgeError(RuntimeError):
    pass


EventFn = Callable[[dict], None]


def _alive(pid: int) -> bool:
    """True while the process exists and is not only a zombie waiting to be reaped."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[-1].split()[0] not in ("Z", "X")


def session_name(raw: str) -> str:
    """tmux allows letters, digits, '-' and '_' in a session name, and nothing else."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(raw or "")).strip("-")
    return cleaned or "mach"


class FreebuffBridge:
    def __init__(self, cfg: config_mod.Config, log: Callable[[str], None] | None = None) -> None:
        self.cfg = cfg
        self.log = log or (lambda msg: None)
        self.session = session_name(cfg.tmux_session)
        self._cancel = threading.Event()
        self._pane = ""  # pid of the CLI's process group, to kill it if the session dies

    # ------------------------------------------------------------------- tmux

    def _tmux(self, *args: str, timeout: float = 10.0) -> subprocess.CompletedProcess:
        return subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=timeout)

    def is_alive(self) -> bool:
        """True while the session, and so the CLI, exists."""
        if not shutil.which("tmux"):
            return False
        try:
            return self._tmux("has-session", "-t", self.session).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def _ours(self) -> bool:
        """True only for the session Mach made, never for a session a person made."""
        if not self.is_alive():
            return False
        try:
            out = self._tmux("show-option", "-v", "-t", self.session, MARKER)
        except (OSError, subprocess.SubprocessError):
            return False
        return out.returncode == 0 and out.stdout.strip() == str(self.cfg.workspace)

    def ensure(self) -> None:
        if self._ours():
            return
        self.start()

    def start(self) -> None:
        exe = shutil.which("freebuff")
        if not exe:
            raise BridgeError("freebuff is not installed or not on PATH")
        if not shutil.which("tmux"):
            raise BridgeError("tmux is not installed (sudo apt-get install tmux)")
        if self._ours():
            return
        if self.is_alive():
            raise BridgeError(
                f"a tmux session named {self.session} exists and is not Mach's. Rename it "
                f"(tmux rename-session -t {self.session} other), kill it, or choose another "
                "brain.tmux_session in config.toml."
            )

        self.cfg.workspace.mkdir(parents=True, exist_ok=True)
        if not (self.cfg.workspace / ".git").exists():
            # A git repo gives Freebuff a project to work in and keeps its edits reviewable.
            try:
                subprocess.run(
                    ["git", "init", "-q"], cwd=self.cfg.workspace, check=False, timeout=20,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except (OSError, subprocess.SubprocessError):
                pass

        # No D-Bus for the CLI: at start it asks the desktop keyring for its login token,
        # and the Pi then shows a "Create a password for the new keyring" dialog on the
        # panel. With no session bus the keyring call fails at once and the CLI keeps
        # the token in its credentials file, which is what it falls back to anyway.
        result = self._tmux(
            "new-session", "-d", "-s", self.session,
            "-x", str(WIDTH), "-y", str(HEIGHT),
            "-c", str(self.cfg.workspace),
            "-e", "DBUS_SESSION_BUS_ADDRESS=unix:path=/nonexistent-mach-dbus",
            exe, *self.cfg.freebuff_args,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise BridgeError(f"could not start tmux: {detail or 'unknown error'}")

        # Say the session is Mach's, so a session a person made is never typed into.
        self._tmux("set-option", "-t", self.session, MARKER, str(self.cfg.workspace))

        # Keep the pane at the size the CLI painted for, whoever attaches.
        self._tmux("set-option", "-w", "-t", self.session, "window-size", "manual")
        self._tmux("resize-window", "-t", self.session, "-x", str(WIDTH), "-y", str(HEIGHT))
        self._pane = self._pane_pid()
        self.log(f"freebuff started in tmux session {self.session} in {self.cfg.workspace}")

    def _pane_pid(self) -> str:
        try:
            out = self._tmux("list-panes", "-t", self.session, "-F", "#{pane_pid}").stdout
        except (OSError, subprocess.SubprocessError):
            return ""
        first = out.strip().splitlines()[0].strip() if out.strip() else ""
        return first if first.isdigit() else ""

    def rss_mb(self) -> float:
        """Memory of the CLI and its child processes, in MB."""
        pid = self._pane_pid()
        if not pid:
            return 0.0
        try:
            out = subprocess.run(
                ["ps", "-o", "rss=", "-p", pid, "--ppid", pid],
                capture_output=True, text=True, timeout=10,
            ).stdout
            kb = sum(int(part) for part in out.split())
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0.0
        return kb / 1024.0

    def screen(self, limit: int = 2400) -> str:
        """The terminal as a person reads it. tmux renders it, so nothing has to be stripped."""
        try:
            out = self._tmux("capture-pane", "-p", "-t", self.session).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
        return out.rstrip()[-limit:]

    def stop(self, force: bool = False) -> None:
        """End the CLI and its session: this frees the memory and the profile lock."""
        # A turn still running belongs to a machine that is going down, not to a fault.
        self._cancel.set()
        alive = self.is_alive()
        if alive and not self._ours():
            return  # not Mach's session: leave it alone
        pane_pid = self._pane_pid() if alive else self._pane
        if not alive:
            # The session went without Mach: a person killed it, or tmux crashed. The CLI
            # ignores the hangup and stays, holding the profile lock.
            if self._kill_pane(pane_pid):
                self.log("freebuff stopped")
            self._pane = ""
            return
        try:
            if not force:
                self._tmux("send-keys", "-t", self.session, "C-c")
                for _ in range(20):
                    time.sleep(0.1)
                    if not self.is_alive():
                        break
            self._tmux("kill-session", "-t", self.session)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            # tmux only hangs up the pane, and the CLI ignores the hangup: without this kill
            # the stranded process holds the profile lock and the next start fails.
            self._kill_pane(pane_pid)
            self._pane = ""
            self.log("freebuff stopped")

    def _kill_pane(self, pid: str) -> bool:
        """Kill the CLI itself. True when it was there and is gone."""
        if not pid.isdigit() or not _alive(int(pid)):
            return False
        try:
            if os.path.realpath(f"/proc/{pid}/cwd") != os.path.realpath(self.cfg.workspace):
                return False  # the pid belongs to something else now
            if b"freebuff" not in Path(f"/proc/{pid}/cmdline").read_bytes():
                return False
        except OSError:
            return False
        try:
            pgid = os.getpgid(int(pid))
        except OSError:
            return True
        if pgid == os.getpgid(0):
            return False  # never signal our own process group
        for sig, wait in ((signal.SIGTERM, 1.0), (signal.SIGKILL, 0.5)):
            try:
                os.killpg(pgid, sig)
            except OSError:
                return True
            deadline = time.monotonic() + wait
            while time.monotonic() < deadline:
                if not _alive(int(pid)):
                    return True
                time.sleep(0.05)
        return not _alive(int(pid))

    # ------------------------------------------------------------------ typing

    def type(self, text: str) -> None:
        """Type literal text: a leading dash, a quote or a $ stays text, not an option."""
        if not self._ours():
            raise BridgeError("freebuff is not running")
        result = self._tmux("send-keys", "-t", self.session, "-l", "--", text)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise BridgeError(f"could not type into the terminal: {detail or 'unknown error'}")

    def press_enter(self) -> None:
        if self.is_alive():
            try:
                self._tmux("send-keys", "-t", self.session, "Enter")
            except (OSError, subprocess.SubprocessError):
                pass

    def send(self, text: str) -> None:
        """Type one line into the CLI and press Enter."""
        line = " ".join(text.split())
        if not line:
            raise BridgeError("empty question")
        self.type(line)
        self.press_enter()

    def cancel(self) -> None:
        """Ask the running turn to stop, and keep the session alive for the person watching."""
        self._cancel.set()
        if self.is_alive():
            try:
                self._tmux("send-keys", "-t", self.session, "C-c")
            except (OSError, subprocess.SubprocessError):
                pass

    def clear_line(self) -> None:
        if self.is_alive():
            try:
                self._tmux("send-keys", "-t", self.session, "C-u")
            except (OSError, subprocess.SubprocessError):
                pass

    def _wait_ready(self, limit: float = 25.0) -> None:
        """Wait for the terminal to stop painting before typing into it.

        Typing during startup loses the text silently, because the UI is not reading input
        yet. A quiet screen for a moment is the only honest signal the UI offers.
        """
        deadline = time.monotonic() + limit
        last: str | None = None
        quiet_since = time.monotonic()
        while time.monotonic() < deadline:
            if self._cancel.is_set():
                return
            if not self.is_alive():
                raise BridgeError("freebuff exited while starting")
            now = time.monotonic()
            current = self.screen(4000)
            if current != last:
                last, quiet_since = current, now
            elif now - quiet_since > 1.2:
                return
            time.sleep(0.2)

    def prompt(self, question: str) -> str:
        """The question as the CLI receives it, shaped for speech."""
        instruction = " ".join((self.cfg.instruction or "").split())
        if not instruction:
            return question
        return f"{instruction}\n\nQuestion: {question}"

    # ----------------------------------------------------------------- one run

    def run(self, question: str, on_event: EventFn, timeout: float | None = None) -> dict:
        """Ask one question and wait for the CLI to finish.

        on_event receives {"type": "action"|"answer"|"question"|"notice", ...} as the run
        progresses. Returns {"text", "question", "timed_out", "cancelled"}.
        """
        limit = float(timeout or self.cfg.timeout_s)
        self._cancel.clear()  # a stop pressed before this turn must not leak into it
        self.ensure()
        self._wait_ready()
        if self._cancel.is_set():
            return {"text": "", "question": None, "timed_out": False, "cancelled": True}

        # Remember what is already on disk, so the chat this turn produces can be told apart.
        before = transcripts.newest_chat(self.cfg.config_dir)
        base_len = len(transcripts.read_messages(before))
        started = time.time()
        prompt = self.prompt(question)
        self.send(prompt)

        seen_actions = 0
        spoken_text = ""
        last_mtime = 0.0
        stable_since = 0.0
        accepted_at: float | None = None
        attempts = 1

        while True:
            now = time.time()
            if self._cancel.is_set():
                return {"text": spoken_text, "question": None, "timed_out": False, "cancelled": True}
            if now - started > limit:
                on_event({"type": "notice", "level": "warn", "text": "Freebuff did not finish in time."})
                self.cancel()
                return {"text": spoken_text, "question": None, "timed_out": True}

            if not self.is_alive():
                raise BridgeError("freebuff exited during the run")

            path = self._turn_file(started)
            messages = transcripts.read_messages(path)
            if path is not None and path != before:
                # The CLI opened a new chat: the whole file belongs to this turn.
                before = path
                base_len = 0
            tail = messages[base_len:]

            if accepted_at is None:
                question_msg = next((m for m in tail if m.get("variant") == "user"), None)
                if question_msg is not None:
                    accepted_at = now
                elif attempts < 3 and now - started > 12 * attempts:
                    # A slow start or an ad screen can swallow the first line. Type it again.
                    attempts += 1
                    self.clear_line()
                    self.send(prompt)

            ai = transcripts.last_ai(tail)
            if ai:
                for action in transcripts.actions(ai)[seen_actions:]:
                    seen_actions += 1
                    on_event({"type": "action", **action})

                text = transcripts.message_text(ai)
                if text and text != spoken_text:
                    spoken_text = text
                    on_event({"type": "answer", "text": text, "complete": False})

                asked = transcripts.question_block(ai)
                if asked:
                    q = asked.get("question") or "Freebuff needs an answer."
                    on_event({"type": "question", "text": str(q), "complete": True})
                    return {"text": str(q), "question": str(q), "timed_out": False}

                try:
                    mtime = path.stat().st_mtime if path else 0.0
                except OSError:
                    mtime = 0.0
                if mtime != last_mtime:
                    last_mtime, stable_since = mtime, now

                if transcripts.complete(tail) and now - stable_since > 0.6:
                    on_event({"type": "answer", "text": spoken_text, "complete": True})
                    return {"text": spoken_text, "question": None, "timed_out": False}

            time.sleep(0.25)

    def _turn_file(self, started: float) -> Path | None:
        """The chat file this turn is writing to: newest one touched since the question left."""
        best: tuple[float, Path] | None = None
        for path in transcripts.chat_files(self.cfg.config_dir):
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if mtime < started - 2:
                continue
            if best is None or mtime > best[0]:
                best = (mtime, path)
        return best[1] if best else None
