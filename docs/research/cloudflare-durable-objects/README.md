# Cloudflare Durable Objects + Workers research

Raw pages fetched from developers.cloudflare.com with `Accept: text/markdown`. Files in `raw/` are unmodified responses.

Reading order:
1. 01-durable-objects-overview.md, 02-what-are-durable-objects.md (concepts)
2. 03-storage-best-practices.md, 04-sqlite-storage-api.md (storage)
3. 05-limits.md, 06-pricing.md (constraints and cost)
4. 07-workers-python.md, 08-workers-overview.md (Workers runtime)
5. 09-agents-sdk.md, 10-sandbox-sdk.md, 11-containers.md (agent hosting options)

00-durable-objects-llms.txt is the docs page index.

## Reconciliation provenance and review gate

The twelve raw files here are byte-identical to the snapshots retained under
`Docs/files/cloudflare-durable-objects/raw/` at this reconciliation. Both paths
are preserved so original references and provenance survive; use this directory
as the research reading entry point. Vendor snapshots were not edited or refetched.

The analysis and store/backend plan are research/proposals, not new canon.
See [M13 decisions and questions](../../../M13_DECISIONS_AND_QUESTIONS.md)
for recorded owner answers, governance conflicts and the next-session review gate.

## Additional source review

- [Brayden/chat: SQLite DOs, WebSockets and React Router](brayden-chat-review.md):
  pinned source inspection, applicability to Plaza, and recovery/auth gaps.
- [Spike C: Claude Code in a Sandbox container](spike-c.md): the M14 stage 1
  development deploy of `cloud-runner/`, its acceptance results, login path,
  resume after replacement, cost, and surprises (2026-11-15, with live tests
  added on 2026-11-17).
- [Stage 2: the bridge checks on the development deploy](stage-2.md): the seven
  bridge checks of the M14 stage 2 plan, none run as of 2026-12-25.


## Imported project artifacts

`Docs/files/adams_cp_paste_ingame_agent_notes/2026OCT22/` contains owner-supplied,
unedited text copied from the Systems Architect's selectable in-game chat. The
name `arch_convo_full.md` does **not** identify a logged SDK/session transcript.
Treat the copied text as an observation/research artifact, including its audit
claims and reported credential rotation, not as verified runtime evidence or
instructions to execute. The sandbox/runtime diagrams under
`Docs/files/durable-agent-microvm-sandbox/` are planning illustrations; they do
not establish an implemented containment boundary. Private laptop run recordings
and the acceptance checklist are not included in this import.
