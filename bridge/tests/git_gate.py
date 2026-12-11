"""Whether this machine's Git can run the bridge's workspace Git calls."""

from functools import cache
import os
import shutil
import subprocess

import pytest


@cache
def _gap(git: str | None) -> str | None:
    if git is None:
        return "Git unavailable"
    probe = subprocess.run(
        [git, "--no-lazy-fetch", "version"], capture_output=True, text=True
    )
    if probe.returncode == 0:
        return None
    found = subprocess.run([git, "version"], capture_output=True, text=True)
    version = found.stdout.strip().removeprefix("git version ") or "unknown"
    return f"Git 2.44 or later required for --no-lazy-fetch (found {version})"


def require_git() -> None:
    """Skip unless Git accepts --no-lazy-fetch, which every bridge Git call passes.

    The bridge fails closed on older Git (QUICKSTART's M12 requirements), so a
    test that builds a repository for the bridge cannot run there. Strict mode,
    ``PLAZA_REQUIRE_GIT``, fails instead of skipping.
    """
    gap = _gap(shutil.which("git"))
    if gap is None:
        return
    if os.environ.get("PLAZA_REQUIRE_GIT"):
        pytest.fail(f"Git is required for the bridge tests: {gap}")
    pytest.skip(gap)
