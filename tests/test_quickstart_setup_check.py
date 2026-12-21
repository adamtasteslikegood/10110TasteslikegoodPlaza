"""QUICKSTART's "Setup: failed" check is run here so the documented command stays true."""

from pathlib import Path
import re
import subprocess
import sys

from bridge.tests.git_gate import require_git
from bridge.tests.test_workspace import repository

ROOT = Path(__file__).resolve().parents[1]


def run_check(project: Path, env=None) -> str:
    text = (ROOT / "QUICKSTART.md").read_text(encoding="utf-8")
    block = re.search(
        r"<!-- setup-check:start -->\n```bash\n"
        r"python3 - /absolute/path/to/project <<'EOF'\n(.*?)\nEOF\n```\n"
        r"<!-- setup-check:end -->",
        text,
        re.S,
    )
    assert block, "QUICKSTART must keep the marked Setup: failed check"
    result = subprocess.run(
        [sys.executable, "-", str(project)],
        input=block[1],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_committed_repository_is_onboarded_by_the_check(tmp_path):
    root = repository(tmp_path, "chatcomp_messages_utility")
    output = run_check(root)
    assert "inspection ok:" in output and "memory ok: revision 1" in output
    notes = root / ".git/plaza/session-memory"
    assert sorted(p.name for p in notes.glob("*.md")) == [
        "HANDOFF.md",
        "PROGRESS.md",
        "TODO.md",
    ]


def test_check_names_the_cause_the_bridge_keeps_private(tmp_path):
    require_git()
    root = repository(tmp_path, "outer")
    nested = root / "chatcomp_messages_utility"
    nested.mkdir()
    output = run_check(nested)
    assert "FAILED: workspace_invalid" in output
    assert "Configured project must be a Git top-level directory" in output


def test_check_shows_git_rejecting_no_lazy_fetch(tmp_path):
    root = tmp_path / "chatcomp_messages_utility"
    (root / ".git").mkdir(parents=True)
    old = tmp_path / "bin"
    old.mkdir()
    fake = old / "git"
    fake.write_text("#!/bin/sh\necho 'unknown option: --no-lazy-fetch' >&2\nexit 129\n")
    fake.chmod(0o755)
    output = run_check(root, env={"PATH": str(old), "HOME": str(tmp_path)})
    assert "FAILED: workspace_invalid" in output
    assert "unknown option: --no-lazy-fetch" in output
    assert not (root / ".git/plaza").exists()
