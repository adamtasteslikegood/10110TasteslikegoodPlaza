"""Relay work claims for domain sessions: on when this machine holds a credential.

The RELAY setting picks the relay (``relay_settings``): ``on`` reads relay.env in
~/.config/plaza, ``local`` reads relay-local.env there, ``off`` never connects. A
missing file means no claims, not an error. RELAY_WORK_REPO in the environment
replaces relay.env.

Each domain is one claim, ref ``plaza:<domain_id>``, on the work board of the repo
named by RELAY_WORK_REPO (``owner/name``) at the relay pinned by PR_GATE_RELAY_URL.
The credential is pr-lifecycle's: PR_GATE_RELAY_CLIENT_ID and
PR_GATE_RELAY_CLIENT_SECRET (an Access service token) or PR_GATE_RELAY_TOKEN.

Start claims the domain, a background task beats while the generation lives, each
finished Run records a checkpoint (its status, the workspace branch and commit),
and a clean Stop releases the claim as paused. The relay coordinates who works a
domain across runtimes; SQLite stays the bridge's record of the session.

A relay that does not answer never stops local work: the session runs unclaimed.
A claim live under another holder, or a refused credential, refuses Start.
A claim lost later never interrupts the running Run; a later Run claims again
first (none asks in the RETRY_SECONDS after a re-claim gets no answer), and is
refused alone, not the session, when another runtime holds it.
"""

import asyncio
import copy
import hashlib
import math
import os
import re
import shlex
import socket
import ssl
import stat
import tempfile
import time
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from bridge.relay_work import (
    RelayDown,
    RelayRefused,
    RelayWork,
    _NoRedirect,
    new_secret,
)

REF_PREFIX = "plaza:"
MAX_BEAT_SECONDS = 60
# The relay cuts a step's text at 300 characters and a holder at 200 (work.ts
# TEXT_MAX, FIELD_MAX). The bridge sends no more than the relay keeps, and its
# holder setting leaves room for the ":<12 hex>" checkout digest.
TEXT_MAX = 300
HOLDER_MAX = 200 - 13
# A relay outage must neither grow the queue without bound nor stall Stop: at
# most this many checkpoints wait to be sent, and Stop waits this long for them.
QUEUE_MAX = 20
FLUSH_SECONDS = 15.0
# After a re-claim gets no answer, later Runs go ahead unclaimed without asking
# for this long, so an outage costs one failed re-claim attempt per wait, not
# one per Run.
RETRY_SECONDS = 30.0
# GitHub's own name rules, so the repo can't reshape the claim endpoint's path.
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")
CONFIG_DIR = Path.home() / ".config" / "plaza"
DEFAULT_SECRET_FILE = CONFIG_DIR / "relay-work-secret"
# One credential file per RELAY mode; "off" has none.
RELAY_FILES = {"on": "relay.env", "local": "relay-local.env"}
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
# Tuning, never a credential or an address, so the environment may set it.
_OPTIONS = ("RELAY_WORK_HOLDER", "RELAY_WORK_BEAT_SECONDS", "RELAY_WORK_SECRET_FILE")
_FILE_KEYS = frozenset(
    {
        "PR_GATE_RELAY_URL",
        "PR_GATE_RELAY_CLIENT_ID",
        "PR_GATE_RELAY_CLIENT_SECRET",
        "PR_GATE_RELAY_TOKEN",
        "RELAY_RUNTIME",
        "RELAY_WORK_REPO",
        "SSL_CERT_FILE",
        *_OPTIONS,
    }
)


# NAME=text inside a value: no relay setting's value has that shape.
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\s*=\s*[^=\s]")
# All a relay address may be, so that it is safe to show and to resolve.
_ORIGIN = re.compile(
    r"https://(?:[a-z0-9.-]+|\[[0-9a-f:.]+\])(?::[0-9]+)?/?", re.IGNORECASE
)


class ClaimRefused(Exception):
    """Start must not proceed: ``code`` is a domain protocol error code."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


class _FileSettings(dict):
    """Settings read from a file, with the line each one came from."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.lines: dict[str, int] = {}
        # RELAY is "local": the client must not leave this machine.
        self.local = False


def _located(settings: Mapping[str, str], error: ValueError) -> ValueError:
    """The error with its setting's file and line, if the setting came from a file."""
    message = str(error)
    line = getattr(settings, "lines", {}).get(message.partition(" ")[0])
    if line is None:
        return error
    return ValueError(f"{message} ({settings.path} line {line})")


def _read_settings(path: Path) -> _FileSettings | None:
    """The relay names in a shell-style env file, or None when there is no file.

    The relay's own ``export NAME=value`` files work as they are. Nothing is run or
    expanded, other names are ignored, and errors name a line, never its text.
    """
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{path} must be a regular file")
    if stat.S_IMODE(info.st_mode) & 0o077:
        os.chmod(path, 0o600)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{path} could not be read") from None
    values = _FileSettings(path)
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(("#", "unset ")):
            continue
        name, equals, raw = line.removeprefix("export ").partition("=")
        try:
            words = shlex.split(raw, comments=True)
        except ValueError:
            words = None
        if not equals or words is None or len(words) > 1:
            raise ValueError(f"{path} line {number} must be NAME=value")
        value = words[0] if words else ""
        # A lost newline joins the next line, perhaps a credential under any
        # name, to this value; it must stop here, before the value is used or
        # shown anywhere. Base64 padding is not an assignment.
        if _ASSIGNMENT.search(value) or any(f"{key}=" in value for key in _FILE_KEYS):
            raise ValueError(f"{path} line {number} holds more than one setting")
        if name.strip() in _FILE_KEYS:
            values[name.strip()] = value
            values.lines[name.strip()] = number
    return values


def relay_settings(
    mode: str, environ: Mapping[str, str] | None = None
) -> tuple[Mapping[str, str], str]:
    """Settings for ``RelayClaims.from_env``, and why they are empty if they are.

    They come whole from one place, so a credential never meets another relay's
    address: the environment if it names RELAY_WORK_REPO (``on`` only), else the
    mode's file.
    """
    environ = os.environ if environ is None else environ
    if mode == "off":
        return {}, 'RELAY is "off"'
    if mode == "on" and environ.get("RELAY_WORK_REPO", "").strip():
        return environ, ""
    path = CONFIG_DIR / RELAY_FILES[mode]
    values = _read_settings(path)
    if values is None:
        return {}, f"{path} does not exist"
    if not values.get("RELAY_WORK_REPO", "").strip():
        raise ValueError(f"{path} must set RELAY_WORK_REPO")
    if mode == "local":
        url = values.get("PR_GATE_RELAY_URL", "").strip()
        try:
            _check_url(url)
        except ValueError as error:
            raise _located(values, error) from None
        if urlsplit(url).hostname not in _LOCAL_HOSTS:
            raise ValueError(f'RELAY is "local", but {path} names another machine')
        values.local = True
    for name in _OPTIONS:
        if environ.get(name):
            values[name] = environ[name]
            values.lines.pop(name, None)
    return values, ""


def _trust(work: RelayWork, cafile: str | None, *, local: bool) -> None:
    """Trust the CA a settings file names, for this client only.

    A local relay is also reached directly: the process's proxy settings would
    send a request for this machine's address to another machine.
    """
    if cafile:
        try:
            work.context = ssl.create_default_context(cafile=cafile)
        except OSError:
            raise ValueError("SSL_CERT_FILE could not be used") from None
    work.opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=work.context),
        _NoRedirect(),
        *((urllib.request.ProxyHandler({}),) if local else ()),
    )


def _secret(path: Path) -> str:
    """One secret per machine, made once, so a restarted bridge renews its claims.

    A new secret is written whole to a private temp file and linked into place,
    so a second bridge starting at the same moment never reads a partial file.
    An existing file must be a regular file; its mode is tightened to 0600.
    """
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".relay-work-secret.")
    try:
        with os.fdopen(fd, "w") as file:
            file.write(new_secret())
        try:
            os.link(temp, path)
        except FileExistsError:
            pass
    finally:
        os.unlink(temp)
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{path} must be a regular file")
    if stat.S_IMODE(info.st_mode) & 0o077:
        os.chmod(path, 0o600)
    secret = path.read_text().strip()
    if len(secret) < 32:
        raise ValueError(f"{path} must hold a secret of 32 characters or more")
    return secret


def _check_url(url: str) -> None:
    """An https origin with a host, so a bad pin fails at startup, not as 'relay down'.

    The credential travels in headers: never send it in cleartext. The client
    appends /v1/<repo>/work, and pr-lifecycle pins the same value as an origin,
    so a path, query, fragment or user-info has no place here.
    """
    try:
        parts = urlsplit(url)
        port = parts.port  # raises on a malformed port
    except ValueError:
        raise ValueError("PR_GATE_RELAY_URL is not a valid URL") from None
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("PR_GATE_RELAY_URL must be an https URL with a host")
    if (
        parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or "@" in parts.netloc
        or port == 0
        or _ORIGIN.fullmatch(url) is None
    ):
        raise ValueError(
            "PR_GATE_RELAY_URL must be a plain https origin, such as https://relay.example"
        )


def _headers(environ: Mapping[str, str]) -> dict[str, str]:
    cid = environ.get("PR_GATE_RELAY_CLIENT_ID", "")
    csecret = environ.get("PR_GATE_RELAY_CLIENT_SECRET", "")
    token = environ.get("PR_GATE_RELAY_TOKEN", "")
    if cid and csecret:
        return {"CF-Access-Client-Id": cid, "CF-Access-Client-Secret": csecret}
    if token:
        return {"cf-access-token": token}
    raise ValueError(
        "RELAY_WORK_REPO needs PR_GATE_RELAY_CLIENT_ID and "
        "PR_GATE_RELAY_CLIENT_SECRET, or PR_GATE_RELAY_TOKEN"
    )


class RelayClaims:
    """The bridge's relay settings; makes one DomainClaim per domain generation."""

    def __init__(self, work: RelayWork, *, every: float = 30.0, board: str = ""):
        self.work, self.every = work, every
        # The repo and relay claims go to, for the startup line; no credential.
        self.board = board

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None):
        """None unless RELAY_WORK_REPO is set; a half-made setting is a ValueError.

        The error names the setting, and its file and line when it came from
        one, and never shows a value: a value may be, or hold, a credential.
        """
        environ = os.environ if environ is None else environ
        try:
            return cls._from_settings(environ)
        except ValueError as error:
            raise _located(environ, error) from None

    @classmethod
    def _from_settings(cls, environ: Mapping[str, str]):
        repo = environ.get("RELAY_WORK_REPO", "").strip()
        if not repo:
            return None
        name = repo.partition("/")[2]
        if REPO.fullmatch(repo) is None or name in (".", ".."):
            raise ValueError("RELAY_WORK_REPO must be a GitHub owner/name")
        url = environ.get("PR_GATE_RELAY_URL", "").strip()
        if not url:
            raise ValueError("RELAY_WORK_REPO needs PR_GATE_RELAY_URL")
        _check_url(url)
        try:
            every = float(environ.get("RELAY_WORK_BEAT_SECONDS") or 30)
        except ValueError:
            every = math.nan
        # Beats must land well inside the relay's 120 s lease, or it lapses.
        if not (math.isfinite(every) and 5 <= every <= MAX_BEAT_SECONDS):
            raise ValueError(
                f"RELAY_WORK_BEAT_SECONDS is between 5 and {MAX_BEAT_SECONDS}"
            )
        holder = environ.get("RELAY_WORK_HOLDER") or f"bridge@{socket.gethostname()}"
        # The relay counts UTF-16 units; printable ASCII keeps one unit per
        # character, so the checkout digest always survives its cut.
        if not (holder.isascii() and holder.isprintable()):
            raise ValueError("RELAY_WORK_HOLDER must be printable ASCII")
        if len(holder) > HOLDER_MAX:
            raise ValueError(f"RELAY_WORK_HOLDER is at most {HOLDER_MAX} characters")
        headers = _headers(environ)
        runtime = environ.get("RELAY_RUNTIME") or "bridge"
        secret_file = environ.get("RELAY_WORK_SECRET_FILE")
        try:
            secret = _secret(Path(secret_file) if secret_file else DEFAULT_SECRET_FILE)
        except (OSError, ValueError):
            if not secret_file:
                raise
            # The path is a setting's value, so it is not repeated.
            raise ValueError(
                "RELAY_WORK_SECRET_FILE must be a regular file holding a secret "
                "of 32 characters or more, or a path where one can be made"
            ) from None
        try:
            work = RelayWork(url, headers, repo, runtime, holder, secret)
        except OSError:
            # The client loads the process's CA before a file's can replace it.
            raise ValueError("The process's SSL_CERT_FILE could not be used") from None
        local = getattr(environ, "local", False)
        if environ is not os.environ and (environ.get("SSL_CERT_FILE") or local):
            _trust(work, environ.get("SSL_CERT_FILE"), local=local)
        return cls(work, every=every, board=f"{repo} at {url.rstrip('/')}")

    def for_domain(self, domain_id: str, recorder=None) -> "DomainClaim":
        return DomainClaim(self.work, REF_PREFIX + domain_id, self.every, recorder)


class DomainClaim:
    """One generation's hold on its domain's claim. Never raises after Start."""

    def __init__(self, work: RelayWork, ref: str, every: float, recorder=None):
        self.work, self.ref, self.every, self._recorder = work, ref, every, recorder
        self._settings = work  # the shared RelayWork; never changed here
        self.held = False
        self.lost = False
        self.resume = None
        self._beats = None
        # Where the first claim was made, so a re-claim asks for the same thing.
        self._branch = self._place = None
        self._claimed_once = False
        # Bumped on each claim, so a beat or checkpoint begun under an older
        # claim can't mark the newer one lost.
        self._generation = 0
        # A re-claim runs as its own task, so a Stop that cancels the Run
        # waiting on it can still wait for the relay's answer and release.
        self._claiming = None
        # Set once close() stops waiting for a re-claim: nothing claimed after
        # that would be released, so no later re-claim is made or held.
        self._closed = False
        # Monotonic time before which a re-claim is not tried (RETRY_SECONDS).
        self._retry_at = None
        # Checkpoints go to the relay one at a time, in the order Runs finished.
        self._sending = None
        self._queued = 0

    def _event(self, outcome: str, reason: str):
        if self._recorder is not None:
            try:
                # reason_code keeps the claim's own reason (claimed, lost,
                # reclaimed...); terminal_reason allows only Run endings.
                self._recorder.event("work_claim", outcome=outcome, reason_code=reason)
            except Exception:
                pass

    async def claim(
        self, branch: str | None = None, place: str | None = None
    ) -> dict | None:
        """Claim the domain; ``place`` (the project checkout) joins the holder.

        Same machine and same checkout is the same holder, so a restarted bridge
        renews at once; the workspace lease already keeps one bridge per checkout.
        Another checkout of the repo on this machine is another holder and waits.
        """
        self._branch, self._place, self._claimed_once = branch, place, True
        if place is not None:
            mark = hashlib.sha256(place.encode("utf-8", "surrogatepass")).hexdigest()
            # Always from the shared settings, so a repeated claim never stacks.
            work = copy.copy(self._settings)
            work.holder = f"{self._settings.holder}:{mark[:12]}"
            work.tokens = (
                dict(self.work.tokens) if self.work is not self._settings else {}
            )
            self.work = work
        try:
            answer = await asyncio.to_thread(
                self.work.claim, self.ref, branch=branch, reopen=True
            )
        except RelayDown:
            self._event("failure", "relay_down")
            return None
        except RelayRefused as error:
            self._event("failure", f"refused_{error.status}")
            raise ClaimRefused(
                "work_claimed" if error.status == 423 else "relay_refused", str(error)
            ) from None
        except Exception:
            # Only no answer (RelayDown) runs unclaimed. An answer this client
            # can't use may still have recorded a claim nothing would beat, so
            # Start is refused rather than risk two runtimes on one domain.
            self._event("failure", "relay_unreadable")
            raise ClaimRefused("relay_refused", "unreadable relay answer") from None
        if not isinstance(answer, dict) or type(answer.get("token")) is not int:
            self._event("failure", "relay_unreadable")
            raise ClaimRefused("relay_refused", "relay answer without a claim token")
        if self._closed:
            # Stop gave up waiting for this answer; it lapses at the relay.
            self._event("failure", "claimed_after_stop")
            return None
        reclaimed = self.lost
        self._retry_at = None
        self._generation += 1
        self.held, self.lost = True, False
        # Kept for the record; the bridge does not act on it (PROTOCOL.md).
        self.resume = answer.get("resume")
        if answer.get("tookOver"):
            reason = "took_over"
        else:
            reason = "reclaimed" if reclaimed else "claimed"
        self._event("success", reason)
        self._beats = asyncio.create_task(self._beat(self._generation))
        return answer

    @property
    def state(self) -> str:
        """``held``, ``lost`` (the relay said so) or ``unclaimed`` (no answer)."""
        if self.held:
            return "held"
        return "lost" if self.lost else "unclaimed"

    async def reclaim(self) -> dict | None:
        """Before a Run: claim again if not held, as Start did; never interrupts.

        Same holder, place and branch as Start. Held already: nothing to do.
        No answer: None, and the Run goes ahead unclaimed; so does every Run in
        the RETRY_SECONDS after it, without asking. Held by another runtime, or
        refused: ClaimRefused, and this Run must not start.
        """
        if self.held or not self._claimed_once or self._closed:
            return None
        if self._claiming is None or self._claiming.done():
            if self._retry_at is not None and time.monotonic() < self._retry_at:
                return None
            # Installed before any await, so a Stop that lands while the old
            # beat loop is ending still sees the re-claim and waits for it; and
            # a Stop's cancel lands on the shield, not inside _stop_beats.
            self._claiming = asyncio.ensure_future(self._reclaim())
        return await asyncio.shield(self._claiming)

    async def _reclaim(self):
        await self._stop_beats()
        if self._closed:
            return None
        answer = await self.claim(branch=self._branch, place=self._place)
        if answer is None and not self._closed:
            self._retry_at = time.monotonic() + RETRY_SECONDS
        return answer

    async def _stop_beats(self):
        if self._beats is not None:
            self._beats.cancel()
            try:
                await self._beats
            except (asyncio.CancelledError, Exception):
                pass
            self._beats = None

    async def _beat(self, generation):
        while self.held and generation == self._generation:
            await asyncio.sleep(self.every)
            try:
                await asyncio.to_thread(self.work.beat, self.ref)
            except (RelayRefused, KeyError):
                # Lapsed, taken over or released meanwhile: stop beating for it.
                self._lose(generation)
                return
            except Exception:
                continue

    def _lose(self, generation):
        if self.held and generation == self._generation:
            self.held, self.lost = False, True
            self._event("failure", "lost")

    def reserve_checkpoint(self):
        """Hold a place in the send order now; fill it later with ``fill(...)``.

        A Run reserves while it still holds the session and fills after its
        terminal's delivery attempt, so checkpoints stay in Run order and never
        reach the relay before the client was sent the result. ``fill()`` with no
        text gives the place up. Returns at once; never raises.
        """
        if not self.held:
            return lambda *args, **kwargs: None
        if self._queued >= QUEUE_MAX:
            # The relay is not keeping up; this Run's step is dropped, not queued.
            self._event("failure", "checkpoint_dropped")
            return lambda *args, **kwargs: None
        self._queued += 1
        slot = asyncio.get_running_loop().create_future()
        previous = self._sending

        async def send():
            try:
                if previous is not None:
                    await asyncio.gather(previous, return_exceptions=True)
                text, branch, commit = await slot
                if text is not None:
                    await self.checkpoint(text, branch=branch, commit=commit)
            finally:
                self._queued -= 1

        def fill(text=None, *, branch=None, commit=None):
            if not slot.done():
                slot.set_result((text, branch, commit))

        self._sending = asyncio.create_task(send())
        return fill

    def queue_checkpoint(self, text: str, *, branch=None, commit=None):
        """Queue a checkpoint behind any still being sent; returns at once."""
        self.reserve_checkpoint()(text, branch=branch, commit=commit)

    async def flush(self, timeout: float | None = None) -> bool:
        """Wait until every queued checkpoint is sent or given up, or ``timeout``.

        True when the queue drained; False when a relay call may still be in flight.
        """
        if self._sending is None:
            return True
        try:
            await asyncio.wait_for(
                asyncio.shield(asyncio.gather(self._sending, return_exceptions=True)),
                timeout,
            )
        except (asyncio.TimeoutError, TimeoutError):  # distinct before 3.11
            self._event("failure", "flush_timeout")
            return False
        return True

    async def checkpoint(self, text: str, *, branch=None, commit=None):
        if not self.held:
            return
        generation = self._generation
        try:
            await asyncio.to_thread(
                self.work.checkpoint,
                self.ref,
                text[:TEXT_MAX],
                commit=commit,
                branch=branch,
            )
        except (RelayRefused, KeyError):
            self._lose(generation)
        except RelayDown:
            self._event("failure", "checkpoint_relay_down")
        except Exception:
            self._event("failure", "checkpoint_failed")

    async def close(self, *, release: bool):
        """Stop beating; a clean Stop releases as paused, anything else lets it lapse."""
        # Queued checkpoints land before the release, so the relay's last step
        # is the last Run, then the pause. A relay outage can't hold Stop longer
        # than FLUSH_SECONDS; checkpoints still waiting then are dropped.
        drained = await self.flush(FLUSH_SECONDS)
        if self._claiming is not None and not self._claiming.done():
            # A Stop during a re-claim waits for the relay's answer, so a claim
            # it records is released below rather than left to lapse.
            try:
                await asyncio.wait_for(
                    asyncio.gather(self._claiming, return_exceptions=True),
                    FLUSH_SECONDS,
                )
            except (asyncio.TimeoutError, TimeoutError):
                self._event("failure", "reclaim_timeout")
        self._closed = True
        self._claiming = None
        await self._stop_beats()
        held, self.held = self.held, False
        if not (held and release):
            return
        if not drained:
            # A checkpoint may still be in flight; a release now could race it.
            # The claim lapses on its own after the relay's lease instead.
            self._event("failure", "release_skipped")
        else:
            try:
                await asyncio.to_thread(
                    self.work.release, self.ref, "paused", "stopped"
                )
            except Exception:
                self._event("failure", "release_failed")
