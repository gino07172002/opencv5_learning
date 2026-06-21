extends SceneTree
## Load the real playable hscene.tscn and capture frames while it auto-sequences
## through the 4 phases — proves the interactive scene works end to end.

func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene: PackedScene = load("res://hscene.tscn")
	var node := scene.instantiate()
	root.add_child(node)
	await process_frame
	await process_frame

	# sample across the auto-sequence: insert, thrust, speedup, climax
	var marks := [
		{"wait": 0.4, "n": "_play_insert"},
		{"wait": 1.6, "n": "_play_thrust"},
		{"wait": 4.2, "n": "_play_speedup"},
		{"wait": 4.2, "n": "_play_climax"},
	]
	for mk in marks:
		var elapsed := 0.0
		while elapsed < mk.wait:
			await process_frame
			elapsed += 1.0 / 60.0
		get_root().get_texture().get_image().save_png("res://captures/%s.png" % mk.n)
		print("saved ", mk.n)
	quit()
