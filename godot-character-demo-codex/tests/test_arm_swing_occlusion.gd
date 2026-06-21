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

	for clip_info in [
		{"clip": walk, "keys": 9, "label": "walk"},
		{"clip": run, "keys": 13, "label": "run"},
	]:
		for key_index in range(clip_info.keys):
			for side in ["front", "back"]:
				var elbow_flex := absf(_joint_angle_degrees(
					clip_info.clip, "/lower_arm_%s:rotation" % side, key_index
				))
				_check(
					elbow_flex >= 25.0 and elbow_flex <= 100.0,
					"%s %s elbow key %d stays flexed" % [
						clip_info.label, side, key_index
					]
				)
		_check(
			_number_range(clip_info.clip, "/hand_front:rotation") >= deg_to_rad(8.0),
			clip_info.label + " animates the front wrist"
		)
		_check(
			_number_range(clip_info.clip, "/hand_back:rotation") >= deg_to_rad(8.0),
			clip_info.label + " animates the back wrist"
		)

	for key_index in [0, 1, 4, 5, 6, 7, 10, 11, 12]:
		for side in ["front", "back"]:
			var arm_angle := _upper_arm_world_angle_degrees(run, side, key_index)
			var arm_side := arm_angle - 90.0
			var leg_side := _upper_leg_world_angle_degrees(run, side, key_index) - 90.0
			_check(
				arm_side * leg_side <= 0.0,
				"run %s arm opposes its leg at key %d" % [side, key_index]
			)
			_check(
				arm_angle >= 60.0 and arm_angle <= 128.0,
				"run %s shoulder key %d avoids extreme reach" % [side, key_index]
			)
			_check(
				absf(_joint_angle_degrees(run, "/lower_arm_%s:rotation" % side, key_index))
				<= 70.0,
				"run %s elbow key %d keeps the hand clear of the torso" % [side, key_index]
			)

	for key_index in range(7):
		_check(
			absf(
				_upper_arm_world_angle_degrees(run, "front", key_index)
				- _upper_arm_world_angle_degrees(run, "back", key_index + 6)
			) <= 3.0,
			"run upper-arm pose %d matches after limb exchange" % key_index
		)
		_check(
			absf(
				_joint_angle_degrees(run, "/lower_arm_front:rotation", key_index)
				- _joint_angle_degrees(run, "/lower_arm_back:rotation", key_index + 6)
			) <= 3.0,
			"run elbow pose %d matches after limb exchange" % key_index
		)

	for clip_info in [{"clip": walk, "label": "walk"}, {"clip": run, "label": "run"}]:
		for part_id in [
			"back_upper_arm", "back_lower_arm", "back_hand",
			"torso", "pelvis",
			"front_upper_arm", "front_lower_arm", "front_hand",
			"front_upper_leg", "front_lower_leg", "front_foot",
		]:
			var suffix := "/%s:z_index" % part_id
			_check(_has_suffix(clip_info.clip, suffix), clip_info.label + " layers " + part_id)
			_check(
				_track_is_discrete(clip_info.clip, suffix),
				clip_info.label + " updates " + part_id + " layer discretely"
			)
		# In the art's natural facing the NEAR arm is the "back_*" parts and the FAR
		# arm is the "front_*" parts (see _add_locomotion_layers).
		_check(
			_z_value(clip_info.clip, "/front_hand:z_index", 0)
			< _z_value(clip_info.clip, "/torso:z_index", 0),
			clip_info.label + " keeps the far arm behind the torso"
		)
		_check(
			_z_value(clip_info.clip, "/back_upper_arm:z_index", 0)
			< _z_value(clip_info.clip, "/torso:z_index", 0),
			clip_info.label + " hides the near shoulder root behind the torso"
		)
		_check(
			_z_value(clip_info.clip, "/back_lower_arm:z_index", 0)
			> _z_value(clip_info.clip, "/torso:z_index", 0),
			clip_info.label + " draws the near forearm over the torso"
		)
		_check(
			_z_value(clip_info.clip, "/back_hand:z_index", 0)
			> _z_value(clip_info.clip, "/back_lower_arm:z_index", 0),
			clip_info.label + " draws the near hand over the forearm"
		)
		_check(
			_z_value(clip_info.clip, "/front_upper_leg:z_index", 0)
			< _z_value(clip_info.clip, "/pelvis:z_index", 0),
			clip_info.label + " hides the near thigh root behind the pelvis"
		)
		_check(
			_z_value(clip_info.clip, "/front_lower_leg:z_index", 0)
			> _z_value(clip_info.clip, "/front_upper_leg:z_index", 0),
			clip_info.label + " draws the near shin over the thigh"
		)

	if failures == 0:
		print("PASS arm swing occlusion")
	scene.queue_free()
	await process_frame
	quit(failures)


func _has_suffix(animation: Animation, suffix: String) -> bool:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return true
	return false


func _track_is_discrete(animation: Animation, suffix: String) -> bool:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return animation.value_track_get_update_mode(track_index) == Animation.UPDATE_DISCRETE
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


func _rotation_value(animation: Animation, suffix: String, key_index: int) -> float:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return float(animation.track_get_key_value(track_index, key_index))
	return 0.0


func _rotation_delta_degrees(animation: Animation, suffix: String, key_index: int) -> float:
	var bone_name := suffix.trim_prefix("/").trim_suffix(":rotation")
	var rest_transform: Transform2D = rig.rest_local[bone_name]
	return rad_to_deg(_rotation_value(animation, suffix, key_index) - rest_transform.get_rotation())


func _joint_angle_degrees(animation: Animation, suffix: String, key_index: int) -> float:
	var local_angle := rad_to_deg(_rotation_value(animation, suffix, key_index))
	return wrapf(local_angle + 180.0, 0.0, 360.0) - 180.0


func _upper_arm_world_angle_degrees(animation: Animation, side: String, key_index: int) -> float:
	var rest_transform: Transform2D = rig.rest_global["upper_arm_%s" % side]
	return (
		rad_to_deg(rest_transform.get_rotation())
		+ _rotation_delta_degrees(animation, "/hips:rotation", key_index)
		+ _rotation_delta_degrees(animation, "/chest:rotation", key_index)
		+ _rotation_delta_degrees(animation, "/upper_arm_%s:rotation" % side, key_index)
	)


func _upper_leg_world_angle_degrees(animation: Animation, side: String, key_index: int) -> float:
	var rest_transform: Transform2D = rig.rest_global["upper_leg_%s" % side]
	return (
		rad_to_deg(rest_transform.get_rotation())
		+ _rotation_delta_degrees(animation, "/hips:rotation", key_index)
		+ _rotation_delta_degrees(animation, "/upper_leg_%s:rotation" % side, key_index)
	)


func _z_value(animation: Animation, suffix: String, key_index: int) -> int:
	for track_index in range(animation.get_track_count()):
		if String(animation.track_get_path(track_index)).ends_with(suffix):
			return int(animation.track_get_key_value(track_index, key_index))
	return -1000


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
