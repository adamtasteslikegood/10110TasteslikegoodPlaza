"""The Git gate skips, or fails in strict mode, with the version it found."""

import pytest

from bridge.tests import git_gate


def fake_git(directory, *, lazy_fetch):
    directory.mkdir()
    script = directory / "git"
    accept = "exit 0" if lazy_fetch else "echo 'unknown option' >&2; exit 129"
    script.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = --no-lazy-fetch ]; then {accept}; fi\n'
        "echo 'git version 2.43.0'\n"
    )
    script.chmod(0o755)
    return directory


@pytest.fixture
def path(monkeypatch):
    def use(directory):
        monkeypatch.setenv("PATH", str(directory))

    monkeypatch.delenv("PLAZA_REQUIRE_GIT", raising=False)
    return use


def test_old_git_skips_with_the_version_found(tmp_path, path):
    path(fake_git(tmp_path / "old", lazy_fetch=False))
    with pytest.raises(pytest.skip.Exception) as skipped:
        git_gate.require_git()
    assert str(skipped.value) == (
        "Git 2.44 or later required for --no-lazy-fetch (found 2.43.0)"
    )


def test_old_git_fails_in_strict_mode(tmp_path, path, monkeypatch):
    path(fake_git(tmp_path / "strict", lazy_fetch=False))
    monkeypatch.setenv("PLAZA_REQUIRE_GIT", "1")
    with pytest.raises(pytest.fail.Exception) as failed:
        git_gate.require_git()
    assert "(found 2.43.0)" in str(failed.value)


def test_missing_git_skips_as_unavailable(tmp_path, path):
    empty = tmp_path / "empty"
    empty.mkdir()
    path(empty)
    with pytest.raises(pytest.skip.Exception) as skipped:
        git_gate.require_git()
    assert str(skipped.value) == "Git unavailable"


def test_git_with_the_option_passes(tmp_path, path):
    path(fake_git(tmp_path / "new", lazy_fetch=True))
    git_gate.require_git()
