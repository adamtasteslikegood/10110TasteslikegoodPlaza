"""Regression tests for scripts/project_status.py's pure parts.

The command itself reads live remotes, so what is pinned here is what it does
with what it read: how a PR's checks are summarised, which roadmap rows it
picks out, and that the Plaza's .env outranks the caller's environment.
"""

import base64
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "pm")]

import project_status  # noqa: E402
import _atlassian_guard  # noqa: E402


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


class Repositories(unittest.TestCase):
    def fake(self, args, cwd):
        if args[1] == "rev-parse":
            return "/w/plaza-wt"
        return (
            "worktree /w/plaza\nHEAD abc\nbranch refs/heads/dev\n\nworktree /w/plaza-wt"
        )

    def test_a_worktree_answers_for_itself_with_siblings_beside_the_main_checkout(
        self,
    ):
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(project_status, "run", self.fake):
                repos = project_status.repositories(Path("/w/plaza-wt/scripts"))
        self.assertEqual(
            repos, [Path("/w/plaza-wt"), Path("/w/pr-gate"), Path("/w/td2do")]
        )

    def test_env_file_is_read_from_the_main_checkout(self):
        with mock.patch.object(project_status, "run", self.fake):
            self.assertEqual(
                project_status.env_home(Path("/w/plaza-wt")), Path("/w/plaza")
            )

    def test_env_home_of_a_path_that_is_no_checkout_is_itself(self):
        def fake(args, cwd):
            raise project_status.Unreachable("not a repository")

        with mock.patch.object(project_status, "run", fake):
            self.assertEqual(project_status.env_home(Path("/w/x")), Path("/w/x"))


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

    def test_pair_outranks_a_base64_copy_in_the_same_source(self):
        _, _, token = self.settings(
            None,
            {
                "ATLASSIAN_EMAIL": "a@b.c",
                "ATLASSIAN_API_TOKEN": "fresh",
                "ATLASSIAN_API_TOKEN_BASE64": basic("old", "old"),
            },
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


class JiraRead(unittest.TestCase):
    # The one site and key the allowlist admits, read from it: none is held here.
    SITE = _atlassian_guard.ALLOWED_ATLASSIAN_SITE
    KEY = _atlassian_guard.ALLOWED_JIRA_PROJECT_KEYS[0]

    def report(self, urlopen, site=SITE, key=KEY):
        ambient = {"ATLASSIAN_API_TOKEN_BASE64": basic("u", "s")}
        env = f"ATLASSIAN_URL={site}\nATLASSIAN_JIRA_PROJECT_KEY={key}\n"
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").write_text(env)
            with mock.patch.dict(os.environ, ambient, clear=True):
                with mock.patch.object(
                    project_status.urllib.request, "urlopen", urlopen
                ):
                    return project_status.report_jira(Path(tmp))

    def test_an_env_file_that_cannot_be_read_is_a_gap_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").mkdir()
            lines, problems = project_status.report_jira(Path(tmp))
        self.assertEqual(lines, ["Jira: unreadable"])
        self.assertEqual(len(problems), 1)
        self.assertIn(".env not read", problems[0])

    def test_a_refused_credential_is_a_gap_not_an_empty_board(self):
        asked = []

        def urlopen(request, timeout):
            asked.append(request.full_url)
            if request.full_url.endswith("/myself"):
                raise urllib.error.HTTPError(
                    request.full_url, 401, "Unauthorized", {}, None
                )
            return io.BytesIO(json.dumps({"count": 0}).encode())

        lines, problems = self.report(urlopen)
        self.assertEqual(asked, [f"https://{self.SITE}/rest/api/3/myself"])
        self.assertEqual(lines, [f"Jira {self.KEY}: unreadable"])
        self.assertEqual(len(problems), 1)
        self.assertIn("401", problems[0])

    def test_counts_are_read_once_the_credential_is_accepted(self):
        answers = iter([{"accountId": "x"}, {"count": 7}, {"count": 2}])

        def urlopen(request, timeout):
            return io.BytesIO(json.dumps(next(answers)).encode())

        lines, problems = self.report(urlopen)
        self.assertEqual(problems, [])
        self.assertEqual(lines, [f"Jira {self.KEY}: about 7 open, 2 in progress"])

    def refuse(self, request, timeout):
        self.fail(f"a request was made to {request.full_url}")

    def test_a_site_off_the_allowlist_is_never_sent_the_credential(self):
        for site in ("h.example", f"https://{self.SITE}.h.example/"):
            lines, problems = self.report(self.refuse, site=site)
            self.assertEqual(lines, ["Jira: not read"], site)
            self.assertEqual(len(problems), 1)
            self.assertIn("allowlist", problems[0])

    def test_a_site_that_does_not_parse_is_a_gap_not_a_traceback(self):
        lines, problems = self.report(self.refuse, site=f"[{self.SITE}")
        self.assertEqual(lines, ["Jira: not read"])
        self.assertEqual(len(problems), 1)

    def test_a_project_off_the_read_allowlist_is_not_queried(self):
        lines, problems = self.report(self.refuse, key="NOTOURS")
        self.assertEqual(lines, ["Jira: not read"])
        self.assertIn("NOTOURS", problems[0])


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

    def test_the_remote_outranks_a_stale_origin_head(self):
        def fake(args, cwd):
            if args[1] == "symbolic-ref":
                return "origin/main"
            return "ref: refs/heads/dev\tHEAD\nabc123\tHEAD"

        with mock.patch.object(project_status, "run", fake):
            self.assertEqual(project_status.integration_branch(Path(".")), "origin/dev")

    def test_origin_head_is_a_listed_gap_when_the_remote_does_not_answer(self):
        def fake(args, cwd):
            if args[1] == "ls-remote":
                raise project_status.Unreachable("offline")
            return "origin/dev"

        with mock.patch.object(project_status, "run", fake):
            with self.assertRaises(project_status.Unreachable):
                project_status.integration_branch(Path("plaza"))
            base, problems = project_status.base_ref(Path("plaza"))
        self.assertEqual(base, "origin/dev")
        self.assertEqual(len(problems), 1)
        self.assertIn("could not be confirmed (offline)", problems[0])

    def test_the_remote_failure_is_kept_when_origin_head_is_unset_too(self):
        def fake(args, cwd):
            if args[1] == "ls-remote":
                raise project_status.Unreachable("offline")
            raise project_status.Unreachable("not a symbolic ref")

        with mock.patch.object(project_status, "run", fake):
            with self.assertRaises(project_status.Unreachable) as raised:
                project_status.base_ref(Path("plaza"))
        self.assertIn("offline", str(raised.exception))

    def test_a_confirmed_base_is_not_a_gap(self):
        def fake(args, cwd):
            return "ref: refs/heads/dev\tHEAD\nabc123\tHEAD"

        with mock.patch.object(project_status, "run", fake):
            self.assertEqual(project_status.base_ref(Path("plaza")), ("origin/dev", []))

    def test_the_default_branch_is_fetched_by_name_on_every_run(self):
        calls = []

        def fake(args, cwd):
            calls.append(args)
            return "ref: refs/heads/dev\tHEAD\nabc123\tHEAD"

        with mock.patch.object(project_status, "run", fake):
            self.assertEqual(project_status.integration_branch(Path(".")), "origin/dev")
        self.assertEqual(
            calls[-1],
            [
                "git",
                "fetch",
                "--quiet",
                "origin",
                "+refs/heads/dev:refs/remotes/origin/dev",
            ],
        )

    def test_unreadable_roadmap_is_a_gap_not_a_fallback(self):
        def fake(args, cwd):
            raise project_status.Unreachable("no such ref")

        with mock.patch.object(project_status, "run", fake):
            lines, problems = project_status.report_milestones(Path("."))
        self.assertEqual(len(problems), 1)
        self.assertNotIn("M13", " ".join(lines))


if __name__ == "__main__":
    unittest.main()
