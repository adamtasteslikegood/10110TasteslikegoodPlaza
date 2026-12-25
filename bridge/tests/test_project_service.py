"""Project composition uses real repositories and never initializes on discovery."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

pytestmark = pytest.mark.usefixtures("explicit_extras")

from bridge.config import default_config
from bridge.tests.git_gate import require_git
from bridge.tests.test_workspace import repository


async def settled(service):
    require_git()
    await service.start()
    await service._bootstrap_task


@pytest.mark.asyncio
async def test_other_npc_refers_without_reviewer_or_tools(tmp_path):
    from bridge.project_service import ProjectService

    root = tmp_path / "project"
    root.mkdir()
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    assert service.snapshot()["stage"] == "needs_architect"
    assert "Chief Architect" in await service.interact_setup("builder", "request")
    assert reviewer.await_count == 0
    assert not (root / ".git").exists()
    assert (await service.refresh_snapshot())["stage"] == "needs_architect"
    await service.close()


@pytest.mark.asyncio
async def test_chief_submission_confirms_once_without_human_prompt(tmp_path):
    from bridge.project_service import ProjectService

    root = tmp_path / "project"
    root.mkdir()
    (root / "README.md").write_text("seed")
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def review(proposal):
        calls.append(proposal)
        entered.set()
        await release.wait()
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="Approved seed",
        )

    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    first = asyncio.create_task(service.interact_setup("systems-architect", "first"))
    await entered.wait()
    assert (
        "review"
        in (await service.interact_setup("systems-architect", "second")).lower()
    )
    assert not (root / ".git").exists()
    release.set()
    await first
    assert len(calls) == 1
    assert service.snapshot()["stage"] == "ready"
    notes = service.require_memory().load()
    assert "Approved seed" in notes.progress
    assert service._project.head_commit in notes.progress
    assert service.workspace_snapshot("core")["workspace_id"] is None
    await service.close()


@pytest.mark.asyncio
async def test_existing_project_bootstraps_and_memory_revision_survives_failed_save(
    tmp_path,
):
    from bridge.project_service import ProjectService
    from bridge.project_memory import MemorySaveResult

    service = ProjectService(
        replace(default_config(), workspace_root_dir=repository(tmp_path)),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    assert service.snapshot()["stage"] == "ready"
    revision = service.snapshot()["memory"]["revision"]
    service.publish_memory(MemorySaveResult(False, None, "memory_unavailable"))
    assert service.snapshot()["memory"]["status"] == "unsaved"
    assert service.snapshot()["memory"]["revision"] == revision
    await service.close()


@pytest.mark.asyncio
async def test_first_start_on_a_slow_disk_reaches_ready_with_saved_memory(
    tmp_path, monkeypatch
):
    import os
    import time

    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    original = os.fsync

    def fsync(fd):
        time.sleep(0.125)
        original(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    try:
        snapshot = service.snapshot()
        assert snapshot["stage"] == "ready", snapshot
        assert snapshot["memory"]["status"] == "saved"
        assert snapshot["memory"]["error_type"] is None
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_failed_bootstrap_logs_one_reason_line_at_the_default_level(
    tmp_path, capsys
):
    from bridge.log_storage import iter_jsonl
    from bridge.observability import BridgeRecorder
    from bridge.server import BridgeServer
    from bridge.tests.test_workspace import git

    require_git()
    root = tmp_path / "bare"
    root.mkdir()
    git(root, "init", "--bare")
    config = replace(
        default_config(), workspace_root_dir=root, log_dir=tmp_path / "logs"
    )
    assert config.log_level == "INFO"
    recorder = BridgeRecorder(config, "plaza")
    server = BridgeServer(config=config, recorder=recorder)
    await settled(server.project)
    assert server.project.snapshot()["stage"] == "failed"
    assert server.project.snapshot()["reason"] == "workspace_invalid"
    await server.project.close()
    server.close()
    diagnostics = []
    rows = [
        row
        for path in config.log_dir.rglob("events-*.jsonl")
        for row in iter_jsonl(path, on_diagnostic=diagnostics.append)
        if row["event"] == "project_bootstrap_failed"
    ]
    assert len(rows) == 1 and not diagnostics
    assert rows[0]["outcome"] == "failure"
    assert rows[0]["reason_code"] == "workspace_invalid"
    lines = [
        line
        for line in capsys.readouterr().err.splitlines()
        if "project_bootstrap_failed" in line
    ]
    assert len(lines) == 1
    assert lines[0].startswith("ERROR bridge ")
    assert '"reason_code": "workspace_invalid"' in lines[0]


@pytest.mark.asyncio
async def test_chief_cleanup_failure_survives_retired_setup_into_server_shutdown(
    tmp_path, runtime_config, runtime_archive, monkeypatch
):
    import websockets
    from bridge.project_service import ProjectService
    from bridge.server import BridgeServer
    from bridge.tests.test_conversation_backends import install_sdk

    root = tmp_path / "new-project"
    root.mkdir()
    (root / "README.md").write_text("synthetic seed")
    config = replace(runtime_config, workspace_root_dir=root)

    async def disconnect():
        raise OSError("private-chief-cleanup-sentinel")

    install_sdk(monkeypatch, disconnect=disconnect)
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="chief"
    )
    recorder, writer = runtime_archive
    server = BridgeServer(config=config, project_service=service, recorder=recorder)
    await settled(service)
    response = await server.dispatch(
        dict(
            type="project_setup",
            agent_id="systems-architect",
            request_id="chief",
            intent="prepare",
        )
    )
    assert response[0]["status"] == "error" and service._setup_task.done()
    assert "private-" not in str(response)
    assert not (root / ".git").exists()
    actual = websockets.serve
    monkeypatch.setattr(
        "bridge.server.websockets.serve",
        lambda handler, *_args, **kwargs: actual(handler, "127.0.0.1", 0, **kwargs),
    )
    stopped = asyncio.Event()
    stopped.set()
    with pytest.raises(RuntimeError, match="SDK cleanup"):
        await server.serve(stop_event=stopped)
    assert writer.closed == [False]


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["inventory", "index", "ready", "ref_ack"])
async def test_prepare_never_adopts_a_partially_published_chief_commit(
    tmp_path, monkeypatch, failure
):
    from unittest.mock import Mock
    from bridge import repository_setup as setup
    from bridge.project_service import ProjectService
    from bridge.tests.test_workspace import git

    root = tmp_path / "project"
    root.mkdir()
    seed = root / "seed.txt"
    seed.write_text("reviewed")
    decisions = []

    async def review(proposal):
        decision = dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="Approved seed",
        )
        decisions.append(decision)
        if failure == "inventory" and len(decisions) == 1:
            seed.write_text("changed during review")
        return decision

    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    write = setup.files.atomic_replace
    run = setup._Git.run

    def fail_ready(path, data):
        if path.suffix == ".json" and b'"state": "ready"' in data:
            raise OSError("ready marker failed")
        write(path, data)

    def lost_reply(git, *args, **kwargs):
        result = run(git, *args, **kwargs)
        if args[0] == "update-ref":
            raise OSError("lost publication acknowledgement")
        return result

    try:
        with monkeypatch.context() as patch:
            if failure == "index":
                patch.setattr(
                    setup, "_install_index", Mock(side_effect=OSError("index failed"))
                )
            elif failure == "ready":
                patch.setattr(setup.files, "atomic_replace", fail_ready)
            elif failure == "ref_ack":
                patch.setattr(setup._Git, "run", lost_reply)
            await service.interact_setup("systems-architect", "first")
        assert service.snapshot()["stage"] == "failed"
        if failure == "inventory":
            assert not (root / ".git").exists()
            await service.interact_setup("systems-architect", "second")
            assert len(decisions) == 2
            assert service.snapshot()["stage"] == "ready"
            assert (
                decisions[1]["proposal_id"] in service.require_memory().load().progress
            )
            return
        head = git(root, "rev-parse", "HEAD")
        output = await service.interact_setup("systems-architect", "second")
        assert service.snapshot()["stage"] == "failed"
        assert "inspection" in output
        assert service.initialized and decisions == [
            service.snapshot()["architect_decision"]
        ]
        assert git(root, "rev-parse", "HEAD") == head
        assert not (root / ".git/plaza/session-memory").exists()
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_setup_save_failure_preserves_repository_and_never_reinitializes(
    tmp_path, monkeypatch
):
    from bridge.project_service import ProjectService
    from bridge.project_memory import MemorySaveResult
    from bridge.tests.test_workspace import git

    root = tmp_path / "project"
    root.mkdir()
    calls = []

    async def review(proposal):
        calls.append(proposal)
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="Approved",
        )

    monkeypatch.setattr(
        "bridge.project_memory.ProjectMemoryStore.checkpoint_setup",
        lambda *args: MemorySaveResult(False, None, "memory_unavailable"),
    )
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    await service.interact_setup("systems-architect", "first")
    commit = git(root, "rev-parse", "HEAD")
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["memory"]["status"] == "unsaved"
    await service.interact_setup("systems-architect", "second")
    assert git(root, "rev-parse", "HEAD") == commit and len(calls) == 1
    await service.close()


@pytest.mark.asyncio
async def test_setup_does_not_observe_or_provision_execution_checkout(
    tmp_path, monkeypatch
):
    import subprocess
    from unittest.mock import Mock

    from bridge import project_service
    from bridge.tests.test_workspace import git
    from bridge.workspace import WorkspaceError

    root = tmp_path / "project"
    root.mkdir()
    decisions = []

    async def review(proposal):
        decision = dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="Approved seed before final observation",
        )
        decisions.append(decision)
        return decision

    initialize = Mock(wraps=project_service.initialize_repository)
    monkeypatch.setattr(project_service, "initialize_repository", initialize)
    status = Mock(side_effect=subprocess.TimeoutExpired("git status", 5))
    monkeypatch.setattr(project_service, "git_without_filters", status)
    service = project_service.ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    try:
        reply = await service.interact_setup("systems-architect", "first")
        snapshot = service.snapshot()
        assert snapshot["stage"] == "ready"
        assert "are ready" in reply
        assert snapshot["architect_decision"] == decisions[0]
        assert snapshot["memory"]["status"] == "saved"
        commit = git(root, "rev-parse", "HEAD")
        checkpoint = service._memory.load()
        assert decisions[0]["reason"] in checkpoint.progress
        assert commit in checkpoint.progress
        with pytest.raises(WorkspaceError) as error:
            service.require_workspace()
        assert error.value.code == "workspace_not_ready"
        assert await service.interact_setup("systems-architect", "second") is None
        assert len(decisions) == initialize.call_count == 1
        assert status.call_count == 0
        assert not (root / ".git/plaza/workspaces").exists()
    finally:
        await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", ["denied", "wrong_id", "extra_key", "not_boolean"])
async def test_invalid_chief_decisions_never_mutate_git(tmp_path, decision):
    from bridge.project_service import ProjectService

    root = tmp_path / "project"
    root.mkdir()

    async def review(proposal):
        payload = dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="decision",
        )
        if decision == "denied":
            payload["approved"] = False
        if decision == "wrong_id":
            payload["proposal_id"] = "other"
        if decision == "extra_key":
            payload["extra"] = 1
        if decision == "not_boolean":
            payload["approved"] = 1
        return payload

    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    await service.interact_setup("systems-architect", "first")
    assert service.snapshot()["stage"] == "failed"
    assert not (root / ".git").exists()
    await service.close()


@pytest.mark.asyncio
async def test_foreign_live_reservation_allows_bootstrap_memory_but_start_is_busy(
    tmp_path,
):
    from bridge.project_service import ProjectService
    from bridge.workspace import prepare_worktree, inspect_project
    from bridge.workspace_lease import WorkspaceLease
    from bridge.server import BridgeServer

    root = repository(tmp_path)
    workspace = prepare_worktree(
        inspect_project(root), runtime_root=tmp_path / "runtime"
    )
    lease = WorkspaceLease.acquire(
        workspace, domain_id="core", domain_session_id="foreign-generation"
    )
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    try:
        await settled(service)
        assert service.snapshot()["stage"] == "ready"
        assert service.workspace_snapshot("core")["reservation"]["domain_id"] == "core"
        assert service.require_memory().load().revision >= 1
        server = BridgeServer(config=service._config, project_service=service)
        result = await server.dispatch(
            dict(
                type="activate_domain",
                protocol_version=2,
                expected_domain_revision="0",
                domain_id="core",
                request_id="start",
            )
        )
        assert result[-1]["error_type"] == "workspace_busy"
        await server._shutdown_domains()
    finally:
        lease.release(cleanup_confirmed=True)
        await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [False, True])
async def test_late_preflight_never_calls_provider_and_settles_owned_intent(
    tmp_path, monkeypatch, cancel
):
    import threading
    from bridge.project_service import ProjectService
    from bridge.server import BridgeServer

    root = repository(tmp_path)
    config = replace(
        default_config(),
        workspace_root_dir=root,
        conversation_timeout_seconds=5 if cancel else 0.5,
    )
    service = ProjectService(
        config,
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    server = BridgeServer(config=config, project_service=service)
    monkeypatch.setattr("bridge.server.load_agent", lambda _, **kw: "definition")
    server.conversation.handle_request = AsyncMock()
    memory = service.require_memory()
    begin = memory.begin_turn
    entered, release = threading.Event(), threading.Event()

    def delayed(turn):
        value = begin(turn)
        entered.set()
        release.wait(5)
        return value

    monkeypatch.setattr(memory, "begin_turn", delayed)
    operation = asyncio.create_task(
        server.dispatch(dict(agent_id="builder", task="work", request_id="request"))
    )
    while not entered.is_set():
        await asyncio.sleep(0.001)
    if cancel:
        operation.cancel()
        await asyncio.sleep(0)
        operation.cancel()
    else:
        await asyncio.sleep(0.6)
    assert not operation.done()
    assert server.conversation.handle_request.await_count == 0
    release.set()
    if cancel:
        with pytest.raises(asyncio.CancelledError):
            await operation
    else:
        assert (await operation)[0]["error_type"] == "timeout"
    notes = memory.load()
    assert "pending" not in notes.todo
    assert ("cancelled" if cancel else "error") in notes.todo
    assert server.conversation.handle_request.await_count == 0
    await service.close()
    assert not list((root / ".git/plaza/runs").glob("*.json"))


@pytest.mark.asyncio
async def test_preflight_memory_failure_prevents_provider_call(tmp_path, monkeypatch):
    from bridge.project_service import ProjectService
    from bridge.server import BridgeServer
    from bridge.project_memory import MemoryError

    config = replace(default_config(), workspace_root_dir=repository(tmp_path))
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="run"
    )
    await settled(service)
    server = BridgeServer(config=config, project_service=service)
    monkeypatch.setattr("bridge.server.load_agent", lambda _, **kw: "definition")
    server.conversation.handle_request = AsyncMock()
    service.prepare_memory_turn = AsyncMock(
        side_effect=MemoryError("memory_unavailable", "unavailable")
    )
    result = await server.dispatch(
        dict(agent_id="builder", task="work", request_id="request")
    )
    assert result[0]["error_type"] == "memory_unavailable"
    server.conversation.handle_request.assert_not_awaited()
    await service.close()


@pytest.mark.asyncio
async def test_memory_save_failure_keeps_successful_history_and_unclean_run_evidence(
    tmp_path, monkeypatch
):
    from bridge.project_service import ProjectService
    from bridge.server import BridgeServer
    from bridge.project_memory import MemorySaveResult, MemoryError
    from bridge.conversation import ConversationEngine

    config = replace(default_config(), workspace_root_dir=repository(tmp_path))
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="run"
    )
    await settled(service)
    server = BridgeServer(config=config, project_service=service)
    monkeypatch.setattr("bridge.server.load_agent", lambda _, **kw: "definition")
    monkeypatch.setattr("bridge.conversation.load_agent", lambda _, **kw: "definition")
    backend = AsyncMock()
    backend.complete.return_value = "completed task"
    server.conversation = ConversationEngine(config=config, backend=backend)
    memory = service.require_memory()
    monkeypatch.setattr(
        memory,
        "finish_turn",
        lambda *args, **kwargs: MemorySaveResult(False, None, "memory_unavailable"),
    )
    histories = {}
    result = await server.dispatch(
        dict(agent_id="builder", task="work", request_id="request"), histories
    )
    assert result[0]["status"] == "ok" and result[0]["output"] == "completed task"
    assert histories["builder"][-1]["content"] == "completed task"
    assert backend.complete.await_count == 1
    assert (
        backend.complete.call_args.kwargs["timeout"]
        < config.conversation_timeout_seconds
    )
    assert service.snapshot()["memory"]["status"] == "unsaved"
    with pytest.raises(MemoryError):
        await service.close()
    assert list((config.workspace_root_dir / ".git/plaza/runs").glob("*.json"))
    # Dispose only this intentionally unclean test fixture's OS handles.
    for lock in memory._runs.values():
        lock.close()


def test_memory_publications_never_regress_last_confirmed_revision(tmp_path):
    from bridge.project_service import ProjectService
    from bridge.project_memory import MemorySaveResult

    service = ProjectService(
        default_config(), runtime_root=tmp_path, owner_run_id="run"
    )
    service.publish_memory(MemorySaveResult(True, 9, None))
    service.publish_memory(MemorySaveResult(True, 2, None))
    assert service.snapshot()["memory"]["revision"] == 9


@pytest.mark.asyncio
@pytest.mark.parametrize("backend", ["claude_code", "messages_api"])
@pytest.mark.parametrize(
    "project_state", ["empty_non_git", "populated_non_git", "existing_unborn"]
)
@pytest.mark.parametrize("approved", [True, False])
@pytest.mark.parametrize("skip", [False, True])
async def test_actual_chief_reviewer_is_fresh_tools_disabled_exact_json(
    tmp_path, monkeypatch, backend, project_state, approved, skip
):
    import json
    from types import SimpleNamespace
    from bridge.project_service import review_repository
    from bridge.repository_setup import build_init_proposal
    from bridge.tests.test_conversation_backends import install_sdk, assistant, terminal
    from bridge import conversation_api

    root = tmp_path / "project"
    root.mkdir()
    if project_state == "populated_non_git":
        (root / "README.md").write_text("seed")
    elif project_state == "existing_unborn":
        from bridge.tests.test_workspace import git

        git(root, "init", "-b", "main")
    (root / "PLAZA_AGENTS.md").write_text("Chief pre-Git guidance")
    require_git()
    proposal = build_init_proposal(root)
    decision = dict(
        proposal_id=proposal.proposal_id,
        digest=proposal.digest,
        approved=approved,
        reason="exact decision",
    )
    raw = json.dumps(decision)
    clients = install_sdk(monkeypatch, [assistant(raw), terminal(result=raw)])
    monkeypatch.setattr(
        "bridge.project_service.load_agent", lambda _: "Chief definition"
    )
    api = AsyncMock()
    api.messages.create.return_value = SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text=raw)]
    )
    manager = AsyncMock()
    manager.__aenter__.return_value = api
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setattr(conversation_api, "AsyncAnthropic", lambda **kwargs: manager)
    config = replace(
        default_config(),
        conversation_backend=backend,
        domain_dangerously_skip_permissions=skip,
    )
    assert (
        await review_repository(
            config, proposal, intent="Prepare only the approved files"
        )
        == decision
    )
    assert (root / ".git").exists() is (project_state == "existing_unborn")
    if backend == "claude_code":
        options = clients[0].options
        instructions = options.system_prompt
        assert options.tools == [] and options.allowed_tools == []
        assert options.permission_mode == "dontAsk"
        assert '"permission_mode": "dontAsk"' in instructions
        assert options.model == config.model_for(config.conversation_tier)
        assert options.setting_sources == [] and options.skills == []
        sent = json.loads(clients[0].query.call_args.args[0].split("\n", 1)[1])[
            "messages"
        ]
    else:
        request = api.messages.create.call_args.kwargs
        instructions = request["system"]
        assert "tools" not in request
        assert request["model"] == config.model_for(config.conversation_tier)
        sent = request["messages"]
    assert len(sent) == 1 and sent[0]["role"] == "user"
    reviewed = json.loads(sent[0]["content"])
    assert reviewed["player_intent"] == "Prepare only the approved files"
    assert reviewed["root"] == str(root)
    assert reviewed["root_identity"] == list(proposal.root_identity)
    assert reviewed["unborn"] is (project_state == "existing_unborn")
    assert [entry["sha256"] for entry in reviewed["seed_files"]] == [
        entry.sha256 for entry in proposal.seed_files
    ]
    assert "Chief pre-Git guidance" in instructions
    assert "STORYBOARD-W1" in instructions
    assert '"tools": []' in instructions
    assert "explicit_repository_setup" in instructions
    assert "All eligible proposals have no committed history" in instructions
    assert "unborn=false means a non-Git directory" in instructions
    assert (
        "unborn=true means existing local Git metadata with no HEAD commit"
        in instructions
    )
    assert "Empty seed_files permits an empty seed commit" in instructions
    expected_state = (
        "existing local Git repository with no HEAD commit"
        if project_state == "existing_unborn"
        else "directory without local Git metadata"
    )
    assert "Inspected project state: " + expected_state in instructions
    assert "you may approve or decline" in instructions
    assert reviewed["digest"] == proposal.digest


@pytest.mark.asyncio
async def test_lone_surrogate_envelope_fallback_finishes_real_memory_turn(
    tmp_path, monkeypatch, offline_clients
):
    from bridge.project_service import ProjectService
    from bridge.server import BridgeServer

    config = replace(default_config(), workspace_root_dir=repository(tmp_path))
    service = ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="run"
    )
    await settled(service)
    server = BridgeServer(config=config, project_service=service)
    monkeypatch.setattr("bridge.server.load_agent", lambda _, **kw: "definition")
    raw = '{"answer":"\\ud800"}'
    offline_clients[0].reply.return_value = raw
    history = {}
    response = await server.dispatch(
        dict(agent_id="builder", task="work", request_id="request"), history
    )
    assert response[0]["status"] == "ok" and response[0]["output"] == raw
    assert history["builder"][-1]["content"] == raw
    notes = service.require_memory().load()
    assert "pending" not in notes.todo and "success" in notes.todo
    assert service.snapshot()["memory"]["status"] == "saved"
    await service.close()


def test_cleanup_publication_clears_only_matching_released_lease(tmp_path):
    from types import SimpleNamespace
    from bridge.project_service import ProjectService

    service = ProjectService(
        default_config(), runtime_root=tmp_path, owner_run_id="run"
    )
    first = SimpleNamespace(domain_id="core", domain_session_id="old", held=False)
    second = SimpleNamespace(domain_id="core", domain_session_id="new", held=True)
    service._workspace_states["core"] = service.workspace_snapshot("core")
    service.publish_reservation(second)
    service.publish_cleanup(first, clean=True)
    assert service.workspace_snapshot("core")["reservation"]["domain_id"] == "core"
    service.publish_cleanup(second, clean=True)
    assert service.workspace_snapshot("core")["reservation"]["domain_id"] == "core"
    service.publish_cleanup(second, clean=False)
    assert service.workspace_snapshot("core")["reservation"]["cleanup_failed"]
    second.held = False
    service.publish_cleanup(second, clean=True)
    assert service.workspace_snapshot("core")["reservation"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("publication", ["release", "reserve", "cleanup_failed"])
async def test_refresh_preserves_reservation_published_during_observation(
    tmp_path, monkeypatch, publication
):
    import threading
    from bridge import project_service as module
    from bridge.workspace_lease import WorkspaceLease, observe_reservation

    root = repository(tmp_path)
    service = module.ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
    )
    await settled(service)
    workspace = await service.prepare_domain("core")
    lease = None
    if publication != "reserve":
        lease = WorkspaceLease.acquire(
            workspace, domain_id="core", domain_session_id="generation"
        )
        service.publish_reservation(lease)
    entered, release = threading.Event(), threading.Event()
    original = module.git_without_filters

    def paused_status(*args, **kwargs):
        # refresh already observed the lease before starting Git status.
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "git_without_filters", paused_status)
    refresh = asyncio.create_task(service.refresh_snapshot("core"))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        if publication == "reserve":
            lease = WorkspaceLease.acquire(
                workspace, domain_id="core", domain_session_id="generation"
            )
            service.publish_reservation(lease)
        elif publication == "release":
            lease.release(cleanup_confirmed=True)
            service.publish_cleanup(lease, clean=True)
            assert observe_reservation(workspace) is None
        else:
            service.publish_cleanup(lease, clean=False)
        expected = service.workspace_snapshot("core")["reservation"]
        release.set()
        observed = await asyncio.wait_for(refresh, 5)
        assert observed["reservation"] == expected
        if publication == "cleanup_failed":
            assert observed["stage"] == "failed"
            assert observed["reason"] == "cleanup_failed"
    finally:
        release.set()
        await refresh
        if lease and lease.held:
            lease.release(cleanup_confirmed=True)
        await service.close()


@pytest.mark.asyncio
async def test_chief_deadline_returns_approval_while_owned_initialization_drains(
    tmp_path, monkeypatch
):
    import threading
    from bridge import project_service as module

    root = tmp_path / "project"
    root.mkdir()
    config = replace(
        default_config(), workspace_root_dir=root, conversation_timeout_seconds=0.8
    )
    calls = []
    entered, release = threading.Event(), threading.Event()
    original = module.initialize_repository

    def initialize(proposal, approval):
        assert approval.approved
        calls.append("initialize")
        entered.set()
        release.wait(5)
        return original(proposal, approval)

    monkeypatch.setattr(module, "initialize_repository", initialize)

    async def review(proposal):
        calls.append("review")
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="exact approved reason",
        )

    service = module.ProjectService(
        config, runtime_root=tmp_path / "runtime", owner_run_id="run", reviewer=review
    )
    await settled(service)
    try:
        reply = await asyncio.wait_for(
            service.interact_setup("systems-architect", "first"), 1.5
        )
        assert entered.is_set()
        assert "initialization in progress" in reply.lower()
        assert service.snapshot()["architect_decision"]["digest"] in reply
        assert "exact approved reason" in reply
        assert service.snapshot()["stage"] == "initializing"
        assert service.snapshot()["memory"]["status"] == "unavailable"
        assert (
            "progress"
            in (await service.interact_setup("systems-architect", "second")).lower()
        )
        assert calls == ["review", "initialize"]
        closing = asyncio.create_task(service.close())
        await asyncio.sleep(0)
        assert not closing.done()
        release.set()
        await asyncio.wait_for(closing, 5)
        assert service.snapshot()["stage"] == "ready"
        assert service.snapshot()["memory"]["status"] == "saved"
        assert "exact approved reason" in service.require_memory().load().progress
        assert calls == ["review", "initialize"]
    finally:
        release.set()
        await service.close()


@pytest.mark.asyncio
async def test_review_timeout_cannot_initialize_repository(tmp_path):
    from bridge.project_service import ProjectService

    root = tmp_path / "project"
    root.mkdir()

    async def slow_review(proposal):
        await asyncio.Future()

    service = ProjectService(
        replace(
            default_config(), workspace_root_dir=root, conversation_timeout_seconds=0.1
        ),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=slow_review,
    )
    await settled(service)
    await service.interact_setup("systems-architect", "request")
    await service._setup_task
    assert service.snapshot()["reason"] == "timeout"
    assert not (root / ".git").exists()
    await service.close()


@pytest.mark.asyncio
async def test_late_synchronous_review_decision_never_authorizes_git(
    tmp_path, monkeypatch
):
    import time
    from bridge import project_service as module

    root = tmp_path / "project"
    root.mkdir()
    require_git()
    proposal = module.build_init_proposal(root)
    monkeypatch.setattr(module, "build_init_proposal", lambda _: proposal)

    async def late(proposal):
        time.sleep(0.15)
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="too late",
        )

    service = module.ProjectService(
        replace(
            default_config(), workspace_root_dir=root, conversation_timeout_seconds=0.1
        ),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=late,
    )
    await settled(service)
    await service.interact_setup("systems-architect", "request")
    await service._setup_task
    assert service.snapshot()["reason"] == "timeout"
    assert service.snapshot()["architect_decision"] is None
    assert not (root / ".git").exists()
    await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("substitute", ["root", "common"])
async def test_extra_memory_admission_rejects_replaced_project(tmp_path, substitute):
    from bridge.project_service import ProjectService
    from bridge.project_memory import TurnIntent
    from bridge.workspace import WorkspaceError

    root = repository(tmp_path)
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
    )
    await settled(service)
    target = root if substitute == "root" else root / ".git"
    moved = tmp_path / "preserved"
    import shutil

    target.rename(moved)
    shutil.copytree(moved, target)
    try:
        with pytest.raises(WorkspaceError, match="identity changed"):
            await service.prepare_memory_turn(
                TurnIntent("turn", "request", "run", "extra", None, None, "hello")
            )
        assert not service._workspaces
    finally:
        shutil.rmtree(target)
        moved.rename(target)
        await service.close()


@pytest.mark.asyncio
async def test_extra_memory_admission_accepts_new_source_commit_without_worktree(
    tmp_path,
):
    from bridge.project_service import ProjectService
    from bridge.project_memory import TurnIntent
    from bridge.tests.test_workspace import git

    root = repository(tmp_path)
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
    )
    await settled(service)
    git(root, "commit", "--allow-empty", "-m", "next source commit")
    try:
        snapshot = await service.prepare_memory_turn(
            TurnIntent("turn", "request", "run", "extra", None, None, "hello")
        )
        assert "pending" in snapshot.todo
        assert not service._workspaces
    finally:
        service.require_memory().finish_turn(
            "turn", outcome="success", output="done", delta=None
        )
        await service.close()


@pytest.mark.asyncio
async def test_application_state_binding_uses_revalidated_project_facts(
    tmp_path, monkeypatch
):
    from bridge.project_service import ProjectService
    from bridge.workspace import WorkspaceError

    root = repository(tmp_path)
    seen = []

    async def ready():
        seen.append(await service.application_state_binding())

    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        on_ready=ready,
    )
    assert await service.application_state_binding() is None
    await settled(service)
    binding = await service.application_state_binding()
    assert binding == (service._project.common_git_dir, service._project.project_id)
    assert seen == [binding]
    original = service._project
    service._project = replace(original, project_id="untrusted")
    with pytest.raises(WorkspaceError, match="identity changed"):
        await service.application_state_binding()
    service._project = original
    await service.close()


@pytest.mark.asyncio
async def test_prepare_retries_failed_bootstrap_without_review_and_keeps_its_reason(
    tmp_path,
):
    from bridge.project_service import ProjectService
    from bridge.tests.test_workspace import git

    root = repository(tmp_path)
    head = git(root, "rev-parse", "HEAD")
    blocker = root / ".git" / "plaza"
    blocker.write_text("not a directory")
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "memory_unavailable"

    output = await service.interact_setup("systems-architect", "retry")
    assert "memory_unavailable" in output
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "memory_unavailable"

    blocker.unlink()
    output = await service.interact_setup("systems-architect", "retry")
    assert "ready" in output
    assert service.snapshot()["stage"] == "ready"
    assert service.snapshot()["reason"] is None
    assert service.require_memory().load().revision >= 1
    assert reviewer.await_count == 0
    assert git(root, "rev-parse", "HEAD") == head
    await service.close()


@pytest.mark.asyncio
async def test_a_project_that_gains_its_first_commit_is_set_up_by_asking_again(
    tmp_path,
):
    """The repository_setup_invalid guidance: ask again, no restart, no review."""
    from bridge.project_service import ProjectService
    from bridge.tests.test_workspace import git

    root = tmp_path / "project"
    root.mkdir()
    (root / "README.md").write_text("seed")
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    assert service.snapshot()["stage"] == "needs_architect"
    git(root, "init", "-b", "main")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "add", "README.md")
    git(root, "commit", "-m", "first")
    head = git(root, "rev-parse", "HEAD")

    await service.interact_setup("systems-architect", "first")
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "repository_setup_invalid"

    output = await service.interact_setup("systems-architect", "again")
    assert "ready" in output
    assert service.snapshot()["stage"] == "ready"
    assert service.snapshot()["reason"] is None
    assert reviewer.await_count == 0
    assert git(root, "rev-parse", "HEAD") == head
    await service.close()


@pytest.mark.asyncio
async def test_each_failed_bootstrap_retry_reports_its_reason_code(tmp_path):
    """PLZG-376's log line covers a Prepare retry as well as startup."""
    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza"
    blocker.write_text("not a directory")
    reasons = []
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
        on_bootstrap_failed=reasons.append,
    )
    await settled(service)
    assert reasons == ["memory_unavailable"]
    await service.interact_setup("systems-architect", "retry")
    assert reasons == ["memory_unavailable"] * 2
    blocker.unlink()
    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "ready"
    assert reasons == ["memory_unavailable"] * 2
    await service.close()


@pytest.mark.asyncio
async def test_failed_bootstrap_retry_never_rebinds_a_replaced_project(tmp_path):
    import shutil

    from bridge.project_service import ProjectService
    from bridge.tests.test_workspace import git

    root = repository(tmp_path)
    (root / ".git" / "plaza").write_text("not a directory")
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    original = service._project
    assert service.snapshot()["reason"] == "memory_unavailable"
    shutil.rmtree(root)
    root.mkdir()
    git(root, "init", "-b", "main")
    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "workspace_invalid"
    assert service._project is original
    await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["provider", "timeout"])
async def test_failed_chief_review_is_named_and_retried_by_prepare(tmp_path, failure):
    from bridge.conversation_backend import ConversationFailure
    from bridge.project_service import ProjectService

    root = tmp_path / "project"
    root.mkdir()
    calls = []

    async def review(proposal):
        calls.append(proposal)
        if len(calls) == 1:
            if failure == "provider":
                raise ConversationFailure("not signed in", "auth_error")
            await asyncio.Future()
        return dict(
            proposal_id=proposal.proposal_id,
            digest=proposal.digest,
            approved=True,
            reason="Approved retry",
        )

    service = ProjectService(
        replace(
            default_config(), workspace_root_dir=root, conversation_timeout_seconds=1
        ),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=review,
    )
    await settled(service)
    await service.interact_setup("systems-architect", "first")
    await service._setup_task
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == (
        "repository_review_failed" if failure == "provider" else "timeout"
    )
    assert not (root / ".git").exists()

    await service.interact_setup("systems-architect", "again")
    await service._setup_task
    assert len(calls) == 2
    assert service.snapshot()["stage"] == "ready"
    assert "Approved retry" in service.require_memory().load().progress
    await service.close()


@pytest.mark.asyncio
async def test_prepare_retries_after_a_partial_run_attachment(tmp_path, monkeypatch):
    from bridge import project_files
    from bridge.project_service import ProjectService

    original = project_files.atomic_replace
    failures = []

    def full_disk_for_run_marker(path, data):
        if path.parent.name == "runs" and not failures:
            failures.append(path)
            original(path, data)
            raise OSError(28, "No space left on device")
        return original(path, data)

    monkeypatch.setattr(project_files, "atomic_replace", full_disk_for_run_marker)
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=repository(tmp_path)),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    assert failures
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "memory_unavailable"
    assert not list(failures[0].parent.iterdir())

    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "ready"
    assert reviewer.await_count == 0
    await service.close()


@pytest.mark.asyncio
async def test_failed_bootstrap_retry_never_binds_a_swapped_git_directory(tmp_path):
    import shutil

    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    (root / ".git" / "plaza").write_text("not a directory")
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    original = service._project
    assert service.snapshot()["reason"] == "memory_unavailable"
    other = repository(tmp_path, "other")
    (root / ".git").rename(tmp_path / "aside.git")
    shutil.copytree(other / ".git", root / ".git")
    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "workspace_invalid"
    assert service._project is original
    assert not (root / ".git" / "plaza").exists()
    await service.close()


@pytest.mark.asyncio
async def test_failed_bootstrap_retry_never_binds_a_git_directory_swapped_mid_retry(
    tmp_path,
):
    """The swap lands after the retry's inspection and before its preparation."""
    import shutil

    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    (root / ".git" / "plaza").write_text("not a directory")
    other = repository(tmp_path, "other")
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=AsyncMock(),
    )
    await settled(service)
    assert service.snapshot()["reason"] == "memory_unavailable"
    original, identity = service._project, service._project_common_identity
    prepare = service._prepare

    async def swap_then_prepare(project, *args, **kwargs):
        (root / ".git").rename(tmp_path / "original.git")
        shutil.copytree(other / ".git", root / ".git")
        return await prepare(project, *args, **kwargs)

    service._prepare = swap_then_prepare
    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "failed"
    assert service.snapshot()["reason"] == "workspace_invalid"
    assert service._project is original
    assert service._project_common_identity == identity
    assert not (root / ".git" / "plaza").exists()
    await service.close()


@pytest.mark.asyncio
async def test_prepare_retries_after_a_run_lock_that_was_made_but_not_confirmed(
    tmp_path, monkeypatch
):
    """The run lock's directory fsync fails after the lock file exists."""
    from bridge import project_files
    from bridge.project_service import ProjectService

    original = project_files.FileLock.acquire.__func__
    failures = []

    def unconfirmed(cls, path, **kwargs):
        lock = original(cls, path, **kwargs)
        if path.parent.name == "runs" and not failures:
            failures.append(path)
            lock.close()
            raise OSError(5, "Input/output error")
        return lock

    monkeypatch.setattr(project_files.FileLock, "acquire", classmethod(unconfirmed))
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=repository(tmp_path)),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    assert failures
    assert service.snapshot()["reason"] == "memory_unavailable"
    assert not list(failures[0].parent.iterdir())

    await service.interact_setup("systems-architect", "retry")
    assert service.snapshot()["stage"] == "ready"
    assert reviewer.await_count == 0
    await service.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["ready", "failed"])
async def test_a_retry_held_by_its_storage_callback_is_one_operation_in_progress(
    tmp_path, outcome
):
    """The retry publishes its stage before the storage callback settles."""
    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza"
    blocker.write_text("not a directory")
    calls, release = [], asyncio.Event()

    async def storage():
        calls.append(service.snapshot()["stage"])
        if len(calls) > 1:
            await release.wait()

    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
        on_ready=storage,
    )
    await settled(service)
    assert calls == ["failed"]
    if outcome == "ready":
        blocker.unlink()

    # Long enough for the retry to reach its callback, which then holds it.
    loop = asyncio.get_running_loop()
    first = await service.interact_setup(
        "systems-architect", "first", deadline=loop.time() + 2
    )
    assert calls == ["failed", outcome]
    assert first == "Project preparation is in progress."
    task = service._setup_task
    second = await service.interact_setup("systems-architect", "second")
    assert "in progress" in second
    assert service._setup_task is task and len(calls) == 2
    # Anyone else is unaffected: ready is ready, and a failure is referred.
    other = await service.interact_setup("builder", "other")
    assert other is None if outcome == "ready" else "Chief Architect" in other
    release.set()
    assert outcome in await task
    assert service.snapshot()["stage"] == outcome
    assert reviewer.await_count == 0
    await service.close()


@pytest.mark.asyncio
async def test_slow_bootstrap_retry_reports_preparation_not_review(
    tmp_path, monkeypatch
):
    import time

    from bridge import project_service as module
    from bridge.project_service import ProjectService

    root = repository(tmp_path)
    blocker = root / ".git" / "plaza"
    blocker.write_text("not a directory")
    reviewer = AsyncMock()
    service = ProjectService(
        replace(default_config(), workspace_root_dir=root),
        runtime_root=tmp_path / "runtime",
        owner_run_id="run",
        reviewer=reviewer,
    )
    await settled(service)
    blocker.unlink()
    inspect = module.inspect_project

    def slow(path):
        time.sleep(0.3)
        return inspect(path)

    monkeypatch.setattr(module, "inspect_project", slow)
    deadline = asyncio.get_running_loop().time() + 0.05
    output = await service.interact_setup(
        "systems-architect", "retry", deadline=deadline
    )
    assert output == "Project preparation is in progress."
    await service._setup_task
    assert service.snapshot()["stage"] == "ready"
    assert reviewer.await_count == 0
    await service.close()
