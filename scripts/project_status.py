#!/usr/bin/env python3
"""One status read-out for the Plaza and the two repositories it is built with.

Prints, for each repository: the branch, ahead/behind against the integration
branch, uncommitted files, open pull requests with their failing checks, and
the open issue count. Then the open Jira count and the M13-M15 roadmap rows.

Read-only: the one thing it changes is what ``git fetch`` updates. Standard
library only; it shells out to ``git`` and ``gh``.

Exit status: 0 when everything asked for was read. 1 when a remote or service
could not be reached -- the read-out is still printed, with the gap named,
because a partial answer that says where it is partial beats none.

Repositories are the Plaza (wherever this script lives) and its siblings
``pr-gate`` and ``td2do`` beside the Plaza's main checkout. Override with
``PLAZA_STATUS_REPOS``, a list of paths separated by ``os.pathsep``.

Jira is read only when the Plaza's ``.env`` or the environment carries
``ATLASSIAN_URL``, ``ATLASSIAN_JIRA_PROJECT_KEY`` and a credential; without
them the line says "not configured" and that is not a failure. No coordinate is
held here (``D-026``). Unlike ``generate_report.py``, the Plaza's ``.env`` wins
over the environment: this command is meant to be run from other checkouts,
whose shells export their own project key, and it first reported a sibling
product's board that way.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SIBLINGS = ("pr-gate", "td2do")
MILESTONE_ROW = re.compile(r"^\|\s*\*\*(M1[3-5])\*\*\s*\|([^|]*)\|(.*)\|\s*$")
TIMEOUT = 60


class Unreachable(Exception):
    """A remote or service did not answer."""


def run(args: list, cwd: Path) -> str:
    """Run a command and return stdout; raise Unreachable when it fails."""
    try:
        done = subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Unreachable(f"{args[0]}: {exc}") from exc
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()
        raise Unreachable(f"{' '.join(args[:3])}: {detail[-1] if detail else 'failed'}")
    return done.stdout.strip()


def main_checkout(start: Path) -> Path:
    """The repository's main working tree, even when run from a worktree."""
    listing = run(["git", "worktree", "list", "--porcelain"], start)
    return Path(listing.splitlines()[0].split(" ", 1)[1])


def repositories(script_dir: Path) -> list:
    override = os.environ.get("PLAZA_STATUS_REPOS")
    if override:
        return [Path(p).expanduser() for p in override.split(os.pathsep) if p]
    plaza = main_checkout(script_dir)
    return [plaza] + [plaza.parent / name for name in SIBLINGS]


def integration_branch(repo: Path) -> str:
    """The remote's default branch, e.g. ``origin/dev``."""
    try:
        ref = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo)
    except Unreachable:
        return "origin/main"
    return ref


def check_summary(rollup: list) -> str:
    """One line for a PR's checks: what failed by name, else how many wait."""
    bad = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "ERROR"}
    done = {"SUCCESS", "SKIPPED", "NEUTRAL"}
    failed, waiting = [], 0
    for check in rollup or []:
        state = (check.get("conclusion") or check.get("state") or "").upper()
        if state in bad:
            failed.append(check.get("name") or check.get("context") or "?")
        elif state not in done:
            waiting += 1
    if failed:
        return f"FAILING: {', '.join(sorted(set(failed)))}"
    if waiting:
        return f"{waiting} check(s) still running"
    return "checks green" if rollup else "no checks"


def report_repo(repo: Path) -> tuple:
    """Return (lines, problems) for one repository."""
    lines, problems = [], []
    if not (repo / ".git").exists():
        return [f"{repo.name}: no checkout at {repo}"], [f"{repo.name}: missing"]

    try:
        run(["git", "fetch", "--quiet", "origin"], repo)
    except Unreachable as exc:
        problems.append(f"{repo.name}: fetch failed, counts below are stale ({exc})")

    base = integration_branch(repo)
    try:
        branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo)
        head = run(["git", "rev-parse", "--short", "HEAD"], repo)
        ahead, behind = run(
            ["git", "rev-list", "--left-right", "--count", f"HEAD...{base}"], repo
        ).split()
        dirty = len(run(["git", "status", "--porcelain"], repo).splitlines())
        worktrees = run(["git", "worktree", "list"], repo).count("\n")
        lines.append(f"{repo.name}  [{branch} @ {head}]")
        lines.append(
            f"  vs {base}: {ahead} ahead, {behind} behind; "
            f"{dirty} uncommitted or untracked; {worktrees} other worktree(s)"
        )
    except (Unreachable, ValueError) as exc:
        lines.append(f"{repo.name}")
        problems.append(f"{repo.name}: git state unreadable ({exc})")

    try:
        prs = json.loads(
            run(
                [
                    "gh",
                    "pr",
                    "list",
                    "--limit",
                    "100",
                    "--json",
                    "number,title,isDraft,statusCheckRollup",
                ],
                repo,
            )
        )
        issues = json.loads(
            run(["gh", "issue", "list", "--limit", "500", "--json", "number"], repo)
        )
    except (Unreachable, json.JSONDecodeError) as exc:
        problems.append(f"{repo.name}: GitHub unreadable ({exc})")
        return lines, problems

    lines.append(f"  open PRs: {len(prs)}; open issues: {len(issues)}")
    for pr in prs:
        mark = check_summary(pr.get("statusCheckRollup"))
        draft = " (draft)" if pr.get("isDraft") else ""
        lines.append(f"    #{pr['number']}{draft} {pr['title'][:70]}")
        lines.append(f"        {mark}")
    return lines, problems


def parse_env(text: str) -> dict:
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def read_env(plaza: Path) -> dict:
    """The Plaza's .env first, then the environment. See the module docstring."""
    env = dict(os.environ)
    env_file = plaza / ".env"
    if env_file.exists():
        env.update(parse_env(env_file.read_text()))
    return env


def report_jira(plaza: Path) -> tuple:
    env = read_env(plaza)
    site, key = env.get("ATLASSIAN_URL"), env.get("ATLASSIAN_JIRA_PROJECT_KEY")
    token = env.get("ATLASSIAN_API_TOKEN_BASE64") or env.get(
        "ATLASSIAN_API_TOKEN_BASE64_USEREMAIL"
    )
    if not token and env.get("ATLASSIAN_EMAIL") and env.get("ATLASSIAN_API_TOKEN"):
        pair = f"{env['ATLASSIAN_EMAIL']}:{env['ATLASSIAN_API_TOKEN']}"
        token = base64.b64encode(pair.encode()).decode()
    if not (site and key and token):
        return ["Jira: not configured (see .env.example)"], []

    host = site.removeprefix("https://").rstrip("/")
    counts = {}
    for label, clause in (
        ("open", "statusCategory != Done"),
        ("in progress", 'statusCategory = "In Progress"'),
    ):
        body = json.dumps({"jql": f'project = "{key}" AND {clause}'}).encode()
        request = urllib.request.Request(
            f"https://{host}/rest/api/3/search/approximate-count",
            data=body,
            headers={
                "Authorization": f"Basic {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
                counts[label] = json.load(answer)["count"]
        except (urllib.error.URLError, KeyError, ValueError, OSError) as exc:
            return [f"Jira {key}: unreadable"], [f"Jira {key}: {exc}"]
    return [
        f"Jira {key}: about {counts['open']} open, "
        f"{counts['in progress']} in progress"
    ], []


def report_milestones(plaza: Path) -> list:
    """The M13-M15 rows of the roadmap on the integration branch, not the tree.

    Read from the fetched integration branch because a stale checkout is the
    failure this command exists to catch; the working tree is the fallback.
    """
    try:
        text = run(
            ["git", "show", f"{integration_branch(plaza)}:specs/roadmap.md"], plaza
        )
    except Unreachable:
        path = plaza / "specs" / "roadmap.md"
        text = path.read_text() if path.exists() else ""
    lines = []
    for raw in text.splitlines():
        match = MILESTONE_ROW.match(raw)
        if match:
            name, scope, status = (part.strip() for part in match.groups())
            status = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", status)
            lines.append(f"  {name}  {scope}")
            lines.append(f"       {status[:200]}")
    return lines or ["  (no M13-M15 rows found in specs/roadmap.md)"]


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    try:
        repos = repositories(script_dir)
    except Unreachable as exc:
        print(f"Cannot locate the Plaza checkout: {exc}")
        return 1
    plaza = repos[0]
    problems = []

    for repo in repos:
        lines, found = report_repo(repo)
        print("\n".join(lines))
        print()
        problems += found

    lines, found = report_jira(plaza)
    print("\n".join(lines))
    problems += found

    print("\nRoadmap of record (specs/roadmap.md on the integration branch):")
    print("\n".join(report_milestones(plaza)))

    if problems:
        print("\nNot read:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
