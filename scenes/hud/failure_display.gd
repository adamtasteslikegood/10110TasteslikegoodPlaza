extends RefCounted

## Readable fixed causes. Provider reason strings and structured internals are
## never used as ordinary UI text; the partial assistant answer stays separate.
static func department_status(character: Dictionary) -> String:
	var stage: Variant = character.get("workspace", {}).get("stage")
	return stage if stage in ["unprepared", "migration_pending", "preparing", "initializing", "ready", "failed"] else "unknown"

## Project bootstrap and Chief setup failures. Prepare this project retries a
## failed project without a restart: a committed repository retries bootstrap
## with no review, and the Chief reviews only a directory without commits.
const PROJECT_FAILURES := {
	"workspace_invalid": "the project could not be used or prepared. If this appeared at startup, the configured path is not a usable Git checkout (for example Git older than 2.44, a bare repository, a subdirectory of another repository, a repository owned by another user, or an unreadable directory); the Chief Architect cannot repair an existing repository, so run the \"Setup: failed\" checks in QUICKSTART and fix the cause, then retry with Prepare this project at the Chief Architect if it is offered, or restart the bridge. Existing files were preserved.",
	"memory_unavailable": "project notes in the repository's plaza/session-memory folder could not be read, created or saved. Check that the repository's .git directory is writable and has free space; if it does, an existing note file may be damaged, so follow the project-notes recovery steps in QUICKSTART. Then retry with Prepare this project at the Chief Architect if it is offered, or restart the bridge.",
	"memory_capacity": "project notes reached their storage limit. Have the operator inspect the repository's plaza/session-memory folder, then retry with Prepare this project at the Chief Architect if it is offered, or restart the bridge.",
	"memory_deadline": "project notes could not be created within the storage time limit, usually a slow disk on the first run. Retry with Prepare this project at the Chief Architect if it is offered, or restart the bridge; if it repeats, run the \"Setup: failed\" checks in QUICKSTART.",
	"state_store_uncertain": "a recovery write could not be confirmed. Preserve the files and have the operator inspect the original project. Then use Prepare this project at the Chief Architect if offered, so the bridge can check the saved revision under the same writer lock.",
	"timeout": "setup did not finish in time. Existing files were preserved. Ask the Chief Architect again with Prepare this project.",
	"repository_setup_denied": "the Chief Architect declined setup. Existing files were preserved. Ask the Chief Architect again with Prepare this project, or change the project first.",
	"repository_approval_invalid": "the Chief Architect review could not be used. Existing files were preserved. Ask the Chief Architect again with Prepare this project.",
	"repository_review_failed": "the Chief Architect review could not run, usually a model sign-in or provider failure; the project directory is not at fault. Existing files were preserved. Check the bridge's model sign-in, then ask the Chief Architect again with Prepare this project.",
	"repository_setup_invalid": "the Chief Architect could not initialize this project. Existing files were preserved. If it has no commits, the setup proposal could not be used, most often because it is too large: narrow what would be seeded with the project's .gitignore, then ask the Chief Architect again with Prepare this project. If the project gained its first commit after the bridge started there is nothing to initialize: ask again with Prepare this project, which sets up a project that has commits without a review.",
}

## A reason is shown only as a bridge code; anything else is never echoed.
static func reason_code(value: Variant) -> String:
	if not value is String: return "unknown"
	var pattern := RegEx.create_from_string("^[a-z][a-z0-9_]{0,63}\\z")
	return value if pattern.search(value) != null else "unknown"

## One HUD line. A failed setup names its code, and memory that was never
## loaded is not reported as a memory fault unless the failure was in memory.
static func setup_status(project: Dictionary) -> String:
	var stage: Variant = project.get("stage", "unknown")
	var memory: Dictionary = project.get("memory", {})
	var memory_status: Variant = memory.get("status", "unavailable")
	if stage != "failed": return "Setup: %s · Memory: %s" % [stage, memory_status]
	var code := reason_code(project.get("reason"))
	if memory_status == "unavailable" and memory.get("error_type") == null and not code.begins_with("memory_"): memory_status = "not loaded"
	return "Setup: failed (%s) · Memory: %s" % [code, memory_status]

static func project_failure(project: Dictionary) -> String:
	var code := reason_code(project.get("reason"))
	var fallback := "the bridge could not finish project setup. Run the \"Setup: failed\" checks in QUICKSTART, fix the cause, then restart the bridge."
	if code.begins_with("state_store_"):
		fallback = "stored history could not be recovered. Preserve the files and have the operator check the original project and revision. After recovery, use Prepare this project at the Chief Architect if offered."
	return "Project setup failed (%s): %s" % [code, PROJECT_FAILURES.get(code, fallback)]

## Observation-only guidance. Project setup and department readiness are
## separate; reason codes select fixed prose, never arbitrary service messages.
static func readiness(project: Dictionary, character: Dictionary) -> String:
	var stage: Variant = project.get("stage")
	if stage == "unconfigured": return "Project is not configured. Configure a project path, then ask the Chief Architect to review setup; Refresh status."
	if stage == "needs_architect": return "Project needs Chief Architect review. Ask the Chief Architect to review the configured project, then Refresh status."
	if stage == "reviewing": return "Project review is in progress. Wait for the Chief Architect decision, then Refresh status."
	if stage == "failed": return project_failure(project)
	var department: Dictionary = character.get("workspace", {})
	if stage in ["initializing", "preparing"] or department.get("stage") in ["initializing", "preparing"]:
		return "Project/workspace preparation is in progress. Wait for it to finish, then Refresh status."
	var capabilities: Dictionary = character.get("capabilities", {})
	var reason: Variant = department.get("reason")
	if not reason is String or reason.is_empty(): reason = capabilities.get("reason")
	var reservation: Variant = department.get("reservation")
	if not reason is String or reason.is_empty():
		if reservation is Dictionary and reservation.get("cleanup_failed", false): reason = "cleanup_failed"
		elif reservation is Dictionary and not capabilities.get("can_start", false) and not capabilities.get("can_run", false): reason = "workspace_busy"
		elif department.get("stage") == "failed": reason = "workspace_not_ready"
		else: return ""
	return {
		"workspace_invalid": "Department workspace needs inspection. Ask the Chief Architect to review the workspace and ownership; Refresh status after recovery.",
		"cleanup_failed": "Prior workspace cleanup is unconfirmed. Preserve ownership evidence and have the operator inspect cleanup before reuse; Refresh status after verified recovery.",
		"workspace_busy": "Department workspace is reserved. Use normal Stop with the current owner when appropriate and wait for confirmed cleanup; Refresh status.",
		"capacity_limit": "Execution capacity is in use. Finish or Stop another department session when appropriate, then Refresh status before explicit Start.",
		"workspace_not_ready": "Department is not ready. Review setup with the Chief Architect, then Refresh status.",
		"workspace_unconfigured": "Project is not configured. Configure a project path, then ask the Chief Architect to review setup; Refresh status.",
		"domain_busy": "Department work is in progress. Wait for it to finish, or request Stop when appropriate; Refresh status before another task.",
		"sdk_error": "The execution owner needs inspection. Request normal Stop and verify cleanup before reuse; Refresh status after recovery.",
	}.get(reason, "Department readiness could not be confirmed. Ask the Chief Architect to review setup; Refresh status after inspection.")

static func cause(result: Dictionary) -> String:
	if result.get("committed") is bool and not result.committed: return "UNSAVED answer: application persistence failed. This text has no saved output ID and may be lost when the game closes. Inspect storage; no task will be retried automatically."
	if result.get("recovered") is bool and result.recovered:
		return "Not executed: the bridge restarted before dispatch." if result.get("reason") == "not_executed" else "Interrupted: execution outcome is unknown; external changes may have occurred. Review the workspace before another explicit Run."
	if result.get("status") == "success": return ""
	if result.get("status") == "cancelled": return "Stopped. The partial answer may be incomplete."
	if result.get("readiness_category") == "cwd_mismatch":
		return "Readiness failed: tools require the owned worktree root cwd. Use a scoped command or subshell for subdirectories. Stop and review setup before restarting."
	if result.get("readiness_category") == "branch_changed":
		return "Readiness failed: the active owned branch changed. Stop and review ownership with the Chief Architect before restarting; no automatic reset or checkout repair."
	return {
		"readiness_failed": "Readiness checks failed. Stop and review project, memory, and workspace ownership with the Chief Architect before restarting.",
		"permission_denied": "A required tool was denied permission. Review the task and configured permissions before trying again.",
		"max_turns": "The task reached its turn limit. Review the partial answer and use a smaller follow-up task.",
		"max_budget_usd": "The task reached its budget limit. Review the partial answer and configured budget before running again.",
		"max_tokens": "The response reached its token limit. Review the partial answer and use a smaller follow-up task.",
		"output_limit": "The response reached its output limit. Stop before starting a fresh session.",
		"transport_error": "The execution connection failed. Stop before starting a fresh session.",
		"missing_terminal": "Execution ended without a confirmed result. Stop before starting a fresh session.",
		"deferred_tool_use": "A required tool could not complete in this run. Review the partial answer and task.",
		"cloud_run_active": "A cloud run from an earlier session is still going. Wait for it to end, then Run again.",
		"cloud_sync_failed": "The department's branch on this machine and the cloud could not be kept in step, so its work may not be here. See the bridge log before another Run.",
		"cloud_fast_forward_refused": "The cloud runner could not bring its clone up to the branch on GitHub, so the Run did not start. Write a task asking the agent to rebase onto the branch on GitHub and use Run and rebase.",
		"cloud_push_failed": "The cloud run could not push its commit to GitHub. Its changes are not on this machine; see the bridge log before another Run.",
		"cloud_run_lost": "The cloud runner lost this run. Its outcome is unknown; review the branch before another explicit Run.",
	}.get(result.get("reason", ""), "The task could not complete. Review the partial answer; Stop before starting a fresh session.")

## Next-step sentences for the cloud error codes; the message itself is the bridge's fixed copy.
const CLOUD_GUIDANCE := {
	"cloud_switch_refused": "Where a department runs is the operator's CLOUD_DOMAINS setting, changed with a bridge restart; the bridge log names the reason.",
	"cloud_unavailable": "Try Start again later; nothing was started.",
	"cloud_refused": "Have the operator check the cloud runner settings, then Start again.",
	"cloud_sync_failed": "Have the operator bring the branch in step with GitHub, then Start again.",
	"cloud_run_active": "Wait for the earlier cloud run to end, then Start again.",
}

static func notice(error: Dictionary, include_related: bool = true) -> String:
	var text: String = error.get("message", "The command could not complete.")
	if CLOUD_GUIDANCE.has(error.get("error_type")): text += "\n" + CLOUD_GUIDANCE[error.error_type]
	if error.has("readiness_category"):
		text += "\n" + cause({"status": "error", "reason": "readiness_failed", "readiness_category": error.readiness_category})
	if error.get("unresolved_queries_omitted", 0) > 0:
		text += "\n%d earlier unknown Run inputs were omitted to keep history bounded; their outcomes remain unknown." % error.unresolved_queries_omitted
	if not include_related: return text
	var command_error: Dictionary = error.get("command_error", {})
	if not command_error.is_empty(): text += "\n" + notice(command_error)
	for query in error.get("unresolved_queries", []):
		text += "\nUnknown outcome for request %s:\n%s" % [query.get("request_id", ""), query.get("task", "")]
	return text


static func persistence(snapshot: Dictionary) -> String:
	var notices: Array[String] = []
	var storage: Dictionary = snapshot.get("state_store", {})
	if storage.get("backend") == "memory": notices.append("Memory backend · history lasts only for this bridge process. SQLite history is separate; changing backend does not carry it across.")
	if storage.get("error_type") != null: notices.append("Application persistence fault: %s. Start/Run are blocked. Have the operator inspect and reconcile storage, then Refresh status." % storage.error_type)
	var selected: String = snapshot.get("selected_session_id", "")
	if snapshot.get("read_only", false): notices.append("Ended/saved history · read-only. Run and End require selecting the current application. Stop current work always targets the current execution.")
	elif snapshot.get("state") == "inactive" and not selected.is_empty(): notices.append("Stopped/restored application history · use explicit Start before Run. End session closes this application separately.")
	if snapshot.get("state") in ["activating", "active", "background"]:
		var claim: Variant = snapshot.get("work_claim", "")
		if claim == "lost": notices.append("Relay work claim lost (lapsed or taken over). Outside the 30-second wait after an unanswered retry, a Run claims it again first; if another runtime holds it, that Run is refused. If the relay gives no answer, Runs continue unclaimed for 30 seconds before the next check. Results and Stop stay available.")
		elif claim == "unclaimed": notices.append("Relay did not answer · this session runs unclaimed. Outside the 30-second wait after an unanswered retry, a Run tries to claim the domain first; if the relay still gives no answer, Runs continue unclaimed for 30 seconds before the next check.")
	for fact in snapshot.get("memory_reconciliation", []):
		if fact.get("error_type") != null: notices.append("Project notes recovery: %s. Saved application history and notes may differ; operator inspection is required." % fact.error_type)
		elif fact.get("note_state") != null: notices.append("Recovered project notes: %s · application recovery reports the execution outcome separately." % fact.note_state)
	return "\n".join(notices)
