# Stage 2: the bridge checks on the development deploy (M14, PLZG-311)

**Research evidence**, not a product decision. This is the record that Task 11 of the
[stage 2 plan](../../superpowers/plans/2026-11-19-m14-cloudflare-runner-stage2.md) names for its seven bridge
checks. As of 2026-12-25, **none of the seven has run**.

The runner's side of Task 11 (the redeploy from `dev`, the runner's own acceptance suite, the redeploy check and
the way out of a 412) is recorded in
[m14-stage2-redeploy-acceptance-2026-12-10.json](../../../specs/evidence/m14-stage2-redeploy-acceptance-2026-12-10.json).
That file owns those results, and they are not repeated here.

## The seven checks

The plan has each check's full text. The middle column only names it.

| Check | What it covers | Result |
|---|---|---|
| 1 | Start `core` in the cloud: `runs_on`, the workspace branch on GitHub, the relay claim | NOT RUN |
| 2 | One Run that makes a commit: the worktree's `HEAD`, the runner's pushed commit, the relay checkpoint | NOT RUN |
| 3 | Two cloud departments and one local department mid-Run at the same moment | NOT RUN |
| 4 | Recall after Stop and Start with no recap; no recall after End, with the recap | NOT RUN |
| 5 | The bridge killed mid-Run: `cloud_run_active`, `cloud_switch_refused`, the worktree at the pushed commit | NOT RUN |
| 6 | `core` set back to local: Start and a Run from the cloud's last commit, no `runs_on` | NOT RUN |
| 7 | A worktree and GitHub that diverge: `cloud_sync_failed`, both commits kept | NOT RUN |

## Why none ran

The evidence file gives the same three reasons for all seven, under `bridge_checks_task_11`, for the run of
2026-12-10:

- every model call through the gateway was refused for credit;
- the machine that did the redeploy has no push access to the test repository, which the bridge's git sync needs;
- it has no relay credentials (`PR_GATE_RELAY_*`) for the relay claims the checks expect.

The credit was topped up before the rerun of 2026-12-11. That rerun covered the runner only and records the seven
bridge checks as still not run, with no new reason.

No bridge check produced output, so there is nothing here to count secrets in, and no model cost belongs to these
checks. When they run, each check's output goes in this file, with secrets counted and not shown, as the plan says.
