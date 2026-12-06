---
doc_id: SPEC-DRIVERS-025
title: Spec Drivers v0.2.5 — what this doc-set version must produce
tier: 0
authority: constitution
status: ACTIVE
doc_set_version: 0.2.19
last_updated: 2026-12
owner: adamtasteslikegood
derives_from: [META-SPEC]
supersedes: []
enforcement: asserted
gates: [Validate Specs:live]
weakest_claim: `Validate Specs` is green at `doc_set_version: 0.2.8`
---

# Spec Drivers v0.2.5

> **One line:** v0.2.5 exists to make the doc set *self-governing* before any Godot
> code is written — so that when code arrives, there is exactly one thing to build
> against.

Version semantics: `0` = pre-prototype · `.2` = second aligned concept revision ·
`.5` = the alignment patch that resolves the split between the two doc trees.

---

> **Filename note.** This file still carries `v0.2.5` in its name while holding live
> content at the current set version — the open-conflict register is the working copy, not a frozen
> record. Splitting it (or renaming to an unversioned `spec-drivers.md`) is worth
> doing at v0.3; renaming a `doc_id` one PR after shipping it costs more than it
> saves.

## 1a. Delivered in v0.2.5

The meta layer itself — constitution, schema, registry, concept driver with
`SB-01`–`SB-18`, decision register, and `scripts/validate_specs.py` in CI. The six
rows below were the acceptance criteria and all passed.

## 1b. Delivering in v0.2.6

Closing every conflict v0.2.5 left open (§4): the real agent count landed in the
taxonomy authority, `D-020` and `D-014` ratified into `DESIGN-25D`, and
`branching-strategy.md` rewritten to describe this repository. Two new decisions
means the set version moves — `META-SPEC` §8.4.

**Done when:** §4.2–4.5 all read RESOLVED, no decision sits in "Not yet authorised"
without a reason, and `Validate Specs` is green at `doc_set_version: 0.2.6`.

## 1c. Delivering in v0.2.7

Closing §4.8 — the last conflict where the meta layer contradicted *itself* rather
than two product documents disagreeing. `PLATFORM-DECISIONS` created as the entitled
home for platform and repository decisions; eight origins moved off
`PROJECT-OVERVIEW`; `D-023` and `D-024` flip `PROPOSED` → `LOCKED`; the validator
gains the authority-to-originate check whose absence let the whole class through.

Two decisions changed status, so the set version moves — `META-SPEC` §8.4.

**Done when:** "Not yet authorised" is empty, §4.8 reads RESOLVED, the new check
demonstrably fails on the unfixed tree, and `Validate Specs` is green at
`doc_set_version: 0.2.7`.

## 1d. Delivering in v0.2.8

Round 3 — the first round that produces something you can look at. `project.godot`,
the three autoloads, a lobby-and-server-room greybox, and a dialogue panel that
fills in from `AgentRegistry` when the player walks up to a Core agent (M1, M4).
`D-025` registers the one layout deviation from `CLAUDE.md`.

Also: the `Export Godot 4 Prototype` CI job stops echoing a string and starts
importing the project and running a headless smoke test that fails on a broken
scene, a broken script, or drifted agent data.

**Done when:** `godot --headless tests/smoke_test.tscn` exits 0, the walk-up renders
on screen, and `Validate Specs` is green at `doc_set_version: 0.2.8`.

## 1. What v0.2.5 delivered

| # | Deliverable | Done when |
|---|---|---|
| 1 | A meta layer that answers "which document wins" | [`META-SPEC.md`](META-SPEC.md) exists, is `ACTIVE`, and every governed doc declares a tier and an authority. |
| 2 | Machine-readable authority | Every governed doc validates against `spec-frontmatter.schema.json` and is listed in `doc-registry.json`. |
| 3 | One concept origin | Exactly one document holds `authority: concept`. Every scene is citable as `SB-nn`. |
| 4 | One decision list | [`decision-register.md`](decision-register.md) holds every locked decision with a `D-nnn` and a named origin. |
| 5 | Enforcement, not intention | `scripts/validate_specs.py` runs in CI and fails the build on drift. |
| 6 | Honest conflicts | Every known contradiction is either resolved with a record, or listed open in §4 with both sides stated. |

**Definition of done for v0.2.5:** all six rows true, `Validate Specs` green on
`dev`, and no document claiming an authority the registry does not grant it.

## 2. The traceability chain

Every piece of work traces upward. A task that cannot name its decision is
unauthorised work — it is proposing something, and the proposal belongs at the
entitled tier first.

```
D-nnn  (decision-register.md — who decided, and why)
  └─▶ SB-nn  (concept-driver.md — which beat of the story it serves)
        └─▶ M1..M8  (specs/roadmap.md — which milestone proves it)
              └─▶ Jira issue  (the unit of work; keys are defined in docs/delivery-coordinates.md)
```

Not every task touches a scene — bridge and tooling work often traces
`D-nnn → M-n → Jira issue` with no `SB-nn`. That is fine and expected. What is never
fine is a task with no `D-nnn`.

**Task template** — each task carries:

`Title | Decision (D-nnn) | Scene (SB-nn or —) | Milestone | Acceptance criteria (machine-checkable) | Bridge UI-awareness risk? (Y/N)`

**Definition of done, project-wide.** A task is done when: its acceptance criteria
pass; no bridge UI-awareness was introduced (`D-005`, swap test); the change is
reflected upward in the correct document at the correct tier; and
`doc_set_version` is bumped across the set if a locked decision changed.

## 3. Stage plan

Rounds 1 to 3 are done. Round 4 is partly delivered: M7 and M8 shipped in Sprint 4.
M5 is not started. M6 has groundwork only — `GameState` tracks unlocks and the
server-room door already asks it — with no gate table and no map.

| Stage | Scope | Advance when |
|---|---|---|
| **Round 1 — Govern** ✅ v0.2.5 | Meta layer, schema, registry, validator, CI gate, conflict register | `Validate Specs` green; §1 all true |
| **Round 1b — Reconcile** ✅ v0.2.6 | Close §4.2–4.5: real agent count, `D-020` and `D-014` ratified, branching policy corrected | Six of seven conflicts RESOLVED |
| **Round 2 — Data (M3)** ✅ | `agents.json` generator over the submodule, colour cross-check against `D-017`, curation of upstream id collisions | 132 entries; `Validate Agent Data` green in CI |
| **Round 2b — Re-govern** ✅ v0.2.7 | Close §4.8: `PLATFORM-DECISIONS` created, eight origins moved, authority-to-originate check added to the validator | "Not yet authorised" empty; new check proven to fail on the unfixed tree |
| **Round 3 — Frontend (M1, M4)** ✅ v0.2.8 | Godot 4 project, the three autoloads, 2.5D navigation, proximity dialogue | Dialogue panel renders live from `AgentRegistry` for one department — Core, verified on screen and by `tests/smoke_test.tscn` |
| **Round 4 — Bridge (M5–M8)** | Synchronous WebSocket bridge, intent/result shape, wait-or-delegate, end-to-end | M8 demonstrable in-engine |

## 4. Open-conflict register

Per [`META-SPEC.md`](META-SPEC.md) §4, conflicts are recorded rather than silently
resolved. **Ten resolved, two open** as of v0.2.13 — §4.10 closed by amendment in
`PLZG-137`; §4.11 opened in `PLZG-232` and §4.12 in `PLZG-233`. Resolved entries are kept,
not deleted — the record of *how* a conflict was settled is what stops it reopening.

### 4.1 `ALIGNED-SPEC-025` §01.3 versus `STORYBOARD-W1` — **RESOLVED**

§01.3 invented a 14-scene spine that contradicts the real storyboard on Day 0, the
assistant's introduction, player configuration, and the coding lesson, and pulled a
deferred RA/QM department into the tutorial. Storyboard wins on the concept axis
(tier 1 beats tier 4). Full side-by-side in
[`concept-driver.md`](concept-driver.md) §4. `specs/aligned-spec-v0.2.5.md` was
made `authority: research`, `status: SUPERSEDED`, and has been exempt from governance
since `PLZG-232`.

### 4.2 Agent counts disagreed across four documents — **RESOLVED**

The submodule was initialised and counted on 2026-07-25. **141 agent files = 8 core
+ 133 subagents, spanning 133 distinct roles.** Verified identical at `acfb923`,
at `bcfe30c` (`10110TLGP/main`), and — after the pin moved on 2026-07-26 — at
**`b7ec149`**, the current pin. The bump was docs-only: `subagents/` and `agents/`
are byte-identical across `acfb923` and `b7ec149`.

Both numbers are correct and measure different things: `agents/*.md` (8) holds the
same eight roles as `subagents/core/` in Claude Code's runtime format rather than
the catalog format, so the files are distinct but the roles are not. The "137+"
that appeared in `README.md`, `CLAUDE.md`, and `AGENT-DIRECTORY` was wrong on both
counts.

Method, per-category figures, and the format comparison are in
[`../../docs/agent-directory.md`](../../docs/agent-directory.md) § Agent counts —
the taxonomy authority (`D-017`). Every other mention now derives from there.

**Follow-on, resolved in M3:** the core-eight "collision" was not one — upstream
v2.7.0 made `subagents/` PRIMARY and `agents/` a backward-compat shim, so the
generator reads `subagents/` only. The real collision was three cross-department
duplicate slugs that only the generator surfaced: 133 files, 130 distinct ids. One
removed as a genuine duplicate, two renamed. `data/agents.json` holds 132 entries.
Registered as `D-024`.

### 4.3 Layer 2 was described two different ways — **RESOLVED**

`README.md`, `CLAUDE.md`, and `docs/quick-reference.md` all name Layer 2 "the Godot
4 engine". `ALIGNED-SPEC-025` §00.4 deliberately reframes it as "**the current
frontend, which happens to be 2.5D Godot**", to leave room for CLI, web, and future
3D frontends without touching Layers 3–4.

This was not cosmetic: the reframing is what makes `D-005` and the swap test read
as architecture rather than aspiration. Ratified into `DESIGN-25D` in v0.2.6 as
**`D-020`**, carrying the frontend-swap matrix; `README.md`, `CLAUDE.md`, and
`docs/quick-reference.md` now describe Layer 2 as the current frontend.

### 4.4 `D-014` bridge formality was unauthorised — **RESOLVED**

"Conceptual boundary, no versioned API contract until post-M8" was proposed only by
a tier-4 document. Ratified into `DESIGN-25D` in v0.2.6 and flipped to `LOCKED`,
carrying its reversal threshold: a multi-frontend need arriving before v2.0 — a web
demo for fundraising, say — promotes the message shape to a versioned contract.
Nothing else does.

### 4.5 `branching-strategy.md` described a repo that does not exist — **RESOLVED**

[`../branching-strategy.md`](../branching-strategy.md) said "ClaudeForge"
throughout, linked to the upstream project's issue tracker, and required status
checks from `pr-into-dev.yml`, `dev-to-main.yml`, and `release.yml` — none of which
exist in `.github/workflows/`.

Rewritten in v0.2.6, **806 lines → 181**. The owner confirmed the document was
copied from the upstream fork intending to modify it, and that accuracy about this
repository matters more than anything the inherited text says — so the upstream
content was dropped rather than preserved and fenced.

What it said after that rewrite was checked against the repo as it stood: the real branch list (including the
long-lived `feature/TO-1-prototype-initialization` and its `scripts/` tree), `dev`
as the default branch, the actual CI jobs, the real submodule-bump procedure, and
an honest "no tags cut yet" release section. The branch-protection settings are
labelled as a setup to apply, not as current state, and carry the correct job names.
(Both have moved since: tags exist and the `dev` ruleset is live.
`specs/branching-strategy.md` is the current statement, not this entry.)
`status: DRAFT` → `ACTIVE`. A §9 provenance note records where the document came
from so the question does not get re-litigated.

[`../../CONTRIBUTING.md`](../../CONTRIBUTING.md) remains the operative everyday
guide.

### 4.6 `LICENSE` was Apache-2.0 while the docs said MIT — **RESOLVED**

Resolved in favour of the documentation and the upstream attribution:
[`../../LICENSE`](../../LICENSE) is now MIT, © 2026 Adam Schoen. Registered as
`D-018`.

### 4.7 Which submodule branch the project tracks — **RESOLVED**

**Half closed on 2026-07-26.** The pin was bumped `acfb923` → `b7ec149`, the new
head of `10110TLGP/dev` after upstream was merged into it, and the owner confirmed
that branch is the fork's default — as does `origin/HEAD`. Registered as **`D-021`**
in [`decision-register.md`](decision-register.md): **the gitlink tracks
`10110TLGP/dev`**. `CLAUDE.md` names the branch; the commit is the gitlink itself.

**Closed on 2026-07-26.** The owner confirmed `10110TLGP/main` is **reserved as the
fork's release branch** — dormant until the fork has a `release.yml` and tagged
GitHub releases, at which point it follows the same model as this repo: cut
`dev` → `main`, tag, back-sync `main` → `dev`. It is not abandoned and not a pin
target. Registered as **`D-022`**.

**One correction to the earlier entry.** This register previously described the two
branches as "diverged, needs reconciling". That overstated it. They diverge in
*history* only — one commit each side of merge-base `4b68050`, because each branch
merged the same upstream state by a different route (`bcfe30c` a direct merge,
`b7ec149` a PR merge). **Their trees are byte-identical**: both resolve to tree
`b7aee19`, and `git diff origin/10110TLGP/main origin/10110TLGP/dev` is empty.

That matters for the first release: `dev` → `main` will not fast-forward, but the
merge is content-free and cannot conflict. Nothing needs reconciling before then.

### 4.8 `PROJECT-OVERVIEW` originates decisions its authority forbids — **RESOLVED**

Tracked as [issue #11](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/issues/11),
which carries the three options in full.

Found while registering `D-023`. `README.md` declared `authority: derived`, and
[`META-SPEC.md`](META-SPEC.md) §2 says `derived` may decide "nothing new — sequences
and applies decisions made above it." But the register named `PROJECT-OVERVIEW` as
the origin of **eight** decisions: `D-003` (engine), `D-015` (bridge transport),
`D-016` (agent data layer), `D-018` (licence), `D-021` (submodule tracking branch),
`D-022` (fork's release branch), `D-023` (merge strategy), `D-024` (agent curation).
`D-024` acquired the same defect *after* this conflict was already open — which is
the argument for enforcing it in code rather than in prose.

**Closed on 2026-07-27, option (b), chosen by the owner.** The eight moved to
[`../../docs/designs/platform-decisions.md`](../../docs/designs/platform-decisions.md)
(`PLATFORM-DECISIONS`, tier 2, `authority: implementation`) — a document whose scope
test is "would this decision survive replacing the entire frontend?". It uses the
existing authority vocabulary, so no schema enum change and no new tier. `README.md`
loses its `decides:` list and goes back to being purely the reconciliation of the
two axes, which is what `META-SPEC` §2 already described it as.

Option (a) — a new `platform` authority — was the more precise fit and was rejected
on cost: schema enum, registry, validator, and constitution all change to express a
distinction that `implementation` already carries. Option (c) — softening `derived`
— was rejected because amending the rule to fit what already happened is the exact
failure the meta layer exists to prevent.

**No decision changed.** All eight were substantively correct and independently
evidenced before the move; what was wrong was the bookkeeping about who was entitled
to make them.

**The gap is now closed in code.** `scripts/validate_specs.py` gained
`check_decision_authority()`, which fails the build when a document declares
`decides:` without an authority listed in the schema's
`authority.x-may-originate`. Verified by running it against the unfixed tree first:
it named `README.md` and all eight ids. The permitted set is read from
`spec-frontmatter.schema.json` rather than restated in the script, so the gate
cannot drift from the contract.

### 4.9 `META-SPEC` originates an architecture decision — **RESOLVED**

Settled by the owner as **option (a)** on
[issue #18](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/issues/18)
in v0.2.9: `D-005` moves to `PLATFORM-DECISIONS`, and `META-SPEC` §5.1 is rewritten
to **cite** it rather than originate it. Tier 0 stays purely about documents; the
binding rule keeps working because §5.1 still states it. Same remedy as §4.8, one
tier up — and chosen for the same reason: the existing authority vocabulary already
had a right answer, so nothing new had to be invented.

The rule itself never changed. What changed is which document is entitled to make
it. That distinction is the whole point of the register.

Surfaced by writing the §4.8 validator check and asking what it deliberately does
not cover.

`D-005` (the bridge never knows the UI exists) **named** `META-SPEC` §5.1 as its
origin. But §2 of that same document says tier 0 originates "rules about documents.
**Never product decisions.**" `D-005` is an architecture constraint on the product. Same
shape as §4.8, one tier up.

The new check does not catch it, for two reasons worth stating rather than leaving
implicit: `META-SPEC.md` declares no `decides:` list, and `constitution` is in the
permitted set anyway. The gate asks whether an authority may originate *something*
— it cannot ask whether a particular decision falls inside that authority's subject
matter. No validator can.

Both sides have a case:

- `D-005` is genuinely load-bearing for how the doc set is read — the swap test is a
  review gate, which is rule-shaped, not product-shaped. Where it lives is arguably
  correct.
- Or it is an architecture decision that belongs in `PLATFORM-DECISIONS` alongside
  `D-015`, leaving `META-SPEC` §5.1 to *cite* it as a binding review rule rather than
  originate it. That reading keeps tier 0 clean.

**Resolution:** option (a). `D-005` now lives in
[`PLATFORM-DECISIONS`](../../docs/designs/platform-decisions.md), which is tier 2
`authority: implementation` and entitled to originate it. `META-SPEC` §5.1 cites it
and still binds agents to it. The option (b) reading — that the swap test is
review-shaped rather than product-shaped, so §2's wording was merely too absolute —
was considered and not taken: widening tier 0's licence to keep one decision in
place would have cost more than moving the decision.

Note what caught this. The §4.8 validator cannot see it, and no validator can: the
gate asks whether an authority may originate *something*, not whether a particular
decision falls inside that authority's subject matter. It was found by a human
asking what the new check deliberately could not cover. Worth repeating whenever a
gate ships — the question "what does this deliberately not catch?" is where the
next §4.9 lives.

### 4.10 The ladder has no home for delivery policy — **RESOLVED**

Raised 2026-07-30 by the independent PR reviewer against `SPRINT-2-CHARTER`
(`specs/sprint-2-charter.md`), rated CRITICAL, and **not resolved in that PR.**

The finding: the charter declares `authority: derived`, which is licensed to
originate nothing, while its content *does* fix things nothing else fixes — a WIP
limit of 3, retry and iteration budgets, a mandatory `acceptance.cmd` review gate,
a forecast blackout and the condition that lifts it. None of that is sourced from
its `derives_from`, and none is registered as a `D-nnn`.

The reviewer is right that this is the §4.8 / §4.9 shape. But neither available fix
is correct:

- **Register the decisions as `D-nnn` and raise the charter's authority.** The
  register is for decisions binding on the *product* — engine, transport, data
  layer, taxonomy. A WIP limit is not that. It binds how the team works this
  fortnight and should expire with the sprint; `D-nnn` entries do not expire.
- **Strip the policy out and cite it from elsewhere.** There is nowhere to cite.
  No tier owns "how delivery is run", which is precisely the gap.

**The gap:** the ladder models *what the product is* (tiers 1–2) and *what order it
gets built in* (tier 3), with no authority for *how the work is governed while it is
built*. `derived` is the closest available label and it is a poor fit — the charter
does not derive its budgets from anything, it sets them.

Recorded rather than papered over, per META-SPEC §4. **Until v0.2.11** the charter
stayed `derived` and carried no `decides:` — the conservative reading, which
understated its standing rather than claiming one it had not been granted.
**Resolving this needs a META-SPEC change, not a frontmatter edit**, and that is a
human call about the constitution rather than something to settle inside a sprint's
own charter. That call was made: see the resolution below.

Two candidate resolutions were recorded. **Candidate 1 was adopted as `D-028` in v0.2.10**, and taken up by both charters in v0.2.11; candidate 2 was not, for the reason given in the resolution above:

1. Add a `delivery` authority to the tier-3 vocabulary, licensed to originate
   time-boxed operational policy that expires with its artifact.
2. Add an expiring decision class (`P-nnn`, "policy") alongside `D-nnn`, so the
   register can carry sprint-scoped commitments without them becoming permanent.

**RESOLVED BY AMENDMENT, NOT BY CORRECTION.** `D-028` — registered in **v0.2.10** —
adopts candidate resolution 1: `delivery` joins the `authority` vocabulary, licensed at tier 3 to
originate time-boxed operational policy that expires with its artifact. Both sprint charters declare it as of **v0.2.11**, which is when this conflict
closes: the authority existed one release earlier, but nothing had taken it, so the
gap §4.10 describes was still open. `PLZG-137`.

**The reviewer was right, and the charter was not "fine all along."** That
distinction is the whole point of closing this as an amendment. The charter was
setting policy it had no licence to set; the ladder is what changed, and only then
did the charter become entitled. Recording it the other way round — as though the
finding had been a misreading — would erase a correct CRITICAL finding and teach
the next reviewer that raising this shape is noise.

**Retroactive effect, stated plainly because it is the useful part:** under
`delivery`, `SPRINT-2-CHARTER` is now entitled to have set its WIP limit, retry and
iteration budgets, review gate and forecast blackout. Those were the right calls
made without standing. Nothing about them changes; what changes is that the ladder
can now say so.

**Candidate 2 was not adopted.** `D-028`'s rationale records why: of the four
policies Sprint 2 named, only two were ever exercised — the budgets never bound at
one attempt per task, and WIP peaked at 1 against a limit of 3. Permanent ids and
expiry machinery for parameters that expire unexercised is a register of things
that did not happen. `delivery` reuses machinery that already exists: one enum
value, enforced by the same `x-may-originate` check that closed §4.8.

**The recurrence signal worked.** This section said the finding "should keep being
raised on every sprint charter, and that recurrence is the signal that the
constitution — not the charter — is what needs the edit." It was raised again in
Sprint 3, and the constitution is what was edited.

### 4.11 A retired charter is still the origin of rules in force — **OPEN**

Raised 2026-10-06 during Sprint 5 T3 (`PLZG-232`), which marked `SPRINT-2-CHARTER`
and `SPRINT-3-CHARTER` `HISTORICAL` by owner decision. Tracked as
[issue #269](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/issues/269).

`D-028` licenses the `delivery` authority to originate "time-boxed operational
policy that expires with its artifact". Two policies have outlived the sprint that
set them:

- **Sprint 2 §1, done-clauses (a) and (b).** `scripts/validate_delivery_coordinates.py`
  enforces them on every PR and cites the Sprint 2 charter as their definition.
  Clause (b) was amended there as recently as 2026-10-05 (`PLZG-239`), seven weeks
  after the sprint closed.
- **Sprint 3 §1.3, the forecast blackout.** The Sprint 4 and Sprint 5 charters each
  say it "carries forward".

So either the policies expired with their sprints and a CI job is enforcing a rule
nothing in force originates, or they did not expire and `D-028`'s "expires with its
artifact" does not describe them. Marking the charters `HISTORICAL` did not create
this; it made it visible.

**Not resolved here.** Both charters stay governed, so every citation still
resolves, and each carries a banner naming what is still enforced from it. Candidate
resolutions, for a human call:

1. Promote the two standing rules to a document that does not expire — a `D-nnn`
   for the delivery-coordinates gate, and a standing home for the forecast blackout
   — and let the charters be history in full.
2. Amend `D-028` to say a delivery policy holds until a later charter replaces it,
   which is how it has been treated in practice.

### 4.12 Two tier-2 documents count the orchestration commands differently — **OPEN**

Raised 2026-08-01 as
[issue #113](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/issues/113)
and never logged here; recorded 2026-10-06 during Sprint 5 T4 (`PLZG-233`).

- `PLATFORM-DECISIONS` `D-024`, mirrored in the decision register and quoted as the
  register's `weakest_claim`: "19 of the 24 orchestration commands reference agents
  by id, covering 26 of the 132."
- `AGENT-DIRECTORY`, the `D-017` authority for counts: "The 19 orchestration commands
  reference agents by id; 24 of 132 are referenced by at least one."

Same tier, different authorities, so the ladder does not pick a winner. A recount at
pin `b7ec149` during T4 matched **neither**: 18 command files naming 23 agents, or
20 naming 24 when each command's README is counted. Upstream's own README says 19
commands in total, ten of them orchestration. Neither document records how it
counted.

**Not resolved here.** Both documents now carry a note that the figure is disputed
and point at this entry. Resolving it needs one stated counting method, applied
once, and then both sentences and the `weakest_claim` quote changed together —
`D-024` is `LOCKED`, so that edit is the owner's.

### 4.13 `D-006` synchronous bridge versus shipped asynchronous domains — **RESOLVED**

Raised 2026-10-18 during independent review of
[PR #339](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/pull/339)
(`PLZG-281`). Tracked as
[issue #341](https://github.com/adamtasteslikegood/10110TasteslikegoodPlaza/issues/341).

**Former mismatch, recorded before the ruling:**

- `DESIGN-25D` specified a Python WebSocket bridge with synchronous execution and
  timeout protection. The decision register recorded `D-006`, "Bridge execution
  model — Synchronous, with timeout protection", as `LOCKED`, without an explicit
  conversation-only scope.
- The shipped domain path is asynchronous: `bridge/domain_session.py` schedules
  `_execute_query` with `asyncio.create_task`, and `bridge/server.py` routes
  domain queries to output callbacks. Domain results are pushed and buffered for
  later resume. `bridge/PROTOCOL.md` describes that current behavior; this is not
  a future implementation claim. Ordinary NPC conversations still await a model
  result with timeout protection.

This mismatch was recorded under `META-SPEC` §4 rather than treating shipped
runtime behavior as authority to amend a locked decision.

**Resolved by owner ruling, 2026-10-18 (doc set 0.2.15).** The owner approved the
written bridge-first design and M10 plan and explicitly confirmed the intended
scope: NPC calls are synchronous with timeout; domains execute asynchronously
with buffered results and existing turn/budget caps. `DESIGN-25D` now originates
scoped NPC guarantee `D-033`, superseding `D-006` whose original row remains in
the register. `PLATFORM-DECISIONS` separately authorizes domain execution as
`D-034`. `D-035` and `D-036` ratify the approved M10 settings and local archive/
diagnostic policies. The ACTIVE design retains `enforcement: intended`; no runtime
behavior, M10 completion or M11 completion is claimed by this resolution.
Issue #341's external update is controller-owned; this document records the
resolution without claiming that the GitHub issue has been closed.

### 4.14 Default NPC execution bypassed Claude Code — **RESOLVED**

Recorded and resolved by owner ruling, 2026-10-18 (doc set 0.2.16). The shipped
NPC conversation path and active operating descriptions used the low-level
`anthropic` SDK/Messages API, while the owner requires actual agents executing
through Claude Code via Claude Agent SDK. Prior direct-API recall smoke proves
that path only; it cannot establish Claude Code execution.

The owner's latest clarification explicitly preserves useful Messages API code as
an opt-in conversation mode authenticated only with an API key. `PLATFORM-DECISIONS`
originates `D-037`: default Claude Code/Agent SDK, explicitly selected API-key-only
Messages API compatibility, no credential-based selection or automatic fallback,
and no OAuth/setup-token credentials on direct API calls. This is an already
resolved owner ruling, not an open approval request or unilateral reconciliation.
`D-033` and `D-034` remain locked with their existing execution timing/domain scope;
`D-006` and `D-030` remain superseded. The owner retains merge and waived ticket
creation for this correction. The runtime correction and operating-document
refresh are implemented; [Quick start](../../QUICKSTART.md) records the separately
observed cloud SDK recall run and its limits. The ruling itself is not execution
proof; M11 desktop acceptance, M12 completion and closure of issue #341 are not
claimed here.

### 4.15 Working characters versus extras — **RESOLVED**

The earlier D-033/M12 wording put all NPC dialogue on synchronous tools-disabled
conversation and D-038 used one project-global worktree. The owner clarified
that catalog characters work in their canonical department domains through NPC
dialogue; synchronous conversation serves extras outside the catalog. Department
worktrees share one project-scoped memory set. Game/work context and a guarded
owner-controlled permission switch complete that correction.

**Owner resolution, 2026-10-22:** the revised
[M12 character/domain amendment](../../docs/superpowers/specs/2026-10-22-m12-character-domain-amendment.md)
at `eadb0b4` was approved with “ok, build it”. Doc set 0.2.18 ratifies it in
DESIGN-25D D-033, PLATFORM-DECISIONS D-034/D-038 and the original M12 specification;
D-006 stays superseded and D-039 stays project-scoped. The registered
[plan](../../docs/superpowers/plans/2026-10-22-m12-character-domains.md) implements
that approved scope under PLZG-289. Minimal department provisioning is M12;
M14 retains broader parallel execution/isolation, M13 richer local persistence,
and M15 hosted durability. M6 Engineering access additionally requires execution
support while preserving earned unlocks and SB-08/SB-09 order. No runtime delivery,
second playable department, concurrency or new acceptance is claimed here.

### 4.16 The owner's direction of 2026-12-06 versus the registered scope — **OPEN, partly ruled**

Raised 2026-12-06 (`PLZG-320`). Entries §4.13–§4.15 were added after the count
at the top of this section was last edited; this entry does not correct that
count, and three conflicts are open with this one.

On 2026-12-06 the owner described where the project is going: departments as
standing agent teams, a shared tracking spine across this repository, pr-gate
and td2do, ceremonies as real workflows, and a first dedicated domain that
changes the office itself. It is recorded as goals `G-01`–`G-10` in
[`OPERATING-COMPANY-DIRECTION`](../../docs/designs/2026-12-06-operating-company-direction.md)
(`DRAFT`).

**Both sides, stated fairly.**

- The direction is the owner's, given directly. Under `CLAUDE.md` "know whose
  rule it is", owner direction binds and an agent's written suggestion does
  not.
- The governed set is also the owner's, ratified decision by decision, and
  `META-SPEC` §3 says a decision is made at the entitled tier first and only
  then executed. A message in a session is not yet a storyboard act, a `D-nnn`
  or a taxonomy row. Parts of the direction also touch rules made deliberately:
  one project per session (`D-038`), one agent data source (`D-016`), one
  runtime (`D-037`), earned unlocks (`D-009`), the protected storyboard
  (`META-SPEC` §5.3).

The full list of documents that differ, with the kind of change each would
need, is §4 of the direction document. The questions that would settle it are
in [`OC-DECISION-REVIEW`](../operating-company-decision-review.md).

**Ruled so far, doc set 0.2.19 (2026-12-06).** The owner answered five of the
review's questions and the answers are written into the entitled documents:
`D-040` (the unlock mechanic restated, superseding `D-009`), `D-041` (the app
is the IDE; the game is the last stage), `D-042` (the office designer and its
boundary, amending `D-038`), `D-043` (work closes on its gates) and `D-044`
(the td2do ledger as tracker of record, not yet in effect). `D-008` and `D-019`
are `DEFERRED` to the repackaging stage.

**Still open.** Taxonomy and skills (`D-017`, `D-016`), models (`D-037`),
meetings (`D-033`/`D-034`), the bridge contract (`D-014`), a home for standing
delivery rules (§4.11), and the roadmap of record, which still ends at M15.
This entry closes when those are ruled and `ROADMAP` is replaced or amended.

## 5. Exit criteria to v1.0.0

`1.0.0` is cut when **M8 is demonstrable in-engine** — a player question travels
through the bridge to a real Claude invocation of that agent and the response
renders in the dialogue panel. That is the doc set's `1.0.0` trigger; the application's
`v0.1.x` tags are a separate axis (`CHANGELOG.md`). **M8 shipped in Sprint 4 and the
cut has not been made** — the set is still `0.2.16`. Making it is the owner's call.

Between here and there, each round closes with the same check: the register has no
conflict that has been open longer than the round that discovered it.

*Doc set version: 0.2.19 · Last updated: December 2026*
