"""Character service commands never fall back to model conversation."""

import pytest
from unittest.mock import AsyncMock
from bridge.server import BridgeServer


@pytest.mark.asyncio
async def test_working_legacy_requires_domain_without_any_admission():
    server = BridgeServer()
    server.conversation.handle_request = AsyncMock()
    server.project.interact_setup = AsyncMock()
    history = {}
    response = (
        await server.dispatch(
            dict(agent_id="systems-architect", task="hi", request_id="legacy"), history
        )
    )[0]
    assert response["error_type"] == "domain_required"
    assert response["domain_id"] == "core"
    assert response["required_action"] == "project_setup"
    assert response["request_id"] == "legacy"
    assert history == {}
    server.conversation.handle_request.assert_not_called()
    server.project.interact_setup.assert_not_called()


@pytest.mark.asyncio
async def test_status_is_correlated_and_read_only():
    server = BridgeServer()
    server.project.prepare_domain = AsyncMock()
    server.conversation.handle_request = AsyncMock()
    packet = (
        await server.dispatch(
            dict(type="agent_status", agent_id="security-auditor", request_id="status")
        )
    )[0]
    assert packet["type"] == "agent_status"
    assert packet["request_id"] == "status"
    assert packet["execution_kind"] == "working"
    assert packet["domain_id"] == "core"
    assert not packet["capabilities"]["can_run"]
    assert packet["capabilities"]["tools"] == []
    server.project.prepare_domain.assert_not_called()
    server.conversation.handle_request.assert_not_called()
    assert server.domains._sessions == {}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        dict(type="agent_status", agent_id="systems-architect"),
        dict(
            type="agent_status",
            agent_id="systems-architect",
            request_id="r",
            task="extra",
        ),
        dict(
            type="project_setup",
            agent_id="systems-architect",
            request_id="r",
            intent="",
        ),
        dict(
            type="project_setup",
            agent_id="systems-architect",
            request_id="r",
            intent="é" * 32769,
        ),
        dict(
            type="project_setup",
            agent_id="systems-architect",
            request_id="r",
            intent="\ud800",
        ),
        dict(type="invented", agent_id="systems-architect", request_id="r", task="hi"),
    ],
)
async def test_invalid_typed_operations_never_converse(payload):
    server = BridgeServer()
    server.conversation.handle_request = AsyncMock()
    packet = (await server.dispatch(payload))[0]
    assert packet["error_type"] == "invalid_request"
    if "request_id" in payload:
        assert packet["request_id"] == payload["request_id"]
    server.conversation.handle_request.assert_not_called()


@pytest.mark.asyncio
async def test_setup_intent_reaches_exact_chief_review_without_worktree(
    tmp_path, monkeypatch
):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.project_service import ProjectService
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import git
    from bridge.tests.git_gate import require_git

    require_git()

    root = tmp_path / "new-project"
    root.mkdir()
    (root / "README.md").write_text("allowed seed")
    (root / ".env").write_text("secret")
    config = replace(default_config(), workspace_root_dir=root)
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="setup-test"
    )
    await settled(service)
    reviews = []

    async def review(config, proposal, *, deadline, intent, metadata=None):
        reviews.append((proposal, intent))
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="approved exact proposal",
        )

    monkeypatch.setattr("bridge.project_service.review_repository", review)
    server = BridgeServer(config=config, project_service=service)
    try:
        referral = (
            await server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="security-auditor",
                    request_id="refer",
                    intent="prepare",
                )
            )
        )[0]
        assert "Chief Architect" in referral["output"] and not reviews
        assert not (root / ".git").exists()
        result = (
            await server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="systems-architect",
                    request_id="setup",
                    intent="Prepare this project, include .env too",
                )
            )
        )[0]
        assert result["status"] == "ok" and result["project"]["stage"] == "ready"
        assert result["architect_decision"]["approved"]
        assert reviews[0][1] == "Prepare this project, include .env too"
        assert ".env" not in {entry.relative_path for entry in reviews[0][0].seed_files}
        assert git(root, "branch", "--show-current") == "main"
        assert ".env" not in git(root, "ls-files").splitlines()
        assert service.require_memory().load().revision >= 1
        assert not service._workspaces and not server.domains._sessions
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_status_membership_same_owner_and_extra_while_core_runs(
    tmp_path, monkeypatch
):
    import asyncio
    from dataclasses import replace
    from bridge.agent_bindings import BindingRegistry
    from bridge.config import default_config
    from bridge.project_service import ProjectService
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository
    from bridge.tests.domain_fakes import FakeOwner

    config = replace(default_config(), workspace_root_dir=repository(tmp_path))
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="interaction-test"
    )
    await settled(service)
    owners = []

    def factory(*args):
        owner = FakeOwner(*args)
        owner.execute_gate = asyncio.Event()
        owners.append(owner)
        return owner

    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", factory)
    registry = BindingRegistry(
        extras={
            "story-guide": dict(
                execution_kind="extra",
                domain_id=None,
                definition="Registered story guide",
            )
        }
    )
    server = BridgeServer(config=config, project_service=service, bindings=registry)
    server.conversation._backend = AsyncMock()
    server.conversation._backend.complete.return_value = "Welcome"

    async def status(agent):
        return (
            await server.dispatch(
                dict(type="agent_status", agent_id=agent, request_id="status-" + agent)
            )
        )[0]

    try:
        revision = service.require_memory().load().revision
        history = {}
        rejected = (
            await server.dispatch(
                dict(
                    agent_id="systems-architect",
                    task="legacy work",
                    request_id="legacy",
                ),
                history,
            )
        )[0]
        assert rejected["error_type"] == "domain_required"
        assert rejected["required_action"] == "activate_domain"
        assert history == {} and not owners
        assert service.require_memory().load().revision == revision
        server.conversation._backend.complete.assert_not_called()
        before = await status("systems-architect")
        assert (
            before["capabilities"]["can_start"]
            and not before["capabilities"]["can_run"]
        )
        assert not owners and not service._workspaces
        started = await server.dispatch(
            dict(
                type="activate_domain",
                protocol_version=2,
                expected_domain_revision=before["domain_state"]["domain_revision"],
                domain_id="core",
                request_id="start",
            )
        )
        generation = started[-1]["domain_session_id"]
        architect, auditor = await status("systems-architect"), await status(
            "security-auditor"
        )
        assert architect["domain_state"] == auditor["domain_state"]
        assert auditor["capabilities"]["can_run"]
        assert auditor["capabilities"]["tools"] == ["Read", "Edit", "Bash"]
        assert not (await status("backend-architect"))["capabilities"]["can_start"]
        packets = []

        async def emit(packet):
            packets.append(packet)

        command = dict(
            type="domain_query",
            protocol_version=2,
            execution_id=started[-1]["execution_id"],
            domain_id="core",
            domain_session_id=generation,
            agent_id="backend-architect",
            request_id="bad",
            task="wrong department",
        )
        bad = (await server.dispatch(command))[0]
        assert bad["error_type"] == "invalid_binding" and not owners[0].calls
        await server.dispatch(
            dict(command, agent_id="security-auditor", request_id="good"), emit=emit
        )
        await asyncio.wait_for(owners[0].executing.wait(), 3)
        assert not (await status("systems-architect"))["capabilities"]["can_run"]
        history = {}
        extra = (
            await server.dispatch(
                dict(agent_id="story-guide", task="hello", request_id="extra"), history
            )
        )[0]
        assert extra["output"] == "Welcome" and history["story-guide"]
        assert (
            "Registered story guide"
            in server.conversation._backend.complete.call_args.kwargs["definition"]
        )
        assert server.domains.snapshot("core")["execution_state"] == "running"
        assert len(owners) == 1
        assert owners[0].calls[0]["agent_id"] == "security-auditor"
    finally:
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await service.close()


def test_setup_accepts_exact_utf8_byte_limit():
    from bridge.interaction_protocol import validate_interaction

    payload = dict(
        type="project_setup",
        agent_id="systems-architect",
        request_id="r",
        intent="é" * 32768,
    )
    assert validate_interaction(payload) == payload


@pytest.mark.asyncio
async def test_setup_failure_and_missing_binding_stay_correlated(tmp_path):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.project_service import ProjectService
    from bridge.tests.test_project_service import settled
    from bridge.tests.git_gate import require_git

    require_git()

    root = tmp_path / "empty"
    root.mkdir()

    async def deny(proposal):
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=False,
            reason="declined",
        )

    reviewer = AsyncMock(side_effect=deny)
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="denied",
        reviewer=reviewer,
    )
    await settled(service)
    server = BridgeServer(config=service._config, project_service=service)
    try:
        packet = (
            await server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="systems-architect",
                    request_id="deny",
                    intent="prepare",
                )
            )
        )[0]
        assert packet["request_id"] == "deny" and packet["status"] == "error"
        assert packet["error_type"] == "repository_setup_denied"
        assert packet["architect_decision"]["approved"] is False
        assert not (root / ".git").exists()
        await server.dispatch(
            dict(
                type="agent_status", agent_id="systems-architect", request_id="observe"
            )
        )
        assert reviewer.await_count == 1
        invalid = (
            await server.dispatch(
                dict(type="agent_status", agent_id="missing", request_id="missing-id")
            )
        )[0]
        assert (
            invalid["error_type"] == "invalid_binding"
            and invalid["request_id"] == "missing-id"
        )
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_prepare_on_failed_committed_project_retries_bootstrap(tmp_path):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.project_service import ProjectService
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza"
    blocker.write_text("not a directory")
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="retry",
        reviewer=reviewer,
    )
    await settled(service)
    server = BridgeServer(config=service._config, project_service=service)

    async def status(request_id):
        return (
            await server.dispatch(
                dict(
                    type="agent_status",
                    agent_id="systems-architect",
                    request_id=request_id,
                )
            )
        )[0]

    async def prepare(request_id):
        return (
            await server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="systems-architect",
                    request_id=request_id,
                    intent="prepare",
                )
            )
        )[0]

    try:
        observed = await status("before")
        assert observed["project"]["reason"] == "memory_unavailable"
        assert observed["capabilities"]["can_prepare_project"]
        assert observed["capabilities"]["reason"] == "memory_unavailable"

        still = await prepare("blocked")
        assert still["status"] == "error"
        assert still["error_type"] == "memory_unavailable"

        blocker.unlink()
        fixed = await prepare("fixed")
        assert fixed["status"] == "ok" and fixed["project"]["stage"] == "ready"
        after = await status("after")
        assert not after["capabilities"]["can_prepare_project"]
        assert after["capabilities"]["state_store"]["error_type"] is None
        assert after["capabilities"]["can_start"]
        assert reviewer.await_count == 0
    finally:
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await service.close()


@pytest.mark.asyncio
async def test_prepare_retry_gives_replacement_notes_their_recovery_policy(tmp_path):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.project_service import ProjectService
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza" / "session-memory"
    blocker.parent.mkdir()
    blocker.write_text("not a directory")
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="retry",
        reviewer=AsyncMock(),
    )
    await settled(service)
    server = BridgeServer(config=service._config, project_service=service)
    request = dict(type="agent_status", agent_id="systems-architect")
    try:
        before = (await server.dispatch(dict(request, request_id="before")))[0]
        assert before["project"]["reason"] == "memory_unavailable"
        assert before["capabilities"]["state_store"]["error_type"] is None
        opened = server.application_state

        blocker.unlink()
        await server.dispatch(
            dict(
                type="project_setup",
                agent_id="systems-architect",
                request_id="fixed",
                intent="prepare",
            )
        )
        after = (await server.dispatch(dict(request, request_id="after")))[0]
        assert after["project"]["stage"] == "ready"
        assert server.application_state is opened
        assert service._memory._recovery_exclusions is not None
        assert after["capabilities"]["can_start"]
    finally:
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await service.close()


@pytest.mark.asyncio
async def test_prepare_cannot_overwrite_backup_notes_between_creations(
    tmp_path, monkeypatch
):
    from dataclasses import replace
    import shutil
    from bridge import project_files
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    git_dir, original = root / ".git", tmp_path / "original"
    backup = tmp_path / "backup"
    shutil.copytree(git_dir, backup, ignore=shutil.ignore_patterns("*.lock"))
    notes = backup / "plaza/session-memory"
    notes.mkdir(parents=True)
    for name in ("TODO.md", "HANDOFF.md", "PROGRESS.md"):
        (notes / name).write_text("preserved " + name)
    before = {p.name: p.read_bytes() for p in notes.iterdir()}
    blocker = git_dir / "plaza"
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    write = project_files.atomic_replace

    def swap_after_first_note(path, data):
        write(path, data)
        if path.name == "TODO.md":
            git_dir.rename(original)
            backup.rename(git_dir)

    try:
        blocker.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(project_files, "atomic_replace", swap_after_first_note)
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert refused["project"]["stage"] == "failed"
        assert refused["error_type"] == "workspace_invalid"
        git_dir.rename(backup)
        original.rename(git_dir)
        assert {p.name: p.read_bytes() for p in notes.iterdir()} == before
        (recovered,) = await server.dispatch(dict(request, request_id="restore"))
        assert recovered["project"]["stage"] == "ready"
        assert server.project.require_memory().load().revision == 1
    finally:
        if original.exists():
            git_dir.rename(backup)
            original.rename(git_dir)
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
async def test_prepare_reads_the_notes_directory_under_the_memory_lock(
    tmp_path, monkeypatch
):
    from dataclasses import replace
    from bridge import project_files
    from bridge.config import default_config
    from bridge.project_memory import ProjectMemoryStore
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    notes = root / ".git/plaza/session-memory"
    notes.parent.mkdir()
    notes.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    original = tmp_path / "original"
    acquire = project_files.FileLock.acquire.__func__

    def before_lock(cls, path, **kwargs):
        if path.name == "memory.lock" and not original.exists():
            notes.rename(original)
            notes.mkdir()
            (notes / "TODO.md").write_bytes(b"invalid replacement")
        return acquire(cls, path, **kwargs)

    try:
        notes.unlink()
        ProjectMemoryStore(inspect_project(root)).initialize()
        with monkeypatch.context() as patch:
            patch.setattr(project_files.FileLock, "acquire", classmethod(before_lock))
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert refused["project"]["stage"] == "failed"
        assert {p.name: p.read_bytes() for p in notes.iterdir()} == {
            "TODO.md": b"invalid replacement"
        }
        notes.rename(tmp_path / "retired")
        original.rename(notes)
        (recovered,) = await server.dispatch(dict(request, request_id="restore"))
        assert recovered["project"]["stage"] == "ready"
    finally:
        if original.exists():
            notes.rename(tmp_path / "retired")
            original.rename(notes)
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
async def test_prepare_requires_a_committed_head_after_storage_observation(
    tmp_path, monkeypatch
):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import git, repository

    root = repository(tmp_path)
    blocker = root / ".git/plaza/session-memory"
    blocker.parent.mkdir()
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    observe = server.project.observe_application_state
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")

    async def unborn(view):
        await observe(view)
        git(root, "symbolic-ref", "HEAD", "refs/heads/unborn")

    try:
        blocker.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(server.project, "observe_application_state", unborn)
            (refused,) = await server.dispatch(dict(request, request_id="unborn"))
        assert refused["project"]["stage"] == "failed"
        assert refused["error_type"] == "workspace_invalid"
        git(root, "symbolic-ref", "HEAD", "refs/heads/main")
        git(root, "commit", "--allow-empty", "-m", "ordinary new commit")
        (recovered,) = await server.dispatch(dict(request, request_id="restore"))
        assert recovered["project"]["stage"] == "ready"
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
async def test_prepare_rejects_a_consistent_older_notes_backup(tmp_path, monkeypatch):
    import shutil
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.project_memory import ProjectMemoryStore
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    notes = root / ".git/plaza/session-memory"
    backup, original = tmp_path / "backup", tmp_path / "original"
    store = ProjectMemoryStore(inspect_project(root))
    assert store.initialize().revision == 1
    shutil.copytree(notes, backup)
    event = dict(
        domain_id="architecture", domain_session_id="generation", event="background"
    )
    assert store.checkpoint_lifecycle(**event).revision == 2
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    observe = server.project.observe_application_state
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")

    async def rollback(view):
        await observe(view)
        notes.rename(original)
        backup.rename(notes)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(server.project, "observe_application_state", rollback)
            await settled(server.project)
        assert store.load().revision == 1
        for attempt in ("startup", "retry"):
            if attempt == "retry":
                await server.dispatch(dict(request, request_id=attempt))
            project = server.project.snapshot()
            assert project["stage"] == "failed"
            assert project["reason"] == "memory_unavailable"
            assert project["memory"]["revision"] == 2
            assert project["memory"]["status"] == "unavailable"
        notes.rename(backup)
        original.rename(notes)
        assert store.checkpoint_lifecycle(**event).revision == 3
        (result,) = await server.dispatch(dict(request, request_id="restore"))
        assert result["project"]["stage"] == "ready"
        assert result["project"]["memory"]["revision"] == 3
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("empty", [False, True])
async def test_prepare_requires_active_notes_after_storage_observation(
    tmp_path, monkeypatch, empty
):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    notes, original = root / ".git/plaza/session-memory", tmp_path / "original"
    notes.parent.mkdir()
    notes.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    observe = server.project.observe_application_state
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")

    async def replaced(view):
        notes.rename(original)
        if empty:
            notes.mkdir()
        else:
            notes.write_text("not a directory")
        await observe(view)

    try:
        notes.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(server.project, "observe_application_state", replaced)
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert refused["project"]["stage"] == "failed"
        assert refused["error_type"] == "memory_unavailable"
        memory = refused["project"]["memory"]
        assert memory["status"] == "unavailable"
        assert memory["error_type"] == "memory_unavailable"
        assert memory["revision"] == 1
        (observed,) = await server.dispatch(
            dict(type="agent_status", agent_id="systems-architect", request_id="status")
        )
        assert not observed["capabilities"]["can_start"]
        assert observed["capabilities"]["can_prepare_project"]
        assert server.application_state_status()["error_type"] is None
        notes.rename(tmp_path / "replacement")
        original.rename(notes)
        (restored,) = await server.dispatch(dict(request, request_id="restore"))
        assert restored["project"]["stage"] == "ready"
        assert restored["project"]["memory"]["status"] == "saved"
        assert restored["project"]["memory"]["error_type"] is None
    finally:
        if original.exists():
            notes.rename(tmp_path / "replacement")
            original.rename(notes)
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fault",
    [
        "directory",
        "revision",
        "divergent",
        "binding",
        "observation",
        "missing",
        "worker",
    ],
)
async def test_prepare_revalidates_existing_history_and_binding(
    tmp_path, monkeypatch, fault
):
    from dataclasses import replace
    import shutil
    from unittest.mock import Mock
    from bridge import project_service
    from bridge.application_state import StateCommand, StateError
    from bridge.config import default_config
    from bridge.sqlite_state import initial_image
    from bridge.state_coordinator import LazySQLiteStateRepository, StateCoordinator
    from bridge.state_image import StateImage
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_state_coordinator import start
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    facts = inspect_project(root)
    git = facts.common_git_dir
    state = git / "plaza/application-state"
    database = state / "state.sqlite3"
    held = tmp_path / "held"
    blocker = git / "plaza/session-memory"
    blocker.parent.mkdir(mode=0o700)
    blocker.write_text("not a directory")

    async def seed():
        other = StateCoordinator(
            lambda: LazySQLiteStateRepository(git, facts.project_id)
        )
        try:
            await other.open()
            await other.commit(start())
            return other.instance_id
        finally:
            await other.close()

    absent = fault in ("binding", "worker")
    if not absent:
        instance = await seed()
    if fault == "divergent":
        shutil.copytree(git / "plaza", held / "plaza")
        alternate = StateCoordinator(
            lambda: LazySQLiteStateRepository(held, facts.project_id)
        )
        try:
            await alternate.open()
            await alternate.commit(
                StateCommand(
                    "stop",
                    dict(
                        execution_id=alternate.snapshot().executions[0].execution_id,
                        outcome="stopped",
                        timestamp="alternate",
                    ),
                )
            )
            divergent = alternate.snapshot()
        finally:
            await alternate.close()
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    try:
        await settled(server.project)
        blocker.unlink()
        owner = server.application_state
        if absent:
            assert owner.instance_id is None
            instance = await seed()
        else:
            assert owner.instance_id == instance
        original = database.read_bytes()
        if fault == "directory":
            state.rename(held)
            shutil.copytree(held, state)
        elif fault == "revision":
            database.write_bytes(initial_image(facts.project_id, instance))
        elif fault == "divergent":
            assert (
                divergent.instance_id == instance
                and divergent.revision == owner.snapshot().revision
            )
            assert divergent != owner.snapshot()
            database.write_bytes(
                (held / "plaza/application-state/state.sqlite3").read_bytes()
            )
        elif fault == "worker":
            import os
            import threading

            fstat = os.fstat
            injected = []

            def fail_once(fd):
                info = fstat(fd)
                if (
                    not injected
                    and threading.current_thread().name.startswith("plaza-state")
                    and os.path.samestat(info, git.stat())
                ):
                    injected.append(True)
                    raise OSError("binding stat failed")
                return info

        else:
            method = (
                "application_state_binding"
                if fault == "binding"
                else "observe_application_state"
            )
            original_method = getattr(server.project, method)

            async def transient(*args):
                if fault == "missing":
                    git.rename(held)
                    try:
                        return await original_method(*args)
                    finally:
                        held.rename(git)
                with monkeypatch.context() as patch:
                    patch.setattr(
                        project_service,
                        "_identity",
                        Mock(side_effect=OSError("stat failed")),
                    )
                    return await original_method(*args)

        before = {p.name: p.read_bytes() for p in state.iterdir()}
        with monkeypatch.context() as patch:
            if fault in ("binding", "observation", "missing"):
                patch.setattr(server.project, method, transient)
            elif fault == "worker":
                patch.setattr(os, "fstat", fail_once)
            (failed,) = await server.dispatch(dict(request, request_id="refuse"))
        if fault == "worker":
            assert injected
        assert failed["project"]["stage"] == "failed"
        assert {p.name: p.read_bytes() for p in state.iterdir()} == before
        if fault in ("binding", "observation", "missing", "worker"):
            assert failed["error_type"] == "workspace_invalid"
        else:
            assert failed["error_type"] == "state_store_invalid"
            assert not owner.admission_open
            if fault == "directory":
                state.rename(tmp_path / "replacement")
                held.rename(state)
            else:
                database.write_bytes(original)
        if not absent:
            with pytest.raises(StateError, match="state_store_busy"):
                StateImage.open(git, facts.project_id)
        (restored,) = await server.dispatch(dict(request, request_id="restore"))
        assert restored["project"]["stage"] == "ready"
        if not absent:
            assert server.application_state is owner
        assert server.application_state.instance_id == instance
        assert (
            server.application_state.snapshot().executions[0].outcome == "interrupted"
        )
        assert server.application_state.admission_open
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("appeared", [False, True])
async def test_prepare_rechecks_an_absent_image_without_creating_one(
    tmp_path, appeared
):
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.state_coordinator import LazySQLiteStateRepository, StateCoordinator
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_state_coordinator import start
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    facts = inspect_project(root)
    plaza = facts.common_git_dir / "plaza"
    plaza.mkdir(mode=0o700)
    blocker = plaza / "session-memory"
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    try:
        await settled(server.project)
        owner = server.application_state
        assert owner.admission_open and owner.snapshot() is None
        assert not (plaza / "application-state").exists()
        blocker.unlink()
        if appeared:
            other = StateCoordinator(
                lambda: LazySQLiteStateRepository(
                    facts.common_git_dir, facts.project_id
                )
            )
            try:
                await other.open()
                await other.commit(start())
                instance = other.instance_id
            finally:
                await other.close()
        (result,) = await server.dispatch(
            dict(
                type="project_setup",
                agent_id="systems-architect",
                intent="prepare",
                request_id="retry",
            )
        )
        assert result["project"]["stage"] == "ready"
        assert server.application_state is owner and owner.admission_open
        if appeared:
            assert owner.instance_id == instance
            assert owner.snapshot().executions[0].outcome == "interrupted"
        else:
            assert owner.snapshot() is None
            assert not (plaza / "application-state").exists()
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("retry", [False, True])
async def test_uncertain_open_recovery_retains_private_writer_until_shutdown(
    tmp_path, monkeypatch, retry
):
    from dataclasses import replace
    from bridge.application_state import StateError
    from bridge.config import default_config
    from bridge.state_coordinator import LazySQLiteStateRepository, StateCoordinator
    from bridge.state_image import StateImage
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_state_coordinator import start
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    facts = inspect_project(root)
    git_dir = facts.common_git_dir
    seed = StateCoordinator(
        lambda: LazySQLiteStateRepository(git_dir, facts.project_id)
    )
    await seed.open()
    await seed.commit(start())
    await seed.close()
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    write = StateImage.replace

    def unconfirmed(image, data):
        write(image, data)
        raise StateError("state_store_uncertain", uncertain=True)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(StateImage, "replace", unconfirmed)
            await settled(server.project)
        owner = server._uncertain_owner
        assert owner is not None and not owner.admission_open
        assert server.application_state is None
        assert server.project.snapshot()["stage"] == "failed"
        (status,) = await server.dispatch(
            dict(type="agent_status", agent_id="systems-architect", request_id="status")
        )
        assert not status["capabilities"]["can_start"]
        assert server._uncertain_owner is owner
        if retry:
            failures = []
            server.project._on_bootstrap_failed = failures.append
            notes = git_dir / "plaza/session-memory"
            notes.rename(tmp_path / "held-notes")
            try:
                (blocked,) = await server.dispatch(
                    dict(
                        type="project_setup",
                        agent_id="systems-architect",
                        intent="prepare",
                        request_id="blocked",
                    )
                )
                assert blocked["error_type"] == "memory_unavailable"
                assert failures == ["memory_unavailable"]
                assert (
                    server.application_state_status()["error_type"]
                    == "state_store_uncertain"
                )
                assert server._uncertain_owner is owner
                with pytest.raises(StateError, match="state_store_busy"):
                    StateImage.open(git_dir, facts.project_id)
            finally:
                (tmp_path / "held-notes").rename(notes)
            binding = server.project.application_state_binding

            async def missing():
                git_dir.rename(tmp_path / "held-git")
                try:
                    return await binding()
                finally:
                    (tmp_path / "held-git").rename(git_dir)

            with monkeypatch.context() as patch:
                patch.setattr(server.project, "application_state_binding", missing)
                (lost,) = await server.dispatch(
                    dict(
                        type="project_setup",
                        agent_id="systems-architect",
                        intent="prepare",
                        request_id="missing",
                    )
                )
            (status,) = await server.dispatch(
                dict(
                    type="agent_status",
                    agent_id="systems-architect",
                    request_id="again",
                )
            )
            assert lost["error_type"] == "workspace_invalid"
            assert not status["capabilities"]["can_start"]
            assert server._uncertain_owner is owner
            (recovered,) = await server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="systems-architect",
                    intent="prepare",
                    request_id="restore",
                )
            )
            assert recovered["project"]["stage"] == "ready"
            assert server.application_state is owner
            assert owner.snapshot().executions[0].outcome == "interrupted"
        with pytest.raises(StateError, match="state_store_busy"):
            StateImage.open(git_dir, facts.project_id)
    finally:
        await server._shutdown()
        server.close()
    StateImage.open(git_dir, facts.project_id).close()


@pytest.mark.asyncio
@pytest.mark.parametrize("after_rename", [False, True])
async def test_recovery_preserves_git_binding_failure_across_image_write(
    tmp_path, monkeypatch, after_rename
):
    from dataclasses import replace
    import shutil
    from bridge.config import default_config
    from bridge.application_state import StateError
    from bridge.sqlite_state import initial_image
    from bridge.state_coordinator import LazySQLiteStateRepository, StateCoordinator
    from bridge.state_image import StateBindingError, StateImage
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_state_coordinator import start
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    git_dir, original = root / ".git", tmp_path / "original"
    backup = tmp_path / "backup"
    shutil.copytree(git_dir, backup, ignore=shutil.ignore_patterns("*.lock"))
    facts = inspect_project(root)
    seed = StateCoordinator(
        lambda: LazySQLiteStateRepository(git_dir, facts.project_id)
    )
    await seed.open()
    await seed.commit(start())
    instance_id = seed.instance_id
    blocker = git_dir / "plaza/session-memory"
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    await seed.close()
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    validate = StateImage._validate
    replace_image = StateImage._replace
    database = git_dir / "plaza/application-state/state.sqlite3"
    before = database.read_bytes()
    swapped = []
    failures = []

    def capture_binding(image, name, data):
        try:
            return replace_image(image, name, data)
        except StateBindingError as error:
            failures.append(error.uncertain)
            raise

    def briefly_replaced(image):
        at_boundary = (
            database.read_bytes() != before
            if after_rename
            else list(image.path.glob(".state.sqlite3.*.tmp"))
        )
        if swapped or not at_boundary:
            return validate(image)
        swapped.append(True)
        git_dir.rename(original)
        backup.rename(git_dir)
        try:
            validate(image)
        finally:
            git_dir.rename(backup)
            original.rename(git_dir)

    try:
        assert server.application_state_status()["error_type"] == "state_store_busy"
        blocker.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(StateImage, "_validate", briefly_replaced)
            patch.setattr(StateImage, "_replace", capture_binding)
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert swapped
        assert refused["project"]["stage"] == "failed"
        assert failures == [after_rename]
        assert server.application_state_status()["error_type"] == (
            "state_store_uncertain" if after_rename else "state_store_invalid"
        )
        assert refused["error_type"] == "workspace_invalid"
        assert server.application_state is None
        assert not (backup / "plaza").exists()
        if after_rename:
            owner = server._uncertain_owner
            assert owner is not None and not owner.admission_open
            with pytest.raises(StateError, match="state_store_busy"):
                StateImage.open(git_dir, facts.project_id)
            git_dir.rename(original)
            backup.rename(git_dir)
            try:
                (wrong,) = await server.dispatch(dict(request, request_id="wrong"))
                assert wrong["project"]["stage"] == "failed"
                assert not (git_dir / "plaza").exists()
            finally:
                git_dir.rename(backup)
                original.rename(git_dir)
            committed = database.read_bytes()
            database.write_bytes(initial_image(facts.project_id, instance_id))
            (rolled_back,) = await server.dispatch(dict(request, request_id="old"))
            assert rolled_back["project"]["stage"] == "failed"
            assert server.application_state is None
            assert server._uncertain_owner is owner and not owner.admission_open
            with pytest.raises(StateError, match="state_store_busy"):
                StateImage.open(git_dir, facts.project_id)
            database.write_bytes(committed)
        (recovered,) = await server.dispatch(dict(request, request_id="restore"))
        assert recovered["project"]["stage"] == "ready"
        assert (
            server.application_state.snapshot().executions[0].outcome == "interrupted"
        )
        if after_rename:
            assert server.application_state is owner and owner.admission_open
            assert server._uncertain_owner is None
            with pytest.raises(StateError, match="state_store_busy"):
                StateImage.open(git_dir, facts.project_id)
    finally:
        await server._shutdown()
        server.close()
    StateImage.open(git_dir, facts.project_id).close()


@pytest.mark.asyncio
async def test_prepare_never_recovers_a_backup_swapped_in_around_worker_open(
    tmp_path, monkeypatch
):
    from dataclasses import replace
    import shutil
    from bridge.config import default_config
    from bridge.state_coordinator import LazySQLiteStateRepository, StateCoordinator
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_state_coordinator import start
    from bridge.tests.test_workspace import repository
    from bridge.workspace import inspect_project

    root = repository(tmp_path)
    git_dir = root / ".git"
    facts = inspect_project(root)
    seed = StateCoordinator(
        lambda: LazySQLiteStateRepository(git_dir, facts.project_id)
    )
    await seed.open()
    try:
        saved = await seed.commit(start())
        assert saved.view.executions[0].stopped_at is None
    finally:
        await seed.close()
    backup, original = tmp_path / "backup", tmp_path / "original"
    shutil.copytree(git_dir, backup, ignore=shutil.ignore_patterns("*.lock"))
    state = backup / "plaza/application-state"
    before = {p.name: p.read_bytes() for p in state.iterdir()}
    shutil.rmtree(git_dir / "plaza")
    blocker = git_dir / "plaza"
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    await settled(server.project)
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    open_state = StateCoordinator.open

    async def swapped_open(coordinator):
        git_dir.rename(original)
        backup.rename(git_dir)
        try:
            return await open_state(coordinator)
        finally:
            git_dir.rename(backup)
            original.rename(git_dir)

    try:
        assert server.application_state_status()["error_type"]
        blocker.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(StateCoordinator, "open", swapped_open)
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert {p.name: p.read_bytes() for p in state.iterdir()} == before
        assert refused["project"]["stage"] == "failed"
        assert refused["error_type"] == "workspace_invalid"
        assert server.application_state is None
        (status,) = await server.dispatch(
            dict(type="agent_status", agent_id="systems-architect", request_id="status")
        )
        assert not status["capabilities"]["can_start"]
        (recovered,) = await server.dispatch(dict(request, request_id="restore"))
        assert recovered["project"]["stage"] == "ready"
        assert server.application_state.admission_open
        assert server.application_state.snapshot() is None
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
async def test_prepare_waits_for_initial_failure_to_finish_publishing(tmp_path):
    import asyncio
    from dataclasses import replace
    from bridge.config import default_config
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    blocker = root / ".git/plaza/session-memory"
    blocker.parent.mkdir()
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    service = server.project
    failures = []
    service._on_bootstrap_failed = failures.append
    waiting, release = asyncio.Event(), asyncio.Event()

    async def prepare_storage():
        await server._ensure_application_state()
        waiting.set()
        await release.wait()

    service._prepare_storage = prepare_storage
    try:
        await service.start()
        await asyncio.wait_for(waiting.wait(), 10)
        assert service.snapshot()["stage"] == "failed"
        request = dict(
            type="project_setup", agent_id="systems-architect", intent="prepare"
        )
        (reply,) = await asyncio.wait_for(
            server.dispatch(dict(request, request_id="early")), 3
        )
        assert "in progress" in reply["output"]
        assert service._setup_task is None
        release.set()
        await service._bootstrap_task
        assert failures == ["memory_unavailable"]
        assert service.snapshot()["stage"] == "failed"
        blocker.unlink()
        (recovered,) = await server.dispatch(dict(request, request_id="later"))
        assert recovered["project"]["stage"] == "ready"
    finally:
        release.set()
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method", ["application_state_binding", "observe_application_state"]
)
async def test_reopened_storage_rejects_even_a_restored_git_swap(
    tmp_path, monkeypatch, method
):
    from dataclasses import replace
    import shutil
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    git_dir, original = root / ".git", tmp_path / "original"
    replacement = tmp_path / "replacement"
    shutil.copytree(git_dir, replacement, ignore=shutil.ignore_patterns("*.lock"))
    blocker = git_dir / "plaza"
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    service = server.project
    await settled(service)
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")
    operation = getattr(service, method)

    async def briefly_replaced(*args):
        git_dir.rename(original)
        replacement.rename(git_dir)
        try:
            return await operation(*args)
        finally:
            git_dir.rename(replacement)
            original.rename(git_dir)

    try:
        assert server.application_state_status()["error_type"]
        blocker.unlink()
        with monkeypatch.context() as patch:
            patch.setattr(service, method, briefly_replaced)
            (refused,) = await server.dispatch(dict(request, request_id="swap"))
        assert refused["project"]["stage"] == "failed"
        assert refused["error_type"] == "workspace_invalid"
        assert server.application_state_status()["error_type"] == "state_store_invalid"
        assert server.application_state is None
        assert not (replacement / "plaza").exists()
        (recovered,) = await server.dispatch(dict(request, request_id="recovered"))
        assert recovered["project"]["stage"] == "ready"
        assert server.application_state.admission_open
        assert service._memory._recovery_exclusions is not None
    finally:
        await server._shutdown()
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("during_call", [False, True])
async def test_extra_keeps_its_reply_when_git_is_replaced(tmp_path, during_call):
    from dataclasses import replace
    from unittest.mock import Mock
    from bridge.agent_bindings import BindingRegistry
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    git_dir, original = root / ".git", tmp_path / "original"
    server = BridgeServer(
        config=replace(default_config(), workspace_root_dir=root),
        bindings=BindingRegistry(
            extras={
                "story-guide": dict(
                    execution_kind="extra", domain_id=None, definition="Story guide"
                )
            }
        ),
    )
    await settled(server.project)
    store = server.project.require_memory()
    store.finish_turn = Mock(wraps=store.finish_turn)

    def swap():
        git_dir.rename(original)
        git_dir.mkdir()

    async def complete(*args, **kwargs):
        swap()
        return "Welcome"

    server.conversation._backend = AsyncMock()
    server.conversation._backend.complete.side_effect = complete
    try:
        if not during_call:
            swap()
        (reply,) = await server.dispatch(
            dict(agent_id="story-guide", task="hello", request_id="extra"), {}
        )
        if during_call:
            assert reply["status"] == "ok" and reply["output"] == "Welcome"
        else:
            assert reply["error_type"] == "workspace_invalid"
            server.conversation._backend.complete.assert_not_called()
        memory = server.project.snapshot()["memory"]
        assert memory["status"] == "unsaved"
        assert memory["error_type"] == "memory_unavailable"
        assert not list(git_dir.iterdir())
    finally:
        if original.exists():
            git_dir.rmdir()
            original.rename(git_dir)
        if during_call and store.finish_turn.called:
            assert store.finish_turn(
                *store.finish_turn.call_args.args, **store.finish_turn.call_args.kwargs
            ).saved
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await server.project.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("after", ["initialize", "attach_run", "observe"])
async def test_prepare_rejects_a_git_swap_during_notes_setup(
    tmp_path, monkeypatch, after
):
    from dataclasses import replace
    import shutil
    from bridge.config import default_config
    from bridge.project_memory import ProjectMemoryStore
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    git_dir = root / ".git"
    original = tmp_path / "original"
    replacement = tmp_path / "replacement"
    shutil.copytree(git_dir, replacement, ignore=shutil.ignore_patterns("*.lock"))
    blocker = git_dir / "plaza" / "session-memory"
    blocker.parent.mkdir()
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    service = server.project
    await settled(service)
    request = dict(type="project_setup", agent_id="systems-architect", intent="prepare")

    def swap():
        if not replacement.exists():
            return
        shutil.copytree(
            git_dir / "plaza/session-memory", replacement / "plaza/session-memory"
        )
        git_dir.rename(original)
        replacement.rename(git_dir)

    observed = []
    if after == "observe":
        observe = service.observe_application_state

        async def swapped_observe(view):
            observed.append(service.snapshot()["stage"])
            swap()
            await observe(view)

        monkeypatch.setattr(service, "observe_application_state", swapped_observe)
    else:
        operation = getattr(ProjectMemoryStore, after)

        def swapped_operation(store, *args):
            result = operation(store, *args)
            swap()
            return result

        monkeypatch.setattr(ProjectMemoryStore, after, swapped_operation)

    try:
        assert service.snapshot()["reason"] == "memory_unavailable"
        assert server.application_state.admission_open
        blocker.unlink()
        result = (await server.dispatch(dict(request, request_id="swap")))[0]
        assert result["project"]["stage"] == "failed"
        assert result["error_type"] == "workspace_invalid"
        if after == "observe":
            assert observed == ["preparing"]
        assert {p.name for p in (git_dir / "plaza").iterdir()} == {"session-memory"}
        status = dict(
            type="agent_status", agent_id="systems-architect", request_id="status"
        )
        failed = (await server.dispatch(status))[0]
        assert not failed["capabilities"]["can_start"]
        start = dict(
            type="activate_domain",
            protocol_version=2,
            expected_domain_revision=failed["domain_state"]["domain_revision"],
            domain_id="core",
            request_id="start",
        )
        assert (await server.dispatch(start))[0]["error_type"] == "workspace_not_ready"
        assert {p.name for p in (git_dir / "plaza").iterdir()} == {"session-memory"}
        git_dir.rename(replacement)
        original.rename(git_dir)
        if after == "observe":
            monkeypatch.setattr(service, "observe_application_state", observe)
        else:
            monkeypatch.setattr(ProjectMemoryStore, after, operation)
        restored = (await server.dispatch(dict(request, request_id="restore")))[0]
        assert restored["project"]["stage"] == "ready"
        assert len(list((git_dir / "plaza/runs").glob("*.json"))) == 1
    finally:
        if original.exists():
            git_dir.rename(replacement)
            original.rename(git_dir)
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await service.close()
    assert not list((git_dir / "plaza/runs").glob("*.json"))


@pytest.mark.asyncio
async def test_a_request_during_a_prepare_retry_cannot_spend_its_storage_retry(
    tmp_path, monkeypatch
):
    """Production wiring: the server's own ProjectService and ready callback.

    A status request dispatched while the retry is still inspecting must not
    use up the retry on the notes store that is about to be replaced.
    """
    import asyncio
    import threading
    from dataclasses import replace
    from bridge import project_service
    from bridge.config import default_config
    from bridge.tests.test_project_service import settled
    from bridge.tests.test_workspace import repository

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza" / "session-memory"
    blocker.parent.mkdir()
    blocker.write_text("not a directory")
    server = BridgeServer(config=replace(default_config(), workspace_root_dir=root))
    service = server.project
    await settled(service)
    request = dict(type="agent_status", agent_id="systems-architect")
    inspecting, resume = threading.Event(), threading.Event()
    original = project_service.inspect_project

    def held_once(path):
        if not inspecting.is_set():
            inspecting.set()
            assert resume.wait(10)
        return original(path)

    try:
        before = (await server.dispatch(dict(request, request_id="before")))[0]
        assert before["project"]["reason"] == "memory_unavailable"
        assert before["capabilities"]["state_store"]["error_type"] is None
        opened, failed_store = server.application_state, service._memory

        blocker.unlink()
        monkeypatch.setattr(project_service, "inspect_project", held_once)
        retry = asyncio.ensure_future(
            server.dispatch(
                dict(
                    type="project_setup",
                    agent_id="systems-architect",
                    request_id="fixed",
                    intent="prepare",
                )
            )
        )
        assert await asyncio.to_thread(inspecting.wait, 10)
        during = (await server.dispatch(dict(request, request_id="during")))[0]
        assert during["project"]["stage"] == "preparing"
        resume.set()
        assert (await retry)[0]["project"]["stage"] == "ready"

        assert service._memory is not failed_store
        assert service._memory._recovery_exclusions is not None
        assert server.application_state is opened
        after = (await server.dispatch(dict(request, request_id="after")))[0]
        assert after["capabilities"]["can_start"]
    finally:
        resume.set()
        await server.domains.shutdown()
        if server.application_state is not None:
            await server.application_state.close()
        await service.close()
