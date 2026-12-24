"""The remote door: who may open the panel, and which pages may drive the socket."""

from __future__ import annotations

import pytest

from mach import config as config_mod
from mach.server.app import allowed, check_bind, same_site


def test_this_machine_needs_no_token():
    assert allowed("127.0.0.1", "", "")
    assert allowed("::1", "wrong", "s3cret")
    assert allowed("localhost", "", "")


def test_another_machine_needs_the_token():
    assert not allowed("100.64.0.7", "", "s3cret")
    assert not allowed("192.168.1.20", "nope", "s3cret")
    assert allowed("100.64.0.7", "s3cret", "s3cret")


def test_no_token_means_no_remote_at_all():
    assert not allowed("100.64.0.7", "", "")


def test_another_site_may_not_drive_the_socket():
    assert same_site(None, "127.0.0.1:8765")  # curl and scripts send no Origin
    assert same_site("http://127.0.0.1:8765", "127.0.0.1:8765")
    assert same_site("http://machlinuxos.tailcbb6f2.ts.net:8765", "machlinuxos.tailcbb6f2.ts.net:8765")
    assert not same_site("https://evil.example", "127.0.0.1:8765")
    assert not same_site("null", "127.0.0.1:8765")
    assert not same_site("http://127.0.0.1:8765.evil.example", "127.0.0.1:8765")


def test_bind_refuses_a_network_without_a_token(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("MACH_TOKEN", raising=False)
    cfg = config_mod.Config()
    cfg.host = "0.0.0.0"
    with pytest.raises(SystemExit):
        check_bind(cfg)
    cfg.host = "127.0.0.1"
    check_bind(cfg)
    cfg.host = "0.0.0.0"
    cfg.access_token = "s3cret"
    check_bind(cfg)


def test_token_comes_from_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("MACH_TOKEN", raising=False)
    cfg = config_mod.Config()
    assert cfg.token == ""
    path = tmp_path / "mach" / "token"
    path.parent.mkdir(parents=True)
    path.write_text("from-file\n", "utf-8")
    assert cfg.token == "from-file"
    monkeypatch.setenv("MACH_TOKEN", "from-env")
    assert cfg.token == "from-env"
