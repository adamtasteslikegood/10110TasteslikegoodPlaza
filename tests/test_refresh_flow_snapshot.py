"""Regression tests for scripts/refresh_flow_snapshot.py (PLZG-322).

Jira is faked at ``jira_get``, the layer below the refresher, so pagination,
status categories and the sprint lookup are all exercised. Every refresh is
then handed to the real clause (b) of validate_delivery_coordinates.py: a
refresher whose output that gate rejects has refreshed nothing.
"""

import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "pm")]

import refresh_flow_snapshot as refresh  # noqa: E402
import validate_delivery_coordinates as gate  # noqa: E402

PROSE = {
    "$comment": "owner prose",
    "mode": "flow",
    "project": "PLZG",
    "as_of": "2026-01-01T00:00:00Z",
    "regenerate": "how to regenerate",
    "counts": {"total": 0, "done": 0, "wip": 0},
    "work_item_age": [],
    "wip_limit": 3,
    "sprint": None,
    "forecast": None,
    "forecast_blackout": {"in_force": True},
}


def issue(n: int, category: str, created: str = "2026-12-01T00:00:00.000+0000"):
    return {
        "key": f"PLZG-{n}",
        "fields": {
            "status": {"statusCategory": {"key": category}},
            "created": created,
        },
    }


class FakeJira:
    """Two search pages, one Scrum board, and a configurable active sprint."""

    def __init__(self, active=(), boards=1, sprint_response=None):
        self.active = list(active)
        self.sprint_response = sprint_response
        self.boards = boards
        self.pages = [
            [issue(2, "done"), issue(1, "indeterminate"), issue(3, "new")],
            [issue(10, "indeterminate"), issue(4, "done"), issue(1, "indeterminate")],
        ]

    def __call__(self, endpoint, params=None):
        if endpoint == "/rest/api/3/search/jql":
            index = int(params.get("nextPageToken", 0))
            page = {"issues": self.pages[index]}
            if index + 1 < len(self.pages):
                page["nextPageToken"] = str(index + 1)
            return page
        if endpoint == "/rest/agile/1.0/board":
            assert params == {"projectKeyOrId": "PLZG", "type": "scrum"}
            return {"values": [{"id": 169 + i} for i in range(self.boards)]}
        if endpoint == "/rest/agile/1.0/board/169/sprint":
            if self.sprint_response is not None:
                return self.sprint_response
            return {"values": self.active}
        raise AssertionError(f"unexpected endpoint {endpoint}")


class RefreshCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "plzg-flow-snapshot.json"
        self.path.write_text(json.dumps(PROSE), encoding="utf-8")
        site = mock.patch.object(
            refresh.jira,
            "resolve_credential",
            return_value=("tasteslikegood.atlassian.net", "x"),
        )
        site.start()
        self.addCleanup(site.stop)
        self.addCleanup(self.dir.cleanup)

    def run_refresh(self, fake, *extra):
        with mock.patch.object(refresh.jira, "jira_get", fake):
            return refresh.main(["--path", str(self.path), *extra])

    def gate_failures(self):
        with mock.patch.object(gate, "SNAPSHOT_PATH", self.path), mock.patch.object(
            gate, "REPO_ROOT", self.path.parent
        ):
            return gate.check_clause_b()


class Refresh(RefreshCase):
    def test_between_sprints_refresh_passes_clause_b(self):
        self.assertEqual(self.run_refresh(FakeJira()), 0)
        snapshot = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["counts"], {"total": 5, "done": 2, "wip": 2})
        self.assertEqual(
            [a["key"] for a in snapshot["work_item_age"]], ["PLZG-1", "PLZG-10"]
        )
        self.assertIsNone(snapshot["sprint"])
        self.assertIn("(3/3)", snapshot["source"])
        self.assertEqual(self.gate_failures(), [])

    def test_owner_prose_is_carried_over(self):
        self.run_refresh(FakeJira())
        snapshot = json.loads(self.path.read_text(encoding="utf-8"))
        for key in ("$comment", "regenerate", "wip_limit", "forecast_blackout"):
            self.assertEqual(snapshot[key], PROSE[key])
        self.assertNotEqual(snapshot["as_of"], PROSE["as_of"])

    def test_active_sprint_is_declared_and_passes_clause_b(self):
        now = datetime.now(timezone.utc)
        sprint = {
            "id": 7,
            "name": "PLZG Sprint 9",
            "startDate": (now - timedelta(days=3)).isoformat(),
            "endDate": (now + timedelta(days=11)).isoformat(),
        }
        self.assertEqual(self.run_refresh(FakeJira(active=[sprint])), 0)
        snapshot = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["sprint"]["name"], "PLZG Sprint 9")
        self.assertEqual(self.gate_failures(), [])

    def test_dry_run_writes_nothing(self):
        before = self.path.read_text(encoding="utf-8")
        with mock.patch("sys.stdout"):
            self.assertEqual(self.run_refresh(FakeJira(), "--dry-run"), 0)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_ambiguous_board_refuses_and_writes_nothing(self):
        before = self.path.read_text(encoding="utf-8")
        with mock.patch("sys.stderr"):
            self.assertEqual(self.run_refresh(FakeJira(boards=2)), 2)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_disallowed_project_is_refused_before_any_request(self):
        self.path.write_text(json.dumps({**PROSE, "project": "TO"}), encoding="utf-8")

        def no_request(*_args, **_kwargs):
            raise AssertionError("a request was made")

        with mock.patch("sys.stderr"):
            self.assertEqual(self.run_refresh(no_request), 2)


class IncompleteJira(RefreshCase):
    """A partial answer from Jira must stop the refresh, not shape it."""

    def assert_refused(self, fake):
        before = self.path.read_text(encoding="utf-8")
        with mock.patch("sys.stderr"):
            self.assertEqual(self.run_refresh(fake), 2)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_missing_sprint_list_is_not_an_empty_one(self):
        self.assert_refused(FakeJira(sprint_response={}))

    def test_board_without_id_is_refused(self):
        fake = FakeJira()
        original = fake.__call__

        def board_without_id(endpoint, params=None):
            if endpoint == "/rest/agile/1.0/board":
                return {"values": [{"name": "PLZG Scrum Board"}]}
            return original(endpoint, params)

        self.assert_refused(board_without_id)

    def test_active_sprint_without_end_is_refused(self):
        sprint = {"id": 7, "name": "PLZG Sprint 9", "startDate": "2026-12-01"}
        self.assert_refused(FakeJira(active=[sprint]))

    def test_issue_without_status_category_is_refused(self):
        fake = FakeJira()
        del fake.pages[1][0]["fields"]["status"]
        self.assert_refused(fake)

    def test_issue_without_created_is_refused(self):
        fake = FakeJira()
        del fake.pages[0][1]["fields"]["created"]
        self.assert_refused(fake)


class Ages(unittest.TestCase):
    def test_age_is_created_to_as_of_in_days(self):
        now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        issues = [("PLZG-1", "indeterminate", "2026-12-01T00:00:00.000+0000")]
        snapshot = refresh.build(PROSE, issues, [1], 169, None, now)
        self.assertEqual(snapshot["work_item_age"][0]["age_days"], 10.5)
        self.assertEqual(snapshot["as_of"], "2026-12-11T12:00:00+00:00")


class Due(unittest.TestCase):
    NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def committed(self, days_old, sprint=None):
        as_of = (self.NOW - timedelta(days=days_old)).isoformat()
        return {**PROSE, "as_of": as_of, "sprint": sprint}

    def test_between_sprints_due_at_half_the_expiry(self):
        half = gate.BETWEEN_SPRINTS_MAX_AGE_DAYS / 2
        self.assertIsNone(refresh.due(self.committed(half - 1), None, self.NOW))
        self.assertIsNotNone(refresh.due(self.committed(half), None, self.NOW))

    def test_sprint_started_or_closed_is_due_at_once(self):
        live = {"name": "PLZG Sprint 9"}
        self.assertIsNotNone(refresh.due(self.committed(0), live, self.NOW))
        self.assertIsNotNone(refresh.due(self.committed(0, live), None, self.NOW))

    def test_future_as_of_is_due(self):
        self.assertIsNotNone(refresh.due(self.committed(-1), None, self.NOW))
        live = {"id": 7, "name": "PLZG Sprint 9", "start": "a", "end": "b"}
        self.assertIsNotNone(refresh.due(self.committed(-1, live), live, self.NOW))

    def test_unreadable_as_of_in_unchanged_sprint_is_due(self):
        live = {"id": 7, "name": "PLZG Sprint 9", "start": "a", "end": "b"}
        for as_of in ("garbage", None):
            committed = {**PROSE, "as_of": as_of, "sprint": live}
            if as_of is None:
                del committed["as_of"]
            self.assertIsNotNone(refresh.due(committed, live, self.NOW))

    def test_as_of_before_unchanged_sprint_start_is_due(self):
        live = {
            "id": 7,
            "name": "PLZG Sprint 9",
            "start": "2026-12-15T00:00:00+00:00",
            "end": "2026-12-28",
        }
        self.assertIsNotNone(refresh.due(self.committed(6, live), live, self.NOW))
        self.assertIsNone(refresh.due(self.committed(4, live), live, self.NOW))

    def test_before_start_is_due_only_until_the_sprint_ends(self):
        as_of = "2026-12-01T00:00:00+00:00"
        start = "2026-12-15T00:00:00+00:00"
        ends = {
            "2026-12-28": (
                datetime(2026, 12, 28, 23, 59, 59, tzinfo=timezone.utc),
                datetime(2026, 12, 29, tzinfo=timezone.utc),
            ),
            "2026-12-28T17:00:00+00:00": (
                datetime(2026, 12, 28, 16, 59, 59, tzinfo=timezone.utc),
                datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc),
            ),
        }
        for end, (before, at) in ends.items():
            live = {"id": 7, "name": "PLZG Sprint 9", "start": start, "end": end}
            committed = {**PROSE, "as_of": as_of, "sprint": live}
            self.assertIsNotNone(refresh.due(committed, live, before), end)
            self.assertIsNone(refresh.due(committed, live, at), end)

    def test_bad_as_of_on_ended_sprint_is_not_due(self):
        now = datetime(2026, 12, 12, tzinfo=timezone.utc)
        for end in ("2026-12-10", "2026-12-10T17:00:00+00:00"):
            live = {"id": 7, "name": "PLZG Sprint 9", "start": "2026-12-01", "end": end}
            for as_of in ("garbage", "2026-12-20T00:00:00Z", "2026-12-05T00:00:00Z"):
                with self.subTest(end=end, as_of=as_of):
                    committed = {**PROSE, "as_of": as_of, "sprint": live}
                    self.assertIsNone(refresh.due(committed, live, now))

    def test_unchanged_sprint_is_not_due(self):
        live = {"id": 7, "name": "PLZG Sprint 9", "start": "a", "end": "b"}
        self.assertIsNone(refresh.due(self.committed(13, live), live, self.NOW))

    def test_same_name_new_window_is_due(self):
        committed = {"id": 7, "name": "PLZG Sprint 9", "start": "a", "end": "b"}
        for change in ({"id": 8}, {"end": "c"}, {"start": "z"}):
            live = {**committed, **change}
            self.assertIsNotNone(
                refresh.due(self.committed(0, committed), live, self.NOW)
            )

    def test_if_due_writes_nothing_when_not_due(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            fresh = {**PROSE, "as_of": datetime.now(timezone.utc).isoformat()}
            path.write_text(json.dumps(fresh), encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            with mock.patch.object(
                refresh.jira,
                "resolve_credential",
                return_value=("tasteslikegood.atlassian.net", "x"),
            ), mock.patch.object(refresh.jira, "jira_get", FakeJira()), mock.patch(
                "sys.stderr"
            ):
                self.assertEqual(refresh.main(["--path", str(path), "--if-due"]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), before)


class PublishCase(unittest.TestCase):
    def test_repeat_publish_keeps_description_current_and_preserves_notes(self):
        workflow = SCRIPTS.parent / ".github/workflows/flow-snapshot-refresh.yml"
        step = workflow.read_text().split(
            "- name: Push the refresh branch and open the PR\n"
        )[1]
        publish = textwrap.dedent(
            step.split("run: |\n", 1)[1].split("\n      - ", 1)[0]
        )
        stubs = """
git() {
    if [[ $1 == commit ]]; then commit="$*"; fi
    if [[ $1 == push ]]; then echo "$commit" > head; fi
}
gh() {
    case "$1 $2" in
        "pr list") if [[ -f body ]]; then echo 42; fi ;;
        "pr create")
            [[ ! -f body ]]
            while [[ $1 != --body ]]; do shift; done
            echo "$2" > body ;;
        "workflow run") : ;;
        *) exit 1 ;;
    esac
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "python3").symlink_to(sys.executable)
            snapshot = root / "data/plzg-flow-snapshot.json"
            snapshot.parent.mkdir()
            body = root / "body"

            def refresh_pr(run, timestamp):
                snapshot.write_text(json.dumps({"as_of": timestamp}))
                subprocess.run(
                    ["/bin/bash", "-euc", stubs + publish],
                    cwd=root,
                    env={"PATH": tmp, "BRANCH": "refresh", "GITHUB_RUN_ID": run},
                    check=True,
                )
                commit = (root / "head").read_text()
                self.assertIn(run, commit)
                self.assertIn(timestamp, commit)
                description = body.read_text()
                self.assertNotIn(run, description)
                self.assertNotIn(timestamp, description)
                return description

            opened = refresh_pr("12345", "2026-12-18T16:20:29Z")
            self.assertIn("latest commit", opened)
            self.assertIn("run ID", opened)
            self.assertIn("data/plzg-flow-snapshot.json", opened)
            self.assertIn("as_of", opened)
            annotated = opened + "Reviewer note\n"
            body.write_text(annotated)
            self.assertEqual(refresh_pr("67890", "2026-12-24T16:21:01Z"), annotated)


if __name__ == "__main__":
    unittest.main()
