extends SceneTree
## Codex-owned Stage 3 visual QA. Loads only assets/poolside_codex and captures
## the four rhythm phases plus the bones-only comparison.

const ImporterScript = preload("res://scripts/spine_importer.gd")

const SHOTS := [
	{"clip": "1_insert", "time": 0.0, "name": "poolside_codex_stage3_1_insert"},
	{"clip": "2_thrust", "time": 0.1, "name": "poolside_codex_stage3_2_thrust_mesh"},
	{"clip": "3_speedup", "time": 0.0588, "name": "poolside_codex_stage3_3_speedup"},
	{"clip": "4_climax", "time": 0.0417, "name": "poolside_codex_stage3_4_climax"},
	{"clip": "stage3_bones_only", "time": 0.1, "name": "poolside_codex_stage3_bones_only"},
	{"clip": "2_thrust", "time": 0.1, "name": "poolside_codex_stage3_parts_only", "parts_only": true},
]

var label: Label


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)

	var background := Sprite2D.new()
	background.name = "PoolsideCodexBackground"
	background.centered = false
	background.texture = load("res://assets/poolside_codex/background.png")
	background.scale = Vector2(720.0 / 1536.0, 720.0 / 1536.0)
	background.modulate = Color(1, 1, 1, 0.35)
	background.z_index = 0
	world.add_child(background)

	var importer := ImporterScript.new()
	importer.name = "PoolsideCodexImporter"
	importer.spine_json_path = "res://assets/poolside_codex/spine/poolside_codex.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	var s := 720.0 / 1536.0
	importer.scale = Vector2(s, s)
	importer.position = Vector2.ZERO
	importer.z_index = 10
	world.add_child(importer)

	var layer := CanvasLayer.new()
	root.add_child(layer)
	label = Label.new()
	label.position = Vector2(18, 18)
	label.add_theme_color_override("font_color", Color.WHITE)
	label.add_theme_color_override("font_shadow_color", Color.BLACK)
	label.add_theme_constant_override("shadow_offset_x", 2)
	label.add_theme_constant_override("shadow_offset_y", 2)
	label.add_theme_font_size_override("font_size", 24)
	layer.add_child(label)

	await process_frame
	await process_frame

	var ap := importer.animation_player as AnimationPlayer
	if ap == null:
		print("NO AnimationPlayer")
		quit(1)
		return
	print("clips: ", ap.get_animation_list())

	for shot in SHOTS:
		var clip := String(shot["clip"])
		if not ap.has_animation(clip):
			print("missing clip: ", clip)
			quit(1)
			return
		var parts_only := bool(shot.get("parts_only", false))
		background.visible = not parts_only
		label.text = "Codex Stage 3: %s @ %.3fs%s" % [
			clip,
			float(shot["time"]),
			" parts-only" if parts_only else "",
		]
		ap.play(clip)
		ap.seek(float(shot["time"]), true)
		ap.advance(0.0)
		await process_frame
		await process_frame
		var out_path := "res://captures/%s.png" % String(shot["name"])
		get_root().get_texture().get_image().save_png(out_path)
		print("saved ", out_path)

	quit(0)
