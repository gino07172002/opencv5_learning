extends SceneTree

const CAPTURES := [
	{"name": "idle", "time": 0.5},
	{"name": "walk_pose_01_contact", "clip": "walk", "time": 0.0},
	{"name": "walk_pose_02_down", "clip": "walk", "time": 0.125},
	{"name": "walk_pose_03_passing", "clip": "walk", "time": 0.25},
	{"name": "walk_pose_04_up", "clip": "walk", "time": 0.375},
	{"name": "walk_pose_05_contact", "clip": "walk", "time": 0.5},
	{"name": "walk_pose_06_down", "clip": "walk", "time": 0.625},
	{"name": "walk_pose_07_passing", "clip": "walk", "time": 0.75},
	{"name": "walk_pose_08_up", "clip": "walk", "time": 0.875},
	{"name": "run_pose_01_contact", "clip": "run", "time": 0.0},
	{"name": "run_pose_02_compression", "clip": "run", "time": 0.0583},
	{"name": "run_pose_03_passing", "clip": "run", "time": 0.1167},
	{"name": "run_pose_04_push", "clip": "run", "time": 0.175},
	{"name": "run_pose_05_flight", "clip": "run", "time": 0.2333},
	{"name": "run_pose_06_flight", "clip": "run", "time": 0.2917},
	{"name": "run_pose_07_contact", "clip": "run", "time": 0.35},
	{"name": "run_pose_08_compression", "clip": "run", "time": 0.4083},
	{"name": "run_pose_09_passing", "clip": "run", "time": 0.4667},
	{"name": "run_pose_10_push", "clip": "run", "time": 0.525},
	{"name": "run_pose_11_flight", "clip": "run", "time": 0.5833},
	{"name": "run_pose_12_flight", "clip": "run", "time": 0.6417},
	{"name": "attack_anticipation", "clip": "attack", "time": 0.18},
	{"name": "attack_strike", "clip": "attack", "time": 0.38},
	{"name": "attack_recovery", "clip": "attack", "time": 0.65},
	{"name": "kneeling_mid", "clip": "kneeling", "time": 0.55},
	{"name": "kneeling", "time": 0.79},
	{"name": "defeat_mid", "clip": "defeat", "time": 0.75},
	{"name": "defeat", "time": 1.14},
	{"name": "idle_skeleton", "clip": "idle", "time": 0.5, "skeleton": true},
	{"name": "walk_contact_skeleton", "clip": "walk", "time": 0.0, "skeleton": true},
	{"name": "walk_passing_skeleton", "clip": "walk", "time": 0.25, "skeleton": true},
	{"name": "run_compression_skeleton", "clip": "run", "time": 0.0583, "skeleton": true},
	{"name": "run_flight_skeleton", "clip": "run", "time": 0.2917, "skeleton": true},
	{"name": "kneeling_skeleton", "clip": "kneeling", "time": 0.79, "skeleton": true},
]


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://main.tscn") as PackedScene
	if packed == null:
		push_error("Cannot load main scene for capture")
		quit(1)
		return
	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://captures"))

	for capture in CAPTURES:
		var clip_name: String = capture.get("clip", capture.name)
		scene.character.set_skeleton_visible(bool(capture.get("skeleton", false)))
		scene.set_preview_clip(clip_name, capture.time)
		scene.character.animation_player.pause()
		await process_frame
		await RenderingServer.frame_post_draw
		var image := root.get_texture().get_image()
		var path := "res://captures/%s.png" % capture.name
		var error := image.save_png(path)
		if error != OK:
			push_error("Failed to save " + path + ": " + error_string(error))
			quit(1)
			return
		print("CAPTURE ", path, " ", image.get_width(), "x", image.get_height())

	scene.queue_free()
	await process_frame
	quit()
