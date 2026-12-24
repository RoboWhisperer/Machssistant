"""Speak. Piper makes the audio, aplay plays it, the dial rides the real level."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from array import array
from pathlib import Path
from typing import Callable

from .. import config as config_mod
from ..events import Bus


def _rms_levels(path: Path, window_ms: int = 50) -> list[float]:
    """Peak level per window, 0..1, so the needle follows the voice."""
    try:
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            width = wav.getsampwidth()
            frames = wav.readframes(wav.getnframes())
    except (OSError, wave.Error, EOFError):
        return []
    if width != 2:
        return []
    samples = array("h")
    samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
    step = max(1, int(rate * window_ms / 1000))
    levels: list[float] = []
    peak = 0
    for i, value in enumerate(samples):
        peak = max(peak, abs(value))
        if (i + 1) % step == 0:
            levels.append(min(1.0, peak / 32768.0 * 2.2))
            peak = 0
    if peak:
        levels.append(min(1.0, peak / 32768.0 * 2.2))
    return levels


class Speaker:
    """Text to speech, off the caller's thread."""

    def __init__(self, cfg: config_mod.Config, bus: Bus, log: Callable[[str], None] | None = None) -> None:
        self.cfg = cfg
        self.bus = bus
        self.log = log or (lambda msg: None)
        self._voice = None
        self._lock = threading.Lock()
        self._player: subprocess.Popen | None = None
        self._stop = threading.Event()
        self._tmp: list[Path] = []

    # ------------------------------------------------------------ synthesis

    def _load_voice(self):
        if self._voice is not None:
            return self._voice
        if not self.cfg.voice_model.exists():
            raise FileNotFoundError(f"Piper voice not found: {self.cfg.voice_model}")
        from piper import PiperVoice  # heavy import, only when speaking

        self._voice = PiperVoice.load(str(self.cfg.voice_model))
        return self._voice

    def _synth(self, text: str) -> Path | None:
        out = Path(tempfile.mkstemp(prefix="mach-", suffix=".wav")[1])
        self._tmp.append(out)
        try:
            voice = self._load_voice()
        except Exception as exc:  # noqa: BLE001 - report, never crash the daemon
            self.log(f"piper unavailable: {exc}")
            return None

        # piper-tts renamed the method between 1.2 and 1.9; try both.
        for name in ("synthesize_wav", "synthesize"):
            fn = getattr(voice, name, None)
            if fn is None:
                continue
            try:
                with wave.open(str(out), "wb") as wav:
                    fn(text, wav)
            except (TypeError, ValueError, AttributeError):
                continue
            if out.exists() and out.stat().st_size > 1024:
                return out

        # Last resort: the module CLI, which is stable across releases.
        model = str(self.cfg.voice_model)
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "piper", "-m", model, "-f", str(out), "--", text],
                capture_output=True,
                timeout=120,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            self.log(f"piper cli failed: {exc}")
            return None
        if proc.returncode == 0 and out.exists() and out.stat().st_size > 1024:
            return out
        self.log("piper synthesis failed: " + proc.stderr.decode("utf-8", "replace")[-300:])
        return None

    # ------------------------------------------------------------- playback

    def _aplay(self, path: Path, levels: list[float]) -> None:
        cmd = ["aplay", "-q"]
        if self.cfg.output_device:
            cmd += ["-D", self.cfg.output_device]
        cmd.append(str(path))
        try:
            self._player = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
            )
        except OSError as exc:
            self.log(f"aplay failed: {exc}")
            return
        index = 0
        # Never trust a sound card to finish: a stuck device must not hold the state for ever.
        deadline = time.monotonic() + len(levels) * 0.05 + 3.0
        while self._player.poll() is None and not self._stop.is_set():
            if index < len(levels):
                self.bus.set_level(levels[index])
                index += 1
            if time.monotonic() > deadline:
                break
            time.sleep(0.05)
        if self._player.poll() is None:
            self._player.terminate()
        self._player = None
        self.bus.set_level(0.0)

    def say(self, text: str) -> bool:
        """Speak now, blocking the calling thread. False when nothing was said."""
        text = (text or "").strip()
        if not text:
            return False
        self._stop.clear()
        with self._lock:
            path = self._synth(text)
            if path is None:
                return False
            levels = _rms_levels(path)
            self._aplay(path, levels)
            try:
                path.unlink()
                self._tmp.remove(path)
            except (OSError, ValueError):
                pass
        return True

    def chime(self) -> None:
        """A short two-tone pip: "I heard you". Generated, so no asset to ship."""
        rate = 22050
        samples = array("h")
        for freq, ms in ((660, 80), (0, 40), (990, 110)):
            count = int(rate * ms / 1000)
            for i in range(count):
                if freq == 0:
                    samples.append(0)
                    continue
                env = min(1.0, (i / 80), ((count - i) / 80))
                samples.append(int(9000 * env * math.sin(2 * math.pi * freq * i / rate)))
        path = Path(tempfile.mkstemp(prefix="mach-pip-", suffix=".wav")[1])
        try:
            with wave.open(str(path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(samples.tobytes())
            if shutil.which("aplay"):
                subprocess.run(
                    ["aplay", "-q", str(path)], timeout=10,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
        except (OSError, subprocess.SubprocessError, wave.Error):
            pass
        finally:
            try:
                path.unlink()
            except OSError:
                pass

    def stop(self) -> None:
        """Cut the voice immediately."""
        self._stop.set()
        player = self._player
        if player and player.poll() is None:
            try:
                player.terminate()
            except OSError:
                pass

    def cleanup(self) -> None:
        for path in list(self._tmp):
            try:
                os.unlink(path)
            except OSError:
                pass
        self._tmp.clear()
