"""Cloud placement: the setting, a second capacity pool, several departments at once."""

import asyncio
from dataclasses import replace
import hashlib
import json
import threading

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import pytest_asyncio

from bridge.cloud_git import mark_cloud
from bridge.cloud_owner import CloudOwner, CloudStartRefused
from bridge.cloud_runner import RunnerDown, RunnerRefused, RunStarted
from bridge.config import ConfigError, default_config, load_config
from bridge.domain_manager import DomainManager
from bridge.domain_protocol import ERROR_MESSAGES, DomainCommandError
from bridge.project_service import ProjectService
from bridge.relay_claims import RelayClaims
from bridge.state_coordinator import StateCoordinator, VolatileStateRepository
from bridge.tests.cloud_fakes import FakeRunner
from bridge.tests.domain_fakes import (
    FakeOwner,
    FakeProjectService,
    collect_until,
    context,
)
from bridge.tests.test_cloud_git import (  # noqa: F401 (fixtures)
    commit as cloud_commit,
    file_protocol,
    isolated_home,
    path_origin,
)
from bridge.tests.test_relay_claims import FakeWork
from bridge.tests.test_workspace import git, repository
from bridge.workspace import WorkspaceError

CLOUD = {
    "PLAZA_CLOUD_DOMAINS": "core, engineering",
    "PLAZA_CLOUD_RUNNER_URL": "https://runner.example",
}


def test_cloud_domains_is_a_set_and_off_by_default():
    assert load_config(environ=CLOUD).cloud_domains == {"core", "engineering"}
    settings = load_config(environ={})
    assert settings.cloud_domains == frozenset()
    assert settings.cloud_domain_limit == 3
    assert settings.cloud_runner_url == ""


def test_effective_settings_stay_json_for_the_log_manifest():
    assert load_config(environ=CLOUD).effective_settings()["CLOUD_DOMAINS"] == [
        "core",
        "engineering",
    ]
    assert load_config(environ={}).effective_settings()["CLOUD_DOMAINS"] == []
    json.dumps(load_config(environ={}).effective_settings())
    json.dumps(load_config(environ=CLOUD).effective_settings())


def test_the_cloud_limit_reads_from_the_environment():
    settings = load_config(environ=dict(CLOUD, PLAZA_CLOUD_DOMAIN_LIMIT="10"))
    assert settings.cloud_domain_limit == 10
    assert (
        load_config(environ={"PLAZA_CLOUD_DOMAIN_LIMIT": "1"}).cloud_domain_limit == 1
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"PLAZA_CLOUD_DOMAINS": "core,,design"},
        {"PLAZA_CLOUD_DOMAINS": "Core"},
        {"PLAZA_CLOUD_DOMAINS": "core,core"},
        {"PLAZA_CLOUD_DOMAIN_LIMIT": "0"},
        {"PLAZA_CLOUD_DOMAIN_LIMIT": "11"},
        {"PLAZA_CLOUD_DOMAIN_LIMIT": "true"},
        {"PLAZA_CLOUD_DOMAIN_LIMIT": "2.5"},
        {"PLAZA_CLOUD_RUNNER_URL": ""},
        {"PLAZA_CLOUD_RUNNER_URL": "   "},
    ],
)
def test_a_bad_cloud_setting_is_refused(changes):
    with pytest.raises(ConfigError, match=r"CLOUD_\w+ must"):
        load_config(environ=dict(CLOUD, **changes))


def test_a_bad_cloud_setting_in_the_file_is_refused(tmp_path):
    selected = tmp_path / "config.json"
    for values in (
        {"CLOUD_DOMAINS": ["core"], "CLOUD_RUNNER_URL": "https://runner.example"},
        {"CLOUD_DOMAINS": "core", "CLOUD_RUNNER_URL": None},
        {"CLOUD_DOMAIN_LIMIT": "3"},
    ):
        selected.write_text(json.dumps(values), encoding="utf-8")
        with pytest.raises(ConfigError, match=r"CLOUD_\w+ must"):
            load_config(selected, environ={})


async def _service(tmp_path, monkeypatch, **settings):
    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", FakeOwner)
    monkeypatch.setattr("bridge.domain_session.CloudOwner", FakeOwner)
    config = replace(
        default_config(),
        workspace_root_dir=repository(tmp_path),
        cloud_runner_url="https://runner.example",
        **settings,
    )
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="cloud-run"
    )
    await service.start()
    await service._bootstrap_task
    return service


def _session(service, domain_id, generation, **kwargs):
    from bridge.domain_session import DomainSession

    kwargs.setdefault("cloud", object())  # a cloud department needs a runner
    return DomainSession(
        domain_id,
        generation,
        config=service._config,
        project_service=service,
        **kwargs,
    )


async def _close(service, *sessions):
    for session in sessions:
        await session.stop()
    await service.close()


@pytest.mark.asyncio
async def test_two_cloud_departments_and_one_local_are_active_at_once(
    tmp_path, monkeypatch
):
    service = await _service(
        tmp_path, monkeypatch, cloud_domains=frozenset({"core", "engineering"})
    )
    runner = object()
    core = _session(service, "core", "first", cloud=runner)
    engineering = _session(service, "engineering", "second", cloud=runner)
    design = _session(service, "design", "third", cloud=runner)
    for session in (core, engineering, design):
        await session.start()
    assert [s.snapshot()["state"] for s in (core, engineering, design)] == [
        "active"
    ] * 3
    assert [s.runs_on for s in (core, engineering, design)] == [
        "cloud",
        "cloud",
        "local",
    ]
    assert core._owner.healthy and engineering._owner.healthy
    assert design._owner.healthy
    # Every department keeps its own worktree and lease.
    paths = {s._workspace.worktree_path for s in (core, engineering, design)}
    assert len(paths) == 3
    assert all(s._lease.held for s in (core, engineering, design))
    # A cloud session's owner gets the runner and a 32-hex conversation key.
    assert core._owner.runner is runner
    assert core._owner.conversation == hashlib.sha256(b"first").hexdigest()[:32]
    assert engineering._owner.conversation == hashlib.sha256(b"second").hexdigest()[:32]
    assert design._owner.runner is None and design._owner.conversation is None
    await _close(service, core, engineering, design)
    assert service.capacity_snapshot("core")["available"]
    assert service.capacity_snapshot("design")["available"]


@pytest.mark.asyncio
async def test_the_local_limit_is_still_one(tmp_path, monkeypatch):
    service = await _service(
        tmp_path, monkeypatch, cloud_domains=frozenset({"core", "engineering"})
    )
    design = _session(service, "design", "first")
    marketing = _session(service, "marketing", "second")
    await design.start()
    with pytest.raises(WorkspaceError, match="capacity") as error:
        await marketing.start()
    assert error.value.code == "capacity_limit"
    assert service.workspace_snapshot("marketing")["workspace_id"] is None
    assert service.capacity_snapshot("marketing") == dict(
        limit=1,
        available=False,
        domain_id="design",
        domain_session_id="first",
        pool="local",
    )
    # The cloud pool is untouched by the local holder.
    assert service.capacity_snapshot("core") == dict(
        limit=3, available=True, domain_id=None, domain_session_id=None, pool="cloud"
    )
    await _close(service, design, marketing)


@pytest.mark.asyncio
async def test_the_cloud_limit_is_its_own(tmp_path, monkeypatch):
    service = await _service(
        tmp_path,
        monkeypatch,
        cloud_domains=frozenset({"core", "engineering"}),
        cloud_domain_limit=1,
    )
    core = _session(service, "core", "first")
    engineering = _session(service, "engineering", "second")
    design = _session(service, "design", "third")
    await core.start()
    with pytest.raises(WorkspaceError, match="capacity") as error:
        await engineering.start()
    assert error.value.code == "capacity_limit"
    assert service.capacity_snapshot("engineering") == dict(
        limit=1,
        available=False,
        domain_id="core",
        domain_session_id="first",
        pool="cloud",
    )
    await design.start()
    assert design.snapshot()["state"] == "active"
    assert core.snapshot()["state"] == "active"
    await _close(service, core, engineering, design)


@pytest.mark.asyncio
async def test_the_cloud_pool_names_its_earliest_holder(tmp_path, monkeypatch):
    service = await _service(
        tmp_path,
        monkeypatch,
        cloud_domains=frozenset({"core", "engineering", "research"}),
        cloud_domain_limit=2,
    )
    core = _session(service, "core", "first")
    engineering = _session(service, "engineering", "second")
    await core.start()
    assert service.capacity_snapshot("research") == dict(
        limit=2, available=True, domain_id=None, domain_session_id=None, pool="cloud"
    )
    await engineering.start()
    assert service.capacity_snapshot("research") == dict(
        limit=2,
        available=False,
        domain_id="core",
        domain_session_id="first",
        pool="cloud",
    )
    await core.stop()
    assert service.capacity_snapshot("research")["available"]
    await _close(service, engineering)


@pytest.mark.asyncio
async def test_a_stopped_cloud_department_frees_its_place(tmp_path, monkeypatch):
    service = await _service(
        tmp_path,
        monkeypatch,
        cloud_domains=frozenset({"core", "engineering"}),
        cloud_domain_limit=1,
    )
    core = _session(service, "core", "first")
    refused = _session(service, "engineering", "second")
    await core.start()
    with pytest.raises(WorkspaceError, match="capacity"):
        await refused.start()
    # An uncertain stop keeps the place, as a local department does.
    core._owner.clean = False
    await core.stop()
    assert not service.capacity_snapshot("engineering")["available"]
    core._owner.clean = True
    await core.stop()
    assert service.capacity_snapshot("engineering")["available"]
    assert not core._lease.held
    engineering = _session(service, "engineering", "third")
    await engineering.start()
    assert engineering.snapshot()["state"] == "active"
    await _close(service, refused, engineering)


@pytest.mark.asyncio
async def test_only_a_cloud_department_says_where_it_runs(tmp_path, monkeypatch):
    service = await _service(tmp_path, monkeypatch, cloud_domains=frozenset({"core"}))
    cloud_session = _session(service, "core", "first")
    local_session = _session(service, "design", "second")
    assert "runs_on" not in cloud_session.snapshot()  # inactive
    await cloud_session.start()
    await local_session.start()
    assert cloud_session.snapshot()["runs_on"] == "cloud"
    assert "runs_on" not in local_session.snapshot()
    assert service.runs_on("core") == "cloud"
    assert service.runs_on("design") == "local"
    await cloud_session.stop()
    assert "runs_on" not in cloud_session.snapshot()  # inactive again
    await _close(service, local_session)


@pytest.mark.asyncio
async def test_without_cloud_domains_a_department_is_as_before(tmp_path, monkeypatch):
    service = await _service(tmp_path, monkeypatch)
    core = _session(service, "core", "first")
    assert service.runs_on("core") == "local"
    assert core.runs_on == "local"
    await core.start()
    assert set(core.snapshot()) == {
        "type",
        "protocol_version",
        "project_id",
        "workspace_id",
        "domain_id",
        "domain_session_id",
        "execution_id",
        "state",
        "execution_state",
    }
    assert core._owner.runner is None
    # The capacity snapshot reaches agent_status: with no cloud department it
    # keeps exactly its four keys.
    assert service.capacity_snapshot("engineering") == dict(
        limit=1,
        available=False,
        domain_id="core",
        domain_session_id="first",
    )
    assert service.capacity_snapshot() == service.capacity_snapshot("core")
    await _close(service, core)


@pytest.mark.asyncio
async def test_the_manager_holds_two_cloud_departments_and_one_local(
    tmp_path, monkeypatch
):
    from bridge.domain_manager import DomainManager
    from bridge.state_coordinator import StateCoordinator, VolatileStateRepository
    from bridge.tests.domain_fakes import context

    service = await _service(
        tmp_path, monkeypatch, cloud_domains=frozenset({"core", "engineering"})
    )
    coordinator = StateCoordinator(
        lambda: VolatileStateRepository(service.snapshot()["project_id"])
    )
    await coordinator.open()
    runner = object()
    manager = DomainManager(
        service._config, service, state_coordinator=coordinator, cloud=runner
    )
    packets = []

    async def emit(packet):
        packets.append(packet)

    try:
        for domain in ("core", "engineering", "design"):
            await manager.handle(
                dict(
                    type="activate_domain",
                    protocol_version=2,
                    request_id=f"start-{domain}",
                    domain_id=domain,
                    expected_domain_revision=manager.snapshot(domain)[
                        "domain_revision"
                    ],
                ),
                context=context(f"start-{domain}"),
                emit=emit,
            )
        async with asyncio.timeout(3):
            while not all(
                manager.snapshot(d)["state"] == "active"
                for d in ("core", "engineering", "design")
            ):
                await asyncio.sleep(0.001)
        assert not [p for p in packets if p["type"] == "domain_error"]
        assert manager.snapshot("core")["runs_on"] == "cloud"
        assert manager.snapshot("engineering")["runs_on"] == "cloud"
        assert "runs_on" not in manager.snapshot("design")
        owners = [manager._current(d)._owner for d in ("core", "engineering")]
        assert all(owner.runner is runner for owner in owners)
        # The manager and the session both reserve: one place each, not two.
        assert service._cloud_capacity == [
            manager._current("core"),
            manager._current("engineering"),
        ]
        assert service._capacity_owner is manager._current("design")
    finally:
        await manager.shutdown()
        await coordinator.close()
        await service.close()


# --- Task 8: a cloud department reaches the session, serve() and the protocol ---


class GitRunner(FakeRunner):
    """FakeRunner that holds a conversation and, on each Run, pushes a commit to origin."""

    def __init__(self, tmp_path, origin):
        super().__init__()
        self.tmp_path, self.origin = tmp_path, origin
        self.held = None  # the conversation key the runner's instance holds
        self.branch = None
        self.run = 0
        self.pushed = None
        self.diverged = False  # the clone cannot fast-forward: a synced start is 412
        self.warning = None  # what an unsynced run's `run started` event carries
        # The next start finds a new instance: the held conversation is lost then.
        self.lose = False
        # False: a runner deployed before PLZG-318, whose 202 carries no ``resumed``.
        self.says_resumed = True

    def create(self, name, repo, branch):
        self.branch = branch
        return super().create(name, repo, branch)

    def start_run(self, name, prompt, *, conversation, max_turns, sync=True):
        if self.diverged and sync:
            self.calls.append(("start_run", name, prompt, conversation, max_turns))
            self.syncs.append(sync)
            raise RunnerRefused(412, "The clone could not be fast-forwarded")
        if self.lose:
            self.held, self.lose = None, False
        resumed = self.held == conversation
        run = (
            super()
            .start_run(
                name, prompt, conversation=conversation, max_turns=max_turns, sync=sync
            )
            .run
        )
        self.held = conversation
        clone = self.tmp_path / f"cloud-{run}"
        source = str(self.origin)
        git(self.tmp_path, "clone", "-q", "-b", self.branch, source, str(clone))
        self.pushed = cloud_commit(clone, f"cloud-{run}.txt")
        git(clone, "push", "-q", "origin", self.branch)
        self.run = run
        return RunStarted(run, resumed if self.says_resumed else None)

    def events(self, name, after):
        self.calls.append(("events", name, after))
        if not self.run or after >= self.run:
            return [], after
        payload = {"notice": "run started", "run": self.run}
        if not self.syncs[-1]:
            payload["sync"] = False
            if self.warning:
                payload["warning"] = self.warning
        row = dict(seq=self.run, run=self.run, generation=1, at="", type="runner")
        return [dict(row, payload=payload)], self.run

    def status(self, name):
        self.calls.append(("status", name))
        if not self.run:
            return dict(state="idle", conversation=self.held)
        return dict(
            state="succeeded",
            run=self.run,
            generation=1,
            conversation=self.held,
            result="Done.",
            pushed=dict(commit=self.pushed),
        )


class CloudService(FakeProjectService):
    """FakeProjectService whose ``cloud`` departments run in the cloud."""

    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.cloud = {"engineering"}

    def runs_on(self, domain_id):
        return "cloud" if domain_id in self.cloud else "local"


@pytest_asyncio.fixture
async def bridge(tmp_path, monkeypatch, file_protocol):  # noqa: F811
    monkeypatch.setattr(CloudOwner, "POLL_SECONDS", 0)
    service = CloudService(tmp_path)
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    root = service.workspace.project_root
    git(root, "remote", "add", "origin", str(origin))
    git(root, "push", "-q", "origin", "main")
    contexts, owners = [], []

    class RecordedCloudOwner(CloudOwner):
        async def execute(self, **kwargs):
            contexts.append(kwargs.get("context_packet"))
            return await super().execute(**kwargs)

    def local(*args):
        owner = FakeOwner(*args)
        owners.append(owner)
        return owner

    monkeypatch.setattr("bridge.domain_session.CloudOwner", RecordedCloudOwner)
    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", local)
    monkeypatch.setattr(
        "bridge.domain_session.load_agent",
        lambda agent: "definition" if agent == "backend-architect" else None,
    )
    coordinator = StateCoordinator(
        lambda: VolatileStateRepository(service.workspace.project_id)
    )
    await coordinator.open()
    runner, work = GitRunner(tmp_path, origin), FakeWork()
    manager = DomainManager(
        default_config(),
        service,
        state_coordinator=coordinator,
        claims=RelayClaims(work, every=0.01),
        cloud=runner,
    )
    yield SimpleNamespace(
        manager=manager,
        service=service,
        runner=runner,
        work=work,
        contexts=contexts,
        owners=owners,
        origin=origin,
    )
    await manager.shutdown()
    await coordinator.close()
    service.close()


async def send(bridge, kind, request="request", **fields):
    """One command to engineering, as the game sends it; returns the packets."""
    packets = []
    current = bridge.manager.snapshot("engineering")
    if kind == "activate_domain":
        fields.setdefault("expected_domain_revision", current["domain_revision"])
    else:
        fields.setdefault("execution_id", current["execution_id"])
        fields.setdefault("domain_session_id", current["domain_session_id"])

    async def emit(packet):
        packets.append(packet)

    command = dict(
        type=kind,
        protocol_version=2,
        request_id=request,
        domain_id="engineering",
        **fields,
    )
    if kind == "domain_query":
        command.update(agent_id="backend-architect", task=f"Build {request}")
    await bridge.manager.handle(command, context=context(request), emit=emit)
    if kind == "domain_query":
        await collect_until(None, packets)
        session = bridge.manager._current("engineering")
        async with asyncio.timeout(3):
            while session._inflight is not None or any(
                not job.done() for job in session._jobs
            ):
                await asyncio.sleep(0.001)
            await session._claim.flush()
    return packets


def errors(packets):
    return [p["error_type"] for p in packets if p["type"] == "domain_error"]


@pytest.mark.asyncio
async def test_a_refused_cloud_start_frees_the_lease_the_claim_and_the_place(bridge):
    bridge.runner.script("create", RunnerDown("no answer"))
    packets = await send(bridge, "activate_domain", "start")
    assert errors(packets) == ["cloud_unavailable"]
    assert packets[-1]["message"] == ERROR_MESSAGES["cloud_unavailable"]
    assert "release" in bridge.work.ops()
    assert bridge.service.reservation is None
    assert bridge.service.capacity is None
    assert bridge.manager.snapshot("engineering")["state"] == "inactive"
    bridge.runner.script("create")  # the runner answers again
    packets = await send(bridge, "activate_domain", "again")
    assert not errors(packets)
    assert bridge.manager.snapshot("engineering")["state"] == "active"


@pytest.mark.asyncio
async def test_a_stop_during_a_cloud_start_holds_the_lease_until_the_start_settles(
    bridge,
):
    runner, service = bridge.runner, bridge.service
    entered, release = threading.Event(), threading.Event()
    real_status = runner.status

    def status(name):
        entered.set()
        release.wait(5)
        return real_status(name)

    runner.status = status
    seen = []
    real_cleanup = service.publish_cleanup

    def publish_cleanup(lease, *, clean):
        seen.append(("cleanup", clean, release.is_set()))
        return real_cleanup(lease, clean=clean)

    service.publish_cleanup = publish_cleanup
    workspace = service.workspace
    cloud_commit(workspace.worktree_path, "ahead.txt")  # a push would carry it
    packets = []

    async def emit(packet):
        packets.append(packet)

    current = bridge.manager.snapshot("engineering")
    start = asyncio.create_task(
        bridge.manager.handle(
            dict(
                type="activate_domain",
                protocol_version=2,
                request_id="start",
                domain_id="engineering",
                expected_domain_revision=current["domain_revision"],
            ),
            context=context("start"),
            emit=emit,
        )
    )
    try:
        async with asyncio.timeout(3):
            while not entered.is_set():
                await asyncio.sleep(0.001)
        stop = asyncio.create_task(send(bridge, "deactivate_domain", "stop"))
        await asyncio.sleep(0.05)
        assert not stop.done() and seen == []  # nothing is released yet
    finally:
        release.set()
    stopped = await asyncio.wait_for(stop, 3)
    await asyncio.wait_for(start, 3)
    assert seen == [("cleanup", True, True)]
    assert [(p["type"], p.get("state")) for p in stopped] == [
        ("domain_state", "inactive")
    ]
    # The start's answer is the local owner's when a stop comes first: one
    # terminal state in all, the Stop's.
    assert errors(packets) == ["sdk_error"]
    assert [p.get("state") for p in packets if p["type"] == "domain_state"] == [
        "activating"
    ]
    assert [c[0] for c in runner.calls] == ["status"]
    assert git(bridge.origin, "branch", "--list", workspace.branch) == ""
    session = bridge.manager._current("engineering")
    assert not session._owner.healthy
    assert session._failure_outcome == "startup_failed"
    assert bridge.manager.snapshot("engineering")["state"] == "inactive"
    assert not session._lease.held


@pytest.mark.asyncio
async def test_a_cloud_run_delivers_one_domain_result_and_checkpoints_the_pushed_commit(
    bridge,
):
    await send(bridge, "activate_domain", "start")
    packets = await send(bridge, "domain_query", "first")
    results = [p for p in packets if p["type"] == "domain_result"]
    assert len(results) == 1
    assert results[0]["status"] == "success"
    workspace = bridge.service.workspace
    assert git(workspace.worktree_path, "rev-parse", "HEAD") == bridge.runner.pushed
    checkpoints = [f for op, _, f in bridge.work.calls if op == "checkpoint"]
    assert checkpoints[-1]["commit"] == bridge.runner.pushed
    assert checkpoints[-1]["text"] == "success (completed): Build first"
    # The Start set the workspace up once; a Run does not redo it.
    assert [c[0] for c in bridge.runner.calls].count("create") == 1


@pytest.mark.asyncio
async def test_a_recovery_run_after_a_412_starts_without_the_sync(bridge):
    await send(bridge, "activate_domain", "start")
    bridge.runner.diverged = True
    refused = await send(bridge, "domain_query", "first")
    results = [p for p in refused if p["type"] == "domain_result"]
    assert [(r["status"], r["reason"]) for r in results] == [
        ("error", "cloud_fast_forward_refused")
    ]
    recovered = await send(bridge, "domain_query", "rebase", recover_sync=True)
    results = [p for p in recovered if p["type"] == "domain_result"]
    assert [(r["status"], r["reason"]) for r in results] == [("success", "completed")]
    assert bridge.runner.syncs == [True, False]
    workspace = bridge.service.workspace
    assert git(workspace.worktree_path, "rev-parse", "HEAD") == bridge.runner.pushed
    # Only the Run that asks for it goes unsynced; the next one syncs again.
    bridge.runner.diverged = False
    await send(bridge, "domain_query", "after")
    assert bridge.runner.syncs == [True, False, True]


@pytest.mark.asyncio
async def test_a_recovery_run_on_a_restored_snapshot_logs_the_runners_warning(
    bridge, capsys
):
    await send(bridge, "activate_domain", "start")
    bridge.runner.diverged = True
    await send(bridge, "domain_query", "first")
    bridge.runner.warning = (
        "changes made to the clone after it was taken may be missing"
    )
    recovered = await send(bridge, "domain_query", "rebase", recover_sync=True)
    results = [p for p in recovered if p["type"] == "domain_result"]
    assert [(r["status"], r["reason"]) for r in results] == [("success", "completed")]
    lines = [line for line in capsys.readouterr().err.splitlines() if "warned" in line]
    assert len(lines) == 1
    assert (
        "bridge.cloud engineering: run start: runner warned: changes made" in lines[0]
    )


@pytest.mark.parametrize("recover_sync", [True, False])
@pytest.mark.asyncio
async def test_recover_sync_on_a_local_department_is_refused(bridge, recover_sync):
    bridge.service.cloud = set()
    await send(bridge, "activate_domain", "start")
    current = bridge.manager.snapshot("engineering")
    packets = []

    async def emit(packet):
        packets.append(packet)

    await bridge.manager.handle(
        dict(
            type="domain_query",
            protocol_version=2,
            request_id="local",
            domain_id="engineering",
            domain_session_id=current["domain_session_id"],
            execution_id=current["execution_id"],
            agent_id="backend-architect",
            task="rebase",
            recover_sync=recover_sync,
        ),
        context=context("local"),
        emit=emit,
    )
    assert [(p["type"], p.get("error_type")) for p in packets] == [
        ("domain_error", "invalid_request")
    ]
    (owner,) = bridge.owners
    assert owner.calls == []


@pytest.mark.asyncio
async def test_the_recap_goes_only_with_a_new_cloud_conversation(bridge):
    await send(bridge, "activate_domain", "start")
    runs = [await send(bridge, "domain_query", "first")]
    runs.append(await send(bridge, "domain_query", "second"))
    bridge.runner.held = None  # a new instance, started from the branch
    runs.append(await send(bridge, "domain_query", "third"))
    # Every Run succeeds, the second and third as well as the first.
    for packets in runs:
        results = [p for p in packets if p["type"] == "domain_result"]
        assert [(r["status"], r["reason"]) for r in results] == [
            ("success", "completed")
        ]
    assert len(bridge.contexts) == 3
    first, second, third = (packet.continuity for packet in bridge.contexts)
    assert first is not None
    assert second is None
    assert third is not None
    workspace = bridge.service.workspace
    assert git(workspace.worktree_path, "rev-parse", "HEAD") == bridge.runner.pushed


@pytest.mark.asyncio
async def test_a_run_whose_conversation_was_lost_at_its_start_logs_the_missing_recap(
    bridge, capsys
):
    def succeeded(packets):
        results = [p for p in packets if p["type"] == "domain_result"]
        return [(r["status"], r["reason"]) for r in results] == [
            ("success", "completed")
        ]

    await send(bridge, "activate_domain", "start")
    assert succeeded(await send(bridge, "domain_query", "first"))
    # The first Run started a new conversation, as it expected: no warning.
    assert "recap" not in capsys.readouterr().err
    bridge.runner.lose = True  # the status still names it; the start does not
    second = await send(bridge, "domain_query", "second")
    results = [p for p in second if p["type"] == "domain_result"]
    assert [(r["status"], r["reason"]) for r in results] == [("success", "completed")]
    first_packet, second_packet = bridge.contexts
    assert first_packet.continuity is not None
    assert second_packet.continuity is None
    lines = [line for line in capsys.readouterr().err.splitlines() if "recap" in line]
    assert len(lines) == 1
    assert (
        "bridge.cloud engineering: run start: the runner started a new conversation"
        in lines[0]
    )
    # The third Run resumed a conversation, as it expected: no warning.
    assert succeeded(await send(bridge, "domain_query", "third"))
    assert bridge.contexts[2].continuity is None
    assert "recap" not in capsys.readouterr().err


@pytest.mark.asyncio
async def test_a_runner_that_does_not_say_whether_it_resumed_logs_no_missing_recap(
    bridge, capsys
):
    bridge.runner.says_resumed = False  # deployed before PLZG-318
    await send(bridge, "activate_domain", "start")
    await send(bridge, "domain_query", "first")
    capsys.readouterr()
    # The status names the conversation, so the Run goes without the recap; the
    # start's answer is unknown, which is not a lost conversation.
    second = await send(bridge, "domain_query", "second")
    results = [p for p in second if p["type"] == "domain_result"]
    assert [(r["status"], r["reason"]) for r in results] == [("success", "completed")]
    assert bridge.runner.held is not None
    assert bridge.contexts[1].continuity is None
    assert "recap" not in capsys.readouterr().err


@pytest.mark.asyncio
async def test_a_local_session_still_gets_its_recap_on_the_first_run_only(bridge):
    bridge.service.cloud = set()
    await send(bridge, "activate_domain", "start")
    for request in ("first", "second", "third"):
        await send(bridge, "domain_query", request)
    (owner,) = bridge.owners
    assert [c["context_packet"].continuity is not None for c in owner.calls] == [
        True,
        False,
        False,
    ]
    assert not bridge.contexts
    assert not [c for c in bridge.runner.calls if c[0] == "status"]


@pytest.mark.asyncio
async def test_a_half_made_cloud_setting_stops_the_bridge_at_startup(
    tmp_path, monkeypatch, capsys
):
    from bridge import server as server_module

    for name in ("RELAY_WORK_REPO", "PR_GATE_RELAY_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLOUD_RUNNER_SECRET_FILE", str(tmp_path / "missing"))
    settings = replace(
        default_config(),
        cloud_domains=frozenset({"core"}),
        cloud_runner_url="https://runner.example",
    )
    monkeypatch.setattr(server_module, "load_config", MagicMock(return_value=settings))
    server = MagicMock()
    monkeypatch.setattr(server_module, "BridgeServer", server)
    with pytest.raises(SystemExit) as error:
        await server_module.serve()
    assert error.value.code == 2
    server.assert_not_called()
    err = capsys.readouterr().err
    assert "Bridge configuration error" in err and "secret file" in err


@pytest.mark.asyncio
async def test_a_local_start_is_refused_until_the_last_cloud_run_is_back(
    bridge, capsys
):
    await send(bridge, "activate_domain", "start")
    workspace = bridge.service.workspace
    # The bridge died mid-run: the note says the cloud may be ahead.
    mark_cloud(workspace, unsynced=True)
    await send(bridge, "deactivate_domain", "stop")
    assert bridge.manager.snapshot("engineering")["state"] == "inactive"
    bridge.service.cloud = set()  # CLOUD_DOMAINS is empty now
    before = len(bridge.work.calls)
    packets = await send(bridge, "activate_domain", "local")
    assert errors(packets) == ["cloud_switch_refused"]
    assert packets[-1]["message"] == ERROR_MESSAGES["cloud_switch_refused"]
    err = capsys.readouterr().err.splitlines()
    lines = [line for line in err if "bridge.cloud" in line]
    assert len(lines) == 1
    assert "engineering: switch to local: sync failed: unsynced: " in lines[0]
    assert "claim" not in [op for op, _, _ in bridge.work.calls[before:]]
    # The error packet can go out before the failed start's cleanup ends.
    async with asyncio.timeout(3):
        while not (bridge.service.reservation is None is bridge.service.capacity):
            await asyncio.sleep(0.001)
    assert not bridge.owners
    note = workspace.common_git_dir / "plaza/cloud" / "engineering.json"
    assert note.exists()
    mark_cloud(workspace, unsynced=False)
    packets = await send(bridge, "activate_domain", "back")
    assert not errors(packets)
    assert bridge.manager.snapshot("engineering")["state"] == "active"
    assert "runs_on" not in bridge.manager.snapshot("engineering")
    assert not note.exists()


@pytest.mark.asyncio
async def test_a_department_never_in_the_cloud_starts_with_no_switch_check(
    bridge, monkeypatch
):
    def refuse(*args, **kwargs):
        raise AssertionError("no git for a department with no cloud note")

    monkeypatch.setattr("bridge.cloud_git.git_without_filters", refuse)
    bridge.service.cloud = set()
    packets = await send(bridge, "activate_domain", "start")
    assert not errors(packets)
    assert bridge.manager.snapshot("engineering")["state"] == "active"


@pytest.mark.asyncio
async def test_a_bad_runner_url_stops_the_bridge_with_no_cloud_department(
    monkeypatch, capsys
):
    from bridge import server as server_module

    for name in ("RELAY_WORK_REPO", "PR_GATE_RELAY_URL"):
        monkeypatch.delenv(name, raising=False)
    settings = replace(default_config(), cloud_runner_url="ftp://runner.example")
    monkeypatch.setattr(server_module, "load_config", MagicMock(return_value=settings))
    server = MagicMock()
    monkeypatch.setattr(server_module, "BridgeServer", server)
    with pytest.raises(SystemExit) as error:
        await server_module.serve()
    assert error.value.code == 2
    server.assert_not_called()
    err = capsys.readouterr().err
    assert "Bridge configuration error" in err and "CLOUD_RUNNER_URL" in err


@pytest.mark.asyncio
async def test_the_recorder_redacts_the_caller_secret(tmp_path, monkeypatch):
    from bridge import server as server_module
    from bridge.tests.test_cloud_runner import SECRET, secret_file

    for name in ("RELAY_WORK_REPO", "PR_GATE_RELAY_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLOUD_RUNNER_SECRET_FILE", str(secret_file(tmp_path)))
    settings = replace(
        default_config(),
        cloud_domains=frozenset({"core"}),
        cloud_runner_url="https://runner.example",
    )
    monkeypatch.setattr(server_module, "load_config", MagicMock(return_value=settings))

    class Built(Exception):
        pass

    recorder = MagicMock(side_effect=Built)
    monkeypatch.setattr(server_module, "BridgeRecorder", recorder)
    with pytest.raises(Built):
        await server_module.serve()
    assert SECRET in recorder.call_args.kwargs["redactions"]


@pytest.mark.asyncio
async def test_the_switch_check_is_owned_io(tmp_path, monkeypatch):
    from bridge import domain_session

    service = await _service(tmp_path, monkeypatch, cloud_domains=frozenset())
    real, called = domain_session.owned_io, []

    async def recording(function, *args, **kwargs):
        called.append(getattr(function, "__name__", ""))
        return await real(function, *args, **kwargs)

    monkeypatch.setattr(domain_session, "owned_io", recording)
    session = _session(service, "design", "first")
    await session.start()
    assert session.snapshot()["state"] == "active"
    assert "check_switch_to_local" in called
    await _close(service, session)


@pytest.mark.asyncio
async def test_a_cloud_department_with_no_runner_is_refused_at_start(
    tmp_path, monkeypatch
):
    service = await _service(tmp_path, monkeypatch, cloud_domains=frozenset({"core"}))
    session = _session(service, "core", "first", cloud=None)
    with pytest.raises(DomainCommandError) as error:
        await session.start()
    assert error.value.code == "cloud_unavailable"
    assert service.capacity_snapshot("core")["available"]
    assert session.snapshot()["state"] == "inactive"
    await _close(service, session)


def _hold(runner, stop_fault=None):
    """The runner keeps the Run going until it is told to stop."""
    held = {"stopped": False}
    real_status = runner.status

    def status(name):
        if runner.run and not held["stopped"]:
            runner.calls.append(("status", name))
            return dict(
                state="running", run=runner.run, generation=1, conversation=runner.held
            )
        answer = real_status(name)
        return dict(answer, state="stopped") if runner.run else answer

    def stop(name):
        runner.calls.append(("stop", name))
        if stop_fault is not None:
            raise stop_fault
        held["stopped"] = True
        return dict(state="stopped")

    runner.status, runner.stop = status, stop


async def _run_then_stop(bridge):
    packets = []
    current = bridge.manager.snapshot("engineering")

    async def emit(packet):
        packets.append(packet)

    run = asyncio.create_task(
        bridge.manager.handle(
            dict(
                type="domain_query",
                protocol_version=2,
                request_id="first",
                domain_id="engineering",
                execution_id=current["execution_id"],
                domain_session_id=current["domain_session_id"],
                agent_id="backend-architect",
                task="Build first",
            ),
            context=context("first"),
            emit=emit,
        )
    )
    async with asyncio.timeout(5):
        while "start_run" not in [c[0] for c in bridge.runner.calls]:
            await asyncio.sleep(0.005)
    stopped = await send(bridge, "deactivate_domain", "stop")
    await asyncio.wait_for(run, 5)
    return packets, stopped


def _results(packets):
    return [(p["status"], p["reason"]) for p in packets if p["type"] == "domain_result"]


@pytest.mark.asyncio
async def test_a_stop_during_a_cloud_run_stops_it_cleanly(bridge, monkeypatch):
    from bridge import cloud_owner

    forwards = []
    real = cloud_owner.fast_forward_to

    def counting(workspace, commit):
        forwards.append(commit)
        return real(workspace, commit)

    monkeypatch.setattr(cloud_owner, "fast_forward_to", counting)
    _hold(bridge.runner)
    await send(bridge, "activate_domain", "start")
    forwards.clear()  # the Start's own sync is not the Run's
    packets, stopped = await _run_then_stop(bridge)
    assert _results(packets) == [("cancelled", "stopped")]
    assert [(p["type"], p.get("state")) for p in stopped] == [
        ("domain_state", "inactive")
    ]
    assert forwards == [bridge.runner.pushed]
    workspace = bridge.service.workspace
    assert git(workspace.worktree_path, "rev-parse", "HEAD") == bridge.runner.pushed
    assert bridge.service.capacity is None and bridge.service.reservation is None
    note = workspace.common_git_dir / "plaza/cloud" / "engineering.json"
    assert json.loads(note.read_text()) == {"unsynced": False}


@pytest.mark.asyncio
async def test_a_refused_stop_during_a_cloud_run_is_cleanup_failed(bridge, capsys):
    _hold(bridge.runner, stop_fault=RunnerDown("no answer"))
    await send(bridge, "activate_domain", "start")
    packets, stopped = await _run_then_stop(bridge)
    assert _results(packets) == [("cancelled", "stopped")]
    assert [(p["type"], p.get("state")) for p in stopped] == [
        ("domain_state", "cleanup_failed")
    ]
    assert bridge.manager.snapshot("engineering")["state"] == "cleanup_failed"
    assert bridge.service.capacity is not None  # the place is kept
    note = bridge.service.workspace.common_git_dir / "plaza/cloud/engineering.json"
    assert json.loads(note.read_text()) == {"unsynced": True}
    assert "engineering: stop: unclean: " in capsys.readouterr().err

    def stops():
        return [c for c in bridge.runner.calls if c[0] == "stop"]

    # A run may still be going: a later Stop asks again, and stays unclean
    # while the runner does not answer.
    asked = len(stops())
    await send(bridge, "deactivate_domain", "stop")
    assert bridge.manager.snapshot("engineering")["state"] == "cleanup_failed"
    assert len(stops()) == asked + 1
    assert bridge.service.capacity is not None
    assert "engineering: stop: unclean: " in capsys.readouterr().err

    # The runner answers: the next Stop is clean and the place is given back.
    def stop(name):
        bridge.runner.calls.append(("stop", name))
        return dict(state="stopped")

    bridge.runner.stop = stop
    await send(bridge, "deactivate_domain", "stop")
    assert bridge.manager.snapshot("engineering")["state"] == "inactive"
    assert len(stops()) == asked + 2
    assert bridge.service.capacity is None and bridge.service.reservation is None


class _RefusingOwner(FakeOwner):
    async def start(self):
        raise CloudStartRefused("cloud_unavailable")


@pytest.mark.asyncio
async def test_a_refused_cloud_start_gives_its_place_back_to_the_cloud_pool(
    tmp_path, monkeypatch
):
    service = await _service(
        tmp_path,
        monkeypatch,
        cloud_domains=frozenset({"core", "engineering"}),
        cloud_domain_limit=1,
    )
    monkeypatch.setattr("bridge.domain_session.CloudOwner", _RefusingOwner)
    core = _session(service, "core", "first")
    with pytest.raises(DomainCommandError) as error:
        await core.start()
    assert error.value.code == "cloud_unavailable"
    assert core.snapshot()["state"] == "inactive"
    assert not core._lease.held
    assert service.capacity_snapshot("engineering") == dict(
        limit=1, available=True, domain_id=None, domain_session_id=None, pool="cloud"
    )
    monkeypatch.setattr("bridge.domain_session.CloudOwner", FakeOwner)
    engineering = _session(service, "engineering", "second")
    await engineering.start()
    assert engineering.snapshot()["state"] == "active"
    await _close(service, core, engineering)
