"""Whether this checkout can run the project's Godot scenes from a test."""

import os
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMPORTED = ROOT / ".godot" / "global_script_class_cache.cfg"


def godot_for(gate: str, *, skip: bool = True) -> str | None:
    """Require the editor import cache so scene scripts with class_name resolve.

    Return the binary when ready; otherwise skip, or return None if the
    Godot assertions are only part of a larger test. Strict mode always fails.
    """
    godot = shutil.which(os.environ.get("GODOT_BIN", "godot"))
    if godot is None:
        gap = "Godot unavailable"
    elif not IMPORTED.is_file():
        gap = "project not imported; run `godot --headless --import` first"
    else:
        return godot
    if os.environ.get("PLAZA_REQUIRE_GODOT"):
        pytest.fail(f"Godot is required for {gate}: {gap}")
    if skip:
        pytest.skip(f"{gap}; the Godot CI job requires {gate}")
    return None
