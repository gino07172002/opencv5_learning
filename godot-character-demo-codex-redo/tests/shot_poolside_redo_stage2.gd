extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://captures"))

	var world := Node2D.new()
	root.add_child(world)

	var bg := Sprite2D.new()
	bg.texture = load("res://assets/poolside_redo/clean_background.png")
	bg.centered = true
	bg.position = Vector2(1024 * 0.5, 1536 * 0.5)
	world.add_child(bg)

	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside_redo/spine/poolside_redo.spine.json"
	importer.draw_gizmos = true
	importer.autoplay = false
	importer.facing = 0
	world.add_child(importer)

	world.scale = Vector2(0.45, 0.45)
	world.position = Vector2(640 - 1024 * 0.45 * 0.5, 12)

	await process_frame
	await process_frame
	await RenderingServer.frame_post_draw
	var err := root.get_texture().get_image().save_png("res://captures/poolside_redo_stage2_rest.png")
	if err != OK:
		push_error("Failed to save stage2 capture: " + error_string(err))
		quit(1)
		return
	print("saved res://captures/poolside_redo_stage2_rest.png")
	quit(0)
