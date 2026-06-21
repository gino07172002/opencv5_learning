extends SceneTree

const REQUIRED_ROTATION_BONES := [
	"hips", "chest", "head",
	"upper_arm_front", "lower_arm_front",
	"upper_arm_back", "lower_arm_back",
	"upper_leg_front", "lower_leg_front", "foot_front",
	"upper_leg_back", "lower_leg_back", "foot_back",
]

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var player := scene.character.animation_player as AnimationPlayer

	for clip_name in ["idle", "walk", "run", "attack", "kneeling", "defeat"]:
		var animation := player.get_animation(clip_name)
		for bone_name in REQUIRED_ROTATION_BONES:
			_check(_has_suffix(animation, "/" + bone_name + ":rotation"), "%s rotates %s" % [clip_name, bone_name])
		var has_scale_track := false
		for track_index in range(animation.get_track_count()):
			has_scale_track = has_scale_track or String(animation.track_get_path(track_index)).ends_with(":scale")
		_check(not has_scale_track, clip_name + " has no scale deformation")

	var kneeling := player.get_animation("kneeling")
	_check(_number_range(kneeling, "/lower_leg_front:rotation") >= deg_to_rad(55.0), "kneeling bends front knee at least 55 degrees")
	_check(_vector_y_range(kneeling, "/root:position") >= 200.0, "kneeling lowers hips at least 200 pixels")
	_check(
		absf(_number_delta(kneeling, "/upper_leg_back:rotation")) >= deg_to_rad(5.0),
		"kneeling moves rear thigh toward the floor"
	)

	var defeat := player.get_animation("defeat")
	_check(_number_range(defeat, "/root:rotation") <= deg_to_rad(50.0), "defeat avoids whole-body 70 degree board rotation")
	_check(_number_range(defeat, "/chest:rotation") >= deg_to_rad(20.0), "defeat has independent chest collapse")

	if failures == 0:
		print("PASS animation rig")
	scene.queue_free()
	await process_frame
	quit(failures)


func _has_suffix(animation: Animation, suffix: String) -> bool:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return true
	return false


func _number_range(animation: Animation, suffix: String) -> float:
	for track_index in range(animation.get_track_count()):
		if not String(animation.track_get_path(track_index)).ends_with(suffix):
			continue
		var values: Array[float] = []
		for key_index in range(animation.track_get_key_count(track_index)):
			values.append(float(animation.track_get_key_value(track_index, key_index)))
		return values.max() - values.min()
	return 0.0


func _number_delta(animation: Animation, suffix: String) -> float:
	for track_index in range(animation.get_track_count()):
		if not String(animation.track_get_path(track_index)).ends_with(suffix):
			continue
		var first := float(animation.track_get_key_value(track_index, 0))
		var last_index := animation.track_get_key_count(track_index) - 1
		return float(animation.track_get_key_value(track_index, last_index)) - first
	return 0.0


func _vector_y_range(animation: Animation, suffix: String) -> float:
	for track_index in range(animation.get_track_count()):
		if not String(animation.track_get_path(track_index)).ends_with(suffix):
			continue
		var values: Array[float] = []
		for key_index in range(animation.track_get_key_count(track_index)):
			values.append((animation.track_get_key_value(track_index, key_index) as Vector2).y)
		return values.max() - values.min()
	return 0.0


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
