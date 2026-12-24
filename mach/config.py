"""Configuration: TOML on disk, environment overrides, sane defaults."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_INSTRUCTION = (
    "Answer as a voice assistant. Use at most two short sentences that read naturally aloud. "
    "No markdown, no code, no lists, no questions back to me. If a tool helps, use it."
)


def _path(value: str | Path | None, fallback: Path) -> Path:
    if not value:
        return fallback.expanduser()
    return Path(str(value)).expanduser()


@dataclass
class Config:
    # audio
    input_device: str = ""
    gain: float = 1.0
    silence_ms: int = 900
    max_utterance_s: int = 15
    # voice
    voice_model: Path = field(default_factory=lambda: _path(None, Path("~/mach/models/en_US-lessac-medium.onnx")))
    length_scale: float = 1.0
    output_device: str = ""
    # wake
    phrase: str = "mach"
    wake_model: Path = field(
        default_factory=lambda: _path(None, Path("~/mach/models/vosk-model-small-en-us-0.15"))
    )
    wake_alternates: tuple[str, ...] = ("mock", "mark", "mach's")
    sensitivity: float = 0.6
    # brain
    workspace: Path = field(default_factory=lambda: _path(None, Path("~/mach/workspace")))
    freebuff_args: tuple[str, ...] = ("--continue",)
    tmux_session: str = "mach"
    timeout_s: int = 300
    max_speech_words: int = 70
    instruction: str = DEFAULT_INSTRUCTION
    # server
    host: str = "127.0.0.1"
    port: int = 8765
    access_token: str = ""
    # memory
    warn_rss_mb: int = 1200
    max_rss_mb: int = 1800

    @property
    def token_path(self) -> Path:
        """Where the remote access word is kept when it is not in config.toml."""
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        return base / "mach" / "token"

    @property
    def token(self) -> str:
        """The word that lets another machine open the panel.

        Environment first, then config.toml, then the file scripts/remote.sh writes.
        Empty means the panel is for this machine only, and stays on loopback.
        """
        for value in (os.environ.get("MACH_TOKEN"), self.access_token):
            if value:
                return str(value).strip()
        try:
            return self.token_path.read_text("utf-8").strip()
        except OSError:
            return ""

    @property
    def local_only(self) -> bool:
        """True when the panel listens on this machine only."""
        return self.host in ("127.0.0.1", "localhost", "::1")

    @property
    def config_dir(self) -> Path:
        """Where the Freebuff CLI keeps its chats."""
        return Path(os.environ.get("FREEBUFF_CONFIG_DIR", Path.home() / ".config" / "manicode"))

    @property
    def web_dir(self) -> Path:
        return ROOT / "web"

    def missing(self) -> list[str]:
        """Human-readable list of things the device needs but does not have."""
        out = []
        if not self.wake_model.exists():
            out.append(f"Vosk model missing: {self.wake_model}")
        if not self.voice_model.exists():
            out.append(f"Piper voice missing: {self.voice_model}")
        if not self.workspace.exists():
            out.append(f"Workspace missing: {self.workspace}")
        return out


def config_path() -> Path:
    env = os.environ.get("MACH_CONFIG")
    if env:
        return Path(env).expanduser()
    local = ROOT / "config.toml"
    if local.exists():
        return local
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "mach" / "config.toml"


def _str(value, fallback: str) -> str:
    return fallback if value is None else str(value)


def load(path: Path | None = None) -> Config:
    cfg = Config()
    p = path or config_path()
    data: dict = {}
    if p.exists():
        try:
            data = tomllib.loads(p.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise SystemExit(f"Mach: {p} is not valid TOML: {exc}") from exc

    audio = data.get("audio", {})
    voice = data.get("voice", {})
    wake = data.get("wake", {})
    brain = data.get("brain", {})
    server = data.get("server", {})
    memory = data.get("memory", {})

    cfg.input_device = _str(audio.get("input_device"), cfg.input_device)
    cfg.gain = float(audio.get("gain", cfg.gain))
    cfg.silence_ms = int(audio.get("silence_ms", cfg.silence_ms))
    cfg.max_utterance_s = int(audio.get("max_utterance_s", cfg.max_utterance_s))

    cfg.voice_model = _path(voice.get("model"), cfg.voice_model)
    cfg.length_scale = float(voice.get("length_scale", cfg.length_scale))
    cfg.output_device = _str(voice.get("output_device"), cfg.output_device)

    cfg.phrase = _str(wake.get("phrase"), cfg.phrase).lower()
    cfg.wake_model = _path(wake.get("model"), cfg.wake_model)
    cfg.wake_alternates = tuple(str(a).lower() for a in wake.get("alternates", cfg.wake_alternates))
    cfg.sensitivity = float(wake.get("sensitivity", cfg.sensitivity))

    cfg.workspace = _path(brain.get("workspace"), cfg.workspace)
    cfg.freebuff_args = tuple(brain.get("freebuff_args", cfg.freebuff_args))
    cfg.tmux_session = _str(brain.get("tmux_session"), cfg.tmux_session)
    cfg.timeout_s = int(brain.get("timeout_s", cfg.timeout_s))
    cfg.max_speech_words = int(brain.get("max_speech_words", cfg.max_speech_words))
    cfg.instruction = _str(brain.get("instruction"), cfg.instruction)

    cfg.host = _str(server.get("host"), cfg.host)
    cfg.port = int(server.get("port", cfg.port))
    cfg.access_token = _str(server.get("access_token"), cfg.access_token)

    cfg.warn_rss_mb = int(memory.get("warn_rss_mb", cfg.warn_rss_mb))
    cfg.max_rss_mb = int(memory.get("max_rss_mb", cfg.max_rss_mb))

    # Environment wins, for systemd overrides and quick tests.
    if os.environ.get("MACH_PORT"):
        cfg.port = int(os.environ["MACH_PORT"])
    if os.environ.get("MACH_HOST"):
        cfg.host = str(os.environ["MACH_HOST"])
    if os.environ.get("MACH_WORKSPACE"):
        cfg.workspace = _path(os.environ["MACH_WORKSPACE"], cfg.workspace)
    return cfg


__all__ = ["Config", "ROOT", "load", "config_path", "replace", "DEFAULT_INSTRUCTION"]
