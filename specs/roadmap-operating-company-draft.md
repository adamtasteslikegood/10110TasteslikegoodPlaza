---
doc_id: ROADMAP-OC-DRAFT
title: Draft roadmap — from M13–M15 to the self-building agent company
tier: 3
authority: derived
status: DRAFT
doc_set_version: 0.2.19
last_updated: 2026-12
owner: adamtasteslikegood
derives_from: [OPERATING-COMPANY-DIRECTION, ROADMAP, BRIDGE-PLATFORM-DESIGN]
enforcement: intended
weakest_claim: Nothing in it is scheduled, estimated or approved
---

# Draft roadmap — from here to there

> **One line:** finish what is merged but not accepted, build the tracking spine
> the three repositories already agree on, then let the office work on itself
> before any other team is automated.

**Status: DRAFT for owner review (`PLZG-320`).** Nothing in it is scheduled, estimated or approved.
[`roadmap.md`](roadmap.md) remains the roadmap of record. This is the owner's
third big-picture plan in sequence: the 2.5D prototype (M1–M8), the bridge-first
platform (M9–M15), and now the path from that platform to the direction in
[`OPERATING-COMPANY-DIRECTION`](../docs/designs/2026-12-06-operating-company-direction.md)
(goals `G-01`–`G-10`).

It is written to the shape `G-10` asks for: the nearest phase is detailed enough
to hand off, each later phase is thinner, and every phase ends by naming the
next document someone has to write. Several steps depend on answers in the
[decision review](operating-company-decision-review.md); each says which
(`Q-nn`).

---

## 1. Where the work stands

Checked 2026-12-06 against each remote.

| Thing | State | What closes it |
|---|---|---|
| **M13** local durable state | Implementation merged (PR #381, 2026-10-27). `PLZG-290` In Progress. | Its machine-checkable gates, under `D-043`. Owner desktop and fresh OAuth acceptance per `docs/m13-live-acceptance.md` is a follow-up that can reopen it. |
| **M14** stage 1, cloud runner | Done (`PLZG-310`). | — |
| **M14** stage 2, cloud departments | Runner contract and bridge side merged (PRs #431, #435). Not deployed, not live-checked. | Plan Task 11: one runner redeploy and the paid acceptance runs. Follow-ups `PLZG-312`–`PLZG-319`. |
| PR #439 (cloud sync checks) | Open, mergeable, one failing check: `Validate Delivery Coordinates`. That check was failing on every branch, `dev` included, because the committed Jira flow snapshot had passed its 14-day limit; commit `87d9350`, now on `dev`, refreshes it. Separately, the title carries the Linear key `OFFICE-236` and no `PLZG` key. | Merge `dev` into it now that the refreshed snapshot has landed. The title is `Q-04`. |
| **M15** hosted durable state | Planned. Provider unselected on paper; Cloudflare already hosts the runner and the relay. | `Q-10`. |
| pr-gate relay | On `main`; a development deploy exists. Deployed revision not compared with `main` today. | The relay rollout review in the Plaza handoff of 2026-11-26. |
| pr-gate lifecycle | Waves 1–2b merged; gate off by default; two dependency PRs open (#64, #65). | Wave 2's clean live run; then validator (#33) and conductor. |
| td2do | Phase 1 merged; no open PRs or issues. | The ledger spec that `Handoff-td2DO.md` asks for. |
| Plaza `main` | 912 commits behind `dev`. | Not blocking. `Q-13`. |
| Plaza Jira board | 99 open `PLZG` tickets of 290 (4 In Progress), many of them review follow-ups from August to November. | Phase 0 triage. |

## 2. The shape of the plan

Seven phases, `P0`–`P6`. Phases 1 and 2 can run side by side in different
repositories; phase 3 needs both; phases 4 and 5 need phase 3; phase 6 comes
last.

```
P0  Ground truth and close-out           ── now
P1  Tracking spine (td2do + pr-gate)     ──┐
P2  The office builds the office (Plaza) ──┤ parallel
P3  The conductor                        ──┘ needs P1 and P2
P4  Ceremonies                           ── needs P3
P5  The office shows the work            ── grows with P3 and P4
P6  Repackaged as a game                 ── last (D-041)
```

**Framing, per `D-041`.** The app is the IDE. Through P0–P5 the working bridge
and agent layers are the point, the UI is in permanent design mode, and the
only user is the owner. Nothing in P0–P5 waits on a storyboard.

**Why the office domain comes before the other teams.** It is the one domain
whose project is always present, whose output is visible in the window the
owner is already looking at, and whose mistakes are cheap: a bad change to a
scene breaks the smoke test, not a customer. It is the safest place to learn
what an unattended team needs before one is pointed at anything else.

**Milestone numbers.** The phases are labelled `P0`–`P6` on purpose. Whether
they become M16 onward, or M14 and M15 are redrawn around them, is `Q-11`.

## 3. Phase 0 — ground truth and close-out

**Goal:** a session can start from facts instead of from instructions, and
nothing merged is still waiting on an unstated gate.

Detailed, because it starts now. Each item is one PR or one owner action.

| # | Item | Repo | Done when |
|---|---|---|---|
| 0.1 | **One status command.** A script that prints, for the Plaza, pr-gate and td2do: ahead/behind against the integration branch, open PRs with failing checks, open issues, open `PLZG` count, and the three milestone rows from §1. Read-only. | Plaza `scripts/` | Run from any of the three checkouts, it prints the table with no arguments and exits 0; exits non-zero only when a remote cannot be reached. |
| 0.2 | **PR #439.** Take the refreshed snapshot from `dev`, settle the title under `Q-04`, then merge under `D-031`. | Plaza | Merged into `dev`, or closed with the reason recorded. |
| 0.3 | **M13 close-out.** Under `D-043` M13 closes on its machine-checkable gates. Record which are passed and which remain; the owner's live runbook becomes a follow-up ticket. | Plaza | `PLZG-290` Done with the gate evidence, and a ticket filed for the owner check. |
| 0.4 | **M14 stage 2 Task 11.** Redeploy the runner, run the paid acceptance, record evidence. | Plaza | Evidence file under `specs/evidence/`; `PLZG-311` Done. |
| 0.5 | **Relay check.** Compare the deployed relay with pr-gate `main`; confirm grants and claim state survive a rollout; opt the three repositories in. | pr-gate | A dated note in the relay README with the deployed revision; a test claim taken and released from a second checkout. |
| 0.6 | **Board triage.** Each open `PLZG` ticket is closed as done, closed as will-not-do with a reason, or kept. No ticket is re-stamped. | Plaza | Open count recorded before and after in the ticket for the triage. |
| 0.7 | **Ratify the direction.** The owner answers the decision review; rulings are propagated as §6 of the direction describes. | Plaza | Conflict §4.16 closed; `doc_set_version` bumped. |
| 0.8 | **State corrections, still to do.** In `README.md` and `specs/README.md`, correct every sentence that still describes M12 laptop, desktop or OAuth acceptance as open or pending, or M13–M15 as only planned. `specs/roadmap.md` and `CLAUDE.md` were already corrected in PR #441. The "alternative GUI skin" sentence in `README.md` is not part of this item: the direction's §4 lists it as a scope difference, and like every row there it waits for the owner. | Plaza | `python3 scripts/validate_specs.py` exits 0 and each corrected sentence cites the PR that made it true. |
| 0.9 | **The flow snapshot refreshes itself.** `data/plzg-flow-snapshot.json` expires every 14 days and was refreshed by hand at least three times before this PR; each expiry turns a required check red on every branch. Either a scheduled job re-reads Jira and opens the refresh PR, or the clause is retired with the charter that set it (open conflict §4.11). | Plaza | Thirty days pass with no hand refresh and no red run caused by snapshot age. |

Items 0.1, 0.5, 0.6, 0.8 and the scheduled-job half of 0.9 need no ruling and can be handed off today. Items
0.2, 0.3 and 0.4 need the owner or a paid run. Item 0.7 is the owner's.

**Next document to write:** none. These are tickets, not designs.

## 4. Phase 1 — the tracking spine

**Goal (`G-03`, `G-04`):** a finding seen before a PR, during review or after
merge gets one key, one current holder and one place to resume, in every
opted-in repository.

The contract is already agreed in `Handoff-td2DO.md` (2026-11-26). This phase
turns it into a spec and builds the first proof.

| # | Item | Repo | Done when |
|---|---|---|---|
| 1.1 | **Ledger spec.** Observation, submission marker, platform-minted key, link to a GitHub issue, references, the relay's claims as the only lease. | td2do `docs/specs/` | Owner approves the written spec. It states the two-client acceptance case as a test. |
| 1.2 | **Ledger, first slice.** Enough to pass the acceptance case and no more. | td2do | The handoff's first acceptance case passes as an automated test: a lost filing reply is recovered without a second issue; a second checkout finds the key; two claim attempts leave one holder; an external echo adds a reference; a similar-titled unrelated finding does not adopt the first issue. |
| 1.3 | **Lifecycle files to the ledger.** When a lifecycle ends with a finding unresolved, it files through the ledger instead of straight to GitHub or Jira. | pr-gate | A PR that ends with one deferred finding produces one key, visible from a second checkout, and the PR's own record names it. |
| 1.4 | **Validator (#33).** The agent that judges PASS or HOLD from the PR, its comments, the store and the issues. | pr-gate | pr-gate's own acceptance for #33. |
| 1.5 | **Gate on for these three repositories.** | pr-gate settings | One PR in each repository runs the lifecycle end to end with no manual step other than a decision that is truly the owner's. Depends on `Q-07`. |

**Depends on:** `Q-04` (which tracker is the record), `Q-07` (gate on).
**Next documents to write:** the td2do ledger spec (1.1), then its implementation
plan. pr-gate already has its own roadmap for 1.4.

## 5. Phase 2 — the office builds the office

**Goal (`G-08`, `G-02`):** a standing domain whose project is the Plaza's own
repository, present whatever else is configured, that can change the office and
undo the change.

Sketched, not designed. The design is the first deliverable.

| # | Item | Done when |
|---|---|---|
| 2.1 | **Design.** Names the domain and its place in the taxonomy; how a built-in project sits beside the configured one; what the domain may and may not touch; the last-known-good mechanism; the rollback path. | Owner approves the written design. Depends on `Q-00`, `Q-01`, `Q-02`, `Q-03`. |
| 2.2 | **The interface description.** What the owner called a detailed ADR: every message the frontend sends and receives, what state the frontend owns, what the bridge owns. Written for an agent that will change the frontend. | A fresh session given only this document and the scenes can add a control to the dialogue panel without reading `bridge/` source. Depends on `Q-09`. |
| 2.3 | **Last known good.** A recorded revision at which every gate passed, and a way to run the office from it while the working tree is somewhere else. | Starting the office from the recorded revision works while the working tree holds a change that breaks the smoke test. |
| 2.4 | **Rollback as a commit.** Undoing a change is `git revert` on the integration branch, never a reset or a force push (`D-023`, `G-09`). | A deliberately broken scene change is merged, detected by the gates, reverted by a visible commit, and the last-known-good record moves only forward. |
| 2.5 | **The domain, switched on.** | An agent in the domain makes one real change to a scene through a PR: gates pass, the lifecycle merges it, the office shows it on next start. No person edits a file. |

**Owner answer to `Q-01`, 2026-12-06.** This is a build mode of the app, an
office designer that knows it is working on the thing it runs in. It is not the
Plaza repository configured as an ordinary project, where characters work
without that awareness. The first version of this section had it the other way
round. The 2.1 design has to say what that awareness consists of and where it
is held.

**The boundary, per the owner's answer to `Q-00`.** How the bridge's input and
output interact with the UI is a hard limit on what the designer may customise.
It may not change that interface, and may not edit or redesign the bridge to
make possible an office feature that would not otherwise be. So the designer's
awareness comes from its own instructions and the interface description (2.2),
the bridge stays unaware of the UI, and `D-005` is expected to stand with
little or no exception. The 2.1 design must show that by passing the swap
test, not assume it. Per `D-042`, `bridge/`, `scenes/bridge/` and `tests/` are
outside the designer's reach.

**Owner answer to `Q-02`, 2026-12-06.** The tutorial and storyboard come after
the office is built and working, so this phase and phase 5 no longer wait on a
concept edit (`D-041`). The design must set where "ask for anything" stops: appearance
may change freely; anything that deletes files or history, crosses a
permission, exposes a secret or reaches another person does not follow from a
design request.

**Depends on:** phase 0.7. **Next document to write:** the 2.1 design, by a
grill session and then a written spec in `docs/superpowers/specs/`.

## 6. Phase 3 — the conductor

**Goal (`G-05`, `G-01`):** something other than a person starts work. It reads
the ledger, claims a ticket, gets a worktree, runs the right team, opens a PR
and hands it to the lifecycle.

Outline only.

- **One loop, one lane first.** Office-domain tickets only, one at a time, until
  a week passes with no manual rescue. Then a second lane.
- **Lanes** (`G-09`) are a property of the ticket: domain, model, task type. The
  conductor routes; it does not decide what a lane may do.
- **Triggers** are separate from the loop: a schedule, a new ticket, a merged
  PR, a person asking in the office.
- **Budget** is checked before a claim, not after a run.
- **Where it lives** is open. pr-gate's roadmap already names a conductor as its
  fourth part (decision N, 2026-10-28); td2do holds the queue; the bridge holds
  the teams. `Q-08`.

**Depends on:** phases 1 and 2; `Q-05` (models), `Q-08` (home), `Q-12` (budget),
and M14's isolation for anything beyond one lane.
**Next document to write:** a conductor design, after phase 1.2 passes.

## 7. Phase 4 — ceremonies

**Goal (`G-06`):** standup, sprint planning, estimation, forecast and board
meeting run on real tracker data and produce tracker changes.

Outline only.

- **Standup first.** It has a concept origin (`SB-12`) and the simplest shape:
  each team lead reads its lane's claims and blockers from the ledger and says
  them. It needs a meeting, which the bridge does not have: several agents, one
  session, turns. That is a new execution shape beside `D-033` and `D-034`
  (`Q-14`).
- **Then planning:** points poker across domains, a Monte Carlo forecast from
  the ledger's own history, a backlog the scrum master role keeps.
- **Then the board:** `/board-meeting` and `/executive-mentor` as scheduled
  reviews of the roadmap itself, with the outcome filed as tickets.
- Each ceremony must work from a plain client as well as from Godot (`D-020`).
- The skills these rely on are not in the Plaza's data layer today (`Q-03`).

**Next document to write:** a meeting design, after the conductor runs one lane.

## 8. Phase 5 — the office shows the work

**Goal (`G-07`):** walking through the office tells you what is happening.

Outline only. It grows with phases 3 and 4 rather than following them: status
on a character when its lane holds a claim; an inbox for results (`SB-11`,
`SB-14`); a war room that runs the standup; a board room. This is also where
the deferred M5 (assistant) and M6 (unlocks, map) are either scheduled or
retired (`Q-02`).

Much of this phase is the office domain's own backlog once phase 2 is running.

## 8a. Phase 6 — repackaged as a game

**Goal (`D-041`, `D-040`, `D-008`):** someone who is not the owner can start
the app and be led through it.

Named only; nothing here is designed. It holds everything deferred to the end:
the storyboard and its scenes, the tutorial that is the onboarding, unlocks
that open working capabilities and blank canvas (`D-040`), the scripted
assistant (M5), the map (M6), and what the first roadmap called polish: main
menu, user profile, videos, settings. The Week 1 storyboard is rewritten for it
by the owner.

**Next document to write:** none until P5 is in use.

## 9. What happens to M13, M14 and M15

| Milestone | Proposal |
|---|---|
| M13 | Close in phase 0. Nothing in the direction changes it. |
| M14 | Keep. Isolation is the precondition for more than one lane in phase 3. Stage 2 closes in phase 0; broader containment is designed when the second lane is. |
| M15 | Hold until phase 1 has run. The relay and the ledger will already be authenticated hosted state on Cloudflare; M15 may turn out to be "move the bridge's session state beside them" rather than a separate provider choice. `Q-10`. |

## 10. Working rules for every phase

From `G-09`, and already consistent with `D-023` and `D-031`. Stated here so a
handed-off phase carries them; their permanent home is `Q-15`.

1. Commit and push after every work run.
2. Parallel work happens in separate worktrees, one branch each.
3. No history is rewritten on a shared branch. A mistake is undone by a commit
   that says what it undoes.
4. Merging into `dev` is not shipping. A defect found at merge is fixed or
   filed; filed means it has a key and is on a queue someone reads.
5. A PR is one concern and stays its author's until it merges.

*Last updated: December 2026*
