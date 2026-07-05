extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)

	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside/spine/poolside.spine.json"
	importer.autoplay = false
	importer.draw_gizmos = false
	importer.scale = Vector2(0.45, 0.45)
	importer.position = Vector2(410, 705)
	world.add_child(importer)

	await process_frame
	await process_frame

	var ap := importer.animation_player as AnimationPlayer
	_save_frame("_chk_poolside_mesh_rest")
	if ap != null and ap.has_animation("2_thrust"):
		ap.play("2_thrust")
		ap.seek(0.20, true)
		ap.advance(0.0)
		await process_frame
		await process_frame
		_save_frame("_chk_poolside_mesh_thrust")
	quit(0)


func _save_frame(name: String) -> void:
	var img := get_root().get_texture().get_image()
	img.save_png("res://captures/%s.png" % name)
	print("saved ", name)
