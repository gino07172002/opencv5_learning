extends SceneTree
## Verify the playable hscene3.tscn (buttons + mesh deform) loads and runs.

func _init() -> void:
	call_deferred("_run")

func _run() -> void:
	var node := (load("res://hscene3.tscn") as PackedScene).instantiate()
	root.add_child(node)
	await process_frame
	await process_frame
	var ap: AnimationPlayer = node.get("ap")
	if ap == null:
		print("NO AnimationPlayer"); quit(); return
	print("clips: ", ap.get_animation_list())
	var n_btn := 0
	for c in node.find_children("*", "Button", true, false):
		n_btn += 1
	print("buttons: ", n_btn)
	# let it auto-play a bit, capture
	var e := 0.0
	while e < 1.5:
		await process_frame
		e += 1.0 / 60.0
	get_root().get_texture().get_image().save_png("res://captures/_v3_play.png")
	print("saved _v3_play")
	quit()
