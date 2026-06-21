extends SceneTree

var failures := 0
var rig


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	rig = scene.character
	var player := rig.animation_player as AnimationPlayer
	var walk := player.get_animation("walk")
	var run := player.get_animation("run")

	_check(_key_count(walk, "/root:position") == 9, "walk has eight poses plus closing key")
	_check(_key_count(run, "/root:position") == 13, "run has twelve poses plus closing key")
	_check(_has_suffix(walk, "/foot_front:rotation"), "walk rotates front foot")
	_check(_has_suffix(walk, "/foot_back:rotation"), "walk rotates back foot")
	_check(_has_suffix(run, "/foot_front:rotation"), "run rotates front foot")
	_check(_has_suffix(run, "/foot_back:rotation"), "run rotates back foot")
	_check(_vector_y_range(run, "/root:position") >= 34.0, "run has a clear compression and flight arc")
	_check(_number_range(walk, "/upper_leg_front:rotation") <= deg_to_rad(44.0), "walk stride stays below run-sized splits")
	_check(
		is_equal_approx(
			_vector_y_at_key(walk, "/root:position", 8),
			_vector_y_at_key(walk, "/root:position", 0)
		),
		"walk closing contact matches first contact"
	)
	_check(
		_number_range(run, "/lower_leg_front:rotation")
		> _number_range(walk, "/lower_leg_front:rotation") + deg_to_rad(20.0),
		"run recovery knee flexes more than walk"
	)
	_check(
		_upper_arm_world_range(run, "front", 13)
		> _upper_arm_world_range(walk, "front", 9) + 10.0,
		"run arm drive is stronger than walk"
	)
	_check(
		_number_range(walk, "/hips:rotation") <= deg_to_rad(7.0),
		"walk pelvis rotation stays subtle"
	)
	_check(
		_number_range(run, "/hips:rotation") <= deg_to_rad(10.0),
		"run pelvis rotation avoids excessive rocking"
	)
	_check(
		_world_rotation_delta_range(walk, ["/hips:rotation", "/chest:rotation"], 9)
		<= 4.0,
		"walk torso stays upright without side-to-side pitching"
	)
	_check(
		_world_rotation_delta_max(walk, ["/hips:rotation", "/chest:rotation"], 9)
		<= 0.0,
		"walk torso keeps a slight forward bias"
	)
	_check(
		_world_rotation_delta_max(run, ["/hips:rotation", "/chest:rotation"], 13)
		<= -6.0,
		"run torso keeps a forward lean through the whole cycle"
	)
	_check(
		_world_rotation_delta_range(run, ["/hips:rotation", "/chest:rotation"], 13)
		<= 5.0,
		"run torso lean stays stable instead of rocking backward"
	)
	_check(
		_world_rotation_delta_range(
			run,
			["/hips:rotation", "/chest:rotation", "/head:rotation"],
			13
		) <= 4.0,
		"run head stays visually stable while the body cycles"
	)
	for clip_info in [
		{"clip": walk, "keys": 9, "label": "walk"},
		{"clip": run, "keys": 13, "label": "run"},
	]:
		for key_index in range(clip_info.keys):
			for side in ["front", "back"]:
				_check(
					_knee_bend_degrees(clip_info.clip, side, key_index) <= 0.0,
					"%s %s knee key %d bends toward the rear" % [
						clip_info.label, side, key_index
					]
				)
	for key_index in range(7):
		_check(
			absf(
				_upper_leg_world_angle_degrees(run, "front", key_index)
				- _upper_leg_world_angle_degrees(run, "back", key_index + 6)
			) <= 3.0,
			"run thigh pose %d matches after leg exchange" % key_index
		)
		_check(
			absf(
				_knee_bend_degrees(run, "front", key_index)
				- _knee_bend_degrees(run, "back", key_index + 6)
			) <= 3.0,
			"run knee pose %d matches after leg exchange" % key_index
		)
	_check(
		_knee_bend_degrees(run, "back", 1) <= -80.0,
		"run first-half recovery knee folds behind the body"
	)
	_check(
		_knee_bend_degrees(run, "front", 7) <= -80.0,
		"run second-half recovery knee folds behind the body"
	)
	_check(
		_knee_bend_degrees(walk, "back", 2) <= -50.0,
		"walk first-half recovery knee folds behind the body"
	)
	_check(
		_knee_bend_degrees(walk, "front", 6) <= -50.0,
		"walk second-half recovery knee folds behind the body"
	)
	for sample in [
		{"clip": walk, "key": 0, "side": "front", "minimum": 15.0, "maximum": 45.0, "label": "walk front contact"},
		{"clip": walk, "key": 4, "side": "back", "minimum": 80.0, "maximum": 120.0, "label": "walk back contact"},
		{"clip": run, "key": 0, "side": "front", "minimum": 15.0, "maximum": 45.0, "label": "run front contact"},
		{"clip": run, "key": 6, "side": "back", "minimum": 80.0, "maximum": 120.0, "label": "run back contact"},
	]:
		var shoe_angle := _shoe_world_delta_degrees(sample.clip, sample.side, sample.key)
		_check(
			shoe_angle >= sample.minimum and shoe_angle <= sample.maximum,
			sample.label + " shoe points screen-left"
		)
	for clip_info in [{"clip": walk, "keys": 9, "label": "walk"}, {"clip": run, "keys": 13, "label": "run"}]:
		for key_index in range(clip_info.keys):
			var front_angle := _shoe_world_delta_degrees(clip_info.clip, "front", key_index)
			var back_angle := _shoe_world_delta_degrees(clip_info.clip, "back", key_index)
			_check(
				front_angle >= -40.0 and front_angle <= 50.0,
				"%s front shoe key %d avoids ankle inversion" % [clip_info.label, key_index]
			)
			_check(
				back_angle >= 40.0 and back_angle <= 120.0,
				"%s back shoe key %d compensates its vertical source art" % [clip_info.label, key_index]
			)

	player.play("walk")
	player.seek(0.0, true)
	await process_frame
	_check(_front_foot_tip_is_left_of_hip(), "walk first contact reaches screen-left in native facing")
	player.play("run")
	player.seek(0.0, true)
	await process_frame
	_check(_front_foot_tip_is_left_of_hip(), "run first contact reaches screen-left in native facing")
	for sample in [
		{"clip": "walk", "time": 0.0, "label": "walk contact 1"},
		{"clip": "walk", "time": 0.125, "label": "walk down 1"},
		{"clip": "walk", "time": 0.25, "label": "walk passing 1"},
		{"clip": "walk", "time": 0.375, "label": "walk up 1"},
		{"clip": "walk", "time": 0.5, "label": "walk contact 2"},
		{"clip": "walk", "time": 0.625, "label": "walk down 2"},
		{"clip": "walk", "time": 0.75, "label": "walk passing 2"},
		{"clip": "walk", "time": 0.875, "label": "walk up 2"},
		{"clip": "run", "time": 0.0, "label": "run contact 1"},
		{"clip": "run", "time": 0.0583, "label": "run compression 1"},
		{"clip": "run", "time": 0.1167, "label": "run passing 1"},
		{"clip": "run", "time": 0.175, "label": "run push 1"},
		{"clip": "run", "time": 0.35, "label": "run contact 2"},
		{"clip": "run", "time": 0.4083, "label": "run compression 2"},
		{"clip": "run", "time": 0.4667, "label": "run passing 2"},
		{"clip": "run", "time": 0.525, "label": "run push 2"},
	]:
		scene.set_preview_clip(sample.clip, sample.time)
		player.pause()
		await process_frame
		_check(absf(680.0 - _lowest_shoe_bottom()) <= 4.0, sample.label + " keeps one shoe grounded")
	for sample in [
		{"time": 0.2333, "label": "run flight 1"},
		{"time": 0.2917, "label": "run flight 2"},
		{"time": 0.5833, "label": "run flight 3"},
		{"time": 0.6417, "label": "run flight 4"},
	]:
		scene.set_preview_clip("run", sample.time)
		player.pause()
		await process_frame
		_check(680.0 - _lowest_shoe_bottom() >= 25.0, sample.label + " has both shoes airborne")

	if failures == 0:
		print("PASS locomotion cycle")
	scene.queue_free()
	await process_frame
	quit(failures)


func _key_count(animation: Animation, suffix: String) -> int:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return animation.track_get_key_count(track_index)
	return 0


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


func _vector_y_range(animation: Animation, suffix: String) -> float:
	for track_index in range(animation.get_track_count()):
		if not String(animation.track_get_path(track_index)).ends_with(suffix):
			continue
		var values: Array[float] = []
		for key_index in range(animation.track_get_key_count(track_index)):
			values.append((animation.track_get_key_value(track_index, key_index) as Vector2).y)
		return values.max() - values.min()
	return 0.0


func _vector_y_at_key(animation: Animation, suffix: String, key_index: int) -> float:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return (animation.track_get_key_value(track_index, key_index) as Vector2).y
	return -INF


func _rotation_value(animation: Animation, suffix: String, key_index: int) -> float:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return float(animation.track_get_key_value(track_index, key_index))
	return 0.0


func _rotation_delta_degrees(animation: Animation, suffix: String, key_index: int) -> float:
	var bone_name := suffix.trim_prefix("/").trim_suffix(":rotation")
	var rest_transform: Transform2D = rig.rest_local[bone_name]
	return rad_to_deg(_rotation_value(animation, suffix, key_index) - rest_transform.get_rotation())


func _shoe_world_delta_degrees(animation: Animation, side: String, key_index: int) -> float:
	return (
		_rotation_delta_degrees(animation, "/hips:rotation", key_index)
		+ _rotation_delta_degrees(animation, "/upper_leg_%s:rotation" % side, key_index)
		+ _rotation_delta_degrees(animation, "/lower_leg_%s:rotation" % side, key_index)
		+ _rotation_delta_degrees(animation, "/foot_%s:rotation" % side, key_index)
	)


func _upper_leg_world_angle_degrees(animation: Animation, side: String, key_index: int) -> float:
	var rest_transform: Transform2D = rig.rest_global["upper_leg_%s" % side]
	return (
		rad_to_deg(rest_transform.get_rotation())
		+ _rotation_delta_degrees(animation, "/hips:rotation", key_index)
		+ _rotation_delta_degrees(animation, "/upper_leg_%s:rotation" % side, key_index)
	)


func _upper_arm_world_range(animation: Animation, side: String, key_count: int) -> float:
	var values: Array[float] = []
	var rest_transform: Transform2D = rig.rest_global["upper_arm_%s" % side]
	for key_index in range(key_count):
		values.append(
			rad_to_deg(rest_transform.get_rotation())
			+ _rotation_delta_degrees(animation, "/hips:rotation", key_index)
			+ _rotation_delta_degrees(animation, "/chest:rotation", key_index)
			+ _rotation_delta_degrees(animation, "/upper_arm_%s:rotation" % side, key_index)
		)
	return values.max() - values.min()


func _world_rotation_delta_range(
	animation: Animation,
	track_suffixes: Array,
	key_count: int
) -> float:
	var values := _world_rotation_deltas(animation, track_suffixes, key_count)
	return values.max() - values.min()


func _world_rotation_delta_max(
	animation: Animation,
	track_suffixes: Array,
	key_count: int
) -> float:
	return _world_rotation_deltas(animation, track_suffixes, key_count).max()


func _world_rotation_deltas(
	animation: Animation,
	track_suffixes: Array,
	key_count: int
) -> Array[float]:
	var values: Array[float] = []
	for key_index in range(key_count):
		var total := 0.0
		for suffix in track_suffixes:
			total += _rotation_delta_degrees(animation, String(suffix), key_index)
		values.append(total)
	return values


func _knee_bend_degrees(animation: Animation, side: String, key_index: int) -> float:
	var local_angle := rad_to_deg(
		_rotation_value(animation, "/lower_leg_%s:rotation" % side, key_index)
	)
	return wrapf(local_angle + 180.0, 0.0, 360.0) - 180.0


func _front_foot_tip_is_left_of_hip() -> bool:
	var upper_leg := rig.bones["upper_leg_front"] as Bone2D
	var foot := rig.bones["foot_front"] as Bone2D
	var foot_tip := foot.global_transform * Vector2(foot.length, 0.0)
	return foot_tip.x < upper_leg.global_position.x


func _lowest_shoe_bottom() -> float:
	return maxf(
		_sprite_opaque_bottom(rig.part_nodes["front_foot"]),
		_sprite_opaque_bottom(rig.part_nodes["back_foot"])
	)


func _sprite_opaque_bottom(sprite: Sprite2D) -> float:
	var image := sprite.texture.get_image()
	var half_size := Vector2(image.get_width(), image.get_height()) * 0.5
	var bottom := -INF
	for y in range(image.get_height()):
		for x in range(image.get_width()):
			if image.get_pixel(x, y).a < 0.1:
				continue
			var screen_point := sprite.global_transform * (Vector2(x, y) - half_size)
			bottom = maxf(bottom, screen_point.y)
	return bottom


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
