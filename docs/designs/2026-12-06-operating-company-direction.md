---
doc_id: OPERATING-COMPANY-DIRECTION
title: The Plaza as a self-building agent company — owner direction, 2026-12-06
tier: 2
authority: implementation
status: DRAFT
doc_set_version: 0.2.19
last_updated: 2026-12
owner: adamtasteslikegood
derives_from: [STORYBOARD-W1, PLATFORM-DECISIONS, BRIDGE-PLATFORM-DESIGN, AGENT-DIRECTORY]
enforcement: intended
weakest_claim: Apart from the five registered rulings, no part of the direction below is approved or ratified, and none of it is built
---

# The Plaza as a self-building agent company

> **One line:** the office stops being a way to *talk to* agents and becomes the
> place where standing agent teams *run the company that builds the office*.

**Status: DRAFT, for owner review (`PLZG-320`).** Apart from the five registered rulings, no part of the direction below is approved or ratified, and none of it is built.
This document records what the owner said on 2026-12-06, compares it with what
the repositories hold today, and lists every governed document that states a
different scope. It declares no `decides:`. Until the
owner ratifies the rest, [`specs/roadmap.md`](../../specs/roadmap.md) and the
[decision register](../../specs/meta/decision-register.md) stay in force exactly
as written.

**Rulings so far (doc set 0.2.19).** The owner has answered five questions,
and those answers are now decisions `D-040`–`D-044` in the
[register](../../specs/meta/decision-register.md). Where a row in §4 names
`D-008`, `D-009`, `D-038`, `D-031`/`D-032`/`D-026` or milestone acceptance, the
register now holds the ruling and wins over this draft. The rest of §4 is
still open.

Companion documents:

- [Draft roadmap](../../specs/roadmap-operating-company-draft.md): how to get from
  today's M13–M15 state to this direction.
- [Decision review and owner questions](../../specs/operating-company-decision-review.md):
  every registered decision read against this direction, and the questions only
  the owner can answer.
- Open conflict §4.16 in
  [`spec-drivers-v0.2.5.md`](../../specs/meta/spec-drivers-v0.2.5.md): the formal
  record that this direction and the governed set disagree.

---

## 1. What the owner said

Restated from the owner's message of 2026-12-06, grouped and numbered so later
documents can cite a goal instead of paraphrasing it. The wording is condensed;
the meaning is meant to be unchanged. Corrections belong in review of this PR.

| Id | Goal | In the owner's terms |
|---|---|---|
| `G-01` | **Departments are standing teams doing real work.** | The colour-coded categories the plaza groups agents into (marketing, engineering, project management, c-level) work "like a real set of agent teams working in domains". |
| `G-02` | **The project is the tools that build it.** | "This project IS the tools that are building it." The Plaza, pr-gate and td2do are both the product and the means of producing it. |
| `G-03` | **One shared tracking spine.** | The claims relay (in pr-gate) and the ticket tracker (in td2do) combine "to track work so agents can perform in parallel". |
| `G-04` | **PR lifecycle as an automated workflow.** | pr-lifecycle reviews and merges PRs "while filing any unresolved issues", which stay tracked by the td2do tracker. |
| `G-05` | **A scheduled or triggered orchestrator.** | Another automated workflow "runs on a schedule or is triggered by any number of options", picks up open tickets and moves specs forward. |
| `G-06` | **Ceremonies are real workflows.** | Daily agile-style standups, sprint planning across domains, story-point estimation by points poker, a scrum master running Monte Carlo estimates and the backlog, board meetings (`/board-meeting`) and an adversarial outside voice (`/executive-mentor`). |
| `G-07` | **The office shows the work.** | The Godot UI "visually represents this virtual office of agents doing real work": talk to NPCs, check work in progress, call and attend meetings. |
| `G-08` | **First dedicated domain: the office builds the office.** | A domain that designs and upgrades the Godot UI itself. It runs in the project's own workspace, is "available at all times, no matter what the active workspace directory is and even if there is no active/valid workspace project configured". Every proposed change must be able to roll back to a last known good version. It may need privileged knowledge of the bridge layer that other agents do not get: a detailed ADR and a description of how input and output interact with the UI. |
| `G-09` | **Working rules.** | Follow the pr-gate workflow model. Merging does not ship; nothing serves production load. A bug can be deferred, and deferred means handed off and tracked, not dropped. Lanes by domain, model and task type. Always commit and push. Always isolate parallel work in worktrees. Never rewrite history: a rollback is itself a visible, logged series of commits, so the mistake and its repair can both be learned from. |
| `G-10` | **Plans make plans.** | The general plan includes the steps that create the specific plans. The closer work is to starting, the more detail it carries, so specs can be handed to agent teams, `/autoplan` loops, a QA agent-harness, superpowers or a ralph loop. |

**The message was cut off.** Its last sentence ends mid-clause, in `G-08`: "…the
way the Input an OUtput interacts with the UI should be moslty sufficient for
the". What follows "for the" is not known and is not guessed here. It is the
first question in the decision review.

## 2. What exists today

Verified on 2026-12-06 against each repository's remote, not recalled. "Merged"
means merged into that repository's integration branch; it does not mean
deployed, live-checked or owner-accepted, and the table says so where they
differ.

| Capability | Where | State |
|---|---|---|
| Walkable office, NPC dialogue, five rooms | Plaza `scenes/`, `autoload/` | Merged; M1–M4, M7, M8 complete. M5 (assistant) and M6 (unlocks, map) deferred. |
| UI-independent bridge, department sessions, one worktree per project and department | Plaza `bridge/` | Merged; M9–M12 complete with owner acceptance. |
| Local durable session state (SQLite) | Plaza `bridge/sqlite_state.py`, `scripts/domain_state.py` | Merged in PR #381 on 2026-10-27. Owner desktop and OAuth acceptance still pending; `PLZG-290` is In Progress. |
| Departments running on a cloud runner | Plaza `cloud-runner/`, `bridge/cloud_owner.py` | Stage 1 done (`PLZG-310`). Stage 2 merged in PRs #431 and #435. The development deploy still runs the earlier runner code; no stage 2 live acceptance. PR #439 is open. |
| Opt-in work claims from the bridge | Plaza `bridge/relay_claims.py` | Merged (`PLZG-299`). Owner-played acceptance with claims on is open (`PLZG-302`). |
| Claims relay: filing ledger per lifecycle, work board per repository | pr-gate `pr-lifecycle-relay/` | Merged on `main` at `13b3085`; a development deploy exists. Whether the deployed revision matches `main` was not checked today. |
| PR lifecycle (pre-PR and post-PR review rounds) | pr-gate `pr-lifecycle/` | Waves 1, 2a and 2b merged. The gate is off by default (pr-gate decision M, 2026-10-28). Validator (#33) and conductor are not built. |
| TODO scanner CLI | td2do `src/` | Phase 1 merged: `list`, `check`, `init`. |
| Repository-wide issue ledger with a platform-minted key | td2do | Not built. Approved on 2026-11-26 as the basis for a written spec; the spec is not written. |
| Agent catalogue: 132 entries, nine departments plus Core | Plaza `data/agents.json`, from `claude-code-tresor/subagents/` | Merged. |
| Skills, scripts and ceremony commands (board meeting, executive mentor, scrum master, agent-harness) | `claude-skills` checkouts outside these three repositories | Present on this machine. Not referenced by the Plaza, the bridge or `data/agents.json`. |
| Meetings with more than one agent, an orchestrator, a scheduler, any view of work in progress in the office | — | Not built. No design. |
| A domain that changes the office itself, a last-known-good build, a rollback command | — | Not built. No design. |

## 3. The gap, in one table

| Goal | Already there | Missing |
|---|---|---|
| `G-01` | Department sessions, worktrees, cloud placement for chosen departments | More than one department at once as routine; a queue of work that is not a person typing |
| `G-02` | The Plaza can open any configured Git project, including itself | Nothing treats the Plaza's own repository as a standing project |
| `G-03` | Relay claims and the lifecycle filing ledger | The td2do ledger; one key shared by pre-PR, on-PR and post-merge findings |
| `G-04` | Review rounds, fix verification, waivers | The gate switched on; unresolved findings filed to the ledger; the validator |
| `G-05` | Scheduled GitHub workflows for reports | Any orchestrator that claims a ticket, opens a worktree, runs a team and opens a PR |
| `G-06` | `SB-12` puts a morning standup in the concept; the skills exist as files | A bridge concept of a meeting; any ceremony wired to real tracker data |
| `G-07` | NPC panels, history, late replies | Status on characters, an inbox (`SB-11`, `SB-14`), a meeting room that does something |
| `G-08` | The bridge protocol is written down in `bridge/PROTOCOL.md` | The domain, its always-on workspace, the interface description, last-known-good and rollback |
| `G-09` | Merge commits only (`D-023`), agent merges on resolved threads (`D-031`), worktrees per department | A standing home for these rules; one ticket of record |
| `G-10` | Design → plan → implementation is already the practice | A general plan that names the next specific plans; this PR's draft roadmap is the first attempt |

## 4. Governed documents that state a different scope

The owner asked for every governed document or spec that states a different
scope, direction or requirement to be flagged and listed. This is that list.
Nothing here has been edited to match the direction: under
[`META-SPEC`](../../specs/meta/META-SPEC.md) §4 an agent may not pick a side, so
the disagreement is recorded as open conflict §4.16 and each row waits for the
owner's ruling.

**Kind** says what sort of change ratifying the direction would need:
*concept* (tier 1, needs the owner's sign-off on the storyboard), *decision* (a
`D-nnn` would be amended or superseded), *scope* (the document's stated purpose
widens), *state* (a factual claim is out of date regardless of the direction).

| Document | What it says | How the direction differs | Kind |
|---|---|---|---|
| `STORYBOARD-W1` — `docs/storyboard-week1.md` | The concept is Week 1: a tutorial arc `SB-01`–`SB-18` that ends on a founder check-in. | A company that keeps operating after Week 1, with ceremonies and a department that rebuilds the office, has no scene. Only `SB-12` (standup) and `SB-11`/`SB-14` (debrief, result) touch it. | concept |
| `CONCEPT-DRIVER` — `specs/meta/concept-driver.md` | The storyboard is the sole origin of concept. | Unchanged in principle; it means `G-01`, `G-06`, `G-07` and `G-08` need a storyboard-level origin before they are canon. | concept |
| `DECISION-REGISTER` `D-008`, `D-009` | Tutorial and onboarding are the same thing; rooms are earned by completed tasks, never handed over. | `G-08` wants one domain available at all times, and `G-01` wants departments working whether or not the tutorial unlocked them. | decision |
| `DECISION-REGISTER` `D-038` | One configured project per bridge session. | `G-08` needs the Plaza's own repository available alongside, or without, the configured project. Teams working across the Plaza, pr-gate and td2do need more than one project. | decision |
| `DECISION-REGISTER` `D-017`; `AGENT-DIRECTORY` | Nine departments plus Core, each with a fixed room and colour. | `G-08` names a new domain. The owner's list (marketing, engineering, project management, c-level) is not the register's list (Product, Leadership and Operations hold those roles). | decision |
| `DECISION-REGISTER` `D-016`, `D-024`, `D-029` | Agent data comes from `claude-code-tresor/subagents/` only. | `G-06` relies on skills, scripts and commands from a second source that the data layer does not read. | decision |
| `DECISION-REGISTER` `D-037` | Model execution in the office goes through Claude Code via the Agent SDK. | `G-09` asks for lanes by model. pr-gate already reviews with Codex. Whether a lane inside the office may use another model is not settled. | decision |
| `DECISION-REGISTER` `D-033`, `D-034` | A character either answers one person synchronously or runs one asynchronous department session. | `G-06` needs several characters in one session taking turns, which is neither. | decision |
| `DECISION-REGISTER` `D-031`, `D-032`, `D-026`; `DELIVERY-COORDINATES` | Owed work gets a `PLZG` ticket; the agent moves Jira; every PR title carries a `PLZG` key so the board sees it. | `G-03`/`G-04` put owed work in the td2do ledger, with GitHub Issues required and Jira optional. PR #439's title already carries a Linear `OFFICE` key and no `PLZG` key. | decision |
| `DECISION-REGISTER` `D-014` | No versioned bridge contract until after M8. | M8 is done and `G-08` asks for a written interface. The reversal threshold may already be met. | decision |
| `PLATFORM-DECISIONS` — `docs/designs/platform-decisions.md` | Origin of most rows above. | Same differences; this is where amendments would be made. | decision |
| `BRIDGE-PLATFORM-DESIGN` — `docs/superpowers/specs/2026-10-18-bridge-first-platform-design.md` | Scope is local observability, conversation UI, then state and isolation (M9–M15). | No orchestrator, tracker, ceremony or self-modifying domain is in scope. | scope |
| `M12-DOMAIN-EXECUTION-DESIGN`, `M12-CHARACTER-DOMAIN-AMENDMENT` | One project, one worktree per department, Chief Architect approves setup. | A built-in project that needs no setup is outside it. | scope |
| `ROADMAP` — `specs/roadmap.md` | The sequence ends at M15, authenticated hosted state. M5 and M6 are deferred. | The direction adds a tracking spine, an orchestrator, ceremonies and the office domain, and may reorder M14 and M15 around them. | scope |
| `ROADMAP` — `specs/roadmap.md` | "implementation in progress" for M13; stage 2 "not started" for M14. | PR #381 merged M13's implementation on 2026-10-27; PRs #431 and #435 merged stage 2. Acceptance is what remains. Both rows were corrected in this PR after the `D-043` ruling. | state |
| `PROJECT-OVERVIEW` — `README.md` | "an alternative GUI skin over 133 real AI agent roles"; M12 "Laptop binary and desktop acceptance remain open". | The direction is an operating company, not a skin. M12 acceptance closed on 2026-10-23. | scope, state |
| `DESIGN-25D` — `docs/designs/2.5D-RPG-Prototype.md` | Scope reduced by the "10x check" to walk, talk, delegate. | Status on characters, meetings and an inbox are new frontend scope. Nothing in it is contradicted; `D-001`, `D-011`, `D-012` still fit. | scope |
| `META-SPEC` §5.3, §5.8; milestone closeouts | The storyboard is protected; acceptance is machine-checkable; each milestone has also waited on owner desktop acceptance. | `G-09` says merging does not ship and defects may be deferred. Owner acceptance as a gate on every milestone is the practice most at odds with an automated workflow. | decision |
| `SPRINT-2-CHARTER`…`SPRINT-6-CHARTER`; open conflict §4.11 | Delivery policy lives in sprint charters and expires with the sprint. | `G-09` is standing delivery policy. The ladder still has no home for a standing rule; §4.11 has been open since 2026-10-06. | decision |
| `BRANCHING-STRATEGY` — `specs/branching-strategy.md` | `feature/* → dev → main`, merge commits. | Agrees with `G-09`. Says nothing about lanes or about how a rollback is recorded. | scope |

Outside the governed tree, for completeness: `CLAUDE.md` repeats
the roadmap's M13 wording; `M13_DECISIONS_AND_QUESTIONS.md` holds open questions
Q03, Q05 and Q11 that this direction makes more pressing; pr-gate's `VISION.md`
and `ROADMAP.md` and td2do's design already point the same way as `G-03`–`G-05`
and need no correction, only a shared plan.

## 5. What this document does not do

- It does not change the status of any decision, milestone or ticket.
- It does not edit the storyboard. `META-SPEC` §5.3 reserves that for the owner.
- It does not authorise a second project per session, a new department, a new
  data source or a meeting protocol. Each needs its own ruling.
- It does not claim that anything in §1 is feasible at a stated cost. No
  estimate has been made.

## 6. How this becomes binding

1. The owner answers the questions in the
   [decision review](../../specs/operating-company-decision-review.md).
2. Each answer is made at the tier entitled to hold it: concept in the
   storyboard, platform decisions in `PLATFORM-DECISIONS`, taxonomy in
   `AGENT-DIRECTORY`. New rows get the next free `D-nnn`; superseded rows are
   kept and marked.
3. `doc_set_version` is bumped across the set in the same change, conflict
   §4.16 is closed with the ruling recorded, and this document moves to
   `ACTIVE` or is marked `SUPERSEDED` by whatever replaces it.
4. The draft roadmap replaces or amends `specs/roadmap.md`.

*Last updated: December 2026*
