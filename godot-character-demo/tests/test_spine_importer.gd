extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")
const REQUIRED_CLIPS := ["idle", "walk", "run", "attack", "kneeling", "defeat"]

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/spine/character.spine.json"
	importer.autoplay = false
	importer.draw_gizmos = false
	root.add_child(importer)
	await process_frame
	await process_frame

	_check(importer.skeleton != null, "importer creates Skeleton2D")
	_check(importer.bones.size() >= 18, "importer creates humanoid bones")
	_check(importer.part_nodes.size() == 21, "importer creates all region attachments")
	_check(
		importer.part_nodes.get("front_lower_leg") is Sprite2D,
		"importer creates real Sprite2D attachments"
	)
	if importer.part_nodes.has("front_lower_leg"):
		_check(
			importer.part_nodes.front_lower_leg.get_parent().name == "lower_leg_front",
			"attachment is parented to its slot bone"
		)

	for clip_name in REQUIRED_CLIPS:
		_check(importer.animation_player.has_animation(clip_name), "imported animation " + clip_name)
	_check(importer.play_clip("walk", 0.0), "play_clip accepts imported clip")
	_check(importer.current_clip() == "walk", "current_clip reports imported clip")
	importer.set_speed_scale(1.5)
	_check(is_equal_approx(importer.animation_player.speed_scale, 1.5), "speed scale is applied")
	importer.set_facing(1)
	var right_scale := importer.scale.x
	importer.set_facing(-1)
	var left_scale := importer.scale.x
	_check(right_scale * left_scale < 0.0, "left and right facing use opposite scale signs")

	var walk := importer.animation_player.get_animation("walk")
	_check(_has_suffix(walk, ":position"), "translate timeline becomes position track")
	_check(_has_suffix(walk, ":scale"), "scale timeline becomes scale track")

	if failures == 0:
		print("PASS spine importer")
	importer.queue_free()
	await process_frame
	quit(failures)


func _has_suffix(animation: Animation, suffix: String) -> bool:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return true
	return false


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
