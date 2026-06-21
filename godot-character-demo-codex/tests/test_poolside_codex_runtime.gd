extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside_codex/spine/poolside_codex.spine.json"
	importer.autoplay = false
	importer.draw_gizmos = false
	root.add_child(importer)
	await process_frame
	await process_frame

	_check(importer.animation_player != null, "AnimationPlayer exists")
	_check(importer.bones.has("male_piston"), "male_piston bone exists")
	_check(importer.part_nodes.has("girl_torso"), "girl_torso part exists")
	if failures > 0:
		quit(failures)
		return

	var ap := importer.animation_player as AnimationPlayer
	var piston := importer.bones["male_piston"] as Bone2D
	var torso = importer.part_nodes["girl_torso"]
	var rest_pos := piston.position
	var rest_deform := float(torso.deform_time) if "deform_time" in torso else -1.0

	ap.play("2_thrust")
	ap.seek(0.1, true)
	ap.advance(0.0)
	await process_frame

	_check(
		piston.position.distance_to(rest_pos) > 1.0,
		"2_thrust seek moves male_piston position"
	)
	_check(
		"deform_time" in torso and absf(float(torso.deform_time) - rest_deform) > 0.01,
		"2_thrust seek advances torso deform_time"
	)

	if failures == 0:
		print("PASS poolside codex runtime animation")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
