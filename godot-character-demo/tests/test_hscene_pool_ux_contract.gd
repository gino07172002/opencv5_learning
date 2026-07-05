extends SceneTree

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://hscene_pool.tscn") as PackedScene
	_check(packed != null, "poolside scene loads")
	if packed == null:
		quit(failures)
		return

	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	await process_frame

	var bg := scene.get_node_or_null("Bg") as Sprite2D
	_check(bg != null, "background sprite exists")
	if bg != null:
		_check(_covers_viewport(bg), "background covers the full viewport")

	var overlay := scene.get_node_or_null("Overlay")
	_check(overlay != null, "overlay exists")
	if overlay != null:
		_check(overlay.get_node_or_null("ClickPulseLayer") != null, "click pulse layer exists")
		_check(overlay.get_node_or_null("PhaseFlash") != null, "phase flash exists")
		var bar := overlay.get_node_or_null("BarBg") as ColorRect
		_check(bar != null, "progress bar exists")
		if bar != null:
			_check(bar.position.x >= 1220.0, "progress bar is tucked to the right edge")
		var dialogue := overlay.get_node_or_null("DialogueBox") as ColorRect
		_check(dialogue != null, "dialogue box exists")
		if dialogue != null:
			_check(dialogue.position.x >= 170.0, "dialogue box leaves the left background readable")
			_check(dialogue.size.x <= 760.0, "dialogue box avoids covering the whole lower screen")

	if scene.has_method("register_click"):
		scene.register_click()
		await process_frame
		var pulse_layer := scene.get_node_or_null("Overlay/ClickPulseLayer")
		_check(
			pulse_layer != null and pulse_layer.get_child_count() > 0,
			"register_click spawns visible feedback"
		)

	if failures == 0:
		print("PASS poolside ux contract")
	scene.queue_free()
	await process_frame
	quit(failures)


func _covers_viewport(bg: Sprite2D) -> bool:
	if bg.texture == null:
		return false
	var size := bg.texture.get_size() * bg.scale.abs()
	var top_left := bg.global_position
	if bg.centered:
		top_left -= size * 0.5
	var rect := Rect2(top_left, size)
	var viewport := Rect2(Vector2.ZERO, Vector2(1280.0, 720.0))
	return rect.encloses(viewport)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
