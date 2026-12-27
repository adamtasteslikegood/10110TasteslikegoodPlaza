# Changelog

All notable changes to **10110 TastesLikegood Plaza** are documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Entries land under `[Unreleased]` as work is merged and graduate to a numbered
section at release time. PR references in parentheses.

**Two version axes, deliberately separate.** This file and the tags track the
**application**: the 3D era was `0.0.x`, and the 2.5D line is `0.1.y`. The
`doc_set_version:` in every governed document's frontmatter is the **document
set's** number and is unrelated — it reached `0.2.18` on its own axis. Prose that
cites `v0.2.7` or `v0.2.8` as software releases is conflating the two; those were
spec-set versions, and no application release existed before `v0.1.22`.

## [Unreleased]

### Changed — `CLAUDE.md` routes to the documents it used to summarise (PLZG-143, OFFICE-69)

- `CLAUDE.md` now opens with § Every session: the sync rule, the PR rules,
  branching, skill and GBrain routing, and the behavioural guidelines. Those
  were previously spread through the file.
- Sections that restated another document are now § Where to look entries. Each
  entry names the owning document and keeps only the rules that change what an
  agent does: `specs/meta/`, `docs/designs/`, `.claude/godot-conventions.md`,
  `docs/agent-directory.md`, `.github/workflows/`, `docs/delivery-coordinates.md`
  and the three folder indexes. Facts that were dropped are already in the
  document now pointed at.
- § Repository state names `specs/roadmap.md` as the milestone status of record
  and keeps only the caveats that limit what may be claimed. The M12/M13/M14
  evidence detail is in the roadmap, `QUICKSTART.md` and their evidence records.
- Three stale statements are gone. The behavioural guideline said project keys
  live in the scripts; since PLZG-109 both scripts read them from the
  environment. The "goal-driven" guideline named M9/M10 as next. The scripts
  section called `report.md` committed, but it is git-ignored and untracked.
- Three live references to removed headings now point at their new homes:
  `QUICKSTART.md` (§ Critical path), `.gitignore` (§ GBrain semantic search) and
  `.claude/gbrain.md` (§ Python scripts).
- 195 → 131 lines against the ~200-line budget (`META-SPEC` §6 item 6).

### Fixed — `branching-strategy.md` listed ruleset bypass actors as unknown (PLZG-406, OFFICE-352)

- `specs/branching-strategy.md` §5 now lists the four bypass actors on ruleset
  `18798438` from a 2026-12-26 admin read, all in `pull_request` mode: the
  repository admin role, Dependabot, Copilot SWE Agent and Claude. It also gives
  the re-check command. "No bypass, including administrators" moves to the list
  of settings on `main` that are not live, as the owner's call.
- §§1 and 4 date the merge-method settings to 2026-12-26. They have not changed
  since 2026-07-26.

### Fixed — `branching-strategy.md` said `main` is unprotected (PLZG-389, OFFICE-335)

- `specs/branching-strategy.md` §§1, 2, 5 and 8 now say ruleset `18798438`
  covers `main` as well as `dev`, read from the API on 2026-12-26. The §5 steps
  for creating a `main` ruleset are cut to the settings that are still not live,
  marked as the owner's call. §3 now counts nine CI jobs, including
  `Cloud Runner`.
- `.claude/skills/review-specs/SKILL.md` no longer says `main` has no protection.

### Changed — show one project reply with an optional memory proposal (PLZG-404)

- The shared prompt now shows `answer` and `memory_delta` in one JSON object
  and asks the model not to split them across objects or text blocks. Decoding
  is unchanged: a separate answer and delta stay visible as raw text. A saved
  checkpoint can include excerpts without applying the proposed updates.

### Fixed — `--comments` touching `;`, `&`, `|` or `)` (PLZG-403, OFFICE-349)

- The review hook now denies `gh pr view 227 --comments; echo x`,
  `--comments|cat`, `--comments&&` and `(gh pr view 227 --comments)`.
  The long flag now ends at the same characters as `-c`. Before, it ended
  only at a space or line end. `--comments=true` and a redirection before
  the flag (`2>&1 --comments`) are still missed.

### Fixed — quoting the PR review redirect in a reply (PLZG-226, OFFICE-152)

- The review hook still denies `gh pr view --comments` by text match and
  now catches short bundles such as `-wc` and `-cw`. To quote that advice
  in a `gh pr comment` or `gh pr review`, send the reply on its own with
  `--body '...'` or `--body-file - <<'EOF'` with the body ending at a
  line containing only `EOF`. The third form, `--body "$(cat <<'EOF'`,
  needs one more line after `EOF`: `)"`. For Bash 3.2 compatibility
  that form accepts only ASCII letters, digits, spaces, tabs and
  `_.:,/@=+!?-` in the body. Use the stdin form for other punctuation.
  Only whole templates qualify; a second command keeps the text check.
  This is not a shell parser: other quoted replies may still be denied,
  and forms such as `--comments=true` are still missed. The view check
  and reply reminder now read the command without a pipe so an early
  match on a long reply cannot be lost to `pipefail`.

### Fixed — a good status read clears a failed read of an unprepared department (PLZG-399, OFFICE-345)

- A failed Git check while reading the status of a department with no saved
  workspace used to leave it `failed` for good, because the next successful
  read found no workspace and returned without touching the stored state. A
  successful read that finds no saved workspace now shows `unprepared`, or
  `failed` with the reason from the department's last failed Start, and no
  workspace identity or reservation left over from an earlier observation
  (such as a vanished legacy `migration_pending` record).
- That failed-Start reason survives such reads, including after a failed read
  in between, until a Start installs a workspace.
- Settling a read that found no saved workspace never removes a workspace that
  a concurrent Start installed meanwhile. Other paths are unchanged: a read of
  an installed workspace still reports `ready`, and an overlapping failed read
  can still report `failed` until the next good read.

### Verified — guard evidence for status recovery and reply formatting (#617)

- `bridge/project_service.py` and `bridge/conversation_backend.py` both
  required fresh evidence. On 2026-12-26 the owner-approved OAuth-only Haiku
  probe passed 33/33 cases in `dontAsk`, then 33/33 in `bypassPermissions`
  on `138f67fb1d4f7cf3cd0c9648281f9a3062a31ddd`, without retries. Both
  unchanged reports in `bridge/tool_guard_acceptance.json` match all 25
  sources and the bundled CLI. Both runtime checks passed. This does not
  establish desktop acceptance.

### Verified — guarded bridge train (#581)

- On 2026-12-25, the owner-approved OAuth-only Haiku probe accepted all 33
  cases in `dontAsk`, then all 33 in `bypassPermissions`, with no errors on
  `f0a9cceb3b5ae2a014939163977e0086ffd3dc28`. The unchanged reports in
  `bridge/tool_guard_acceptance.json` match the bundled CLI and all 25 source
  fingerprints. Both runtime checks passed. This is not a desktop acceptance run.
- Ten guarded files changed in `bridge/`: `config.py`, `domain_session.py`,
  `project_files.py`, `project_memory.py`, `project_service.py`, `server.py`,
  `state_coordinator.py`, `state_image.py`, `workspace.py` and `workspace_lease.py`.

### Documentation — the in-flight clear says why it comes first (PLZG-337, OFFICE-258)

- `DomainSession._finish_run` now carries the comment PLZG-337 deferred to the
  next guard-evidence refresh: `_inflight` is cleared before terminal delivery
  by the owner's ruling in PLZG-328, with a pointer to the client contract in
  `bridge/PROTOCOL.md`. Comment only; `bridge/domain_session.py` is a guarded
  source, so it rides this train's single evidence refresh.

### Fixed — Prepare this project retries a failed setup and keeps its cause (PLZG-378, OFFICE-323)

- A failed bootstrap used to need a bridge restart. **Prepare this project** at
  the Chief Architect now inspects the project again first: a committed
  repository retries bootstrap with no review and no model call, and only a
  directory still without commits goes on to the Chief review.
- If Chief setup fails once publication of `main` has started, this bridge
  preserves the decision and blocks Prepare and Start for inspection instead
  of treating a partial initialization as an independently committed project.
- Prepare on a committed repository no longer replaces the original reason
  (for example `memory_unavailable`) with `repository_setup_invalid`; a retry
  reports the reason from that retry. A retry never rebinds a project whose
  identity changed since the earlier attempt, including a `.git` directory
  swapped in at the same path (`workspace_invalid`). A run attachment that
  fails partway (for example a full disk while writing the run marker) now
  removes its own run files, even on a transient validation failure just
  after creating the lock or a temporary unlink failure publishing its
  marker, so the retry can attach the same run.
- A directory swap between notes initialization, run attachment and storage
  recovery no longer lets Prepare publish a false ready state. If the run
  already attached, restoring the original directory lets Prepare validate
  and reuse that attachment rather than creating another one.
- SQLite now opens and recovers history under the Git directory validated by
  Prepare, not a replacement at the same path. Failed run attachment removes
  only the files it created in the original directory, so restoring that
  directory permits a retry without touching the replacement.
- Notes creation and repair use the original directory and refuse a newly
  occupied filename. A Git binding failure during SQLite recovery remains a
  setup failure, including when the final write is unconfirmed.
- Prepare reopens storage after a failed open, except when a recovery write
  is unconfirmed. In that case the bridge keeps the writer lock, checks the
  saved revision and finishes recovery before admitting work. A store that
  opened keeps its coordinator. Prepare validates the original directory,
  writer, instance and committed view before trusting retained history.
  A missing Git directory or a failed identity check blocks the attempt,
  not the next status request or retry. The replacement notes store receives
  recovery exclusions. If the initial check found no SQLite image, Prepare
  checks again and recovers newly available history without creating an
  absent store. A retry still running at the response deadline reports
  preparation in progress rather than an expired review.
- After storage recovery, Prepare checks that HEAD still has a commit and
  verifies the active notes and run ownership before reporting ready. A failed
  read no longer shows the notes as saved. A restore older than the last
  confirmed notes revision cannot make the project ready. If Prepare fails
  before reconciliation, it reports that failure separately from any earlier
  storage warning. The HUD
  directs the operator to preserve the files and use Prepare when offered.
- A Chief review that fails without a code, such as a provider sign-in
  `ConversationFailure`, reports the new `repository_review_failed` instead of
  `workspace_invalid`. The HUD and QUICKSTART give each code the Prepare retry
  as its next step.
- Rebuilt on #557 and #556 after #553 (PLZG-374) merged. #553's HUD sentence
  and QUICKSTART row for `repository_setup_invalid` told a project with commits
  to fix its earlier failure and restart; with the retry that code no longer
  replaces the earlier one, so both distinguish an interrupted publication,
  an unusable proposal, and an independent first commit made after the bridge
  started, where asking again sets the project up without a review
  (`test_a_project_that_gains_its_first_commit_is_set_up_by_asking_again`).
  The assertion in `tests/domain_store_test.gd` that pinned #553's sentence
  changed with it. The `memory_deadline` row keeps #557's limits and gains the
  retry, and QUICKSTART says #556's `project_bootstrap_failed` event is logged
  for a failed retry too.
- From the outside review of the guarded train, each with a test that fails
  without it. A request dispatched while a retry was still inspecting could use
  up the retry's storage step on the notes store about to be replaced, leaving
  the new store without its recovery exclusions; the retry now publishes its
  generation only once the replacement is in place. The project binding an
  earlier attempt opened state under no longer changes: a `.git` swapped in
  between the retry's inspection and its preparation is `workspace_invalid`.
  A run attachment also removes its files when the run lock was created but not
  confirmed, and when the operation fails as it ends, and never those of a run
  an earlier call attached. While a retry's storage
  callback is still running, a second Prepare is answered "in progress" rather
  than starting another, and a caller whose deadline passes is told preparation
  is in progress, not that a review expired. Prepare does not retry interrupted
  Chief publication or a setup failure after initialization in this bridge
  run. Preserve the files and inspect the project in either case.

### Changed — the bridge uses the claims relay by default (PLZG-369)

- New setting `RELAY` in `bridge/config.json` (or `PLAZA_RELAY`): `on` (the
  default), `local` or `off`. In `on` mode a nonblank `RELAY_WORK_REPO` in
  the environment selects the board, address and credential together from
  the environment; otherwise all three come from `~/.config/plaza/relay.env`.
  `local` takes all three only from `relay-local.env` beside it, which may
  only name this machine. A missing selected file means no claims.
- The bridge now prints which relay it uses at startup, or why claims are off.
  Before, a bridge started without the variables skipped the relay silently.
  The line names the repo and the relay from the validated settings, not from
  the relay client, so a test's stand-in client needs no `endpoint`.
- A mistake in a relay file never prints a value (a review finding on #531,
  reproduced with a placeholder credential): a lost newline joined the token to
  `RELAY_WORK_BEAT_SECONDS`, and startup printed both in Python's float error;
  the same joined to `PR_GATE_RELAY_URL` reached the startup line, and joined
  to `RELAY_WORK_HOLDER` it would have been sent as the holder's name. A line
  that holds a second setting is now refused when the file is read, a bad
  number or `SSL_CERT_FILE` is reported by name only, and diagnostics include
  the file and line where available. A bad `RELAY_WORK_BEAT_SECONDS` in the environment is no
  longer echoed either. An unreadable process-level `SSL_CERT_FILE` still
  stops startup before a file's own can apply; the error now says so.
- From the outside review of the guarded train, each reproduced first: the
  refusal covers any `NAME=text` inside a value, with spaces round the `=` and
  for names the file does not use (a joined `GITHUB_TOKEN=…` reached the
  startup line and the holder name); the relay address must be a bare
  `https://host[:port]`, so nothing else can be printed or resolved; an
  unusable `RELAY_WORK_SECRET_FILE` is reported by name, not by its path; and
  `local` ignores the process's proxy settings, which could have sent a request
  for this machine's address to another machine. QUICKSTART no longer says two
  runtimes never work the same domain: a relay that does not answer never
  stops local work. It now also says that `relay.env` is the user's, not a
  project's: bridges using that file share its board. The selected board gets
  the branch, commit and a step of up to 300 characters (status, reason and
  task prefix) after each Run. Opt out with `PLAZA_RELAY=off`.
  The owner accepted the credentials file and the per-user
  default as built on 2026-12-25; `D-045` (PLZG-386) records it.

### Fixed — the bridge's JSON nesting bound no longer depends on the Python version (PLZG-308, OFFICE-229)

- `bridge.workspace._decode` (project memory, project replies, Chief approvals,
  workspace records and lease markers) relied on Python 3.11's decoder raising
  `RecursionError` near 1,000 levels. Python 3.12 and later parse far deeper, so on
  3.14 a reply whose `memory_delta` was nested 10,000 deep decoded as a structured
  reply, and memory files nested 16,000 deep passed the decoder: five bridge tests
  failed. `_decode` now checks nesting against its own `MAX_JSON_DEPTH` (256) and
  raises `RecursionError` beyond it, so the callers that already handled it keep
  the same public failure on 3.11, 3.14 and 3.15. `test_workspace.py` pins the bound.
- The lease reader in `bridge/workspace_lease.py` handled only `OSError` and
  `ValueError`, so the lower bound turned a `plaza-unclean.json` nested 256 to
  about 1,000 deep from `cleanup_failed` into an uncaught `RecursionError` (a
  review finding on #541; beyond about 1,000 levels Python 3.11 already leaked
  it). Every marker read now goes through one helper that reports
  over-nesting as an invalid marker: the owner's `validate()` and `release()`
  and an observer get `cleanup_failed`, and a second process still gets
  `workspace_busy`. An unreadable marker with no lock file beside it, which
  escaped `observe_reservation` as a raw `ValueError`, is `cleanup_failed`
  too. `test_workspace_lease.py` covers each path at 256 and 1,000 levels.

### Fixed — the bridge logs a failed project bootstrap with its reason code (PLZG-376, OFFICE-321)

- A failed project bootstrap wrote nothing to the bridge console or the run
  archive at any log level. The bridge now emits one `project_bootstrap_failed`
  event (`outcome: failure`, logged at ERROR, so visible at the default `INFO`)
  carrying the same `reason_code` the HUD shows, e.g. `workspace_invalid` for a
  bare repository. The recorder accepts `reason_code` only as a lowercase
  machine token; anything else is archived as `unrecognized`, never as text.
- QUICKSTART's "Setup: failed" section said the console does not log a failed
  bootstrap yet; it now names the event.
- Only the reason code is logged, not the exception message, which can carry
  local paths.

### Fixed — a first start on a slow disk no longer fails with `memory_deadline` (PLZG-377, OFFICE-322)

- Creating the three project notes costs about nine fsyncs inside the
  one-second memory deadline; at roughly 125 ms per fsync the first start failed
  with `memory_deadline` and only a restart succeeded. `ProjectMemoryStore.initialize()`
  now allows 5 s while any note is missing. A start that finds all three notes,
  and every other memory operation, keeps the 1 s deadline, which also covers
  the check for missing notes.
- Tests inject 125 ms fsync latency into a first start, which reaches
  `stage: ready` with memory `saved`, and check that later starts and loads still
  fail at 1 s. D-039's bounds are unchanged.
- `bridge/project_memory.py` is a guarded source, so with owner approval the
  guard probe was run on 2c0ed9b in both permission modes on 2026-12-23 (33
  cases each, all accepted, no errors). That run predates the later review
  fixes; the train verification above supersedes it.

### Fixed — the wire-order bridge tests no longer time out while a slow save is still on time (PLZG-391, OFFICE-337)

- `test_run_admitted_while_terminal_is_pending_is_accepted_after_it` failed on
  `dev` CI (run 51771541293) with `TimeoutError`: the first Run was still
  running after the test's 3 s real-time wait. The cause is slow disk I/O, not a
  hang. After admission a Run makes three atomic memory writes, and under
  `unhurried_memory` (PLZG-371) its save may take up to 60 s of real time and
  still meet its deadline; a CI disk that stalls about a second per write
  passes 3 s. Reproduced locally by adding 1.2 s to each write: the old test
  failed the same way and its save succeeded.
- Both wire-order tests now give each save they wait on its own `ORDER_WAIT`
  (the 60 s slowed deadline plus 15 s): the first Run's save before it clears,
  the next Run's begin during its admission, and the terminals. They fail only
  on a save far past its deadline; a forced 8 s stall against a 5 s wait still
  fails with `TimeoutError`. The deadline is cooperative, so a writer blocked
  for good still holds `session.stop()` at teardown, as before. The change is
  test-only; no guarded source moves.

### Changed — `D-045` amends `D-035`: relay settings may come from a per-user file (PLZG-386)

- **Owner ruling of 2026-12-25, doc set 0.2.20.** `D-035` kept credentials in
  existing environment bindings. `D-045` allows one more source, for the relay
  only: the bridge may read the relay address and its Access credential from a
  per-user file outside the repository. In `on` mode the board, address and
  credential come together from `~/.config/plaza/relay.env` unless the
  environment names a nonblank `RELAY_WORK_REPO`, in which case all three
  come from the environment. `local` uses only `relay-local.env` beside it
  for these three values. Credentials are still never accepted in
  `bridge/config.json` or written into the effective-settings manifest.
- The same ruling records that the relay default is per user, not per project:
  every bridge that user starts with that file in use claims on the one board
  the file names and, after each Run, sends it the workspace branch, its commit
  and a step line of at most 300 characters holding the Run's status, reason and the
  start of its task. `PLAZA_RELAY=off` is the opt-out.
- Documents only. The behaviour is PLZG-369's and is not in this change; no
  runtime behaviour changes here. `doc_set_version` goes 0.2.19 to 0.2.20
  across the set, as `META-SPEC` §8 requires when a locked decision changes.

### Fixed — a cloud run's refused push is no push error once its branch is verified to hold the clone's HEAD (PLZG-312, OFFICE-233)

- When a cloud run's closing push is attempted (after a run that ends or is
  stopped; not one that ended untrusted or whose container was gone) and
  another writer moved the branch during a run that committed nothing, git
  refused the push (`fetch first`) and the runner's status carried `pushError`,
  although the run had nothing to push; the bridge then treats the cloud note
  as unsynced and can refuse a later Start (`cloud_sync_failed`). A push git
  refuses is now followed by a check, and the refusal is cleared only when the
  check verifies it: HEAD is read once to a commit id, `origin` must fetch from
  and push to the workspace's recorded repository and nothing else, the branch
  is fetched, and when the tip that fetch answers is that commit or has it as
  an ancestor (read without the clone's replace refs or graft file) the status
  carries `pushed` (that commit) and no `pushError`; the `pushed` event says
  `alreadyOnBranch: true`. Both ids are read once, so a HEAD or FETCH_HEAD that
  changes during the check is never used in their place. The rule is whether
  the branch is verified to hold the commit, not whether the run committed:
  `pushed` may be behind the branch's tip and need not be a commit the runner
  pushed, and a run with nothing new still ends with `pushError` when the clone
  holds an earlier unpushed commit, when the branch was rewritten so that it
  lost the commit, or when the check cannot verify (the reads, the fetch or the
  ancestry check fail, or `origin` has a URL that is not the recorded
  repository's). The push's own error is then kept, with the last `pushed`. A
  refused push can now be followed by a fetch with its own 5-minute limit, so
  routes can wait just under 11 and a half minutes behind the two, not 5
  (`cloud-runner/README.md`, known gaps). Container tests in
  `cloud-runner/test-container/sync.ctest.ts`, and the moved HEAD, the replaced
  FETCH_HEAD, the repointed `origin` and the failed reads with scripted git in
  `cloud-runner/test/persist.test.ts`; not tried on the deploy. What the check
  still trusts in the agent's clone is listed in `cloud-runner/README.md`
  (known gaps).

### Added — a test for `serve()` with relay claims on (PLZG-302, OFFICE-224)

- `test_serve_builds_claims_from_the_environment_and_a_domain_holds_one` in
  `bridge/tests/test_relay_claims.py` sets the relay variables, runs the real
  `serve()` with a fake relay in place of `RelayWork`, and starts and stops a
  domain through the server it builds. It checks that `RelayClaims.from_env`
  read the environment and built one relay client; that Start answers an
  active `domain_state` holding the claim, with one relay call by then, the
  claim of `plaza:engineering` (written out, not built from the bridge's own
  prefix); and that Stop answers an inactive `domain_state` with one more
  call, the release as `paused`, before the server shuts down, so a rejected
  Stop cannot pass on shutdown's own release. The fake listener shuts the
  domains and the state store down even when a step fails. The test first
  clears relay settings a developer may have exported
  (`PR_GATE_RELAY_CLIENT_ID`, `PR_GATE_RELAY_CLIENT_SECRET`, `RELAY_RUNTIME`,
  `RELAY_WORK_BEAT_SECONDS`), and its fake relay carries an `endpoint` as
  `RelayWork` does. Before this, no test covered `serve()` → `BridgeServer` →
  `DomainManager` with claims on. The test fails if `serve()` drops the claims
  or `BridgeServer` stops passing them on. Test-only change. The owner-played
  Godot run with claims on is still open on PLZG-302.

### Fixed — a relay outage no longer delays every domain Run (PLZG-307, OFFICE-228)

- With relay work claims on, a claim that is not held was asked for again
  before every Run. When the relay did not answer, every Run made its own
  failed re-claim attempt for as long as the outage lasted, and an attempt that
  times out holds its Run for at least the client's 10 s socket timeout (a
  refused connection or a 5xx can return sooner). Now a re-claim that gets no
  answer starts a 30 s wait (`RETRY_SECONDS` in `bridge/relay_claims.py`),
  counted from that no answer, during which Runs go ahead unclaimed without
  asking; the first Run after it asks again. An outage now costs one failed
  re-claim attempt per wait, not one per Run. Only no answer starts the wait: a
  claim held elsewhere (`work_claimed`) or a refused credential
  (`relay_refused`) still refuses that Run, a claim obtained clears the wait,
  and Start's own claim is unchanged. `bridge/PROTOCOL.md` § Relay work claims
  states the wait.
- Both Godot notices now say so. The lost-claim and unclaimed notices used to
  promise a claim check before the next Run, or before each Run; they now
  promise it only outside the 30-second wait after an unanswered retry, and add
  that when the relay gives no answer, Runs continue unclaimed for 30 seconds
  before the next check, so nobody expects another holder to block a Run the
  bridge will not ask about. The notice text is the only Godot change; the
  wire is unchanged.
- `bridge/tests/test_relay_claims.py` holds the 30 s as a number of its own,
  measured from the re-claim's no answer, so the constant cannot drift from
  what `bridge/PROTOCOL.md` and the notices say; and a re-claim refused with
  403 or answered unusably is asked for again by the very next Run.
  `tests/domain_history_ui_test.gd` walks unclaimed → held → lost → held and
  rejects the old unconditional promise in either notice on both surfaces.

### Changed — `bridge/relay_work.py` re-vendored from the upstream client that carries the User-Agent fix (PLZG-304, OFFICE-226)

- The PLZG-303 `User-Agent` fix was already upstream in codex-pr-review-gate-cc
  (PR #63, `ae4db1d` and `08b9108`), but the vendored file's header still named
  PR #59 (`f10c59a`) and listed the fix as a local change "to be sent upstream".
  The header now names main `08b9108` and lists one local change, the error
  contract in the docstring; the `User-Agent` comment is upstream's wording. No
  code changes in the client, so the next re-vendor keeps the fix.
- That contract now says how `_send` sorts an answer once its body has been
  read and decoded: a 5xx is `RelayDown` without being parsed as JSON, and below
  500 a body that isn't JSON is `RelayRefused`. It claims nothing past that
  step: an error raised while an error answer's body is read, or while a
  successful answer's is decoded, still reaches the caller as it is. A test
  through the real client sorts one HTML page by status, `RelayRefused` on 403
  and `RelayDown` on 502, so a re-vendor that takes an HTML 5xx for a refusal
  fails.

### Changed — the cloud runner's run start says whether it resumed (PLZG-318, OFFICE-239 item 3)

- `POST /workspaces/:name/runs` answers 202 `{run, resumed}`. `resumed` says
  how the run was launched, not that Claude Code recalled the conversation:
  `true` with `--resume` on the stored session, `false` with a new session
  id. It is `false` when the run started a new conversation, including when
  the instance that held it was replaced at the start (a clone, or a snapshot
  that did not restore), which the status read before the start cannot show.
- The bridge logs `the runner started a new conversation; this Run has no
  recap` when a Run it sent without the recap did not resume. A runner deployed
  before this change sends no `resumed`, and the bridge reads that as unknown.

### Fixed — cloud runner reads `GITHUB_TOKENS` keys in any case and logs a malformed map (PLZG-316, OFFICE-237)

- `cloud-runner/src/tokens.ts` compared the requested repository in lower case
  but the map's keys as written, so `{"Owner/Repo": "…"}` found no token and the
  create answered 422. Keys are now compared in lower case too; two keys that
  differ only in case and hold different tokens give that repository no token,
  with a log line naming the repository.
- A non-empty `GITHUB_TOKENS` that is not valid JSON, or not a JSON object,
  still refuses every repository, and now logs which of the two it is. The parse
  error itself is not logged, since its message can quote the secret. Unchanged,
  and now spelled out in `cloud-runner/README.md`: an absent or zero-length
  `GITHUB_TOKENS` uses `GITHUB_TOKEN` for every repository, and the empty
  object `{}` refuses every repository with no log line.

### Changed — the development runner is redeployed with stage 2; its acceptance passes eleven of twelve checks (PLZG-311)

- The development cloud runner was redeployed from `dev` at aae68c8 on
  2026-12-10 and its caller secret rotated. A copy of the caller secret saved
  before then, including `~/.config/plaza/cloud-runner-secret`, is stale:
  replace it with the deployed value and restart a bridge that is running.
  That file is only a copy the bridge reads, at start, so nothing is rotated
  locally. Rotating `RUNNER_CALLER_SECRET` on Cloudflare again makes every
  copy stale, so do that only with every client updated in the same step.
  On that first day the runner acceptance suite passed six of twelve checks.
  Every check that needs a model answer failed because the AI Gateway's
  Anthropic account had no credit, and no model cost was charged. The 412
  refusal and the `sync: false` start (PLZG-331) were shown on the deploy;
  the agent's rebase was not. The bridge checks of Task 11 were not run.
  Evidence: `specs/evidence/m14-stage2-redeploy-acceptance-2026-12-10.json`.
- Rerun on 2026-12-11, once the credit was topped up: eleven of twelve runner
  checks pass (H as before), the redeploy check passes, and after a 412 the
  `sync: false` run, prompted to fetch and rebase, succeeds. The runner's
  closing push reported `pushed.commit` equal to the clone's `HEAD`. The
  pushed history is linear: the local commit sits directly on top of the
  remote one, with no merge commit. The agent's own git command was not
  recorded. Model cost was $0.14. The bridge checks of Task 11 are still not
  run.
- `CLAUDE.md`, `QUICKSTART.md`, `specs/README.md`, `bridge/PROTOCOL.md` and
  the roadmap's 2026-12-06 state check now carry that status instead of "not
  deployed". The seven bridge checks are each marked not run in
  `docs/research/cloudflare-durable-objects/stage-2.md`.
  Cloudflare's deployment list, read on 2026-12-25, showed version `d19de094`
  (deployed 2026-12-11) still serving.

### Changed — each room's rect is written once in `office.gd` (PLZG-267, OFFICE-195)

- `scenes/world/office.gd` repeated the five room rects verbatim in `FLOORS` and
  `ROOMS`, so resizing a room in one table would leave its Area2D out of step
  with its painted floor. Each rect is now a named constant (`LOBBY_RECT`,
  `SERVER_ROOM_RECT`, `PLAYER_OFFICE_RECT`, `WAR_ROOM_RECT`,
  `ENGINEERING_FLOOR_RECT`) that both tables reference. No geometry changed.
- `tests/smoke_test.gd` now fails unless each `ROOMS` rect is painted by
  exactly one `FLOORS` row and no two rooms share a rect. It reads both
  tables, so it copies no coordinates. A row in either table that named
  another room's constant passed every earlier check.

### Fixed — every Godot test watchdog counts wall-clock time (PLZG-364, OFFICE-309)

- Seven test scenes still started their watchdog with
  `get_tree().create_timer(...)`, which counts game time:
  `character_domain_test`, `domain_history_ui_test`, `domain_panel_test`,
  `domain_transport_test`, `godot_bridge_integration`,
  `godot_domain_integration` and `transport_client_test`. All seven, and
  `dialogue_panel_test` (PLZG-363), now call one helper,
  `tests/watchdog.gd`, which checks a wall-clock deadline on the tree's
  `process_frame` and so also fires while the tree is paused. Durations and
  failure messages are unchanged.
- `transport_client_test` now proves the helper on every run. It starts a
  0.2 s watchdog with the tree paused and game time slowed to 0.01, waits on a
  wall-clock deadline of its own, and checks that the callback ran exactly
  once and not before 0.2 s had passed.
- Observed at `--time-scale 8` on Godot 4.7.1, five runs each, the same every
  run. On `dev`, `domain_panel_test` ended about 3 s after launch with
  `5 failures / 52 checks`; one of the five was the 22 s game-time watchdog,
  and the 52 include the watchdog's own check. On this branch it ran to the
  end with `4 failures / 163 checks` and no watchdog failure.
- With a hang injected right after the watchdog starts
  (`await get_tree().create_timer(1e6).timeout`), each of the eight exited 1
  with only its watchdog message. The process ended 0.25 to 0.46 s after the
  stated seconds in 24 local runs: no flags, `--fixed-fps 60`, and
  `--fixed-fps 60` with the tree paused. That is a measurement on one machine,
  not a bound, and the 400 s live setting of `godot_domain_integration` was
  not run. Test-only change.
- Not fixed here: checks that fail the same way on `dev` and on this branch,
  under flags CI does not use. At `--time-scale 8`, `domain_panel_test` fails
  `focus release preserves visible running task`,
  `Tab skips disabled controls and reaches separate End`,
  `Shift Tab reverses enabled controls` and
  `unrelated departure preserves anchor`. At `--fixed-fps 60`,
  `domain_transport_test` fails `progressing setup polls once: preparing` and
  `discovery response never recursively polls` (three runs each).

### Fixed — wire-order bridge tests no longer race the memory-save deadline (PLZG-371, OFFICE-316)

- `test_back_to_back_runs_reach_the_socket_in_order` has failed intermittently
  on CI under load: the first Run's save outlasted project memory's one-second
  operation deadline (`memory_deadline`), so the second Run failed readiness with
  `memory_unavailable` and the order was never reached. This test and its
  in-memory sibling now take an `unhurried_memory` fixture that runs the clock
  `bridge.project_memory` and `bridge.project_files` read 60 times slower. The
  fix is test-only: both modules are guarded sources, so changing them would
  stale the committed M12 guard evidence. The deadline itself stays covered by
  `test_project_memory.py` and `test_short_lock_contention.py`.
- Two tests pin the fixture without sleeping. A hand-stepped clock jumps
  1.5 s inside each memory write: at real speed the save ends
  `memory_deadline`, and under the fixture the store and the lock wait each
  see 1.5 / 60 s and the save succeeds. Their own setup writes run on a slowed
  clock too, so a slow disk cannot fail them before the save they test.

### Documentation — cloud sessions skip the Git-backed bridge tests (PLZG-370, OFFICE-315)

- Claude Code cloud sessions ship Git 2.43, so `python -m pytest bridge/tests`
  there gave 1359 passed and 788 skipped at `901dc7d`, 781 of the skips for
  missing `--no-lazy-fetch` and 7 for missing Godot. `CLAUDE.md`'s command
  table and QUICKSTART's M12 Git requirements now say that the Git-backed
  tests skip there, so a green run there has not exercised them. Other tests
  still run. Git 2.44+ removes the Git skip; some integration tests also need
  Godot and an imported project. CI sets `PLAZA_REQUIRE_GIT=1`, and its Godot
  job requires both for those tests. The counts stay out of both documents:
  they change with every test added.
- `CLAUDE.md` stays under its ~200-line budget: two hard-wrapped paragraphs are
  reflowed to one line each, with no wording changed.

### Fixed — CLAUDE.md keeps its version citations on the right axis (PLZG-120, OFFICE-46)

- `CLAUDE.md` § CI workflows said the smoke test "passed vacuously until v0.2.8",
  dating a CI behaviour change with a doc-set number; the two-axis note above says
  that conflates the axes. It now names the two changes themselves, both from
  2026-07-26: `94f9d05` replaced the CI stub that only echoed a string with a
  real smoke test, and `ec6d9d3` made that test add the scene to the tree
  instead of checking the instantiated scene off-tree.
- The two decision-register moves in § Which document wins ("fixed v0.2.7",
  "fixed v0.2.9") were doc-set changes all along and now say "doc set" explicitly.
  The other `v0.2.x` citations the ticket listed were already gone from `CLAUDE.md`.
  `CLAUDE.md` keeps its line count.

### Fixed — CLAUDE.md no longer calls the branching policy aspirational (PLZG-148, OFFICE-74)

- `CLAUDE.md` (doc map and § Branching) and the `specs/README.md` index all
  treated `specs/branching-strategy.md` as intended policy, and `CLAUDE.md`
  also said it "says ClaudeForge throughout". That stopped being true when doc
  set v0.2.6 rewrote it: the word appears once, in its past-tense §9
  provenance, and §1 separates enforced rules from convention. All three now
  point at §1 for that split and at §8 for the workflows not yet built.
  `CLAUDE.md` keeps its line count.
- §1 is a dated reading, and its `main` rows are behind: it says protection on
  `main` is not configured, while `gh api
  repos/adamtasteslikegood/10110TasteslikegoodPlaza/rules/branches/main`
  returned ruleset `18798438`'s `pull_request` rule and its
  `required_status_checks` rule (context `Spec Enforcement Matrix`) on
  2026-12-25. The pointers therefore call §1 a snapshot and tell the reader
  to check the live rules before asserting one. Refreshing §§1, 2, 5 and 8 is
  not part of this change.

### Fixed — the Sprint 5 charter freezes only the gate's close-time checks (PLZG-271, OFFICE-199)

- The note under the title of `specs/sprint-5-charter.md` said the whole of
  `scripts/sprint_5_gate.py` "is expected to fail now". The `PLZG-268` freeze
  covers close-time evidence only, as `.claude/pr-workflow.md` already says;
  the script's docstring names `t2`, `t3` and `t4` as the checks that drift.
  The note now names those three as the frozen checks, and `t1` and `t5` as
  live checks whose failure is a finding.
- `t6` is neither: it runs `t1` to `t4` in order and then
  `scripts/validate_delivery_coordinates.py`, stopping at the first failure.
  It stops at `t2` today, which is the frozen drift; a stop at `t1` would be a
  finding, and the snapshot check it no longer reaches is live and is run
  directly.
- Read on 2026-12-25: `t1` and `t5` passed against Jira; `t3` failed as
  expected (26 governed documents, limit 19), `t4` on seven documents with no
  cross-check row, and `t6` at `t2`.

### Fixed — Claude review of a push that rewinds past a base merge (PLZG-359, OFFICE-304)

- `claude-review.yml` now treats a push whose merge base with the base branch
  moved backward as its own scope. A force-push that drops an earlier merge of
  `dev` does that, and so does a rebase onto an older base; the step sees only
  the move, so it says the range may remove base-branch work, not that it
  does. Before, when the runner had the previous head, such a push was an
  ordinary delta, so the model could be reviewing the removal of every `dev`
  file that merge had brought in (a PR #512 review finding). Without the
  previous head it was a full review. Now the scope is only the push's paths
  that the PR changes against its old or new merge base
  (`base_rewind_pr_paths`), or the model run is skipped when there are none
  (`base_rewind_only`, status `skipped_base_rewind_only`). A PR-authored file
  the rewind removes stays in scope, which is what the earlier strict-ancestor
  test protected.
- A fresh checkout attempts a bounded fetch of the previous head, without
  credentials or submodule recursion. If that head is still missing after the
  fetch, the existing full-review fallback applies.
- Merge-from-base pushes and rebases use the same rule, so a conflict
  resolution or rebase that drops the PR's own change to a file now keeps that
  file in scope rather than skipping it.
- If a path comparison fails (a diff or sort error), a selected filename is
  not valid UTF-8 and so cannot be passed on as JSON without changing it, or
  the selected list is longer than 64 KiB as an ASCII-escaped JSON string (a
  conservative measure of the copy the action's inputs carry), the push stays
  an unscoped `latest_push_only` delta with a warning. It is never reported as
  a verified `base_sync_only` or `base_rewind_only` skip.
- The path comparisons and the reviewer's path-scoped diff commands pass
  `--ignore-submodules=none`, so a submodule pin counts even when the PR's
  `.gitmodules` says to ignore it.
- One Python process now decodes and encodes the list, in isolated mode
  (`-I`) so it imports nothing from the PR checkout; `jq -Rs`, which did it
  before, could replace a non-ASCII character that fell across its read
  buffer.
- The reviewer prompt passes the selected paths as untrusted filenames and
  uses `git --literal-pathspecs` for every path-scoped command, so pathspec
  magic or a glob in a filename cannot select other files. The list is written
  into the prompt once, for both path-scoped cases, so it does not double the
  prompt's size. The prompt also says each name is one exact file, because a
  literal pathspec still lists the files under a directory of that name; those
  count only if the list names them too. The status comment reports how many
  paths were selected for review, not their names. Its status line says
  whether the review completed, was explicitly skipped or is incomplete;
  `incomplete` does not confirm whether the model ran.

### Fixed — `validate_specs.py` now reads the `Doc set version` footer (PLZG-160, OFFICE-86)

- A governed document that ends with a `Doc set version:` footer must repeat its
  frontmatter `doc_set_version` there, or `Validate Specs` fails with
  "footer says Doc set version … but doc_set_version is …". Nothing read the
  footer before, so the 0.2.10 bump (PLZG-132) left five documents on `dev`
  declaring 0.2.10 in frontmatter and 0.2.9 in their footer. The 0.2.11 bump
  (PLZG-137) missed the same five; review caught that before merge. Footers
  stay optional; italic and bold forms are both read, from the body only, and
  every marker in a document is read, not just the first.
  `tests/spec_enforcement_matrix.sh` gains a matching footer in its baseline
  and five cases that must fail: a stale italic footer, a stale bold one, a
  stale one below a matching one, a footer whose version is blank, and one
  whose version sits on the next line. With the check removed, all five turn
  red. The `Last updated` half of the footer is still unchecked.

### Fixed — `validate_specs.py` reports a malformed registry or schema (PLZG-153, OFFICE-79)

- A hand-edit typo in `specs/meta/doc-registry.json` or
  `specs/meta/spec-frontmatter.schema.json` used to stop the validator with a
  raw `JSONDecodeError` traceback, and valid JSON that was not an object (`[]`)
  crashed with `AttributeError`, and bytes that are not UTF-8 crashed with
  `UnicodeDecodeError`. Each is now reported under the usual
  "Spec validation FAILED" banner, naming the file and the read, parse or
  top-level type error, and the run exits 1 before any check reads the file.
  The same holds for a file that exists but cannot be opened (`OSError`) and
  for the two decoder limits that are not syntax errors: nesting deep enough to
  raise `RecursionError`, and an integer past Python's 4300-digit conversion
  limit (`ValueError`).
- `tests/spec_enforcement_matrix.sh` gains eight cases: three syntax errors, a
  registry that is not UTF-8, a non-object top level for each file, a registry
  nested 100,000 deep and a 5,000-digit integer. Each needle names the file,
  and the decoder's own detail wherever Python words it the same from 3.11 to
  3.14. All eight fail against the old script. The deep-nesting case accepts
  either diagnostic, because only some Python builds overflow at that depth.
- `tests/test_validate_specs_read_error.py` covers the two failures no fixture
  can force portably, for each file: it fails the read itself (a directory in
  the file's place stops at the earlier "is missing" line, and a permission
  bit does not stop root) and it makes `json.loads` raise `RecursionError`.

### Fixed — merged PRs comment on their Jira ticket again, and a failed comment fails the job (PLZG-383)

- `jira-auto-transition.yml` read `ATLASSIAN_EMAIL` and `ATLASSIAN_API_TOKEN`,
  which are blank in Actions, so every merge comment went out unauthenticated,
  Jira answered 404, and the job still ended green. It now sends the
  pre-encoded `ATLASSIAN_API_TOKEN_BASE64` credential from the
  `confluence-publish` environment, as `confluence-docs.yml` and
  `flow-snapshot-refresh.yml` do. That environment admits only `dev` and
  `main`. Neither PR trigger reaches it: a `pull_request` run is checked
  against `refs/pull/<n>/merge` even after the merge (refused on PR #569), and
  `pull_request_target` is blocked by default in public repositories (every run
  after PR #571 ended in `startup_failure`). The workflow now runs on the push
  a merge makes to `dev`/`main`, finds the PR whose merge commit is the pushed
  tip, and binds the environment only when its title names a PLZG key. A merge
  commit no PR claims raises a warning. A missing secret, an HTTP failure or a
  connection failure on any key raises an error annotation and fails the job
  after every key is tried.
  The workflow still only comments; Done stays a separate step (`D-032`).

### Security — `check_sync.sh` no longer passes an option-shaped base ref to git (PLZG-127)

- `PLZG_BASE_REF=--upload-pack=<program>` (or `origin/--upload-pack=…`) reached
  `git fetch` as an option, and with a local-path or file remote git ran that
  program. The script then fell back to `origin/HEAD` and reported "in sync" with
  a branch nobody asked about. A `PLZG_BASE_REF` starting with `-` is now
  refused as UNKNOWN (exit 0 in warn mode, 1 with `--strict`), and the by-name
  fetch ends option parsing with `--`. `tests/check_sync_matrix.sh` covers both
  spellings and checks that the injected program never runs.

### Fixed — a restarted bridge's memory status, and a check for the cause of a failed setup (PLZG-374)

- After a bridge restart the game could keep the previous bridge's
  `Memory: saved` beside a new failure (`Setup: failed (memory_unavailable) ·
  Memory: saved`), because the client store merged memory status across the
  reconnect. A new connection's first workspace observation now sets current
  memory status; within a connection an older revision still cannot regress it.
- `repository_setup_invalid` no longer tells every project to narrow its
  contents and restart. A project with commits has nothing to initialize; a
  project without commits whose proposal was too large can narrow the seed with
  `.gitignore` and ask the Chief Architect again on the same bridge.
- QUICKSTART's "Setup: failed" section gains a row for that code and a second
  check that runs the bridge's own inspection and note creation and prints the
  underlying error the bridge keeps private. It defers recovery as bridge start
  does, so pending work in existing notes is left alone.
  `tests/test_quickstart_setup_check.py` runs it.

### Fixed — a failed project setup names its cause in the HUD (PLZG-374, OFFICE-319)

- Every bootstrap failure used to render as `Setup: failed · Memory: unavailable`:
  the HUD dropped `workspace_state.reason`, and the memory status was the
  default from before bootstrap, not a memory fault. Both HUD lines now read
  `Setup: failed (<code>) · Memory: <status>`, with `Memory: not loaded` when
  setup stopped before the notes were read and the failure was not in memory.
- The Readiness notice for a failed project no longer gives the department
  "needs inspection… ask the Chief Architect" text, which led to a
  `workspace_invalid` dead end at **Prepare this project**. It gives
  `Project setup failed (<code>)` and a fixed next step per code. Usually that
  means running the QUICKSTART "Setup: failed" checks and restarting the bridge.
  A malformed reason (anything but a single lowercase code) renders as
  `unknown`; a well-formed code the HUD does not know is shown with the generic
  next step.
- `tests/character_domain_test.gd` covers `workspace_invalid` and
  `memory_deadline` in both panes with the packet the real bridge sends for a
  bare repository. QUICKSTART gains a "Setup: failed" section. The bridge
  sources, fail-closed behaviour and D-038/D-039 are unchanged. Logging a
  failed bootstrap and the first-run memory deadline remain separate work.

### Fixed — bridge tests skip on Git without `--no-lazy-fetch` (PLZG-348, OFFICE-293)

- On Git 2.43 the bridge's fail-closed `--no-lazy-fetch` (QUICKSTART's M12
  requirements) failed about 30 `bridge/tests` files, and `test_project_service.py`
  hung waiting on a review its failed bootstrap never started. New
  `bridge/tests/git_gate.py` probes `git --no-lazy-fetch version` once and skips
  with "Git 2.44 or later required for --no-lazy-fetch (found X)". It is called
  where a test first needs the bridge's Git: `test_workspace.repository()`,
  `test_repository_setup.project()`, `test_project_service.settled()` and the
  tests that inspect a directory that is not yet a repository. Tests that need
  no Git, or bring their own fake Git, still run on 2.43. `test_git_gate.py`
  covers the skip, the strict failure and a missing Git.
- `PLAZA_REQUIRE_GIT=1` fails instead of skipping, like `PLAZA_REQUIRE_GODOT`.
  CI's bridge and Godot integration steps and the npm integration scripts set it.
  `scripts/m12_live.py` strips it from the bridge child's environment, which
  rejects unknown `PLAZA_` overrides.
- On Git 2.43 without Godot, `bridge/tests` now finishes in about 17 s:
  1359 passed and 788 skipped, every skip with its reason.

### Fixed — domain chat controls work before the first editor import (PLZG-365)

- Directly launching the game could open the office without a working domain
  panel. The panel now preloads its store script instead of relying on the
  editor's global class cache. CI runs smoke before import as well as after it.

### Fixed — dialogue-panel test passes at low fixed frame rates and `--time-scale 8` (PLZG-363, OFFICE-308)

- The watchdog in `tests/dialogue_panel_test.gd` was a 20 s `SceneTreeTimer`,
  which counts game time. At `--fixed-fps` frames run unthrottled, and the
  test's real-time waits (the 30 ms `wait_for_reveal` timeouts) spun about
  1,190 frames, so at `--fixed-fps 60` the watchdog fired 25 checks in. It now
  checks a 20 s wall-clock deadline on the tree's `process_frame`, which also
  fires while the tree is paused; an injected hang, paused or not, still fails
  the run after 20 s, with and without `--fixed-fps`.
- With `--time-scale 8` (or any frame of 50 ms game time or more, such as
  `--fixed-fps 15`), three native-click checks failed. `RichTextLabel` re-reads
  the pointer from its last motion event every 50 ms while the button is held;
  headless input had sent none, so the label extended the selection to a stale
  point. The SubViewport double/triple click now reports the pointer while the
  button is held, and the headless selected-click releases in the same frame,
  because the root viewport cannot report a headless pointer. Desktop (X11)
  paths are unchanged.
- All 291 checks pass with no flags, at `--fixed-fps` 5, 15, 30, 60, 120 and
  1000, and at `--time-scale 8`. Very slow time scales are not supported: the
  drag helper waits 0.08 s of game time, so `--time-scale 0.001` still exceeds
  the 20 s watchdog. Test-only change.

### Fixed — dialogue-panel reveal checks no longer depend on frame rate (PLZG-362, OFFICE-307)

- `tests/dialogue_panel_test.gd` used to wait a few frames and expect the reply
  to be partly shown. How far the reveal got depended on how fast frames ran:
  CI run 49219833723 failed two checks, and `--fixed-fps 1000` failed four.
  The test now turns off the panel's own `_process` for these checks and
  advances the real panel by a set number of characters instead. The
  partial-text checks are unchanged. The post-eviction check now turns the
  panel's own processing back on before eviction, then waits up to 2 s of real
  time for the reveal to advance. A frozen reply still fails the test. Two new
  checks confirm that the reveal does not move while no panel time passes and
  that it is partway through before eviction. Test-only change.

### Added — a test pins the `collect_until` timeout message (PLZG-360, OFFICE-305)

- `bridge/tests/test_domain_fakes.py` calls `collect_until` with a count it
  cannot reach and checks the `AssertionError`, the summary line with both
  counts, and the printed packet list, which it parses back with
  `ast.literal_eval` and compares with its own copy of the packets, including
  a 2,020-character payload. Line wrapping does not matter. Reverting to a
  bare `TimeoutError`, dropping a packet, dropping one field of a packet,
  truncating the repr or shortening a packet in place each fails it.
- `collect_until` takes a `timeout` argument, default 3 s as before, so the
  test passes `timeout=0` and adds no wait to the bridge suite.

### Changed — a domain-session timeout in tests now prints what arrived (PLZG-358, OFFICE-303)

- `collect_until` in `bridge/tests/domain_fakes.py` now fails with an
  `AssertionError` that gives the expected `domain_result` count and every
  packet received, in full. It used to raise a bare `TimeoutError`. Test-only
  change; it affects only the failure message.
- On PR #500, `test_run_admitted_while_terminal_is_pending_is_accepted_after_it`
  failed once in CI with a `memory_unavailable` `domain_error`. pytest's
  `saferepr` cuts the middle out of a long repr, so the log shows the same
  text for two, three or four packets. It does not show that only two arrived,
  and `domain_result(run)` may have been there. 750 local runs did not
  reproduce the failure: 300 serial, and 450 as three parallel loops with two
  CPU-bound processes on a 2-CPU machine. The cause is still open.

### Fixed — Claude review of a merge-from-base push reviewed the base (PLZG-355)

- `claude-review.yml` now notices when a push brings in base-branch commits:
  a merge of `dev` into the PR branch, or a rebase onto it when the runner
  has the old head (since PLZG-359 above it tries a bounded fetch of that
  head first; a force-push whose old head is still missing after the fetch
  falls back to a full review). The review then
  covers only the paths in the push that the PR itself changes against its
  merge base (since PLZG-359 above, its old or new merge base, so a change the
  push dropped counts), such as a conflict resolution in `CHANGELOG.md`. If
  there are none, it skips the model run. Before this, the delta review
  described other PRs' work, and on PR #503 its "no changes needed" verdict
  was about PR #507's code.
- The status comment names the new scopes (`base_sync_pr_paths`,
  `base_sync_only`) and the skip status `skipped_base_sync_only`. It also
  says a limited review is no verdict on the base branch.

### Changed — the first-suspension test reads the queue, not the socket (PLZG-349, OFFICE-294)

- `test_terminal_delivery_enqueues_before_its_first_suspension` now records
  each insert through an `asyncio.Queue` subclass that delegates to the real
  `put_nowait`, patched in only while `ConnectionState` is built. It runs
  `deliver` as a task and queues a `call_soon` callback right behind it, which
  copies the inserts after the task's first step and before anything that step
  schedules. The test then lets delivery finish and requires the packet on the
  socket, so it no longer counts ten loop turns or requires a set number of
  later suspensions. Test-only change.
- It now fails `await asyncio.shield(emit(...))` in `deliver`, which the
  socket check passed because the shielded task enqueued during the ten turns,
  and passes an `await asyncio.sleep(0)` after `emit` in `deliver` or after
  `put_nowait` in `send`; the old `StopIteration` check failed the first. The
  PR #496 mutants still fail and its non-suspending control still passes
  (20 of 20 runs each). The docstring says "any suspension" rather than
  "any await".

### Fixed — `--if-due` owes nothing on an ended sprint, whatever `as_of` holds (PLZG-354)

- `due()` in `scripts/refresh_flow_snapshot.py` now checks whether a sprint
  with a readable end has ended before it looks at `as_of`. An unreadable or
  future `as_of` on a sprint left open past its end used to rebuild and write
  a snapshot that clause (b) then rejected; it is now reported as not due, like
  every other ended-sprint case, so the run fails at one step until the sprint
  is closed (PLZG-249). While the sprint is running both are still repaired,
  and the `--if-due` help now says so. Follow-up to PLZG-351 (#507).

### Changed — delivery-coordinate check reads the onboarding docs (PLZG-352)

- `scripts/validate_delivery_coordinates.py` clause (a) now also scans
  `CONTRIBUTING.md` and `QUICKSTART.md`, so pointing a newcomer back at the
  deprecated Jira project fails CI instead of relying on a reader to notice.
  Frontmatter `status: HISTORICAL` or `SUPERSEDED` does not exempt them.
- `CONTRIBUTING.md` step 4 cites `docs/delivery-coordinates.md` for the
  deprecated key rather than naming it, which the widened check would flag.
- `tests/spec_enforcement_matrix.sh` gains four clause (a) cases: both files
  clean pass; either file naming the deprecated project fails, even when it
  declares a history status.

### Fixed — `--if-due` refreshes a bad `as_of` inside an unchanged sprint (PLZG-351)

- `due()` in `scripts/refresh_flow_snapshot.py` now reports a refresh as owed
  when the committed `as_of` is missing or not a timestamp, or falls before the
  start of a sprint that is still running, even when that sprint's window
  matches the board. Clause (b) rejects both, so the daily run used to skip the
  refresh and leave `dev` red until someone ran the workflow with `force`. A
  sprint left open past its end is still not owed a refresh, because none could
  pass clause (b) until it is closed (PLZG-249).


### Added — M13 gate evidence; M13 closes on its gates (PLZG-290)

`specs/evidence/m13-gates-2026-12-10.md` records every machine-checkable M13 gate,
and each one passed; the full suite passed 2866/2866 on the PR code tree `782bfcd`. Those gates are the crash, coordinator,
image and recovery suites, Godot history reopen, the pinned scenes, lint and spec
gates, a fresh performance receipt (`m13-state-performance-linux-2026-12-10.json`)
and both guard runtime checks. Six failures in the M14 `cloud_git` test came from
the sandbox's git configuration; they pass since #483 (PLZG-338) isolated it. Under `D-043` the M13 roadmap row
now reads complete on its gates. The owner desktop and OAuth check is follow-up
`PLZG-346`. No paid guard probe was run and no guarded source changed.

### Fixed — two stale doc lines found in board triage (PLZG-343, PLZG-163, PLZG-214)

- `CONTRIBUTING.md` sends contributors to Jira project `PLZG`, not the
  deprecated `TO`.
- `docs/devops-setup.md` says `advisorModel` is also set at project scope in
  `.claude/settings.json`, which takes precedence over the user-level value.
### Added — the flow snapshot refreshes itself (PLZG-322)

- `scripts/refresh_flow_snapshot.py` re-reads every `PLZG` issue from Jira,
  paginated to the last page, counts by status category, ages each in-progress
  item and reads the active sprint on the project's one Scrum board, then
  rewrites `data/plzg-flow-snapshot.json` under the committed file's own prose
  (`$comment`, `regenerate`, `wip_limit`, `forecast_blackout`). `--dry-run`
  prints and writes nothing. A Jira answer missing its sprint list, a status
  category or a created time stops the refresh and leaves the file alone. The project comes from the snapshot and the site
  from `scripts/pm/_atlassian_guard.py`; no new coordinate (`D-026`).
- `.github/workflows/flow-snapshot-refresh.yml` runs it daily with
  `--if-due` (between sprints once the committed snapshot is 7 of its 14 days
  old; at once when the board's sprint changes), checks the result with
  `validate_delivery_coordinates.py`, and opens or updates one refresh PR into
  `dev`, reading Jira with the `confluence-publish`
  environment's credential. `ci.yml` gains `workflow_dispatch` so the refresh PR,
  pushed with `GITHUB_TOKEN`, still gets its required checks. Top-level
  permissions stay `contents: read`. The 14-day expiry itself is unchanged:
  retiring it is open conflict §4.11 and the owner's call.


### Added — the terminal's enqueue is checked without timing (PLZG-347, OFFICE-292)

- New `test_terminal_delivery_enqueues_before_its_first_suspension` steps
  `deliver(ConnectionState.send, terminal)` once by hand and requires the
  packet on the socket without resuming it. Any await before the enqueue in
  `deliver` or `send` now fails, however short. The PR #474 wire test only
  caught a terminal held longer than the next Run's preparation (about
  100 ms): of five mutants before `put_nowait` it failed one, and the new
  test fails all five plus an `await asyncio.sleep(0)` in `deliver`
  (20 of 20 runs each). A non-suspending await still passes.
- Both back-to-back order tests now wait on the public
  `snapshot()["execution_state"]` instead of the private `_inflight`.
  Test-only change.


### Added — the Run packet order is checked on the wire (PLZG-336, OFFICE-257)

- New `test_back_to_back_runs_reach_the_socket_in_order` submits two Runs
  through a real `ConnectionState`, using its own `send` as the session sink,
  and checks `accepted, result, accepted, result` on what the socket receives.
  The PLZG-328 test checks the same order on an in-memory list.
- The order rests on `ConnectionState.send` enqueueing before its first
  suspension. Mutants inserted before `put_nowait`: `await asyncio.sleep(0)`,
  a uniform 50 ms sleep and a `to_thread` hop kept the order in the measured
  runs, which nothing guarantees (a stalled executor thread can reorder the
  hop). Holding only the terminal for 1 s puts the next Run's acceptance
  ahead of it, and the new test fails while the PLZG-328 test still passes.
  Test-only change.
### Added — two tests for the restored-snapshot warning (PLZG-340, OFFICE-261)

- `cloud-runner/test/workspace.test.ts` covers a first `sync: false` start
  on an instance restored from a stale snapshot (warned, with
  `uncommittedLost: true`) and a second consecutive `sync: false` run on a
  restored instance (not warned). Test-only; carried over from the review of
  the superseded PR #471.
### Documentation — clients learn what can precede a terminal (PLZG-337, OFFICE-258)

- `bridge/PROTOCOL.md` § Replay and connection admission now states that the
  bridge clears a Run's in-flight slot before it attempts terminal delivery, so
  a `domain_state` read can report `execution_state` `idle` before the
  terminal `domain_result` arrives, and that a `domain_state` read, an inline
  admission rejection and a retained-request replay can arrive ahead of that
  terminal (PLZG-328). The matching comment at the clear in
  `bridge/domain_session.py` is deferred to the next PR that already
  refreshes the M12 guard evidence for that file.
- Corrected after merge (PLZG-344, OFFICE-274), answering a review finding on
  #473 that was unanswered at merge: `idle` can precede the terminal but need
  not, because a session that is `stopping` or `cleanup_failed` reports that
  state instead (`DomainSession.snapshot()`); a fresh Run's acceptance is
  ordered after the terminal on the same connection only, since each
  connection has its own send queue; and an accepted Run settles on its
  `domain_result` while a submission rejected before acceptance settles on its
  correlated `domain_error`.

### Added — the bridge logs the runner's restored-snapshot warning (PLZG-339, OFFICE-260)

- `bridge/cloud_owner.py` reads the runner's `run started` event for the
  Run in flight and, when it carries a `warning` (PLZG-335: a `sync: false`
  run on an instance restored from a snapshot), writes it to the bridge log as
  `<department>: run start: runner warned: <warning>`, scrubbed like every
  other runner text. Until now a Run and rebase that hit this case reported
  success with no notice anywhere on this machine. The `domain_result` and
  the panel are unchanged; whether the warning should also reach the player
  is an open owner question on OFFICE-260.

### Fixed — a stuck `settled_terminal` wait now names the tasks it is waiting on (PLZG-332, OFFICE-253)

- `settled_terminal` still waits until the test task is the only task on the
  event loop, but a timeout no longer surfaces as a bare `TimeoutError`. It
  fails with whether `_inflight` cleared, how many `domain_result` packets
  arrived, and the `repr` of every other task still on the loop. A fixture or
  bridge task that outlives the run now reads as that task, not as a bridge
  regression. A new test pins the message. Test-only; no bridge behaviour
  changes.

### Changed — Codex reviews PRs only on request (PLZG-333, OFFICE-254)

- `.claude/pr-workflow.md` and `CONTRIBUTING.md` say not to wait for an automatic Codex review: comment `@codex review` to ask for one. The observed automatic review attempts since 2026-07 hit the account's usage limit.

### Fixed — the clean-run log test no longer waits out the 300 s outage limit (PLZG-334, OFFICE-255)

- `test_a_clean_run_logs_nothing_and_never_the_result_or_the_prompt` took
  300 s locally and in CI (11:35:40 → 11:40:41 in the `Bridge Unit Tests` job
  of #456). Its second run is run 2, but the scripted status still named run 1,
  so `_poll` never saw its run and gave up after `OUTAGE_SECONDS` with
  `cloud_run_lost`. That ending logs nothing, so the test passed without the
  clean run it names ever happening. The status now names run 2 and the test
  asserts the run succeeded; it takes about 0.4 s. The bridge is unchanged.

### Fixed — the in-flight clear's packet ordering is pinned and documented (PLZG-328, OFFICE-249)

- `DomainSession._finish_run` clears `_inflight` before it delivers the
  terminal `domain_result`. That cannot put a fresh, successfully admitted
  Run's `domain_accepted` ahead of the terminal: nothing awaits between the
  clear and the delivery task being created, so a Run admitted in that gap
  starts its job after it. Replies admission delivers inline (rejections,
  retained-request replays) and a `domain_state` read can still precede it;
  the owner accepted that ordering on OFFICE-249.
- New `test_run_admitted_while_terminal_is_pending_is_accepted_after_it`
  arms a second caller that admits a Run as soon as the clear happens, checks
  it got in before the terminal reached the sink, and checks the order on the
  sink. Its docstring records why the order holds. Test-only: a comment in
  `domain_session.py` would invalidate the committed M12 guard evidence.

### Added — a container test of the way out of a 412 (PLZG-331, OFFICE-252)

- `cloud-runner/test-container/unsynced-run.ctest.ts` drives the Worker's
  routes and a real Workspace against a container: a diverged clone answers 412,
  the retry with `sync: false` answers 202, and a stand-in agent that rebases
  ends with the closing push in the status; one that leaves the clone diverged
  ends with `pushError`. The Workspace runs in Node with in-memory storage
  (`test-container/workers-stub.ts`). The development deploy has not run the
  sequence yet. (True when written on 2026-12-08. The deploy ran it on
  2026-12-10 and 2026-12-11: see the PLZG-311 redeploy entry in this
  section.)

### Fixed — the stop-budget test no longer depends on scheduler speed (PLZG-326, OFFICE-247)

- `test_stop_waits_one_budget_in_all` still slept a real 0.3 s inside a 1 s
  budget, so one 0.8 s event-loop stall failed it with the bridge unchanged.
  The bridge is still unchanged. The test now patches `cloud_owner`'s
  `asyncio` with a logical clock that only the test moves: 40 s while
  `start_run` is held (released only by the test), then to the deadline to end
  the run-end wait. The launch, runner-stop and run-end waits must each end at
  the configured 60 s; a fresh or changed budget fails it, and no wall-clock
  stall can.

### Fixed — the bridge persistence tests now catch an extra terminal packet and an empty replay (PLZG-327, OFFICE-248)

- The three tests PLZG-323 touched waited for *a* `domain_result`, so a second
  one delivered after the first went unnoticed. A shared `settled_terminal`
  helper now waits until no other task is left on the event loop, so a late
  delivery has either landed or cannot happen, and requires exactly one
  `domain_result`.
- `test_duplicate_during_commit_executes_once` asserted `packets[-1] == terminal`
  after the re-send, which held even when replay sent nothing. It now requires
  the re-send to append exactly the retained terminal. Test-only; no bridge
  behaviour changes.

### Added — a way out of the cloud runner's 412 that keeps the clone (PLZG-317, OFFICE-238)

- `POST /workspaces/:name/runs` in `cloud-runner/` takes `sync: false`
  (default `true`): the run starts without the fetch and fast-forward, so a
  prompt can tell the agent to rebase a clone that answers 412. Before this the
  only exit was `DELETE`, which lost unpushed commits, uncommitted files and the
  conversation. The `run started` event carries `sync: false`; the runner
  never rebases, resets or force-pushes. The bridge sends it for a Run with
  `recover_sync` (PLZG-329, below).

### Added — Run and rebase: the bridge's way out of a runner 412 (PLZG-329, OFFICE-250)

- A `domain_query` may carry `recover_sync: true`, valid only for a cloud
  department (a local one answers `invalid_request`). The bridge starts that one
  run with the runner's `sync: false`; the task text, which the player writes,
  asks the agent to rebase. The bridge adds no prompt of its own, and the next
  Run syncs again. Owner decision 2026-12-08: an explicit action, not an
  automatic retry.
- **Changed:** a 412 at run start now ends the Run with its own terminal reason,
  `cloud_fast_forward_refused`, instead of `cloud_sync_failed`, which keeps the
  two faults on this machine (a pushed commit that cannot be taken here, a
  cloud note that cannot be written). The domain panel shows **Run and rebase**
  only when the current session's latest cloud Run ended
  `cloud_fast_forward_refused` and Status reports no later result.
- This touches three guarded sources (`domain_protocol.py`, `domain_session.py`,
  `failure_diagnostics.py`),
  so the guard probe was run again on this source (f2953ff) in both permission
  modes on 2026-12-09 (33 cases each, all accepted, no errors) and
  `bridge/tool_guard_acceptance.json` is replaced from the two unchanged
  reports. That run used OAuth (`CLAUDE_CODE_0AUTH_TOKEN`), not an API key.

### Added — a warning when a recovery run starts on a restored snapshot (PLZG-335, OFFICE-251)

- In `cloud-runner/`, the `run started` event of a `sync: false` run on an
  instance restored from a snapshot, with no run started on it since, carries
  a `warning`. Changes made to the clone after that snapshot, such as by a
  diff driver during `GET /diff`, may be missing, and until now the status
  reported `uncommittedLost: false` with nothing else to tell. Owner decision
  on OFFICE-251.

### Added — tests for an unsynced start on an instance marked for replacing (PLZG-330, OFFICE-251)

- `cloud-runner/test/workspace.test.ts` covers a `sync: false` start after a
  412 whose sweep left an agent process: the instance is replaced, the stored
  snapshot (or the one the alarm saves) is restored, the sync is skipped and one
  task starts. Each loss case (no snapshot, a snapshot that does not start, a
  pending one dropped) is tested for what the caller sees: `restored:
  "branch"`, `uncommittedLost: true` and the events that name it. The README's
  412 note now states this instead of an unchecked claim.

### Fixed — the stop-budget test no longer races the runner launch (PLZG-325, OFFICE-246)

- `test_stop_waits_one_budget_in_all` stopped after a fixed 10 ms sleep, so a
  slow cloud-note write let the stop land before `start_run` and end clean
  (CI run 47707965190). It now stops only once `start_run` is entered, and
  checks that every wait in `stop()` ends at the same deadline instead of
  timing the whole stop on the wall clock.
- New `test_a_stop_before_the_run_start_is_clean_and_starts_nothing` holds the
  note write to cover that ordering: a clean stop, no `start_run`, no runner
  stop, and the note as it was. Test-only; no bridge behaviour changes.

### Added — the owner's direction of 2026-12-06, for review (PLZG-320)

- Three `DRAFT` documents, which by themselves change no decision, milestone or
  roadmap of record: the direction as goals `G-01`–`G-10` with the list of
  governed documents that state a different scope
  (`docs/designs/2026-12-06-operating-company-direction.md`), a draft roadmap
  from M13–M15 to it (`specs/roadmap-operating-company-draft.md`), and a review
  of every registered decision with the owner questions `Q-00`–`Q-17`
  (`specs/operating-company-decision-review.md`).
- **Five owner rulings, doc set 0.2.19.** `D-040` restates the unlock
  mechanic and supersedes `D-009`; `D-041` makes the app the IDE and the game
  experience the roadmap's last stage, with `D-008` and `D-019` deferred to it;
  `D-042` defines the office designer and its hard boundary at the bridge–UI
  interface, amending `D-038`; `D-043` closes work on its gates without
  waiting for the owner, except for changes to permission modes, credentials
  and tool-guard policy; `D-044` names the td2do ledger as tracker of record once it is
  built, and is not in effect until then. No runtime behaviour changes.
- Open conflict §4.16 records that the direction and the governed set
  disagree; it stays open for the questions not yet answered. `specs/roadmap.md` gains a dated state check and a pointer to the
  draft, and its M13 and M14 rows now say what is merged and that each closes
  on its gates under `D-043`.
- Confirmed by the owner on review of the PR: `D-019` is deferred; `D-005` is
  expected to stand under `D-042`, to be shown by the swap test, with
  `scenes/bridge/` and `tests/` outside the designer's reach; `D-043`'s
  exception is narrow (permission modes, credentials, guard policy); `D-041`
  is build order and stays in `PLATFORM-DECISIONS`.

### Added — one status command for the three repositories (PLZG-321)

- `python3 scripts/project_status.py` (or `npm run status`) prints, for the
  Plaza, pr-gate and td2do: the branch, ahead/behind against the integration
  branch, uncommitted files, open pull requests with their failing checks and
  the open issue count; then the open Jira count and the M13–M15 rows of the
  roadmap on the integration branch. Read-only apart from `git fetch`. It exits
  1, and says what it could not read, when a remote or service does not answer.
- It can be run from another checkout by path. The Plaza's `.env` outranks the
  caller's environment for the Jira coordinates, because a shell in a sibling
  repository exports its own project key.
- Run from a worktree, it reports that worktree's branch and uncommitted
  files; the siblings and the Jira `.env` are found from the main checkout.
- The remote is asked for its default branch on every run, and a Jira
  credential is proved before a count is read: Jira answers a caller it does
  not recognise with 200 and zero, which read as an empty board.
### Fixed — two cloud sync checks from the stage 2 plan review (OFFICE-236)

- A cloud Start whose first runner status names another repository or branch
  (a workspace left under the same name) is refused as `cloud_refused` before
  the cloud note is written or anything is pushed. Before, the Start could push
  and, after a failed push of that other workspace, leave the note unsynced
  while every later cloud Start got a 409.
- When GitHub's branch is already past the commit the runner reports as pushed
  (a second writer), the worktree still stops at that commit, but the cloud
  note now stays unsynced instead of clearing with the worktree behind GitHub.
  The next cloud Start fast-forwards to GitHub's tip and clears it.
- The other three findings are recorded as rulings in the stage 2 plan.

### Changed — the cloud runner's contract, ahead of stage 2 (PLZG-311)

- Not deployed: the development deploy still runs the earlier code.
  (True when written in November 2026. Deployed on 2026-12-10: see the
  PLZG-311 redeploy entry in this section.)
- `GITHUB_TOKENS`, an optional secret, maps `owner/repo` to a GitHub token.
  With it set, `PUT /workspaces/:name` answers 422 for a repository it does
  not name. Without it, `GITHUB_TOKEN` is used as before.
- A run may carry a `conversation` key. A key that differs from the stored one
  starts a new conversation, and the status shows the key while that
  conversation can be resumed.
- A run now starts from the branch as it is on GitHub: the clone is
  fast-forwarded first. A clone that cannot be fast-forwarded answers 412, a
  branch that cannot be fetched answers 502, and no run starts. A start with
  `sync: false` is the way out of a 412 (PLZG-317); `DELETE`, which was the
  only exit before it, destroys the clone's unpushed work.
  This narrows the PLZG-312 gap and does not close it.

### Added — cloud departments, the bridge side of stage 2 (PLZG-311)

- Opt-in and off by default: `CLOUD_DOMAINS` (department ids), `CLOUD_RUNNER_URL`
  (an origin) and `CLOUD_DOMAIN_LIMIT` (default 3) in the bridge settings, and
  a caller secret in `~/.config/plaza/cloud-runner-secret` (mode 0600). A
  listed department runs its agent on the cloud runner; the bridge pushes its
  `plaza/workspace-*` branch when it starts (never forced, never after a
  run) and fast-forwards the worktree to the commit the runner pushed. Local
  departments and their packets are unchanged. Documented in
  `bridge/PROTOCOL.md` and `QUICKSTART.md`.
- The reason behind a cloud refusal is one line on the bridge's stderr from
  the `bridge.cloud` logger (department, step, what happened; scrubbed, cut
  to 300 characters), never in the `LOG_DIR` archive. A Stop that arrives
  during a cloud Start waits for it. A Start never pushes this machine's
  commits over a runner clone whose last push failed or whose run was lost,
  and a 2xx answer the client could not read leaves the cloud note unsynced.
  `CLOUD_RUNNER_URL` is checked whenever it is set, the caller secret must be
  ASCII and is redacted by the recorder, an unreadable cloud note refuses the
  switch to local as `git_failed`, and a cloud session with no runner is
  refused at Start as `cloud_unavailable`.
- After the review: a Stop of a cloud department asks the runner to stop
  whenever a run it sent may still be going, which now includes a run start
  that got no answer or a 2xx the client could not read, all within one 60 s
  budget. A run start refused with a redirect, a 4xx or a 502 started nothing:
  it adds no such doubt, leaves any earlier one, and puts the cloud note back
  to its earlier value. When a Stop cannot get the runner to answer while a run
  may be going, that Stop and each later one answer `cleanup_failed`, and so
  does the bridge's shutdown, until the runner answers a stop or a status
  settles the run or shows it is over. A cloud Start whose first runner
  status is `lost` or has a `pushError` writes the cloud note as unsynced
  before anything is pushed or created. A Stop during a cloud Start leaves the
  note unsynced when the runner's pushed commit is not on the branch here.
- These changes touch eight guarded sources, so the guard probe was run again
  on this source in both permission modes on 2026-11-20 (33 cases each, all
  accepted) and `bridge/tool_guard_acceptance.json` is replaced from the two
  unchanged reports. That run used the claude.ai account login, not an API
  key.
- Not deployed or live-checked: the development deploy still runs the earlier
  runner code. (True when written in November 2026. The runner was redeployed
  on 2026-12-10 and passed eleven of twelve of its own acceptance checks on
  2026-12-11; the seven bridge checks are not run: see the PLZG-311 redeploy
  entry in this section.)

### Decided — the six stage 2 proposals for the cloud runner (PLZG-311)

- On 2026-11-19 the owner confirmed the six proposals in the M14 runner
  design, §6.7: a cloud department keeps its local worktree; the bridge pushes
  `plaza/workspace-*` branches only, never by force, when a department starts
  on the cloud or switches to it; the runner uses one token per repository now
  and a GitHub App later; End session starts a new cloud conversation and the
  workspace goes only with the department; a cloud run finishes and pushes
  when its claim lapses; workspace names stay per checkout. No code changes
  with this; the plan is
  `docs/superpowers/plans/2026-11-19-m14-cloudflare-runner-stage2.md`.

### Changed — the cloud runner's agent is no longer root (PLZG-311)

- In `cloud-runner/`, Claude Code now runs as a user of its own (`agent`) in
  the container, with no-new-privs. The files the runner trusts about a run
  (its pid, exit code and logs, in `/workspace/task`) are root's alone, so an
  agent can no longer end its own run early or misreport its exit code by
  writing them. Owner's decision for stage 2, 2026-11-15.
- Every git command the runner runs in the clone (clone, push, diff, the
  restore probe) runs as the agent, so a hook or diff driver the agent plants
  never runs as root.
- A snapshot taken from an image with another layout is not restored; the next
  instance clones the branch. A workspace from before this change is meant to
  start that way; see the deploy note below for what was seen.
- The test-only `exec` route runs as the agent; `"root": true` asks for root.
- New `npm run test:container` runs the runner's commands in a container built
  from the Dockerfile (needs Docker). CI's `Cloud Runner` job runs it.
- Deployed to the development Worker on 2026-11-15. The acceptance suite and
  the redeploy check ran on it; the results are in
  `docs/research/cloudflare-durable-objects/spike-c.md` (logs 8 to 11). A
  snapshot with no layout mark was refused there. The one workspace taken
  across the redeploy was not: the old code still answered it for a short
  while after the deploy and restored its old snapshot (`cloud-runner/README.md`,
  known gaps).

### Fixed — the cloud runner's live output and idle stop, found on the deploy (PLZG-311)

- The development Worker was redeployed on 2026-11-17 from `dev` at 7fc2982
  (code only) and runs the sweep of the agent's processes. The acceptance
  suite's new check `R` passes there in the full run. Check `S` failed in that
  run in its own setup (the exec that plants the stray process timed out), was
  corrected, and passes when run alone (`ONLY=S`); the full suite ran with
  the corrected check on the second deploy (below). A run of 20 minutes, the idle
  stop, an unreadable task file and an oversized result line were tried on the
  deploy for the first time; the evidence is in spike C, logs 12 to 14.
- A running run's output reaches `stdout.log` at once. The copier (`head -c`)
  wrote through stdio, so the event log trailed a running run by up to 4 KiB
  of output. It now runs under `stdbuf -o0`.
- An exec's timeout timer ends with its command. It used to stay pending for
  the whole timeout (10 minutes after a clone, 5 after a push), which kept the
  Durable Object in memory and put off the container's 15-minute idle stop:
  it came 18.5 and 25.5 minutes after the last request in the two cases seen.
- Acceptance check `S` plants its process with its streams on `/dev/null`. With
  them attached, the exec timed out on the deploy and the check failed in its
  setup.
- The two runner fixes were deployed the same day from `dev` at a190791
  (version `d1e6e606`, code only). On that deploy the acceptance suite passes
  eleven of twelve checks, `S` among them in the full run (H fails as
  before); a line written during a run was in the log in the same exec; and
  the idle stop came 15.1 to 16.3 minutes after the last request in the two
  cases, each measured once (spike C, logs 15 to 17).
- Seen on that deploy and not changed: a run that commits nothing reports a
  push error when another writer has moved its branch since the clone
  (`cloud-runner/README.md`, known gaps).

### Changed — the cloud runner ends every process of the agent's after a run (PLZG-311)

- In `cloud-runner/`, a process the agent starts in a new session (`setsid`)
  used to survive the KILL of the task's process group and could change the
  clone during the push, the snapshot and the next run, and could keep the
  last of the run's output back. The runner now ends every process of the
  `agent` user when a run ends, before the push, before each snapshot try and
  before the next run starts, and replaces an instance where one is left.
- A diff or a test exec no longer replaces an instance whose snapshot is still
  pending; it used to drop the snapshot and clone the branch.
- A request for the bare root of an allowed host (`https://host`) is no longer
  refused.
- The AI Gateway's older cache headers (`cf-skip-cache`, `cf-cache-ttl`) are
  dropped from the container's requests like every `cf-aig-` header.
- The 409 for a workspace that exists with other settings now names the host
  list too.
- The container tests now drive every shell script the runner sends; the
  branches they do not reach are listed in the README.
- `scripts/acceptance.mjs` has two new checks, `R` (the bare root) and `S`
  (the sweep).
- Deployed to the development Worker on 2026-11-17 (see the entry above). What
  stays open is in `cloud-runner/README.md`, known gaps, with three entries
  added from an independent read of the code.

### Fixed — real domain sessions start again: fresh tool-guard evidence (PLZG-309)

- Every real domain Start failed with `sdk_error` since relay work claims landed
  (PLZG-299, PLZG-300): those changes touched four guarded sources
  (`bridge/server.py`, `domain_manager.py`, `domain_session.py`,
  `domain_protocol.py`) without new guard evidence, so the bridge refused to
  launch the SDK. The guard probe was run again on the current source in both
  permission modes (33 cases each, all accepted) and
  `bridge/tool_guard_acceptance.json` is replaced from the two unchanged reports.
- `bridge/tests/test_guard_evidence_current.py` now fails when a guarded source
  no longer matches the committed evidence. Other suites use a stand-in SDK
  client that skips that check, which is why nothing caught this.

### Fixed — a Stop during a relay re-claim always releases what it claims (PLZG-305)

- A re-claim is now registered before it stops the old beat loop, so a Stop that
  lands in that window still waits for the relay's answer and releases the claim,
  rather than leaving one that keeps being beaten with nothing to release it. A
  Stop's cancellation of the waiting Run is no longer swallowed while the old
  beats are being stopped. Through a domain session this window was already
  covered because Stop waits for the Run first; the fix makes the claim itself
  safe on its own.

### Changed — a lost relay work claim is claimed again before the next Run (PLZG-300)

- When the relay says a domain's claim was lost (lapsed or taken over), the
  running Run still finishes undisturbed, but the next Run now claims the domain
  again first, with the same holder, checkout and branch. If another runtime
  holds it, that Run is refused with `work_claimed` and the session stays up; if
  the relay does not answer, the Run goes ahead unclaimed and a later one tries
  again (since PLZG-307, the first Run after a 30 s wait rather than the very
  next one). A session whose relay did not answer at Start now also claims at
  its first Run.
- `domain_state` carries `work_claim` (`held`, `lost`, `unclaimed`) when claims
  are on, and both Godot surfaces show a notice for a lost or unclaimed domain.

### Fixed — relay work claims against the relay on Cloudflare (PLZG-303)

- The bridge's relay client now sends its own `User-Agent`. Cloudflare answered
  urllib's default one with 403 `error code: 1010`, so with `RELAY_WORK_REPO`
  set against the deployed relay every Start was refused and no claim was
  recorded. The local dev relay has no such check, so it did not show there.

### Added — opt-in relay work claims for domain sessions

- With `RELAY_WORK_REPO` set, a domain generation claims `plaza:<domain_id>` on
  the pr-gate relay's work board, beats while it lives, records a checkpoint
  (status, workspace branch and commit) after each Run, and releases as paused
  on Stop. A claim held by another runtime refuses Start (`work_claimed`); a
  relay that does not answer never stops local work. The original off-by-default
  setting is superseded by PLZG-369 above. See
  `bridge/PROTOCOL.md` § Relay work claims. `bridge/relay_work.py` was first
  vendored from codex-pr-review-gate-cc PR #59 (re-vendored since: PLZG-304
  above).

### Added — bounded SQLite application sessions (PLZG-290, implementation branch)

- Persist bounded project-scoped sessions and committed results in locked,
  sidecar-free SQLite images. Stop preserves the application session; explicit
  End records attribution after cleanup. Every fresh Start gets a new execution
  identity; restart/replay recovers history without SDK/model/tool activation.
- Classify accepted/dispatched crash outcomes without retrying work; reconcile
  domain notes only with exact retained-turn ownership. Supply a bounded quoted
  recap on the first Run of each fresh execution and restore both Godot work surfaces.
- Add offline `scripts/domain_state.py` export and ended-session deletion using
  safe exclusive UTF-8 JSON outputs and a durable backup before compacting commit.
  Document startup backend switching, limits, cleartext content and safe recovery.
- Add bounded source/runtime-bound performance and owner-acceptance receipts and a
  strict 33-case/mode guard campaign covering storage faults and stale executions
  through the installed callback, including transitions during awaited readiness.
- Settle retained duplicate Runs independently of rendering and exact Stop replies
  after a concurrent inactive status. Preserve scrolled result anchors through
  continuity notices and dialogue/pane handoff.
- Admit approved 2 MiB terminal frames independently of the 1 MiB display cache;
  settle receipts before whole-row omission, bound protected unsaved faults and
  reject oversized raw input before parsing. Acceptance observations tolerate
  the bounded marker-unlink/lock-close transition without retrying commands.
- Record full pinned local QA and representative/dense/64 MiB measurements; final
  independent review, fresh provider guards and owner desktop/OAuth acceptance
  remain pending. Historical M12 evidence keeps its original bindings.

### Changed — in-memory domain store extraction (PLZG-290, #373)

- Move bounded terminal history behind `DomainSessionStore` and `MemoryStore`.
  Preserve replay packets, output IDs, UTF-8 output limits and retained duplicate
  handling while keeping execution/checkpoint ownership in `DomainSession`.
- Add reusable store contract coverage and real session/store integration tests.
  This increment retains in-memory history only; persistence remains later work.

### Fixed — blocked department chat guidance (PLZG-295)

- Show fixed readiness guidance in both chat transcripts and distinguish project
  setup from department readiness. Explain workspace inspection, unconfirmed
  cleanup, reservations and capacity while keeping blocked work controls disabled.
- Refresh the selected representative's readiness alongside department status;
  clear stale guidance after observed recovery without starting or retrying work.
  Provider-free UI checks cover this correction; earlier live/clipboard evidence
  remains bound to its recorded sources, with laptop acceptance separate.

### Added — transcript clipboard controls (PLZG-293)

- Add compact Copy/Select All buttons and right-click menus to NPC dialogue and
  domain results, including disconnected history. Preserve selected plain text,
  Unicode and displayed labels; without a selection, copy the revealed transcript.
- Clamp explicit transcript Copy paths to revealed text and disable native
  selected-text drag export. Native PRIMARY selections contain only revealed text.
  Keep composer editing, reading position, keyboard traversal and explicit work
  controls; dismiss stale menus on scope changes.
- Store only revealed text in selectable labels and append plain text as replies
  advance, so native word/paragraph selection and PRIMARY release cannot access
  hidden suffixes. Preserve typewriter timing, genuine selection and rendered readback.
- Exercise actual panel input and add an optional X11/xclip desktop driver with
  independent clipboard reads and layout captures. Existing runtime acceptance
  stays bound to its original sources; native laptop checks remain separate.

### Fixed — M12 replies, diagnostics and requested shutdown (PLZG-289)

- Decode supported final answer/memory envelopes conservatively, preserve prose,
  and teach the real project-memory grammar without accepting unsupported aliases.
- Preserve partial failed output in enabled transcripts and show readable causes
  in both Godot panes. Keep operational diagnostics bounded, correlated and free
  of raw tool bodies; explain managed branch/root-cwd constraints without weaker
  readiness checks. Give domain command/execution events one owner.
- Route actual CLI SIGINT/SIGTERM through graceful drain. Retain failed NPC/Chief
  cleanup across request retirement, reap only captured owned children and keep
  recording/project ownership unclean when cleanup cannot be confirmed.
- Record 1,990 Python tests plus 118 subtests, eight Godot gates, fresh twelve-source
  guards (29/29 per mode at `ec5d236`) and one selected `dontAsk` Linux API-key live
  pass at clean `eaba12a`, bound to 48 relevant sources with three clean recording
  closures. CLI signal behavior has separate provider-free process tests. Preserve
  all historical evidence; owner laptop baseline behavior/latest OAuth are already
  confirmed, while this correction's laptop and remaining desktop checks stay open.

### Changed — M12 character work and acceptance runners (PLZG-289)

- Implement catalog-agent department routing, lazy per-department worktrees,
  project-shared memory, typed Chief preparation and shared dialogue/domain-pane
  controls. Refresh bounded guidance per Run and select strict boolean permission
  mode while retaining mandatory guards.
- Update live orchestration and strict evidence checks for explicit Core Start,
  working dialogue, independent extras, selected mode and context revisions.
  Offline tests include the runner's real Godot/Git flow with test-only SDK methods.
  Correct nullable extra-status validation and bounded observation/admission lock
  contention. Record fresh ten-source guard acceptance (29/29 in each mode at
  `ba5599b`) and selected `dontAsk` Linux API-key Godot/plain-client acceptance at
  clean `a582f11`. Preserve the earlier failed live report, historical guards and
  activation history. Laptop/native OAuth/desktop acceptance remains open.

### Documentation — M12 working-character amendment (PLZG-289)

- Ratify the owner-approved revised specification at `eadb0b4` (2026-10-22,
  “ok, build it”) in doc set 0.2.18. Scope synchronous conversation to extras and
  working catalog characters to department domains; adopt one worktree per
  project/department while retaining shared project notes. Approve contextual
  Start/Run, fresh bounded game/work guidance and guarded permission control.
- Reconcile D-033/D-034/D-038, original M12 and roadmap dependencies, resolve
  conflict §4.15, and register the authorized implementation plan. Preserve D-006
  as superseded and D-039 as project-scoped. No runtime or new acceptance claimed.

### Added — M12 bounded acceptance and operations (PLZG-289)

- Implement configured project bootstrap, real Chief approval, dedicated execution
  worktree, bounded repository notes and generation-aware Godot domain controls;
  Tasks 1–9 have independently reviewed deterministic coverage.
- Add the bounded `scripts/m12_live.py` runner, fake-child/provider failure tests,
  original SDK/default-factory observation, causal external nonce release,
  plain-client parity, restart/isolation and actual manifest/ownership teardown
  checks. No automatic paid retries or failed-artifact deletion.
- Document project config, Git/POSIX requirements, retained edits, recovery
  inspection, fixed guard-manifest activation and separate laptop/desktop gates
  in `QUICKSTART.md`. Fresh 29-case guard and real Linux Godot/plain-client
  acceptance passed at `c128b54`; preserve four failed reports and the accepted
  evidence under `specs/evidence/m12-*2026-10-21*.json`. All three bridge
  manifests closed, five SDK CLIs exited 0 and ownership detached cleanly.
  Laptop binary and M12 desktop acceptance remain open.

### Added — M12 design and implementation plan (PLZG-289)

- Record owner approval of the written M12 specification at `57b631f` on
  2026-10-21. Ratify configured project selection, reviewed repository bootstrap,
  dedicated worktree reservation and tool readiness checks (`D-038`), plus
  native three-file repository memory (`D-039`), in doc set `0.2.17`.
- Add the [M12 implementation plan](docs/superpowers/plans/2026-10-21-m12-project-execution.md)
  approved by the owner for subagent-driven execution on 2026-10-21. The approved scope includes
  explicit Start/Run, background work, client parity and NPC referrals to the
  Chief Architect. Runtime implementation and M12 acceptance remain pending.
- Record the owner's 2026-10-21 laptop acceptance of M10/M11 with Claude
  subscription and API-token authentication; the output cap was a setting.
  This supersedes the earlier outstanding-acceptance notes below.

### Changed — NPC execution through Claude Code (`D-037`)

- NPC calls now default to Claude Code through Agent SDK, with native CLI
  authentication. `CONVERSATION_BACKEND` adds a validated 21st non-secret setting;
  `messages_api` remains an explicit API-key-only mode, without automatic fallback.
- Fresh SDK clients receive bounded JSON conversation history per request;
  successful terminal output and cleanup precede history commit. The 60-second
  operation deadline and 4096 output cap remain; SDK cleanup can add about
  20 seconds. Model assignments, domain behavior and display/disk bounds remain.
- Separate live SDK/CLI evidence passed two-turn recall through real Godot and
  Python clients at 2026-10-18 22:32:53 UTC with a cloud API key and Haiku 5.5;
  four distinct observed SDK session IDs. Four live requests; billed amount not
  measured. Earlier API smoke remains historical direct-provider compatibility
  evidence, and frozen Sprint 6 proof is untouched. Owner readback, laptop
  subscription use and desktop acceptance remain unverified; the runner's open
  manifest does not prove graceful shutdown. M12–M15 remain planned.

### Added — M11 NPC conversation history and controls

- Bounded per-agent session transcripts, drafts and reading position; opaque
  request-ID correlation retains hidden replies and independent failures.
  Disconnect archives display history read-only and reconnect marks fresh model
  context without replay. Display limits stay separate from model/disk limits.
- Resizable, viewport-clamped chat with mouse scroll, paging, focus traversal,
  native composer edits and progressive reveal for newly visible replies.
- npm/CI gates for store, transport and real-panel scenes plus deterministic
  real Godot-client/Python-bridge delayed-response/reconnect integration using a
  fake provider. Existing smoke and bridge tests remain required.
- Required deterministic gates pass. The earlier bounded direct Messages API
  smoke recalled the nonce through Godot's current rendered assistant span and
  plain Python on the first attempt (two turns each); it is historical
  compatibility evidence, not Agent SDK proof. Frozen Sprint 6 evidence remains
  unchanged; separate corrected-runtime evidence is recorded above.
- Desktop mouse/keyboard/clipboard and OS-window acceptance remains outstanding;
  `QUICKSTART.md` publishes the checklist. M12–M15 remain planned.

### Changed — bounded independent Claude reviews

- Default the isolated reviewer to Sonnet 5.5; allow an explicit Opus 4.6
  override. Disable reviewer hooks, account-synced plugins/skills, advisor and
  subagent tools without changing interactive project settings or authentication.
- Review follow-up pushes from the event's previous PR head to its validated
  current head, including every commit in that push. Earlier failed reviews do
  not force replay; completion certifies only that range. Missing previous-head
  objects fall back to full review (since PLZG-359, only when still missing
  after a bounded fetch); open/ready/label/manual reviews remain full.
- Bound full reviews to high effort, 20 turns, 8 minutes and approximately $3
  SDK-estimated cost; deltas use low effort, 8 turns, 4 minutes and approximately
  $1. These cost estimates can overshoot and are not billing caps. No automatic
  retry follows a limit.
- Always finalize with the exact scope, action/SDK outcome and available usage
  statistics, plus one workflow status comment when the PR head remains current.
  Missing credentials, limits and workflow-validation skips never claim a clean
  review. Preserve only sanitized message/tool metadata and numeric statistics
  for seven days; raw prompts, tool bodies and errors are excluded from artifacts.

### Added — M10 settings and bounded local recording

- Both bridge engines now use validated startup configuration from built-ins,
  JSON and `PLAZA_` overrides. Added unique run manifests, per-agent JSONL
  transcripts and correlated standard diagnostics with encoded-byte bounds,
  rotation, age/quota pruning and an exclusive Linux writer lock.
- Recording failures suspend archives while chat continues; later writes retry
  and report recovery. Transcript capture can be disabled independently of
  events and live context. Credentials are redacted; bodies stay in transcripts.
- Added offline loopback integration coverage for independent connections/agents,
  unchanged replies/history, disk truncation, rotation/pruning, lock contention,
  ENOSPC/EACCES recovery and disabled transcripts. Documented settings, Linux
  support, conservative orphan-manifest recovery and separate Godot native logs.
  Archives do not provide durable application state or SDK restart recovery.

### Added — model slots and future advisor resolution

- Added owner-requested `OPUS_MODEL=claude-opus-5-5`,
  `FABLE_MODEL=claude-fable-5-1`, and `ADVISOR_MODEL=FABLE_MODEL` defaults
  (2026-10-18); the provider IDs were verified in the API model catalog.
  All four model tiers support explicit configuration. Future advisor
  resolution requires a strictly higher capability tier and a distinct
  provider ID. Conversation/domain defaults remain Haiku/Sonnet; this adds
  no advisory execution or automatic routing.

### Changed — user-confirmed bridge model defaults

- On 2026-10-18, the owner confirmed the official provider IDs
  `claude-haiku-5-5` and `claude-sonnet-5-5`. Updated the central built-in
  and committed JSON defaults, configuration tests, and active M10 design
  references under the existing D-035 policy. Both runtime engines now consume
  the central snapshot.

### Changed — ratify bridge execution scope and M10 policies

- Recorded the owner's written-design/plan approval and execution-scope ruling
  (2026-10-18). Preserved the original `D-006` as `SUPERSEDED`; `D-033` scopes
  synchronous calls with timeout to NPC conversations, and `D-034` separately
  authorizes asynchronous domains with buffered results and existing caps.
  Conflict §4.13 is resolved in the register; issue #341's update remains separate.
- Ratified centralized non-secret settings (`D-035`) and bounded local JSONL
  archives/diagnostics (`D-036`) at the platform tier. Promoted the bridge-first
  design to ACTIVE with intended enforcement. That approval completed M9;
  the M10 implementation and deterministic acceptance are recorded above.
  M11 runtime acceptance remains outstanding. Preserved M5/M6 deferral and
  prototype history. Document set 0.2.15 is separate from application releases.

### Added — M10 implementation handoff for review

- Added a task-by-task plan for central bridge configuration, bounded run/agent
  archives, diagnostic events and runtime integration. The handoff separates
  spec-driven acceptance from subagent-driven execution. The owner approved the
  plan and its policies on 2026-10-18; runtime implementation began at that
  handoff stage. M11 UI work was reserved for its own plan. That planning-only
  entry introduced no runtime behavior changes.

### Changed — incremental independent Claude review with scoped fixes

- Updated the review action and checkout pins, disabled persisted checkout
  credentials, and adopted the configured Opus 4.7 review default. Reviews apply
  scoped fixes and explicitly commit/push them, while protected specification
  decisions remain owner work. Missing model credentials still skip cleanly.
- Follow-up pushes use low-effort review of changes since a genuine completed
  review checkpoint. Skipped/failed reviews, force-pushed history and merge ranges
  fall back to a full review (historical: superseded by the bounded-review entry
  above and by PLZG-355/PLZG-359). Dispatch validates its PR and records the actual
  reviewed head. Scope regression tests now run in CI.

### Added — bridge-first platform design for review

- Initially added a governed DRAFT specification and proposed M9–M15 roadmap
  distinguishing the working Godot/NPC prototype from the platform goal. Near-term scope includes
  centralized settings, bounded run/agent transcripts and debug events, and NPC
  chat resizing, keyboard controls, scrollback and late-response handling. Local
  durable state, worktree isolation and authenticated hosted operation remain
  later milestones. Protocol and entry-point wording now distinguish current
  behavior from those plans; this change implements no runtime features.
- Recorded the existing `D-006` synchronous-bridge/asynchronous-domain mismatch in
  the open-conflict register, linked to issue #341, without amending the locked
  decision or changing runtime behavior at that stage. The owner's later ruling
  and superseding scoped decisions are recorded in the ratification entry above.

### Changed — the merge guard checks review threads itself (`PLZG-278`)

- `.claude/hooks/pretooluse-pr-review-nudge.sh` no longer asks a person on every
  `gh pr merge`. It resolves the PR, reads its review threads through GraphQL, and
  **denies** the merge when any is unresolved, naming each one. With none
  unresolved, and the PR targeting `dev`, the merge goes through. It asks when it
  cannot be sure: a PR it cannot resolve, a failed query, a command with quoting
  it does not parse, or a base branch other than `dev`. A command chaining
  several merges has every one checked.
- It checks threads only. Conversation comments, review bodies and check status
  are still the agent's to read before merging (`D-031`); the hook says so each
  time it lets a merge through.

### Changed — the agent merges on resolved threads and moves the board with the work (`PLZG-274`)

- **`D-031` supersedes `D-030`.** Review rounds are no longer counted. The agent
  working a PR into `dev` merges it once required checks are green, the head
  commit's reviews have landed, and every review thread is resolved — fixed,
  rebutted, or deliberately not fixed now with a reason and a ticket for anything
  owed. Security findings, a failing required check and a ticket's own acceptance
  cannot be deferred. Scope and product calls stay the owner's; `dev` → `main`
  releases are outside the decision.
- **`D-032` is new.** The agent starts the Jira sprint when its first task starts,
  moves tickets to `Done` on merge with evidence, and closes the sprint when the
  close gate is green. Sprint start and close are pre-authorised.
- Both are owner instructions of 2026-10-09 and live in
  `docs/designs/platform-decisions.md`; `.claude/pr-workflow.md` and
  `docs/delivery-coordinates.md` follow them. The doc set is `0.2.14`.
- `specs/sprint-6-charter.md` is `HISTORICAL` and unchanged apart from the version
  line: its "Adam only" merge and sprint rows record how Sprint 6 ran, and do not
  bind the next charter.
- The `dev` ruleset now has `required_review_thread_resolution: true`, set on the
  owner's instruction, so GitHub blocks a merge with an unresolved thread.
- Not changed here: the merge-guard hook still asked for confirmation on every
  `gh pr merge`. `PLZG-278`, above, changes that.

### Changed — Sprint 6 is closed and its charter retired (`PLZG-272`)

- Jira sprint `120` was started and closed on 2026-10-09 (`completeDate`
  2026-10-09T12:18Z) by the agent on the owner's instruction, with all eight of its
  issues Done. The epic `PLZG-256` is Done.
- `specs/sprint-6-charter.md` is `HISTORICAL`, with a banner in the form the Sprint 5
  charter carries; the registry matches. The body is unchanged and stays governed.
- `docs/delivery-coordinates.md` records Sprint 6 as closed.
- `data/plzg-flow-snapshot.json` is re-read from Jira and still declares
  `"sprint": null`. A snapshot between sprints stays fresh for 14 days (`PLZG-239`):
  it needs a re-read, or a new sprint, by 2026-10-23.
- The retrospective is in Confluence under the retrospective parent page.
  `docs/delivery-coordinates.md` § Confluence now records that parent and both
  retrospectives' page ids (`D-026`); they were in no governed document before.

### Changed — the owner accepted the Sprint 6 live transcript (`PLZG-263`)

- `specs/evidence/sprint-6-live-transcript.json` carries `owner_read: true`. Adam read
  the transcript and set the flag himself (charter §5); the agent
  committed his edit and changed nothing else in the file. It was the one check
  `sprint_6_gate.py t7` still failed.
- `specs/sprint-6-loop-plan.json` marks T7 done with its evidence: `sprint_6_gate.py t7`
  exited 0 on `dev` after PR #315 merged. Every Sprint 6 task is now done in the plan.
  When this landed the Jira sprint was not yet closed and the charter was still
  `ACTIVE`; the `PLZG-272` entry above records the close.

### Changed — a closed sprint's gate is frozen, not kept green (`PLZG-268`)

- Owner ruling, 2026-10-07: `scripts/sprint_5_gate.py` records the day Sprint 5 closed.
  `t2`, `t3` and `t4` fail on `dev` now (and so `t6`, which re-runs them) because the
  board gained tickets and the Sprint 6 charter became the 20th governed document, and that
  is expected. Its evidence is not re-stamped. Said in the gate's docstring, the
  Sprint 5 charter, `.claude/pr-workflow.md` and the comment heading
  `specs/evidence/sprint-5-doc-crosscheck.json`.
- `scripts/sprint_5_crosscheck_rehash.py` is removed. Its one job was to re-stamp that
  evidence, which the ruling rules out, and nothing called it.
  
### Fixed — the sprint close erased the sign-off it then asked for (`PLZG-265`)

- `sprint_6_gate.py t7` re-ran the live runner, which rewrites the transcript with
  `owner_read: false`, and then required `owner_read: true`. It could never pass.
  By the owner's ruling (2026-10-07) it now reads Gate B off the committed transcript:
  both clients must recall the nonce in the file the owner read. `live` and `t6`
  still produce a fresh run.
- The transcript must also match its committed copy, so an uncommitted run or a
  hand-edited flag is not what closes the sprint.
- `specs/sprint-6-charter.md` (T7 row, risk R1) and the loop plan say the same.

### Added — the bridge holds a conversation (`PLZG-262`)

- The bridge keeps one message history per agent for as long as a WebSocket connection
  stays open, and sends the earlier turns to the model ahead of each new one. Clients
  send nothing extra, so the Godot client and the plain client get it the same way
  (`D-005`). `bridge/PROTOCOL.md` § *Conversation history* is the contract: per
  connection, per agent, successful exchanges only, newest 40 messages, not persisted.
- Gate B passes: `python3 scripts/sprint_6_gate.py live` exits 0, with both clients
  returning in turn 2 a name only turn 1 carried. Every try is in
  `specs/evidence/sprint-6-live-transcript.json`.
- The runner's question changed with it. Asked to remember a "code word", the agent
  answered about one time in three with a paragraph on having no memory and never named
  it, though the bridge was sending the first turn along. It now mentions a project name
  and asks what the project is called.

### Fixed — a JSON message that is not an object (`PLZG-262`)

- `bridge/server.py` answered `[]` or `"text"` by raising inside the connection handler,
  which closed the socket. It now replies `invalid_request`.
- A request whose `agent_id` is not a string (a list, an object) raised the same way,
  at the history lookup. It now reaches the engine, which replies `invalid_request`,
  and gets no history.
- A connection keeps a history only for an agent that has answered. Before, every
  `agent_id` asked for left an empty list behind, so one client could grow the
  table without bound by asking for agents that do not exist.

### Added — the smoke test walks the office (`PLZG-260`)

- `tests/smoke_test.gd` moves the player's own body from the lobby at every doorway.
  A locked corridor has to stop it; after `GameState.unlock` the body has to end up
  inside each room's `Area2D`. Rooms, doorways and the start are read from the scene's
  groups, so the walk holds no room list. The one exception is the three Day 1 rooms
  the storyboard has open from the start, asserted open before the walk.
- It prints `SMOKE corridors_blocked:` and `SMOKE rooms_reachable:`, which
  `python3 scripts/sprint_6_gate.py t4` compares with the plan. This is Sprint 6's
  Gate A, and it runs in CI's `Export Godot 4 Prototype` job.
- A room `GameState` holds locked with no corridor that stops the player now fails the
  test, as does a wall across a doorway.
- Run alone, as CI runs it, the test now fails when a storyboard room is missing
  (`SB-04`–`SB-12`: three open, two that start locked) or the walk would start
  anywhere but the lobby. Before, deleting a locked room with its doorway stayed green.

### Changed — M2 is done (`PLZG-260`)

- `specs/roadmap.md` marks Milestone 2 done and says what proves it. Two locked corridors
  satisfy "2–3 locked corridors"; corridors to floors that do not exist yet arrive with
  those floors. The owner confirmed that reading on 2026-10-07 (issue #306).

### Fixed — two smoke-test checks that could not fail (`PLZG-260`)

- The unlock check asked whether `engineering` was unlocked, an id no room has. It is
  replaced by the walk. The office child-count floor was a hand-written 16 under a
  comment describing an older layout; it is now counted from `office.gd`'s tables.

### Added — the live runner: real replies from Godot and from a plain client (`PLZG-261`)

- `scripts/sprint_6_live.py` starts the bridge and asks one agent two questions from
  each of two clients: `tests/live_conversation.tscn`, headless, through the dialogue
  panel and `ws_client.gd`; and a stdlib WebSocket client with no Godot in it.
- First real run: both clients got real model replies, read off `BodyLabel` with the
  typewriter advancing in-engine. Neither recalled the nonce from turn 1 — the
  conversation path keeps no history. `sprint_6_gate.py t5` passed; `live` failed
  on that run, and `PLZG-262` (its own entry in this section) is what turned it green.
- `specs/evidence/sprint-6-live-transcript.json` holds that run.
- `tests/test_sprint_6_live.py` covers what a real run cannot be made to produce:
  fragmented frames, a ping during a slow reply, a crashed Godot, a bridge that never
  starts, a hung client. It runs in CI beside the gate's own tests. The runner takes
  its credential whole from `./.env` when the file has one, and its tries share one
  time budget that fits inside the gate's timeout.

### Added — doorway triggers and locked corridors (`PLZG-259`)

- `scenes/world/office.gd` builds one doorway trigger per corridor from a `DOORWAYS`
  table, each an `Area2D` in the group `doorways` carrying the `room_id` it leads into.
  This replaces the single server-room door, which was in no group.
- A room `GameState` reports as locked gets a barrier across its corridor, a
  `StaticBody2D` in the group `locked_corridors`. It is removed when
  `GameEvents.floor_unlocked` fires for that room.

### Changed — which rooms start open (`PLZG-259`)

- `GameState.INITIALLY_UNLOCKED` gains `player-office`: the player finds their office on
  Day 1 (`SB-07`). The engineering floor (`SB-08`, Day 2) and the war room (`SB-12`,
  Day 3) start locked. Nothing unlocks them in play yet; that progression is M6.

### Added — three more walkable rooms (`PLZG-258`)

- `scenes/world/office.gd` grey-boxes the player's office (west), the war room (north)
  and the engineering floor (south), each through a corridor cut in the lobby wall.
- Every room is now an `Area2D` in the group `rooms` carrying a `room_id`, so
  `python3 scripts/sprint_6_gate.py t2` passes: all five rooms are present in the
  running scene. Doorway triggers and locked corridors follow in `PLZG-259`.

### Added — Sprint 6 charter: walkable office and live conversation proof (`PLZG-257`)

- `specs/sprint-6-charter.md` and `specs/sprint-6-loop-plan.json`. Sprint 6 is Jira
  sprint `120` on board `169`, under epic `PLZG-256` with task tickets
  `PLZG-257`–`PLZG-263`; `docs/delivery-coordinates.md` records the ids. The governed
  set goes from 19 to 20 by design.
- `scripts/sprint_6_gate.py`, one subcommand per task, with `tests/test_sprint_6_gate.py`
  run in CI. `t2`, `t3`, `t4`, `t5` and `live` failed on purpose when this landed: no
  room declared itself, the smoke test walked nowhere, and the live runner was
  `PLZG-261`'s deliverable. The entries above record `t2`, `t3`, `t4` and `t5` going green;
  `live` still fails until `PLZG-262` gives the conversation a history.
- `tests/room_probe.tscn` prints the rooms, doorways and locked corridors the running
  office declares.

### Changed — roadmap milestones follow the prototype (`PLZG-257`)

- Owner ruling 2026-10-06: where the milestone list and the working game disagree,
  the list changes. M2 loses its navigation mesh; M8 now says that no command proved
  the live path before Sprint 6 and names the one that will.
- `PLZG-13` (the M2 sub-task) is closed as superseded by `PLZG-256`; its Sprint 5
  triage row is re-bucketed to match.

### Changed — Sprint 5 charter retired; board is between sprints (`PLZG-255`)

- Jira sprint `51` was closed on 2026-10-06 (`completeDate` 20:50Z) once the
  sprint-close change was on `dev`, with all seven of its tickets Done: `PLZG-229`,
  which carried the charter, and the six task tickets `PLZG-230`–`PLZG-235`.
- `specs/sprint-5-charter.md` is `HISTORICAL`, with a banner saying its present
  tense describes the sprint as it ran. It stays governed.
- `data/plzg-flow-snapshot.json` declares `"sprint": null`, read at
  2026-10-06T13:50 PDT: 225 total, 161 done, 1 in progress. Between sprints it
  stays fresh for 14 days (`PLZG-239`), so it needs a re-read or a new sprint by
  2026-10-20.
- `docs/delivery-coordinates.md` § *Board and sprints* records Sprint 5 as closed.
- `PLZG-253` re-bucketed `keep` → `done` in the triage evidence: its fix reached
  `dev` in the sprint-close change.

### Changed — Sprint 5 close: both gates green (`PLZG-235`)

- `python3 scripts/sprint_5_gate.py t6` passes: it re-reads T1–T4 from Jira and the
  tree, requires the triage to be complete, and requires a fresh flow snapshot.
- **Gate A, board triaged.** Of the 106 items that were not Done when triage began,
  47 are closed with evidence (43 done, 4 won't do) and 59 are kept as deliberate
  backlog. Nine tickets filed during the sprint (`PLZG-247`–`PLZG-255`) each have a row;
  three of those are already closed.
- **Gate B, doc consolidation.** 19 governed documents, down from 28, each
  cross-checked at its current content.
- **Carried out of the sprint, not resolved:** open conflicts §4.11 (does a rule
  outlive its charter) and §4.12 (orchestration command counts), the storyboard
  references (`PLZG-251`), and two late review findings (`PLZG-252`, `PLZG-254`).
- `data/plzg-flow-snapshot.json` refreshed at 2026-10-06T11:13 PDT: 223 total,
  159 done, 2 in progress.
- `specs/sprint-5-charter.md` now says the Claude reviewer skips Dependabot PRs and
  bot-triggered events on pull-request events (`PLZG-253`).
- **Not in this change, on purpose:** the charter stays `ACTIVE` and the snapshot
  still declares Sprint 5 active, because the Jira sprint is closed only after this
  is on `dev`. Retiring the charter and re-declaring the snapshot as between
  sprints move together afterwards (`PLZG-255`).

### Fixed — state claims in the 19 governed documents, checked against what owns them (`PLZG-233`)

Sprint 5 T4. Every governed document was read in full and each claim about the
repository, CI, GitHub settings or the board was checked against that system — not
against another document. Sixteen were corrected. The larger ones:

- **`specs/roadmap.md`** — inbox logging is struck from M8: it was never built and
  is deferred until the game is ready for an inbox (owner ruling 2026-10-06,
  `PLZG-247`). M7 described a bridge that spawns a CLI; the shipped one calls the
  Claude API. M3, M4, M7 and M8 are marked done; the lobby and server room are
  marked built.
- **`specs/branching-strategy.md`** — said no tags or releases exist (24 tags and
  one release, all cut on `dev`; `main` untouched since 2026-04-28), that nothing
  blocks a direct push (the `dev` ruleset does), and that `Validate Specs` is the
  gate with teeth (only `Spec Enforcement Matrix` is required).
- **`docs/agent-directory.md`** — ten role slugs carried suffixes that exist
  nowhere (`financial-analyst-fs`, `automation-architect-aa`, …), three directories
  in the tree do not exist, and the install section documented flags the script
  does not have.
- **`specs/sprint-5-charter.md`** — "114 non-Done on 2026-10-05" was true at the
  start of that day and 111 by evening; the charter now says which (`PLZG-248`).
  It named one review layer; there are two.
- **`README.md`** — Layer 1 said 133 roles as JSON (132 entries), and listed story
  data and a player profile under `EXISTS`; neither is built.
- `specs/sprint-4-charter.md` gains the `HISTORICAL` banner its frontmatter
  already implied.

Recorded, not resolved:

- **Open conflict §4.12** (issue #113). `D-024` and `docs/agent-directory.md` give
  different counts of orchestration commands, and a recount matched neither. Both
  now say the figure is disputed. `D-024` is `LOCKED`; the fix is the owner's.
- **The storyboard is untouched.** Five character ids and two counts in its beats
  do not match `data/agents.json`; changing a beat needs sign-off (`PLZG-251`).
- The doc set's `1.0.0` trigger — M8 demonstrable in-engine — has fired and the
  cut has not been made. Now stated in `spec-drivers-v0.2.5.md` §5.

Evidence is `specs/evidence/sprint-5-doc-crosscheck.json`, one row per document
with what was fixed, left, or could not be checked.
(`scripts/sprint_5_crosscheck_rehash.py`, which listed and re-stamped stale rows, was
removed under `PLZG-268` when the evidence was frozen.) A row may list `open_conflicts`;
the T4 gate fails it unless the register still holds that section `OPEN`, fails
a row that omits an `OPEN` section its document cites, and prints every conflict
still carried, so a pass cannot read as "nothing in dispute". Triage evidence gains rows for `PLZG-249`–`PLZG-251`, filed today.

### Changed — nine tier-4 documents leave governance; Sprint 2 and 3 charters retired (`PLZG-232`)

- The governed set is **19 documents, down from 28** (Sprint 5 gate B, owner
  decision 2026-10-05). The nine tier-4 documents — `docs/quick-reference.md`,
  `docs/README.md`, `specs/README.md`, `specs/aligned-spec-v0.2.5.md`,
  `Docs/files/README.md`, `docs/reference/meta_spec_governance_tree.md`, both
  files under `docs/reference/agile/` and `docs/cc-statusline-protocol.md` — moved
  from `documents` to `exempt` in `specs/meta/doc-registry.json`. They stay in the
  tree, authoritative over nothing, as tier 4 always was.
- Their frontmatter is trimmed, not deleted. The validator-only keys
  (`doc_set_version`, `derives_from`, `enforcement`, `gates`, `weakest_claim`) are
  gone and `governed: false` is added. `status:` stays because
  `validate_delivery_coordinates.py` reads it to exempt `HISTORICAL` and
  `SUPERSEDED` files from its deprecated-key check.
- `SPRINT-2-CHARTER` and `SPRINT-3-CHARTER` are `HISTORICAL`. They stay governed:
  `SPRINT-3-CHARTER` and `SPRINT-4-CHARTER` derive from them, and the validator
  rejects a `derives_from` that points outside the registry.
- **Open conflict §4.11, not resolved here.** `D-028` says delivery policy expires
  with its artifact, but two retired charters are still the origin of rules in
  force — Sprint 2 §1's reference rules, which `validate_delivery_coordinates.py`
  enforces, and Sprint 3 §1.3's forecast blackout, which Sprint 5 carries
  forward. Recorded in `specs/meta/spec-drivers-v0.2.5.md` for an owner call.
- `doc_set_version` stays `0.2.13`: `META-SPEC` §8 asks for a bump when a locked
  decision changes, and none did.
- Triage evidence follows the board: `PLZG-242` is re-bucketed `keep` → `done`
  now that its fix is on `dev` (#264), and `PLZG-248`, filed from the review of
  #264, gets a `keep` row. 108 rows: 61 keep, 43 done, 4 won't-do.

### Added — Sprint 5 charter and loop plan (`PLZG-234`)

- Sprint 5 charter (`specs/sprint-5-charter.md`) and machine-readable loop plan
  (`specs/sprint-5-loop-plan.json`) for board reconciliation and governed-document
  consolidation.
- Governing target captured as 28→≤19 documents: the nine tier-4 documents. An
  earlier draft said ≤14, which the registry could not reach.
- `scripts/sprint_5_gate.py` carries the acceptance check for each task, replacing
  shell one-liners embedded in the loop plan. It pages through Jira searches,
  proves the credential before trusting an empty result, measures triage coverage
  against a pre-triage baseline, and checks cross-check rows against each
  document's current git blob.
- `docs/delivery-coordinates.md` gains a *Board and sprints* table (board `169`,
  sprint ids `10`–`51`).
- Six `Doc set version` footers and `META-SPEC` §7's prose moved to `0.2.13` to
  match the frontmatter bump.

### Fixed — bridge env docstring and SDK reference doc (`PLZG-200`)

- `bridge/domain_session.py`: `_resolve_sdk_env()`'s docstring said
  `ClaudeAgentOptions.env` replaces the child environment. The pinned SDK merges
  it over the inherited one; the docstring now says so. No behaviour change.
- `docs/reference/using_agents_sdk_with_claude_code.md`: removed a nonexistent
  `skills_dir` option (the SDK field is `skills`) and a 124-line duplicated,
  garbled copy of the earlier sections.
- `bridge/tests/test_server.py`: the shared fixture now mocks the synchronous
  `get_domain_state`, so the resume test no longer leaks an un-awaited coroutine.
  A second resume test covers the branch that fixture had been hiding: a known
  domain is refocused, an unknown one is not.

### Changed — Sprint 5 started; backlog triaged (`PLZG-231`)

- Sprint 5 (Jira sprint `51`) started 2026-10-06 with a one-week window. The
  charter, `docs/delivery-coordinates.md` and `data/plzg-flow-snapshot.json` now
  say so; the snapshot no longer declares the between-sprints state.
- `specs/evidence/sprint-5-triage.json` — the T2 record. 111 tickets were not
  Done when triage began; five were Sprint 5's own task tickets, which T2
  exempts. The other 106 were each reviewed against the files on `dev`:
  60 keep, 42 done, 4 Won't Do. The owner approved applying the buckets and the
  board was moved to match; open GitHub issue twins were closed with the same
  evidence. Non-Done fell from 111 to 64. `PLZG-247` was filed during review to
  carry the one M8 step that was never built (inbox logging), so closing the M8
  ticket does not drop it.
- `specs/sprint-5-loop-plan.json` records T0, T1, T5 and T2 as done, each with
  the gate output observed by the harness controller.

### Added — regression tests for the Sprint 5 gate (`PLZG-245`)

- `tests/test_sprint_5_gate.py` — 48 network-free cases against a fake Jira and
  a temp directory: pagination, T1–T5 passing and failing, T6 propagating every
  failure, credential resolution, and the 0/1/2 exit codes. Stdlib `unittest`.
- CI runs them inside `Spec Enforcement Matrix`, the check the `dev` ruleset
  requires, so they gate merges without a ruleset change. Run locally with
  `python3 -m unittest tests/test_sprint_5_gate.py`.

### Fixed — Sprint 5 triage gate exempted the whole sprint (`PLZG-237`)

- `scripts/sprint_5_gate.py t2` exempted every issue Jira reported in the sprint
  from triage, so a backlog item added to Sprint 5 after the baseline skipped
  review, and T6 inherited the hole. The exemption is now the loop plan's own
  task tickets that Jira confirms are in the sprint. Review raised it on #241
  nine minutes before the merge; #241 merged without the review surfaces being
  re-read after its last push.

### Fixed — delivery-coordinates gate was unpassable between sprints (`PLZG-239`)

- `scripts/validate_delivery_coordinates.py` clause (b) gains a declared
  between-sprints state: a snapshot with `"sprint": null` is fresh while `as_of`
  is at most 14 days old. Previously the check required an un-ended sprint
  window, so it was red on every branch from Sprint 4's end (2026-08-30) until a
  new sprint was started. A missing or malformed `sprint` still fails.
- `data/plzg-flow-snapshot.json` refreshed from the live board (2026-10-05):
  210 total, 99 done, 2 in progress, no active sprint.
- Four matrix cases cover the new state: recent, stale, future-dated, and
  dishonest `wip`.

### Added — DevOps foundation (`PLZG-209`)

- Bridge unit test CI job running 76 tests via `pytest bridge/tests/`.
- Godot binary cache in CI, keyed on `GODOT_VERSION`.
- Issue triage workflow auto-labeling by title pattern on open.
- Three Claude routines: daily issue dedup, weekly doc scan, weekly submodule check.
- release-please configuration for automated GitHub Releases on `main`.
- Model routing documentation for `claude-code-router` (`ccr`) background request cost reduction.
- DevOps setup guide (`docs/devops-setup.md`).

### Added — Claude Code TUI statusline customization (`PLZG-200`)

- Two-line main statusline showing model, project, branch, worktree, PR state,
  context-window bar, cost, rate limits, and session duration.
- Per-subagent statusline with model badge, context bar, effort level, and status.
- Shared Python parser module (`scripts/tui/cc_session.py`) for CC's stdin JSON,
  reusable by the bridge layer (Layer 3).
- Reference doc (`docs/cc-statusline-protocol.md`) documenting CC's statusline
  JSON protocol with bridge-relevance annotations.
- PreToolUse hook for PR review nudge and merge guard.

### Fixed — Escape now reliably releases LineEdit focus (`PLZG-180`)

- Pressing Escape while the dialogue panel's `LineEdit` had keyboard focus did not
  reliably release it, leaving the player stuck (movement is suppressed while any
  `Control` has focus). The original `_unhandled_input` handler never fired when the
  `LineEdit` had selected text, because `LineEdit` consumes `ui_cancel` in
  `_gui_input()` before unhandled propagation.
- Switched to `_input()`, which fires before GUI dispatch, guarded on
  `_panel.visible` and `_question_input.has_focus()`. Renamed the `_input` field to
  `_question_input` — the old name shadowed `Node._input()`.

### Added — M7 + M8 agent bridge layer (`PLZG-171`–`PLZG-176`)

- `bridge/bridge.py` — Python WebSocket server on `localhost:8765`, calls Claude
  SDK with agent `.md` as system prompt. Synchronous with timeout (`D-005`, `D-006`).
- `bridge/agents.py` — agent store loader, reads 130 committed `.md` definitions
  from `bridge/agents/` at runtime (`D-029`).
- `bridge/sync.py` — seed/upgrade tool, copies from `claude-code-tresor/subagents/`.
- `bridge/PROTOCOL.md` — implementation reference for the WebSocket JSON protocol.
- `scenes/bridge/ws_client.gd` — Godot WebSocket client, registered as `BridgeClient`
  autoload. Emits bridge signals via `GameEvents`.
- Three bridge signals in `GameEvents.gd`: `agent_query_sent`,
  `agent_response_received`, `agent_query_failed`.
- Dialogue panel now has a `LineEdit` for player questions. Typing a question and
  pressing Enter sends it to the bridge; the response renders with the D-007
  typewriter effect.
- Player movement suppressed while any GUI `Control` has focus.
- Smoke test extended: verifies `BridgeClient` autoload, M8 node paths, and
  simulated bridge response rendering.

### Added — Sprint 4 charter, D-029 bridge agent store (`PLZG-170`)

- Sprint 4 charter (`specs/sprint-4-charter.md`) and machine-readable loop plan
  (`specs/sprint-4-loop-plan.json`), scoping M7 + M8: the agent bridge layer.
- `D-029` registered in `platform-decisions.md`: the bridge maintains its own copy
  of agent definitions at runtime, decoupled from the `claude-code-tresor` submodule.
- Jira sprint 48 created on PLZG board 169; tasks T1–T7 filed as PLZG-170–177.
- Doc set version 0.2.11 → 0.2.12.

### Changed — PR-driven status automation and the Linear `OFFICE` rename (`PLZG-164`)

- Merging a PR no longer transitions referenced issues to `Done` — the old rule
  produced false completions by acting on every `PLZG` key `GitHub for Jira` linked,
  including keys cited only as context. `Done` is a human transition again.
- **Branch creation now drives `In Progress`.** A push whose branch name carries a
  `PLZG-###` key moves that issue to `In Progress`, giving work a real `started`
  timestamp without anyone remembering to set one.
- The PR-creation rule also fires but **over-matches**: it moves any issue whose key
  appears in a `pullrequest` link, including prose mentions. Diagnosed and recorded;
  the branch rule achieves the intent in practice (every branch here carries the key).
- **Linear is `OFFICE`.** Renamed by the owner on 2026-08-09, issue numbers preserved
  (`PLZG-90` → `OFFICE-90`). This closes the cross-tracker key collision that made a
  bare `PLZG-nn` ambiguous between Jira and Linear for keys in the `1`–`90` range.

### Fixed — Sprint 2's close gate now runs from a fresh checkout (`PLZG-129`)

- `closed.gate` in `specs/sprint-2-loop-plan.json` read `delivery_loop_gate.py
  --mode close` — a bare script name recorded as reproducible evidence for a gate
  that **is not vendored in this repo**. Run as written it gives `command not
  found`, so the field archived a verdict nobody could re-derive. A recurrence of
  `PLZG-117`, which was the same defect in charter prose.
- Now written resolved, and **verified by executing the string extracted verbatim
  from the JSON** — `CLOSE-OK`, exit 0, 10 of 10 tasks `done`. The 2026-07-30
  verdict stands; what changed is that it can be re-derived rather than trusted.
- **The resolver fails loudly instead of guessing.** It enumerates every matching
  install, sorts, exits 1 on zero matches, and exits 1 when two or more are not
  byte-identical. Deliberately **not** `find -print -quit`, which this file's own
  `$comment` still recommends: that form is non-deterministic run to run, 5/10 each
  way over ten runs, and remains open as `PLZG-118` defect 2.
- **`gate_sha256` is asserted by the command, not merely recorded beside it.** The
  gate exits 1 if the resolved binary's hash differs from the one that produced the
  archived verdict. An earlier revision stored the hash while checking only that
  the installs agreed with *each other* — a value nothing verified, which a
  reviewer caught. Both branches were exercised: the real hash passes, a tampered
  expectation fails.

### Changed — `Spec Enforcement Matrix` is a required check, not just a job (`PLZG-155`)

- Ruleset `18798438` on `dev` gained a `required_status_checks` rule naming **`Spec
  Enforcement Matrix`**, so it now blocks every merge rather than merely reporting.
  Verified live: `gh api …/rulesets/18798438` lists it as the required context. The
  job itself, and the 34-case matrix behind it, are described in the amendment entry
  below — this records the separate change of making it mandatory, which is a
  repo-wide change to merge requirements and outlives any one sprint.
- Adding a gate and *requiring* a gate are different events with different blast
  radii, which is why they are two bullets. A job that is present but not required
  is advisory, and this repo already has one of those (`claude-review.yml`).

### Fixed — a definition-of-done gate that was green on a false claim (`PLZG-158`)

- `validate_delivery_coordinates.py` clause (b) **exited 0 reporting `wip=1` while
  the live board was 0**, reading `data/plzg-flow-snapshot.json` frozen at 14:20 on
  2026-07-30 and parsing `as_of` only to print it. With no staleness check it would
  still have passed in 2027 reporting a July 2026 board. It now fails when the
  snapshot predates the active sprint window, forcing a re-query rather than a green
  light.
- **Clause (b) no longer requires `wip > 0`** — owner ruling, 2026-08-02. A gate that
  requires someone to be mid-task is a gate that rewards a fake transition. `wip` may
  be any integer including 0; what must hold is that `work_item_age` **agrees** with
  the count it claims. **The mismatch is the failure, not the honest zero.**
- The gate written to prove *"every doc claim about state matches the system that owns
  it"* was itself a doc claim that no longer matched. The snapshot's own `$comment`
  said it correctly — *"THIS IS A SNAPSHOT, NOT A LIVE READING"* — and the gate
  asserted it anyway. The file was honest; the gate was not.

### Changed — `post_to_confluence.py` takes its target from the environment (`PLZG-141`)

- The parent page id was **hard-coded**; it now comes from
  `ATLASSIAN_CONFLUENCE_PARENT_PAGE_ID`, and the Confluence space is resolved from
  that page rather than named separately. **There is no fallback** — an unreachable
  parent exits 1. The removed fallback used to write into a sibling product's space,
  which is how reports ended up there.
- **`./.env` is no longer required, and the real environment wins over it.** The
  loader reads `os.environ` first and uses `.env` only to fill gaps, matching
  `generate_report.py`; a missing `.env` is not fatal. It also accepts either token
  variable name, because `.env` carries `ATLASSIAN_API_TOKEN_BASE64` while the script
  wanted a different name — a `KeyError` against a correctly populated file.
- Missing variables are now **named** on exit 1 instead of raising `KeyError`. Anyone
  running it without the new variable gets a different, correct error than before,
  which is why this is a behaviour change and not a refactor.

### Added — every governed document declares whether its claims are proven (`PLZG-138`)

The Sprint 3 amendment, end to end. `D-027` and `D-028` are registered against
`META-SPEC` and `LOCKED`; the charter's own entry landed separately under
`PLZG-131` and is not restated here.

- **`D-027`, the `enforcement` axis.** Every governed document declares
  `enforcement` — `enforced` · `asserted` · `intended` · `n/a` — alongside `tier`
  and `authority`. Per document, valued at its **weakest state claim**. `tier` says
  which document wins and `authority` says what it may decide; **neither says
  whether what a document asserts about the world is still true**, which is the gap
  this set's defects keep falling into. Scoped to state claims only — applying
  weakest-claim to decisions would stamp `intended` on `STORYBOARD-W1` and the
  decision register, the two documents that define canon.
- **A snapshot gate is not enforcement.** `gates:` entries are typed `live` (the
  gate re-derives from the system that owns the fact) or `snapshot` (it re-reads
  committed data); `enforced` requires at least one `live` gate and snapshot-only
  caps at `asserted`. This falls out of the definitions rather than being a rule
  bolted on: `asserted` already means *"a human verified it at a stated date,
  nothing re-checks"*, which is exactly what committed data is. Without it the axis
  would have stamped `enforced` — the highest tier of trust — on the frozen-snapshot
  defect that prompted the whole amendment.
- **`D-028`, the `delivery` authority.** Added to the `authority` vocabulary,
  licensed at tier 3 to originate **time-boxed operational policy that expires with
  its artifact** — WIP limits, retry budgets, review gates, forecast blackouts. Both
  sprint charters now declare `authority: delivery`, which makes Sprint 2
  **retroactively entitled** to the budgets it set.
- **Open conflict §4.10 is closed by amendment, not by correction** — the reviewer
  was right and the charter was not always fine. The ladder modelled what the
  product is (tiers 1–2) and what order it is built in (tier 3), with no authority
  for *how work is governed while it is built*, so charters were setting budgets
  nothing else set while declaring `derived` — licensed to originate nothing.
  `spec-drivers-v0.2.5.md` §4 read **ten resolved, none open** when this landed;
  §4.11 has opened since (`PLZG-232`, above).
- **`spec-frontmatter.schema.json`** gains the `enforcement` enum, `weakest_claim`,
  and `authority` += `delivery` with `x-may-originate: true`. `gates` are
  **`job:type` strings** — `[Validate Specs:live]` — deliberately **not**
  `{job, type}` objects: `parse_frontmatter()` accepts only `key: scalar` and
  `key: [a, b]`, so the object form would **silently misparse** to
  `['{job: X', 'type: live}']` rather than failing.
- **`validate_specs.py` gains five checks**, reading permitted values *from the
  schema* rather than restating them — the discipline that kept the §4.8 authority
  gate from drifting from its contract. Absence of `enforcement` fails, with no
  default. `enforced`/`asserted` must declare gates; `enforced` needs a `live` one;
  `n/a` carries a registry reason so claiming it is visible rather than silent; and
  `asserted`/`intended` carry a `weakest_claim` **quoted verbatim from the
  document**, which is what makes a value falsifiable in ten seconds.
- **The job-existence half applies to every enforcement value**, widened in review:
  *requiring* gates is about what a value claims, so it applies only to values
  claiming CI backing — but requiring a named job to **exist** is about the claim
  being checkable, and a gate naming a nonexistent job is equally false on an
  `intended` document. Scoping both halves together left a hole nothing reported.
- **`tests/spec_enforcement_matrix.sh` and a `Spec Enforcement Matrix` CI job — 34
  cases: 31 assert the validator *fails* where it should, and 3 assert it *passes*
  where it should.** Checks 1–5 can all pass vacuously, which is how
  `tests/smoke_test.tscn` passed until v0.2.8 — so the failure cases are the point.
  The three success cases are what stop the gate becoming vacuous in the other
  direction: an unmodified three-document set, a fresh snapshot, and an **honest
  zero-WIP snapshot**. Without that baseline, a validator that rejected everything
  would score 31 out of 31. It builds its own fixtures and needs no network, after
  the `check_sync_matrix.sh` precedent.
- **All 24 governed documents migrated.** Measured outcome: **22 `asserted`, 2
  `n/a`, and `enforced` empty** — as predicted, and the emptiness *is* the finding
  rather than a defect. *No governed document in this set is fully machine-backed*
  was true before this sprint and invisible; it is now greppable.
- **Two `doc_set_version` bumps in one sprint, 0.2.10 and 0.2.11** — correct, not a
  mistake. `META-SPEC` §8 item 4 requires the bump in the same commit as the locked
  decision that caused it, and this sprint carried **two independent
  decision-change sets**: `D-027` and `D-028` registered under `T1`, then `D-026`'s
  retired clause corrected under `T7`. Three locked decisions, two unrelated
  events — coupling them into one version would force them to ship together for no
  reason.
- `CLAUDE.md`'s plugin cache path corrected to carry the marketplace level —
  `cache/<marketplace>/<plugin>/<version>/` — absorbed into the migration because
  the `weakest_claim` audit read that section anyway (`PLZG-118`).

**What this deliberately cannot catch.** The validator proves a `weakest_claim`
quote is **real**, never that it is the **weakest** — a document may quote a
trivially true sentence and self-report `asserted`. This is the third appearance of
the same shape of limit: `authority` cannot check subject matter (§4.8),
`constitution` cannot check whether a decision is product-shaped (§4.9), and now
`enforcement` cannot check whether a claim is the weakest. Each was found by a human
asking what the new gate could not see. **A green build here is not evidence the
migration was done well.**

### Added — the machine-readable Sprint 3 loop plan (`PLZG-145`)

- `specs/sprint-3-loop-plan.json`, the shape `delivery_loop_gate.py` consumes.
  Sprint 3 had a charter and no plan — the charter is prose and the gate cannot read
  prose — so the pm-loop harness had nothing to run. Nine tasks, `T0`–`T8`, each with
  `acceptance.cmd` rather than `acceptance.criterion`.
- **Seven defects that made the plan unrunnable were caught in review, across three
  rounds, while `PLAN-OK` stayed green for all of them.** `T1` claimed
  `decides: [D-027, D-028]` while registration was deferred, which
  `validate_specs.py` `check_decisions()` rejects — so `T1` could not pass its own
  acceptance command. `T3` added "a missing `enforcement` value fails" while all 24
  documents were unmigrated, so it could never exit 0. `T3` and `T4` deadlocked on
  each other. `T5` accepted against a snapshot its own check must reject. `T0`
  blocked nothing structurally. `T4` and `T5` shared an acceptance command, so `T5`
  could pass having changed nothing. `T7`/`T8` split a version bump from the decision
  that caused it, which `META-SPEC` §8 item 4 forbids.
- Execution order is now `T0 → T1 → T2 → T6 → T3 → T4 → T5 → T7 → T8` — **migration
  before enforcement**, because you do not switch on a required field before
  populating it. `depends_on` is authoritative; `blocks` is exactly its inverse.
- `specs/sprint-3-charter.md` amended to match: a per-task ticket column, §5.1
  recording the constraints that reshaped the scope table, and the removal of a
  precedence rule it had invented — *"where the two disagree the loop plan wins"* is
  not authority, and a tier-3 document may not create a tie-break `META-SPEC` §4
  reserves for the conflict register.
- `G1`–`G6` check that tasks have owners, reviewers and machine-checkable acceptance.
  They cannot check that an acceptance command **can succeed**, that the graph is
  acyclic, or that a precondition is satisfiable when the task runs. That gap is the
  argument `D-027` makes, arriving from the delivery side rather than the docs side.

### Added — Sprint 3 charter, and what Sprint 2 actually delivered (`PLZG-131`)

- `specs/sprint-3-charter.md`, a new tier-3 governed document, plus its
  `doc-registry.json` entry. **Plans work; decides nothing yet.**
- Records Sprint 2's real outcome, measured against Jira rather than read off its
  charter: opened and closed **2026-07-30, 09:43–18:08** — one day, not the planned
  fortnight — nine committed items `Done` plus five unplanned, and ten loop tasks at
  **one attempt each**, so the 3-attempt and 12-iteration budgets never bound.
- **Three of the Sprint 2 charter's own claims did not survive a live check.**
  `validate_delivery_coordinates.py` exits 0 reporting `wip=1` while the live board
  is `0` — it reads a snapshot frozen at 14:20 and parses `as_of` only to print it
  (`PLZG-130`). The `In Progress` fix held for six minutes on one ticket. The
  forecast blackout cannot lift despite 14 completions, because 13 carry no
  `started` timestamp and all landed inside one day.
- Specifies two decisions for `META-SPEC` to originate, **neither registered yet** —
  the entitled tier has to make them first. `D-027`, an `enforcement` axis
  (`enforced`/`asserted`/`intended`/`n/a`, weakest claim wins, state claims only, and
  a snapshot gate is not enforcement). `D-028`, a `delivery` authority, which closes
  open conflict §4.10.
- `doc_set_version` is deliberately **not** bumped, and the amendment's own
  CHANGELOG entry lands with it under `T8`. This entry covers the charter as a
  shipped artifact, per `CONTRIBUTING.md` — the gap issue #58 raised against the
  Sprint 2 charter PR, not repeated here. Whether plan-only docs are exempt in
  general is still #58's question to settle.
- Board: `PLZG-121` and `PLZG-103` verified already fixed and closed; `PLZG-130`
  filed; `PLZG Sprint 3` created (board `169`, sprint `45`).

### Fixed — the loop plan said Sprint 2 never started (`PLZG-128`)

- `specs/sprint-2-loop-plan.json` recorded **all ten tasks as `todo`, `iteration: 1`,
  zero evidence** — after the sprint closed with `CLOSE-OK`. The close-gate runs during
  the sprint went against a scratch copy in `/tmp`, so nothing in the repository recorded
  that the loop had run at all.
- A stale state claim in the machine-readable plan of the sprint whose goal was *"make
  every doc claim about state match the system that owns it."* The plan file is the
  loop's system of record and it disagreed with the loop's own verdict.
- Statuses were produced by **re-running every acceptance command against `dev`**, not
  transcribed from the session that ran them — the distinction the sprint exists to
  enforce. Each task now carries evidence naming its command and exit code, and the file
  records the `CLOSE-OK` verdict and why `owner == reviewer` stays non-circular.

### Fixed — `check_sync.sh` was silent on a fresh clone (`PLZG-124`)

- **The base ref was resolved before the fetch.** So `does origin/dev exist?` was asked
  of a checkout that had not yet talked to the remote. On a fresh clone the answer is no,
  and the script concluded there was nothing to compare against — **exiting 0 in warn
  mode**, which is silence in exactly the situation the tool exists for. Measured on a
  `--single-branch` clone that was **143 commits behind `dev`**: it reported *"no upstream
  branch to compare against"* and passed.
- **Fetching earlier is necessary but not sufficient.** `git clone --single-branch` — and
  `actions/checkout@v4` by default — writes a refspec covering exactly one branch, so no
  amount of bare `git fetch origin` will ever produce `origin/dev`. The fix also fetches
  the branch **by name** when the ref is missing, which works regardless of refspec.
- **"Unknown" is now distinguished from "in sync."** When a base genuinely cannot be
  resolved, the script says the sync state is unknown and that this is *not* the same as
  being in sync, rather than reporting a clean bill of health.
- Human-facing output reports the branch it compared against rather than the internal
  `FETCH_HEAD` it may have used to get there.
- **`tests/check_sync_matrix.sh`, wired into CI as `Check Sync Matrix`** — 20 assertions
  covering the restricted-refspec clone, base-ref priority, integration branches,
  `PLZG_BASE_REF`, degraded environments and argument handling. It builds its own bare
  origin and clones, so it needs no network and does not depend on the CI checkout's
  refspec, which is one of the things it tests.
- Third defect found in this script by review rather than by its own tests — the first
  two were fallback *priority* and a stale CHANGELOG claim, this one *ordering*, all
  three within the same dozen lines. That is why the matrix is a committed test rather
  than a paragraph: an earlier draft of this entry claimed a matrix "now run against it"
  when it had only ever been run by hand once, which is the same unbacked
  state-claim this repository keeps producing. Verified the test can fail — against the
  pre-fix script it reports 3 failures and exits 1.

### Added — Sprint 2's definition of done is a gate, not a sentence (`PLZG-125`)

- **`scripts/validate_delivery_coordinates.py`**, stdlib-only and wired into CI as
  `Validate Delivery Coordinates`, a sibling of `Validate Specs`. It asserts both clauses
  of `specs/sprint-2-charter.md` §1: no live script or `ACTIVE` governed doc routes to
  the deprecated board, **and** the committed PLZG snapshot reports `wip > 0` with a
  non-empty `work_item_age`.
- **Clause (b) is the one that matters.** Without it a rename-only sundown passes green
  while flow stays unmeasurable — the board reports zero WIP and an empty age list, and
  nobody notices because clause (a) is satisfied by a rename.
- **Clause (a) checks entitlement, not text.** A blanket search flags precisely the
  documents doing the right thing, so four files are entitled to name the board and say
  why — `CHANGELOG.md` as history, `docs/delivery-coordinates.md` as the `D-026`
  authority, the sprint charter, and the checker itself. `SUPERSEDED`/`HISTORICAL` docs
  are exempt by frontmatter status, and the git ref `feature/TO-1-…` is stripped before
  matching because a branch name cannot be renamed without orphaning its history.
- **It found a real one on its first run:** `specs/README.md` instructed contributors to
  cross-link Jira issues using a deprecated-board key. Fixed to `PLZG` and pointed at
  `D-026`.
- **`data/plzg-flow-snapshot.json`** is the committed snapshot, shaped like the
  `jira_snapshot_bridge.py --to flow` output. It says outright that it is a snapshot and
  not a live reading, and that Jira must be re-queried before any number in it is cited.
- Every failure mode was exercised rather than assumed: `wip = 0`, empty `work_item_age`,
  a missing snapshot, and a new `ACTIVE` doc naming the board all fail; a `SUPERSEDED`
  doc naming it passes.

### Changed — `CLAUDE.md` is back inside its instruction budget (`PLZG-107`)

- **374 lines → exactly 200**, against `META-SPEC` §6's ~200-line budget. The debt was
  roughly double what the ticket filed (it described 260–292), because the file had
  drifted again since that count was taken.
- **Split, not deleted.** Three blocks of reference material moved to `.claude/`, which
  `validate_specs.py` does not scan, so none of it needs frontmatter or a registry entry:
  `gbrain.md` (90 lines), `godot-conventions.md` (45), `pr-workflow.md` (31). Each leaves
  a pointer carrying the rules most often skipped rather than a summary that could be
  mistaken for sufficient.
- **§ *Sync the environment before anything else* is kept verbatim** — the acceptance
  command checks for it by name, precisely so the budget can never be paid down by
  deleting the rule that earned its own drift.
- **Fixed a stale claim found while compressing.** The Python-scripts section said
  `generate_report.py` "still queries the deprecated board". It does not, and has not
  since the env-var change — it reads `ATLASSIAN_JIRA_PROJECT_KEY` and builds the JQL
  from it. A false state claim inside the file whose sprint is about false state claims.
- **The budget bullet now records payment, not debt**, and says outright that nothing in
  CI enforces the limit and that the answer to future pressure is to cut or point —
  never to raise the number.

### Added — the sync rule is enforced, not just written down (`PLZG-114`)

- **`scripts/check_sync.sh` plus a `SessionStart` hook** in `.claude/settings.json`.
  `CLAUDE.md` has opened with "Sync the environment before anything else" since
  2026-07-30; prose does not enforce itself. The hook fetches and reports
  ahead/behind against the branch this checkout integrates into, before any agent
  reads or asserts repository state.
- **It warns and exits 0 by design.** A detached worktree, an offline laptop or a
  sandbox with no remote must not hard-fail a session — a hook that blocks work
  gets removed, and then nothing is enforced at all. `--strict` exits 1 when
  behind, so CI can consume the same logic.
- **Per-worktree, not per-repo.** It resolves `git rev-parse --show-toplevel`, so a
  linked worktree checks itself. The 31-commits-behind incident happened in a
  primary checkout, but worktrees drift identically.
- **It compares against the branch you integrate into, not the branch's own
  upstream.** Resolution is `PLZG_BASE_REF` → the branch's own upstream *only when
  `HEAD` is itself `dev` or `main`* → `origin/dev` → `origin/HEAD`. Consulting
  `@{upstream}` first is the obvious implementation and is wrong: on any pushed
  feature branch it compares the branch with its own remote copy and always
  reports "in sync". That shipped in the first revision and was caught in review
  of PR #70.
- **A release branch needs `PLZG_BASE_REF`.** A branch like `release/1.0` is
  measured against `origin/dev` by default, which is not what a release branch
  integrates into. Set `PLZG_BASE_REF=origin/main` for those; the script does not
  infer it, and does not pretend to.

## [0.1.22] - 2026-07-30

### Added — the governed doc set is in the gbrain semantic index (`PLZG-113`)

- **Only code was indexed.** The machine-local gbrain source walked
  `.py`/`.json`/`.yml`/`.html`, so `specs/meta/`, `docs/designs/`, the
  storyboard, the decision register and `CLAUDE.md` were all absent. Searching
  for a `D-nnn` returned nothing, which reads as *the decision does not exist*
  rather than *this was never indexed* — the repo's recurring defect direction,
  an unverified claim of absence.
- **Now 39 file-backed pages** — 26 markdown + 13 code — synced with
  `--strategy auto`. Verified by running searches rather than reading the
  stage summary: `docs/storyboard-week1` scores 0.89 and
  `docs/designs/platform-decisions` 0.88 on a `D-005` query.
- **`report.md` was poisoning results.** While still tracked it was the top hit
  at **0.92** for any Plaza status question and answered with Vegangenius Chef
  recipe-app rows. Page deleted; the file is untracked and gitignored on `dev`,
  so the git-tracked walker now skips it.
- **Three gbrain traps documented in `CLAUDE.md`**, all confirmed by reading the
  tool's source, not inferred: `last_commit` is a *single* per-source bookmark
  shared by every strategy, so the `--strategy code` run that `/sync-gbrain`
  issues advances it past markdown-only commits and skips those doc edits
  permanently; `sources add` rejects overlapping paths in either direction, so a
  separate `docs/` source cannot be registered while the root is claimed; and an
  out-of-quota embed provider reports every stage `OK` while writing zero
  searchable chunks.
- **Decided against indexing the agent and skill repositories.**
  `data/agents.json` already carries every agent's `name`, `role`, `dept`,
  `description` and `tools` and answers agent-selection queries as the top hit,
  so `claude-code-tresor`'s 342 prompt bodies would add text no consumer here
  reads. Claude Code selects skills from `SKILL.md` frontmatter in the plugin
  cache — a different mechanism from semantic search — so indexing the
  2,717-file marketplace buys retrieval dilution and no better selection.
  Reasoning recorded in `CLAUDE.md` so it is not re-litigated.
- **No CI impact.** gbrain is per-machine; no gate depends on it, and a
  contributor without it loses nothing.

### Added — Sprint 2 is chartered, and the delivery decisions are written down

- **`specs/sprint-2-charter.md`** (`SPRINT-2-CHARTER`, tier 3, `derived`) — the complete
  executable context for `PLZG Sprint 2` (board `169`, sprint `44`,
  2026-07-30 → 2026-08-13, nine items). Definition of done and the command that proves
  it; the flow measurements the sprint starts from; a forecast blackout with the
  condition that lifts it; ownership, budgets, three owned risks from a pre-mortem; and
  a corrections log of what the interrogation that produced it got wrong. Written
  because the decisions were reached in a `/cs:grill-pm` session, and **a decision that
  lives only in a transcript is not a decision** — a fresh session must be able to
  execute from files alone.
- **`specs/sprint-2-loop-plan.json`** — the same decisions in the shape
  `delivery_loop_gate.py` consumes. Every task carries `acceptance.cmd`, never
  `acceptance.criterion`: with a single maintainer `owner == reviewer`, and machine
  verification is what keeps self-review non-circular. Gate reports `PLAN-OK`.
- **Three reference documents registered**, taking the set from 21 to **23 governed
  documents** (`exempt[]` 7 → 5): `GOVERNANCE-TREE`
  (`docs/reference/meta_spec_governance_tree.md`, tier 4 `summary`), and the two agile
  guides `AGILE-EXPLAINED` / `AGILE-LIKE-IM-5` (tier 4 `research`). The guides were
  first added to `exempt[]` and then promoted — "foundational reading" is a claim about
  standing, and `exempt[]` records the opposite. Tier 4 `research` is authoritative over
  nothing; each carries a header saying so, so the standing survives being read out of
  context. Fixes the `validate_specs.py` failure these three files caused.
- **`CLAUDE.md` § "Sync the environment before anything else"** — run
  `git fetch origin && git status` before reading state, planning or editing, in every
  checkout, worktree and sandbox. This pushes the file 283 → 292 lines, a *third*
  drift past the ~200-line budget, taken knowingly; see § Document conventions there.

### Added — open conflict `§4.10`: the ladder has no home for delivery policy

- The register moves from **nine resolved, none open** to **nine resolved, one open**.
  `SPRINT-2-CHARTER` declares `authority: derived` — licensed to originate nothing —
  while fixing a WIP limit, retry budgets and a review gate that nothing else fixes.
  Raised by the independent PR reviewer and **deliberately not resolved**: registering
  them as `D-nnn` is wrong because those bind the *product* and never expire, while a
  WIP limit should expire with its sprint; and there is nowhere to cite the policy from,
  because no tier owns *how delivery is run while the product is built*. Recorded per
  `META-SPEC` §4 rather than papered over. Two candidate resolutions are written down,
  neither adopted — that is a constitution change and a human call.

### Fixed — two more assertions-of-absence that outlived their subject

- **`CHANGELOG` claimed `superpowers` is not enabled.** It is, since 2026-07-29. That
  makes three struck absence-claims in a single bullet, which is the finding: a list of
  what does *not* exist has no mechanism for noticing when one starts to.
- **`.claude/README.md` said five plugins** and "the other four". Six and five.
- **Recorded the marketplace ruling.** `claude-plugins-official` is Anthropic's official
  marketplace — it ships with Claude Desktop, Cowork and Claude Code and needs no
  `extraKnownMarketplaces` entry, unlike the third-party `claude-code-skills`. The
  asymmetry is correct; do not "fix" it. Verified by the owner against a live install
  after a sandboxed reviewer, correctly unable to check it, drew the wrong conclusion.
- **Deleted a stale "✗ currently failing" block** from the governance tree rather than
  correcting it. Every line was wrong by the time it was read. It is replaced by a
  pointer to `python3 scripts/validate_specs.py`, which reads the registry and cannot go
  stale — **a snapshot of transient state does not belong in a document**, because the
  document cannot notice when it stops being true.

### Fixed — the charter cited tooling that existed only in the session that wrote it (PLZG-117, #60)

- **`specs/sprint-2-charter.md` § 9 invoked `$PM/scripts/delivery_loop_gate.py`.** `$PM`
  appeared exactly once in the tracked tree — that line — and was defined nowhere. The
  charter's opening promise is that *a session that has read this file needs nothing from
  the conversation that produced it*; that promise was false about the charter's own
  proving command. `delivery_loop_gate.py` and `jira_snapshot_bridge.py` ship with the
  `pm-skills` plugin, not this repo, and § 9 now says so, resolves the path rather than
  hardcoding a versioned cache dir, and records an empty result as a real blocker rather
  than an invitation to reimplement the gate — `META-SPEC`'s don't-invent-infrastructure
  rule. The same command had **three different spellings** across § 2, § 9 and the loop
  plan's `$comment`; now one.

### Fixed — the Linear↔Jira sync was pointed at the deprecated board

- **`TO` was declared read-only in prose while an integration still had write
  access to it.** The two-way Linear leg was wired to Jira `TO`, not `PLZG`, so
  everything filed in Linear was created on the deprecated board. Ten Plaza
  issues (`TO-127`–`TO-136`) landed there *after* the 2026-07-28 deprecation —
  this project's own review findings, including `TO-135` (GitHub #43) and
  `TO-136` (PR #33). **All ten were triaged and closed on 2026-07-29** between
  10:09:50 and 10:10:57, and carry on as `PLZG-104`–`PLZG-113`. Verified against
  Jira on 2026-07-30, not inferred from this entry; an earlier revision asserted
  they were awaiting triage and went on saying so after they were closed.
- **Owner corrected the topology 2026-07-29:** Linear `PLZG` ↔ Jira `PLZG`
  two-way as the default; the `TO` → Linear leg deliberately retained one-way so
  closures on the existing `TO`-linked Linear issues still propagate rather than
  orphaning about a dozen of them.
- **`DELIVERY-COORDINATES` said "there is no Linear board here."** It was wrong,
  and wrong in this repo's recurring direction — asserting infrastructure is
  absent is still an unverified claim about state, and here it hid the very
  integration causing the drift. Same defect class as the "Node is not absent"
  correction earlier in this release. The sync topology is now recorded as
  coordinates, because that is what it is.
- **Rule earned:** a board is read-only only if nothing has write access to it.
  Renaming or deprecating a project does not close an integration pointed at it.
  Enumerate a board's writers — syncs, automations, webhooks — before calling it
  read-only.


### Added — `DELIVERY-COORDINATES`, and one designated home for Atlassian identifiers (`D-026`)

- **New tier-2 `taxonomy` document `docs/delivery-coordinates.md`**, registered and
  locked as `D-026`. It is now the single origin of every Jira key, board role,
  Confluence space and page id this repo uses. `CLAUDE.md` and every guide cite
  it; the two Python scripts are the only other legitimate copy, because they
  execute the values. **When a script and the table disagree, the script is the
  fact and the table is the bug.**
- **Why it was needed.** The absence of this rule produced shipped drift in both
  directions. `post_to_confluence.py` published Plaza reports into a sibling
  product's space behind a silent fallback. Then `CLAUDE.md` came to hold,
  simultaneously, a rule forbidding copies of the project key into that file and
  a table copying the project key into that file — two agent-authored statements,
  each defensible alone, in direct contradiction. That contradiction is what the
  `dev` merge surfaced as a conflict.
- **Placed at tier 2, not tier 0, deliberately.** A board key is a reference
  mapping, not a rule about documents, so tier 0 may not originate it —
  `META-SPEC` §2. Putting it in `specs/meta/` would have repeated the exact trap
  `D-005` fell into and v0.2.9 fixed. It follows `D-017`/`AGENT-DIRECTORY`
  instead, which is the existing precedent for a designated reference mapping.

### Changed — `CLAUDE.md` trimmed toward its instruction budget (#37)

- The Atlassian block became a pointer to `D-026`, taking the file from 290
  lines after the `dev` merge down to 256.
- The PR lifecycle and commit/push cadence were moved to `CONTRIBUTING.md` and
  then **moved back**, so they ship in `CLAUDE.md` under § "Working a PR —
  instructions for you, not for contributors". The move out was wrong: that
  block is agent-directed ("every PR you author is yours until it merges",
  "sign replies posted on Adam's behalf"), and `CONTRIBUTING.md` is a
  human-contributor document. `CONTRIBUTING.md` keeps only the generic PR
  mechanics it already had. This costs some of the line saving above, which is
  why the file is still over budget.
- **Fixed a live contradiction:** § Branching still said "squash merges" while
  `D-023` locks merge commits and records that squash is disabled in repository
  settings. Corrected, with the `git revert -m 1` consequence stated.
- `report.md` is untracked and git-ignored. It carries raw Jira issue titles from
  a cross-project board, so committing it is a disclosure decision.

### Fixed — `CLAUDE.md` stops asserting things it hasn't checked

- **"Node/npm infrastructure does not exist" was wrong, and wrong in an
  instructive direction.** `node`, `npm` and `npx` are installed on dev machines,
  and a `package.json` task-runner facade over the same Godot/Python gates
  landed in #28. The rule the Commands table exists to enforce is *don't hand
  anyone a command you haven't run* — declaring an ecosystem absent is the same
  error wearing a minus sign, and this file had been making it confidently.
- **The enabled-skill "cap" is named as an agent's rule, not the owner's.** The
  owner's instruction was *import skills without duplications*; the fixed set, the
  "why only N" framing and the named exclusions were an agent's addition written
  up as project law. `CLAUDE.md` now says so, tells agents to weigh that material
  rather than refuse a request with it, and **forbids restating the plugin count
  here** — the number has already gone stale against `.claude/README.md` more
  than once, which is what a value living in two places does. Propagates `491553c` from #28 so the
  correction isn't stuck behind that PR.
- **A new working principle: know whose rule it is.** Before enforcing a
  constraint against a request, check who set it. Owner decisions and `D-nnn`
  bind; an agent's suggestion written into a repo file does not.
- **The authority blind spot is now stated once, covering both directions.** The
  `README.md`/eight and `D-005`/tier-0 violations were the same mistake at
  opposite ends of the ladder, and the `decides:` gate structurally cannot catch
  either — it asks whether an authority may originate *something*, never whether
  a decision falls inside its subject matter. That is also why an agent-authored
  rule in an ungoverned file reads as policy.
- **Layer 2 was still marked `TODO, Phase 1`** in the 4-layer diagram after M1 and
  M4 shipped. Now `PARTIAL`.
- **Jira project key and Confluence page id removed from this file.** Both have
  been retargeted; a guide holding a second copy of a project key is the drift it
  keeps having to correct. Also notes that `report.md` is generated output full of
  raw Jira issue titles, so committing it is a disclosure decision.
- **Back under `META-SPEC` §6's ~200-line budget's neighbourhood: 260 → 226.**
  The previous entry argued against the `enhance-claude-md` skill's 150-line cap
  and never engaged the repo's *own* rule for this exact file — importing an
  outside tool's convention while ignoring the entitled one (#37). Trimmed by
  routing to `docs/README.md` and `specs/README.md` instead of keeping a third
  file inventory. A standing note in § Document conventions records the budget,
  since nothing in CI enforces it.
- **Added: keep a PR to one concern.** Recorded under § Branching after #28 —
  a skill, a task-runner, a policy change and a bug fix on one branch draw four
  parallel argument threads and the mergeable part drowns.

### Fixed — `CLAUDE.md` caught up to the running prototype

- **`black --check .` was documented as advisory. It is not.** The CI step carries
  no `continue-on-error` and no `|| true`, so unformatted Python reddens the build.
  An agent trusting the old line would have pushed and been surprised. `dev` is
  green today, so nothing was actually broken — only the guidance was.
- **The two "when Godot code arrives" sections were still written in the future
  tense** while `autoload/`, `scenes/` and `tests/` had already shipped. The layout
  block now shows what exists, marks `bridge/` as the one `TODO`, and names the
  real scene files.
- **Milestone status corrected.** The file claimed only M3 was done; M1 and M4
  landed in v0.2.8. The critical-path section said so as if all three legs were
  pending, which is the most misleading thing an agent could read here. It now
  points at `specs/task-tracker.md` as the status of record rather than becoming a
  second copy of it.
- **`D-005` added to the `platform-decisions.md` decision list** — it moved there
  in v0.2.9 and the list had not been updated. The reasoning for *why* the move
  happened is now stated where an agent will hit it, including the part no
  validator can check.
- **A `Commands` table replaces the commands scattered through the prose.** Every
  row was executed against this checkout: `validate_specs.py`, the agents
  `--check`, `godot --headless --import` and the smoke test all pass.
- **`Docs/` (capital D) and `.claude/` documented for the first time.** `Docs/` is
  a governed tree the validator scans and is trivially confused with `docs/` on a
  case-sensitive filesystem. `.claude/` deliberately is not governed, and the
  reasoning behind its small enabled-skill set lives in `.claude/README.md`.
- Added `docs/.gdignore` and the Godot `.uid`/`.tscn`-rewrite facts, both of which
  are invisible until you trip over them.

### Changed — `TO` is deprecated; Plaza work consolidates on `PLZG`

- **`TO` is not a Plaza board and never should have been treated as one.** It is the
  service board for the other site's user-facing issues; the "10110 Tasteslikegood Plaza"
  project name survives from a misconfigured `tasteslikegood-dev` site where the recipe
  app and this project were combined. Triaged 2026-07-28: of 52 issues, 34 are
  `[repo-status]` daily reports for Vegangenius Chef, 15 are recipe-app engineering, 1 is
  cookbook-repo housekeeping, and 2 were Plaza strays.
- **The 2 strays moved** — `TO-125` → `PLZG-102`, `TO-126` → `PLZG-103`. Jira cannot move
  an issue between a team-managed and a company-managed project, so they were recloned
  with descriptions carried over verbatim, linked to the originals, and the originals
  closed. Same pattern as the `TO-19`–`TO-35` migration of 2026-04-27.
- **`TO` is now deprecated**, to be sundowned and then archived. It stays reachable only
  to sync during the restructure, which follows an audit of `PLZG`. Treat it as read-only.
- **Renamed to `[DEPRECATED] 10110 Tasteslikegood Plaza — see PLZG`.** The old name was
  the hazard: it is precisely why `TO-125` and `TO-126` were misfiled. Done with
  `PUT /rest/api/3/project/TO` and the `.env` credential, then verified by reading the
  project back — the MCP server exposes no project-update tool, but REST does, so this
  was never UI-only as first recorded. Key and project type unchanged.
- **Safe to rename because this site has no public-facing service board.** The other
  site's service board lives on the `tasteslikegood-dev` site and was already renamed
  there; `TO` on `tasteslikegood.atlassian.net` is purely vestigial.

### Changed — `PLZG` restructured to match the repo (2026-07-28)

- **Sprint 1 closed.** It had been active 77 days past its 2026-05-12 end date with
  nothing resolved in it. The four unfinished items (`PLZG-3`, `-13`, `-30`, `-35`)
  carried back to the backlog.
- **Three milestones closed as delivered, with the repo cited as evidence** — `PLZG-8`
  (M1), `PLZG-19` (M3), `PLZG-24` (M4, the `[CRITICAL PATH]` item). Each closure notes
  what actually shipped differs from the ticket: `CharacterBody2D` not `CharacterBody3D`,
  `Area2D` not `Area3D`, 132 agents not 137. `PLZG-67` and `PLZG-71` closed likewise —
  `agents.json` is generated and CI-gated.
- **Four live duplicate pairs closed** — `PLZG-88/62`, `-89/54`, `-90/67`, `-91/63`. The
  2026-04-28 dedup pass closed one copy of many milestones but left these open twice.
- **The epic and Phase 1 story rewritten for 2.5D.** `PLZG-4` described "a first-person
  3D office game… 9-floor building"; `PLZG-13` prescribed `CSGBox3D`, `Area3D` and
  `NavigationRegion3D`. All now match `D-001`, and record that 3D is deferred under
  `D-004` rather than cancelled.
- **Two boards collapsed to one, and a duplicate sprint deleted.** `PLZG` carried boards
  167 ("PLZG board") and 169 ("PLZG Scrum Board") over the same `project = PLZG` filter,
  plus two sprints both named "PLZG Sprint 1" — the active one and an empty `future` one.
  The empty sprint and board 167 are gone; 169 survives because it owns the real sprint
  history. Renaming it is UI-only (`PUT /rest/agile/1.0/board/169` answers 405).
- **`PLZG Sprint 2` opened** for planning. Net: 41 done / 32 open, of which 30 carry
  `project:plaza`.

### Fixed — both Atlassian scripts were broken three different ways

- **The credential variable name never matched.** `.env` carries
  `ATLASSIAN_API_TOKEN_BASE64`; both scripts required
  `ATLASSIAN_API_TOKEN_BASE64_USEREMAIL`, so a correctly-populated `.env` still failed.
  Both now accept either name, and `post_to_confluence.py` gained the missing-config
  check `generate_report.py` already had instead of raising `KeyError`.
- **`POST /rest/api/3/search` now answers `410 Gone`.** Atlassian retired it. Replaced
  with `/rest/api/3/search/jql`, verified against the live site. The response still
  carries an `issues` array, so the bucketing code is untouched.
- **The board was hard-coded to `"TO"`.** Now read from `ATLASSIAN_JIRA_PROJECT_KEY`
  and *required* rather than defaulted, so a missing key fails loudly instead of
  silently querying the wrong project.
- **`report.md` regenerated.** The committed copy was April's, from the wrong board —
  headed "10110 Tasteslikegood Plaza" over nothing but Vegangenius Chef daily statuses.
  The new one lists real `PLZG` work, and surfaces `PLZG-100` (a security alert for an
  unrelated repo), which is the filtering question the `PLZG` audit still has to settle.

### Added — `package.json` as a task-runner facade, and a PR lifecycle policy

- **`npm test` is now real**, and runs `validate_specs.py` → `godot --headless --import`
  → `godot --headless tests/smoke_test.tscn`, the same order CI uses. Verified end to
  end: exit 0, 132 agents, all checks passed.
- **There is still no JavaScript.** No dependencies, no `node_modules`, no build step,
  nothing to `npm install`. `package.json` is a facade over the gates that already
  existed, so a failure is a Python or Godot failure and gets debugged there.
- **`npm init -y` was not left as it landed.** It named the package after the worktree
  directory, scraped `README.md`'s YAML frontmatter into `description`, pointed `main`
  at an `index.js` that does not exist, and wrote the standard `"test": "echo \"Error:
  no test specified\" && exit 1"` stub — a command that exists and always fails, which
  is worse than no command at all in a repo whose binding rule §5.4 is about invented
  infrastructure. All four were replaced.
- **`agents:check` is deliberately outside `npm test`** — `generate_agents_json.py
  --check` needs the submodule initialised and `pyyaml`, so including it would make a
  fresh checkout fail its own test command.
- **CI does not call these scripts.** `ci.yml` invokes the same tools directly, so the
  facade can never become the only path to a gate.
- **Added a commit/push cadence and PR lifecycle policy to `CLAUDE.md`** — Jira key in
  every PR title, monitor the PR until it merges, answer every comment with either a fix
  or a technical rebuttal, verify claims against the code before replying, sign replies
  made on Adam's behalf. Adapted from the policy used in the owner's other repository:
  there is no `TAS` key here, no `Backend/` directory, and no `.claude/hooks/` backstop
  — so the verify-before-replying rule cites `review-specs` and
  `zero-hallucination-coder` instead. **Correction:** this bullet originally also said
  "there is no Linear board" here. There is one, and it syncs — see the retraction
  earlier in this section. The claim is struck rather than left standing, because an
  assertion that something does not exist is exactly what this release is about getting
  wrong repeatedly.
  **Second correction, same shape:** it also said "`superpowers` is not among the plugins
  this project enables." It is, since 2026-07-29 — `superpowers@claude-plugins-official`
  in `.claude/settings.json`. That makes three assertions-of-absence in one bullet that
  outlived their subject, which is itself the finding: a bullet listing what *does not*
  exist has no mechanism for noticing when one starts to. Prefer citing the file that
  owns the fact — here `.claude/README.md` — over restating its contents.
### Fixed — reports were being published into the sibling product's Confluence space

- **`post_to_confluence.py` posted into space `TLG` ("Tasteslikegood.org"), not this
  project's space.** Its parent page `15925249` is "Sprint 0 Plan - Agile Operating
  System" and the fallback `15695959` is "Scrum Bootstrap And Board Plan" — both TLG
  planning documents. Every generated report has been landing under another product's
  sprint paperwork. Now posts to `11075756`, the home of space **`PLZA`** ("10110
  Tasteslikegood Plaza").
- **The fallback was removed rather than repointed.** A fallback that silently writes
  into a different space is the mechanism that hid this; the script now exits 1 when the
  parent page is unreachable.

### Changed — Jira and Confluence coordinates verified against the live site

- **Two Jira projects serve this repo and they are not interchangeable.** `PLZG` —
  "10110 Plaza Delivery", a company-managed *software* project — is the key that belongs
  in a PR title. `TO` — "10110 Tasteslikegood Plaza", a team-managed *business* project —
  is the team's WIP board, and is what `generate_report.py` queries. Both verified
  against the Atlassian site rather than inferred; `KAN` and `RCP` are real but belong to
  the owner's other repositories.

### Added — `grill-with-specs`, the adapter that points a plugin at this repo

- **`.claude/skills/grill-with-specs`** runs the `grill-with-docs` interview against
  `specs/meta/` instead of the layout the plugin assumes. Upstream is anchored on a
  `CONTEXT.md` glossary and one ADR file per decision under `docs/adr/`, and it
  creates both lazily when they are missing. Neither exists here, so left
  unredirected the plugin would have started a second glossary and a second decision
  store beside `specs/meta/` — the fork the register exists to prevent.
- **The plugin's three validators are replaced, not repointed.** `adr_scanner.py`
  expects one file per decision; the register is a single table. They parse formats
  this repo does not use, so the adapter runs `scripts/validate_specs.py` instead.
- **Adds the questions a register row needs answered** — which tier owns it, which
  `doc_id` is entitled to originate it — and records that the validator's authority
  check is coarse by design: it gates whether an authority *may* originate anything,
  never whether a decision falls inside its subject matter. `D-005` sat in that gap
  through two green releases until issue #18 closed it in v0.2.9 — the skill cites it
  as a resolved worked example, not a live one (`TO-126`).
- Written as a separate in-repo skill rather than an edit to the plugin, which lives
  in `~/.claude/plugins/cache/` and is replaced wholesale on the next version bump.

### Fixed — two stale infrastructure claims in `review-specs`

- The review skill opened with "There is no Godot project and no Node here" and told
  reviewers not to recommend `godot --headless`. The Godot project and that command
  both landed in v0.2.8; only the Node half was still true. Same defect class the
  skill's own §2 exists to catch, and the same one `META-SPEC` §5.4 was corrected for
  in **v0.2.8** (`ec6d9d3`, 2026-07-26) — a hard-coded inventory dates faster than the
  thing it describes. Both now point at `CLAUDE.md` § Repository state rather than
  restating it.
### Changed — doc set v0.2.9: `D-005` gets an entitled origin (#18)

- **`D-005` (the bridge never knows the UI exists) moves to `PLATFORM-DECISIONS`.**
  It named tier-0 `META-SPEC` §5.1 as its origin, while §2 of that same document
  says tier 0 originates "rules about documents. **Never product decisions.**"
  `D-005` is an architecture constraint on the product — so the constitution was
  deciding architecture. Option (a) of issue #18, chosen by the owner.
- **`META-SPEC` §5.1 now cites the decision instead of making it.** The rule is
  stated there verbatim and binds agents exactly as hard as before. Nothing about
  the bridge boundary changed; only which document was entitled to set it.
- **Open conflict §4.9 resolved** — nine resolved, none open. The register keeps
  resolved entries rather than deleting them, because the record of *how* a
  conflict was settled is what stops it reopening.
- **Same shape as §4.8, one tier up, and settled the same way.** Both times the
  existing authority vocabulary already had a right answer, so nothing new had to
  be invented. Both times the decision itself was never in question — only the
  bookkeeping about who was entitled to make it.
- **No validator can catch this class.** The §4.8 gate asks whether an authority
  may originate *something*; it cannot ask whether a particular decision falls
  inside that authority's subject matter, and `META-SPEC` declares no `decides:`
  list anyway. §4.9 was found by a human asking what the new check deliberately
  could not see — worth repeating whenever a gate ships.

### Added — playtest bands on the two feel values

- **The smoke test now guards proximity radius and typewriter rate as ranges, not
  as fixed numbers.** Both were confirmed good in-engine on 2026-07-26 and both are
  expected to be tuned again, so an equality assertion would make every future
  tuning pass a red build — which is how a check gets deleted. The band leaves
  tuning free and catches only the two states that are actually broken.
- **Both bounds are derived from the scene at runtime.** The floor is the NPC's own
  collision half-diagonal (a radius inside it can never be entered — the body stops
  you first); the ceiling is half the measured gap between `SB-05` and `SB-06`
  (past it both proximity circles overlap and the panel shows whichever signal
  landed last). Moving an NPC moves the bound, so this cannot become a stale second
  copy of scene state.
- **The typewriter check enforces `D-007`, not a preferred speed.** A rate that
  finishes inside one frame is a LOCKED decision silently reverting, not a tuning
  choice; anything in `10..600` chars/sec passes.
- Placed in a test rather than a comment because `radius` lives in
  `agent_npc.tscn`, and Godot rewrites `.tscn` files wholesale on save — a warning
  comment there disappears the first time the scene is opened in the editor.

### Added — Round 3: the office is walkable (M1 + M4, doc set v0.2.8)

- **`project.godot` and a running prototype.** `godot .` opens a lobby, a corridor
  and a server room; arrows or WASD move the player; walls collide. 2.5D top-down
  per `D-001`. Godot 4.7.1.
- **The three autoloads exist for real** — `AgentRegistry` (loads the generated 132
  agents, and fails loudly rather than coming up empty, which would look like a
  content problem instead of a broken build), `GameEvents` (signal names taken
  verbatim from the roadmap so M5–M8 wire into the same bus), `GameState`.
- **M4's exit criterion is met and was checked on screen.** Walk up to the Systems
  Architect (`SB-05`) or the Security Auditor (`SB-06`) and the dialogue panel fills
  in from `AgentRegistry` — name, role, Core gold `#FFD700`, description revealed
  with the typewriter effect. Walk away and it dismisses.
- **The typewriter (`D-007`) is exercised a milestone early.** There is no bridge
  yet, so the payload is the agent's own description. That means the reveal
  mechanism is watchable and debugged before M8 depends on it, rather than written
  blind on the day the bridge lands.
- **NPC scenes store an `agent_id` and nothing else.** Every name, colour and
  description is read from `AgentRegistry` at runtime. Typing an agent fact into a
  `.tscn` would fork the truth away from the generated directory, which is what
  `D-016` exists to prevent.
- **Agent bodies are primitives, not art** (`D-011`) — a `Polygon2D` tinted by the
  department colour. No binary assets, so every visual change stays reviewable in a
  diff.

### Changed — the Godot CI job now checks something

- **`Export Godot 4 Prototype` stops echoing a string.** It installs Godot 4.7.1
  from the `godotengine/godot` GitHub release, imports the project, and runs
  `tests/smoke_test.tscn`. Verified to fail: hiding `data/agents.json` produces exit
  1 and four named failures. Previously the job printed "Godot project not
  initialized yet" and went green — indistinguishable from a passing build, the same
  false-green shape as the review workflow in #17.
- The URL in the old stub's comment pointed at `downloads.tuxfamily.org`, which no
  longer serves Godot. It would have failed the moment anyone uncommented it.
- No export templates are downloaded. A web export would pull ~1GB per run to
  produce an artifact nothing consumes yet.
- **`D-025` registered** — scene scripts live beside their `.tscn`; `scripts/` stays
  Python-only, because CI invokes those files by path. Recorded rather than applied
  silently, since it contradicts a layout `CLAUDE.md` states in writing.
- **`CLAUDE.md` corrected.** "There is no Godot project yet" and "don't invent
  `godot --headless`" were both true when written and are now false.
- The dialogue subtitle no longer reads "Core · core". All eight Core agents have an
  empty `subcategory`, so the generator's documented fallback makes `role` equal
  `dept`. Fixed in presentation, not by teaching the generator to invent a
  subcategory upstream does not have.

### Changed — doc set v0.2.7: the eight decisions get an entitled home (#11)

- **`docs/designs/platform-decisions.md` created** (`PLATFORM-DECISIONS`, tier 2,
  `authority: implementation`) and now originates `D-003`, `D-015`, `D-016`,
  `D-018`, `D-021`, `D-022`, `D-023`, `D-024`. Its scope test: *would this decision
  survive replacing the entire frontend?* If it dies with the 2.5D prototype it
  belongs in the promoted design instead.
- **`README.md` loses its `decides:` list.** It declared `authority: derived` —
  licensed by `META-SPEC` §2 to decide "nothing new" — while being named as the
  origin of all eight. The layer contradicted itself, and the set validated green
  for two releases. Option (b) of issue #11, chosen by the owner: existing authority
  vocabulary, no schema enum change, no new tier.
- **`D-023` and `D-024` flip `PROPOSED` → `LOCKED`.** Their substance was never in
  question; only the bookkeeping about who was entitled to make them. "Not yet
  authorised" in the decision register is now empty.
- **The validator gained the check whose absence caused this.**
  `check_decision_authority()` fails the build when a document declares `decides:`
  without an authority listed in `authority.x-may-originate` — published in
  `spec-frontmatter.schema.json`, not restated in the script, so the gate cannot
  drift from the contract. Verified by running it against the unfixed tree first:
  it named `README.md` and all eight ids before anything was moved.
- **A coarse gate, deliberately.** It asks whether an authority may originate
  *something*, not whether a given decision falls inside that authority's subject
  matter. Writing it surfaced one instance of the second kind — `D-005` is an
  architecture decision originated by tier-0 `META-SPEC`, which §2 says may never
  originate product decisions. Recorded as open conflict **§4.9** rather than fixed,
  per the conflict protocol; nothing is blocked either way.

### Added — M3: the agent data layer (`D-024`)

- **`data/agents.json` — 132 agents**, generated from the submodule by
  `scripts/generate_agents_json.py`, with a `Validate Agent Data` CI job that
  regenerates and fails on drift. That job is what makes `D-016` ("generated,
  never hand-edited") a gate rather than a rule.
- **Reads `subagents/` only.** The core-eight "collision" recorded earlier as an
  open M3 hazard was never one: upstream v2.7.0 made `subagents/` PRIMARY and left
  `agents/` as a backward-compat shim — 8 symlinks plus 8 pre-v2.7.0 flat files
  that were never deleted and still carry `category: engineering` / `color: blue`
  for the core eight. Those stale copies matter more than they look: the core eight
  are the most-referenced agents in the orchestration commands — of the 24 command
  files under `commands/` (39 `.md` in total, 15 of them READMEs), `security-auditor`
  is named in 10, `systems-architect` 9, `test-engineer` 8.
- **The real collision only the generator could find.** 133 files carry just **130
  distinct slugs**. `infrastructure-maintainer` is one role filed twice (operations
  copy removed); `customer-support` and `tutorial-engineer` are genuinely different
  jobs sharing a name (renamed `support-ticket-handler` and
  `educational-content-writer`). Upstream's own `DUPLICATE-ANALYSIS.md` is v2.5.0
  and predates the consolidation that caused them.
- **83 of 133 agents declare `tools` as a bare comma string**, which YAML reads as
  `str`, not `list`. Passed through unchanged that would have handed GDScript a
  string where it expects an array for most of the directory — an M4 bug caught at
  M3. All three upstream syntaxes are normalised to `list[str]`.
- Department colours are cross-checked against the `D-017` taxonomy, so a drifting
  upstream colour fails the build instead of silently retinting a department. All
  132 currently agree.
- `role` is derived from the taxonomy, not from prose. An earlier pass truncated the
  description on punctuation and produced labels like "UI design specialist for
  creating beautiful"; topical relevance has to win over mechanical trimming.

### Fixed

- Curation tables are keyed by **source path**, not slug, so an upstream move fails
  the build rather than silently applying an override to the wrong agent. A *new*
  collision is a hard error, never an auto-suffix — deciding "one role or two"
  means reading both descriptions.
- Renamed agents were keeping their upstream display names, so two NPCs would have
  shown the same label above different sprites. Display name is now recomputed from
  the final id; all 132 are unique.
- Corrected the stale "M3 hazard" framing in `docs/agent-directory.md`, `CLAUDE.md`
  and `spec-drivers` §4.2, and the README department table (Operations 6 → 5, total
  133 → 132).

### Changed — merge strategy is now a recorded decision (`D-023`)

- **Merge commits are the deliberate policy, not a settings accident.** The previous
  pass corrected the doc descriptively ("the setting disproves the claim"), which
  left squash reading as the aspiration and merge commits as a fallback. It is the
  other way round: the squash-only rule was inherited from
  `alirezarezvani/claude-code-tresor` and was never chosen for this project, and
  squash merging has caused the owner real problems on other repositories. `D-023`
  records the choice with its rationale so it is not "fixed" back by a linter, a
  bot, or the next person reading a style guide.
- Documented the consequences rather than leaving them to be rediscovered: `dev` is
  not linear and must not be required to be, multi-commit PRs keep their history so
  a structured series is worth writing, and reverting a merged PR needs
  `git revert -m 1 <merge-sha>`.
- Added an "inherited rules are the failure mode" table to
  `specs/branching-strategy.md` §9, recording both rules that survived the rewrite
  and how each was caught — the invented required-check names (read against
  `.github/workflows/`) and the squash claim (a `405` from the merge API).

### Open

- **New conflict (§4.8): `PROJECT-OVERVIEW` originates decisions its authority
  forbids.** `README.md` declares `authority: derived`, which `META-SPEC` §2 says may
  decide nothing — yet it is now the named origin of seven decisions (`D-003`,
  `D-015`, `D-016`, `D-018`, `D-021`, `D-022`, `D-023`). Surfaced while registering
  `D-023`. The validator misses it: it checks that every `D-nnn` in a `decides:` list
  exists in the register, never that the declaring document is entitled to decide.
  Recorded rather than fixed — the seven decisions are all substantively correct and
  evidenced; what is wrong is the bookkeeping about who was entitled to make them.
  Tracked as issue #11 with three options; `META-SPEC` §4 step 2 now says to open an issue
  for conflicts that need discussion, keeping the register as the index and the issue
  as where it gets settled.

### Corrected — `dev` was never unprotected

- **`branching-strategy.md` §5 said "not yet configured". `dev` is protected by an
  active ruleset** (`18798438`, targeting `~DEFAULT_BRANCH`) carrying `pull_request`,
  `deletion`, `non_fast_forward`, `code_scanning` and `copilot_code_review`. §5 now
  describes what is active and keeps only the genuine gaps as instructions —
  required status checks by name on `dev`, `main`'s ruleset, and CODEOWNERS.
- **Root cause worth more than the fix:** the claim *was* checked — against
  `GET /branches/{branch}/protection`, which returns `404 Branch not protected` for
  ruleset-based protection. Rulesets are a separate API surface (`/rulesets`,
  `/rules/branches/{branch}`). A confident negative from an endpoint that cannot see
  the thing being asked about is worse than no check, because it feels like evidence.
  Recorded as the third failure mode in §9, alongside inherited-and-false and
  true-then-stale.
- `non_fast_forward` (active) is **not** `required_linear_history` (must stay off).
  Different rules; only the latter conflicts with `D-023`. The §5 warning stands and
  is not currently violated.

### Corrected

- **`branching-strategy.md` claimed "squash and merge exclusively".** Squash merging
  is disabled in repository settings, and every merge on `dev` is a merge commit
  (`Merge pull request #N from …`) — the claim was inherited from the upstream
  original and survived the rewrite. Found by attempting the merge, which the API
  rejected with `405 Squash merges are not allowed on this repository`. §4 now says
  merge commits; the header, the enforcement table, the release flow, and
  `CONTRIBUTING.md` §Pull requests all corrected to match. §5 no longer tells you to
  enable "Require linear history", which is incompatible with merge commits and
  would have blocked every merge if applied as written.

### Security

- **`.github/workflows/ci.yml` now declares `permissions: contents: read`.** It was
  the only workflow with no permissions at any level, so `GITHUB_TOKEN` inherited
  the repository default — CodeQL's `actions/missing-workflow-permissions`, one
  alert per job. Every job in the file only reads the repo (checkout, set up
  Python, run a validator or linter), so `contents: read` is the correct least
  privilege. The `gemini-*.yml` workflows already declare permissions per job and
  were never affected.

### Doc set v0.2.6 — the four open conflicts closed

Six of seven conflicts in the open-conflict register now read RESOLVED. Two new
locked decisions (`D-014`, `D-020`) moved the doc set version per `META-SPEC` §8.4.

- **Agent counts settled (§4.2).** Submodule initialised and counted:
  **141 agent files = 8 core + 133 subagents, spanning 133 distinct roles.**
  Verified identical at `acfb923`, `bcfe30c` (`10110TLGP/main`), and `b7ec149`
  (the pin after the 2026-07-26 bump).
  Both figures are correct and measure different things — `agents/*.md` holds the
  same eight roles as `subagents/core/` in Claude Code's runtime format rather than
  the catalog format. The previous "137+" was wrong either way. Real per-department
  numbers (engineering 54, leadership 14, marketing 11, ai-automation 9, product 9,
  account-CS 8, core 8, design 7, research 7, operations 6) landed in
  `docs/agent-directory.md` as the taxonomy authority (`D-017`); `README.md`,
  `CLAUDE.md`, `docs/README.md`, and `specs/task-tracker.md` now derive from it.
  Recorded the `agents.json` id collision as an M3 hazard rather than deciding it
  early.
- **`D-020` ratified (§4.3).** Layer 2 is "the current frontend, which happens to be
  2.5D Godot", not "the Godot engine" — `D-005` and the swap test only mean
  something if the frontend is structurally a slot. Ratified into
  `docs/designs/2.5D-RPG-Prototype.md` under a `## Ratified in v0.2.6` heading that
  leaves the dated 2026-04-27 CEO-plan record intact, carrying the frontend-swap
  matrix. `README.md`, `CLAUDE.md`, and `docs/quick-reference.md` updated.
- **`D-014` ratified (§4.4).** Bridge boundary stays conceptual until after M8;
  flipped `PROPOSED` → `LOCKED` with its reversal threshold carried across verbatim.
  The "Not yet authorised" table is now empty.
- **`specs/branching-strategy.md` rewritten (§4.5), 806 lines → 181.** The document
  was inherited from the upstream fork and described a different project. Rather
  than correct it in place, it was rewritten against this repo: the real branch list
  (including the long-lived `feature/TO-1-prototype-initialization` and its
  `scripts/` tree), `dev` as the default branch, the CI jobs that actually run,
  the real submodule-bump procedure, and an honest "no tags cut yet" release
  section. Invented required checks (`quality-gates`, `validate-pr`,
  `production-build`, `validate-release-pr`) replaced with the correct job names —
  GitHub matches required checks by name, so the old list would have matched
  nothing. Branch-protection settings are labelled as a setup to apply, not as
  current state. `DRAFT` → `ACTIVE`.
- `CONTRIBUTING.md` updated to match: `Validate Specs` added to the CI expectations,
  stale counts corrected, and the branching-strategy pointer reworded now that the
  policy doc no longer claims CODEOWNERS gating exists.
- **New conflict, opened and closed (§4.7).** Nothing recorded whether the submodule
  pin tracks `10110TLGP/dev` or `10110TLGP/main`. Both halves are now settled and
  registered: the pin tracks `10110TLGP/dev`, the fork's default branch (`D-021`),
  and `10110TLGP/main` is **reserved as the fork's release branch** (`D-022`) —
  dormant until the fork has a `release.yml` and tagged releases, then cut
  `dev` → `main`, tag, back-sync. Not abandoned, not a pin target; recorded so
  nobody prunes it as stale or bumps to it by mistake. The fork's branch model is
  now documented in `specs/branching-strategy.md` §6 where a bump would surface it.
  **Correction:** an earlier draft called the two branches "diverged, needs
  reconciling." They diverge in *history* only — one commit each side of merge-base
  `4b68050`, each having merged the same upstream state by a different route. The
  trees are byte-identical (`b7aee19`), so the first `dev` → `main` merge won't
  fast-forward but cannot conflict.
- **Seven of eight conflicts resolved.** §4.8 is open, tracked as issue #11.
- **Validator:** links into an uninitialised submodule are now checked when the
  submodule is present and reported as skipped when it is not, instead of failing
  the build. CI checks out without submodules, so this is what makes the restored
  `claude-code-tresor` links safe. Verified in both states.
- Cleared the last `{{rolels}}` / `{{roles}}` / `{{charactor}}` upstream template
  placeholders from `docs/agent-directory.md`, and restored real links to the six
  reference docs (they live at `claude-code-tresor/docs/archive/`).

### Added
- **A meta-spec layer at `specs/meta/`** — one authoritative answer to "which
  document wins", replacing three documents that each described themselves as the
  thing to align to.
  - `META-SPEC.md` — the constitution. A five-tier ladder (0 meta · 1 concept ·
    2 implementation and reference · 3 derived plans · 4 summaries and inputs), an
    `authority` vocabulary, the conflict protocol ("never silently reconcile"), and
    the binding rules for agents.
  - `concept-driver.md` — names `docs/storyboard-week1.md` the sole origin of
    concept decisions, defines the dual-layer scene contract, and indexes all 18
    beats as `SB-01`–`SB-18`.
  - `decision-register.md` — every locked decision as a citable `D-nnn` with a
    named origin document, deduplicated from the three places they previously lived
    in parallel.
  - `spec-drivers-v0.2.5.md` — v0.2.5 deliverables, the
    `D-nnn → SB-nn → M1–M8 → TO-nnn` traceability chain, the round plan, and the
    open-conflict register.
  - `spec-frontmatter.schema.json` and `doc-registry.json` — the machine-readable
    contract and index. Authority is now a lookup, not an argument.
- **`scripts/validate_specs.py` and a `Validate Specs` CI job.** Standard library
  only — no new CI dependencies. Reads its rules from the published schema and
  registry so the gate cannot drift from the contract. Fails the build on missing
  or malformed frontmatter, unregistered documents, authority that disagrees with
  the registry, downward `derives_from`, more or fewer than one concept origin,
  `doc_set_version` skew, broken relative links, unknown `D-nnn` claims, and scene
  ids with no matching scene.
- YAML frontmatter (`doc_id`, `tier`, `authority`, `status`, `doc_set_version`,
  `last_updated`, `derives_from`, `decides`) on all 17 governed documents.
- Stable `SB-nn` ids on every storyboard scene heading, so milestones, tasks, and
  Jira issues can cite a beat instead of paraphrasing it.

### Fixed
- **`specs/aligned-spec-v0.2.5.md` §01.3 contradicted the storyboard.** It invented
  a 14-scene spine — openly labelled a "proposed reconstruction" written when the
  real file could not be retrieved — that omits Day 0 entirely, relocates the
  assistant's introduction, drops the player-configuration and coding-lesson beats,
  and invents an RA/QM department scene out of explicitly deferred scope. Until now
  that document was named the source of truth by `CLAUDE.md`, `specs/README.md`, and
  `Docs/files/README.md`. Reconciled in favour of the storyboard; the side-by-side
  is in `specs/meta/concept-driver.md` §4.
- Removed 64 lines of pasted chat-sidebar text — a project file list, recent
  conversation titles, and a verbatim memory dump — from the top of
  `specs/aligned-spec-v0.2.5.md`, above the document's real H1.
- Eleven broken relative links, caught by the new gate on its first run: nine in
  `docs/agent-directory.md` pointing at upstream-fork paths that live in the
  `claude-code-tresor` submodule or nowhere, and two in
  `specs/branching-strategy.md` (`./CONTRIBUTING.md` is at the repo root;
  `GITHUB_WORKFLOWS.md` does not exist). Cleaned the `{{rolels}}` / `{{charators}}`
  template placeholders in the sections touched.

### Changed
- `LICENSE` replaced with MIT (© 2026 Adam Schoen), resolving the long-standing
  conflict with the Apache-2.0 boilerplate the file previously carried. `README.md`
  and `CLAUDE.md` already said MIT, as does the upstream attribution. Registered as
  `D-018`.
- `specs/aligned-spec-v0.2.5.md` demoted from "current source-of-truth for spec
  details" to a tier-4 research input (`authority: research`,
  `status: SUPERSEDED`), with a banner pointing at the meta layer. Retained for its
  findings, the Document A bridge architecture, and the Document B taxonomy.
- `CLAUDE.md`, `specs/README.md`, `docs/README.md`, and `Docs/files/README.md`
  repointed at `specs/meta/META-SPEC.md` as the entry point. In `CLAUDE.md` the
  stale source-of-truth prose was replaced rather than added to, per the file's own
  instruction-budget rule.
- `specs/branching-strategy.md` marked `status: DRAFT` in the registry — it
  describes workflows this repo does not have. Tracked as an open conflict.

### Changed (previously)
- 2.5D-alignment sweep across the reader-facing docs so the promoted 2.5D
  pivot (`docs/designs/2.5D-RPG-Prototype.md`) and the aligned spec
  (`specs/aligned-spec-v0.2.5.md`) show up where they matter:
  - `README.md` pitch, Concept intro, Layer 2 description, and the
    engine-choice reason now lead with 2.5D top-down. `first-person`
    references dropped from the top-level overview.
  - `docs/quick-reference.md` pitch line rewritten to 2.5D-first with a
    pointer to the promoted design and the aligned spec.
  - `specs/roadmap.md` and `specs/task-tracker.md` gained a top-of-file
    ⚠️ banner marking their 3D-specific node names as deprecated while
    keeping the milestone structure / checklist authoritative.
  - `Docs/files/README.md` (the migration-signpost stub added on `dev`
    after PR #5) gained a "where the files actually live now" table so
    the note's referent ("these files") points at real paths.
  - `CLAUDE.md` "critical architectural reframe" and doc-layout sections
    now name `specs/aligned-spec-v0.2.5.md` as the current source-of-
    truth for spec details and enumerate the specific 3D-legacy caveats
    per file.
  - `specs/README.md` — reordered the table to lead with the aligned spec,
    reworded roadmap/task-tracker entries with the 3D-deprecation caveat.
- Renamed
  `specs/TastesLike Plaza v0_2_5_ Aligned Specification Set for a 2_5D AI Agent Office World.md`
  → `specs/aligned-spec-v0.2.5.md`. Spaces, underscores, and mixed casing
  in the original filename made it hostile to CLI tooling, URLs, and
  cross-references. Content is unchanged.

### Added
- `CONTRIBUTING.md` — day-to-day contributor guide: branching flow,
  Conventional Commits, PR workflow, CI expectations, doc/spec split rules.
  Points at `specs/branching-strategy.md` for the formal policy.
- `QUICKSTART.md` — fast path from `git clone` to running the Atlassian
  scripts and submodule init; pointers to the next-step docs.
- `docs/README.md` — folder index for `docs/`. Defines the *what / why*
  scope and rules of thumb for what belongs under design vs. process.
- `specs/README.md` — folder index for `specs/`. Defines the *how / when*
  scope, highlights the M1 → M4 → M8 critical path, and explains the
  status-checkbox convention.
- `CLAUDE.md` — onboarding guide for future Claude Code sessions. Covers the
  4-layer architecture, the three Godot autoloads (`AgentRegistry`,
  `GameEvents`, `GameState`), the M1 → M4 → M8 critical path, the
  `claude-code-tresor` submodule workflow, CI lint rules, the consolidated
  `docs/` + `specs/` layout, and the prescribed Godot project layout.
  (PR #4)
- This `CHANGELOG.md`. (PR #4)
- `docs/designs/2.5D-RPG-Prototype.md` — promoted CEO plan (status:
  `PROMOTED`, dated 2026-04-27) pivoting the prototype from full 3D
  first-person to a 2.5D top-down RPG (Pokémon / Stardew Valley style).
  Accepted scope: one generic cardboard sprite tinted by department color,
  one generic silhouette portrait, "Wait or Delegate" UX for long-running
  tasks, and typewriter-effect pseudo-streaming over full JSON responses.
  True streaming, unique per-agent sprites, and 3D first-person navigation
  deferred. (PR #3)
- CI workflow (`.github/workflows/ci.yml`) on push/PR to `main` and `dev` —
  Python lint job (`black --check`, strict `flake8` subset for E9/F63/F7/F82,
  advisory full lint) and a Godot 4 export stub. (PR #3)
- Gemini CLI automation suite — `gemini-dispatch`, `gemini-invoke`,
  `gemini-review`, `gemini-plan-execute`, `gemini-triage`, and
  `gemini-scheduled-triage` workflows with matching `.toml` command prompts
  under `.github/commands/` and `.gemini/commands/`. Triggered by
  `@gemini-cli` mentions and a schedule. (PR #3)
- Atlassian glue scripts — `generate_report.py` queried a hardcoded Jira project
  key for issues updated in the last 7 days, bucketed by status, and wrote
  `report.md`; `post_to_confluence.py` converted that to HTML and posted it
  as a child of Confluence page `15925249` (fallback `15695959`). Both read
  `./.env` directly. (PR #3)
  **Correction, 2026-07-30:** the key hardcoded then was the since-deprecated
  `TO` board, and that fallback pointed into a sibling product's Confluence
  space. Neither survives — the script reads `ATLASSIAN_JIRA_PROJECT_KEY` and
  exits 1 when it is unset, and the fallback was removed. The bullet is left
  describing what PR #3 shipped, because a changelog records what was true when
  written; the correction is appended rather than the line rewritten. Current
  coordinates live in `docs/delivery-coordinates.md` (`D-026`).
- `claude-code-tresor` git submodule — canonical agent layer with 137+
  agent `.md` files across nine departments plus 8 production-ready core
  agents. (PR #3)
- `LICENSE` — MIT. (PR #3)
- `.gitignore`. (PR #3)
- Initial planning docs under `Docs/` — `00_PROJECT_OVERVIEW.md`,
  `01_WEEK1_STORYBOARD.md`, `02_PROTOTYPE_ROADMAP.md`,
  `03_PM_TASK_TRACKER.md`, `04_QUICK_REFERENCE.md`,
  `BRANCHING_STRATEGY.md`, `10110_TastesLikePlaza_DIRECTORY.md`, plus
  `plaza_build_steps.html` and `plaza_godot_architecture.svg`. (PR #1)
- `README.md` with attribution to upstream
  [alirezarezvani/claude-code-tresor](https://github.com/alirezarezvani/claude-code-tresor)
  via the [adamtasteslikegood/claude-code-tresor](https://github.com/adamtasteslikegood/claude-code-tresor)
  fork. (PR #1)

### Changed
- **Docs layout consolidated.** The legacy `Docs/` tree was split into a
  design/reference folder (`docs/`) and a development-process folder
  (`specs/`). Numeric prefixes dropped; folder structure conveys order:
  - `Docs/files/01_WEEK1_STORYBOARD.md` → `docs/storyboard-week1.md`
  - `Docs/files/04_QUICK_REFERENCE.md` → `docs/quick-reference.md`
  - `Docs/10110_TastesLikePlaza_DIRECTORY.md` → `docs/agent-directory.md`
  - `Docs/plaza_build_steps.html` → `docs/assets/plaza_build_steps.html`
  - `Docs/plaza_godot_architecture.svg` → `docs/assets/plaza_godot_architecture.svg`
  - `Docs/files/02_PROTOTYPE_ROADMAP.md` → `specs/roadmap.md`
  - `Docs/files/03_PM_TASK_TRACKER.md` → `specs/task-tracker.md`
  - `Docs/BRANCHING_STRATEGY.md` → `specs/branching-strategy.md`
- `CLAUDE.md` — replaced the "Two doc trees" section with a doc layout
  reflecting the consolidated `docs/` + `specs/` split. Updated all
  internal references to the legacy `Docs/` paths.
- `.gitmodules` — fix `claude-code-tresor` URL from the relative
  `../claude-code-tresor.git` to the canonical
  `https://github.com/adamtasteslikegood/claude-code-tresor.git` so fresh
  clones can initialize the submodule with
  `git submodule update --init --recursive`. (PR #4)
- `CLAUDE.md` — refreshed the **Branching** section: `dev` is now the
  integration branch (caught up to `main` via PR #3) and the merged
  `sync-main-to-dev` line was dropped. (PR #4)

### Removed
- `Docs/files/00_PROJECT_OVERVIEW.md` — byte-identical to the top-level
  `README.md`. `README.md` is now the single source for the project
  overview; the department/color table is mirrored in
  `docs/agent-directory.md` only.
- Legacy `Docs/` tree (capital `D`) — all files relocated under `docs/` or
  `specs/` per the consolidation above. Empty directory removed.
- Stray `@googleworkspace/cli` `CHANGELOG.md` (accidental import) — removed
  during PR #3 review feedback. This file replaces it.
- `.omg/state/learn-watch.json` — removed during PR #3 review.
- `sync-main-to-dev` branch — deleted from the remote after PR #3 merged
  it into `dev`. (PR #4 cleanup)

### Notes
- `dev` was fast-forwarded to match `main` via PR #3 (`sync-main-to-dev` →
  `dev`). `dev` is once again the integration branch per
  `specs/branching-strategy.md`.
- **`v0.1.22` is the head of the tagged line**, and the whole line — `v0.0.0`
  through `v0.1.22` — was backfilled on 2026-07-30. See § *Release tags* for the
  commit each one points at. An
  earlier note here said the first tag would wait until the M1 → M4 → M8
  critical path was demonstrable in-engine; M1 and M4 are done and M8 is not, so
  the tag was cut against merged history instead of a milestone gate. `y = 22` is
  the count of PRs merged since the 2.5D pivot (`#3`–`#63`); `#1` predates it.

## Release tags

Every tag below points at a real commit — the merge commit of the PR it marks,
or for the two pre-list entries, the commit that ended that era. **All of them
were backfilled on 2026-07-30** under `PLZG-119`, so a tag does not contain the
changelog section describing it; that section was written afterwards. Nothing
here is inferred: the mapping is `gh pr list --state merged` joined to
`mergeCommit`, and it can be re-derived rather than trusted.

The versioning rule: the 3D era is `0.0.x`, the 2.5D line is `0.1.y`, and `y`
counts PRs merged since the pivot. This is the **application** axis and is
unrelated to `doc_set_version:` in the governed docs, which reached `0.2.9` on
its own.

### Before the list — `v0.0.0` … `v0.1.0`

Everything preceding `v0.1.1` belongs to this range. It is two tags, not
twenty-two, because the pre-pivot history is six commits and one PR.

| Tag | Commit | Date | What it marks |
|---|---|---|---|
| `v0.0.0` | `da65887` | 2026-04-24 | End of the pre-2.5D era: the merge of PR `#1` (*Added Readme.md*), the only PR merged before the pivot. Repo genesis `8204ec4` is its parent, so the whole 3D-era history is this tag's ancestry. |
| `v0.1.0` | `a08d3df` | 2026-04-28 | The 2.5D line opens — `docs/designs/2.5D-RPG-Prototype.md` first lands, alongside `generate_report.py` and `post_to_confluence.py`. A direct commit, not a PR, which is why the boundary is a date rather than a merge. |

### The 2.5D line — `v0.1.1` … `v0.1.22`

One patch version per merged PR, in merge order.

| Tag | Commit | Date | PR | Title |
|---|---|---|---|---|
| `v0.1.1` | `7f2298d4` | 2026-05-14 | `#3` | chore: Sync latest progress (Docs & CI) from main to dev |
| `v0.1.2` | `adf32e6c` | 2026-05-14 | `#4` | docs: add CLAUDE.md guide for future Claude Code sessions |
| `v0.1.3` | `66d1a488` | 2026-07-25 | `#5` | docs: consolidate Docs/ into docs/ + specs/, add contributor guides |
| `v0.1.4` | `c1167f02` | 2026-07-25 | `#6` | Create TastesLike Plaza v0_2_5_ Aligned Specification Set for a 2.5D prototype |
| `v0.1.5` | `49b6f8d2` | 2026-07-25 | `#7` | docs: align reader-facing docs to the promoted 2.5D pivot |
| `v0.1.6` | `65f3f08c` | 2026-07-26 | `#9` | docs(meta): charter a meta-spec source of truth for the doc set |
| `v0.1.7` | `f7af6975` | 2026-07-26 | `#10` | docs(specs): record merge commits as a chosen policy (`D-023`) |
| `v0.1.8` | `1d75f891` | 2026-07-26 | `#16` | ci: add advisory independent Claude review workflow |
| `v0.1.9` | `0f2669a7` | 2026-07-27 | `#17` | feat(data): generate `data/agents.json` from the submodule (M3) |
| `v0.1.10` | `cd60deef` | 2026-07-27 | `#19` | feat(godot): the office is walkable — M1 + M4 |
| `v0.1.11` | `59efe602` | 2026-07-28 | `#25` | chore(claude): enable four curated skill plugins at project scope |
| `v0.1.12` | `e2f02d53` | 2026-07-28 | `#27` | chore(ci): remove the gemini-cli workflow suite |
| `v0.1.13` | `4c696fe5` | 2026-07-28 | `#22` | ci(review): review every push, not just the first |
| `v0.1.14` | `5cf60e7f` | 2026-07-28 | `#20` | test(godot): guard the two feel values as bands, not fixed numbers |
| `v0.1.15` | `67b8079c` | 2026-07-28 | `#24` | docs(meta): move `D-005`'s origin to `PLATFORM-DECISIONS` |
| `v0.1.16` | `464239a4` | 2026-07-29 | `#28` | feat(tooling): grill-with-specs adapter, npm task facade, PR policy (`PLZG-101`) |
| `v0.1.17` | `5ec76da9` | 2026-07-29 | `#33` | docs(claude): designate a delivery-coordinates authority (`PLZG-104`) |
| `v0.1.18` | `5800495e` | 2026-07-30 | `#57` | docs: Sprint 2 charter + register reference docs (`PLZG-115`) |
| `v0.1.19` | `cfc1e146` | 2026-07-30 | `#60` | docs: define where the charter's external tooling lives (`PLZG-117`) |
| `v0.1.20` | `2d749acd` | 2026-07-30 | `#54` | docs(claude): index the governed doc set into gbrain (`PLZG-113`) |
| `v0.1.21` | `bfd1c64f` | 2026-07-30 | `#62` | docs: add `.env.example` and point the docs at it (`PLZG-110`) |
| `v0.1.22` | `6aad464f` | 2026-07-30 | `#63` | docs: state what QUICKSTART's reader actually gets (`PLZG-108`, `PLZG-109`) |

Ordering is by merge time, not PR number — `#25` and `#27` merged before `#22`
and `#20`, and `#57`/`#60` before `#54`. The tag order follows what actually
happened rather than what was numbered first.

**Dates are UTC merge dates**, taken from GitHub's `mergedAt`. `git log` renders
author dates in local time, which puts `v0.1.9` and `v0.1.10` on 2026-07-26
instead of 2026-07-27 — they merged at `00:56Z` and `03:07Z`, just past midnight
UTC. Same commits, different clock; do not "correct" one to the other.

## Pull request history

- **PR #4** — *docs: add CLAUDE.md guide for future Claude Code sessions* —
  open against `dev`. Adds `CLAUDE.md`, this `CHANGELOG.md`, fixes
  `.gitmodules` submodule URL, refreshes branching notes, and removes the
  merged `sync-main-to-dev` branch.
- **PR #3** — *chore: Sync latest progress (Docs & CI) from main to dev* —
  merged 2026-05-14. Brought `dev` up to `main` (2.5D plan, gemini
  workflows, CI, Atlassian scripts, submodule, LICENSE). 22 files,
  +2246 lines.
- **PR #2** — *Added README.md and other changes* — closed without merge
  (superseded by PR #3 sync flow).
- **PR #1** — *Added README.md* — merged 2026-04-24. Initial planning docs
  and README on `dev`.
