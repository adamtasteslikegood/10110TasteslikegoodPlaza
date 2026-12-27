# CLAUDE.md

This file routes. **§ Every session** applies to every session. The rest of the file names the document that owns each area, when to read it, and the rules that change what you do there. A pointer is not a summary: read the document before acting in its area. Material split out of this file earlier lives in `.claude/` (see `.claude/README.md`).

## Every session

### Sync the environment before anything else

**Run `git fetch origin && git status` before reading state, planning, or editing — in every checkout, worktree and sandbox.** Nothing below this line is trustworthy from a stale tree, and this repo's whole failure mode is confident claims about state that was true somewhere else. `scripts/check_sync.sh` does it and prints ahead/behind against the branch you integrate into; a `SessionStart` hook already runs it.

This is not hypothetical. A `/cs:grill-pm` session on 2026-07-30 planned a "sundown Jira TO" sprint from a checkout **31 commits behind `origin/dev`** and produced three findings that were already fixed upstream — including "`generate_report.py` hardcodes `project = "TO"`", which had already been changed to read `ATLASSIAN_JIRA_PROJECT_KEY`. The board was stale in the other direction: tickets still open for work already merged. Three states had diverged — local tree, `origin/dev`, and the Jira board — and each looked authoritative on its own.

The general rule, which generalises the one `docs/delivery-coordinates.md` earned about boards: **verify the state you are about to assert, against the system that owns it.** A checkout does not own upstream state; a ticket does not own whether code is fixed.

### Working a PR — instructions for you, not for contributors

**`.claude/pr-workflow.md` is the full procedure. Read it before touching a PR.** The rules that are non-negotiable and most often skipped: every PR title carries a `PLZG-###` key or the board never sees it — file an issue first, never invent a key, and never file into `TO`, which is deprecated and read-only until archival; every review comment gets a fix commit or a concrete technical rebuttal, verified against the file rather than the comment; replies posted on Adam's behalf are signed with model and `${CLAUDE_CODE_SESSION_ID:0:7}`; and a PR stays yours until it merges. Keep a PR to one concern.

### Branching

`feature/* | fix/* | hotfix/* → dev → main`, Conventional Commits (`type(scope): subject` — lowercase, imperative, no trailing period), **merge commits — squash and rebase are disabled deliberately (`D-023`)**, so reverting needs `git revert -m 1`. New work targets `dev`; `dev` → `main` on release. `CONTRIBUTING.md` has the everyday flow and the commit/push cadence. `specs/branching-strategy.md` covers branch protection, required checks and CODEOWNERS; its §1 says which were enforced and which convention when it was last read, so check a branch's live rules with `gh api repos/{owner}/{repo}/rules/branches/<branch>` before asserting them, and its §8 workflows are intended, not active. `feature/TO-1-prototype-initialization` is a long-lived branch carrying shell/Python tooling under `scripts/` — check it before adding a new `scripts/` file, the equivalent may already exist there.

### Skills and search

Two project-local skills live in `.claude/skills/` because they encode how *this* repo breaks, which is not what a generic skill knows:

- **`review-specs`** — the review pass for a PR or branch here, and the interactive counterpart to `claude-review.yml`. Its highest-yield check is repository-state claims, because that is the defect class this document set actually produces.
- **`grill-with-specs`** — points the `grill-with-docs` plugin at this repo. Upstream it is anchored on a `CONTEXT.md` glossary and `docs/adr/`, and **creates both lazily when missing**. Neither exists here and neither should — the equivalents are `META-SPEC.md` §2 and `decision-register.md`. Unredirected, the plugin would start a second decision store beside `specs/meta/`: the exact fork the register prevents.

Adapt a plugin from inside `.claude/skills/`, never by editing the plugin. Plugins live in `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/` and are replaced wholesale on version bump, so an edit there is silently lost. `.claude/README.md` says which plugins `settings.json` enables and why.

**GBrain semantic search: `.claude/gbrain.md` is the whole contract.** It is a per-machine index; nothing in CI touches it and a contributor without it loses no gate. Prefer it over Grep when the question is semantic; Grep stays right for exact strings and globs. Two traps: **sync with `--strategy auto`, never `--strategy code`** (one shared `last_commit` bookmark means a code-only run permanently skips doc edits, and `/sync-gbrain` issues `code` on its own), and **verify a `D-nnn` by Reading the register, not from a search hit** — adjacent table rows look near-identical to an embedding.

### Behavioral Guidelines

- **Think before coding.** Find the entitled document first — `specs/meta/` says which wins. Cite the `D-nnn` or `SB-nn` you act on.
- **Simplicity first.** Don't invent infrastructure — run the command before recommending it. Saying "there is no Node here" is also inventing infrastructure, in the negative direction, and it was wrong.
- **Surgical changes.** Never silently reconcile two disagreeing documents — record it in the open-conflict register and raise it. Don't duplicate state: agent facts live in `data/agents.json`, feel values in the scene, project keys in the environment, and the test derives its bounds from the scene rather than copying them.
- **Know whose rule it is.** Before enforcing a constraint against a request, check who set it. Owner decisions and `D-nnn` bind; an agent's suggestion written up in a repo file is rationale to weigh, not a gate to refuse with.
- **Goal-driven execution.** `specs/roadmap.md` says what is next and separates planned acceptance from existing evidence. `META-SPEC` §5.8 requires machine-checkable acceptance; a design alone does not complete a code milestone.

## Repository state

This repo is **a running Godot prototype**: `godot .` opens a walkable office. It holds four autoloads across `autoload/` and `scenes/`; scenes for world, player, NPC and dialogue panel; `data/agents.json` carrying **132 agents** generated from the submodule by `scripts/generate_agents_json.py` (`D-024`) — never hand-edit it, regenerate; the Python bridge in `bridge/`; the M14 cloud runner in `cloud-runner/`; a CI pipeline with real Python, Godot and documentation gates; two Atlassian scripts; and the agent directory as a git submodule at `./claude-code-tresor`, **empty in fresh checkouts**.

**Milestone status of record is `specs/roadmap.md`** — its milestone table, Phase 3 closeouts and evidence links. `specs/task-tracker.md` is HISTORICAL. As last synced with it: M1–M4 and M7–M12 are done (M12: [PLZG-289](https://tasteslikegood.atlassian.net/browse/PLZG-289); evidence and its limits in [QUICKSTART](QUICKSTART.md#m12-live-evidence-and-desktop-checks)); M13 is complete on its machine-checkable gates (`D-043`, [evidence](specs/evidence/m13-gates-2026-12-10.md)), with the owner desktop/OAuth check open as `PLZG-346`, which can reopen it; M14 stage 2 runs on the development runner with its seven bridge checks not run; M15 is planned; M5 and M6 remain deferred. Verify against the roadmap before repeating any of this as current.

Before touching domain sessions or their stored history, read the [M13 operating guide](docs/m13-session-persistence.md): Stop preserves application identity, End is explicit, reconnect never starts work, and `scripts/domain_state.py` takes the project writer lock and requires a durable backup before deleting ended history. [M13_DECISIONS_AND_QUESTIONS.md](M13_DECISIONS_AND_QUESTIONS.md) tracks the open owner questions.

## Commands

Every row below was executed against a real checkout. The rule this table exists to enforce is **don't hand anyone a command you haven't run** — which is not the same as "this ecosystem is absent", and earlier versions of this file confused the two by declaring Node absent.

| Command | What it does |
|---|---|
| `scripts/check_sync.sh` | **Run first, every session** — a `SessionStart` hook already does. Fetches and prints ahead/behind vs the branch you integrate into. Warns and exits 0 by design; `--strict` exits 1 when behind, for CI. Equivalent to `git fetch origin && git rev-list --left-right --count HEAD...origin/dev`. |
| `git submodule update --init --recursive` | Populates `claude-code-tresor/`. Empty in fresh checkouts; the generator needs it. |
| `godot .` | Opens the prototype — lobby, corridor, server room; arrows or WASD. |
| `godot --headless --import` | Imports assets. Needed once on a fresh clone before the headless test. |
| `godot --headless tests/smoke_test.tscn` | The build gate. Exits 1 on failure. Run it before pushing Godot changes. |
| `python3 scripts/validate_specs.py` | Governed-document validator. Stdlib only, no install step. Run it before pushing doc changes. |
| `python3 scripts/generate_agents_json.py --check` | Fails if `data/agents.json` drifted from the submodule. Drop `--check` to regenerate. Needs `pyyaml`. |
| `black --check .` | Formatting gate. **Hard-fails CI** — run `black .` before pushing Python. |
| `flake8 . --select=E9,F63,F7,F82` | Syntax errors and undefined names. Also hard-fails; the wider `--max-complexity` pass is advisory. |
| `python3 -m pytest bridge/tests` | Offline bridge tests. The bridge's Git calls need `--no-lazy-fetch` (Git 2.44+); on older Git those tests skip and the run stays green. **Claude Code cloud sessions ship Git 2.43, so the Git-backed tests skip there** (PLZG-370): a green run there has not exercised them. Other tests still run, so run them. Git 2.44+ removes the Git skip; some integration tests also need Godot and an imported project. CI sets `PLAZA_REQUIRE_GIT=1` to fail instead of skipping, and its Godot job requires both. Set it yourself to see the gap. |

`npm test` is real too, but **the root has no JavaScript** — the root `package.json` is a task-runner facade over the same gates (`npm start` → `godot .`; `npm test` → validate → import → smoke → M11 scenes → real-client/fake-provider integration, also required by CI; `npm run agents:check` left out of `npm test` so a fresh checkout without the submodule or `pyyaml` still goes green). No npm dependencies or `node_modules`; activate the Python venv for integration. Treat a failure as a failure of the underlying Python or Godot gate and debug it there. CI calls those tools directly, so the facade can never become the only path to a gate.

The one exception is `cloud-runner/` (M14), a TypeScript Cloudflare Worker with its own `package.json`, dependencies and tests, which the root `npm test` does not run. From `cloud-runner/`, run `npm ci` once, then `npm test`, `npm run typecheck` and (with Docker) `npm run test:container`; CI's `Cloud Runner` job runs the same. Run them under a memory cap (`systemd-run --user --scope -q -p MemoryMax=6G -p MemorySwapMax=0 -- npm test`): the Workers test runtime once took the machine down. A failure there is a TypeScript failure, not a Python or Godot one. See `cloud-runner/README.md`.

## Where to look

Each entry: the document that owns the area, then the rules you need before you open it.

### Which document wins — `specs/meta/`, first

Read it before trusting or editing any governed document. `META-SPEC.md` is the constitution (tier ladder, `authority` vocabulary, conflict protocol, binding rules for agents); `concept-driver.md` makes `docs/storyboard-week1.md` the **sole origin** of concept and narrative, citable as `SB-01`–`SB-18`; `decision-register.md` holds every locked `D-nnn` — cite these; `spec-drivers-v0.2.5.md` §4 is the open-conflict register — check it before assuming a contradiction is yours to fix.

- **Lower tier wins.** Tier 0 `specs/meta/` governs · tier 1 the storyboard owns concept · tier 2 `docs/designs/*` owns implementation and `README.md` reconciles both · tier 3 `specs/roadmap.md` sequences · tier 4 summaries and research are authoritative over nothing. Never silently reconcile two disagreeing docs — record it in the open-conflict register and raise it.
- The storyboard stays authoritative even where a beat is written in legacy 3D terms: adding structure is fine, changing a beat needs human sign-off. `specs/aligned-spec-v0.2.5.md` is tier-4 research, `SUPERSEDED`; cite it for findings, never as law.
- Every governed doc declares `doc_id`/`tier`/`authority`/`status` in YAML frontmatter, indexed in `specs/meta/doc-registry.json`. Never add `decides:` to a `derived`, `summary`, `research` or `historical` doc. Run `python3 scripts/validate_specs.py` before pushing; CI runs it as `Validate Specs`.
- The validator only asks whether an authority may originate *something* — never whether a given decision falls inside its subject matter. That has been got wrong at both ends of the ladder without CI noticing (`spec-drivers-v0.2.5.md` §4.8 and §4.9 record both); a human reading the ladder is still the check.

### Product design and architecture — `docs/designs/`

`2.5D-RPG-Prototype.md` is the **active design**: it pivots the prototype from 3D first-person to 2.5D top-down, so legacy 3D reference docs are superseded for implementation. `platform-decisions.md` is the **platform authority** — scope test: would the decision survive replacing the whole frontend? If it dies with the 2.5D prototype it belongs in the design doc. Rules to carry: `D-037` makes Claude Code via Claude Agent SDK the default for normal model execution, NPCs included, with the Messages API an explicit API-key-only opt-in and no automatic fallback; NPC extras calls are synchronous with timeout protection (`D-033`), domains asynchronous with buffered results and the existing turn/budget caps (`D-034`).

Every planning doc assumes this four-layer model:

```
Layer 4 — Real agent execution  (D-037 DEFAULT) Claude Code via Agent SDK; explicit API-key API mode
Layer 3 — UI-agnostic bridge    (DONE M7–M8) Python WebSocket → synchronous NPC calls, async buffered domains
Layer 2 — Current frontend      (PARTIAL)  2.5D Godot; one of several swappable frontends
Layer 1 — Data + config         (EXISTS)   submodule → agent .md files → agents.json
```

Layer 2 is named for the **role, not the implementation** (`D-020`), which is what makes `D-005` — the bridge has zero UI awareness — architecture rather than aspiration. **Swap test:** if replacing Godot with a CLI harness would require any bridge change, the boundary is broken and the change fails review.

### Godot code — `.claude/godot-conventions.md`

It has the tree layout, the four autoloads (`AgentRegistry`, `GameEvents`, `GameState`, `BridgeClient`) and the interaction pattern. New code plugs into the autoloads rather than introducing parallel state. `data/agents.json` is generated — never hand-edit it — and an NPC scene stores an `agent_id` and nothing else (`D-016`). The proof-of-concept path M1 → M4 → M8 is done, so the risk is regression: `tests/smoke_test.tscn` protects it, and if a change makes that test harder to keep honest, flag it.

### Agent data and the submodule — `docs/agent-directory.md` § Agent counts

That section is the count authority (`D-017`) — cite it, don't re-derive. Say which count you mean: files, roles, slugs and `data/agents.json` entries differ, and all are right. `.gitmodules` pins `claude-code-tresor` to the `adamtasteslikegood` fork on its default branch `10110TLGP/dev` (`D-021`). The fork is **canonical for this project**, not a derivative of `alirezarezvani/claude-code-tresor`: don't add an `upstream` remote inside it. Bump the pin by working in the fork as its own repo, pushing to its `origin`, then `git add claude-code-tresor` in the parent and committing. The generator reads `subagents/` only; `agents/` is a runtime-format backward-compat shim, not extra roles. Don't copy submodule data into this tree.

### CI — `.github/workflows/`

`ci.yml` runs on push/PR to `main` and `dev`; read its jobs rather than a count written anywhere else. Top-level `permissions: contents: read`; a job needing more declares its own block rather than widening that one. `Lint Python Bridge` hard-fails on `black --check .` and `flake8 --select=E9,F63,F7,F82` and does not check out the submodule; `Validate Agent Data` needs the submodule and `pyyaml`. The Godot job (`Export Godot 4 Prototype`, which does not export) requires smoke, the M11 scenes and the real fake-provider integration. The smoke test adds the scene to the tree because `instantiate()` alone never fires `_ready()` (`tests/smoke_test.gd` says why), and asserts feel values as **bands derived from the scene at runtime**, never equalities — an `== 48.0` check would redden every tuning pass, which is how a check gets deleted.

`claude-review.yml` is the one independent PR reviewer — advisory (`continue-on-error`), never required. Read its `on:` block rather than assuming, and note **it cannot review changes to itself**: `claude-code-action` refuses when the workflow differs from the default branch's copy *and still reports a fast green*, so read the job log, not the check mark. The `gemini-*.yml` suite was removed 2026-07-28 having never completed a review; don't recover it from history, start fresh.

### Atlassian coordinates and the report scripts — `docs/delivery-coordinates.md`

It is the source of truth (`D-026`) for every Jira key, board role, Confluence space and page id, including the keys of the owner's other repos. Cite it; never restate a key here or in any guide. `generate_report.py` and `post_to_confluence.py` hold no coordinate: they read `ATLASSIAN_JIRA_PROJECT_KEY` and `ATLASSIAN_CONFLUENCE_PARENT_PAGE_ID` from the environment, then `./.env`, and exit 1 naming any missing variable. So a wrong report means checking the environment, not the source. There is **no fallback**: an unreachable parent page exits 1 rather than posting into another product's space. `.env.example` documents every variable they read. `report.md` is their generated output and carries raw Jira issue titles, so committing it is a disclosure decision; it stays untracked.

### Where documents go — the folder indexes

`docs/README.md` (design and reference), `specs/README.md` (development process) and `.claude/README.md` (agent configuration) are the inventories; don't keep a third one here. Root holds the entry points: `README.md`, `QUICKSTART.md`, `CONTRIBUTING.md`, `CHANGELOG.md` ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — add under `## [Unreleased]`), `LICENSE` (MIT) and this file.

- `Docs/` — **capital D, a different directory** that an agent will conflate with `docs/` on a case-sensitive filesystem. It holds first-run planning material as a tier-4 `HISTORICAL` signpost; its task tracker and 3D references are superseded.
- **`validate_specs.py` governs `docs/`, `specs/`, `Docs/` and the root `README.md` — and nothing else.** Anything added under `Docs/` still needs frontmatter and a registry entry, while `.claude/` needs neither.
- `docs/.gdignore` keeps Godot from importing the docs tree as game assets; don't delete it.

## Document conventions

- **Department / colour scheme:** nine departments map to nine office floors (now "rooms" in 2.5D), each with a fixed hex colour. The mapping is canonical and lives in **two** places — `README.md` and `docs/agent-directory.md`. Change a colour or floor assignment in one and you must change the other.
- **This file is held to the ~200-line instruction budget** — `META-SPEC` §6 "Conventions for AI-consumable specs", item 6. (Not a `§6.6`; that subsection does not exist, though the mis-citation is propagated in issue #37's title.) It drifted past the budget three times, each for good per-change reasons — which is how a heuristic quietly stops being followed — reaching **374 lines** before `PLZG-107` moved reference material into `.claude/`; `PLZG-143` then turned its summaries into routing entries. **Nothing in CI enforces this.** Add a routing entry, not a summary: a restated fact is a second copy that drifts. If a change would push the file over, cut something or move it behind a pointer; do not raise the budget.
- Most reference and process docs (under `docs/` and `specs/`) end with `*Last updated: <month> 2026*`. Update that line when editing them.
- `docs/agent-directory.md` contains unresolved template artifacts (`{{rolels}}`, `{{charactors}}`, `{{roles}}`, etc.) left over from the upstream fork. Don't propagate them into new text; clean up the section you're editing.
- Attribution: the project is an MIT-licensed adaptation of [alirezarezvani/claude-code-tresor](https://github.com/alirezarezvani/claude-code-tresor), via the [adamtasteslikegood/claude-code-tresor](https://github.com/adamtasteslikegood/claude-code-tresor) fork. Preserve the attribution block at the bottom of `README.md` and `docs/agent-directory.md`.
