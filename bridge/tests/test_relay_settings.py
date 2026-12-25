"""The RELAY setting: which relay, if any, and where its credential comes from."""

from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock

import pytest

from bridge.config import ConfigError, default_config, load_config
from bridge.relay_claims import RelayClaims, relay_settings

SECRET = "file-secret-0123456789abcdef"
FILE = f"""# Cloudflare Access service token for the bridge
unset PR_GATE_RELAY_TOKEN
export PR_GATE_RELAY_URL=https://relay.test
export PR_GATE_RELAY_CLIENT_ID='0123456789abcdef.access'
export PR_GATE_RELAY_CLIENT_SECRET="{SECRET}"
export RELAY_RUNTIME=bridge
export RELAY_WORK_REPO=owner/name  # the board
NODE_EXTRA_CA_CERTS=/ignored
"""
LOCAL = FILE.replace("https://relay.test", "https://127.0.0.1:8443")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine's ~/.config/plaza; returns a writer for its files."""
    folder = tmp_path / "plaza"
    folder.mkdir()
    monkeypatch.setattr("bridge.relay_claims.CONFIG_DIR", folder)

    def write(text, name="relay.env", mode=0o600):
        path = folder / name
        path.write_text(text)
        path.chmod(mode)
        return path

    return write


def claims(mode, tmp_path, **environ):
    environ.setdefault("RELAY_WORK_SECRET_FILE", str(tmp_path / "secret"))
    return RelayClaims.from_env(relay_settings(mode, environ)[0])


def test_relay_is_on_by_default_and_the_file_or_environment_changes_it(tmp_path):
    assert default_config().relay == "on"
    config = tmp_path / "config.json"
    config.write_text('{"RELAY": "off"}')
    assert load_config(config, environ={}).relay == "off"
    assert load_config(config, environ={"PLAZA_RELAY": "local"}).relay == "local"
    for bad in ('"of"', "false", '""', "null"):
        config.write_text(f'{{"RELAY": {bad}}}')
        with pytest.raises(ConfigError, match="RELAY"):
            load_config(config, environ={})


@pytest.mark.parametrize("mode", ["on", "local"])
def test_no_file_means_no_claims_and_says_so(machine, mode):
    settings, why = relay_settings(mode, {})
    assert RelayClaims.from_env(settings) is None
    assert "does not exist" in why


def test_on_reads_the_relays_own_env_file(machine, tmp_path):
    path = machine(FILE, mode=0o644)
    work = claims("on", tmp_path).work
    assert work.endpoint == "https://relay.test/v1/owner/name/work"
    assert work.headers["CF-Access-Client-Id"] == "0123456789abcdef.access"
    assert work.headers["CF-Access-Client-Secret"] == SECRET
    assert path.stat().st_mode & 0o777 == 0o600


def test_off_never_connects_whatever_is_set(machine, tmp_path):
    machine(FILE)
    machine(LOCAL, "relay-local.env")
    environ = dict(
        RELAY_WORK_REPO="env/repo",
        PR_GATE_RELAY_URL="https://env.test",
        PR_GATE_RELAY_TOKEN="t",
    )
    assert claims("off", tmp_path, **environ) is None


def test_the_environment_replaces_the_file_whole(machine, tmp_path):
    machine(FILE)
    work = claims(
        "on",
        tmp_path,
        RELAY_WORK_REPO="env/repo",
        PR_GATE_RELAY_URL="https://env.test",
        PR_GATE_RELAY_TOKEN="t",
    ).work
    assert work.endpoint == "https://env.test/v1/env/repo/work"
    assert SECRET not in work.headers.values()


def test_a_stray_credential_or_address_never_mixes_with_the_file(machine, tmp_path):
    machine(FILE)
    work = claims(
        "on",
        tmp_path,
        PR_GATE_RELAY_URL="https://other.test",
        PR_GATE_RELAY_CLIENT_SECRET="other",
        RELAY_WORK_HOLDER="desk",
    ).work
    assert work.endpoint.startswith("https://relay.test/")
    assert work.headers["CF-Access-Client-Secret"] == SECRET
    assert work.holder == "desk"


def test_local_uses_only_its_own_file_and_this_machine(machine, tmp_path):
    machine(FILE)
    environ = dict(
        RELAY_WORK_REPO="env/repo",
        PR_GATE_RELAY_URL="https://env.test",
        PR_GATE_RELAY_TOKEN="t",
    )
    assert claims("local", tmp_path, **environ) is None
    machine(LOCAL, "relay-local.env")
    work = claims("local", tmp_path, **environ).work
    assert work.endpoint == "https://127.0.0.1:8443/v1/owner/name/work"
    machine(FILE, "relay-local.env")
    with pytest.raises(ValueError, match="another machine"):
        claims("local", tmp_path)


def test_a_settings_files_ca_is_trusted_by_this_client_or_refused(machine, tmp_path):
    path = machine(f"{LOCAL}SSL_CERT_FILE={tmp_path}/missing.pem\n", "relay-local.env")
    with pytest.raises(ValueError, match="SSL_CERT_FILE") as error:
        claims("local", tmp_path)
    assert "missing.pem" not in str(error.value)
    assert f"({path} line 9)" in str(error.value)


def test_an_unreadable_process_ca_stops_startup_and_says_which(
    machine, tmp_path, monkeypatch
):
    machine(FILE)
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "missing.pem"))
    with pytest.raises(ValueError, match="process's SSL_CERT_FILE") as error:
        claims("on", tmp_path)
    assert "missing.pem" not in str(error.value)


def test_a_local_address_that_is_not_https_names_its_line(machine, tmp_path):
    path = machine(LOCAL.replace("https://", "http://"), "relay-local.env")
    with pytest.raises(ValueError, match="PR_GATE_RELAY_URL") as error:
        claims("local", tmp_path)
    assert f"({path} line 3)" in str(error.value)


@pytest.mark.parametrize(
    "text",
    [
        FILE.replace("export RELAY_WORK_REPO=owner/name", "#"),
        FILE.replace("export PR_GATE_RELAY_CLIENT_SECRET", "X"),
        FILE.replace("https://relay.test", "http://relay.test"),
        FILE + f"{SECRET}\n",
        FILE + f"PR_GATE_RELAY_TOKEN='{SECRET}\n",
        FILE + f"PR_GATE_RELAY_TOKEN={SECRET} extra\n",
    ],
)
def test_a_half_made_file_is_an_error_that_shows_no_secret(machine, tmp_path, text):
    machine(text)
    with pytest.raises(ValueError) as error:
        claims("on", tmp_path)
    assert SECRET not in str(error.value)


def test_the_file_must_be_a_regular_file(machine, tmp_path):
    target = machine(FILE, "elsewhere")
    (target.parent / "relay.env").symlink_to(target)
    with pytest.raises(ValueError, match="regular file"):
        relay_settings("on", {})


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["on", "off"])
async def test_the_bridge_says_which_relay_and_redacts_the_files_secret(
    machine, tmp_path, monkeypatch, capsys, mode
):
    from bridge import server as server_module

    machine(FILE)
    monkeypatch.delenv("RELAY_WORK_REPO", raising=False)
    monkeypatch.setenv("RELAY_WORK_SECRET_FILE", str(tmp_path / "secret"))
    settings = replace(default_config(), relay=mode)
    monkeypatch.setattr(server_module, "load_config", MagicMock(return_value=settings))

    class Built(Exception):
        pass

    recorder = MagicMock(side_effect=Built)
    monkeypatch.setattr(server_module, "BridgeRecorder", recorder)
    with pytest.raises(Built):
        await server_module.serve()
    err = capsys.readouterr().err
    assert SECRET not in err
    if mode == "off":
        assert 'Relay claims: off (RELAY is "off")' in err
        return
    assert "Relay claims: on (owner/name at https://relay.test)" in err
    redactions = recorder.call_args.kwargs["redactions"]
    assert {SECRET, "0123456789abcdef.access"} <= set(redactions)


@pytest.mark.asyncio
async def test_the_startup_line_needs_nothing_from_the_relay_client(
    tmp_path, monkeypatch, capsys
):
    """serve() names the board from the settings, so any client can stand in."""
    from bridge import server as server_module

    monkeypatch.setenv("RELAY_WORK_REPO", "owner/name")
    monkeypatch.setenv("PR_GATE_RELAY_URL", "https://relay.test/")
    monkeypatch.setenv("PR_GATE_RELAY_TOKEN", "t")
    monkeypatch.setenv("RELAY_WORK_SECRET_FILE", str(tmp_path / "secret"))
    monkeypatch.setattr("bridge.relay_claims.RelayWork", lambda *args: object())
    monkeypatch.setattr(
        server_module, "load_config", MagicMock(return_value=default_config())
    )

    class Built(Exception):
        pass

    monkeypatch.setattr(server_module, "BridgeRecorder", MagicMock(side_effect=Built))
    with pytest.raises(Built):
        await server_module.serve()
    assert "Relay claims: on (owner/name at https://relay.test)" in (
        capsys.readouterr().err
    )


SENTINEL = "TEST_SENTINEL_0123456789abcdef"
# A newline lost before the credential's line: the two become one value.
MERGED = f"PR_GATE_RELAY_TOKEN={SENTINEL}"


@pytest.mark.parametrize(
    "mode, line",
    [
        ("on", f"RELAY_WORK_BEAT_SECONDS=30{MERGED}"),
        ("on", f"export PR_GATE_RELAY_URL=https://relay.test{MERGED}"),
        ("on", f"RELAY_WORK_HOLDER='desk{MERGED}'"),
        ("on", f"RELAY_WORK_SECRET_FILE=/proc/none{MERGED}"),
        ("on", f"RELAY_RUNTIME=bridge{MERGED}"),
        ("local", f"SSL_CERT_FILE=/missing/ca.pem{MERGED}"),
        ("on", f"NODE_EXTRA_CA_CERTS=/ignored{MERGED}"),
        # Not only this file's names, and not only the exact NAME=value spelling.
        (
            "on",
            f'PR_GATE_RELAY_URL="https://relay.testPR_GATE_RELAY_TOKEN ={SENTINEL}"',
        ),
        ("on", f"PR_GATE_RELAY_URL=https://relay.testGITHUB_TOKEN={SENTINEL}"),
        ("on", f"RELAY_WORK_HOLDER=deskGITHUB_TOKEN={SENTINEL}"),
        ("on", f"RELAY_RUNTIME=bridgeGITHUB_TOKEN = {SENTINEL}"),
    ],
    ids=[
        "beat",
        "url",
        "holder",
        "secret-file",
        "runtime",
        "ca",
        "ignored-name",
        "url-quoted-spaced",
        "url-other-name",
        "holder-other-name",
        "runtime-other-name-spaced",
    ],
)
def test_the_real_bridge_names_a_merged_line_and_never_prints_it(tmp_path, mode, line):
    """The bridge as a user starts it: exit 2, the file and line, no credential."""
    folder = tmp_path / "home" / ".config" / "plaza"
    folder.mkdir(parents=True)
    address = "https://relay.test" if mode == "on" else "https://127.0.0.1:8443"
    path = folder / ("relay.env" if mode == "on" else "relay-local.env")
    # A complete, valid file apart from line 4, so nothing else stops startup.
    path.write_text(
        f"PR_GATE_RELAY_URL={address}\nRELAY_WORK_REPO=owner/name\n"
        f"PR_GATE_RELAY_CLIENT_ID=0123456789abcdef.access\n{line}\n"
        "PR_GATE_RELAY_CLIENT_SECRET=placeholder-0123456789abcdef\n"
    )
    path.chmod(0o600)
    environ = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("RELAY_", "PR_GATE_", "PLAZA_", "SSL_CERT"))
    }
    environ.update(HOME=str(tmp_path / "home"), PLAZA_RELAY=mode)
    bridge = Path(__file__).resolve().parents[1] / "bridge.py"
    try:
        result = subprocess.run(
            [sys.executable, str(bridge)],
            cwd=tmp_path,
            env=environ,
            capture_output=True,
            text=True,
            timeout=20,
        )
        code, output = result.returncode, result.stdout + result.stderr
    except subprocess.TimeoutExpired as running:
        code = None
        output = "".join(
            part.decode() if isinstance(part, bytes) else part or ""
            for part in (running.stdout, running.stderr)
        )
    assert SENTINEL not in output
    assert code == 2, "a merged line must stop startup"
    assert f"{path} line 4" in output


@pytest.mark.parametrize(
    "line, named",
    [
        ("RELAY_WORK_BEAT_SECONDS=soon", "RELAY_WORK_BEAT_SECONDS"),
        ("RELAY_WORK_HOLDER=d\u00e9sk", "RELAY_WORK_HOLDER"),
    ],
)
def test_a_bad_value_in_the_file_is_named_by_setting_and_line(
    machine, tmp_path, line, named
):
    path = machine(FILE + line + "\n")
    with pytest.raises(ValueError) as error:
        claims("on", tmp_path)
    message = str(error.value)
    assert message.startswith(named) and f"({path} line 9)" in message
    assert line.partition("=")[2] not in message


@pytest.mark.parametrize(
    "url",
    [
        "https://relay.test secret-0123456789",
        "https://relay.test\tsecret",
        "https://relay_secret.test",
        "https://relay.test:8443:secret",
        "https://secret@relay.test",
        "https://relay.test/secret",
    ],
)
def test_the_address_is_a_bare_https_origin_or_nothing_is_built(machine, tmp_path, url):
    """What the startup line prints can hold a host and a port, nothing else."""
    machine(FILE.replace("https://relay.test", f"'{url}'"))
    with pytest.raises(ValueError, match="PR_GATE_RELAY_URL") as error:
        claims("on", tmp_path)
    assert "secret" not in str(error.value)


def test_a_secret_file_setting_that_cannot_be_used_is_named_not_shown(
    machine, tmp_path
):
    short = tmp_path / f"short-{SENTINEL}"
    short.write_text("tiny")
    path = machine(FILE + f"RELAY_WORK_SECRET_FILE={short}\n")
    with pytest.raises(ValueError, match="RELAY_WORK_SECRET_FILE") as error:
        RelayClaims.from_env(relay_settings("on", {})[0])
    assert SENTINEL not in str(error.value)
    assert f"({path} line 9)" in str(error.value)
    missing = tmp_path / "no-such-folder" / SENTINEL / "secret"
    (tmp_path / "no-such-folder").write_text("a file, not a folder")
    machine(FILE + f"RELAY_WORK_SECRET_FILE={missing}\n")
    with pytest.raises(ValueError, match="RELAY_WORK_SECRET_FILE") as error:
        RelayClaims.from_env(relay_settings("on", {})[0])
    assert SENTINEL not in str(error.value)


@pytest.mark.parametrize("ca", [False, True])
def test_local_never_goes_through_a_proxy(machine, tmp_path, monkeypatch, ca):
    """RELAY=local stays on this machine whatever the shell's proxy says."""
    import certifi
    import urllib.request

    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("https_proxy", "http://proxy.invalid:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    extra = f"SSL_CERT_FILE={certifi.where()}\n" if ca else ""
    machine(LOCAL + extra, "relay-local.env")
    machine(FILE)

    def proxies(work):
        return [
            handler.proxies
            for handler in work.opener.handlers
            if isinstance(handler, urllib.request.ProxyHandler)
        ]

    local = claims("local", tmp_path).work
    assert not any(proxies(local))
    assert not any(
        isinstance(h, urllib.request.HTTPRedirectHandler)
        and type(h) is urllib.request.HTTPRedirectHandler
        for h in local.opener.handlers
    )
    # The hosted relay keeps the process's proxy: only local promises this.
    assert any(proxies(claims("on", tmp_path).work))


def test_a_bad_value_from_the_environment_is_named_but_never_shown(machine, tmp_path):
    machine(FILE)
    with pytest.raises(ValueError) as error:
        claims("on", tmp_path, RELAY_WORK_BEAT_SECONDS="soon-enough")
    message = str(error.value)
    assert message.startswith("RELAY_WORK_BEAT_SECONDS")
    assert "soon-enough" not in message and "line" not in message
