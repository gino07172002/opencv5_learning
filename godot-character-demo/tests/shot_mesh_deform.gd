extends SceneTree
## Verify the EXTENDED importer renders a mesh attachment and applies the deform
## timeline. Capture rest (t=0) vs squash-peak.

const ImporterScript = preload("res://scripts/spine_importer.gd")

func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)
	var imp := ImporterScript.new()
	imp.spine_json_path = "res://assets/spine/hmesh_test.spine.json"
	imp.draw_gizmos = false
	imp.autoplay = false
	var s := 0.7
	imp.scale = Vector2(s, s)
	imp.position = Vector2(640 - 576 * s, 360 + 384 * s)
	world.add_child(imp)
	await process_frame
	await process_frame

	var ap: AnimationPlayer = imp.animation_player
	if ap == null:
		print("NO AnimationPlayer"); quit(); return
	print("clips: ", ap.get_animation_list())

	for shot in [{"t": 0.0, "n": "_md_rest"}, {"t": 0.3, "n": "_md_squash"}]:
		ap.play("squash"); ap.seek(shot.t, true); ap.advance(0.0)
		await process_frame
		await process_frame
		get_root().get_texture().get_image().save_png("res://captures/%s.png" % shot.n)
		print("saved ", shot.n)
	quit()
