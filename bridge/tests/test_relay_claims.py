"""Opt-in relay work claims: settings, and a domain generation's claim lifecycle."""

import asyncio
import subprocess
import threading

import pytest
import pytest_asyncio

from bridge.config import default_config
from bridge.domain_protocol import DomainCommandError
from bridge.domain_session import DomainSession
from bridge import relay_claims
from bridge.relay_claims import RelayClaims, REF_PREFIX, RETRY_SECONDS
from bridge.relay_work import RelayDown, RelayRefused
from bridge.tests.domain_fakes import (
    FakeOwner,
    FakeProjectService,
    collect_until,
    context,
    query,
)

CREDENTIAL = dict(PR_GATE_RELAY_URL="https://relay.test", PR_GATE_RELAY_TOKEN="t")


class FakeWork:
    """RelayWork's surface, recording calls; ``refuse`` and ``down`` script failures."""

    def __init__(self):
        self.holder = "bridge@test"
        self.calls = []
        self.tokens = {}
        self.refuse = {}
        self.down = set()
        self.hold_first_checkpoint = None
        self.holders = []

    def _call(self, op, ref, **fields):
        self.calls.append((op, ref, fields))
        if op in self.down:
            raise RelayDown("no answer")
        if op in self.refuse:
            raise RelayRefused(self.refuse[op], {"error": "refused"})

    def claim(self, ref, title=None, branch=None, reopen=False):
        self._call("claim", ref, branch=branch, reopen=reopen)
        self.holders.append(self.holder)
        self.tokens[ref] = 1
        return dict(token=1, tookOver=False, resume=dict(branch=None, steps=[]))

    def beat(self, ref):
        self._call("beat", ref)
        return dict(ok=True)

    def checkpoint(self, ref, text, commit=None, branch=None, notes=None):
        self._call("checkpoint", ref, text=text, commit=commit, branch=branch)
        first = self.ops().count("checkpoint") == 1
        if first and self.hold_first_checkpoint is not None:
            assert self.hold_first_checkpoint.wait(5)
        return dict(ok=True)

    def release(self, ref, outcome, text=None):
        self._call("release", ref, outcome=outcome)
        self.tokens.pop(ref, None)
        return dict(ok=True)

    def ops(self):
        return [op for op, _, _ in self.calls]


def test_from_env_is_off_unless_repo_is_set():
    assert RelayClaims.from_env({}) is None
    assert RelayClaims.from_env(dict(CREDENTIAL)) is None


@pytest.mark.parametrize(
    "environ",
    [
        dict(RELAY_WORK_REPO="owner/name", PR_GATE_RELAY_TOKEN="t"),
        dict(RELAY_WORK_REPO="owner/name", PR_GATE_RELAY_URL="https://relay.test"),
        dict(RELAY_WORK_REPO="no-slash", **CREDENTIAL),
        dict(
            RELAY_WORK_REPO="owner/name", RELAY_WORK_HOLDER="bridge@hôte", **CREDENTIAL
        ),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_HOLDER="bridge\nx", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_HOLDER="h" * 188, **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/..", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/.", **CREDENTIAL),
        dict(RELAY_WORK_REPO="own er/name", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/na?me", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name#x", **CREDENTIAL),
        dict(RELAY_WORK_REPO="-owner/name", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name/work", **CREDENTIAL),
        dict(
            RELAY_WORK_REPO="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/name",
            **CREDENTIAL,
        ),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_BEAT_SECONDS="1", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_BEAT_SECONDS="inf", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_BEAT_SECONDS="nan", **CREDENTIAL),
        dict(RELAY_WORK_REPO="owner/name", RELAY_WORK_BEAT_SECONDS="61", **CREDENTIAL),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="http://relay.test",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https://",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https:///v1",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https://user:pw@relay.test",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https://relay.test?x=1",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https://relay.test/v1",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="https://relay.test:99999",
            PR_GATE_RELAY_TOKEN="t",
        ),
        dict(
            RELAY_WORK_REPO="owner/name",
            PR_GATE_RELAY_URL="relay.test",
            PR_GATE_RELAY_TOKEN="t",
        ),
    ],
)
def test_from_env_refuses_a_half_made_setting(tmp_path, environ):
    environ["RELAY_WORK_SECRET_FILE"] = str(tmp_path / "secret")
    with pytest.raises(ValueError):
        RelayClaims.from_env(environ)


def test_an_existing_secret_file_is_made_private_and_checked(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("s" * 40)
    secret.chmod(0o644)
    environ = dict(
        RELAY_WORK_REPO="owner/name", RELAY_WORK_SECRET_FILE=str(secret), **CREDENTIAL
    )
    assert RelayClaims.from_env(environ).work.secret == "s" * 40
    assert secret.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in tmp_path.iterdir()] == ["secret"]
    secret.write_text("short")
    with pytest.raises(ValueError):
        RelayClaims.from_env(environ)
    secret.unlink()
    secret.symlink_to(tmp_path / "elsewhere")
    (tmp_path / "elsewhere").write_text("s" * 40)
    with pytest.raises(ValueError):
        RelayClaims.from_env(environ)


def test_relay_redactions_cover_secrets_and_only_a_real_client_id():
    from bridge.server import _relay_redactions

    short = dict(PR_GATE_RELAY_CLIENT_ID="bridge", PR_GATE_RELAY_CLIENT_SECRET="s" * 40)
    assert _relay_redactions(short) == ("s" * 40, "")
    real = dict(short, PR_GATE_RELAY_CLIENT_ID="0123456789abcdef.access")
    assert "0123456789abcdef.access" in _relay_redactions(real)


def test_from_env_accepts_an_https_origin_with_a_port(tmp_path):
    environ = dict(
        RELAY_WORK_REPO="owner/name",
        RELAY_WORK_SECRET_FILE=str(tmp_path / "secret"),
        PR_GATE_RELAY_URL="https://127.0.0.1:8443/",
        PR_GATE_RELAY_TOKEN="t",
    )
    work = RelayClaims.from_env(environ).work
    assert work.endpoint == "https://127.0.0.1:8443/v1/owner/name/work"


@pytest.mark.asyncio
async def test_a_slow_relay_never_queues_checkpoints_without_bound(claimed):
    session, _, _, work = claimed
    await session.start()
    # Start swapped in the claim's own copy of the client (holder digest).
    live = session._claim.work
    live.hold_first_checkpoint = threading.Event()
    for n in range(25):
        session._claim.queue_checkpoint(f"step {n}")
    live.hold_first_checkpoint.set()
    await session._claim.flush()
    sent = [f["text"] for op, _, f in work.calls if op == "checkpoint"]
    assert sent == [f"step {n}" for n in range(20)]


@pytest.mark.asyncio
async def test_a_relay_outage_cannot_hold_stop_past_its_limit(claimed, monkeypatch):
    session, _, _, work = claimed
    monkeypatch.setattr("bridge.relay_claims.FLUSH_SECONDS", 0.2)
    await session.start()
    # Start swapped in the claim's own copy of the client (holder digest).
    live = session._claim.work
    live.hold_first_checkpoint = threading.Event()
    session._claim.queue_checkpoint("stuck")
    session._claim.queue_checkpoint("behind it")
    started = asyncio.get_running_loop().time()
    await session.stop()
    assert asyncio.get_running_loop().time() - started < 3
    assert session.clean_inactive
    live.hold_first_checkpoint.set()
    await asyncio.sleep(0.05)
    assert "behind it" not in [f.get("text") for _, _, f in work.calls]
    # A checkpoint may still have been in flight, so Stop let the claim lapse.
    assert "release" not in work.ops()


@pytest.mark.asyncio
async def test_a_checkpoint_sends_no_more_text_than_the_relay_keeps(claimed):
    session, _, _, work = claimed
    await session.start()
    session._claim.queue_checkpoint("x" * 400)
    await session._claim.flush()
    sent = [f["text"] for op, _, f in work.calls if op == "checkpoint"]
    assert sent == ["x" * 300]


def test_from_env_keeps_one_secret_per_machine(tmp_path):
    environ = dict(
        RELAY_WORK_REPO="Owner/Name",
        RELAY_WORK_SECRET_FILE=str(tmp_path / "plaza" / "secret"),
        RELAY_WORK_HOLDER="bridge@laptop",
        **CREDENTIAL,
    )
    first = RelayClaims.from_env(environ)
    second = RelayClaims.from_env(environ)
    assert first.work.secret == second.work.secret and len(first.work.secret) >= 32
    assert (tmp_path / "plaza" / "secret").stat().st_mode & 0o077 == 0
    assert first.work.endpoint == "https://relay.test/v1/owner/name/work"
    assert first.work.holder == "bridge@laptop" and first.work.runtime == "bridge"
    assert first.work.headers["cf-access-token"] == "t"


@pytest_asyncio.fixture
async def claimed(tmp_path, monkeypatch):
    service = FakeProjectService(tmp_path)
    owners = []

    def factory(*args):
        owner = FakeOwner(*args)
        owners.append(owner)
        return owner

    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", factory, raising=False)
    monkeypatch.setattr(
        "bridge.domain_session.load_agent",
        lambda agent: "definition" if agent == "backend-architect" else None,
    )
    work = FakeWork()
    session = DomainSession(
        "engineering",
        "generation",
        execution_id="execution",
        config=default_config(),
        project_service=service,
        claims=RelayClaims(work, every=0.01),
    )
    yield session, service, owners, work
    await session.stop()
    service.close()


class Clock:
    """Stands in for the time module in relay_claims; asyncio keeps the real one."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(relay_claims, "time", clock)
    return clock


async def run_once(session, request="run", flush=True):
    packets = []

    async def emit(packet):
        packets.append(packet)

    await session.admit_query(
        query(request, task=f"Build {request}"), context=context(request), emit=emit
    )
    await collect_until(session, packets)
    async with asyncio.timeout(3):
        while session._inflight is not None or any(
            not job.done() for job in session._jobs
        ):
            await asyncio.sleep(0.001)
        if flush and session._claim is not None:
            await session._claim.flush()
    return packets[-1]


def head(path):
    return subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.mark.asyncio
async def test_a_recorder_failure_never_stalls_later_checkpoints(claimed):
    session, _, _, work = claimed
    await session.start()

    class Recorder:
        def event(self, *args, **kwargs):
            return True

        def message(self, context, role, *args, **kwargs):
            if role != "user":
                raise RuntimeError("recording failed after the terminal")

    session._recorder = Recorder()
    packets = []

    async def emit(packet):
        packets.append(packet)

    await session.admit_query(query("run-1"), context=context("run-1"), emit=emit)
    async with asyncio.timeout(3):
        while any(not job.done() for job in session._jobs):
            await asyncio.sleep(0.001)
    session._recorder = None
    assert (await run_once(session, "run-2"))["status"] == "success"
    async with asyncio.timeout(3):
        await session._claim.flush()
    texts = [f["text"] for op, _, f in work.calls if op == "checkpoint"]
    assert texts[-1] == "success (completed): Build run-2"


@pytest.mark.asyncio
async def test_the_checkpoint_follows_the_terminals_delivery(claimed):
    session, _, _, work = claimed
    await session.start()
    delivering, release = asyncio.Event(), asyncio.Event()
    packets = []

    async def emit(packet):
        if packet["type"] == "domain_result":
            delivering.set()
            await release.wait()
        packets.append(packet)

    await session.admit_query(query(), context=context(), emit=emit)
    async with asyncio.timeout(3):
        await delivering.wait()
    await asyncio.sleep(0.05)
    assert "checkpoint" not in work.ops()  # nothing reaches the relay yet
    release.set()
    await collect_until(session, packets)
    async with asyncio.timeout(3):
        while any(not job.done() for job in session._jobs):
            await asyncio.sleep(0.001)
    await session._claim.flush()
    assert work.ops().count("checkpoint") == 1


@pytest.mark.asyncio
async def test_checkpoints_keep_each_runs_head_and_arrive_in_order(claimed):
    session, service, _, work = claimed
    await session.start()
    # Start swapped in the claim's own copy of the client (holder digest).
    live = session._claim.work
    live.hold_first_checkpoint = threading.Event()
    path = service.workspace.worktree_path
    first_head = head(path)
    assert (await run_once(session, "run-1", flush=False))["status"] == "success"
    # The next Run moves the worktree while the first checkpoint is in flight.
    subprocess.run(
        ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t"]
        + ["-c", "core.hooksPath=/dev/null", "commit", "--allow-empty", "-qm", "b"],
        check=True,
    )
    second_head = head(path)
    assert (await run_once(session, "run-2", flush=False))["status"] == "success"
    live.hold_first_checkpoint.set()
    await session._claim.flush()
    sent = [f for op, _, f in work.calls if op == "checkpoint"]
    assert [f["commit"] for f in sent] == [first_head, second_head]
    assert [f["text"] for f in sent] == [
        "success (completed): Build run-1",
        "success (completed): Build run-2",
    ]
    await session.stop()
    assert work.ops()[-1] == "release"


@pytest.mark.asyncio
async def test_start_claims_runs_checkpoint_and_stop_releases_paused(claimed):
    session, service, owners, work = claimed
    await session.start()
    ref = REF_PREFIX + "engineering"
    op, claimed_ref, fields = work.calls[0]
    assert (op, claimed_ref) == ("claim", ref)
    assert fields == dict(branch=service.workspace.branch, reopen=True)
    await asyncio.sleep(0.05)
    assert "beat" in work.ops()
    result = await run_once(session)
    assert result["status"] == "success"
    checkpoint = next(f for op, _, f in work.calls if op == "checkpoint")
    assert checkpoint["text"] == "success (completed): Build run"
    assert checkpoint["branch"] == service.workspace.branch
    assert checkpoint["commit"] and len(checkpoint["commit"]) == 40
    await session.stop()
    assert work.calls[-1] == ("release", ref, dict(outcome="paused"))
    beats = work.ops().count("beat")
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == beats


@pytest.mark.asyncio
async def test_a_claim_held_elsewhere_refuses_start_and_frees_the_workspace(claimed):
    session, service, owners, work = claimed
    work.refuse["claim"] = 423
    with pytest.raises(DomainCommandError) as error:
        await session.start()
    assert error.value.code == "work_claimed"
    assert not owners or not owners[0].started.is_set()
    await session.stop()
    assert session.clean_inactive and service.capacity is None
    assert "release" not in work.ops()


@pytest.mark.asyncio
async def test_the_holder_names_the_checkout_so_two_checkouts_never_share(claimed):
    session, service, _, work = claimed
    await session.start()
    await session.stop()
    claims = RelayClaims(work, every=60)
    again = claims.for_domain("engineering")
    other = claims.for_domain("engineering")
    await again.claim(place=str(service.workspace.project_root))
    await other.claim(place="/elsewhere/another-checkout")
    await again.claim(place=str(service.workspace.project_root))
    first, renewed, elsewhere, repeated = work.holders
    assert repeated == renewed  # a repeated claim never stacks suffixes
    assert first == renewed and first.startswith("bridge@test:")
    assert elsewhere != first and elsewhere.startswith("bridge@test:")
    assert work.holder == "bridge@test"  # the shared settings are untouched
    for claim in (again, other):
        await claim.close(release=False)


@pytest.mark.asyncio
async def test_a_refused_credential_refuses_start(claimed):
    session, _, _, work = claimed
    work.refuse["claim"] = 403
    with pytest.raises(DomainCommandError) as error:
        await session.start()
    assert error.value.code == "relay_refused"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [dict(ok=True), dict(token="1"), dict(token=True), ValueError("unexpected shape")],
)
async def test_an_unreadable_claim_answer_refuses_start(claimed, monkeypatch, answer):
    session, service, _, work = claimed

    def claim(ref, title=None, branch=None, reopen=False):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(work, "claim", claim)
    with pytest.raises(DomainCommandError) as error:
        await session.start()
    assert error.value.code == "relay_refused"
    await session.stop()
    assert session.clean_inactive and service.capacity is None


async def refused_run(session, request):
    """Admit a Run the bridge refuses; admission settles once the error is sent."""
    packets = []

    async def emit(packet):
        packets.append(packet)

    await session.admit_query(
        query(request, task=f"Build {request}"), context=context(request), emit=emit
    )
    assert session._inflight is None
    return packets[-1]


async def lose(session, work):
    """Have the relay refuse a beat, as for a lapsed or taken-over claim."""
    work.refuse["beat"] = 409
    async with asyncio.timeout(3):
        while session._claim.state != "lost":
            await asyncio.sleep(0.005)
    del work.refuse["beat"]


@pytest.mark.asyncio
async def test_a_relay_that_does_not_answer_never_stops_local_work(claimed):
    session, _, owners, work = claimed
    work.down.add("claim")
    await session.start()
    assert session.snapshot()["work_claim"] == "unclaimed"
    assert (await run_once(session))["status"] == "success"
    await session.stop()
    # The Run tried to claim before it started, and ran unclaimed all the same.
    assert work.ops() == ["claim", "claim"]


@pytest.mark.asyncio
async def test_a_relay_that_answers_later_is_claimed_before_the_next_run(claimed):
    session, _, _, work = claimed
    work.down.add("claim")
    await session.start()
    work.down.clear()
    assert (await run_once(session))["status"] == "success"
    assert session.snapshot()["work_claim"] == "held"
    assert "checkpoint" in work.ops()


@pytest.mark.asyncio
async def test_a_lost_claim_stops_beating_and_records_nothing_more(claimed):
    session, _, _, work = claimed
    work.refuse["beat"] = 409
    await session.start()
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == 1
    assert session.snapshot()["work_claim"] == "lost"
    work.down.add("claim")  # so the next Run can't take it back
    assert (await run_once(session))["status"] == "success"
    await session.stop()
    assert "checkpoint" not in work.ops() and "release" not in work.ops()


@pytest.mark.asyncio
async def test_a_lost_claim_never_interrupts_the_running_run(claimed):
    session, _, owners, work = claimed
    await session.start()
    packets = []

    async def emit(packet):
        packets.append(packet)

    gate = owners[0].execute_gate = asyncio.Event()
    await session.admit_query(query("long"), context=context("long"), emit=emit)
    await owners[0].executing.wait()
    await lose(session, work)
    claims = work.ops().count("claim")
    gate.set()
    await collect_until(session, packets)
    assert packets[-1]["type"] == "domain_result"
    assert packets[-1]["status"] == "success"
    # Nothing tried to claim again while that Run was going.
    assert work.ops().count("claim") == claims


@pytest.mark.asyncio
async def test_a_lost_claim_is_claimed_again_before_the_next_run(claimed):
    session, service, _, work = claimed
    await session.start()
    first = work.holders[0]
    await lose(session, work)
    assert session.snapshot()["work_claim"] == "lost"
    assert (await run_once(session))["status"] == "success"
    assert work.ops().count("claim") == 2
    op, _, fields = [c for c in work.calls if c[0] == "claim"][1]
    assert fields == dict(branch=service.workspace.branch, reopen=True)
    assert work.holders[1] == first  # same holder and place as Start
    assert session.snapshot()["work_claim"] == "held"
    assert "checkpoint" in work.ops()  # the Run after the re-claim records again
    # One beat loop only: at every=0.01 s, two loops would beat about twice as often.
    before = work.ops().count("beat")
    await asyncio.sleep(0.2)
    assert work.ops().count("beat") - before <= 25
    assert session._claim._beats is not None and not session._claim._beats.done()
    await session.stop()
    assert work.ops()[-1] == "release"


@pytest.mark.asyncio
async def test_a_claim_taken_by_another_runtime_refuses_the_run_not_the_session(
    claimed,
):
    session, _, owners, work = claimed
    await session.start()
    await lose(session, work)
    work.refuse["claim"] = 423
    packet = await refused_run(session, "refused")
    assert packet["type"] == "domain_error"
    assert packet["error_type"] == "work_claimed"
    assert owners[0].calls == []  # the refused Run never reached the SDK
    assert session.can_run and session.snapshot()["state"] == "active"
    assert session.snapshot()["work_claim"] == "lost"
    # Once the other runtime lets go, the next Run claims it and runs.
    del work.refuse["claim"]
    assert (await run_once(session, "after"))["status"] == "success"
    assert session.snapshot()["work_claim"] == "held"
    await session.stop()
    assert session.clean_inactive


@pytest.mark.asyncio
async def test_a_refused_credential_at_admission_refuses_the_run(claimed):
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)
    work.refuse["claim"] = 403
    packet = await refused_run(session, "refused")
    assert packet["error_type"] == "relay_refused"
    assert session.can_run


@pytest.mark.asyncio
async def test_a_relay_down_at_admission_runs_unclaimed_and_retries_next_time(
    claimed, clock
):
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)
    work.down.add("claim")
    assert (await run_once(session, "one"))["status"] == "success"
    assert session.snapshot()["work_claim"] == "lost"
    assert work.ops().count("claim") == 2
    work.down.clear()
    clock.now += RETRY_SECONDS
    assert (await run_once(session, "two"))["status"] == "success"
    assert work.ops().count("claim") == 3
    assert session.snapshot()["work_claim"] == "held"


@pytest.mark.asyncio
async def test_while_the_relay_stays_down_runs_in_the_wait_ask_once(claimed, clock):
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)
    work.down.add("claim")
    assert (await run_once(session, "one"))["status"] == "success"
    assert (await run_once(session, "two"))["status"] == "success"
    clock.now += RETRY_SECONDS - 1
    assert (await run_once(session, "three"))["status"] == "success"
    assert work.ops().count("claim") == 2  # Start's, then one re-claim
    assert session.snapshot()["work_claim"] == "lost"
    clock.now += 1
    assert (await run_once(session, "four"))["status"] == "success"
    assert work.ops().count("claim") == 3  # the wait is over: asked again
    assert (await run_once(session, "five"))["status"] == "success"
    assert work.ops().count("claim") == 3  # and that no answer starts a new wait
    assert "checkpoint" not in work.ops()


@pytest.mark.asyncio
async def test_the_wait_is_30_seconds_from_the_reclaims_no_answer(
    claimed, clock, monkeypatch
):
    """The 30 s that PROTOCOL.md and both Godot notices state, not the constant."""
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)

    def timed_out(ref, title=None, branch=None, reopen=False):
        work.calls.append(("claim", ref, dict(branch=branch, reopen=reopen)))
        clock.now += 10  # the client's timeout passes before there is no answer
        raise RelayDown("no answer")

    monkeypatch.setattr(work, "claim", timed_out)
    assert (await run_once(session, "one"))["status"] == "success"
    assert work.ops().count("claim") == 2
    answered = clock.now
    clock.now = answered + 29.999
    assert (await run_once(session, "two"))["status"] == "success"
    assert work.ops().count("claim") == 2  # counted from the no answer, not the ask
    clock.now = answered + 30
    assert (await run_once(session, "three"))["status"] == "success"
    assert work.ops().count("claim") == 3  # 30 s after the no answer: asked again


@pytest.mark.asyncio
async def test_after_the_wait_a_returned_relay_is_claimed_and_beats_resume(
    claimed, clock
):
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)
    work.down.add("claim")
    assert (await run_once(session, "one"))["status"] == "success"
    work.down.clear()
    assert (await run_once(session, "two"))["status"] == "success"
    assert work.ops().count("claim") == 2  # back, but inside the wait
    assert session.snapshot()["work_claim"] == "lost"
    clock.now += RETRY_SECONDS
    beats = work.ops().count("beat")
    assert (await run_once(session, "three"))["status"] == "success"
    assert work.ops().count("claim") == 3
    assert session.snapshot()["work_claim"] == "held"
    texts = [f["text"] for op, _, f in work.calls if op == "checkpoint"]
    assert texts == ["success (completed): Build three"]
    async with asyncio.timeout(3):
        while work.ops().count("beat") == beats:
            await asyncio.sleep(0.005)
    # Held again, the wait is gone: a claim lost now is asked for on the next Run.
    await lose(session, work)
    assert (await run_once(session, "four"))["status"] == "success"
    assert work.ops().count("claim") == 4
    await session.stop()
    assert work.ops()[-1] == "release"


@pytest.mark.asyncio
async def test_a_refused_reclaim_starts_no_wait(claimed, clock):
    session, _, _, work = claimed
    await session.start()
    await lose(session, work)
    work.refuse["claim"] = 423
    assert (await refused_run(session, "refused"))["error_type"] == "work_claimed"
    assert (await refused_run(session, "again"))["error_type"] == "work_claimed"
    assert work.ops().count("claim") == 3  # each Run asked; no answer was missing
    del work.refuse["claim"]
    assert (await run_once(session, "after"))["status"] == "success"
    assert session.snapshot()["work_claim"] == "held"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        RelayRefused(403, {"error": "refused"}),
        dict(ok=True),
        ValueError("unexpected shape"),
    ],
    ids=["403", "no token", "unexpected shape"],
)
async def test_a_reclaim_answer_the_bridge_cannot_use_starts_no_wait(
    claimed, clock, monkeypatch, answer
):
    session, _, owners, work = claimed
    await session.start()
    await lose(session, work)

    def unusable(ref, title=None, branch=None, reopen=False):
        work.calls.append(("claim", ref, dict(branch=branch, reopen=reopen)))
        if isinstance(answer, Exception):
            raise answer
        return answer

    with monkeypatch.context() as patch:
        patch.setattr(work, "claim", unusable)
        assert (await refused_run(session, "refused"))["error_type"] == "relay_refused"
        assert (await refused_run(session, "again"))["error_type"] == "relay_refused"
    assert work.ops().count("claim") == 3  # each Run asked; neither ran unclaimed
    assert owners[0].calls == []
    assert (await run_once(session, "after"))["status"] == "success"
    assert session.snapshot()["work_claim"] == "held"


@pytest.mark.asyncio
async def test_a_relay_down_at_start_starts_no_wait(claimed, clock):
    session, _, _, work = claimed
    work.down.add("claim")
    await session.start()
    assert (await run_once(session, "one"))["status"] == "success"
    assert work.ops().count("claim") == 2  # Start's no-answer: the Run still asks
    assert (await run_once(session, "two"))["status"] == "success"
    assert work.ops().count("claim") == 2  # the Run's no-answer starts the wait


@pytest.mark.asyncio
async def test_a_stop_during_a_reclaim_waits_and_releases_what_it_claimed(
    claimed, monkeypatch
):
    session, _, owners, work = claimed
    await session.start()
    await lose(session, work)
    # A re-claim copies the shared settings client, so patch that one.
    answer, entered = threading.Event(), threading.Event()
    claim = work.claim

    def slow_claim(*args, **kwargs):
        entered.set()
        assert answer.wait(5)
        return claim(*args, **kwargs)

    monkeypatch.setattr(work, "claim", slow_claim)
    packets = []

    async def emit(packet):
        packets.append(packet)

    admitting = asyncio.create_task(
        session.admit_query(query("late"), context=context("late"), emit=emit)
    )
    assert await asyncio.to_thread(entered.wait, 5)
    stopping = asyncio.create_task(session.stop())
    await asyncio.sleep(0.05)
    assert not stopping.done()  # Stop waits for the relay's answer
    answer.set()
    await stopping
    await admitting
    assert session.clean_inactive
    assert owners[0].calls == []  # the Run never started
    assert work.ops()[-1] == "release"  # the late claim was released, not leaked
    beats = work.ops().count("beat")
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == beats


async def lose_by_checkpoint(claim, work):
    """Lose the claim through a refused checkpoint: the beat loop is still asleep."""
    work.refuse["checkpoint"] = 409
    await claim.checkpoint("step")
    del work.refuse["checkpoint"]
    assert claim.state == "lost"
    assert claim._beats is not None and not claim._beats.done()


@pytest.mark.asyncio
async def test_a_stop_while_a_reclaim_stops_old_beats_still_releases():
    # DomainClaim on its own: close() lands while reclaim() waits for the old
    # beat loop to end, before any relay call. It must still see the re-claim.
    work = FakeWork()
    claim = RelayClaims(work, every=0.01).for_domain("engineering")
    await claim.claim(branch="b", place="/tmp/place")
    await lose_by_checkpoint(claim, work)
    reclaiming = asyncio.create_task(claim.reclaim())
    await asyncio.sleep(0)  # parked while the old beat loop is cancelled
    await claim.close(release=True)
    await reclaiming
    assert not claim.held
    assert work.ops()[-1] == "release"
    beats = work.ops().count("beat")
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == beats


@pytest.mark.asyncio
async def test_a_claim_answered_after_stop_gave_up_waiting_is_not_beaten(
    monkeypatch,
):
    # Stop waits FLUSH_SECONDS for a re-claim, then cancels it, so an answer
    # after that is never held or beaten; the claim lapses at the relay.
    monkeypatch.setattr("bridge.relay_claims.FLUSH_SECONDS", 0.05)
    work = FakeWork()
    claim = RelayClaims(work, every=0.01).for_domain("engineering")
    await claim.claim(branch="b", place="/tmp/place")
    await lose_by_checkpoint(claim, work)
    answer = threading.Event()
    slow = work.claim

    def slow_claim(*args, **kwargs):
        assert answer.wait(5)
        return slow(*args, **kwargs)

    monkeypatch.setattr(work, "claim", slow_claim)
    reclaiming = asyncio.create_task(claim.reclaim())
    await asyncio.sleep(0.01)
    await claim.close(release=True)
    answer.set()
    with pytest.raises(asyncio.CancelledError):
        await reclaiming
    await asyncio.sleep(0.05)  # the relay's answer arrives
    assert work.ops().count("claim") == 2
    assert not claim.held and claim._beats is None
    beats = work.ops().count("beat")
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == beats


@pytest.mark.asyncio
async def test_a_reclaim_that_starts_after_stop_claims_nothing():
    work = FakeWork()
    claim = RelayClaims(work, every=0.01).for_domain("engineering")
    await claim.claim(branch="b", place="/tmp/place")
    await lose_by_checkpoint(claim, work)
    reclaiming = asyncio.create_task(claim.reclaim())  # not started yet
    await claim.close(release=True)
    assert await reclaiming is None
    await asyncio.sleep(0.05)
    assert work.ops().count("claim") == 1
    assert not claim.held and claim._beats is None


@pytest.mark.asyncio
async def test_a_reclaim_stop_gave_up_on_while_beats_end_is_never_left_held(
    monkeypatch,
):
    # Stop's timeout cancels the re-claim while the old beats are still ending,
    # and _stop_beats swallows that cancel: whatever the re-claim does next must
    # end released or unclaimed, never held and beating.
    monkeypatch.setattr("bridge.relay_claims.FLUSH_SECONDS", 0.05)
    work = FakeWork()
    claim = RelayClaims(work, every=0.01).for_domain("engineering")
    await claim.claim(branch="b", place="/tmp/place")
    await lose_by_checkpoint(claim, work)
    gate = asyncio.Event()

    async def slow_to_end():
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            await gate.wait()

    claim._beats.cancel()
    claim._beats = asyncio.create_task(slow_to_end())
    await asyncio.sleep(0)
    reclaiming = asyncio.create_task(claim.reclaim())
    await asyncio.sleep(0)
    closing = asyncio.create_task(claim.close(release=True))
    await asyncio.sleep(0.1)
    gate.set()
    await closing
    await asyncio.gather(reclaiming, return_exceptions=True)  # cancel swallowed
    # Either nothing was claimed again, or what was claimed was released.
    assert work.ops().count("claim") == 1 or work.ops()[-1] == "release"
    assert not claim.held and claim._beats is None
    ops = list(work.ops())
    await asyncio.sleep(0.05)
    assert work.ops() == ops


@pytest.mark.asyncio
async def test_a_stop_while_a_run_reclaims_after_a_lost_checkpoint(claimed):
    # Through DomainSession, _cleanup awaits every Run before close(), so close()
    # can't overtake reclaim() there. A slow-to-end old beat loop checks that
    # Stop's cancel of the Run is not swallowed while the loop is ending, and
    # that the beat loop is ended rather than orphaned.
    session, _, owners, work = claimed
    await session.start()
    claim = session._claim
    await lose_by_checkpoint(claim, work)
    gate, ending = asyncio.Event(), asyncio.Event()

    async def slow_to_end():
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            ending.set()
            await gate.wait()

    claim._beats.cancel()
    claim._beats = old = asyncio.create_task(slow_to_end())
    await asyncio.sleep(0)
    packets = []

    async def emit(packet):
        packets.append(packet)

    admitting = asyncio.create_task(
        session.admit_query(query("late"), context=context("late"), emit=emit)
    )
    async with asyncio.timeout(3):
        await ending.wait()  # the Run's re-claim is stopping the old beats
    stopping = asyncio.create_task(session.stop())
    await asyncio.sleep(0.05)
    assert not stopping.done()  # Stop waits for the re-claim it overlapped
    assert "claim" not in work.ops()[1:]  # nothing reached the relay yet
    gate.set()
    await stopping
    await admitting
    assert old.done()
    assert session.clean_inactive
    assert owners[0].calls == []  # the Run never started
    assert work.ops()[-1] == "release"
    beats = work.ops().count("beat")
    await asyncio.sleep(0.05)
    assert work.ops().count("beat") == beats


@pytest.mark.asyncio
async def test_a_stale_failure_never_marks_a_newer_claim_lost(claimed):
    session, _, _, work = claimed
    await session.start()
    claim = session._claim
    stale = claim._generation
    await lose(session, work)
    await claim.reclaim()
    claim._lose(stale)  # a beat or checkpoint begun under the old claim
    assert claim.state == "held"


@pytest.mark.asyncio
async def test_without_relay_claims_domain_state_has_no_claim_field(tmp_path):
    service = FakeProjectService(tmp_path)
    session = DomainSession(
        "engineering",
        "generation",
        execution_id="execution",
        config=default_config(),
        project_service=service,
    )
    assert "work_claim" not in session.snapshot()
    service.close()


@pytest.mark.asyncio
async def test_relay_trouble_after_start_never_fails_a_run(claimed):
    session, _, _, work = claimed
    await session.start()
    work.down.update({"beat", "checkpoint", "release"})
    assert (await run_once(session))["status"] == "success"
    await session.stop()
    assert session.clean_inactive


def test_the_client_names_itself_so_cloudflare_does_not_block_it(tmp_path):
    """urllib's default User-Agent is answered 403 "error code: 1010" (PLZG-303)."""
    from bridge.relay_work import RelayWork

    sent = {}

    class Answer:
        status = 200

        def read(self):
            return b'{"claims": []}'

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class Opener:
        def open(self, request, timeout=None):
            sent.update({k.lower(): v for k, v in request.header_items()})
            return Answer()

    environ = dict(
        RELAY_WORK_REPO="owner/name",
        RELAY_WORK_SECRET_FILE=str(tmp_path / "secret"),
        **CREDENTIAL,
    )
    work = RelayClaims.from_env(environ).work
    assert isinstance(work, RelayWork)
    work.opener = Opener()
    assert work.list() == {"claims": []}
    assert sent["user-agent"] == "relay-work-py/1"
    assert not sent["user-agent"].lower().startswith("python-urllib")
    assert sent["cf-access-token"] == "t"

    # A caller's own User-Agent wins, in its usual casing, and is sent once.
    sent.clear()
    own = RelayWork(
        "https://relay.test",
        {"User-Agent": "plaza-bridge/9", "cf-access-token": "t"},
        "owner/name",
        "bridge",
        "bridge@test",
        "s" * 32,
    )
    assert [k for k in own.headers if k.lower() == "user-agent"] == ["User-Agent"]
    own.opener = Opener()
    assert own.list() == {"claims": []}
    assert sent["user-agent"] == "plaza-bridge/9"


def test_the_client_sorts_the_same_html_page_by_status():
    """On 403 it refused; on 502 the relay is down, never a refusal (PLZG-304)."""
    import io
    import urllib.error

    from bridge.relay_work import RelayWork

    page = b"<html><body>not the relay</body></html>"

    class Opener:
        def __init__(self, status):
            self.status = status

        def open(self, request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, self.status, "", {}, io.BytesIO(page)
            )

    work = RelayWork(
        "https://relay.test",
        {"cf-access-token": "t"},
        "owner/name",
        "bridge",
        "bridge@test",
        "s" * 32,
    )
    work.opener = Opener(403)
    with pytest.raises(RelayRefused) as refused:
        work.list()
    assert refused.value.status == 403
    assert refused.value.answer == {"error": page.decode()}
    work.opener = Opener(502)
    with pytest.raises(RelayDown, match="^502: <html>"):
        work.list()


@pytest.mark.asyncio
async def test_an_older_generations_replay_never_carries_the_live_claim(
    tmp_path, monkeypatch
):
    from bridge.domain_manager import DomainManager
    from bridge.state_coordinator import StateCoordinator, LazySQLiteStateRepository
    from bridge.tests.test_domain_lifecycle_v2 import send

    service = FakeProjectService(tmp_path)
    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", FakeOwner)
    common, project = await service.application_state_binding()
    coordinator = StateCoordinator(lambda: LazySQLiteStateRepository(common, project))
    await coordinator.open()
    manager = DomainManager(
        default_config(),
        service,
        state_coordinator=coordinator,
        claims=RelayClaims(FakeWork(), every=60),
    )
    try:
        first = await send(manager, "activate_domain")
        assert first["work_claim"] == "held"
        await send(
            manager,
            "end_domain_session",
            domain_session_id=first["domain_session_id"],
        )
        second = await send(manager, "activate_domain")
        assert second["domain_session_id"] != first["domain_session_id"]
        assert manager.snapshot("engineering")["work_claim"] == "held"
        packet = await send(
            manager, "resume", domain_session_id=first["domain_session_id"], cursor="0"
        )
        assert packet["type"] == "resume_complete" and packet["state"] == "inactive"
        assert "work_claim" not in packet
    finally:
        await manager.shutdown()
        await coordinator.close()
        service.close()


@pytest.mark.asyncio
async def test_serve_builds_claims_from_the_environment_and_a_domain_holds_one(
    tmp_path, monkeypatch
):
    """The composition root, with claims on: environment → serve() → session."""
    from unittest.mock import MagicMock

    from bridge import server as server_module
    from bridge.tests.test_domain_lifecycle_v2 import send

    for name in (
        "PR_GATE_RELAY_CLIENT_ID",
        "PR_GATE_RELAY_CLIENT_SECRET",
        "RELAY_RUNTIME",
        "RELAY_WORK_BEAT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RELAY_WORK_REPO", "owner/name")
    monkeypatch.setenv("RELAY_WORK_HOLDER", "bridge@laptop")
    monkeypatch.setenv("RELAY_WORK_SECRET_FILE", str(tmp_path / "secret"))
    for name, value in CREDENTIAL.items():
        monkeypatch.setenv(name, value)
    works = []

    def relay(*args):
        work = FakeWork()
        work.args = args
        work.endpoint = f"{args[0]}/v1/{args[2]}/work"
        works.append(work)
        return work

    monkeypatch.setattr("bridge.relay_claims.RelayWork", relay)
    monkeypatch.setattr(server_module, "load_config", lambda: default_config())
    monkeypatch.setattr(server_module, "BridgeRecorder", MagicMock())
    service = FakeProjectService(tmp_path)
    monkeypatch.setattr(server_module, "ProjectService", lambda *a, **k: service)
    monkeypatch.setattr("bridge.domain_session.DomainSDKOwner", FakeOwner)
    seen = {}

    async def drive(self, *, stop_event=None):
        # In place of the listener: the same server, driven through its manager.
        try:
            await self._ensure_application_state()
            try:
                seen["start"] = await send(self.domains, "activate_domain")
                seen["started"] = [list(work.calls) for work in works]
                seen["stop"] = await send(self.domains, "deactivate_domain")
                # Shutdown stops a live session too, so Stop's calls are kept apart.
                seen["stopped"] = [list(work.calls) for work in works]
            finally:
                await self.domains.shutdown()
        finally:
            if self.application_state is not None:
                await self.application_state.close()

    monkeypatch.setattr(server_module.BridgeServer, "serve", drive)
    try:
        await server_module.serve()
    finally:
        service.close()
    assert len(works) == 1, f"serve() built {len(works)} relay clients"
    work = works[0]
    url, headers, repo, runtime, holder, secret = work.args
    assert (url, repo, runtime, holder) == (
        "https://relay.test",
        "owner/name",
        "bridge",
        "bridge@laptop",
    )
    assert headers["cf-access-token"] == "t"
    assert secret == (tmp_path / "secret").read_text().strip()
    ref = "plaza:engineering"
    (started,), (stopped,) = seen["started"], seen["stopped"]
    assert seen["start"]["type"] == "domain_state", seen["start"]
    assert seen["start"]["state"] == "active"
    assert seen["start"]["work_claim"] == "held"
    assert [call[:2] for call in started] == [("claim", ref)]
    assert seen["stop"]["type"] == "domain_state", seen["stop"]
    assert seen["stop"]["state"] == "inactive"
    assert stopped[len(started) :] == [("release", ref, dict(outcome="paused"))]


def test_a_claim_event_logs_its_own_reason():
    from bridge.relay_claims import DomainClaim

    class Recorder:
        def __init__(self):
            self.calls = []

        def event(self, name, **fields):
            self.calls.append((name, fields))

    recorder = Recorder()
    claim = DomainClaim(object(), REF_PREFIX + "core", 30, recorder)
    for reason in ("claimed", "reclaimed", "took_over", "lost", "refused_423"):
        claim._event("success", reason)
    assert [f["reason_code"] for _, f in recorder.calls] == [
        "claimed",
        "reclaimed",
        "took_over",
        "lost",
        "refused_423",
    ]
    assert all("terminal_reason" not in f for _, f in recorder.calls)
