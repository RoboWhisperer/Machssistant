"""Offline wake word and question capture, with Vosk on a small English model.

One recognizer listens for the phrase. When it fires, a second recognizer takes over and
transcribes the question. Both run on the same 16 kHz microphone stream, so there is one
audio pipeline and no cloud call anywhere.
"""

from __future__ import annotations

import json
import queue
import threading
import time
import wave
from pathlib import Path
from typing import Callable

from .. import config as config_mod
from ..brain import speech
from ..events import Bus
from ..state import State

RATE = 16000
BLOCK = 1600  # 100 ms at 16 kHz


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("'", "'").split())


class Listener:
    def __init__(
        self,
        cfg: config_mod.Config,
        bus: Bus,
        on_question: Callable[[str], None],
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.bus = bus
        self.on_question = on_question
        self.log = log or (lambda msg: None)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._ptt = threading.Event()
        self.muted = threading.Event()

    # ------------------------------------------------------------------ api

    def start(self) -> bool:
        self._thread = threading.Thread(target=self._run, name="mouth-ears", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def push_to_talk(self, on: bool) -> None:
        if on:
            self._ptt.set()
        else:
            self._ptt.clear()

    # --------------------------------------------------------------- the loop

    def _run(self) -> None:
        try:
            import sounddevice as sd  # noqa: PLC0415 - optional dependency
            import vosk  # noqa: PLC0415
        except Exception as exc:  # noqa: BLE001
            self.log(f"microphone disabled: {exc}")
            self.bus.notice("Microphone unavailable. Hold the button to type instead.", "warn")
            return

        if not self.cfg.wake_model.exists():
            self.log(f"vosk model missing: {self.cfg.wake_model}")
            self.bus.notice(f"Wake word model missing: {self.cfg.wake_model}", "warn")
            return

        vosk.SetLogLevel(-1)
        model = vosk.Model(str(self.cfg.wake_model))
        names = [self.cfg.phrase, *[a for a in self.cfg.wake_alternates if a]]
        kws = vosk.KaldiRecognizer(model, RATE, json.dumps([*names, "[unk]"]))
        cmd = vosk.KaldiRecognizer(model, RATE)

        audio: queue.Queue[bytes] = queue.Queue(maxsize=64)

        def callback(indata, frames, time_info, status) -> None:  # noqa: ANN001
            try:
                audio.put_nowait(bytes(indata))
            except queue.Full:
                pass

        device = self.cfg.input_device or None
        if isinstance(device, str) and device.isdigit():
            device = int(device)

        try:
            stream = sd.RawInputStream(
                samplerate=RATE,
                blocksize=BLOCK,
                device=device,
                dtype="int16",
                channels=1,
                callback=callback,
            )
        except Exception as exc:  # noqa: BLE001
            self.log(f"microphone open failed: {exc}")
            # ALSA says "Error querying device -1" when there is no microphone.
            # Show a plain message on the screen, not the raw ALSA error.
            try:
                found = any(
                    d.get("max_input_channels", 0) > 0 for d in sd.query_devices()
                )
            except Exception:  # noqa: BLE001
                found = True
            if found:
                self.bus.notice(f"Microphone open failed: {exc}", "warn")
            else:
                self.bus.notice("No microphone found. Voice input is off. Hold the button to type.", "warn")
            return

        self.log("listening for the wake word")
        listening = False
        silent_since = time.monotonic()
        started = 0.0
        partial = ""

        with stream:
            while not self._stop.is_set():
                try:
                    chunk = audio.get(timeout=0.4)
                except queue.Empty:
                    continue
                if self.muted.is_set():
                    continue

                self.bus.set_level(self._level(chunk))

                if not listening and not self._ptt.is_set():
                    if kws.AcceptWaveform(chunk):
                        heard = _norm(json.loads(kws.Result()).get("text", ""))
                        if self._is_wake(heard):
                            listening = True
                    elif self._is_wake(_norm(json.loads(kws.PartialResult()).get("partial", ""))):
                        listening = True
                    if listening:
                        kws.Reset()
                        cmd.Reset()
                        started = time.monotonic()
                        silent_since = started
                        partial = ""
                        self.bus.set_state(State.LISTENING)
                        self.bus.notice("", "silent")
                    continue

                # Capture mode: push-to-talk or wake word already fired.
                if not listening:
                    listening = True
                    cmd.Reset()
                    started = time.monotonic()
                    silent_since = started
                    partial = ""
                    self.bus.set_state(State.LISTENING)

                final = cmd.AcceptWaveform(chunk)
                if final:
                    partial = json.loads(cmd.Result()).get("text", "")
                else:
                    now_partial = json.loads(cmd.PartialResult()).get("text", "")
                    if now_partial != partial:
                        partial = now_partial
                        silent_since = time.monotonic()
                    elif time.monotonic() - silent_since > self.cfg.silence_ms / 1000:
                        partial = json.loads(cmd.FinalResult()).get("text", "")

                elapsed = time.monotonic() - started
                quiet_enough = time.monotonic() - silent_since > self.cfg.silence_ms / 1000
                if final or (partial and quiet_enough) or elapsed > self.cfg.max_utterance_s:
                    spoken = speech.strip_wake(partial, self.cfg.phrase, self.cfg.wake_alternates)
                    listening = False
                    cmd.Reset()
                    self.bus.set_state(State.IDLE)
                    if spoken:
                        self.on_question(spoken)
                    else:
                        self.bus.notice("I did not catch that.", "warn")
                    # Drop whatever piled up while Mach was busy.
                    while not audio.empty():
                        try:
                            audio.get_nowait()
                        except queue.Empty:
                            break

    def _is_wake(self, heard: str) -> bool:
        """Only near the start of what was heard: "mark" is also an ordinary word."""
        names = {self.cfg.phrase, *self.cfg.wake_alternates}
        words = heard.split()[:2]
        return any(word in names for word in words)

    @staticmethod
    def _level(chunk: bytes) -> float:
        if not chunk:
            return 0.0
        peak = 0
        for i in range(0, len(chunk) - 1, 2):
            value = abs(int.from_bytes(chunk[i : i + 2], "little", signed=True))
            if value > peak:
                peak = value
        return min(1.0, peak / 32768.0 * 2.0)


def _to_16k(path: Path) -> bytes:
    """Any mono/stereo wav to 16 kHz mono PCM, so a file from anywhere can be tested."""
    import numpy as np  # noqa: PLC0415

    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        raw = wav.readframes(wav.getnframes())
    if width != 2:
        raise SystemExit(f"{path}: needs 16-bit samples, got {width * 8}-bit")
    data = np.frombuffer(raw, dtype="<i2")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1).astype("<i2")
    if rate != RATE and data.size:
        count = int(round(data.size * RATE / rate))
        data = np.interp(
            np.linspace(0, data.size - 1, count, dtype="float64"),
            np.arange(data.size, dtype="float64"),
            data.astype("float64"),
        ).astype("<i2")
    return data.tobytes()


def transcribe_wav(cfg: config_mod.Config, path: Path) -> dict:
    """Transcribe a wav file. Used by `mach transcribe` and the selftest."""
    import vosk  # noqa: PLC0415

    vosk.SetLogLevel(-1)
    model = vosk.Model(str(cfg.wake_model))
    pcm = _to_16k(path)
    rec = vosk.KaldiRecognizer(model, RATE)
    parts: list[str] = []
    step = RATE * 2 // 5  # 400 ms per chunk
    for start in range(0, len(pcm), step):
        if rec.AcceptWaveform(pcm[start : start + step]):
            parts.append(json.loads(rec.Result()).get("text", ""))
    parts.append(json.loads(rec.FinalResult()).get("text", ""))
    text = " ".join(p for p in parts if p).strip()
    heard = text.lower().split()
    return {
        "text": text,
        "wake": any(w in heard for w in {cfg.phrase, *cfg.wake_alternates}),
    }
