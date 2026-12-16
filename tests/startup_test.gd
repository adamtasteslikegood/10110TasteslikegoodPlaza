extends Node

## Launches the production main scene the way `godot .` does and asserts that each
## HUD kept its script. A script that fails to parse leaves its node scriptless
## while the process still exits 0, so exit status alone proves nothing (OFFICE-310).
## `scripts/run_headless.py cold_startup` runs this in a copy with no `.godot/`
## import cache, where global `class_name` lookups are not yet registered.

const MAIN := "res://scenes/main.tscn"
const HUDS := {"HUD": "res://scenes/hud/dialogue_panel.gd", "DomainHUD": "res://scenes/hud/domain_panel.gd"}

func _ready() -> void:
	var failures: Array[String] = []
	var packed := load(MAIN) as PackedScene
	if packed == null:
		failures.append("%s loads" % MAIN)
	else:
		var main := packed.instantiate()
		add_child(main)
		await get_tree().process_frame
		for node_name in HUDS:
			var node := main.get_node_or_null(NodePath(node_name))
			var script: Script = node.get_script() if node else null
			if script == null or script.resource_path != HUDS[node_name] or not script.can_instantiate():
				failures.append("%s runs %s" % [node_name, HUDS[node_name]])
	for failure in failures:
		push_error("startup_test: FAILED — " + failure)
	if failures.is_empty():
		print("startup_test: OK — %d checks passed." % HUDS.size())
	get_tree().quit(1 if failures else 0)
