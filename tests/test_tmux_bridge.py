"""The tmux bridge: start the CLI, type into it, read the screen, and share the session.

These tests use a stand-in for the Freebuff CLI, so they cost no quota and need no network.
They do use a real tmux server, which is the part that can go wrong.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time

import pytest

from mach import config as config_mod
from mach.brain import bridge as bridge_mod

pytestmark = pytest.mark.skipif(shutil.which("tmux") is None, reason="tmux is not installed")

SESSION = "mach-test-bridge"


def _alive(pid: int) -> bool:
    return bridge_mod._alive(pid)


def _wait_for(predicate, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "freebuff"
    fake.write_text(
        "#!/bin/sh\n"
        "trap '' HUP\n"
        "echo $$ > \"$PWD/fake.pid\"\n"
        "printf 'FAKE FREEBUFF READY\\n'\n"
        "while IFS= read -r line; do printf 'got: %s\\n' \"$line\"; done\n",
        "utf-8",
    )
    fake.chmod(0o755)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    cfg = config_mod.Config()
    cfg.workspace = workspace
    cfg.tmux_session = SESSION
    made = bridge_mod.FreebuffBridge(cfg)
    yield made
    made.stop(force=True)


def test_session_name_is_safe_for_tmux():
    assert bridge_mod.session_name("mach") == "mach"
    assert bridge_mod.session_name("mach.dev:1") == "mach-dev-1"
    assert bridge_mod.session_name("   ") == "mach"
    assert bridge_mod.session_name("../etc/passwd") == "etc-passwd"


def test_start_types_and_stops(bridge):
    bridge.start()
    assert bridge.is_alive()
    assert _wait_for(lambda: "FAKE FREEBUFF READY" in bridge.screen())

    bridge.send("what is 6 times 7")
    assert _wait_for(lambda: "got: what is 6 times 7" in bridge.screen())
    assert bridge.rss_mb() > 0

    bridge.stop()
    assert not bridge.is_alive()


def test_text_is_typed_literally(bridge):
    bridge.start()
    assert _wait_for(lambda: "FAKE FREEBUFF READY" in bridge.screen())

    bridge.send("-x --help 'quoted' $HOME ~/file")
    assert _wait_for(lambda: "got: -x --help 'quoted' $HOME ~/file" in bridge.screen())


def test_a_person_can_type_in_the_same_session(bridge):
    bridge.start()
    assert _wait_for(lambda: "FAKE FREEBUFF READY" in bridge.screen())

    subprocess.run(
        ["tmux", "send-keys", "-t", bridge.session, "-l", "--", "typed by hand"], check=True
    )
    subprocess.run(["tmux", "send-keys", "-t", bridge.session, "Enter"], check=True)

    assert _wait_for(lambda: "got: typed by hand" in bridge.screen())


def test_send_without_a_session_is_an_error(bridge):
    with pytest.raises(bridge_mod.BridgeError):
        bridge.send("anyone there")


def test_stop_leaves_no_cli_process_behind(bridge):
    bridge.start()
    pid_file = bridge.cfg.workspace / "fake.pid"
    assert _wait_for(pid_file.exists)
    pid = int(pid_file.read_text())
    assert _alive(pid)

    bridge.stop()
    assert not bridge.is_alive()
    assert _wait_for(lambda: not _alive(pid), timeout=5), "the CLI still runs after stop"


def test_a_persons_own_session_is_never_typed_into(bridge):
    # A session with the same name that Mach did not make can be a shell.
    subprocess.run(
        ["tmux", "new-session", "-d", "-s", bridge.session, "bash", "--norc"], check=True
    )
    try:
        with pytest.raises(bridge_mod.BridgeError):
            bridge.start()
        with pytest.raises(bridge_mod.BridgeError):
            bridge.send("touch SHOULD-NOT-EXIST")
    finally:
        assert bridge.is_alive()  # stop leaves a session that is not Mach's alone
        bridge.stop()
        assert bridge.is_alive()
        subprocess.run(["tmux", "kill-session", "-t", bridge.session], check=False)


def test_stop_after_an_outside_kill_removes_the_cli(bridge):
    bridge.start()
    pid_file = bridge.cfg.workspace / "fake.pid"
    assert _wait_for(pid_file.exists)
    pid = int(pid_file.read_text())

    subprocess.run(["tmux", "kill-session", "-t", bridge.session], check=False)
    assert _wait_for(lambda: not bridge.is_alive())
    bridge.stop()
    assert _wait_for(lambda: not _alive(pid), timeout=5), "the CLI outlived its session"


def test_stop_is_idempotent(bridge):
    bridge.stop()
    bridge.stop()
    assert not bridge.is_alive()
