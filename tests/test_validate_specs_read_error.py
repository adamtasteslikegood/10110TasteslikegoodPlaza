"""An unreadable registry or schema is a reported problem (PLZG-153).

tests/spec_enforcement_matrix.sh covers what a fixture file can hold: bad JSON,
bytes that are not UTF-8, a top level that is not an object. It cannot cover a
file that exists and will not open. ``main()`` turns anything that is not a
regular file into its ``fatal: ... is missing`` line before the read, and a
permission bit does not stop root. So the read itself is failed here, after the
real file check has passed.

The matrix also cannot force ``RecursionError`` out of ``json.loads``: the depth
that overflows the decoder differs between Python builds. The decode is failed
here the same way.

Stdlib only. Run: python3 -m unittest tests/test_validate_specs_read_error.py
"""

import contextlib
import errno
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import validate_specs  # noqa: E402


def run_main_with_unreadable(target: Path) -> tuple[int, str]:
    real_read_text = Path.read_text

    def read_text(self, *args, **kwargs):
        if self == target:
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(self))
        return real_read_text(self, *args, **kwargs)

    out = io.StringIO()
    with mock.patch.object(Path, "read_text", read_text):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = validate_specs.main()
    return code, out.getvalue()


def run_main_with_decoder_overflow(target: Path) -> tuple[int, str]:
    real_loads = validate_specs.json.loads
    text = target.read_text(encoding="utf-8")

    def loads(value, *args, **kwargs):
        if value == text:
            raise RecursionError("maximum recursion depth exceeded")
        return real_loads(value, *args, **kwargs)

    out = io.StringIO()
    with mock.patch.object(validate_specs.json, "loads", loads):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = validate_specs.main()
    return code, out.getvalue()


class UnreadableMetaFile(unittest.TestCase):
    def test_a_read_error_is_reported_under_the_banner(self):
        for target in (validate_specs.REGISTRY_PATH, validate_specs.SCHEMA_PATH):
            with self.subTest(target=target.name):
                self.assertTrue(target.is_file())
                code, out = run_main_with_unreadable(target)
                where = target.relative_to(validate_specs.REPO_ROOT)
                self.assertEqual(code, 1)
                self.assertIn("Spec validation FAILED -- 1 problem(s):", out)
                self.assertIn(
                    f"{where}: cannot be read as UTF-8 text -- "
                    f"[Errno {errno.EACCES}] {os.strerror(errno.EACCES)}",
                    out,
                )
                self.assertNotIn("Traceback", out)

    def test_a_decoder_overflow_is_reported_under_the_banner(self):
        for target in (validate_specs.REGISTRY_PATH, validate_specs.SCHEMA_PATH):
            with self.subTest(target=target.name):
                code, out = run_main_with_decoder_overflow(target)
                where = target.relative_to(validate_specs.REPO_ROOT)
                self.assertEqual(code, 1)
                self.assertIn("Spec validation FAILED -- 1 problem(s):", out)
                self.assertIn(
                    f"{where}: exceeds a JSON decoder limit -- "
                    "maximum recursion depth exceeded",
                    out,
                )
                self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
