extends SceneTree
## Windowed render of the POC-A Spine importer so we can SEE the imported
## skeleton (per CLAUDE.md: verify visually before claiming it works).
## Run WITHOUT --headless.

const ImporterScript = preload("res://scripts/spine_importer.gd")


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)

	var importer := ImporterScript.new()
	# The exporter's Y-up compensation bone (y=768, scaleY=-1) puts the rig
	# around local y 600..1240. Frame that band into the 1280x720 viewport.
	var s := 0.45
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640 - 384 * s, 40 - 600 * s)
	world.add_child(importer)

	await process_frame
	await process_frame

	# Capture a few phases across the swing so we can see it actually moves.
	var ap := importer.animation_player as AnimationPlayer
	if ap and ap.has_animation("Anim_1"):
		for shot in [{"t": 0.0, "n": "_chk_spine_t00"}, {"t": 0.5, "n": "_chk_spine_t05"}, {"t": 1.5, "n": "_chk_spine_t15"}]:
			ap.play("Anim_1")
			ap.seek(shot.t, true)
			ap.advance(0.0)
			await process_frame
			await process_frame
			get_root().get_texture().get_image().save_png("res://captures/%s.png" % shot.n)
			print("saved ", shot.n)
	else:
		get_root().get_texture().get_image().save_png("res://captures/_chk_spine_import.png")
		print("saved _chk_spine_import (no anim)")
	quit(0)
