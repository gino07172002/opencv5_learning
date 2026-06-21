extends SceneTree

const SAMPLES := [
	{"clip": "run", "time": 0.175},
	{"clip": "attack", "time": 0.38},
	{"clip": "kneeling", "time": 0.8},
	{"clip": "defeat", "time": 1.15},
]

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame

	for sample in SAMPLES:
		scene.set_preview_clip(String(sample.clip), float(sample.time))
		await process_frame
		var authored_bounds := _visible_bounds(scene.character.part_nodes)
		var imported_bounds := _visible_bounds(scene.imported_character.part_nodes)
		print(
			String(sample.clip),
			" authored=", authored_bounds,
			" imported=", imported_bounds
		)
		_check(
			authored_bounds.position.x >= 372.0,
			String(sample.clip) + " authored figure stays clear of controls"
		)
		_check(
			imported_bounds.end.x <= 1278.0,
			String(sample.clip) + " imported figure stays inside viewport"
		)

	if failures == 0:
		print("PASS comparison layout")
	scene.queue_free()
	await process_frame
	quit(failures)


func _visible_bounds(parts: Dictionary) -> Rect2:
	var bounds := Rect2()
	var initialized := false
	for part in parts.values():
		var sprite := part as Sprite2D
		if sprite == null or not sprite.visible or sprite.texture == null:
			continue
		var local_rect := sprite.get_rect()
		for corner in [
			local_rect.position,
			Vector2(local_rect.end.x, local_rect.position.y),
			local_rect.end,
			Vector2(local_rect.position.x, local_rect.end.y),
		]:
			var point := sprite.to_global(corner)
			if not initialized:
				bounds = Rect2(point, Vector2.ZERO)
				initialized = true
			else:
				bounds = bounds.expand(point)
	return bounds


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
