---
doc_id: OC-DECISION-REVIEW
title: Decision review and owner questions for the operating-company direction
tier: 4
authority: research
status: DRAFT
doc_set_version: 0.2.19
last_updated: 2026-12
owner: adamtasteslikegood
derives_from: [OPERATING-COMPANY-DIRECTION, DECISION-REGISTER, SPEC-DRIVERS-025, ROADMAP]
enforcement: intended
weakest_claim: Every recommendation is an agent's suggestion, not a ruling
---

# Decision review and owner questions

> **One line:** most locked decisions already point where the owner wants to go;
> fifteen of them, and a handful of unwritten habits, hold the direction back or
> are unclear until the owner rules.

**Status: DRAFT (`PLZG-320`).** This document decides nothing.
Every recommendation is an agent's suggestion, not a ruling.
It reads every registered decision, the binding rules in `META-SPEC` §5, the
open conflicts and the recorded-but-unregistered rulings against goals
`G-01`–`G-10` in
[`OPERATING-COMPANY-DIRECTION`](../docs/designs/2026-12-06-operating-company-direction.md),
and turns what is unclear into questions.

How to answer: reply to the question ids in any form. A one-word answer is
enough where an option is lettered. Each ruling is then written into the
document entitled to hold it; this file is not that document.

---

## 0. Owner answers recorded so far

Given by the owner on 2026-12-06, after this review was first pushed, and
**now written into the entitled documents** as doc set 0.2.19: `Q-00` and
`Q-01` as `D-042`, `Q-02` as `D-040` and `D-041` (with `D-008` and `D-019`
`DEFERRED` and `D-009` `SUPERSEDED`), `Q-04` as `D-044`, `Q-06` as `D-043`.
The register and `PLATFORM-DECISIONS` are the record; this table is the
condensed account of what was said. The questions below are left as first
asked so the answers can be read against them, and the verdict table in §2
predates the rulings.

| Id | Answer | What it changes when propagated |
|---|---|---|
| `Q-00` | **The interface is a hard boundary of the designer's scope.** The designer's awareness of the bridge–UI relationship may not need to go far, and `D-005` may need little or no exception, if the designer agents understand that how the bridge's input and output interact with the UI is fixed for them. The designer cannot change how the bridge and the UI interface with each other, and cannot redesign or edit the bridge so that the user can add features to the office that would not be possible with the present setup of the app. In the distant future, a more involved, board-meeting-style proposal to change the actual working design of the app may become a possible game feature. | The phase 2 design: the interface description (2.2) is the contract the designer works within, not something it may edit. It also answers part of `Q-17`: `bridge/`, the frontend end of the wire in `scenes/bridge/`, and the gates in `tests/` are outside the designer's reach (owner, 2026-12-06; now in `D-042`). The rest of `Q-17` is open. |
| `Q-04` | **The td2do ledger, with GitHub Issues, once it is built.** The ledger holds the key and any recorded state, notes, context and summaries, and is the source of truth for keyed work. GitHub Issues is the second source and the fallback when the ledger cannot be reached. GitHub, Jira and Linear tickets link to the ledger item, and through its key to each other; the platforms' own links to one another become the second level of authority. If tickets were already linked before the ledger keyed them, the ledger looks for them on the other platforms, so nothing is duplicated and the links are reinforced. A central record of state outside the platforms is what lets board drift and cross-platform disagreement be settled without a full investigation at every status check. | `D-031`'s "a `PLZG` ticket", `D-032` and `D-026` once phase 1.2 passes. Until then they hold as written. Adds to the td2do ledger spec: look-up of already-linked tickets before minting, and recorded state on the ledger item. |
| `Q-06` | **No waiting on the owner, except for permission, credential and tool-guard changes.** Option (c). Narrowed the same day: the exception means changes to permission modes, credentials and guard policy, not every edit to a file on the guard's source list. | M13 and M14 stage 2 close on their gates. `Q-16` is not answered by this and stays open. |
| `Q-01` | **Yes, and it is not "the Plaza repository as a project".** See below. | `D-038`, and the shape of phase 2. |
| `Q-02` | **None of (a)–(c): the tutorial comes last.** See below. | The storyboard's place in the sequence; `D-008`, `D-009`, `D-019`; M5 and M6. |

### `Q-01`, as answered

The always-present workspace is a **component of the Plaza**: an office
designer, a build mode inside the app. The Plaza is to be engineered as its own
integrated CI/CD "with a face", for the UI it is part of, in the sense of "the
app *is* the IDE": changes to the app are described, designed and implemented
from inside the app being engineered.

That is distinct from setting the workspace directory to the
`10110TasteslikegoodPlaza` repository. In that case the characters work on it
as on any other project, without awareness that it is the code they are running
on, even when told. The owner tried exactly this during an M11–M12 acceptance
session: the agents explored the repository and explained the architecture
correctly, and still did not take in that they were inside it.

So the office designer is not an ordinary department pointed at a particular
folder. It knows what it is working on. This replaces the reading in the draft
roadmap's first version of phase 2.

### `Q-02`, as answered

The Week 1 tutorial becomes a thing **once the project is fully functional**,
office designer included. The order is:

1. Build the office from inside the app. This is what makes it a real UI for
   the agent layer and a home for artifacts.
2. Fill it with the owner's agent teams, working, with the orchestration shown
   visually.
3. Only then repackage the app as a game, with a storyboard that is a tutorial
   that is the onboarding.

Building from inside is also how the limits of "ask for anything" get found.
The owner's two examples:

- **Form can change radically at no cost to function.** An office in floating
  mountains, or half under water, looks nothing like a square building and makes
  no difference to how the bridge delegates work.
- **A small-sounding request can reach outside the game.** A garbage
  incinerator that lets the user "burn" artifacts, files or remote content, and
  really removes code, files or Git history without bounds, sounds like more
  realism and is not acceptable as asked. The app has to keep its working
  structure and respect file and agent permissions, other people's privacy,
  local and cloud system settings and filesystems, and secrets.

On offensive or explicit design requests: they may break an agent's guardrails
or plain decency, and exposing them to people who did not opt in is a real
harm. Apart from that exposure, such a customisation may have almost no effect
on the projects and systems underneath.

This answer was cut off at "…might have almost no effects on the projects and
systems that run the". The owner then said the point was made. The conclusion
the owner was drawing from that last point is not known and is not guessed.

**Follow-up, same day.** Asked whether `D-008` and `D-009` are deferred or
superseded, the owner said: deferred until the repackaging, the part of the
roadmap that builds the user's game experience (scenes, storyboards, tutorial
and onboarding) along with what the first roadmap called "just polish": main
menu, user profile, videos, settings. For now the game is in development, with
the working bridge and agent layers as the primary purpose and the foundation
the rest of the interface is built around. The owner is the only user and the
UI has not moved since M6–M8, so a development version of the office-design
feature advances the game and tests the layers end to end at once. The UI is
in permanent design mode and the design-office domain is the first additional
domain.

On reflection the owner added that "superseded or radically re-stated" fits
`D-009` better: the tutorial will still be the onboarding, but what is unlocked
is more like an agent, a domain leader or a guide for a domain that opens the
next functional feature, and the map behind locked doors is a fresh canvas for
the player to paint the next piece of the design on. That is `D-040`.

Also said, and **not** turned into a decision: the owner may bring project
design conversations like this one into the UI, since "the app is the IDE"
describes the project better than a game with a storyboard. And the tone to
aim for: "GTA 6 with daily standups and basketball nets over rubbish cans and
not-optional tie-dyed Tuesdays."

**One inference, since confirmed.** `D-019` (the Week 1 scene spine) was marked
`DEFERRED` along with `D-008`, because the owner deferred "scenes,
storyboards". The owner confirmed that on 2026-12-06 (see below). `D-010` (the
assistant is scripted, not an agent) was left `LOCKED` and untouched; say so if
that is wrong.

### Confirmations on review, 2026-12-06

Five points raised in review of PR #441 were put to the owner, who answered
each. The answers are recorded in a comment on that PR.

| Point | Owner's answer | Where it is written |
|---|---|---|
| Is `D-019` deferred? | Deferred. | Register row, unchanged. |
| Does `D-005` "stand unchanged" under `D-042`, and what may the designer reach? | `D-005` is expected to stand, and the phase 2.1 design must pass the swap test. `scenes/bridge/` and `tests/` are outside the designer's reach. The `D-038` row points at `D-042`. | `D-042`, `D-038`. |
| What does "touches the tool guard" mean in `D-043`? | The narrow reading: only changes to permission modes, credentials and guard policy wait for the owner. M13 and M14 stage 2 close on their gates. `Q-16` is open. | `D-043`; `ROADMAP` rows for M13 and M14. |
| Which tier holds `D-041`? | Tier 2, as build order. The storyboard's ruling section cites it. | `D-041`; `STORYBOARD-W1`. |
| Did the owner conclude "what matters for scope is the interface boundary, not how a request looks"? | Not the owner's words. The earlier wording is restored. | `Q-02`, above. |

## 1. The questions, most blocking first

| Order | Id | Question | Blocks |
|---|---|---|---|
| 1 | `Q-00` | How does the cut-off sentence end? | Phase 2 design |
| 2 | `Q-04` | Which tracker is the record of owed work? | PR #439's title; phase 1 |
| 3 | `Q-06` | Does a milestone still wait for owner acceptance? | M13, M14 close-out |
| 4 | `Q-01` | May the Plaza's own repository be a second, always-present project? | Phase 2 |
| 5 | `Q-02` | Is Week 1 still the spine, or one mode of two? | Phase 2, phase 5 |
| 6 | `Q-03` | Where does the new domain sit, and are skills a second data source? | Phase 2, phase 4 |
| 7 | `Q-07` | Is the gate switched on for these three repositories? | Phase 1.5 |
| 8 | `Q-15` | Where do the standing working rules live? | Every hand-off |
| 9 | `Q-05` | May a lane inside the office use a model other than Claude? | Phase 3 |
| 10 | `Q-08` | Where does the conductor live? | Phase 3 |
| 11 | `Q-12` | What may unattended work spend? | Phase 3 |
| 12 | `Q-17` | What must contain a domain that edits the tool it runs in? | Phase 2.5, phase 3 |
| 13 | `Q-16` | Who runs the paid guard probe when an agent edits a guarded file? | Any automated bridge PR |
| 14 | `Q-09` | Does the bridge protocol become a governed, versioned contract? | Phase 2.2 |
| 15 | `Q-14` | Is a meeting a third execution shape? | Phase 4 |
| 16 | `Q-10` | Is Cloudflare the M15 provider? | M15 |
| 17 | `Q-11` | New milestone numbers, or redraw M14 and M15? | Roadmap ratification |
| 18 | `Q-13` | What is a release, if merging is not shipping? | Nothing yet |

### `Q-00` — the unfinished sentence

The owner's message ends: "a detailed ADR … and the way the Input an OUtput
interacts with the UI should be moslty sufficient for the". What should it be
sufficient *for*, and for *whom*? Two readings change the design:

- **(a)** sufficient for the office domain's agents, so they need no access to
  bridge source at all;
- **(b)** sufficient for the other departments, with the office domain getting
  more than that.

No recommendation. This one cannot be inferred.

### `Q-04` — the tracker of record

Three trackers hold Plaza work today: Jira `PLZG` (required in every PR title
by `.claude/pr-workflow.md`, a rule no CI check enforces; moved by the agent
under `D-031`/`D-032`), Linear `OFFICE`
(synchronised two-way with `PLZG` per `DELIVERY-COORDINATES`; the key on PR
#439's title and on the `cyrus-le/office-*` branches), and GitHub Issues
(required for every opted-in repository by the td2do handoff). The td2do
handoff makes the ledger key canonical, GitHub the secondary record and Jira
and Linear optional. `D-026` and `D-031` say `PLZG`.

- **(a)** Ledger key is canonical; GitHub Issue required; `PLZG` and `OFFICE`
  are optional references. `D-031`'s "a `PLZG` ticket" and the PR-title check
  change to "a ledger key" once phase 1.2 passes. Until then nothing changes.
- **(b)** `PLZG` stays the record for the Plaza; the ledger is used only by
  pr-gate and td2do.
- **(c)** Something else.

Recommend **(a)**: it is what the 2026-11-26 handoff already says, and (b)
keeps two systems that each believe they are the queue. Needed either way, and
today: whether a PR opened from a Linear ticket may carry only its `OFFICE`
key. `.claude/pr-workflow.md` says every title needs a `PLZG` key or the Jira
board never sees the PR; PR #439 has none. Nothing in CI checks the title.

### `Q-06` — owner acceptance as a gate

M10, M11, M12 each closed on owner laptop or desktop acceptance. M13's code
merged on 2026-10-27 and is still In Progress waiting for it. `G-09` says
merging does not ship and defects are deferred, not blocking.

- **(a)** A milestone closes on its machine-checkable gates. Owner checks become
  a follow-up ticket that can reopen it, not a precondition.
- **(b)** Owner acceptance stays the closing gate for milestones; only PRs are
  automated.
- **(c)** (a) for everything except changes to permissions, credentials and the
  tool guard.

Recommend **(c)**.

### `Q-01` — a second, always-present project

`D-038` allows one configured project per bridge session. `G-08` needs the
Plaza's own repository present whatever is configured, and present when nothing
is. Teams working on pr-gate, td2do and the Plaza at once need more than one
project in any case.

- **(a)** Exactly one extra: a built-in "home" project (the Plaza's own
  repository), beside at most one configured project.
- **(b)** Any number of configured projects per session.
- **(c)** Keep one project; run a second bridge for the office domain.

Recommend **(a)** now and treat (b) as part of the conductor design. (c) works
today with no decision change and is the fallback if (a) proves expensive.

### `Q-02` — Week 1 and the operating company

The storyboard is a tutorial week. `D-008` says tutorial and onboarding are the
same thing; `D-009` says rooms are earned. The direction describes a company
that is already running.

- **(a)** Two modes. Week 1 stays exactly as written and is how a new user
  starts; an operating mode, with its own storyboard act, is what the office is
  afterwards and what the owner uses now. Earned unlocks apply to the tutorial
  only.
- **(b)** Week 1 is extended: the operating company is what Week 2 onward looks
  like, and unlocks still gate departments.
- **(c)** Week 1 is retired as the spine and kept as history.

Recommend **(a)**. It needs a concept edit only the owner can sign: either a
new act in `STORYBOARD-W1` or a `META-SPEC` change to allow a second concept
document. It also settles M5 and M6: both belong to the tutorial mode and stay
deferred, except that the assistant (`D-010`, scripted, not an agent) is a
natural home for "what is everyone working on".

### `Q-03` — the new domain and the skills

Two parts.

**Taxonomy.** `D-017` fixes nine departments plus Core. The owner's examples
(marketing, engineering, project management, c-level) map onto Marketing,
Engineering, Operations and Leadership.

- **(a)** The office domain is a tenth department with its own room and colour.
- **(b)** It is a standing team drawn from Design and Engineering, with no new
  department.
- **(c)** It belongs to Core.

Recommend **(b)**: the roles already exist in the catalogue, and (a) changes
`AGENT-DIRECTORY`, the colour table in two documents and the generated data for
what is one team.

**Skills.** `D-016`, `D-024` and `D-029` make `claude-code-tresor/subagents/`
the only source of agent data. The ceremonies rely on skills, scripts and
commands from `claude-skills`, and on Anthropic's plugins.

- **(a)** A second generated source, with its own curation table, pinned like
  the first.
- **(b)** Skills stay outside the data layer and are installed in the project
  the department works in, as any Claude Code project would.

Recommend **(b)** until a ceremony actually needs (a).

### `Q-07` — the gate

pr-gate decision M (2026-10-28) turned `enforce` and `enforceMerge` off so the
gate would stop holding other sessions' work. `G-04` describes it running.
Should it be on for the Plaza, pr-gate and td2do once the wave 2 clean live run
passes? Recommend **yes, for these three only**, per repository.

### `Q-15` — a home for the standing rules

`G-09` is delivery policy that does not expire. `D-028` licenses delivery
policy only as time-boxed. This is open conflict §4.11 (since 2026-10-06) and
tickets `PLZG-249` and `PLZG-276`, which also question the standing of `D-031`
and `D-032`.

- **(a)** Amend `D-028`: a delivery policy holds until a later one replaces it.
  Put `G-09` in one standing delivery document.
- **(b)** Register each rule as a `D-nnn` in `PLATFORM-DECISIONS`, beside
  `D-023` and `D-031`.

Recommend **(b)** for the three that are really repository policy (no rewritten
history, worktree isolation, deferral means filed) and close §4.11 with (a) for
the rest.

### `Q-05` — models

`D-037` binds execution in the office to Claude Code through the Agent SDK,
with no fallback. `G-09` asks for lanes by model; pr-gate already reviews with
Codex; this session ran in Pi.

- **(a)** `D-037` holds for characters in the office. Workflows outside the
  bridge (gate, conductor, harness loops) use whatever model their lane names.
- **(b)** A department may be bound to another runtime, as an explicit setting
  with no fallback, in the manner of `D-037`'s API-key opt-in.

Recommend **(a)** now. (b) is a real platform change and should wait for a
lane that needs it.

### `Q-08` — the conductor's home

pr-gate's roadmap names a conductor as the fourth part of decision N. td2do is
the declared home for shared tooling and will hold the queue. The bridge holds
the teams and worktrees. Recommend **td2do**, as a sibling tool that calls the
relay and the bridge, so pr-gate stays about review policy and the bridge
gains no scheduler. This needs the owner because it moves something pr-gate's
roadmap already claimed.

### `Q-12` — budget

`D-034` caps a session's turns and spend. Nothing caps a schedule. Before
phase 3: a daily ceiling per lane, and what happens when it is reached (stop
and file, or stop and ask)? No recommendation on the number.

### `Q-17` — containment for the office domain

`M13_DECISIONS_AND_QUESTIONS.md` Q05 records that the owner wants containment
considered before higher-risk real work. A domain that edits the bridge's own
client, on the machine the bridge runs on, is that. Minimum proposed for phase
2: the domain may edit `scenes/`, `autoload/`, `data/` art and `tests/`, and
not `bridge/`, `cloud-runner/`, `.github/` or `.claude/`; the office the owner
runs is started from the last-known-good revision, not from the domain's
worktree. Is that enough for phase 2, with stronger isolation left to M14?

**Owner, 2026-12-06 (`D-042`):** `scenes/bridge/` and `tests/` are outside the
designer's reach, as `bridge/` is. That narrows the list above. Whether the
rest is enough for phase 2 is still open.

### `Q-16` — the paid guard probe

A change to any guarded source invalidates `bridge/tool_guard_acceptance.json`,
and every real department Start then fails until someone reruns the probe in
both permission modes (`PLZG-309` was this failure on `dev`). It is paid and
has been run by hand. For automated PRs:

- **(a)** The lane runs the probe itself within its budget.
- **(b)** Agents may not merge a PR that touches a guarded source; it waits for
  the owner.
- **(c)** Narrow what counts as guarded.

Recommend **(b)** until `Q-12` is settled, then (a).

**Still open.** `D-043`'s exception is the narrow one (permission modes,
credentials, guard policy), so it does not say who runs the probe after an
edit to a guarded source.

### `Q-09` — the bridge contract

`D-014` kept the bridge contract informal until after M8, with a reversal
threshold of a second frontend arriving. M8 is done; the protocol is at version
2 in `bridge/PROTOCOL.md`; `G-08` asks for a written interface. Promote
`bridge/PROTOCOL.md` to a governed tier-2 document and supersede `D-014`?
Recommend **yes**: the document exists and is already what the tests follow.

### `Q-14` — meetings

A standup needs several characters in one session, taking turns, with a
person able to speak. `D-033` (one synchronous reply) and `D-034` (one
asynchronous department session) do not describe it. Agree that a meeting is a
third shape needing its own decision and design, not a stretch of `D-034`?
Recommend **yes**, designed in phase 4, not before.

### `Q-10` — M15's provider

The roadmap says the provider is unselected. The cloud runner and the relay are
on Cloudflare, and `M13_DECISIONS_AND_QUESTIONS.md` records Hetzner as a second
host. Declare Cloudflare for hosted state, with Hetzner as a host that runs
agents, or keep it open until phase 1 has run? Recommend **keep open until
phase 1.2**, then decide from what the ledger needed.

### `Q-11` — numbering

- **(a)** M13–M15 stay; phases become M16–M20.
- **(b)** M14 and M15 are redrawn: M14 becomes "isolation for lanes", M15
  becomes "shared hosted state: relay, ledger, sessions".

Recommend **(a)** for the record and (b)'s wording inside M15 once `Q-10` is
answered.

### `Q-13` — releases

`dev` is 912 commits ahead of `main`. `D-031` leaves `dev` → `main` to the
owner. If merging is not shipping, is a release the last-known-good revision of
phase 2.3, a tag, or `main`? Not blocking.

---

## 2. Every registered decision, read against the direction

**Verdict:** *supports* — pushes the same way. *neutral* — untouched.
*shapes* — constrains how the direction is built, and should. *ruling* — holds
the direction back or is unclear until the owner answers.

| Id | Decision, in brief | Verdict | Note |
|---|---|---|---|
| `D-001` | 2.5D top-down | neutral | |
| `D-002` | Player is co-founder and tech lead | supports | The person who chairs a standup and sits on the board. |
| `D-003` | Godot 4 | neutral | |
| `D-004` | 3D deferred | neutral | |
| `D-005` | Bridge has zero UI awareness | shapes | The office domain edits scenes; the bridge must still not know scenes exist. |
| `D-006` | (superseded) | — | |
| `D-007` | Typewriter in the frontend | neutral | |
| `D-008` | Tutorial is onboarding | ruling | `Q-02` |
| `D-009` | Unlocks are earned | ruling | `Q-02` |
| `D-010` | Assistant is scripted, not an agent | supports | A deterministic status guide fits `G-07`. |
| `D-011`, `D-012` | One sprite, one portrait | neutral | Status can be shown without unique art. |
| `D-013` | Wait or delegate | supports | |
| `D-014` | No versioned contract until after M8 | ruling | `Q-09` |
| `D-015` | Local WebSocket transport | shapes | Scheduled work must not need the local bridge to be reachable from outside; see `Q-08`. |
| `D-016`, `D-024`, `D-029` | Agent data from the submodule only | ruling | `Q-03` |
| `D-017` | Nine departments plus Core | ruling | `Q-03` |
| `D-018` | MIT | neutral | |
| `D-019` | Week 1 scene spine | ruling | `Q-02` |
| `D-020` | Frontends are peers | shapes | Ceremonies must work from a plain client. |
| `D-021`, `D-022` | Submodule branches | neutral | |
| `D-023` | Merge commits; revert with `-m 1` | supports | Already the mechanism `G-09` asks for. |
| `D-025` | Script beside scene | neutral | |
| `D-026` | One origin for Atlassian coordinates | ruling | `Q-04` |
| `D-027` | Enforcement axis | supports | "Merged is not accepted" is the distinction it exists to keep. |
| `D-028` | Delivery policy is time-boxed | ruling | `Q-15` |
| `D-030` | (superseded) | — | |
| `D-031` | Agent merges on resolved threads; owed work is ticketed | supports, ruling | The rule is `G-09`. Which ticket is `Q-04`. |
| `D-032` | The board follows the work | ruling | `Q-04` |
| `D-033` | Extras answer synchronously | shapes | `Q-14` |
| `D-034` | Departments run asynchronously, capped | shapes, ruling | `Q-12`, `Q-14` |
| `D-035`, `D-036` | Settings and archives | neutral | |
| `D-037` | Claude Code via Agent SDK | ruling | `Q-05` |
| `D-038` | One project per session, guarded execution | ruling | `Q-01`, `Q-16` |
| `D-039` | Three-file project memory | shapes | Its TODO file is notes, not a queue. The ledger is the queue. |

## 3. Rules and habits that are not in the register

| Source | What it says | Verdict |
|---|---|---|
| `META-SPEC` §4 | Never silently reconcile | shapes — the reason this PR lists and does not edit |
| `META-SPEC` §5.3 | The storyboard is protected | ruling — `Q-02` |
| `META-SPEC` §5.6 | 2.5D is the ceiling | neutral |
| `META-SPEC` §5.8 | Acceptance is machine-checkable | supports — it is what lets a milestone close without a person (`Q-06`) |
| Roadmap | M5 and M6 deferred | ruling — `Q-02` |
| Milestone closeouts | Owner laptop or desktop acceptance closes a milestone | ruling — `Q-06` |
| Tool-guard evidence | Paid probe after any guarded edit | ruling — `Q-16` |
| `Handoff-td2DO.md`, 2026-11-26 | td2do is the shared tooling home; no new umbrella repository; one lease authority; no second synchroniser | supports |
| `Handoff-td2DO.md`, 2026-11-26 | Extracting the cloud runner is a separate, later decision | neutral |
| pr-gate decision M, 2026-10-28 | Gate off by default | ruling — `Q-07` |
| pr-gate decisions N and O | Shared store, validator, conductor, in that order | supports; the conductor's home is `Q-08` |
| M14 runner rulings, 2026-11-19 | Six stage 2 proposals confirmed; not numbered (`PLZG-313`) | neutral |
| `M13_DECISIONS_AND_QUESTIONS.md` Q03 | How project, domain, session and host identities combine | ruling — part of `Q-01` |
| `M13_DECISIONS_AND_QUESTIONS.md` Q05 | Containment before higher-risk work | ruling — `Q-17` |
| `M13_DECISIONS_AND_QUESTIONS.md` Q11 | Sequencing of M13–M15 | ruling — `Q-10`, `Q-11` |
| Open conflict §4.11 | A retired charter still originates rules in force | ruling — `Q-15` |
| Open conflict §4.12 | Two counts of the orchestration commands | neutral — still open, unrelated |

*Last updated: December 2026*
