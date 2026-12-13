#!/usr/bin/env python3
"""Refresh data/plzg-flow-snapshot.json from live Jira (PLZG-322).

Clause (b) of scripts/validate_delivery_coordinates.py expires the committed
flow snapshot: inside a sprint it is fresh until that sprint ends, and between
sprints for BETWEEN_SPRINTS_MAX_AGE_DAYS. Every refresh before this one was
done by hand (PLZG-297, -290, -299, -320). This is the procedure those
refreshes followed, written down so the scheduled workflow
.github/workflows/flow-snapshot-refresh.yml can run it:

* every issue in the snapshot's project, paginated to the last page, counted
  by status CATEGORY (Done / In Progress), never by status name;
* each in-progress item aged from ``created`` to ``as_of``;
* the active sprint on the project's one Scrum board, or ``"sprint": null``.

Only the reading is regenerated. The prose fields the owner set -- the
``$comment``, ``regenerate``, ``wip_limit``, ``forecast`` and
``forecast_blackout`` -- are carried over from the committed file unchanged,
and so is ``project``: the snapshot already names its project, so no
coordinate is held here (D-026). Site and project pass the allowlist in
scripts/pm/_atlassian_guard.py before a request carries the credential. The
Jira client and its credential rules (./.env wins, never mixed with the
environment) are scripts/sprint_5_gate.py's.

This does not decide whether the expiry clause should exist; that is open
conflict §4.11 and the owner's call. It only keeps the clause satisfiable.

Standard library only. ``--dry-run`` prints the new snapshot and writes
nothing. ``--if-due`` writes only when a refresh is owed: the board's sprint
differs from the one the snapshot declares, or, between sprints, the committed
snapshot has used half its expiry. Inside an unchanged sprint a readable
``as_of`` within the window is owed nothing -- the window carries the snapshot
to the sprint's end, and only closing or starting a sprint can move it. An
unreadable or future ``as_of``, or one before the sprint's start, is owed a
repair while the sprint is still running (PLZG-351). A sprint left open past
its end is owed nothing, whatever ``as_of`` holds: no refresh can satisfy
clause (b) until the sprint is closed in Jira (PLZG-249). Exit 0 on success, 2
when Jira could not be read or the allowlist refused the target.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "pm")]

import sprint_5_gate as jira  # noqa: E402
import validate_delivery_coordinates as gate  # noqa: E402
from _atlassian_guard import (  # noqa: E402
    AtlassianGuardError,
    validate_atlassian_site,
    validate_jira_project_key,
)

SNAPSHOT_PATH = SCRIPTS.parent / "data" / "plzg-flow-snapshot.json"
AGE_BASIS = "created, not time in current status"
CATEGORIES = ("new", "indeterminate", "done")
SPRINT_FIELDS = ("id", "name", "start", "end")
# Between sprints a refresh is due at half the gate's expiry, leaving the other
# half to merge it. Inside a sprint the window carries the snapshot until that
# sprint ends, so a refresh is due only when the board's sprint changes.
REFRESH_AT_AGE = timedelta(days=gate.BETWEEN_SPRINTS_MAX_AGE_DAYS / 2)


def parse_jira_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%f%z")


def read_issues(project: str) -> "tuple[list, list]":
    """Every issue in ``project`` as (key, category, created), and page sizes."""
    issues: dict = {}
    pages: list = []
    token = None
    while True:
        params = {
            "jql": f"project = {project} ORDER BY key ASC",
            "fields": "status,created",
            "maxResults": 100,
        }
        if token:
            params["nextPageToken"] = token
        page = jira.jira_get("/rest/api/3/search/jql", params)
        batch = page.get("issues")
        if not isinstance(batch, list):
            raise jira.GateError("Jira search response carried no issues list")
        pages.append(len(batch))
        for issue in batch:
            key = issue.get("key")
            fields = issue.get("fields") or {}
            status = fields.get("status") or {}
            category = (status.get("statusCategory") or {}).get("key")
            created = fields.get("created")
            # An issue Jira returned without a status category or a creation
            # time cannot be counted or aged. Guessing would still pass clause
            # (b), so the refresh stops and the committed file stands.
            if not key or category not in CATEGORIES:
                raise jira.GateError(f"{key or 'an issue'} has no status category")
            try:
                parse_jira_time(created)
            except (TypeError, ValueError) as exc:
                raise jira.GateError(f"{key} has no readable created time") from exc
            issues[key] = (category, created)
        token = page.get("nextPageToken")
        if not token:
            break
    ordered = sorted(issues.items(), key=lambda kv: int(kv[0].rsplit("-", 1)[1]))
    return [(key, cat, created) for key, (cat, created) in ordered], pages


def values(response: dict, what: str) -> list:
    """An Agile API list, which must be present: absent is not empty."""
    found = response.get("values")
    if not isinstance(found, list):
        raise jira.GateError(f"Jira returned no list of {what}")
    return found


def read_sprint(project: str) -> "tuple[int, dict | None]":
    """The project's one Scrum board and its active sprint, if any."""
    boards = values(
        jira.jira_get(
            "/rest/agile/1.0/board", {"projectKeyOrId": project, "type": "scrum"}
        ),
        "boards",
    )
    if len(boards) != 1:
        raise jira.GateError(
            f"expected exactly one Scrum board for {project}, Jira returned "
            f"{len(boards)}"
        )
    board = boards[0].get("id") if isinstance(boards[0], dict) else None
    if not isinstance(board, int):
        raise jira.GateError(f"Jira returned the {project} Scrum board without an id")
    active = values(
        jira.jira_get(f"/rest/agile/1.0/board/{board}/sprint", {"state": "active"}),
        "active sprints",
    )
    if len(active) > 1:
        raise jira.GateError(f"board {board} has {len(active)} active sprints")
    if not active:
        return board, None
    sprint = active[0] if isinstance(active[0], dict) else {}
    declared = {
        "id": sprint.get("id"),
        "name": sprint.get("name"),
        "start": sprint.get("startDate"),
        "end": sprint.get("endDate"),
    }
    missing = [field for field, value in declared.items() if value in (None, "")]
    if missing:
        raise jira.GateError(
            f"board {board}'s active sprint is missing {', '.join(missing)}"
        )
    return board, declared


def due(previous: dict, sprint: "dict | None", now: datetime) -> "str | None":
    """Why the committed snapshot needs a refresh now, or None."""
    committed = previous.get("sprint")
    committed = committed if isinstance(committed, dict) else None

    # The whole window, not the name: names need not be unique, and an active
    # sprint's end can be moved. Either leaves clause (b) dating the snapshot
    # against a window the board no longer has.
    def window(found: "dict | None") -> tuple:
        return tuple((found or {}).get(field) for field in SPRINT_FIELDS)

    if window(committed) != window(sprint):
        live = sprint["name"] if sprint else None
        declared = committed.get("name") if committed else None
        return f"board sprint is {live}, snapshot declares {declared} (or its window moved)"
    if sprint:
        start, _ = gate.parse_instant(sprint.get("start", ""))
        end, end_is_bare_date = gate.parse_instant(sprint.get("end", ""))
        if end is not None:
            window_end = end + timedelta(days=1) if end_is_bare_date else end
            if now >= window_end:
                return None
    as_of, _ = gate.parse_instant(previous.get("as_of", ""))
    if as_of is None:
        return "committed as_of is unreadable"
    if as_of > now:
        return "committed as_of is in the future"
    if sprint:
        if start is None or end is None:
            return None
        if as_of < start:
            return "committed as_of is before the sprint's start"
        return None
    if now - as_of >= REFRESH_AT_AGE:
        return f"committed snapshot is {(now - as_of).days} days old"
    return None


def build(
    previous: dict,
    issues: list,
    pages: list,
    board: int,
    sprint: "dict | None",
    now: datetime,
) -> dict:
    """The new snapshot: a fresh reading under the committed file's prose."""
    project = previous["project"]
    wip = [(key, created) for key, cat, created in issues if cat == "indeterminate"]
    done = sum(1 for _, cat, _ in issues if cat == "done")
    wip_limit = previous.get("wip_limit")
    sprint_note = (
        f"board {board} active sprint {sprint['name']}"
        if sprint
        else f"board {board} has no active sprint"
    )
    return {
        "$comment": previous.get("$comment"),
        "mode": "flow",
        "project": project,
        "as_of": now.isoformat(timespec="seconds"),
        "source": (
            f"Jira REST /rest/api/3/search/jql, project = {project} ORDER BY key "
            f"ASC, paginated to the last page ({'/'.join(map(str, pages))}), unique "
            f"keys, counts from statusCategory; {sprint_note}. Written by "
            "scripts/refresh_flow_snapshot.py."
        ),
        "regenerate": previous.get("regenerate"),
        "counts": {"total": len(issues), "done": done, "wip": len(wip)},
        "work_item_age": [
            {
                "key": key,
                "created": created,
                "age_days": round(
                    (now - parse_jira_time(created)).total_seconds() / 86400, 2
                ),
                "age_basis": AGE_BASIS,
            }
            for key, created in wip
        ],
        "aging_wip_alerts": [],
        "wip_limit": wip_limit,
        "sprint": sprint,
        "forecast": previous.get("forecast"),
        "forecast_blackout": previous.get("forecast_blackout"),
        "aging_wip_alerts_note": (
            "Not evaluated: this reading records issue age without selecting a new "
            f"aging-alert threshold. WIP is {len(wip)} against a wip_limit of "
            f"{wip_limit}; recorded, not acted on."
        ),
    }


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh the committed PLZG flow snapshot from live Jira."
    )
    parser.add_argument("--dry-run", action="store_true", help="print, do not write")
    parser.add_argument("--path", type=Path, default=SNAPSHOT_PATH)
    parser.add_argument(
        "--if-due",
        action="store_true",
        help="write only when the sprint changed, the committed as_of is "
        "unreadable, in the future or before the sprint's start while that sprint "
        "is still running, or, between sprints, the committed snapshot is half "
        "way to expiry",
    )
    args = parser.parse_args(argv)

    previous = json.loads(args.path.read_text(encoding="utf-8"))
    try:
        project = validate_jira_project_key(previous.get("project", ""))
        site, _ = jira.resolve_credential()
        validate_atlassian_site(site or "")
        issues, pages = read_issues(project)
        board, sprint = read_sprint(project)
    except (AtlassianGuardError, jira.GateError) as exc:
        print(f"refresh_flow_snapshot: {exc}", file=sys.stderr)
        return 2

    now = datetime.now(timezone.utc)
    if args.if_due:
        reason = due(previous, sprint, now)
        if reason is None:
            print(
                f"refresh_flow_snapshot: not due (as_of {previous.get('as_of')}, "
                f"sprint {sprint['name'] if sprint else None}); nothing written",
                file=sys.stderr,
            )
            return 0
        print(f"refresh_flow_snapshot: due -- {reason}", file=sys.stderr)
    snapshot = build(previous, issues, pages, board, sprint, now)
    text = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    if args.dry_run:
        sys.stdout.write(text)
    else:
        args.path.write_text(text, encoding="utf-8")
    counts = snapshot["counts"]
    print(
        f"{project} as of {snapshot['as_of']}: total={counts['total']} "
        f"done={counts['done']} wip={counts['wip']} "
        f"sprint={sprint['name'] if sprint else None}"
        + (" (dry run, nothing written)" if args.dry_run else ""),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
