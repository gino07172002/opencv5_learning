extends SceneTree

const SHOTS := [
	{"clip": "idle", "time": 0.5},
	{"clip": "walk", "time": 0.25},
	{"clip": "run", "time": 0.175},
	{"clip": "attack", "time": 0.38},
	{"clip": "kneeling", "time": 0.8},
	{"clip": "defeat", "time": 1.15},
]


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame

	for shot in SHOTS:
		scene.set_preview_clip(String(shot.clip), float(shot.time))
		await process_frame
		await process_frame
		var path := "res://captures/compare_%s.png" % String(shot.clip)
		var error := get_root().get_texture().get_image().save_png(path)
		if error != OK:
			push_error("Failed to save " + path)
			quit(1)
			return
		print("saved ", path)

	scene.queue_free()
	await process_frame
	quit(0)
