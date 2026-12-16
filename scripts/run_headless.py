"""Run existing Godot acceptance scenes with bounded time and positive markers."""

from contextlib import nullcontext
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MARKERS = {
    "domain_history_ui": r"domain_history_ui_test: OK — [1-9][0-9]* checks passed\.",
    "character_domain": r"character_domain_test: OK — [1-9][0-9]* checks passed\.",
    "domain_panel": r"domain_panel_test: OK — [1-9][0-9]* checks passed\.",
    "domain_store": r"domain_store_test: OK — [1-9][0-9]* checks passed\.",
    "domain_transport": r"domain_transport_test: OK — [1-9][0-9]* checks passed\.",
    "smoke": r"smoke_test: OK — [1-9][0-9]* agents, all checks passed\.",
    "conversation_store": r"conversation_store_test: OK — [1-9][0-9]* checks passed\.",
    "transport_client": r"transport_client_test: OK — [1-9][0-9]* checks passed\.",
    "dialogue_panel": r"dialogue_panel_test: OK — [1-9][0-9]* checks passed\.",
    "startup": r"startup_test: OK — [1-9][0-9]* checks passed\.",
}
# Gates that run a scene in a copy of the project with no .godot/ import cache,
# the state of a fresh checkout launched before any import (OFFICE-310).
COLD = {"cold_startup": "startup"}
NOT_PROJECT = {".git", ".godot", "node_modules", "__pycache__", ".venv"}


def _not_project(directory, names):
    return [
        name
        for name in names
        if name in NOT_PROJECT or (Path(directory, name, ".gdignore")).exists()
    ]


def main():
    for name in sys.argv[1:]:
        scene = COLD.get(name, name)
        if scene not in MARKERS:
            raise SystemExit(f"Unknown headless gate: {name}")
        cold = tempfile.TemporaryDirectory() if name in COLD else nullcontext()
        with cold as scratch:
            project = ROOT
            if scratch:
                project = Path(scratch) / "project"
                shutil.copytree(ROOT, project, symlinks=True, ignore=_not_project)
            result = subprocess.run(
                [
                    os.environ.get("GODOT_BIN", "godot"),
                    "--headless",
                    "--path",
                    str(project),
                    f"tests/{scene}_test.tscn",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=30,
                check=False,
            )
        print(result.stdout, end="", flush=True)
        if (
            result.returncode
            or not any(
                re.fullmatch(MARKERS[scene], line)
                for line in result.stdout.splitlines()
            )
            or "SCRIPT ERROR" in result.stdout
            or "ERROR:" in result.stdout
        ):
            raise SystemExit(result.returncode or 1)
    if len(sys.argv) == 1:
        raise SystemExit("Select at least one headless gate")


if __name__ == "__main__":
    main()
