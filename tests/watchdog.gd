extends RefCounted
## Wall-clock watchdog for headless test scenes.
##
## A SceneTreeTimer counts game time: --fixed-fps runs frames unthrottled, so
## it can fire before its seconds of real time pass, and a slow --time-scale
## lets a hung run wait far longer. This checks a real-time deadline on the
## tree's process_frame, which also fires while the tree is paused, unlike a
## normally pausable node's _process. expire runs once.

static func start(test: Node, seconds: float, expire: Callable) -> void:
	var deadline := Time.get_ticks_msec() + roundi(seconds * 1000.0)
	var expired := [false]
	test.get_tree().process_frame.connect(func() -> void:
		if expired[0] or Time.get_ticks_msec() < deadline:
			return
		expired[0] = true
		expire.call()
	)
