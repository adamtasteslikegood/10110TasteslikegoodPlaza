"""Regression tests for scripts/refresh_flow_snapshot.py (PLZG-322).

Jira is faked at ``jira_get``, the layer below the refresher, so pagination,
status categories and the sprint lookup are all exercised. Every refresh is
then handed to the real clause (b) of validate_delivery_coordinates.py: a
refresher whose output that gate rejects has refreshed nothing.
"""

import json
import sys
import tempfile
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

    def __init__(self, active=(), boards=1):
        self.active = list(active)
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
            return {"values": self.active}
        raise AssertionError(f"unexpected endpoint {endpoint}")


class Refresh(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
