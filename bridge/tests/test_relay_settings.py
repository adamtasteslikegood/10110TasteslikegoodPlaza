"""RELAY picks the relay settings file; the bridge says which relay it uses, or why none."""

from dataclasses import replace
import json
from unittest.mock import MagicMock

import pytest

from bridge import relay_claims
from bridge.config import ConfigError, default_config, load_config
from bridge.relay_claims import load_relay_claims, read_relay_file

SECRET = "relay-client-secret-" + "s" * 24
RELAY_FILE = f"""# written by the relay's dev server
unset PR_GATE_RELAY_TOKEN
export PR_GATE_RELAY_URL=https://relay.example
export PR_GATE_RELAY_CLIENT_ID=0123456789abcdef.access
export PR_GATE_RELAY_CLIENT_SECRET='{SECRET}'
RELAY_WORK_REPO="owner/name"
export RELAY_RUNTIME=bridge
"""
SHELL_VARIABLES = (
    "RELAY_WORK_REPO",
    "PR_GATE_RELAY_URL",
    "PR_GATE_RELAY_CLIENT_ID",
    "PR_GATE_RELAY_CLIENT_SECRET",
    "PR_GATE_RELAY_TOKEN",
    "RELAY_RUNTIME",
    "PLAZA_RELAY",
)


@pytest.fixture
def plaza(tmp_path, monkeypatch):
    """The relay settings folder, and a secret file the claims may create."""
    folder = tmp_path / "plaza"
    folder.mkdir()
    monkeypatch.setattr(relay_claims, "CONFIG_DIR", folder)
    return folder


def environ(tmp_path, **values):
    return dict(RELAY_WORK_SECRET_FILE=str(tmp_path / "secret"), **values)


def local_file(url):
    return RELAY_FILE.replace("https://relay.example", url)


# --- the setting ------------------------------------------------------------


def test_relay_is_on_by_default():
    assert default_config().relay == "on"
    assert default_config().effective_settings()["RELAY"] == "on"


@pytest.mark.parametrize("mode", ["on", "local", "off"])
def test_relay_is_read_from_config_json_and_plaza_relay(tmp_path, mode):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"RELAY": mode}))
    assert load_config(path, environ={}).relay == mode
    assert load_config(path, environ={"PLAZA_RELAY": "off"}).relay == "off"


@pytest.mark.parametrize("value", ["", "ON", "remote", "true"])
def test_relay_refuses_anything_but_on_local_or_off(tmp_path, value):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"RELAY": value}))
    with pytest.raises(ConfigError, match="RELAY"):
        load_config(path, environ={})
    with pytest.raises(ConfigError):
        load_config(tmp_path / "config.json", environ={"PLAZA_RELAY": value or " "})


# --- which relay -------------------------------------------------------------


def test_on_reads_relay_env_with_no_relay_variables_in_the_shell(tmp_path, plaza):
    (plaza / "relay.env").write_text(RELAY_FILE)
    claims, note = load_relay_claims("on", environ(tmp_path))
    assert claims.work.endpoint == "https://relay.example/v1/owner/name/work"
    assert claims.work.headers["CF-Access-Client-Secret"] == SECRET
    assert claims.work.runtime == "bridge"
    assert note == (
        "Relay claims on: https://relay.example for owner/name, "
        f"from {plaza / 'relay.env'}"
    )
    assert SECRET not in note
    assert SECRET in claims.redactions
    assert "0123456789abcdef.access" in claims.redactions


def test_the_file_wins_over_the_shell_as_sourcing_it_would(tmp_path, plaza):
    (plaza / "relay.env").write_text(RELAY_FILE)
    shell = environ(
        tmp_path,
        PR_GATE_RELAY_URL="https://other.example",
        PR_GATE_RELAY_TOKEN="person-token",
    )
    claims, _ = load_relay_claims("on", shell)
    assert claims.work.endpoint.startswith("https://relay.example/")
    # The file unsets the person's token, so the service token is the one sent.
    assert "cf-access-token" not in claims.work.headers
    assert shell["PR_GATE_RELAY_TOKEN"] == "person-token"


def test_with_no_file_and_no_shell_variables_claims_are_off(tmp_path, plaza):
    claims, note = load_relay_claims("on", environ(tmp_path))
    assert claims is None
    assert note == (
        f"Relay claims off: no {plaza / 'relay.env'} and no RELAY_WORK_REPO "
        "in the environment"
    )
    assert not (tmp_path / "secret").exists()


def test_with_no_file_the_shell_variables_still_work(tmp_path, plaza):
    shell = environ(
        tmp_path,
        RELAY_WORK_REPO="owner/name",
        PR_GATE_RELAY_URL="https://relay.example",
        PR_GATE_RELAY_TOKEN="person-token",
    )
    claims, note = load_relay_claims("on", shell)
    assert claims.work.headers["cf-access-token"] == "person-token"
    assert note.endswith("from the environment")
    assert "person-token" in claims.redactions


def test_off_makes_no_claims_whatever_is_set(tmp_path, plaza):
    (plaza / "relay.env").write_text(RELAY_FILE)
    shell = environ(tmp_path, RELAY_WORK_REPO="owner/name")
    assert load_relay_claims("off", shell) == (None, "Relay claims off: RELAY is off")


def test_a_file_that_names_no_repo_stops_the_bridge(tmp_path, plaza):
    (plaza / "relay.env").write_text(
        RELAY_FILE.replace('RELAY_WORK_REPO="owner/name"', "")
    )
    with pytest.raises(ValueError, match="must set RELAY_WORK_REPO"):
        load_relay_claims("on", environ(tmp_path))


def test_a_line_that_is_not_name_value_is_named_by_number_only(tmp_path, plaza):
    (plaza / "relay.env").write_text(RELAY_FILE + f"oops {SECRET}\n")
    with pytest.raises(ValueError) as error:
        load_relay_claims("on", environ(tmp_path))
    assert "line 8" in str(error.value)
    assert SECRET not in str(error.value)


def test_a_folder_in_place_of_the_file_stops_the_bridge(tmp_path, plaza):
    (plaza / "relay.env").mkdir()
    with pytest.raises(ValueError, match="regular file"):
        load_relay_claims("on", environ(tmp_path))


def test_read_relay_file_applies_unset_and_reports_what_it_set(tmp_path):
    path = tmp_path / "relay.env"
    path.write_text("A=1\nexport B='2'\nunset A C\n")
    result, assigned = read_relay_file(path, {"C": "3", "D": "4"})
    assert result == {"B": "2", "D": "4"}
    assert assigned == {"B"}


def test_on_still_refuses_a_plain_http_relay(tmp_path, plaza):
    (plaza / "relay.env").write_text(local_file("http://127.0.0.1:8787"))
    with pytest.raises(ValueError, match="https"):
        load_relay_claims("on", environ(tmp_path))


# --- a local relay -----------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8787",
        "https://127.0.0.1:8443",
        "https://localhost:8443",
        "http://[::1]:8787",
    ],
)
def test_local_reads_relay_local_env_and_accepts_this_machine(tmp_path, plaza, url):
    (plaza / "relay.env").write_text(RELAY_FILE)
    (plaza / "relay-local.env").write_text(local_file(url))
    claims, note = load_relay_claims("local", environ(tmp_path))
    assert claims.work.endpoint == f"{url}/v1/owner/name/work"
    assert note == (
        f"Local relay claims on: {url} for owner/name, "
        f"from {plaza / 'relay-local.env'}"
    )


@pytest.mark.parametrize(
    "url",
    ["https://relay.example", "http://10.0.0.2:8787", "https://127.0.0.1.example"],
)
def test_local_refuses_a_relay_on_another_machine(tmp_path, plaza, url):
    (plaza / "relay-local.env").write_text(local_file(url))
    with pytest.raises(ValueError, match="this machine"):
        load_relay_claims("local", environ(tmp_path))


def test_local_with_no_file_names_the_local_file(tmp_path, plaza):
    (plaza / "relay.env").write_text(RELAY_FILE)
    claims, note = load_relay_claims("local", environ(tmp_path))
    assert claims is None
    assert str(plaza / "relay-local.env") in note


def test_a_file_that_sets_ssl_cert_file_is_trusted_for_the_relay(
    tmp_path, plaza, monkeypatch
):
    made = []
    real = relay_claims.ssl.create_default_context

    def recording(*args, cafile=None, **kwargs):
        made.append(cafile)
        return real(*args, **kwargs)

    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.setattr(relay_claims.ssl, "create_default_context", recording)
    file = local_file("https://127.0.0.1:8443") + "export SSL_CERT_FILE=/dev/ca.pem\n"
    (plaza / "relay-local.env").write_text(file)
    claims, _ = load_relay_claims("local", environ(tmp_path))
    assert made[-1] == "/dev/ca.pem"
    assert claims.work.context is not None


# --- the bridge at startup ---------------------------------------------------


class Built(Exception):
    pass


async def _serve(monkeypatch, settings):
    from bridge import server as server_module

    monkeypatch.setattr(server_module, "load_config", MagicMock(return_value=settings))
    composed = MagicMock(side_effect=Built)
    monkeypatch.setattr(server_module, "BridgeServer", composed)
    recorder = MagicMock()
    monkeypatch.setattr(server_module, "BridgeRecorder", recorder)
    with pytest.raises(Built):
        await server_module.serve()
    return composed.call_args.kwargs, recorder.call_args.kwargs["redactions"]


@pytest.mark.asyncio
async def test_the_bridge_starts_with_claims_on_from_relay_env_alone(
    tmp_path, plaza, monkeypatch, capsys
):
    for name in SHELL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RELAY_WORK_SECRET_FILE", str(tmp_path / "secret"))
    (plaza / "relay.env").write_text(RELAY_FILE)
    kwargs, redactions = await _serve(monkeypatch, default_config())
    assert kwargs["claims"].work.endpoint.startswith("https://relay.example/")
    assert SECRET in redactions
    err = capsys.readouterr().err
    assert "Relay claims on: https://relay.example for owner/name" in err
    assert SECRET not in err


@pytest.mark.asyncio
async def test_the_bridge_says_why_claims_are_off(tmp_path, plaza, monkeypatch, capsys):
    for name in SHELL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    (plaza / "relay.env").write_text(RELAY_FILE)
    kwargs, _ = await _serve(monkeypatch, replace(default_config(), relay="off"))
    assert "claims" not in kwargs
    assert "Relay claims off: RELAY is off" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_a_half_made_relay_file_stops_the_bridge(
    tmp_path, plaza, monkeypatch, capsys
):
    from bridge import server as server_module

    for name in SHELL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    (plaza / "relay.env").write_text("export RELAY_WORK_REPO=owner/name\n")
    monkeypatch.setattr(
        server_module, "load_config", MagicMock(return_value=default_config())
    )
    with pytest.raises(SystemExit) as error:
        await server_module.serve()
    assert error.value.code == 2
    assert "Bridge configuration error" in capsys.readouterr().err
