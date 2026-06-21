extends SceneTree
## Verify hscene2: capture the insertion OUT vs IN extremes (obvious in/out) and
## a thrust frame, plus confirm the UI buttons exist.

func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var node := (load("res://hscene2.tscn") as PackedScene).instantiate()
	root.add_child(node)
	await process_frame
	await process_frame

	var ap: AnimationPlayer = node.get("ap")
	if ap == null:
		print("NO AnimationPlayer"); quit(); return
	print("clips: ", ap.get_animation_list())

	# count UI buttons
	var n_btn := 0
	for c in node.find_children("*", "Button", true, false):
		n_btn += 1
	print("buttons: ", n_btn)

	# 2_thrust: out extreme (phase ~0) vs in extreme (phase ~half-cycle)
	var shots := [
		{"clip": "1_insert", "t": 0.0, "n": "_h2_out"},
		{"clip": "1_insert", "t": 1.4, "n": "_h2_in"},
		{"clip": "2_thrust", "t": 0.25, "n": "_h2_thrust"},
		{"clip": "4_climax", "t": 2.2, "n": "_h2_climax"},
	]
	for s in shots:
		if not ap.has_animation(s.clip):
			print("missing ", s.clip); continue
		ap.play(s.clip); ap.seek(s.t, true); ap.advance(0.0)
		await process_frame
		await process_frame
		get_root().get_texture().get_image().save_png("res://captures/%s.png" % s.n)
		print("saved ", s.n)
	quit()
