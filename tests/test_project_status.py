"""Regression tests for scripts/project_status.py's pure parts.

The command itself reads live remotes, so what is pinned here is what it does
with what it read: how a PR's checks are summarised, which roadmap rows it
picks out, and that the Plaza's .env outranks the caller's environment.
"""

import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import project_status  # noqa: E402


def basic(user: str, secret: str) -> str:
    """A Basic credential built from dummy parts.

    Built here rather than written out: a literal base64 string in this file
    is indistinguishable from a leaked token to a secret scanner, and one was
    flagged on PR #442.
    """
    return base64.b64encode(f"{user}:{secret}".encode()).decode()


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

    def test_any_finished_non_pass_is_a_failure(self):
        for conclusion in ("STARTUP_FAILURE", "STALE", "SOMETHING_NEW"):
            rollup = [
                {"name": "A", "status": "COMPLETED", "conclusion": conclusion},
                {"name": "B", "conclusion": "SUCCESS"},
            ]
            self.assertEqual(
                project_status.check_summary(rollup), "FAILING: A", conclusion
            )

    def test_a_count_at_its_limit_is_a_floor(self):
        self.assertEqual(project_status.capped(99, 100), "99")
        self.assertEqual(project_status.capped(100, 100), "100+")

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


class JiraSettings(unittest.TestCase):
    def settings(self, file_text, ambient):
        with tempfile.TemporaryDirectory() as tmp:
            if file_text is not None:
                Path(tmp, ".env").write_text(file_text)
            with mock.patch.dict(os.environ, ambient, clear=True):
                return project_status.jira_settings(Path(tmp))

    def test_plaza_env_file_outranks_the_environment(self):
        site, key, _ = self.settings(
            "# comment\nexport ATLASSIAN_JIRA_PROJECT_KEY='FROMFILE'\n",
            {"ATLASSIAN_JIRA_PROJECT_KEY": "AMBIENT", "ATLASSIAN_URL": "h.example"},
        )
        self.assertEqual(key, "FROMFILE")
        self.assertEqual(site, "h.example")

    def test_file_pair_outranks_an_exported_base64_token(self):
        _, _, token = self.settings(
            "ATLASSIAN_EMAIL=a@b.c\nATLASSIAN_API_TOKEN=fresh\n",
            {"ATLASSIAN_API_TOKEN_BASE64": basic("old", "old")},
        )
        self.assertEqual(token, basic("a@b.c", "fresh"))

    def test_environment_credential_is_used_when_the_file_has_none(self):
        _, _, token = self.settings(
            "ATLASSIAN_URL=h\n", {"ATLASSIAN_API_TOKEN_BASE64": "x"}
        )
        self.assertEqual(token, "x")

    def test_no_env_file_and_no_credential_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {}, clear=True):
                lines, problems = project_status.report_jira(Path(tmp))
        self.assertEqual(problems, [])
        self.assertIn("not configured", lines[0])


class IntegrationBranch(unittest.TestCase):
    def test_asks_the_remote_when_origin_head_is_unset(self):
        def fake(args, cwd):
            if args[1] == "symbolic-ref":
                raise project_status.Unreachable("unset")
            return "ref: refs/heads/dev\tHEAD\nabc123\tHEAD"

        with mock.patch.object(project_status, "run", fake):
            self.assertEqual(project_status.integration_branch(Path(".")), "origin/dev")

    def test_never_guesses(self):
        def fake(args, cwd):
            if args[1] == "symbolic-ref":
                raise project_status.Unreachable("unset")
            return "abc123\tHEAD"

        with mock.patch.object(project_status, "run", fake):
            with self.assertRaises(project_status.Unreachable):
                project_status.integration_branch(Path("."))

    def test_unreadable_roadmap_is_a_gap_not_a_fallback(self):
        def fake(args, cwd):
            raise project_status.Unreachable("no such ref")

        with mock.patch.object(project_status, "run", fake):
            lines, problems = project_status.report_milestones(Path("."))
        self.assertEqual(len(problems), 1)
        self.assertNotIn("M13", " ".join(lines))


if __name__ == "__main__":
    unittest.main()
