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

Repositories are the Plaza (the working tree this script lives in, so a
worktree answers for itself) and its siblings ``pr-gate`` and ``td2do`` beside
the Plaza's main checkout. Override with ``PLAZA_STATUS_REPOS``, a list of
paths separated by ``os.pathsep``.

Jira is read only when the ``.env`` in the Plaza's main checkout or the
environment carries ``ATLASSIAN_URL``, ``ATLASSIAN_JIRA_PROJECT_KEY`` and a
credential; without them the line says "not configured" and that is not a
failure. A credential Jira refuses is a failure: Jira answers a count from an
unrecognised caller with 200 and zero, so the credential is proved first. The
site and key must pass the allowlist in ``scripts/pm/_atlassian_guard.py``
before any request carries the credential. No coordinate is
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

sys.path.insert(0, str(Path(__file__).resolve().parent / "pm"))

from _atlassian_guard import (  # noqa: E402
    AtlassianGuardError,
    validate_atlassian_site,
    validate_jira_project_key,
)

SIBLINGS = ("pr-gate", "td2do")
MILESTONE_ROW = re.compile(r"^\|\s*\*\*(M1[3-5])\*\*\s*\|([^|]*)\|(.*)\|\s*$")
TIMEOUT = 60
PR_LIMIT = 100
ISSUE_LIMIT = 500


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
    """The Plaza working tree this script sits in, then its siblings.

    A worktree reports its own branch and uncommitted files: the main
    checkout's would read as an answer about the tree the session is in. The
    siblings are beside the main checkout, wherever the worktree is.
    """
    override = os.environ.get("PLAZA_STATUS_REPOS")
    if override:
        return [Path(p).expanduser() for p in override.split(os.pathsep) if p]
    here = Path(run(["git", "rev-parse", "--show-toplevel"], script_dir))
    main = main_checkout(script_dir)
    return [here] + [main.parent / name for name in SIBLINGS]


def env_home(plaza: Path) -> Path:
    """The checkout whose ``.env`` configures Jira: the main one.

    ``.env`` is untracked, so a worktree does not carry it.
    """
    try:
        return main_checkout(plaza)
    except (Unreachable, IndexError):
        return plaza


def integration_branch(repo: Path) -> str:
    """The remote's default branch, e.g. ``origin/dev``, freshly fetched.

    The remote is asked on every run. ``origin/HEAD`` is a local copy: unset
    in single-branch and CI clones, and stale once the default branch changes.
    There is no guess: a wrong base gives ahead/behind and roadmap rows that
    look like an answer, which is the stale-state failure this command exists
    to catch.

    The default branch is fetched by name on every run: a single-branch clone
    does not track it, so the plain fetch never creates or refreshes it there.
    """
    listing = run(["git", "ls-remote", "--symref", "origin", "HEAD"], repo)
    match = re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", listing, re.MULTILINE)
    if not match:
        raise Unreachable("origin does not name a default branch")
    name = match.group(1)
    refspec = f"+refs/heads/{name}:refs/remotes/origin/{name}"
    run(["git", "fetch", "--quiet", "origin", refspec], repo)
    return f"origin/{name}"


def base_ref(repo: Path) -> tuple:
    """(ref to compare against, problems): the remote's answer, else the local one.

    When the default branch cannot be confirmed, this checkout's
    ``origin/HEAD`` still says where the work stood, so it is used -- and
    listed as a gap, whether or not the earlier fetch happened to succeed.
    Without one, the error keeps the reason the remote gave.
    """
    try:
        return integration_branch(repo), []
    except Unreachable as exc:
        try:
            local = run(
                ["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo
            )
        except Unreachable:
            raise Unreachable(
                f"default branch not confirmed ({exc}) and no local origin/HEAD"
            ) from exc
        return local, [
            f"{repo.name}: {local} is this checkout's own record of the "
            f"default branch; it could not be confirmed ({exc})"
        ]


def check_summary(rollup: list) -> str:
    """One line for a PR's checks: what failed by name, else how many wait.

    A check run that has a conclusion is finished, and any conclusion that is
    not a pass is named as failing -- including ones not listed anywhere here,
    such as STARTUP_FAILURE and STALE. Listing the bad ones instead reported a
    finished, failed run as "still running" for ever.
    """
    passed = {"SUCCESS", "SKIPPED", "NEUTRAL"}
    context_failed = {"FAILURE", "ERROR"}
    failed, waiting = [], 0
    for check in rollup or []:
        name = check.get("name") or check.get("context") or "?"
        conclusion = (check.get("conclusion") or "").upper()
        state = (check.get("state") or "").upper()
        if conclusion:
            if conclusion not in passed:
                failed.append(name)
        elif state in context_failed:
            failed.append(name)
        elif state != "SUCCESS":
            waiting += 1
    if failed:
        return f"FAILING: {', '.join(sorted(set(failed)))}"
    if waiting:
        return f"{waiting} check(s) still running"
    return "checks green" if rollup else "no checks"


def capped(count: int, limit: int) -> str:
    """A count read with a limit is a floor once it reaches the limit."""
    return f"{limit}+" if count >= limit else str(count)


def report_repo(repo: Path) -> tuple:
    """Return (lines, problems) for one repository."""
    lines, problems = [], []
    if not (repo / ".git").exists():
        return [f"{repo.name}: no checkout at {repo}"], [f"{repo.name}: missing"]

    try:
        run(["git", "fetch", "--quiet", "origin"], repo)
    except Unreachable as exc:
        problems.append(f"{repo.name}: fetch failed, counts below are stale ({exc})")

    try:
        base, unconfirmed = base_ref(repo)
        problems += unconfirmed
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
                    str(PR_LIMIT),
                    "--json",
                    "number,title,isDraft,statusCheckRollup",
                ],
                repo,
            )
        )
        issues = json.loads(
            run(
                [
                    "gh",
                    "issue",
                    "list",
                    "--limit",
                    str(ISSUE_LIMIT),
                    "--json",
                    "number",
                ],
                repo,
            )
        )
    except (Unreachable, json.JSONDecodeError) as exc:
        problems.append(f"{repo.name}: GitHub unreadable ({exc})")
        return lines, problems

    lines.append(
        f"  open PRs: {capped(len(prs), PR_LIMIT)}; "
        f"open issues: {capped(len(issues), ISSUE_LIMIT)}"
    )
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
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def credential(values: dict) -> str | None:
    """The Basic credential one source carries, in either of its two forms.

    The email and token pair comes first, as in ``scripts/sprint_5_gate.py``:
    the base64 variables are a derived copy, and a derived copy is the one
    left stale when the token is rotated.
    """
    if values.get("ATLASSIAN_EMAIL") and values.get("ATLASSIAN_API_TOKEN"):
        pair = f"{values['ATLASSIAN_EMAIL']}:{values['ATLASSIAN_API_TOKEN']}"
        return base64.b64encode(pair.encode()).decode()
    return (
        values.get("ATLASSIAN_API_TOKEN_BASE64")
        or values.get("ATLASSIAN_API_TOKEN_BASE64_USEREMAIL")
        or None
    )


def jira_settings(plaza: Path) -> tuple:
    """(site, project key, credential): the Plaza's .env first, then the environment.

    The credential is chosen per source, not per variable: a fresh email and
    token pair in the file must not lose to an older base64 value the caller
    happens to export.
    """
    env_file = plaza / ".env"
    file_values = parse_env(env_file.read_text()) if env_file.exists() else {}
    ambient = dict(os.environ)

    def pick(name):
        return file_values.get(name) or ambient.get(name)

    token = credential(file_values) or credential(ambient)
    return pick("ATLASSIAN_URL"), pick("ATLASSIAN_JIRA_PROJECT_KEY"), token


def jira_read(host: str, token: str, path: str, query: dict | None = None) -> dict:
    """One authenticated Jira call: a GET, or a POST when ``query`` is given."""
    request = urllib.request.Request(
        f"https://{host}{path}",
        data=json.dumps(query).encode() if query is not None else None,
        headers={
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        return json.load(answer)


def report_jira(plaza: Path) -> tuple:
    """The open and in-progress counts, once the credential is proved.

    Jira answers a count from a caller it does not recognise with 200 and
    zero, not a 401, so a revoked token would read as an empty board. One call
    to an endpoint that does refuse anonymous callers comes first, as
    ``scripts/sprint_5_gate.py`` does.

    Nothing is sent until the site and key pass the repository's Atlassian
    allowlist: a misdirected ``.env`` or environment must not carry the
    credential to another host.
    """
    try:
        site, key, token = jira_settings(plaza)
    except (OSError, UnicodeDecodeError) as exc:
        return ["Jira: unreadable"], [f"Jira: {plaza / '.env'} not read ({exc})"]
    if not (site and key and token):
        return ["Jira: not configured (see .env.example)"], []

    try:
        host = validate_atlassian_site(site)
        key = validate_jira_project_key(key, read_only=True)
    except (AtlassianGuardError, ValueError) as exc:
        return ["Jira: not read"], [f"Jira: {str(exc).splitlines()[0]}"]

    counts = {}
    try:
        jira_read(host, token, "/rest/api/3/myself")
        for label, clause in (
            ("open", "statusCategory != Done"),
            ("in progress", 'statusCategory = "In Progress"'),
        ):
            counts[label] = jira_read(
                host,
                token,
                "/rest/api/3/search/approximate-count",
                {"jql": f'project = "{key}" AND {clause}'},
            )["count"]
    except (urllib.error.URLError, KeyError, ValueError, OSError) as exc:
        return [f"Jira {key}: unreadable"], [f"Jira {key}: {exc}"]
    return [
        f"Jira {key}: about {counts['open']} open, "
        f"{counts['in progress']} in progress"
    ], []


def report_milestones(plaza: Path) -> tuple:
    """The M13-M15 rows of the roadmap on the integration branch, not the tree.

    Read from the fetched integration branch because a stale checkout is the
    failure this command exists to catch. There is no fallback to the working
    tree: rows printed under this heading from anywhere else would be that
    failure with a green exit.
    """
    try:
        base, problems = base_ref(plaza)
        text = run(["git", "show", f"{base}:specs/roadmap.md"], plaza)
    except Unreachable as exc:
        return ["  (not read)"], [f"roadmap: {exc}"]
    lines = []
    for raw in text.splitlines():
        match = MILESTONE_ROW.match(raw)
        if match:
            name, scope, status = (part.strip() for part in match.groups())
            status = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", status)
            lines.append(f"  {name}  {scope}")
            lines.append(f"       {status[:200]}")
    if not lines:
        return ["  (none)"], problems + [
            f"roadmap: no M13-M15 rows in {base}:specs/roadmap.md"
        ]
    return lines, problems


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

    lines, found = report_jira(env_home(plaza))
    print("\n".join(lines))
    problems += found

    print("\nRoadmap of record (specs/roadmap.md on the integration branch):")
    lines, found = report_milestones(plaza)
    print("\n".join(lines))
    problems += found

    if problems:
        print("\nNot read:")
        for problem in dict.fromkeys(problems):
            print(f"  - {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
