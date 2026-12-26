"""One configured project: owned bootstrap, trusted setup, cached observations."""

import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import threading

from bridge.context import compose_context
from bridge.agents import load_agent
from bridge.agent_bindings import DOMAIN_IDS
from bridge.conversation import ConversationEngine
from bridge.conversation_backend import ExecutionMetadata
from bridge.project_memory import MemorySnapshot, ProjectMemoryStore, MemoryError
from bridge import project_files as files
from bridge.domain_run_state import settle_owned
from bridge.readiness import ReadinessService, owned_io
from bridge.repository_setup import (
    PublicationInterrupted,
    build_init_proposal,
    initialize_repository,
    parse_init_approval,
)
from bridge.workspace import (
    WorkspaceError,
    _decode,
    _identity,
    inspect_project,
    load_workspace,
    load_legacy_workspace,
    prepare_worktree,
    validate_workspace,
    git_without_filters,
)
from bridge.workspace_lease import observe_reservation

REFERRAL = "Talk to the Chief Architect to prepare this project, then come back and we can work on it."


async def review_repository(
    config, proposal, *, deadline=None, intent="", metadata=None
):
    """Fresh configured tools-disabled adapter; no history or memory preflight."""
    engine = ConversationEngine(config=config)
    definition = load_agent("systems-architect")
    if definition is None:
        raise WorkspaceError(
            "repository_approval_invalid", "Chief Architect definition is unavailable"
        )
    payload = asdict(proposal)
    payload["root"] = str(proposal.root)
    payload["player_intent"] = intent
    inspected_state = (
        "existing local Git repository with no HEAD commit"
        if proposal.unborn
        else "directory without local Git metadata"
    )
    instructions = (
        "\nAll eligible proposals have no committed history: the inspector rejects "
        "any project with a HEAD commit. In this proposal, unborn=true means "
        "existing local Git metadata with no HEAD commit; unborn=false means a "
        "non-Git directory, not an existing committed repository. "
        "Inspected project state: " + inspected_state + ". "
        "Empty seed_files permits an empty seed commit; it does not indicate "
        "existing history. Review the inspected state and supplied inventory "
        "independently; you may approve or decline. "
        "Review the exact repository initialization proposal supplied as JSON data. "
        "Initialize main and seed only the reviewed allowlist, or an empty commit if empty. "
        "Credentials, ignored/generated files, symlinks and nested repositories are excluded. "
        "Return only an object with exactly proposal_id, digest, approved (boolean), reason "
        "(UTF-8 text at most 4096 bytes). Copy the exact proposal_id and digest. "
        "Do not invoke tools or request a second human confirmation."
    )
    remaining = (
        config.conversation_timeout_seconds
        if deadline is None
        else deadline - asyncio.get_running_loop().time()
    )
    if remaining <= 0:
        raise TimeoutError()
    context_packet = await owned_io(
        compose_context,
        replace(config, workspace_root_dir=proposal.root),
        agent_id="systems-architect",
        execution_kind="chief_review",
        domain_id="core",
        project=dict(
            stage="needs_architect", project_id=getattr(proposal, "project_id", None)
        ),
        workspace=None,
        tools=[],
        permission_mode="dontAsk",
        interaction="explicit_repository_setup",
    )
    metadata = metadata if metadata is not None else ExecutionMetadata()
    metadata.context_sources = context_packet.diagnostics()
    raw = await engine._backend.complete(
        definition=definition + "\n" + context_packet.render() + instructions,
        messages=[dict(role="user", content=json.dumps(payload, ensure_ascii=True))],
        model=engine.model,
        timeout=remaining,
        max_output_tokens=config.conversation_max_output_tokens,
        metadata=metadata,
    )
    try:
        return _decode(raw.encode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        raise WorkspaceError(
            "repository_approval_invalid", "Chief Architect decision must be exact JSON"
        ) from None


class ProjectService:
    def __init__(
        self,
        config,
        *,
        runtime_root: Path,
        owner_run_id: str,
        reviewer=None,
        prepare_storage=None,
        on_ready=None,
        on_bootstrap_failed=None
    ):
        self._config, self._runtime_root, self._owner_run_id = (
            config,
            runtime_root,
            owner_run_id,
        )
        self._reviewer = reviewer
        self._prepare_storage = prepare_storage
        self._on_ready = on_ready
        self._generation = 0
        self._retrying = False
        self._on_bootstrap_failed = on_bootstrap_failed
        self._project = None
        self._project_common_identity = None
        self._workspaces = {}
        self._readiness_by_domain = {}
        self._workspace_states = {}
        # A failed Start's reason, shown while its department has no workspace.
        self._start_failures = {}
        # Orders a provisioning worker's install against a no-record settle.
        self._install_lock = threading.Lock()
        self._reservation_revisions = {}
        self._domain_tasks = {}
        self._capacity_owner = None
        # Cloud departments have their own pool, in reservation order.
        self._cloud_capacity = []
        self._memory = None
        self._bootstrap_task = self._setup_task = None
        self._attached = self._closing = False
        self._initialized = False
        self._cleanup_failed = False
        self._snapshot = dict(
            type="workspace_state",
            project_id=None,
            stage="unconfigured" if config.workspace_root_dir is None else "preparing",
            reason=None,
            architect_decision=None,
            workspace_id=None,
            project_path=(
                str(config.workspace_root_dir) if config.workspace_root_dir else None
            ),
            worktree_path=None,
            branch=None,
            changed_files=None,
            reservation=None,
            memory=dict(
                path=None, status="unavailable", revision=None, error_type=None
            ),
        )

    @property
    def owner_run_id(self):
        return self._owner_run_id

    @property
    def common_git_identity(self):
        return self._project_common_identity

    @property
    def generation(self):
        """Count of explicit bootstrap retries; storage may be retried after one."""
        return self._generation

    def note_cleanup_failure(self):
        """Latch SDK cleanup uncertainty beyond request/connection retirement."""
        self._cleanup_failed = True

    async def start(self):
        if self._bootstrap_task is None and not self._closing:
            self._bootstrap_task = asyncio.create_task(
                self._bootstrap(), name="project-bootstrap"
            )

    def snapshot(self):
        return deepcopy(self._snapshot)

    def _failure(self, error):
        memory = self._snapshot["memory"]
        if isinstance(error, MemoryError) and memory["status"] != "unsaved":
            memory.update(status="unavailable", error_type=error.code)
        self._snapshot.update(
            stage="failed",
            reason=getattr(
                error,
                "code",
                "timeout" if isinstance(error, TimeoutError) else "workspace_invalid",
            ),
        )

    async def _ready(self, retry):
        def ready_notes():
            if self._validated_project().head_commit is None:
                raise WorkspaceError(
                    "workspace_invalid", "Configured project has no commit"
                )
            return self._memory.load(owner_run_id=self.owner_run_id)

        if retry:
            # Published only now, after any replacement notes store is in
            # place: a request dispatched while the retry was still inspecting
            # must not spend it on the store being replaced.
            self._generation += 1
        if self._prepare_storage is not None:
            await self._prepare_storage()
        if self._snapshot["stage"] != "failed":
            self.publish_memory(await owned_io(ready_notes), required=True)
            self._snapshot.update(stage="ready", reason=None)
        if self._on_ready is not None:
            await self._on_ready()

    async def _bootstrap(self, *, retry=False):
        if self._config.workspace_root_dir is None:
            return

        def inspect():
            project = inspect_project(self._config.workspace_root_dir)
            if self._project is not None and (
                project.head_commit is None
                or any(
                    getattr(project, key) != getattr(self._project, key)
                    for key in ("root", "root_identity", "common_git_dir", "project_id")
                )
                or _identity(project.common_git_dir) != self._project_common_identity
            ):
                # A retry may not rebind state opened by an earlier attempt.
                raise WorkspaceError(
                    "workspace_invalid", "Configured project identity changed"
                )
            return project

        try:
            project = await owned_io(inspect)
            self._snapshot["project_id"] = project.project_id
            if project.head_commit is None:
                self._snapshot.update(
                    stage="needs_architect", reason="repository_setup_required"
                )
                return
            await self._prepare(project)
        except Exception as error:
            self._failure(error)
        # An inspected, prepared Git project may still have readable saved
        # application history when its independent Markdown store failed.
        if self._project is not None:
            try:
                await self._ready(retry)
            except Exception as error:
                if self._snapshot["stage"] != "failed":
                    self._failure(error)
        if (
            self._snapshot["stage"] == "failed"
            and self._on_bootstrap_failed is not None
        ):
            self._on_bootstrap_failed(self._snapshot["reason"])

    async def _prepare(self, project, setup=None):
        def prepare():
            # The binding an earlier attempt opened state under never changes:
            # a Git directory swapped in at the same path, even between the
            # retry's inspection and this step, is refused here, before
            # anything is written, and by every later validation.
            identity = _identity(project.common_git_dir)
            if self._project_common_identity not in (None, identity):
                raise WorkspaceError(
                    "workspace_invalid", "Configured project identity changed"
                )
            self._project = project
            self._project_common_identity = identity
            if self._attached:
                self.publish_memory(
                    self._memory.load(owner_run_id=self.owner_run_id), required=True
                )
                return
            self._memory = ProjectMemoryStore(
                project, defer_recovery=True, common_identity=identity
            )
            self._snapshot["project_id"] = project.project_id
            self._snapshot["memory"]["path"] = str(
                project.common_git_dir / "plaza/session-memory"
            )
            self.publish_memory(self._memory.initialize(), required=True)
            self._memory.attach_run(self.owner_run_id)
            self._attached = True
            if setup:
                result = self._memory.checkpoint_setup(*setup, project.head_commit)
                self.publish_memory(result)
                if not result.saved:
                    raise WorkspaceError(
                        "memory_unavailable", "Setup checkpoint was not saved"
                    )

        await owned_io(prepare)
        # Observe persisted departments without provisioning or migrating them.
        for domain_id in DOMAIN_IDS:
            try:
                found = await owned_io(self._observe_workspace, project, domain_id)
            except Exception as error:
                self._settle_failed_read(domain_id, error)
            else:
                if not found:
                    self._settle_unrecorded(domain_id)

    def _settle_unrecorded(self, domain_id):
        # Without a saved workspace the state is unprepared or a failed Start,
        # never an earlier observation; a concurrent install takes precedence.
        with self._install_lock:
            if domain_id in self._workspaces:
                return
            self._workspace_states.pop(domain_id, None)
            reason = self._start_failures.get(domain_id)
            if reason is not None:
                state = self.workspace_snapshot(domain_id)
                state.update(stage="failed", reason=reason)
                self._workspace_states[domain_id] = state

    def _settle_failed_read(self, domain_id, error):
        # Copy and write under the install lock so a workspace a Start installs
        # meanwhile keeps its identity; only its stage and reason change.
        with self._install_lock:
            state = self.workspace_snapshot(domain_id)
            state.update(
                stage="failed", reason=getattr(error, "code", "workspace_invalid")
            )
            self._workspace_states[domain_id] = state

    def _observe_workspace(self, project, domain_id):
        legacy = (
            load_legacy_workspace(project, runtime_root=self._runtime_root)
            if domain_id == "core"
            else None
        )
        workspace = legacy or load_workspace(
            project, domain_id=domain_id, runtime_root=self._runtime_root
        )
        if workspace is None:
            return False
        reservation = observe_reservation(workspace)
        if legacy is not None:
            # Eligibility is advisory only: never install readiness or ownership
            # for an unmigrated record. Start retains the full locked validation.
            with self._install_lock:
                if domain_id in self._workspaces:
                    return True
                state = self.workspace_snapshot(domain_id)
                state.update(
                    workspace_id=workspace.workspace_id,
                    worktree_path=str(workspace.worktree_path),
                    branch=workspace.branch,
                    stage="migration_pending",
                    reason=None,
                )
                self._workspace_states[domain_id] = state
        else:
            self._install_workspace(workspace)
            state = self._workspace_states[domain_id]
        state["reservation"] = reservation
        if reservation:
            if reservation["cleanup_failed"]:
                state.update(stage="failed", reason="cleanup_failed")
            elif legacy is not None:
                state.update(stage="failed", reason="workspace_busy")
        return True

    def _install_workspace(self, workspace):
        domain_id = workspace.domain_id
        readiness = ReadinessService(workspace, self._runtime_root, self._memory)
        with self._install_lock:
            self._start_failures.pop(domain_id, None)
            self._workspaces[domain_id] = workspace
            self._readiness_by_domain[domain_id] = readiness
            self._workspace_states[domain_id] = dict(
                domain_id=domain_id,
                project_id=workspace.project_id,
                workspace_id=workspace.workspace_id,
                stage="ready",
                reason=None,
                worktree_path=str(workspace.worktree_path),
                branch=workspace.branch,
                reservation=None,
                changed_files=None,
            )

    def workspace_snapshot(self, domain_id="core"):
        if domain_id not in DOMAIN_IDS:
            raise WorkspaceError("workspace_invalid", "Unknown department")
        state = self._workspace_states.get(domain_id)
        return (
            deepcopy(state)
            if state
            else dict(
                domain_id=domain_id,
                project_id=self._snapshot["project_id"],
                workspace_id=None,
                stage="unprepared",
                reason=None,
                worktree_path=None,
                branch=None,
                reservation=None,
                changed_files=None,
            )
        )

    @property
    def initialized(self):
        return self._initialized

    def runs_on(self, domain_id):
        return "cloud" if domain_id in self._config.cloud_domains else "local"

    def capacity_snapshot(self, domain_id=None):
        cloud = domain_id is not None and self.runs_on(domain_id) == "cloud"
        if cloud:
            limit = self._config.cloud_domain_limit
            available = len(self._cloud_capacity) < limit
            owner = None if available else self._cloud_capacity[0]
        else:
            owner = self._capacity_owner
            limit, available = 1, owner is None
        snapshot = dict(
            limit=limit,
            available=available,
            domain_id=owner.domain_id if owner else None,
            domain_session_id=owner.domain_session_id if owner else None,
        )
        if self._config.cloud_domains:
            # Without cloud departments the snapshot is exactly as before.
            snapshot["pool"] = "cloud" if cloud else "local"
        return snapshot

    def reserve_capacity(self, owner):
        if owner.runs_on == "cloud":
            if owner in self._cloud_capacity:
                return
            if len(self._cloud_capacity) >= self._config.cloud_domain_limit:
                raise WorkspaceError(
                    "capacity_limit", "Cloud execution capacity is in use"
                )
            self._cloud_capacity.append(owner)
            return
        if self._capacity_owner is not None and self._capacity_owner is not owner:
            raise WorkspaceError(
                "capacity_limit", "Execution capacity is reserved by another session"
            )
        self._capacity_owner = owner

    def release_capacity(self, owner):
        if owner.runs_on == "cloud":
            if owner in self._cloud_capacity:
                self._cloud_capacity.remove(owner)
        elif self._capacity_owner is owner:
            self._capacity_owner = None

    async def prepare_domain(self, domain_id):
        self.require_memory()
        self.workspace_snapshot(domain_id)
        if self._closing:
            raise WorkspaceError("workspace_not_ready", "Project is closing")

        async def prepare():
            def provision():
                # Configuration freezes the repository binding, not its HEAD.
                # Refresh within this owned worker so normal source commits do
                # not invalidate later Starts; retain the helper's short-window
                # inspection comparison and all persisted ownership checks.
                project = self._validated_project()
                workspace = prepare_worktree(
                    project, domain_id=domain_id, runtime_root=self._runtime_root
                )
                self._install_workspace(workspace)
                return workspace

            try:
                return await owned_io(provision)
            except Exception as error:
                with self._install_lock:
                    state = self.workspace_snapshot(domain_id)
                    state.update(
                        stage="failed",
                        reason=getattr(error, "code", "workspace_invalid"),
                    )
                    self._workspace_states[domain_id] = state
                    self._start_failures[domain_id] = state["reason"]
                raise

        task = self._domain_tasks.get(domain_id)
        if task is None or task.done():
            task = asyncio.create_task(prepare())
            self._domain_tasks[domain_id] = task
        # Retain the task through cancellation; close drains it as well.
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            try:
                await _join(task)
            except Exception:
                pass
            raise

    async def interact_setup(self, agent_id, request_id, *, deadline=None, intent=""):
        stage = self._snapshot["stage"]
        pending = agent_id == "systems-architect" and any(
            task is not None and not task.done()
            for task in (self._bootstrap_task, self._setup_task)
        )
        if stage in ("ready", "unconfigured") and not pending:
            return None
        if agent_id != "systems-architect":
            return REFERRAL
        if pending or stage in ("preparing", "reviewing", "initializing"):
            return "Project preparation or Chief Architect review is in progress."
        if self._closing or self._initialized:
            return "Project setup needs operator inspection; initialized files were preserved."
        if deadline is None:
            deadline = (
                asyncio.get_running_loop().time()
                + self._config.conversation_timeout_seconds
            )
        # A failed project is inspected again first: a committed repository
        # retries bootstrap without review, and only a project still without
        # commits reaches the Chief review.
        retry = stage == "failed"
        self._snapshot.update(
            stage="preparing" if retry else "reviewing",
            reason=None,
            architect_decision=None,
        )
        task = self._setup_task = asyncio.create_task(
            self._setup(deadline, intent, retry=retry), name="chief-project-setup"
        )
        # A caller's response budget never cancels approved initialization. The
        # service retains that task through completion and shutdown drainage.
        done, _ = await asyncio.wait(
            {task},
            timeout=max(0, deadline - asyncio.get_running_loop().time()),
        )
        if done:
            return task.result()
        if self._retrying:
            return "Project preparation is in progress."
        decision = self._snapshot["architect_decision"]
        if decision is not None and decision["approved"]:
            state = self._snapshot["stage"]
            status = (
                "initialization in progress"
                if state == "initializing"
                else "project setup " + state
            )
            return (
                "Chief Architect approval: "
                + json.dumps(decision, ensure_ascii=True)
                + ". "
                + status
                + "."
            )
        return "Chief Architect review deadline expired; no initialization was approved. Review cleanup may still be in progress."

    async def _setup(self, deadline, intent="", *, retry=False):
        if retry:
            # Until the retry and its storage callback settle, no review has
            # run, whatever stage the retry has already published.
            self._retrying = True
            try:
                await self._bootstrap(retry=True)
            finally:
                self._retrying = False
            stage = self._snapshot["stage"]
            if stage == "ready":
                return "Project bootstrap succeeded. Project workspace and memory are ready."
            if stage == "failed":
                return (
                    "Project setup failed: "
                    + self._snapshot["reason"]
                    + ". Existing files were preserved."
                )
            self._snapshot.update(stage="reviewing", reason=None)
        metadata = ExecutionMetadata()
        try:
            async with asyncio.timeout_at(deadline):
                proposal = await owned_io(
                    build_init_proposal, self._config.workspace_root_dir
                )
                try:
                    payload = (
                        await self._reviewer(proposal)
                        if self._reviewer is not None
                        else await review_repository(
                            self._config,
                            proposal,
                            deadline=deadline,
                            intent=intent,
                            metadata=metadata,
                        )
                    )
                except TimeoutError:
                    raise
                except Exception as error:
                    if getattr(error, "code", None) is not None:
                        raise
                    # A provider or sign-in failure says nothing about the
                    # project directory, so it is not a workspace failure.
                    raise WorkspaceError(
                        "repository_review_failed",
                        "Chief Architect review could not run",
                    ) from error
                approval = parse_init_approval(proposal, payload)
                if asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError()
            self._snapshot["architect_decision"] = asdict(approval)
            if not approval.approved:
                raise WorkspaceError(
                    "repository_setup_denied", "Chief Architect declined setup"
                )
            self._snapshot["stage"] = "initializing"

            def initialize():
                try:
                    project = initialize_repository(proposal, approval)
                except PublicationInterrupted:
                    self._initialized = True
                    raise
                self._initialized = True
                return project

            project = await owned_io(initialize)
            await self._prepare(project, (proposal, approval))
            await self._ready(False)
            return "Chief Architect approved setup. Project workspace and memory are ready."
        except Exception as error:
            self._failure(error)
            return (
                "Project setup failed: "
                + self._snapshot["reason"]
                + ". Existing files were preserved."
            )
        finally:
            if metadata.cleanup_failed:
                self.note_cleanup_failure()

    def _validated_project(self):
        try:
            project = inspect_project(self._project.root)
            if project.common_git_dir is None:
                raise WorkspaceError(
                    "workspace_invalid", "Configured repository missing"
                )
            identity = _identity(project.common_git_dir)
        except OSError:
            raise WorkspaceError(
                "workspace_invalid", "Configured project identity unavailable"
            ) from None
        if (
            any(
                getattr(project, key) != getattr(self._project, key)
                for key in ("root", "root_identity", "common_git_dir", "project_id")
            )
            or identity != self._project_common_identity
        ):
            raise WorkspaceError(
                "workspace_invalid", "Configured project identity changed"
            )
        return project

    async def application_state_binding(self) -> tuple[Path, str] | None:
        """Validated common-Git-directory/project identity, never client paths.

        Observing an unprepared project does no filesystem or model work. The
        returned binding is for application-state storage, not an execution lease.
        A validated prepared project keeps this read-only binding when its
        independent memory initialization failed; Start still requires ready.
        """
        if self._project is None or self._project.head_commit is None or self._closing:
            return None
        project = await owned_io(self._validated_project)
        return project.common_git_dir, project.project_id

    async def observe_application_state(self, view):
        """Protect SQL turns from legacy notes recovery after validated open.

        If SQL or notes cannot be validated, blanket recovery remains deferred.
        This policy grants neither workspace ownership nor execution readiness.
        """
        if self._memory is None:
            return

        def observe():
            project = self._validated_project()
            if view is not None and view.project_id != project.project_id:
                raise WorkspaceError(
                    "workspace_invalid", "Application state binding changed"
                )
            self._memory.set_recovery_exclusions(
                frozenset(r.turn_id for r in view.requests)
                if view is not None
                else frozenset()
            )

        try:
            await owned_io(observe)
        except MemoryError:
            # Independent unreadable notes cannot hide valid committed history.
            # The initial fail-closed exclusion policy remains in effect.
            pass

    @asynccontextmanager
    async def domain_cleanup_guard(self, domain_id):
        """Hold an existing read-only execution-lock probe through durable End.

        SQL recovery is not cleanup evidence. Resolve the selected registration
        afresh, reject any marker or foreign lock, and never provision ownership.
        """

        def acquire():
            lock = None
            try:
                project = self._validated_project()
                workspace = load_workspace(
                    project, domain_id=domain_id, runtime_root=self._runtime_root
                )
                if workspace is None:
                    raise ValueError("Selected workspace is unavailable")
                validate_workspace(workspace, runtime_root=self._runtime_root)
                path = workspace.git_dir / "plaza-execution.lock"
                with files.directory(path.parent) as parent:
                    fd = files._open(parent, path.name, os.O_RDONLY)
                    lock = files.FileLock(path, fd)
                    files.lock_exclusive(fd)
                    lock.validate()
                    if (
                        files._check(parent, "plaza-unclean.json", missing=True)
                        is not None
                    ):
                        raise ValueError("Selected workspace requires cleanup")
                    validate_workspace(workspace, runtime_root=self._runtime_root)
                    lock.validate()
                return lock
            except Exception:
                if lock is not None:
                    lock.close()
                raise WorkspaceError(
                    "cleanup_failed",
                    "Workspace requires confirmed cleanup or operator inspection",
                ) from None

        lock, cancelled = await settle_owned(owned_io(acquire))
        try:
            if cancelled:
                raise asyncio.CancelledError()
            yield
        finally:
            _, cancelled = await settle_owned(owned_io(lock.close))
            if cancelled:
                raise asyncio.CancelledError()

    async def prepare_memory_turn(self, turn):
        """Project-only extras admission; never provisions a department worktree."""
        memory = self.require_memory()

        def prepare():
            project = self._validated_project()
            if any(
                getattr(memory.workspace, key) != value
                for key, value in (
                    ("project_id", project.project_id),
                    ("common_git_dir", project.common_git_dir),
                    ("project_root", project.root),
                    ("source_identity", project.root_identity),
                )
            ):
                raise WorkspaceError(
                    "workspace_invalid", "Project memory binding changed"
                )
            if turn.domain_id is not None or turn.workspace_id is not None:
                raise WorkspaceError(
                    "workspace_invalid", "Extra turn has a workspace binding"
                )
            return memory.begin_turn(turn)

        return await owned_io(prepare)

    def require_workspace(self, domain_id="core"):
        self.require_memory()
        workspace = self._workspaces.get(domain_id)
        if workspace is None:
            raise WorkspaceError(
                "workspace_not_ready", "Explicit Start must prepare this department"
            )
        return workspace

    def require_memory(self):
        if self._snapshot["stage"] != "ready" or self._memory is None:
            code = (
                "workspace_unconfigured"
                if self._config.workspace_root_dir is None
                else "workspace_not_ready"
            )
            raise WorkspaceError(code, REFERRAL)
        return self._memory

    def require_readiness(self, domain_id="core"):
        self.require_workspace(domain_id)
        return self._readiness_by_domain[domain_id]

    def publish_reservation(self, lease):
        self._reservation_revisions[lease.domain_id] = (
            self._reservation_revisions.get(lease.domain_id, 0) + 1
        )
        state = self._workspace_states[lease.domain_id]
        state["reservation"] = dict(
            domain_id=lease.domain_id,
            domain_session_id=lease.domain_session_id,
            cleanup_failed=False,
        )

    def publish_cleanup(self, lease, *, clean):
        state = self._workspace_states[lease.domain_id]
        reservation = state["reservation"]
        if (
            reservation is None
            or reservation["domain_session_id"] != lease.domain_session_id
        ):
            return
        if clean and not lease.held:
            state["reservation"] = None
        elif not clean:
            reservation["cleanup_failed"] = True
        else:
            return
        self._reservation_revisions[lease.domain_id] = (
            self._reservation_revisions.get(lease.domain_id, 0) + 1
        )

    def publish_memory(self, result, *, required=False):
        value = self._snapshot["memory"]
        if isinstance(result, MemorySnapshot) or result.saved:
            if value["revision"] is not None and result.revision < value["revision"]:
                if required:
                    raise MemoryError(
                        "memory_unavailable", "Project notes revision regressed"
                    )
                return
            value.update(status="saved", revision=result.revision, error_type=None)
        else:
            value.update(status="unsaved", error_type=result.error_type)

    async def refresh_snapshot(self, domain_id=None):
        if domain_id is None:
            return self.snapshot()
        workspace = self._workspaces.get(domain_id)
        if workspace is None:
            if self._project is not None:
                try:
                    found = await owned_io(
                        lambda: self._observe_workspace(
                            self._validated_project(), domain_id
                        )
                    )
                except Exception as error:
                    self._settle_failed_read(domain_id, error)
                else:
                    if not found:
                        self._settle_unrecorded(domain_id)
            return self.workspace_snapshot(domain_id)

        def observe():
            validate_workspace(workspace, runtime_root=self._runtime_root)
            reservation = observe_reservation(workspace)
            cap = 256 * 1024
            output = git_without_filters(
                workspace.worktree_path,
                "status",
                "--porcelain=v1",
                "-z",
                "--untracked-files=normal",
                timeout=5,
                max_output_bytes=cap,
            )
            truncated = len(output.encode("utf-8", "surrogateescape")) >= cap
            records = output.split("\0")[:-1]
            count = untracked = index = 0
            while index < len(records):
                entry = records[index]
                count += 1
                untracked += entry.startswith("??")
                index += 2 if "R" in entry[:2] or "C" in entry[:2] else 1
            return reservation, dict(
                total=count,
                tracked=count - untracked,
                untracked=untracked,
                truncated=truncated,
            )

        reservation_revision = self._reservation_revisions.get(domain_id, 0)
        try:
            reservation, changed = await owned_io(observe)
            # Lifecycle publications take precedence over observations started
            # before reservation acquisition or cleanup completed.
            if self._reservation_revisions.get(domain_id, 0) == reservation_revision:
                self._workspace_states[domain_id]["reservation"] = reservation
            reservation = self._workspace_states[domain_id]["reservation"]
            self._workspace_states[domain_id]["changed_files"] = changed
            uncertain = reservation is not None and reservation["cleanup_failed"]
            self._workspace_states[domain_id].update(
                stage="failed" if uncertain else "ready",
                reason="cleanup_failed" if uncertain else None,
            )
        except Exception as error:
            self._workspace_states[domain_id].update(
                stage="failed", reason=getattr(error, "code", "workspace_invalid")
            )
        return self.workspace_snapshot(domain_id)

    async def close(self):
        self._closing = True
        for task in (self._bootstrap_task, self._setup_task):
            if task is not None:
                await _join(task)
        for task in self._domain_tasks.values():
            try:
                await _join(task)
            except Exception:
                pass
        if self._cleanup_failed:
            raise RuntimeError("SDK cleanup failed; project ownership retained")
        if self._attached:
            await owned_io(self._memory.detach_run, self.owner_run_id)
            self._attached = False


async def _join(task):
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
        except Exception:
            break
    return task.result()
