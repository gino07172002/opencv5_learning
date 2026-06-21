extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")
const CLIPS := [
	"phase_1_idle",
	"phase_2_beat",
	"phase_3_fast",
	"phase_4_finale",
	"bones_only_comparison",
]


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
	importer.draw_gizmos = false
	importer.autoplay = false
	importer.facing = 0
	world.add_child(importer)

	world.scale = Vector2(0.45, 0.45)
	world.position = Vector2(640 - 1024 * 0.45 * 0.5, 12)

	await process_frame
	await process_frame
	var ap := importer.animation_player as AnimationPlayer
	if ap == null:
		push_error("No AnimationPlayer on redo importer")
		quit(1)
		return

	for clip in CLIPS:
		if not ap.has_animation(clip):
			push_error("Missing animation " + clip)
			quit(1)
			return
		var anim := ap.get_animation(clip)
		ap.play(clip)
		ap.seek(anim.length * 0.25, true)
		ap.advance(0.0)
		await process_frame
		await RenderingServer.frame_post_draw
		var path := "res://captures/poolside_redo_stage3_%s.png" % clip
		var err := root.get_texture().get_image().save_png(path)
		if err != OK:
			push_error("Failed to save " + path + ": " + error_string(err))
			quit(1)
			return
		print("saved ", path)

	quit(0)
