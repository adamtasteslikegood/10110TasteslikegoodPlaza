"""The RELAY setting: which relay, if any, and where its credential comes from."""

from dataclasses import replace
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
    machine(f"{LOCAL}SSL_CERT_FILE={tmp_path}/missing.pem\n", "relay-local.env")
    with pytest.raises(ValueError, match="SSL_CERT_FILE"):
        claims("local", tmp_path)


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
    assert "Relay claims: on (https://relay.test/v1/owner/name/work)" in err
    redactions = recorder.call_args.kwargs["redactions"]
    assert {SECRET, "0123456789abcdef.access"} <= set(redactions)
