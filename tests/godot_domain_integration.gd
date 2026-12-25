extends Node

## No synthetic signals, responses, terminals or store writes. Python observes
## immutable stage files and acknowledges them after independent bridge checks.
var main: Node2D
var player: CharacterBody2D
var hud: CanvasLayer
var panel: Control
var npc_hud: CanvasLayer
var composer: LineEdit
var results: RichTextLabel
var commands: Dictionary = {}
var acknowledgments: Array[Dictionary] = []
var seq := 0
var checks := 0
var failures: Array[String] = []
var generation := ""
var run_request := ""
var finished := false
var control := ""
var run_id := ""
var live_mode := false
var wait_msec := 12000

func _ready() -> void:
	preload("res://tests/character_fixture.gd").extras()
	live_mode = OS.get_environment("PLAZA_M12_LIVE") == "1"
	if live_mode: wait_msec = 100000
	preload("res://tests/watchdog.gd").start(self, 400 if live_mode else 60, func():
		check(false, "physical integration watchdog")
		finish())
	control = OS.get_environment("PLAZA_M12_CONTROL")
	run_id = OS.get_environment("PLAZA_M12_RUN_ID")
	BridgeClient.set_process(false)
	BridgeClient._reconnect_timer.stop()
	BridgeClient._socket.close()
	BridgeClient._socket = WebSocketPeer.new()
	BridgeClient._connected = false
	BridgeClient.bridge_url = OS.get_environment("PLAZA_TEST_BRIDGE_URL")
	main = load("res://scenes/main.tscn").instantiate()
	add_child(main)
	player = main.get_node("Player")
	hud = main.get_node("DomainHUD")
	panel = hud.get_node("Panel")
	npc_hud = main.get_node("HUD")
	composer = npc_hud.get_node("Panel/Margin/Rows/InputRow/QuestionInput")
	results = hud.get_node("Panel/Scroll/Rows/ResultsLabel")
	GameEvents.domain_changed.connect(observe_domain)
	BridgeClient.set_process(true)
	BridgeClient._attempt_connect()
	if not await until(func(): return BridgeClient.is_bridge_connected() and BridgeClient.workspace_snapshot().get("stage") == "needs_architect"):
		await finish()
		return
	var security: Node2D = main.get_node("Office/SecurityAuditor")
	# Initial fixture placement is outside every anchor. All observed entries,
	# departures and returns below move the actual body with collision checks.
	player.position = Vector2(1025, 420)
	await physics()
	await walk(Vector2(0, -92))
	check(security.get_node("Proximity").overlaps_body(player), "physical ordinary NPC approach")
	var referral := await setup_submit("help prepare configured project", "security-auditor")
	check(referral.assistant.contains("Chief Architect"), "current rendered referral")
	await stage("referral_rendered", referral)
	await key(KEY_ESCAPE)
	await walk(Vector2(-125, -25))
	await walk(Vector2(0, -90))
	check(main.get_node("Office/SystemsArchitect/Proximity").overlaps_body(player), "actual player reaches Chief")
	check(BridgeClient.workspace_snapshot().get("stage") == "needs_architect", "Chief proximity alone never reviews")
	var chief := await setup_submit("review configured project", "systems-architect")
	check(chief.assistant.contains("approved"), "rendered Chief approval")
	BridgeClient.describe_workspace()
	if not await until(func(): return BridgeClient.workspace_snapshot().get("stage") == "ready"):
		await finish()
		return
	var ready := {"project_id": BridgeClient.workspace_snapshot().project_id}
	ready.merge({"request_id": chief.request_id, "assistant": chief.assistant})
	await stage("chief_ready", ready)
	var area: Area2D = main.get_node("Office/SystemsArchitect/Proximity")
	await until(func(): return not npc_hud.get_node("Panel/Margin/Rows/Actions/Start").disabled)
	await click(npc_hud.get_node("Panel/Margin/Rows/Actions/Start"))
	if not await until(func(): return BridgeClient.domain_snapshot("core").get("state") == "active"):
		await finish()
		return
	check(count("domain_query") == 0, "explicit Start establishes ownership without any model task")
	generation = BridgeClient.domain_snapshot("core").domain_session_id
	var task_input: LineEdit = composer
	task_input.text = FileAccess.get_file_as_string(control.path_join("task.txt")) if live_mode else "execute integration sentinel"
	if live_mode: check(not task_input.text.is_empty(), "execution task supplied")
	task_input.text_changed.emit(task_input.text)
	task_input.grab_focus()
	await key(KEY_ENTER)
	if not await until(func(): return not latest("domain_query").is_empty() and has_ack("domain_accepted", latest("domain_query").get("request_id", ""))):
		await finish()
		return
	run_request = latest("domain_query").request_id
	check(count("activate_domain") == 1 and count("domain_query") == 1, "native Start and Enter submit exactly once")
	var running := domain_identity()
	running.merge({"request_id": run_request, "agent_id": "systems-architect"})
	await stage("domain_running", running)
	await click(hud.get_node("Global/Toolbar/NearbyDomainButton"))
	check(panel.visible and not npc_hud.get_node("Panel").visible, "primary Run hands off to one secondary composer")
	check(hud.get_node("Panel/Scroll/Rows/TaskInput").text == task_input.text and count("domain_query") == 1, "handoff shares pending task and draft")
	await key(KEY_ESCAPE)
	await walk(Vector2(0, 90))
	if not await until(func(): return has_ack("domain_state", latest("background_domain").get("request_id", ""))):
		await finish()
		return
	var radius: float = area.get_node("ProximityShape").shape.radius
	var distance := player.global_position.distance_to(main.get_node("Office/SystemsArchitect").global_position)
	check(not area.overlaps_body(player) and distance > radius and not panel.visible, "physical departure beyond actual radius closes panel")
	var background := domain_identity()
	background.merge({"request_id": latest("background_domain").request_id, "state": "background", "execution_state": BridgeClient.domain_snapshot("core").execution_state, "radius": radius, "distance": distance, "panel_hidden": not panel.visible})
	await stage("background_ack", background)
	await walk(Vector2(125, 25))
	await until(func(): return npc_hud._current_agent_id == "security-auditor" and npc_hud._domain_id == "core")
	check(BridgeClient.domain_snapshot("core").domain_session_id == generation and BridgeClient.domain_snapshot("core").pending_query.agent_id == "systems-architect", "Auditor shares Core generation while Architect remains Run representative")
	check(npc_hud.get_node("Panel/Margin/Rows/BodyLabel").get_parsed_text().contains("systems-architect"), "physical Auditor dialogue attributes pending Architect work")
	check(count("domain_query") == 1, "switching Core representatives never submits again")
	await walk(Vector2(0, 90))
	security.queue_free()
	await frames(2)
	var extra: CharacterBody2D = load("res://scenes/npc/agent_npc.tscn").instantiate()
	extra.agent_id = "fixture-extra-a"
	extra.position = Vector2(1025, 280)
	main.get_node("Office").add_child(extra)
	security = extra
	await walk(Vector2(0, -90))
	check(security.get_node("Proximity").overlaps_body(player), "actual unrelated core NPC entry while engineering runs")
	var unrelated := await npc_submit("In one short sentence, acknowledge this unrelated core conversation." if live_mode else "unrelated core conversation", "fixture-extra-a")
	var npc_payload := domain_identity()
	npc_payload.merge(unrelated)
	npc_payload.execution_state = BridgeClient.domain_snapshot("core").execution_state
	if live_mode:
		check(not unrelated.assistant.is_empty(), "live separate current NPC assistant span")
	else:
		check(unrelated.assistant == "unrelated core NPC reply gull" and not unrelated.assistant.contains("ibis"), "separate current NPC assistant span")
	await stage("npc_rendered", npc_payload)
	await key(KEY_ESCAPE)
	if not await until(func(): return has_ack("domain_result", run_request)):
		await finish()
		return
	check(not panel.visible and current_assistant() == unrelated.assistant, "hidden domain completion preserves NPC output and focus")
	var previous_refocus: String = latest("refocus_domain").get("request_id", "")
	var previous_resume: String = latest("resume").get("request_id", "")
	await walk(Vector2(-125, -25))
	await walk(Vector2(0, -90))
	await click(hud.get_node("Global/Toolbar/NearbyDomainButton"))
	# The Auditor visit already replayed this generation. Capture this return's
	# fresh controls, rather than combining independent latest-command queries.
	var replay_deadline := Time.get_ticks_msec() + wait_msec
	if not await until(func(): return not latest("refocus_domain").is_empty() and latest("refocus_domain").request_id != previous_refocus, replay_deadline):
		await finish()
		return
	var refocus := latest("refocus_domain")
	# Only an explicitly configured fake-bridge test uses this synchronization
	# marker. It is separate from the real-live stage receipt protocol.
	if OS.get_environment("PLAZA_M12_TEST_RETURN_GATE") == "1":
		var marker_path := control.path_join("return-refocus-waiting.json")
		var marker := FileAccess.open(marker_path + ".tmp", FileAccess.WRITE)
		marker.store_string(JSON.stringify({"run_id": run_id, "refocus_request_id": refocus.request_id, "previous_resume_request_id": previous_resume, "domain_session_id": generation}))
		marker.close()
		check(DirAccess.rename_absolute(marker_path + ".tmp", marker_path) == OK, "atomic fake return-wait marker")
	if not await until(func(): return has_ack("domain_state", refocus.request_id), replay_deadline):
		await finish()
		return
	if not await until(func(): return not latest("resume").is_empty() and latest("resume").request_id != previous_resume, replay_deadline):
		await finish()
		return
	var resume := latest("resume")
	if not await until(func(): return has_ack("resume_complete", resume.request_id), replay_deadline):
		await finish()
		return
	var refocus_ack := acknowledgments.find({"reason": "domain_state", "request_id": refocus.request_id, "generation": generation})
	var resume_ack := acknowledgments.find({"reason": "resume_complete", "request_id": resume.request_id, "generation": generation})
	check(refocus_ack >= 0 and resume_ack > refocus_ack, "exact Refocus ack precedes matching Resume completion")
	check(refocus.domain_session_id == generation and resume.domain_session_id == generation, "fresh return controls retain exact generation")
	check(area.overlaps_body(player) and panel.visible, "physical return opens anchored domain results")
	var snapshot := BridgeClient.domain_snapshot("core")
	check(snapshot.results.size() == 1, "live push and replay deduplicate result identity")
	var terminal: Dictionary = snapshot.results[0]
	check(results.text.contains(terminal.output) and results.text.contains(generation) and results.text.contains(terminal.output_id), "actual result label renders full terminal identity and output")
	check(not results.text.contains(unrelated.assistant), "domain rendering excludes NPC history")
	var rendered_count := results.text.count("[%s · %s · output %s ·" % [generation, terminal.agent_id, terminal.output_id])
	check(rendered_count == 1, "actual rendered result appears exactly once")
	var npc_messages: Array = BridgeClient.conversation_snapshot("fixture-extra-a").messages
	check(not JSON.stringify(npc_messages).contains("ibis") and not JSON.stringify(npc_messages).contains("execute integration sentinel"), "ordinary NPC history stays independent of engineering history")
	check(count("domain_query") == 1, "return replay never reexecutes")
	var rendered := domain_identity()
	rendered.merge({"request_id": resume.request_id, "refocus_request_id": refocus.request_id, "output_id": terminal.output_id, "output": terminal.output, "status": terminal.status, "rendered_text": results.text, "rendered_unique_results": rendered_count})
	await stage("domain_rendered", rendered)
	await click(action("Stop"))
	if not await until(func(): return has_ack("domain_state", latest("deactivate_domain").get("request_id", "")) and BridgeClient.domain_snapshot("core").get("state") == "inactive"):
		await finish()
		return
	var stopped := domain_identity()
	stopped.merge({"request_id": latest("deactivate_domain").request_id, "state": "inactive"})
	await stage("stop_ack", stopped)
	await finish()

func project_identity() -> Dictionary:
	var w := BridgeClient.domain_snapshot("core")
	return {"project_id": w.project_id, "workspace_id": w.workspace_id}

func domain_identity() -> Dictionary:
	var out := project_identity()
	out.merge({"domain_id": "core", "domain_session_id": generation})
	return out

func observe_domain(domain: String, reason: String, request: String) -> void:
	if domain != "core": return
	var snapshot := BridgeClient.domain_snapshot(domain)
	if reason == "input":
		for pending in [snapshot.get("pending_control", {}), snapshot.get("pending_query", {})]:
			if pending.get("request_id") == request: commands[request] = pending.duplicate(true)
	elif reason in ["domain_state", "domain_accepted", "domain_result", "resume_complete"]:
		acknowledgments.append({"reason": reason, "request_id": request, "generation": snapshot.get("domain_session_id")})

func has_ack(reason: String, request: String) -> bool:
	if request.is_empty(): return false
	for ack in acknowledgments:
		if ack.reason == reason and ack.request_id == request and ack.generation == generation: return true
	return false

func count(kind: String) -> int:
	var found := 0
	for command in commands.values():
		if command.type == kind: found += 1
	return found

func latest(kind: String) -> Dictionary:
	var values := commands.values()
	for i in range(values.size() - 1, -1, -1):
		if values[i].type == kind: return values[i]
	return {}

func current_assistant() -> String:
	var span: Dictionary = npc_hud.current_assistant_span()
	return npc_hud.get_node("Panel/Margin/Rows/BodyLabel").get_parsed_text().substr(span.start, span.length)

func npc_submit(text: String, agent: String) -> Dictionary:
	await until(func(): return BridgeClient.character_snapshot(agent).get("execution_kind") == "extra")
	composer.text = text
	composer.text_changed.emit(text)
	composer.grab_focus()
	await key(KEY_ENTER)
	await until(func(): return BridgeClient.conversation_snapshot(agent).get("pending", {}).is_empty() and not current_assistant().is_empty())
	var messages: Array = BridgeClient.conversation_snapshot(agent).messages
	var message: Dictionary = messages.back()
	var body: RichTextLabel = npc_hud.get_node("Panel/Margin/Rows/BodyLabel")
	var span: Dictionary = npc_hud.current_assistant_span()
	if live_mode:
		if not await until(func(): return npc_hud.get_node("Panel").visible and (body.visible_characters < 0 or body.visible_characters >= span.start + span.length)):
			await finish()
			return {}
		check(body.visible_characters < 0 or body.visible_characters >= span.start + span.length, "live NPC assistant span fully visible")
		print("godot_domain_live_visible_npc: OK")
	else:
		# The fake provider checks rendered output after completing the real
		# typewriter path; the live path above still waits for natural timing.
		npc_hud._process(float(span.length) / npc_hud.CHARS_PER_SECOND + 0.1)
	check(message.role == "assistant" and current_assistant() == message.content, "current assistant span matches completed " + agent)
	return {"request_id": message.request_id, "agent_id": agent, "assistant": current_assistant()}

func stage(name: String, payload: Dictionary) -> void:
	if live_mode and not failures.is_empty():
		await finish()
		return
	seq += 1
	var path := control.path_join("%02d-%s.json" % [seq, name])
	var file := FileAccess.open(path + ".tmp", FileAccess.WRITE)
	file.store_string(JSON.stringify({"schema_version": 1, "run_id": run_id, "scenario": "a_initial", "producer": "godot", "seq": seq, "stage": name, "payload": payload}))
	file.close()
	check(DirAccess.rename_absolute(path + ".tmp", path) == OK, "atomic stage " + name)
	await until(func(): return FileAccess.file_exists(control.path_join("ack-%d" % seq)) and FileAccess.get_file_as_string(control.path_join("ack-%d" % seq)) == run_id)

func action(name: String) -> Button:
	return hud.get_node("Panel/Scroll/Rows/Actions/" + name)

func click(button: Control) -> void:
	if panel.is_ancestor_of(button):
		panel.get_node("Scroll").ensure_control_visible(button)
		await frames(3)
	for pressed in [true, false]:
		var event := InputEventMouseButton.new()
		event.button_index = MOUSE_BUTTON_LEFT
		event.position = button.get_global_rect().get_center()
		event.global_position = event.position
		event.pressed = pressed
		get_viewport().push_input(event, true)
	await frames(3)

func key(code: Key) -> void:
	for pressed in [true, false]:
		var event := InputEventKey.new()
		event.keycode = code
		event.physical_keycode = code
		event.pressed = pressed
		Input.parse_input_event(event)
		await frames(2)

func walk(delta: Vector2) -> void:
	for i in 12:
		player.move_and_collide(delta / 12.0)
		await get_tree().physics_frame
	await physics()
	await frames(3)

func physics() -> void:
	await get_tree().physics_frame
	await get_tree().physics_frame

func frames(n: int = 3) -> void:
	for i in n: await get_tree().process_frame

func until(predicate: Callable, deadline: int = 0) -> bool:
	if deadline == 0: deadline = Time.get_ticks_msec() + wait_msec
	while Time.get_ticks_msec() < deadline:
		if predicate.call(): return true
		await get_tree().process_frame
	return check(false, "required physical/native stage before deadline seq %d" % seq)

func check(ok: bool, message: String) -> bool:
	checks += 1
	if not ok: failures.append(message)
	return ok

func finish() -> void:
	if finished: return
	finished = true
	BridgeClient.set_process(false)
	BridgeClient._reconnect_timer.stop()
	BridgeClient._socket.close()
	if is_instance_valid(player):
		player.queue_free()
		await frames(3)
	for failure in failures: printerr("FAIL: " + failure)
	if failures.is_empty(): print("godot_domain_integration: OK — %d checks passed." % checks)
	else: printerr("godot_domain_integration: %d failures / %d checks." % [failures.size(), checks])
	get_tree().quit(0 if failures.is_empty() else 1)


func setup_submit(text: String, agent: String) -> Dictionary:
	await until(func(): return BridgeClient.character_snapshot(agent).get("execution_kind") == "working" and BridgeClient.character_snapshot(agent).get("pending", "").is_empty())
	composer.text = text
	composer.text_changed.emit(text)
	var ids: Array[String] = []
	var listener := func(id: String, reason: String, request: String):
		if id == agent and reason == "project_setup": ids.append(request)
	GameEvents.character_changed.connect(listener)
	await click(npc_hud.get_node("Panel/Margin/Rows/Actions/Prepare"))
	await until(func(): return not ids.is_empty())
	GameEvents.character_changed.disconnect(listener)
	var output: String = BridgeClient.character_snapshot(agent).get("setup_output", "")
	var body: RichTextLabel = npc_hud.get_node("Panel/Margin/Rows/BodyLabel")
	check(body.get_parsed_text().contains(output) and not output.is_empty(), "typed setup output rendered")
	return {"request_id": ids[0], "agent_id": agent, "assistant": output}
