---
doc_id: DOCS-INDEX
title: docs/ — design and reference index
tier: 4
authority: summary
status: ACTIVE
last_updated: 2026-12
owner: adamtasteslikegood
governed: false  # exempt in specs/meta/doc-registry.json since PLZG-232; the keys above describe the file, nothing validates them
---

# docs/

Design and reference material for **10110 TastesLikegood Plaza** — the *what* and *why* of the project. Files here change slowly and describe what we're building, not how the work is sequenced.

For work-in-flight (milestones, task tracking, branching policy) see [`../specs/`](../specs/README.md).

**Which document wins?** [`../specs/meta/META-SPEC.md`](../specs/meta/META-SPEC.md)
answers that. Everything in this folder declares a tier and an authority in its
frontmatter; `docs/storyboard-week1.md` is the sole origin of concept decisions and
`docs/designs/` is authoritative for how to build.

## What's here

| File | Purpose |
|---|---|
| [`designs/2.5D-RPG-Prototype.md`](designs/2.5D-RPG-Prototype.md) | **Active design.** Promoted CEO plan (2026-04-27) pivoting the prototype from 3D first-person to 2.5D top-down. |
| [`designs/platform-decisions.md`](designs/platform-decisions.md) | **Platform authority.** The decisions that outlive the current frontend — engine, bridge transport and domain execution, agent data layer, central non-secret config, bounded archives/diagnostics, default Claude Code/Agent SDK execution with explicit API-key-only Messages API opt-in and no automatic fallback (`D-037`), configured project/bootstrap/guarded execution (`D-038`), native three-file project memory (`D-039`), licence, submodule and merge policy. Scope test: would it survive replacing the whole frontend? |
| [`designs/2026-12-06-operating-company-direction.md`](designs/2026-12-06-operating-company-direction.md) | `DRAFT` (`PLZG-320`). The owner's direction of 2026-12-06 as goals `G-01`–`G-10`, the verified current state, and every governed document that states a different scope. Changes no decision. |
| [`superpowers/specs/2026-10-18-bridge-first-platform-design.md`](superpowers/specs/2026-10-18-bridge-first-platform-design.md) | **ACTIVE, owner-approved 2026-10-18.** M9 complete; M10 central configuration and bounded transcripts/events implemented and tested. M10/M11 laptop operation accepted by owner 2026-10-21. M12 includes configured project bootstrap, a dedicated worktree and native three-file project memory; its written spec was owner-approved 2026-10-21. The implementation plan is approved for subagent-driven execution; implementation merged in PR #357, with corrections through PR #371, and has deterministic coverage and Linux live evidence; the owner accepted M12 on the laptop at dev `971ac2f` (PLZG-289 Done, [closeout](../QUICKSTART.md#m12-owner-closeout)). Richer application state (M13, PR #381) and broader execution isolation (M14 stage 2, PRs #431 and #435) are merged and close on their gates under `D-043`. |
| [`superpowers/specs/2026-10-21-m12-domain-execution-design.md`](superpowers/specs/2026-10-21-m12-domain-execution-design.md) | **ACTIVE, owner-approved at `57b631f` on 2026-10-21.** M12 configured project selection, Chief Architect-confirmed initialization, automatic execution worktree, native project memory and domain controls/replay. Policies `D-038`/`D-039` are ratified in doc set `0.2.17`; implementation merged in PR #357, with corrections through PR #371, and has deterministic coverage and Linux live evidence; the owner accepted M12 on the laptop at dev `971ac2f` (PLZG-289 Done, [closeout](../QUICKSTART.md#m12-owner-closeout)). |
| [`superpowers/plans/2026-10-21-m12-project-execution.md`](superpowers/plans/2026-10-21-m12-project-execution.md) | **Owner-approved for subagent-driven execution, 2026-10-21.** Implementation tasks, interfaces and verification for the approved M12 specification. |
| [`superpowers/specs/2026-10-22-m12-character-domain-amendment.md`](superpowers/specs/2026-10-22-m12-character-domain-amendment.md) | **ACTIVE; revised spec `eadb0b4` owner-approved 2026-10-22 (“ok, build it”), ratified in doc set 0.2.18.** Agent NPCs belong to department domains, each with one worktree per project and shared project notes. NPC dialogue fronts those sessions; contextual story characters use conversation. Includes RPG work actions, capability-backed department progression, game/project guidance, Chief setup and an owner-controlled permission bypass. Implementation and validator/concurrency corrections have recorded 1,849 tests plus 118 subtests and eight headless gates. Fresh ten-source guards passed 29/29 in both modes at `ba5599b`; the selected `dontAsk` Linux API-key Godot/plain-client flow passed at clean `a582f11`. Earlier failures and historical proof remain retained. Implementation merged in PR #362 with corrections through PR #371; owner laptop, OAuth and desktop acceptance is recorded with M12's at dev `971ac2f` (PLZG-289 Done, [closeout](../QUICKSTART.md#m12-owner-closeout)). |
| [`superpowers/plans/2026-10-22-m12-character-domains.md`](superpowers/plans/2026-10-22-m12-character-domains.md) | Owner-authorized implementation plan for the approved character/domain amendment; execution artifact, not new product authority. |
| [`storyboard-week1.md`](storyboard-week1.md) | **The concept source of truth.** Week 1 tutorial narrative beats, Day 0 through Days 4–5, dual-purpose: game story = real onboarding. Scenes are citable as `SB-01`–`SB-18`; the contract and index live in [`../specs/meta/concept-driver.md`](../specs/meta/concept-driver.md). Edits are concept changes and need human sign-off. |
| [`quick-reference.md`](quick-reference.md) | One-page summary: build order, autoload list, department table, key decisions. |
| [`agent-directory.md`](agent-directory.md) | Taxonomy of the 133 agent roles across nine departments plus Core. Source-of-truth for the department/color mapping (mirrored in the top-level `README.md`). |
| [`delivery-coordinates.md`](delivery-coordinates.md) | **Taxonomy authority for Atlassian identifiers (`D-026`).** The single origin of every Jira key, board role, Confluence space and page id. Cite it; never restate a key elsewhere. |
| [`devops-setup.md`](devops-setup.md) | DevOps setup guide: model routing (`ccr`), CI pipeline (8 jobs), issue triage workflow, Claude routines, release-please automation. |
| [`assets/`](assets/) | `plaza_build_steps.html` and `plaza_godot_architecture.svg`. |

## When to add a file here

Add a file under `docs/` if it answers **"what is this project"** or **"how is this piece designed"** — and you expect it to stay roughly stable for weeks or months. Examples:

- A new ADR (Architecture Decision Record).
- A design doc for a feature whose shape is locked.
- A reference table or taxonomy.

If the doc instead tracks **active work**, lives or dies with a milestone, or changes every sprint — put it in [`../specs/`](../specs/README.md) instead.

## Conventions

- Drop numeric prefixes from filenames. Folder structure should convey order; lexicographic ordering is brittle.
- End each long doc with a `*Last updated: <month> <year>*` line so reviewers can spot stale material.
- Cross-link freely. Use relative paths so links survive directory moves.
- Don't propagate the `{{rolels}}` / `{{charactors}}` template placeholders left over from the upstream fork — clean them up locally when editing the section they're in.

*Last updated: December 2026*

## M13 persistence operations

- [Session persistence and offline maintenance](m13-session-persistence.md).
- [Source-bound performance, live guard and owner desktop acceptance](m13-live-acceptance.md).

## M13 research reconciliation — owner review pending

- [Working decisions/questions for Adam](../M13_DECISIONS_AND_QUESTIONS.md):
  sourced review queue, with no new decision authority.
- [Cloudflare research and preserved snapshots](research/cloudflare-durable-objects/README.md).
- [Proposed store/backend plan](superpowers/plans/2026-10-23-domain-session-store-execution-backend.md):
  retained owner answers; implementation and governance alignment require the next review.
