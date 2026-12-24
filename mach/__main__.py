"""Mach command line.

    mach                 run the daemon and the screen server
    mach ui              screen server only (no microphone, no voice)
    mach ask "..."       one question through Freebuff, printed to the terminal
    mach say "..."       speak text, to test the voice
    mach transcribe f.wav  transcribe a 16 kHz mono wav, to test the ears
    mach remote          show how another computer reaches this one
    mach selftest        check every part this device needs
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import config as config_mod
from .brain import speech, transcripts
from .events import Bus
from .state import State


def _log(message: str) -> None:
    print(f"mach: {message}", flush=True)


def _as_interrupt(signum: int, frame: object) -> None:  # noqa: ARG001
    """Turn a stop signal into the same path as Ctrl-C, so the shutdown code runs."""
    raise KeyboardInterrupt


# --------------------------------------------------------------------- daemon


def cmd_daemon(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    from .daemon import Controller
    from .server import app as server_app

    bus = Bus()
    controller = Controller(cfg, bus, log=_log)
    missing = cfg.missing()
    for item in missing:
        bus.notice(item, "warn")

    if not args.no_ears:
        controller.start_ears()
    else:
        bus.notice("Microphone off. The screen and the API still work.", "info")

    # systemd stops a service with SIGTERM. Without this, Python exits at once and the
    # Freebuff session is left running and holding the profile lock.
    signal.signal(signal.SIGTERM, _as_interrupt)

    mode = "daemon" if not args.no_ears else "no-ears"
    _log(f"{mode} on http://{cfg.host}:{cfg.port} — workspace {cfg.workspace}")
    try:
        server_app.serve(cfg, bus, controller)
    except KeyboardInterrupt:
        pass
    finally:
        controller.shutdown()
    return 0


def cmd_ui(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    from .daemon import Controller
    from .server import app as server_app

    bus = Bus()
    controller = Controller(cfg, bus, log=_log)
    _log(f"screen server on http://{cfg.host}:{cfg.port} (no microphone, no voice)")
    try:
        server_app.serve(cfg, bus, controller)
    except KeyboardInterrupt:
        pass
    finally:
        controller.shutdown()
    return 0


# ----------------------------------------------------------------------- ask


def cmd_ask(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    from .audio.tts import Speaker
    from .brain.bridge import BridgeError, FreebuffBridge

    bus = Bus()
    bridge = FreebuffBridge(cfg, log=lambda m: None)
    started = time.monotonic()

    def on_event(event: dict) -> None:
        kind = event.get("type")
        if kind == "action":
            status = {"ok": "", "fail": " (failed)", "run": " …"}.get(event.get("status", ""), "")
            print(f"  · {event.get('verb','').upper():<14} {event.get('target','')}{status}", flush=True)
        elif kind == "answer":
            if event.get("complete"):
                print(f"\nMACH: {event.get('text','')}\n", flush=True)
        elif kind == "question":
            print(f"\nMACH asks: {event.get('text','')}\n", flush=True)
        elif kind == "notice":
            print(f"  ! {event.get('text','')}", flush=True)

    print(f"mach: asking {args.text!r}", flush=True)
    try:
        result = bridge.run(args.text, on_event)
    except BridgeError as exc:
        print(f"mach: {exc}", file=sys.stderr)
        return 2
    finally:
        bridge.stop()

    answer = (result.get("text") or "").strip()
    took = time.monotonic() - started
    print(f"mach: {took:.1f}s, {len(answer.split())} words", flush=True)

    if answer and not args.no_speech:
        speaker = Speaker(cfg, bus)
        spoken = speech.to_speech(answer, cfg.max_speech_words)
        print(f"mach: speaking {spoken!r}", flush=True)
        if not speaker.say(spoken):
            print("mach: voice unavailable (Piper voice model or aplay missing)", file=sys.stderr)
    return 0 if answer else 1


# ------------------------------------------------------- transcribe and speak


def cmd_transcribe(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    from .wake.listener import transcribe_wav

    path = Path(args.path).expanduser()
    if not path.exists():
        print(f"mach: no such file: {path}", file=sys.stderr)
        return 2
    result = transcribe_wav(cfg, path)
    print(f"wake: {'yes' if result['wake'] else 'no'}")
    print(f"text: {result['text']}")
    return 0


def cmd_say(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    from .audio.tts import Speaker

    speaker = Speaker(cfg, Bus(), log=_log)
    ok = speaker.say(args.text)
    speaker.cleanup()
    return 0 if ok else 1


# -------------------------------------------------------------------- remote


def _tailscale() -> dict:
    """Tailscale's own view of this machine, or {} when it is not installed."""
    exe = shutil.which("tailscale")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "status", "--json"], capture_output=True, text=True, timeout=20
        ).stdout
        data = json.loads(out or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"installed": True}
    me = data.get("Self") or {}
    ips = me.get("TailscaleIPs") or []
    return {
        "installed": True,
        "state": str(data.get("BackendState") or ""),
        "name": str(me.get("DNSName") or "").rstrip("."),
        "ip": str(ips[0]) if ips else "",
    }


def cmd_remote(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    """Print how another computer reaches this one."""
    net = _tailscale()
    token = cfg.token

    if not net:
        print("tailscale: not installed — run: bash scripts/remote.sh")
    elif not net.get("state") == "Running":
        print(f"tailscale: {net.get('state') or 'not connected'} — run: sudo tailscale up --ssh")
    else:
        print(f"tailscale: running at {net.get('name') or '?'} {net.get('ip') or ''}".rstrip())

    if cfg.local_only:
        print(f"panel:     http://127.0.0.1:{cfg.port} (this machine only)")
        print("           run scripts/remote.sh to open it to your tailnet")
        return 0 if net else 1

    who = net.get("name") or net.get("ip") or "<this-pi>"
    if not token:
        print(f"token:     missing — write one to {cfg.token_path}")
        print(f"panel:     http://{who}:{cfg.port} (locked until a token exists)")
        return 1

    print(f"panel:     http://{who}:{cfg.port}/?k={token}")
    print(f"terminal:  ssh -t {Path.home().name}@{who} tmux attach -t {cfg.tmux_session}")
    print(f"shell:     ssh {Path.home().name}@{who}")
    print(f"screen:    vnc://{who}:5900 (the Pi desktop on the tailnet address only)")
    print(f"token:     {cfg.token_path}")
    return 0


# ------------------------------------------------------------------ selftest


class Test:
    def __init__(self) -> None:
        self.failed = 0
        self.warned = 0

    def check(self, name: str, ok: bool, detail: str = "", hard: bool = True) -> None:
        mark = "ok  " if ok else ("FAIL" if hard else "warn")
        if not ok:
            if hard:
                self.failed += 1
            else:
                self.warned += 1
        print(f"[{mark}] {name}{(' — ' + detail) if detail else ''}", flush=True)


def cmd_selftest(cfg: config_mod.Config, args: argparse.Namespace) -> int:
    t = Test()

    t.check("Python 3.11+", sys.version_info >= (3, 11), sys.version.split()[0])
    t.check("config", config_mod.config_path().exists(), str(config_mod.config_path()), hard=False)

    exe = shutil.which("freebuff")
    version = ""
    if exe:
        try:
            version = subprocess.run(
                [exe, "--version"], capture_output=True, text=True, timeout=25
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            version = ""
    t.check("Freebuff CLI", bool(exe), version or (exe or "not on PATH"))

    creds = cfg.config_dir / "credentials.json"
    t.check("Freebuff login", creds.exists(), "run: freebuff login", hard=False)

    t.check("Vosk model", cfg.wake_model.exists(), str(cfg.wake_model))
    try:
        import vosk  # noqa: F401

        t.check("vosk import", True)
    except Exception as exc:  # noqa: BLE001
        t.check("vosk import", False, str(exc))

    voice_ok = cfg.voice_model.exists() and cfg.voice_model.with_suffix(".onnx.json").exists()
    t.check("Piper voice", voice_ok, str(cfg.voice_model))
    try:
        import piper  # noqa: F401

        t.check("piper import", True)
    except Exception as exc:  # noqa: BLE001
        t.check("piper import", False, str(exc))

    t.check("aplay", bool(shutil.which("aplay")), "alsa-utils")

    if cfg.workspace.exists():
        probe = cfg.workspace / ".mach-write-test"
        try:
            probe.write_text("ok")
            probe.unlink()
            t.check("workspace writable", True, str(cfg.workspace))
        except OSError as exc:
            t.check("workspace writable", False, str(exc))
    else:
        t.check("workspace writable", False, f"missing: {cfg.workspace}")

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        inputs = [d["name"] for d in devices if d.get("max_input_channels", 0) > 0]
        t.check("microphone", bool(inputs), inputs[0] if inputs else "no input device", hard=False)
    except Exception as exc:  # noqa: BLE001
        t.check("microphone", False, f"pip install sounddevice: {exc}", hard=False)

    sock = socket.socket()
    busy = sock.connect_ex((cfg.host, cfg.port)) == 0
    sock.close()
    t.check("port free", not busy, f"{cfg.host}:{cfg.port}" + (" is already in use" if busy else ""), hard=False)

    try:
        mem = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            if key in ("MemTotal", "MemAvailable"):
                mem[key] = int(value.split()[0]) / 1024
        total = mem.get("MemTotal", 0)
        t.check("memory", total > 3000, f"{total/1024:.1f} GB total, {mem.get('MemAvailable',0)/1024:.1f} GB free", hard=False)
    except (OSError, ValueError):
        pass

    t.check("tmux", bool(shutil.which("tmux")), "apt-get install tmux", hard=False)

    net = _tailscale()
    if not net:
        t.check("Tailscale", False, "for remote access: bash scripts/remote.sh", hard=False)
    else:
        where = net.get("name") or net.get("ip") or ""
        t.check(
            "Tailscale",
            net.get("state") == "Running",
            f"{net.get('state') or 'not connected'} {where}".strip(),
            hard=False,
        )
    t.check(
        "remote access",
        cfg.local_only or bool(cfg.token),
        f"{cfg.host}:{cfg.port}" + (" with a token" if cfg.token else ", on this machine only"),
        hard=False,
    )

    chats = transcripts.newest_chat(cfg.config_dir)
    t.check("Freebuff transcripts", chats is not None, str(chats.parent if chats else cfg.config_dir / "projects"), hard=False)

    t.check("audio output", bool(shutil.which("aplay")), "", hard=False)

    print()
    print(f"{t.failed} failed, {t.warned} warnings")
    return 1 if t.failed else 0


# ---------------------------------------------------------------------- entry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mach", description="Mach: a voice assistant on a Raspberry Pi.")
    parser.add_argument("--config", type=Path, default=None, help="path to config.toml")
    subs = parser.add_subparsers(dest="command")

    daemon = subs.add_parser("daemon", help="run the assistant and the screen server")
    daemon.add_argument("--no-ears", action="store_true", help="skip the microphone")
    daemon.set_defaults(func=cmd_daemon)

    ui = subs.add_parser("ui", help="screen server only")
    ui.set_defaults(func=cmd_ui)

    ask = subs.add_parser("ask", help="ask one question and print the answer")
    ask.add_argument("text")
    ask.add_argument("--no-speech", "--no-tts", dest="no_speech", action="store_true")
    ask.set_defaults(func=cmd_ask)

    say = subs.add_parser("say", help="speak text")
    say.add_argument("text")
    say.set_defaults(func=cmd_say)

    tr = subs.add_parser("transcribe", help="transcribe a 16 kHz mono wav")
    tr.add_argument("path")
    tr.set_defaults(func=cmd_transcribe)

    rm = subs.add_parser("remote", help="show the addresses another computer can use")
    rm.set_defaults(func=cmd_remote)

    st = subs.add_parser("selftest", help="check the parts this device needs")
    st.set_defaults(func=cmd_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = config_mod.load(args.config)
    if not getattr(args, "func", None):
        args = parser.parse_args([*(argv or []), "daemon"])
    func = getattr(args, "func", cmd_daemon)
    if func is cmd_daemon and not hasattr(args, "no_ears"):
        args.no_ears = False
    return int(func(cfg, args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
