"""Relay work claims for domain sessions, on by default (RELAY in bridge/config.json).

RELAY picks the settings: ``on`` reads ~/.config/plaza/relay.env, ``local`` reads
~/.config/plaza/relay-local.env and accepts only a relay on this machine, and
``off`` makes no claims. A missing file leaves the shell's variables in charge;
with no RELAY_WORK_REPO there either, the bridge runs without claims.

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
A claim lost later never interrupts the running Run; the next Run claims again
first, and is refused alone, not the session, when another runtime holds it.
"""

import asyncio
import copy
import hashlib
import math
import os
import re
import ipaddress
import socket
import ssl
import stat
import tempfile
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
# GitHub's own name rules, so the repo can't reshape the claim endpoint's path.
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")
DEFAULT_SECRET_FILE = Path.home() / ".config" / "plaza" / "relay-work-secret"
# Where RELAY's settings files live; read at call time so tests can move it.
CONFIG_DIR = Path.home() / ".config" / "plaza"
RELAY_FILES = {"on": "relay.env", "local": "relay-local.env"}
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Relay credentials stay out of logs and transcripts.
_CREDENTIALS = ("PR_GATE_RELAY_CLIENT_SECRET", "PR_GATE_RELAY_TOKEN")


class ClaimRefused(Exception):
    """Start must not proceed: ``code`` is a domain protocol error code."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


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


def _is_local(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_url(url: str, *, local: bool = False) -> None:
    """An https origin with a host, so a bad pin fails at startup, not as 'relay down'.

    The credential travels in headers: never send it in cleartext. The client
    appends /v1/<repo>/work, and pr-lifecycle pins the same value as an origin,
    so a path, query, fragment or user-info has no place here. A ``local``
    relay must be on this machine, and only there may it be plain http.
    """
    try:
        parts = urlsplit(url)
        port = parts.port  # raises on a malformed port
    except ValueError:
        raise ValueError("PR_GATE_RELAY_URL is not a valid URL") from None
    if local and not (parts.hostname and _is_local(parts.hostname)):
        raise ValueError(
            "RELAY is local, so PR_GATE_RELAY_URL must name this machine "
            "(localhost or a loopback address)"
        )
    schemes = ("https", "http") if local else ("https",)
    if parts.scheme.lower() not in schemes or not parts.hostname:
        raise ValueError("PR_GATE_RELAY_URL must be an https URL with a host")
    if (
        parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or "@" in parts.netloc
        or port == 0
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


def relay_redactions(environ: Mapping[str, str]) -> tuple[str, ...]:
    """Relay secrets always; the client ID too, once it is long enough to be one.

    Redaction is a plain text replace, so a short dev ID such as ``bridge`` would
    blank out ordinary words and paths. Real Access client IDs are long.
    """
    values = [environ.get(name, "") for name in _CREDENTIALS]
    client_id = environ.get("PR_GATE_RELAY_CLIENT_ID", "")
    if len(client_id) >= 16:
        values.append(client_id)
    return tuple(values)


def read_relay_file(path: Path, environ: Mapping[str, str]) -> tuple[dict, set]:
    """``environ`` with the file applied as ``.`` would, and the names it set.

    The relay's own env files are shell: ``export NAME=value``, ``NAME=value``,
    ``unset NAME ...``, blank lines and ``#`` comments. A value may be wrapped
    in one pair of single or double quotes; nothing else is expanded. A line
    that is none of these is an error naming only its number, never its text.
    """
    result, assigned = dict(environ), set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words = line.split()
        if words[0] == "unset" and all(_NAME.fullmatch(w) for w in words[1:]):
            for name in words[1:]:
                result.pop(name, None)
                assigned.discard(name)
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        name, equals, value = line.partition("=")
        if not equals or _NAME.fullmatch(name) is None:
            raise ValueError(f"{path} line {number} is not NAME=value")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        result[name] = value
        assigned.add(name)
    return result, assigned


def load_relay_claims(
    mode: str,
    environ: Mapping[str, str] | None = None,
    config_dir: Path | None = None,
) -> tuple["RelayClaims | None", str]:
    """The claims RELAY asks for, and one line saying which relay, or why none.

    A settings file that is there but unreadable, or that leaves a half-made
    setting, is a ValueError or OSError, so the bridge stops at startup rather
    than run without the claims it was asked for.
    """
    if mode == "off":
        return None, "Relay claims off: RELAY is off"
    if mode not in RELAY_FILES:
        raise ValueError("RELAY must be on, local or off")
    environ = dict(os.environ if environ is None else environ)
    path = (CONFIG_DIR if config_dir is None else config_dir) / RELAY_FILES[mode]
    assigned, loaded = set(), path.exists()
    if loaded:
        if not path.is_file():
            raise ValueError(f"{path} must be a regular file")
        environ, assigned = read_relay_file(path, environ)
    source = str(path) if loaded else "the environment"
    if not environ.get("RELAY_WORK_REPO", "").strip():
        if loaded:
            raise ValueError(f"{path} must set RELAY_WORK_REPO")
        return None, (
            f"Relay claims off: no {path} and no RELAY_WORK_REPO in the environment"
        )
    claims = RelayClaims.from_env(environ, local=mode == "local")
    if "SSL_CERT_FILE" in assigned:
        # RelayWork trusts the process's SSL_CERT_FILE; the file's own wins here.
        cafile = environ["SSL_CERT_FILE"] or None
        work = claims.work
        work.context = ssl.create_default_context(cafile=cafile)
        work.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=work.context), _NoRedirect()
        )
    claims.redactions = relay_redactions(environ)
    kind = "Local relay" if mode == "local" else "Relay"
    url = environ["PR_GATE_RELAY_URL"].strip()
    repo = environ["RELAY_WORK_REPO"].strip()
    return claims, f"{kind} claims on: {url} for {repo}, from {source}"


class RelayClaims:
    """The bridge's relay settings; makes one DomainClaim per domain generation."""

    def __init__(self, work: RelayWork, *, every: float = 30.0):
        self.work, self.every = work, every
        self.redactions: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None, *, local=False):
        """None unless RELAY_WORK_REPO is set; a half-made setting is a ValueError."""
        environ = os.environ if environ is None else environ
        repo = environ.get("RELAY_WORK_REPO", "").strip()
        if not repo:
            return None
        name = repo.partition("/")[2]
        if REPO.fullmatch(repo) is None or name in (".", ".."):
            raise ValueError("RELAY_WORK_REPO must be a GitHub owner/name")
        url = environ.get("PR_GATE_RELAY_URL", "").strip()
        if not url:
            raise ValueError("RELAY_WORK_REPO needs PR_GATE_RELAY_URL")
        _check_url(url, local=local)
        every = float(environ.get("RELAY_WORK_BEAT_SECONDS") or 30)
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
        secret_file = environ.get("RELAY_WORK_SECRET_FILE")
        work = RelayWork(
            url,
            _headers(environ),
            repo,
            environ.get("RELAY_RUNTIME") or "bridge",
            holder,
            _secret(Path(secret_file) if secret_file else DEFAULT_SECRET_FILE),
        )
        return cls(work, every=every)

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
        # Checkpoints go to the relay one at a time, in the order Runs finished.
        self._sending = None
        self._queued = 0

    def _event(self, outcome: str, reason: str):
        if self._recorder is not None:
            try:
                self._recorder.event(
                    "work_claim", outcome=outcome, terminal_reason=reason
                )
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
        No answer: None, and the Run goes ahead unclaimed. Held by another
        runtime, or refused: ClaimRefused, and this Run must not start.
        """
        if self.held or not self._claimed_once or self._closed:
            return None
        if self._claiming is None or self._claiming.done():
            # Installed before any await, so a Stop that lands while the old
            # beat loop is ending still sees the re-claim and waits for it; and
            # a Stop's cancel lands on the shield, not inside _stop_beats.
            self._claiming = asyncio.ensure_future(self._reclaim())
        return await asyncio.shield(self._claiming)

    async def _reclaim(self):
        await self._stop_beats()
        if self._closed:
            return None
        return await self.claim(branch=self._branch, place=self._place)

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
