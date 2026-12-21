extends Node

var checks := 0
var failures: Array[String] = []
var Store: Script

func check(ok: bool, message: String) -> void:
	checks += 1
	if not ok: failures.append(message)

func command(kind: String, id: String, generation: String = "A") -> Dictionary:
	var p := {"type": kind, "protocol_version": 2, "domain_id": "core", "request_id": id}
	if kind not in ["activate_domain", "domain_status"]: p.domain_session_id = generation
	if kind in ["activate_domain", "end_domain_session"]: p.expected_domain_revision = "1"
	if kind in ["domain_query", "deactivate_domain", "background_domain", "refocus_domain"]: p.execution_id = "E-" + generation
	if kind == "resume": p.cursor = "0"
	if kind == "domain_query": p.merge({"agent_id": "systems-architect", "task": "work"})
	return p

func state(id: String, generation: String = "A", lifecycle: String = "active") -> Dictionary:
	return {"type": "domain_state", "protocol_version": 2, "execution_id": "E-" + generation if lifecycle != "inactive" else null, "domain_revision": "1", "saved_sessions": [{"domain_session_id": generation, "created_at": "2026-10-26", "ended_at": null, "ended_by": null, "high_water_mark": "0"}], "state_store": {"backend": "sqlite", "continuity_id": "00000000-0000-4000-8000-000000000001", "durable": true, "continuity": "project", "error_type": null}, "request_id": id, "project_id": "P", "workspace_id": "W", "domain_id": "core", "domain_session_id": generation, "state": lifecycle, "execution_state": "idle"}

func result(output: String, generation: String = "A", request: String = "run") -> Dictionary:
	return {"type": "domain_result", "protocol_version": 2, "execution_id": "E-" + generation, "request_id": request, "project_id": "P", "workspace_id": "W", "domain_id": "core", "domain_session_id": generation, "output_id": output, "agent_id": "systems-architect", "task": "work", "output": "answer " + output, "status": "success", "reason": "completed", "truncated": false, "memory": {"saved": true, "revision": 4, "error_type": null}}

func complete(id: String, high: String, earliest: Variant = "1", gap: bool = false, generation: String = "A") -> Dictionary:
	var p := state(id, generation)
	p.merge({"type": "resume_complete", "high_water_mark": high, "earliest_output_id": earliest, "history_gap": gap, "ended": false}, true)
	return p

func fresh() -> RefCounted:
	var s = Store.new()
	s.bind_project("P")
	check(s.admit_command(command("domain_status", "discover")), "status admitted")
	s.apply_packet(state("discover"))
	return s

func replay(s: RefCounted, id: String = "replay") -> void:
	var p := command("resume", id)
	p.cursor = s.snapshot("core").received_cursor
	check(s.admit_command(p), "replay admitted")

func _ready() -> void:
	BridgeClient.set_process(false)
	Store = load("res://scenes/bridge/domain_store.gd")
	if Store == null or not Store.can_instantiate():
		check(false, "DomainStore loads")
		finish()
		return
	var s = fresh()
	replay(s)
	var changed: Dictionary = s.apply_packet(result("1"))
	check(changed == {"scope": "domain", "domain_id": "core", "reason": "domain_result", "request_id": "run", "settled": true, "project_changed": false}, "change envelope uses original Run correlation and committed domain scope")
	s.apply_packet(complete("replay", "1"))
	check(s.snapshot("core").received_cursor == "1" and s.snapshot("core").pending_control.is_empty(), "initial replay completes")
	var copy: Dictionary = s.snapshot("core")
	copy.results[0].output = "mutated"
	check(s.snapshot("core").results[0].output == "answer 1", "snapshots are deep copies")
	s = fresh()
	replay(s)
	s.apply_packet(complete("replay", "0", null))
	check(s.snapshot("core").received_cursor == "0" and s.snapshot("core").pending_control.is_empty(), "empty completion settles replay")
	s = fresh()
	replay(s)
	for n in ["3", "1", "2"]: s.apply_packet(result(n))
	s.apply_packet(complete("replay", "2"))
	check(s.snapshot("core").received_cursor == "3" and ids(s) == ["1", "2", "3"], "live ahead of replay keeps ordered unique prefix")
	for n in ["4", "5", "7"]: s.apply_packet(result(n))
	check(s.snapshot("core").received_cursor == "5", "hidden lower ID prevents cursor jump")
	for n in ["6", "10", "9", "8"]: s.apply_packet(result(n))
	check(s.snapshot("core").received_cursor == "10" and ids(s).slice(8) == ["9", "10"], "numeric ordering 9 before 10")
	s.mark_read("core", "11")
	check(s.snapshot("core").consumed_cursor == "0", "read beyond prefix rejected")
	s.mark_read("core", "9")
	check(s.snapshot("core").consumed_cursor == "9", "read independent from receipt")
	s = fresh()
	replay(s)
	for n in ["3", "1"]: s.apply_packet(result(n))
	s.disconnect_connection()
	check(s.snapshot("core").received_cursor == "1" and s.snapshot("core").uncertain, "drop mid replay retains safe prefix")
	replay(s, "retry")
	s.apply_packet(complete("replay", "100", "99", true))
	check(s.snapshot("core").pending_control.request_id == "retry" and s.snapshot("core").received_cursor == "1", "old connection completion ignored")
	for n in ["2", "3"]: s.apply_packet(result(n))
	s.apply_packet(complete("retry", "3"))
	check(s.snapshot("core").received_cursor == "3" and ids(s) == ["1", "2", "3"], "retry recovers and deduplicates")
	s = fresh()
	replay(s)
	for n in ["3", "4"]: s.apply_packet(result(n))
	s.disconnect_connection()
	check(s.snapshot("core").received_cursor == "0", "unconfirmed gap never inferred")
	replay(s, "retry")
	s.apply_packet(result("5"))
	s.apply_packet(complete("retry", "5", "3", true))
	check(s.snapshot("core").received_cursor == "5" and s.snapshot("core").omitted_count == 2, "explicit pruned prefix counts only missing")
	s.apply_packet(complete("retry", "5", "3", true))
	check(s.snapshot("core").omitted_count == 2, "duplicate completion does not recount gap")
	s = fresh()
	replay(s)
	for n in ["3", "5"]: s.apply_packet(result(n))
	s.apply_packet(complete("replay", "5", "3", true))
	check(s.snapshot("core").received_cursor == "3" and s.snapshot("core").uncertain, "gap cannot skip retained hole")
	replay(s, "retry")
	s.apply_packet(result("7"))
	s.apply_packet(complete("retry", "7", "7", true))
	check(s.snapshot("core").received_cursor == "7" and s.snapshot("core").omitted_count == 4 and "5" in ids(s), "retention moves without recounting received content")
	s = fresh()
	check(s.admit_command(command("domain_query", "run")), "Run admission")
	s.apply_packet(dict_accepted())
	check(s.snapshot("core").pending_query.request_id == "run", "acceptance does not settle query")
	replay(s)
	s.apply_packet(result("1", "A", "other"))
	check(not s.snapshot("core").pending_query.is_empty(), "unrelated terminal never settles query")
	s.apply_packet(result("2"))
	var stale := complete("replay", "1")
	stale.execution_state = "running"
	s.apply_packet(stale)
	check(s.snapshot("core").pending_query.is_empty() and s.snapshot("core").execution_state == "idle" and s.snapshot("core").received_cursor == "2", "live terminal wins over captured completion")
	check(s.admit_command(command("domain_status", "new")), "new generation discovery")
	s.apply_packet(state("new", "B"))
	check(s.admit_command(command("domain_query", "B1", "B")), "new generation run")
	s.apply_packet(result("3", "A"))
	s.apply_packet(complete("replay", "100"))
	check(s.snapshot("core").domain_session_id == "B" and s.snapshot("core").received_cursor == "0" and s.snapshot("core").pending_query.request_id == "B1", "historical packets cannot replace current generation")
	s.disconnect_connection()
	check(s.snapshot("core").pending_query.request_id == "B1" and s.snapshot("core").uncertain, "disconnect preserves uncertain Run")
	s.bind_project("P2")
	s.apply_packet(result("4"))
	check(s.snapshot("core").results.is_empty() and s.snapshot("core").project_id == "P2", "project binding clears and fences old packets")
	s = fresh()
	check(s.set_draft("core", "a".repeat(65536)), "64 KiB draft admitted")
	check(not s.set_draft("core", "a".repeat(65537)), "64 KiB plus one draft rejected")
	check(s.snapshot("core").draft.length() == 65536, "oversized rejection atomic")
	for i in range(1, 230): s.apply_packet(result(str(i)))
	check(s.snapshot("core").results.size() + 1 <= 200 and s.snapshot("core").omitted_count > 0 and s.snapshot("core").received_cursor == "229", "retention includes draft without rewinding receipt")
	var size: int = s.snapshot("core").results.size()
	for i in range(1, 230): s.apply_packet(result(str(i)))
	check(s.snapshot("core").results.size() == size, "evicted duplicates never repopulate display")
	var large := result("230")
	large.output = "雪".repeat(85000)
	for i in range(230, 239):
		large.output_id = str(i)
		s.apply_packet(large)
	check(JSON.stringify(s.snapshot("core").results).to_utf8_buffer().size() + s.snapshot("core").draft.to_utf8_buffer().size() <= 1048576, "UTF8 byte budget includes full retained wire and draft")
	s = fresh()
	for bad in ["-1", "1.0", "١", "1".repeat(129), 1, null]:
		var p := result("1")
		p.output_id = bad
		s.apply_packet(p)
	check(s.snapshot("core").received_cursor == "0" and s.snapshot("core").results.is_empty(), "corrupt decimal IDs never advance")
	var big := "9223372036854775808"
	replay(s)
	s.apply_packet(result(big))
	s.apply_packet(complete("replay", big, big, true))
	check(s.snapshot("core").received_cursor == big, "decimal cursor exceeds signed int64 safely")
	for i in range(300): s.apply_packet(result(str(1000 + i)))
	check(s._domains.core.buckets.A.observed.size() <= 256, "sparse receipt bookkeeping bounded")
	s = Store.new()
	s.bind_project("P")
	check(s.admit_command(command("activate_domain", "start")), "Start admitted")
	s.apply_packet(state("start", "A", "activating"))
	check(s.admit_command(command("deactivate_domain", "stop")), "Stop admitted during Start connect")
	s.apply_packet(state("stop", "A", "inactive"))
	s.apply_packet(state("start"))
	check(s.snapshot("core").state == "inactive", "late active cannot undo Stop")
	check(s.set_draft("engineering", "independent"), "distinct domain draft")
	check(s.snapshot("core").draft == "" and s.snapshot("engineering").draft == "independent", "core and engineering independent")
	additional_vectors()
	review_regressions()
	archive_retention_boundary()
	final_rebinding_regression()
	diagnostic_command_regressions()
	persistence_v2_regressions()
	work_claim_regression()
	runs_on_regression()
	recover_sync_regression()
	duplicate_execution_regression()
	stop_status_order_regression()
	historical_envelope_regression()
	terminal_wire_cache_budget_regression()
	unsaved_protected_metadata_regression()
	backend_discontinuity_regression()
	execution_control_regression()
	catalog_receipt_bound_regression()
	fix_round1_namespace_regressions()
	fix_round1_budget_regressions()
	fix_round1_namespace_validation_regressions()
	fix_round1_metadata_budget_regressions()
	fix_round2_unavailable_owner_regressions()
	finish()

func dict_accepted() -> Dictionary:
	var p := state("run")
	p.type = "domain_accepted"
	p.execution_state = "running"
	p.erase("state")
	p.agent_id = "systems-architect"
	p.task = "work"
	return p

func ids(s: RefCounted) -> Array:
	var out := []
	for r in s.snapshot("core").results: out.append(r.output_id)
	return out

func finish() -> void:
	if failures.is_empty(): print("domain_store_test: OK — %d checks passed." % checks)
	else:
		for failure in failures: printerr("FAIL: " + failure)
	get_tree().quit(0 if failures.is_empty() else 1)


func additional_vectors() -> void:
	var s = fresh()
	check(s.admit_command(command("domain_query", "run")), "busy test Run")
	s.set_draft("core", "preserve")
	var busy := {"type": "domain_error", "request_id": "run", "project_id": "P", "workspace_id": "W", "domain_id": "core", "domain_session_id": "A", "status": "error", "error_type": "domain_busy", "message": "busy"}
	s.apply_packet(busy)
	check(s.snapshot("core").draft == "preserve" and s.snapshot("core").state == "active" and s.snapshot("core").pending_query.is_empty(), "server busy preserves draft and lifecycle")
	for key in ["request_id", "project_id", "workspace_id", "domain_id", "domain_session_id", "agent_id"]:
		var corrupt := result("1")
		corrupt[key] = "雪".repeat(43)
		s.apply_packet(corrupt)
	check(s.snapshot("core").results.is_empty(), "all identifiers enforce UTF8 byte cap")
	for field in ["status", "output", "task", "truncated", "memory", "reason"]:
		var corrupt := result("1")
		corrupt[field] = []
		s.apply_packet(corrupt)
	check(s.snapshot("core").results.is_empty(), "corrupt terminal shape atomic")
	replay(s)
	for overrides in [{"high_water_mark": "1.0"}, {"earliest_output_id": "2"}, {"history_gap": "true"}, {"history_gap": true}, {"high_water_mark": "9".repeat(129)}]:
		var corrupt := complete("replay", "1")
		corrupt.merge(overrides, true)
		s.apply_packet(corrupt)
	check(s.snapshot("core").pending_control.request_id == "replay" and s.snapshot("core").received_cursor == "0", "corrupt completion cannot settle or advance")
	s.disconnect_connection()
	var illegal := command("domain_status", "illegal")
	illegal.path = "/not-a-client-field"
	check(not s.admit_command(illegal), "commands reject path/extensions")
	for i in range(1, 201): s.apply_packet(result(str(i)))
	s.admit_command(command("domain_status", "B"))
	s.apply_packet(state("B", "B"))
	s.set_draft("core", "draft")
	for i in range(1, 201): s.apply_packet(result(str(i), "B"))
	check(s.snapshot("core").results.size() <= 199 and s.snapshot("core").received_cursor == "200" and s.snapshot("core").consumed_cursor == "0", "combined generations and draft share retention budget")
	s.admit_command(command("domain_status", "C"))
	s.apply_packet(state("C", "C"))
	s.apply_packet(result("201", "A"))
	check(s._domains.core.buckets.size() == 3 and s.snapshot("core").received_cursor == "0", "saved application receipt buckets retain older history independently")
	s = fresh()
	for i in range(1, 301): s.apply_packet(result(str(i * 2)))
	s.apply_packet(result("1"))
	s.apply_packet(result("3"))
	check(s.snapshot("core").received_cursor == "4" and s.snapshot("core").uncertain, "sparse pressure remains explicit and cannot skip hole")
	# A discarded sparse receipt can be learned again even if its text survives.
	s = fresh()
	for i in range(2, 259): s.apply_packet(result(str(i)))
	s.apply_packet(result("1"))
	s.apply_packet(result("258"))
	check(s.snapshot("core").received_cursor == "258", "replay relearns receipt discarded under sparse pressure")
	s = fresh()
	check(s.admit_command(command("domain_status", "status")), "status snapshot admitted")
	s.apply_packet(result("1"))
	var stale := state("status")
	stale.execution_state = "running"
	var change: Dictionary = s.apply_packet(stale)
	check(change.get("reason") == "status_stale" and s.snapshot("core").execution_state == "idle", "status captured before newer terminal cannot overwrite it")
	for i in range(20): s.set_draft("domain" + str(i), "small")
	check(s.domain_ids().size() == 10, "domain identities bounded")
	s = fresh()
	s.set_draft("core", "x".repeat(65536))
	for i in range(1, 5):
		var p := result(str(i))
		p.output = "z".repeat(245000)
		s.apply_packet(p)
	var run := command("domain_query", "pending-big")
	run.task = "p".repeat(65536)
	check(s.admit_command(run), "large pending query admitted")
	check(JSON.stringify(s.snapshot("core")).to_utf8_buffer().size() <= 1048576, "entire public snapshot includes pending draft and full wire within 1 MiB")
	s = fresh()
	s.admit_command(command("domain_status", "invalid"))
	var invalid := state("invalid")
	invalid.available_generations = ["A", "雪".repeat(43)]
	check(s.apply_packet(invalid).is_empty(), "invalid retained generation identifiers rejected")
	invalid = state("invalid")
	invalid.domain_session_id = null
	check(s.apply_packet(invalid).is_empty(), "active state requires a valid generation")
	s = Store.new()
	var discover := {"type": "describe_workspace", "protocol_version": 2, "request_id": "describe"}
	s.admit_command(discover)
	var malformed := {"type": "workspace_state", "protocol_version": 2, "state_store": {"backend": "sqlite", "continuity_id": "00000000-0000-4000-8000-000000000001", "durable": true, "continuity": "project", "error_type": null}, "request_id": "describe", "stage": "ready", "project_id": "P", "workspace_id": "W", "memory": {"status": "saved", "revision": 1}}
	check(s.apply_packet(malformed).is_empty(), "incomplete discovery schema cannot bind a project")
	s = fresh()
	replay(s)
	var maximum := "9".repeat(128)
	s.apply_packet(result(maximum))
	s.apply_packet(complete("replay", maximum, maximum, true))
	check(s.snapshot("core").received_cursor == maximum and s.snapshot("core").omitted_count == 2147483647, "128-digit explicit gap uses bounded arithmetic and saturating omission count")
	s.mark_read("core", maximum)
	check(s.snapshot("core").consumed_cursor == maximum, "128-digit read compares without narrowing")
	s = fresh()
	var wrong_workspace := result("1")
	wrong_workspace.workspace_id = "other-worktree"
	check(s.apply_packet(wrong_workspace).is_empty(), "terminal cannot cross a generation workspace identity")


func review_regressions() -> void:
	# R1: loss before server admission has no terminal, even after clean Stop.
	var s = fresh()
	check(s.admit_command(command("domain_query", "unreceived-run")), "R1 admit locally before loss")
	s.disconnect_connection()
	s.admit_command(command("domain_status", "reconnected"))
	s.apply_packet(state("reconnected"))
	replay(s, "empty-recovery")
	s.apply_packet(complete("empty-recovery", "0", null))
	check(s.snapshot("core").pending_query.request_id == "unreceived-run" and s.snapshot("core").uncertain, "R1 empty replay preserves unknown outcome")
	check(not s.admit_command(command("activate_domain", "too-early")), "R1 active generation cannot bypass unresolved Run")
	s.admit_command(command("deactivate_domain", "clean-stop"))
	s.apply_packet(state("clean-stop", "A", "inactive"))
	check(s.snapshot("core").uncertain, "R1 clean Stop does not invent query outcome")
	check(s.admit_command(command("activate_domain", "explicit-start")), "R1 explicit new Start allowed after confirmed cleanup")
	s.apply_packet(state("explicit-start", "B"))
	var recovered: Dictionary = s.snapshot("core")
	check(recovered.domain_session_id == "B" and recovered.pending_query.is_empty() and recovered.results.is_empty(), "R1 new generation has no fabricated terminal or automatic Run")
	check(recovered.error.get("unresolved_queries", []).size() == 1, "R1 retired unknown input remains inspectable")
	# If the old Run actually reached the bridge, its later replay can resolve it.
	var historical := command("resume", "old-replay", "A")
	check(s.admit_command(historical), "R1 retained generation remains explicitly replayable")
	s.apply_packet(result("1", "A", "unreceived-run"))
	s.apply_packet(complete("old-replay", "1", "1", false, "A"))
	check(s.snapshot("core").results.size() == 1 and s.snapshot("core").error.get("unresolved_queries", []).is_empty() and s.snapshot("core").received_cursor == "0", "R1 historical terminal resolves only archived unknown outcome")
	# R2: lifecycle observation cannot replace missing receipt evidence.
	s = fresh()
	replay(s)
	s.apply_packet(result("3"))
	s.apply_packet(result("5"))
	s.apply_packet(complete("replay", "5", "3", true))
	s.admit_command(command("domain_status", "status-after-hole"))
	check(s.snapshot("core").error.get("error_type") == "replay_incomplete", "R2 status admission preserves receipt error")
	s.apply_packet(state("status-after-hole"))
	check(s.snapshot("core").uncertain and s.snapshot("core").received_cursor == "3" and s.snapshot("core").error.get("error_type") == "replay_incomplete", "R2 fresh status preserves missing receipt uncertainty")
	check(not s.admit_command(command("domain_query", "blocked-by-hole")), "R2 unresolved receipt hole still blocks Run")
	s.apply_packet(result("4"))
	check(not s.snapshot("core").uncertain and s.snapshot("core").error.is_empty() and s.snapshot("core").received_cursor == "5", "R2 actual hole repair resolves receipt uncertainty")
	s = fresh()
	for i in range(2, 259): s.apply_packet(result(str(i)))
	s.admit_command(command("domain_status", "status-after-capacity"))
	s.apply_packet(state("status-after-capacity"))
	check(s.snapshot("core").uncertain and s.snapshot("core").error.get("error_type") == "receipt_capacity", "R2 status cannot erase sparse receipt loss")
	s.apply_packet(result("1"))
	check(s.snapshot("core").uncertain, "R2 reaching retained prefix does not prove discarded receipt")
	s.apply_packet(result("258"))
	check(not s.snapshot("core").uncertain and s.snapshot("core").received_cursor == "258", "R2 relearning discarded receipt resolves its uncertainty")
	# R4: subtract known receipts before saturating the omission count.
	for vector in [["9".repeat(128), 2147483647], ["2147483649", 2147483647], ["2147483648", 2147483646]]:
		s = fresh()
		replay(s)
		s.apply_packet(result("2"))
		s.apply_packet(result(vector[0]))
		s.apply_packet(complete("replay", vector[0], vector[0], true))
		check(s.snapshot("core").received_cursor == vector[0] and s.snapshot("core").omitted_count == vector[1], "R4 observed unavailable-prefix receipt is subtracted before saturation: " + vector[0])


func archive_retention_boundary() -> void:
	# R5: archived unknown-input metadata must fit before publishing new state.
	var s = fresh()
	for n in range(1, 5):
		var terminal := result(str(n), "A", "old-" + str(n))
		terminal.task = "old"
		terminal.output = "x".repeat(262144 if n < 4 else 259500)
		s.apply_packet(terminal)
	var unknown := command("domain_query", "unknown")
	unknown.task = "unknown"
	check(s.admit_command(unknown), "R5 near-full snapshot admits unknown Run")
	s.disconnect_connection()
	s.admit_command(command("domain_status", "recovery"))
	s.apply_packet(state("recovery"))
	s.admit_command(command("deactivate_domain", "stop"))
	s.apply_packet(state("stop", "A", "inactive"))
	check(s.admit_command(command("activate_domain", "fresh")), "R5 explicit Start admitted after confirmed cleanup")
	var before: Dictionary = s.snapshot("core")
	var before_bytes := JSON.stringify(before).to_utf8_buffer().size()
	check(before.results.size() == 4 and before_bytes <= Store.MAX_BYTES and before_bytes > Store.MAX_BYTES - 100, "R5 setup retains four whole terminals just below byte cap")
	var started := state("fresh", "B")
	started.saved_sessions.push_front({"domain_session_id": "A", "created_at": "2026-10-25", "ended_at": null, "ended_by": null, "high_water_mark": "4"})
	var change: Dictionary = s.apply_packet(started)
	var after: Dictionary = s.snapshot("core")
	check(not change.is_empty() and JSON.stringify(after).to_utf8_buffer().size() <= Store.MAX_BYTES, "R5 new-generation acknowledgment enforces complete snapshot byte cap")
	check(after.error.get("unresolved_queries", []) == [unknown] and after.pending_query.is_empty() and after.pending_control.is_empty(), "R5 retention preserves original unknown input after state and control settle")
	check(ids(s) == ["2", "3", "4"] and after.omitted_count == 1 and after.results[0].output == "x".repeat(262144), "R5 archival evicts only oldest whole terminal and counts omission")


func final_rebinding_regression() -> void:
	var s = fresh()
	s.set_draft("core", "prior project private task")
	s.apply_packet(result("1"))
	s.disconnect_connection()
	check(s.admit_command({"type": "describe_workspace", "protocol_version": 2, "request_id": "unconfigured-discovery"}), "final R3 discovery admitted")
	var unconfigured := {"type": "workspace_state", "protocol_version": 2, "state_store": {"backend": "sqlite", "continuity_id": "00000000-0000-4000-8000-000000000001", "durable": true, "continuity": "project", "error_type": null}, "request_id": "unconfigured-discovery", "project_id": null, "workspace_id": null, "stage": "unconfigured", "reason": null, "architect_decision": null, "project_path": null, "worktree_path": null, "branch": null, "changed_files": null, "reservation": null, "memory": {"path": null, "status": "unavailable", "revision": null, "error_type": null}}
	var changed: Dictionary = s.apply_packet(unconfigured)
	check(changed.get("project_changed", false), "final R3 authoritative unconfigured discovery changes prior binding")
	var current: Dictionary = s.snapshot("core")
	check(current.project_id == "" and current.draft == "" and current.results.is_empty() and current.domain_session_id == "", "final R3 unconfigured rebinding clears prior domain data")
	check(s.admit_command(command("activate_domain", "unconfigured-start")), "final R3 Start admitted after authoritative unconfigured discovery")
	var rejection := {"type": "domain_error", "request_id": "unconfigured-start", "project_id": null, "domain_id": "core", "status": "error", "error_type": "workspace_unconfigured", "message": "Configure a project"}
	check(not s.apply_packet(rejection).is_empty() and s.snapshot("core").pending_control.is_empty(), "final R3 unconfigured Start failure settles matching control")
	check(s.snapshot("core").error.get("error_type") == "workspace_unconfigured", "final R3 unconfigured failure remains visible")
	check(s.apply_packet(result("2")).is_empty(), "final R3 prior-project terminal stays fenced")


func diagnostic_command_regressions() -> void:
	for kind in ["activate_domain", "domain_query", "domain_status"]:
		var s = fresh()
		check(s.admit_command(command(kind, "diagnostic")), "diagnostic command admitted: " + kind)
		var failure := state("diagnostic")
		failure.merge({"type": "domain_error", "status": "error", "error_type": "workspace_invalid", "message": "The configured workspace needs inspection.", "terminal_reason": "readiness_failed", "readiness_category": "branch_changed", "tool_input": "synthetic-sensitive"}, true)
		check(not s.apply_packet(failure).is_empty(), "diagnostic error settles actual command: " + kind)
		var notice: Dictionary = s.snapshot("core").error
		check(notice.get("terminal_reason") == "readiness_failed" and notice.get("readiness_category") == "branch_changed", "safe command diagnostics retained: " + kind)
		check(not notice.has("tool_input"), "tool contents excluded from command notice")
		check(s.admit_command(command("domain_status", "passive-refresh")), "passive status admitted after failure")
		s.apply_packet(state("passive-refresh"))
		check(s.snapshot("core").error == notice, "passive status does not erase actionable command notice")
	var s = fresh()
	replay(s, "diagnostic-replay")
	s.apply_packet(complete("diagnostic-replay", "2"))
	check(s.admit_command(command("domain_status", "nested")), "status admitted alongside receipt hole")
	var failure := state("nested")
	failure.merge({"type": "domain_error", "status": "error", "error_type": "workspace_invalid", "message": "Inspect setup.", "terminal_reason": "readiness_failed", "readiness_category": "cwd_mismatch"}, true)
	s.apply_packet(failure)
	var layered: Dictionary = s.snapshot("core").error
	check(layered.get("error_type") == "replay_incomplete" and layered.get("command_error", {}).get("readiness_category") == "cwd_mismatch", "receipt and nested command diagnostics coexist")
	for value in ["synthetic-sensitive", {"private": "synthetic-sensitive"}, 7, null]:
		check(s.admit_command(command("domain_status", "untrusted")), "untrusted metadata fixture admitted")
		failure.request_id = "untrusted"
		failure.terminal_reason = value
		failure.readiness_category = value
		s.apply_packet(failure)
		var untrusted: Dictionary = s.snapshot("core").error.get("command_error", {})
		check(not untrusted.has("terminal_reason") and not untrusted.has("readiness_category"), "unknown or non-string diagnostic metadata omitted")


func work_claim_regression() -> void:
	var s = fresh()
	check(s.snapshot("core").work_claim == "", "no relay claim fact without the field")
	check(s.admit_command(command("domain_status", "claim-lost")), "claim status admitted")
	var lost := state("claim-lost")
	lost.work_claim = "lost"
	s.apply_packet(lost)
	check(s.snapshot("core").work_claim == "lost", "lost relay claim adopted from domain_state")
	check(s.admit_command(command("domain_status", "claim-off")), "claims-off status admitted")
	s.apply_packet(state("claim-off"))
	check(s.snapshot("core").work_claim == "", "claims off clears the relay claim fact")
	check(s.admit_command(command("domain_status", "claim-held")), "held claim status admitted")
	var held := state("claim-held")
	held.work_claim = "held"
	s.apply_packet(held)
	check(s.admit_command(command("domain_status", "claim-bad")), "malformed claim status admitted")
	var bad := state("claim-bad")
	bad.work_claim = "stolen"
	s.apply_packet(bad)
	check(s.snapshot("core").work_claim == "held", "unknown relay claim value is rejected, prior fact kept")

func recover_sync_regression() -> void:
	var panel: Script = load("res://scenes/hud/domain_panel.gd")
	var local = fresh()
	var asked := command("domain_query", "local-rebase")
	asked.recover_sync = true
	check(not local.admit_command(asked), "recover_sync is refused for a local department")
	var declined := command("domain_query", "local-false")
	declined.recover_sync = false
	check(not local.admit_command(declined), "recover_sync: false is refused for a local department too")
	var s = fresh()
	check(s.admit_command(command("domain_status", "cloud")), "cloud status admitted")
	var cloud := state("cloud")
	cloud.runs_on = "cloud"
	s.apply_packet(cloud)
	var typed := command("domain_query", "typed")
	typed.recover_sync = "yes"
	check(not s.admit_command(typed), "a non-boolean recover_sync is refused")
	check(s.admit_command(command("domain_query", "first")), "a synced cloud Run admitted")
	check(not panel.sync_refused(s.snapshot("core")), "no Run and rebase before a sync failure")
	var refused := result("1", "A", "first")
	refused.merge({"status": "error", "reason": "cloud_fast_forward_refused"}, true)
	check(not s.apply_packet(refused).is_empty(), "the 412 Run's result settles it")
	check(panel.sync_refused(s.snapshot("core")), "Run and rebase is offered after cloud_fast_forward_refused")
	var rebase := command("domain_query", "rebase")
	rebase.recover_sync = true
	check(s.admit_command(rebase), "a cloud Run with recover_sync admitted")
	check(s.snapshot("core").pending_query.get("recover_sync") == true, "the pending Run keeps recover_sync")
	check(s.apply_packet(result("2", "A", "rebase")).get("reason") == "domain_result", "the recovery Run's result settles it")
	check(not panel.sync_refused(s.snapshot("core")), "Run and rebase is withdrawn after a Run succeeds")
	var other = fresh()
	check(other.admit_command(command("domain_status", "cloud")), "second client's cloud status admitted")
	other.apply_packet(cloud)
	check(other.admit_command(command("domain_query", "other-first")), "second client's Run admitted")
	var other_refused := result("1", "A", "other-first")
	other_refused.merge({"status": "error", "reason": "cloud_fast_forward_refused"}, true)
	other.apply_packet(other_refused)
	check(panel.sync_refused(other.snapshot("core")), "the second client offers Run and rebase after its 412")
	var local_fault = fresh()
	check(local_fault.admit_command(command("domain_status", "cloud")), "third client's cloud status admitted")
	local_fault.apply_packet(cloud)
	check(local_fault.admit_command(command("domain_query", "fault")), "a Run whose pushed commit cannot be taken here admitted")
	var fault := result("1", "A", "fault")
	fault.merge({"status": "error", "reason": "cloud_sync_failed"}, true)
	local_fault.apply_packet(fault)
	check(not panel.sync_refused(local_fault.snapshot("core")), "cloud_sync_failed from a local fault does not offer Run and rebase")
	check(other.admit_command(command("domain_status", "ahead")), "status after another client recovered admitted")
	var ahead := state("ahead")
	ahead.runs_on = "cloud"
	ahead.saved_sessions[0].high_water_mark = "2"
	other.apply_packet(ahead)
	check(not panel.sync_refused(other.snapshot("core")), "Run and rebase is withdrawn when Status reports a later result than the 412")

func runs_on_regression() -> void:
	var s = fresh()
	check(s.snapshot("core").runs_on == "", "no placement fact before any domain_state")
	check(s.admit_command(command("domain_status", "cloud")), "cloud status admitted")
	var cloud := state("cloud")
	cloud.runs_on = "cloud"
	s.apply_packet(cloud)
	check(s.snapshot("core").runs_on == "cloud", "a cloud department's placement is adopted from domain_state")
	check(s.admit_command(command("domain_status", "local")), "local status admitted")
	s.apply_packet(state("local"))
	check(s.snapshot("core").runs_on == "", "a domain_state without runs_on leaves the placement empty")
	check(s.admit_command(command("domain_status", "moon")), "malformed placement status admitted")
	var moon := state("moon")
	moon.runs_on = "moon"
	moon.domain_revision = "2"
	s.apply_packet(moon)
	check(s.snapshot("core").runs_on == "" and s.snapshot("core").domain_revision == "1", "runs_on other than cloud is rejected, prior state kept")
	var typed = fresh()
	check(typed.admit_command(command("domain_status", "number")), "non-string placement status admitted")
	var number := state("number")
	number.runs_on = 5
	number.domain_revision = "2"
	check(typed.apply_packet(number).is_empty(), "a non-string runs_on is refused")
	check(typed.snapshot("core").runs_on == "" and typed.snapshot("core").domain_revision == "1", "a non-string runs_on leaves the prior state")
	var run = fresh()
	check(run.admit_command(command("domain_query", "cloud-error")), "cloud Run admitted")
	var lost := state("cloud-error")
	lost.merge({"type": "domain_error", "status": "error", "error_type": "sdk_error", "message": "The run failed.", "terminal_reason": "cloud_run_lost"}, true)
	check(not run.apply_packet(lost).is_empty(), "a cloud Run's error settles it")
	check(run.snapshot("core").error.get("terminal_reason") == "cloud_run_lost", "a domain_error keeps the cloud terminal_reason")
	check(run.admit_command(command("domain_query", "cloud-result")), "second cloud Run admitted")
	var ended := result("1", "A", "cloud-result")
	ended.merge({"status": "error", "reason": "cloud_run_lost"}, true)
	check(not run.apply_packet(ended).is_empty(), "a cloud Run's result is accepted")
	var stored: Array = run.snapshot("core").results
	check(not stored.is_empty() and stored[-1].get("reason") == "cloud_run_lost", "a domain_result keeps the cloud reason")
	var display: Script = load("res://scenes/hud/failure_display.gd")
	for reason in ["cloud_run_active", "cloud_sync_failed", "cloud_fast_forward_refused", "cloud_push_failed", "cloud_run_lost"]:
		check(reason in Store.TERMINAL_REASONS, "the store knows the cloud reason " + reason)
		var sentence: String = display.cause({"status": "error", "reason": reason})
		check(sentence.contains("cloud") and not sentence.begins_with("The task could not complete"), "a fixed sentence for " + reason)
	for code in ["cloud_switch_refused", "cloud_unavailable", "cloud_refused", "cloud_sync_failed", "cloud_run_active"]:
		var text: String = display.notice({"error_type": code, "message": "copy"})
		check(text.begins_with("copy\n") and text.length() > 6, "a next step after the message for " + code)
	check(display.notice({"error_type": "workspace_invalid", "message": "copy"}) == "copy", "other codes keep only their message")
	# PLZG-374: the setup line before memory exists, and a failed project's guidance.
	var unbound := {"path": null, "status": "unavailable", "revision": null, "error_type": null}
	check(display.setup_status({"stage": "needs_architect", "reason": "repository_setup_required", "memory": unbound}) == "Setup: needs_architect · Memory: not created", "memory the bridge has not created is not reported as unavailable")
	check(display.setup_status({"stage": "unconfigured", "reason": null, "memory": unbound}) == "Setup: unconfigured · Memory: not created", "an unconfigured project has no memory fault")
	check(display.setup_status({"stage": "ready", "reason": null, "memory": {"path": "/m", "status": "saved", "revision": 3, "error_type": null}}) == "Setup: ready · Memory: saved", "a ready project keeps its setup line")
	check(display.setup_status({"stage": "ready", "reason": null, "memory": {"path": "/m", "status": "unsaved", "revision": 3, "error_type": "memory_deadline"}}) == "Setup: ready · Memory: unsaved", "an unsaved checkpoint keeps its status")
	check(display.setup_status({}) == "Setup: unknown · Memory: not created", "a missing snapshot is not a memory fault")
	check(display.setup_status({"stage": "failed", "reason": "workspace_invalid", "memory": unbound}) == "Setup: failed (workspace_invalid) · Memory: not created", "a bootstrap that never reached memory names its code, not a memory fault")
	check(display.setup_status({"stage": "failed", "reason": "memory_unavailable", "memory": {"path": "/m", "status": "unavailable", "revision": null, "error_type": null}}) == "Setup: failed (memory_unavailable) · Memory: unavailable", "a bound store that could not be read stays unavailable")
	check(display.setup_status({"stage": "failed", "reason": "synthetic-sensitive password=not-real", "memory": unbound}) == "Setup: failed · Memory: not created", "an unknown reason is never echoed")
	var seed_refused: String = display.readiness({"stage": "failed", "reason": "repository_setup_invalid"}, {})
	check(seed_refused.contains("no commits yet") and seed_refused.contains(".gitignore") and seed_refused.contains("Prepare this project"), "a refused proposal on a new project says to narrow the seed and ask again")
	# A restarted bridge can fail on a project this client saw ready. Mutation:
	# merging across the reconnect keeps the old "saved" beside the new failure.
	var seen = Store.new()
	var saved := {"stage": "ready", "reason": null, "project_id": "P", "workspace_id": null, "architect_decision": null, "project_path": "/project", "worktree_path": null, "branch": null, "changed_files": null, "reservation": null, "memory": {"path": "/memory", "status": "saved", "revision": 8, "error_type": null}}
	check(not seen.observe_project(saved).is_empty() and seen.workspace_snapshot().memory.status == "saved", "ready project observed with saved memory")
	var stale := saved.duplicate(true)
	stale.memory = {"path": "/memory", "status": "saved", "revision": 7, "error_type": null}
	seen.observe_project(stale)
	check(seen.workspace_snapshot().memory.revision == 8, "within one connection an older revision still cannot regress memory")
	seen.disconnect_connection()
	var broken := saved.duplicate(true)
	broken.merge({"stage": "failed", "reason": "memory_unavailable", "memory": {"path": "/memory", "status": "unavailable", "revision": null, "error_type": null}}, true)
	check(not seen.observe_project(broken).is_empty(), "failed project observed after reconnect")
	check(display.setup_status(seen.workspace_snapshot()) == "Setup: failed (memory_unavailable) · Memory: unavailable", "a new connection's first observation sets current memory availability")
	seen.observe_project(saved)
	seen.observe_project(stale)
	check(seen.workspace_snapshot().memory.revision == 8, "replay protection resumes inside the new connection")
	for code in ["repository_setup_denied", "repository_approval_invalid", "timeout"]:
		var review: String = display.readiness({"stage": "failed", "reason": code}, {})
		check(review.contains("Project setup failed (%s)" % code) and review.contains("Prepare this project") and not review.contains("restart the bridge"), "a Chief Architect review failure can be retried in place: " + code)
	var committed: String = display.readiness({"stage": "failed", "reason": "repository_setup_invalid"}, {})
	check(committed.contains("already has commits") and committed.contains("restart the bridge"), "a project the Chief Architect cannot initialize says so")

func persistence_v2_regressions() -> void:
	# Old execution A has a retained terminal; B owns the same application now.
	var s = fresh()
	var switched := state("new-execution")
	switched.execution_id = "E-B"
	switched.domain_revision = "3"
	check(s.admit_command(command("domain_status", "new-execution")), "v2 current authority refresh admitted")
	s.apply_packet(switched)
	var run := command("domain_query", "run-B")
	run.execution_id = "E-B"
	check(s.admit_command(run), "v2 Run targets current execution B")
	var accepted := dict_accepted()
	accepted.request_id = "run-B"
	accepted.execution_id = "E-B"
	s.apply_packet(accepted)
	s.apply_packet(result("1", "A", "old-A"))
	check(s.snapshot("core").get("execution_id") == "E-B" and s.snapshot("core").execution_state == "running" and s.snapshot("core").pending_query.get("request_id") == "run-B", "old A terminal preserves current B token and running state")
	var stale := state("old-status")
	stale.domain_revision = "1"
	s.admit_command(command("domain_status", "old-status"))
	s.apply_packet(stale)
	check(s.snapshot("core").get("execution_id") == "E-B", "lower revision cannot replace B authority")
	# Ended-only discovery restores latest history without an execution or Start.
	s = Store.new()
	s.bind_project("P")
	s.admit_command(command("domain_status", "ended-only"))
	var ended := state("ended-only", "A", "inactive")
	ended.domain_session_id = null
	ended.saved_sessions = [{"domain_session_id": "A", "created_at": "1", "ended_at": "2", "ended_by": "user", "high_water_mark": "1"}, {"domain_session_id": "C", "created_at": "3", "ended_at": "4", "ended_by": "user", "high_water_mark": "0"}]
	s.apply_packet(ended)
	check(s.snapshot("core").get("selected_session_id") == "C" and s.snapshot("core").get("read_only", false) and s.snapshot("core").domain_session_id == "", "ended-only selects latest ended read-only and retains no current application")
	if s.has_method("select_session"):
		check(s.select_session("core", "A"), "older saved session selectable")
		var replay_old := command("resume", "old-history")
		check(s.admit_command(replay_old), "saved ended history replay admitted")
		s.apply_packet(result("1"))
		var completed := complete("old-history", "1")
		completed.ended = true
		s.apply_packet(completed)
		check(s.selected_results("core").size() == 1 and s.snapshot("core").received_cursor == "0", "ended history exact ID receipt does not create current application")
	else: check(false, "saved history selection exists")
	# Unsaved text remains visible without claiming a saved output ID/cursor.
	s = fresh()
	s.set_draft("core", "keep draft")
	var unsaved := result("1")
	unsaved.erase("output_id")
	unsaved.committed = false
	unsaved.status = "error"
	unsaved.reason = "state_store_failed"
	unsaved.erase("truncated")
	s.apply_packet(unsaved)
	check(s.snapshot("core").get("unsaved_results", []).size() == 1 and s.snapshot("core").received_cursor == "0" and s.snapshot("core").draft == "keep draft", "uncommitted answer visible but no saved cursor or draft loss")
	for flag in ["recovered", "committed"]:
		for value in ["false", 1, {}]:
			var malformed := result("1")
			malformed[flag] = value
			check(s.apply_packet(malformed).is_empty() and s.snapshot("core").received_cursor == "0", "malformed boolean cannot change saved receipt: " + flag)
	s.disconnect_connection()
	s.admit_command(command("domain_status", "unsaved-reconnect"))
	s.apply_packet(state("unsaved-reconnect", "A", "inactive"))
	check(s.snapshot("core").unsaved_results.size() == 1 and s.snapshot("core").received_cursor == "0", "reconnect keeps uncommitted text explicitly unsaved")
	var recovered := result("1")
	recovered.recovered = true
	recovered.status = "error"
	recovered.reason = "interrupted"
	recovered.output = "Execution outcome is unknown"
	s.apply_packet(recovered)
	check(s.snapshot("core").unsaved_results.size() == 1 and s.snapshot("core").results.size() == 1 and s.snapshot("core").received_cursor == "1", "saved recovery notice preserves different unsaved partial answer with no saved ID")


func duplicate_execution_regression() -> void:
	for already_received in [false, true]:
		var s = fresh()
		var retained := result("1", "A", "saved-duplicate")
		retained.erase("protocol_version")
		if already_received: s.apply_packet(retained)
		s.admit_command(command("domain_status", "B-authority"))
		var current := state("B-authority")
		current.execution_id = "E-B"
		current.domain_revision = "3"
		s.apply_packet(current)
		var duplicate := command("domain_query", "saved-duplicate")
		duplicate.execution_id = "E-B"
		check(s.admit_command(duplicate), "duplicate request uses B execution authority")
		s.apply_packet(retained)
		var snapshot: Dictionary = s.snapshot("core")
		check(snapshot.pending_query.is_empty() and snapshot.execution_id == "E-B" and snapshot.execution_state == "idle" and snapshot.state == "active" and snapshot.results.size() == 1, "retained duplicate settles exact request once without altering B authority; previously received=" + str(already_received))


func backend_discontinuity_regression() -> void:
	var s = fresh()
	s.apply_packet(result("1"))
	s.admit_command(command("domain_status", "ended-catalog"))
	var catalog := state("ended-catalog")
	catalog.saved_sessions.push_front({"domain_session_id": "C", "created_at": "1", "ended_at": "2", "ended_by": "user", "high_water_mark": "0"})
	s.apply_packet(catalog)
	s.select_session("core", "C")
	s.disconnect_connection()
	s.admit_command(command("domain_status", "memory-reconnect"))
	var memory := state("memory-reconnect", "A", "inactive")
	memory.domain_session_id = null
	memory.saved_sessions = []
	memory.state_store = {"backend": "memory", "continuity_id": "00000000-0000-4000-8000-000000000002", "durable": false, "continuity": "process", "error_type": null}
	s.apply_packet(memory)
	check(s.snapshot("core").selected_session_id == "" and s.snapshot("core").results.is_empty(), "switch to memory cannot present selected SQLite history as process continuity")
	check(s.apply_packet(result("2")).is_empty(), "old backend packets cannot reintroduce old application history")


func execution_control_regression() -> void:
	var s = fresh()
	check(s.admit_command(command("background_domain", "A-background")), "A background pending before another execution")
	s.admit_command(command("domain_status", "observe-B"))
	var current := state("observe-B")
	current.execution_id = "E-B"
	current.domain_revision = "3"
	s.apply_packet(current)
	check(s.snapshot("core").pending_control.is_empty() and s.snapshot("core").execution_id == "E-B", "B authority retires A pending control within same application")
	s.apply_packet(state("A-background", "A", "background"))
	check(s.snapshot("core").execution_id == "E-B" and s.snapshot("core").state == "active", "late A lifecycle cannot replace B after same-app switch")


func catalog_receipt_bound_regression() -> void:
	var s = fresh()
	for index in range(140):
		var id := "catalog-" + str(index)
		s.admit_command(command("domain_status", id))
		var status := state(id)
		status.saved_sessions.append({"domain_session_id": "old-" + str(index), "created_at": "1", "ended_at": "2", "ended_by": "user", "high_water_mark": "0"})
		s.apply_packet(status)
	check(s._domains.core.buckets.size() <= 128 and s.snapshot("core").domain_session_id == "A", "catalog turnover keeps receipt metadata bounded without evicting current authority")


func fix_round1_namespace_regressions() -> void:
	for old_backend in ["sqlite", "memory"]:
		for nested in [false, true]:
			for revision in ["0", "9"]:
				var s = fresh()
				s.admit_command(command("domain_status", "old-namespace"))
				var old := state("old-namespace")
				old.domain_revision = "3"
				if old_backend == "memory": old.state_store = {"backend": "memory", "continuity_id": "00000000-0000-4000-8000-000000000002", "durable": false, "continuity": "process", "error_type": null}
				s.apply_packet(old)
				s.apply_packet(result("1"))
				s.disconnect_connection()
				var reset := state("new-namespace", "A", "inactive")
				reset.domain_session_id = null
				reset.saved_sessions = []
				reset.domain_revision = revision
				reset.state_store = {"backend": "memory", "continuity_id": "00000000-0000-4000-8000-000000000003", "durable": false, "continuity": "process", "error_type": null}
				var accepted: bool
				if nested: accepted = s.observe_domain(reset, s.observation_fence())
				else:
					s.admit_command(command("domain_status", "new-namespace"))
					accepted = s.apply_packet(reset).get("reason") == "domain_state"
				var after: Dictionary = s.snapshot("core")
				check(accepted and after.domain_revision == revision and after.domain_session_id == "" and after.results.is_empty(), "new %s namespace replaces %s authority at revision %s via %s" % ["memory", old_backend, revision, "observation" if nested else "status"])
	var s = fresh()
	s.admit_command(command("domain_status", "current-namespace"))
	var current := state("current-namespace")
	current.domain_revision = "3"
	s.apply_packet(current)
	var unsaved := result("1", "A", "local-unsaved")
	unsaved.erase("output_id")
	unsaved.committed = false
	s.apply_packet(unsaved)
	s.disconnect_connection()
	s.admit_command(command("domain_status", "same-namespace"))
	current.request_id = "same-namespace"
	s.apply_packet(current)
	check(s.snapshot("core").unsaved_results.size() == 1 and s.snapshot("core").execution_id == "E-A", "same namespace reconnect preserves unsaved text and authority")
	s.admit_command(command("domain_status", "same-namespace-stale"))
	var stale := state("same-namespace-stale")
	stale.domain_revision = "2"
	check(s.apply_packet(stale).get("reason") == "status_stale" and s.snapshot("core").domain_revision == "3", "same namespace still rejects lower revisions")
	check(not s.observe_domain(stale, s.observation_fence()) and s.snapshot("core").unsaved_results.size() == 1, "nested stale same-namespace observation preserves unsaved text")
	s = Store.new()
	s.bind_project("P")
	s.admit_command(command("domain_status", "empty-sqlite"))
	var empty := state("empty-sqlite", "A", "inactive")
	empty.domain_session_id = null
	empty.domain_revision = "0"
	empty.saved_sessions = []
	empty.state_store.continuity_id = null
	s.apply_packet(empty)
	s.set_draft("core", "first Start draft")
	var start := command("activate_domain", "first-start")
	start.expected_domain_revision = "0"
	check(s.admit_command(start), "uninitialized SQLite Start admitted")
	s.apply_packet(state("first-start", "A", "activating"))
	check(s.snapshot("core").draft == "first Start draft" and s.snapshot("core").pending_control.get("request_id") == "first-start", "SQLite instance initialization does not retire pending first Start or draft")


func fix_round1_budget_regressions() -> void:
	var s = fresh()
	var generation := "A"
	for index in range(18):
		var run := command("domain_query", "unknown-" + str(index), generation)
		run.task = "u".repeat(65536)
		check(s.admit_command(run), "large unknown input admitted before archival")
		var next_generation := "archive-" + str(index)
		var status_id := "archive-status-" + str(index)
		s.admit_command(command("domain_status", status_id))
		s.apply_packet(state(status_id, next_generation))
		generation = next_generation
	var archive: Dictionary = s.snapshot("core")
	check(JSON.stringify(archive).to_utf8_buffer().size() <= Store.MAX_BYTES and archive.get("omitted_unknown_count", 0) > 0, "multiple archived 64-KiB inputs fit aggregate byte budget with explicit unknown omission")
	check(archive.domain_session_id == generation and archive.pending_query.is_empty() and archive.error.get("unresolved_queries_omitted", 0) > 0, "unknown omission preserves current authority and unknown-outcome disclosure")
	s = fresh()
	for index in range(199):
		var unsaved := result("1", "A", "unsaved-" + str(index))
		unsaved.erase("output_id")
		unsaved.committed = false
		s.apply_packet(unsaved)
	s.set_draft("core", "next draft")
	check(s.admit_command(command("domain_query", "current-pending")), "pending current Run admitted at unsaved retention boundary")
	check(s.admit_command(command("background_domain", "current-control")), "current control admitted at retention boundary")
	var pending: Dictionary = s.snapshot("core")
	var entries: int = pending.results.size() + pending.unsaved_results.size() + pending.saved_sessions.size() + pending.memory_reconciliation.size() + (0 if pending.draft == "" else 1) + (0 if pending.pending_query.is_empty() else 1) + (0 if pending.pending_control.is_empty() else 1) + pending.error.get("unresolved_queries", []).size()
	check(entries <= Store.MAX_ENTRIES and pending.pending_query.get("request_id") == "current-pending" and pending.draft == "next draft" and pending.pending_control.get("request_id") == "current-control", "unsaved/draft/pending/catalog share one entry budget without dropping current correlation")


func fix_round1_namespace_validation_regressions() -> void:
	var s = fresh()
	s.apply_packet(result("1"))
	for invalid in ["protocol", "project", "flag", "identity", "storage_error_field"]:
		var id: String = "invalid-namespace-" + invalid
		s.admit_command(command("domain_status", id))
		var packet := state(id, "A", "inactive")
		packet.domain_session_id = null
		packet.saved_sessions = []
		packet.domain_revision = "0"
		packet.state_store = {"backend": "memory", "continuity_id": "00000000-0000-4000-8000-000000000003", "durable": false, "continuity": "process", "error_type": null}
		if invalid == "protocol": packet.protocol_version = 1
		elif invalid == "project": packet.project_id = "OTHER"
		elif invalid == "flag": packet.state_store.durable = "false"
		elif invalid == "identity": packet.state_store.erase("continuity_id")
		else: packet.state_store.erase("error_type")
		check(s.apply_packet(packet).is_empty() and s.snapshot("core").results.size() == 1 and s.snapshot("core").domain_session_id == "A", "invalid namespace packet cannot mutate cache: " + invalid)
		var valid := state(id)
		s.apply_packet(valid)
	s.disconnect_connection()
	s.admit_command(command("domain_status", "unknown-store"))
	var failed := state("unknown-store", "A", "inactive")
	failed.domain_session_id = null
	failed.saved_sessions = []
	failed.domain_revision = "0"
	failed.state_store.continuity_id = null
	failed.state_store.error_type = "state_store_invalid"
	s.apply_packet(failed)
	var blocked: Dictionary = s.snapshot("core")
	check(blocked.authority_unavailable and blocked.execution_id == "" and blocked.read_only and blocked.state_store.error_type == "state_store_invalid" and blocked.results.size() == 1, "unidentified failed store exposes fault and keeps only read-only cached history")
	check(not s.admit_command(command("domain_query", "no-unidentified-work")), "unidentified store cannot authorize cached work")


func fix_round1_metadata_budget_regressions() -> void:
	var s = fresh()
	s.admit_command(command("domain_status", "large-status-metadata"))
	var metadata := state("large-status-metadata")
	metadata.state_store.diagnostic_extension = "x".repeat(995000)
	s.apply_packet(metadata)
	s.set_draft("core", "d".repeat(65536))
	check(s.admit_command(command("domain_query", "metadata-current")), "current correlation admitted with extended status metadata")
	check(JSON.stringify(s.snapshot("core")).to_utf8_buffer().size() <= Store.MAX_BYTES and s.snapshot("core").pending_query.get("request_id") == "metadata-current", "retained status facts cannot bypass aggregate byte budget through extensions")
	s = fresh()
	var terminal := result("1")
	terminal.memory.path = "p".repeat(995000)
	s.apply_packet(terminal)
	s.set_draft("core", "d".repeat(65536))
	check(s.admit_command(command("domain_query", "memory-current")), "current correlation admitted with extended terminal memory")
	check(JSON.stringify(s.snapshot("core")).to_utf8_buffer().size() <= Store.MAX_BYTES and s.snapshot("core").pending_query.get("request_id") == "memory-current", "terminal memory extensions cannot escape text eviction into retained status facts")


func fix_round2_unavailable_owner_regressions() -> void:
	for nested in [false, true]:
		for target in ["lower-B", "higher-B", "same-A", "stale-A"]:
			var s = fresh()
			s.admit_command(command("domain_status", "owner-A"))
			var current := state("owner-A")
			current.domain_revision = "3"
			s.apply_packet(current)
			s.apply_packet(result("1"))
			var unsaved := result("2", "A", "owner-A-unsaved")
			unsaved.erase("output_id")
			unsaved.committed = false
			s.apply_packet(unsaved)
			s.set_draft("core", "same project draft")
			s.disconnect_connection()
			var unavailable := state("unavailable", "A", "inactive")
			unavailable.domain_session_id = null
			unavailable.domain_revision = "0"
			unavailable.saved_sessions = []
			unavailable.state_store.continuity_id = null
			unavailable.state_store.error_type = "state_store_invalid"
			if nested: check(s.observe_domain(unavailable, s.observation_fence()), "nested unavailable snapshot accepted")
			else:
				s.admit_command(command("domain_status", "unavailable"))
				check(s.apply_packet(unavailable).get("reason") == "domain_state", "correlated unavailable snapshot accepted")
			check(s.snapshot("core").authority_unavailable and s.snapshot("core").results.size() == 1 and s.snapshot("core").unsaved_results.size() == 1, "unavailable facts preserve read-only cache without claiming identity")
			var replacement := state("replacement", "B" if target.ends_with("B") else "A")
			replacement.domain_revision = {"lower-B": "1", "higher-B": "9", "same-A": "3", "stale-A": "2"}[target]
			if target.ends_with("B"): replacement.state_store.continuity_id = "00000000-0000-4000-8000-000000000004"
			var accepted: bool
			if nested: accepted = s.observe_domain(replacement, s.observation_fence())
			else:
				s.admit_command(command("domain_status", "replacement"))
				accepted = s.apply_packet(replacement).get("reason") == "domain_state"
			var observed: Dictionary = s.snapshot("core")
			if target.ends_with("B"):
				check(accepted and observed.domain_session_id == "B" and observed.domain_revision == replacement.domain_revision and observed.results.is_empty() and observed.unsaved_results.is_empty() and observed.received_cursor == "0" and observed.selected_session_id == "B", "A→unavailable→%s resets cache before comparing revisions via %s" % [target, "nested observation" if nested else "status"])
			elif target == "same-A":
				check(accepted and not observed.authority_unavailable and observed.domain_session_id == "A" and observed.results.size() == 1 and observed.unsaved_results.size() == 1 and observed.received_cursor == "1" and observed.draft == "same project draft", "same A recovery retains saved/unsaved cache and draft")
			else:
				check(not accepted and observed.domain_revision == "3" and observed.authority_unavailable and observed.results.size() == 1, "unavailable interval does not relax same-A lower-revision fencing")


func stop_status_order_regression() -> void:
	for replacement in [false, true]:
		var s = fresh()
		check(s.admit_command(command("deactivate_domain", "pending-stop")), "Stop admitted before concurrent status")
		check(s.admit_command(command("domain_status", "stopped-observation")), "status observes pending Stop independently")
		var stopped := state("stopped-observation", "A", "inactive")
		stopped.domain_revision = "3"
		s.apply_packet(stopped)
		check(s.snapshot("core").execution_id == "" and s.snapshot("core").pending_control.get("request_id") == "pending-stop", "inactive status clears authority but retains exact pending Stop")
		if replacement:
			check(s.admit_command(command("domain_status", "replacement")), "new execution observed on separate client")
			var current := state("replacement")
			current.execution_id = "E-B"
			current.domain_revision = "4"
			s.apply_packet(current)
		stopped.request_id = "pending-stop"
		var change: Dictionary = s.apply_packet(stopped)
		var snapshot: Dictionary = s.snapshot("core")
		if replacement:
			check(change.is_empty() and snapshot.execution_id == "E-B" and snapshot.state == "active" and snapshot.domain_revision == "4", "late Stop ack cannot roll back later execution or revision")
		else:
			check(change.get("request_id") == "pending-stop" and change.get("reason") == "domain_state" and snapshot.pending_control.is_empty() and snapshot.state == "inactive" and snapshot.execution_id == "" and snapshot.domain_revision == "3", "exact Stop ack settles after trusted inactive status without restoring old authority")


func terminal_wire_cache_budget_regression() -> void:
	for saved in [true, false]:
		var s = fresh()
		check(s.admit_command(command("domain_query", "large-valid-row")), "exact Run pending before valid large packet")
		var packet := result("1", "A", "large-valid-row")
		packet.future_metadata = {"detail": "m".repeat(1100000)}
		if not saved:
			packet.erase("output_id")
			packet.committed = false
			packet.memory = null
			packet.status = "error"
			packet.reason = "state_store_failed"
		var bytes := JSON.stringify(packet).to_utf8_buffer().size()
		check(bytes > 1048576 and bytes < 2097152, "server-valid full packet can exceed serialized display cache")
		s.apply_packet(packet)
		var snapshot: Dictionary = s.snapshot("core")
		check(snapshot.pending_query.is_empty() and snapshot.received_cursor == ("1" if saved else "0"), "valid large packet settles exact Run and only committed receipt")
		check(snapshot.results.is_empty() and snapshot.unsaved_results.is_empty() and snapshot.omitted_count == 1 and JSON.stringify(snapshot).to_utf8_buffer().size() <= 1048576, "oversized row omitted whole after receipt without raising1MiB budget")
		s.apply_packet(packet)
		check(s.snapshot("core").omitted_count == 1 and s.snapshot("core").received_cursor == ("1" if saved else "0"), "duplicate omitted terminal never inflates receipt or omission count")
		if not saved: check(snapshot.error.get("error_type") == "state_store_failed", "omitted unsaved row preserves current fault notice")


func unsaved_protected_metadata_regression() -> void:
	for field in ["error_type", "reason", "future_metadata"]:
		var s = fresh()
		check(s.admit_command(command("domain_query", "protected-fault")), "exact unsaved Run pending before large " + field)
		var packet := result("1", "A", "protected-fault")
		packet.erase("output_id")
		packet.committed = false
		packet.status = "error"
		packet.reason = "state_store_failed"
		packet.memory = null
		packet[field] = "x".repeat(1100000)
		check(JSON.stringify(packet).to_utf8_buffer().size() < 2097152, "large " + field + " remains within approved full packet limit")
		s.apply_packet(packet)
		var snapshot: Dictionary = s.snapshot("core")
		check(snapshot.pending_query.is_empty() and snapshot.received_cursor == "0" and snapshot.results.is_empty() and snapshot.unsaved_results.is_empty(), "large unsaved " + field + " settles without fabricated receipt or retained row")
		check(snapshot.error.get("error_type") == "state_store_failed" and snapshot.error.get("unsaved_request_id") == "protected-fault" and JSON.stringify(snapshot).to_utf8_buffer().size() <= 1048576, "protected fault projects bounded documented facts for " + field)
		s.apply_packet(packet)
		check(s.snapshot("core").omitted_count == 1, "large protected " + field + " duplicate cannot count a second omission")


func history_command(id: String = "history") -> Dictionary:
	var p := command("resume", id)
	p.cursor = "0"
	p.replay_format = "history_v1"
	return p

func history_envelope(terminal: Dictionary, id: String = "history") -> Dictionary:
	return {"type": "domain_history", "protocol_version": 2, "request_id": id, "project_id": "P", "domain_id": "core", "domain_session_id": "A", "state_store": state("").state_store, "terminal": terminal}

func historical_envelope_regression() -> void:
	for observation in [false, true]:
		var fenced = fresh()
		var foreign := state("foreign-workspace")
		foreign.workspace_id = "different-known-workspace"
		var changed: bool
		if observation:
			changed = fenced.observe_domain(foreign, fenced.observation_fence())
		else:
			fenced.admit_command(command("domain_status", "foreign-workspace"))
			changed = not fenced.apply_packet(foreign).is_empty()
		check(not changed and fenced.snapshot("core").workspace_id == "W", "known workspace replacement remains fenced for " + ("character" if observation else "status"))
	for order in ["null-known", "known-null"]:
		var s = fresh()
		var status := state("current", "A", "inactive")
		status.workspace_id = null if order == "null-known" else "W"
		check(s.admit_command(command("domain_status", "current")), "current workspace status admitted")
		check(not s.apply_packet(status).is_empty(), "correlated current workspace may become null")
		check(s.admit_command(history_command()), "history envelope replay admitted")
		var frozen := result("1")
		var before := frozen.duplicate(true)
		check(not s.apply_packet(history_envelope(frozen)).is_empty(), "trusted history survives current workspace null")
		var done := complete("history", "1")
		done.workspace_id = status.workspace_id
		var foreign_done := done.duplicate(true)
		foreign_done.state_store.continuity_id = "foreign-store"
		check(s.apply_packet(foreign_done).is_empty() and not s.snapshot("core").pending_control.is_empty(), "completion rejects foreign store without settling resume")
		check(not s.apply_packet(done).is_empty(), "history completion uses same store binding")
		var fence: Dictionary = s.observation_fence()
		status.workspace_id = "W" if order == "null-known" else null
		check(s.observe_domain(status, fence), "current workspace observation may recover or disappear")
		check(s.snapshot("core").received_cursor == "1" and s.snapshot("core").results == [before], "historical terminal frozen through either observation order")
	for damage in ["project", "store", "backend", "session", "domain", "request", "nested-project", "nested-session", "nested-domain", "unsaved", "unknown-field", "metadata-limit", "terminal-limit", "old-epoch", "no-resume"]:
		var s = fresh()
		if damage != "no-resume": s.admit_command(history_command())
		var p := history_envelope(result("1"))
		match damage:
			"project": p.project_id = "foreign"
			"store": p.state_store.continuity_id = "other-store"
			"backend":
				p.state_store.backend = "memory"
				p.state_store.durable = false
				p.state_store.continuity = "process"
			"session": p.domain_session_id = "foreign"
			"domain": p.domain_id = "engineering"
			"request": p.request_id = "not-pending"
			"nested-project": p.terminal.project_id = "foreign"
			"nested-session": p.terminal.domain_session_id = "foreign"
			"nested-domain": p.terminal.domain_id = "engineering"
			"unsaved": p.terminal.committed = false
			"unknown-field": p.extension = "not allowed"
			"metadata-limit": p.state_store.extension = "x".repeat(4096)
			"terminal-limit": p.terminal.extra = "x".repeat(2097152)
			"old-epoch": s.disconnect_connection()
		check(s.apply_packet(p).is_empty() and s.snapshot("core").received_cursor == "0", "history isolation rejects " + damage)
	var s = fresh()
	check(s.admit_command(history_command()), "synthetic recovery replay admitted")
	var recovered := result("1")
	recovered.erase("project_id")
	recovered.erase("workspace_id")
	recovered.recovered = true
	recovered.status = "error"
	recovered.reason = "not_executed"
	check(not s.apply_packet(history_envelope(recovered)).is_empty(), "synthetic recovery gets identity only from trusted envelope")
	check(s.snapshot("core").results == [recovered], "synthetic recovery stays unmodified")
	var direct := result("2")
	direct.workspace_id = "foreign"
	check(s.apply_packet(direct).is_empty(), "direct results retain strict workspace fence")
	s = fresh()
	s.admit_command(history_command())
	var maximum := result("1")
	maximum.padding = ""
	maximum.padding = "a".repeat(2097152 - JSON.stringify(maximum).to_utf8_buffer().size())
	check(JSON.stringify(maximum).to_utf8_buffer().size() == 2097152, "exact terminal cap fixture")
	check(not s.apply_packet(history_envelope(maximum)).is_empty() and s.snapshot("core").received_cursor == "1", "max terminal plus envelope settles before whole-row eviction")
	check(s.snapshot("core").results.is_empty() and JSON.stringify(s.snapshot("core")).to_utf8_buffer().size() <= 1048576, "history envelope preserves aggregate display cap")
