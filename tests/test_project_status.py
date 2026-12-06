"""Regression tests for scripts/project_status.py's pure parts.

The command itself reads live remotes, so what is pinned here is what it does
with what it read: how a PR's checks are summarised, which roadmap rows it
picks out, and that the Plaza's .env outranks the caller's environment.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import project_status  # noqa: E402


class CheckSummary(unittest.TestCase):
    def test_names_each_failed_check_once(self):
        rollup = [
            {"name": "Validate Specs", "conclusion": "FAILURE"},
            {"name": "Validate Specs", "conclusion": "FAILURE"},
            {"name": "Lint", "conclusion": "SUCCESS"},
        ]
        self.assertEqual(
            project_status.check_summary(rollup), "FAILING: Validate Specs"
        )

    def test_a_failure_outranks_a_running_check(self):
        rollup = [
            {"name": "A", "conclusion": "TIMED_OUT"},
            {"name": "B", "conclusion": "", "status": "IN_PROGRESS"},
        ]
        self.assertTrue(project_status.check_summary(rollup).startswith("FAILING: A"))

    def test_running_is_not_reported_as_green(self):
        rollup = [
            {"name": "A", "conclusion": "SUCCESS"},
            {"name": "B", "conclusion": None},
        ]
        self.assertEqual(
            project_status.check_summary(rollup), "1 check(s) still running"
        )

    def test_status_context_uses_state(self):
        rollup = [{"context": "ci/external", "state": "ERROR"}]
        self.assertEqual(project_status.check_summary(rollup), "FAILING: ci/external")

    def test_green_and_empty(self):
        self.assertEqual(
            project_status.check_summary([{"name": "A", "conclusion": "SKIPPED"}]),
            "checks green",
        )
        self.assertEqual(project_status.check_summary([]), "no checks")


class MilestoneRows(unittest.TestCase):
    def test_matches_only_m13_to_m15(self):
        rows = [
            "| **M12** | old | Complete |",
            "| **M13** | state | In Progress; not accepted |",
            "| **M15** | hosted | Planned after M14 |",
            "| Milestone | Scope | Status |",
        ]
        hits = [m.group(1) for m in map(project_status.MILESTONE_ROW.match, rows) if m]
        self.assertEqual(hits, ["M13", "M15"])


class EnvPrecedence(unittest.TestCase):
    def test_plaza_env_file_outranks_the_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").write_text(
                "# comment\nATLASSIAN_JIRA_PROJECT_KEY=FROMFILE\nQUOTED='x y'\n"
            )
            ambient = {"ATLASSIAN_JIRA_PROJECT_KEY": "AMBIENT", "ONLY_ENV": "1"}
            with mock.patch.dict(os.environ, ambient, clear=True):
                env = project_status.read_env(Path(tmp))
        self.assertEqual(env["ATLASSIAN_JIRA_PROJECT_KEY"], "FROMFILE")
        self.assertEqual(env["QUOTED"], "x y")
        self.assertEqual(env["ONLY_ENV"], "1")

    def test_no_env_file_and_no_credential_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {}, clear=True):
                lines, problems = project_status.report_jira(Path(tmp))
        self.assertEqual(problems, [])
        self.assertIn("not configured", lines[0])


if __name__ == "__main__":
    unittest.main()
