extends SceneTree
## Load the generated missionary h-scene and capture each of the 4 phased
## animations so we can SEE it play. Run WITHOUT --headless (needs a GPU frame).

const ImporterScript = preload("res://scripts/spine_importer.gd")


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)

	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/spine/hmissionary.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	# parts are in image space (1152x768), y-up. After importer's Y negation the
	# scene sits around y -768..0, so shift down by 768*s and center x.
	var s := 0.62
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640 - 576 * s, 360 + 384 * s)
	world.add_child(importer)

	await process_frame
	await process_frame

	var ap := importer.animation_player as AnimationPlayer
	if ap == null:
		print("NO AnimationPlayer")
		quit()
		return
	print("clips: ", ap.get_animation_list())

	# one representative frame per phase (mid-thrust)
	var shots := [
		{"clip": "1_insert", "t": 1.1, "n": "_hm_1_insert"},
		{"clip": "2_thrust", "t": 0.25, "n": "_hm_2_thrust"},
		{"clip": "3_speedup", "t": 0.12, "n": "_hm_3_speedup"},
		{"clip": "4_climax", "t": 2.2, "n": "_hm_4_climax"},
	]
	for shot in shots:
		if not ap.has_animation(shot.clip):
			print("missing clip ", shot.clip)
			continue
		ap.play(shot.clip)
		ap.seek(shot.t, true)
		ap.advance(0.0)
		await process_frame
		await process_frame
		get_root().get_texture().get_image().save_png("res://captures/%s.png" % shot.n)
		print("saved ", shot.n)
	quit()
