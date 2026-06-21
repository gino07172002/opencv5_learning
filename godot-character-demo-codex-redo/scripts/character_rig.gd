class_name CharacterRig
extends CharacterBody2D

const AnimationCatalog = preload("res://scripts/animation_catalog.gd")
const PartsManifest = preload("res://scripts/parts_manifest.gd")
const SkeletonOverlayScript = preload("res://scripts/skeleton_overlay.gd")
const SourceOrientation = preload("res://scripts/source_orientation.gd")
const IMAGE_ORIGIN := Vector2(512.0, 1100.0)

@onready var visual_root: Node2D = $VisualRoot
@onready var skeleton: Skeleton2D = $VisualRoot/Skeleton2D
@onready var animation_player: AnimationPlayer = $AnimationPlayer

var bones: Dictionary = {}
var rest_local: Dictionary = {}
var rest_global: Dictionary = {}
var bone_segments: Dictionary = {}
var part_nodes: Dictionary = {}
var rest_part_z: Dictionary = {}
var facing := -1
var source_orientation
var skeleton_overlay: Node2D


func _ready() -> void:
	source_orientation = SourceOrientation.load_default()
	if not source_orientation.errors.is_empty():
		push_error(
			"Cannot resolve source art facing: " + JSON.stringify(source_orientation.errors)
		)
		set_process(false)
		set_physics_process(false)
		return
	_build_skeleton()
	_build_parts()
	_build_skeleton_overlay()
	_build_animation_library()
	animation_player.animation_finished.connect(_on_animation_finished)
	set_facing(facing)
	play_clip("idle")


func play_clip(clip_name: String, custom_blend := 0.12) -> bool:
	if not animation_player.has_animation(clip_name):
		push_error("Missing animation: " + clip_name)
		return false
	animation_player.play(clip_name, custom_blend)
	return true


func set_facing(direction: int) -> void:
	if direction == 0:
		return
	facing = 1 if direction > 0 else -1
	var magnitude := absf(visual_root.scale.x)
	visual_root.scale.x = magnitude * float(source_orientation.visual_scale_sign(facing))


func set_skeleton_visible(enabled: bool) -> void:
	if skeleton_overlay != null:
		skeleton_overlay.visible = enabled


func current_clip() -> String:
	return String(animation_player.current_animation)


func reset_pose() -> void:
	for bone_name in bones:
		var bone := bones[bone_name] as Bone2D
		bone.transform = rest_local[bone_name]


func apply_pose_deltas(deltas_degrees: Dictionary) -> void:
	for bone_name in deltas_degrees:
		if not bones.has(bone_name):
			push_error("Unknown pose bone: " + String(bone_name))
			continue
		var bone := bones[bone_name] as Bone2D
		var base_transform: Transform2D = rest_local[bone_name]
		bone.rotation = base_transform.get_rotation() + deg_to_rad(float(deltas_degrees[bone_name]))


func _build_skeleton() -> void:
	var specs := [
		{"name": "root", "parent": "", "head": _source_point(515, 690), "tip": _source_point(515, 640)},
		{"name": "hips", "parent": "root", "head": _source_point(515, 690), "tip": _source_point(485, 560)},
		{"name": "spine", "parent": "hips", "head": _source_point(485, 560), "tip": _source_point(475, 475)},
		{"name": "chest", "parent": "spine", "head": _source_point(475, 475), "tip": _source_point(470, 400)},
		{"name": "neck", "parent": "chest", "head": _source_point(470, 400), "tip": _source_point(480, 330)},
		{"name": "head", "parent": "neck", "head": _source_point(480, 330), "tip": _source_point(465, 235)},
		{"name": "hair", "parent": "head", "head": _source_point(565, 145), "tip": _source_point(700, 280)},
		{"name": "shoulder_front", "parent": "chest", "head": _source_point(465, 410), "tip": _source_point(410, 400)},
		{"name": "upper_arm_front", "parent": "shoulder_front", "head": _source_point(410, 400), "tip": _source_point(360, 605)},
		{"name": "lower_arm_front", "parent": "upper_arm_front", "head": _source_point(360, 605), "tip": _source_point(325, 760)},
		{"name": "hand_front", "parent": "lower_arm_front", "head": _source_point(325, 760), "tip": _source_point(315, 825)},
		{"name": "shoulder_back", "parent": "chest", "head": _source_point(475, 410), "tip": _source_point(570, 405)},
		{"name": "upper_arm_back", "parent": "shoulder_back", "head": _source_point(570, 405), "tip": _source_point(630, 565)},
		{"name": "lower_arm_back", "parent": "upper_arm_back", "head": _source_point(630, 565), "tip": _source_point(730, 710)},
		{"name": "hand_back", "parent": "lower_arm_back", "head": _source_point(730, 710), "tip": _source_point(780, 790)},
		{"name": "upper_leg_front", "parent": "hips", "head": _source_point(525, 690), "tip": _source_point(455, 1050)},
		{"name": "lower_leg_front", "parent": "upper_leg_front", "head": _source_point(455, 1050), "tip": _source_point(385, 1360)},
		{"name": "foot_front", "parent": "lower_leg_front", "head": _source_point(385, 1360), "tip": _source_point(285, 1450)},
		{"name": "upper_leg_back", "parent": "hips", "head": _source_point(535, 700), "tip": _source_point(635, 1055)},
		{"name": "lower_leg_back", "parent": "upper_leg_back", "head": _source_point(635, 1055), "tip": _source_point(810, 1325)},
		{"name": "foot_back", "parent": "lower_leg_back", "head": _source_point(810, 1325), "tip": _source_point(855, 1435)},
	]
	var global_rests: Dictionary = {}
	for spec in specs:
		var bone := Bone2D.new()
		bone.name = spec.name
		bone.set_autocalculate_length_and_angle(false)
		var parent_name: String = spec.parent
		var parent_node: Node = skeleton if parent_name.is_empty() else bones[parent_name]
		parent_node.add_child(bone)
		var head: Vector2 = spec.head
		var tip: Vector2 = spec.tip
		var global_angle := head.angle_to_point(tip)
		var global_rest := Transform2D(global_angle, head)
		var local_rest: Transform2D = global_rest
		if not parent_name.is_empty():
			local_rest = (global_rests[parent_name] as Transform2D).affine_inverse() * global_rest
		bone.transform = local_rest
		bone.rest = local_rest
		bone.set_length(head.distance_to(tip))
		bone.set_bone_angle(0.0)
		bones[spec.name] = bone
		rest_local[spec.name] = local_rest
		rest_global[spec.name] = global_rest
		bone_segments[spec.name] = [head, tip]
		global_rests[spec.name] = global_rest


func _source_point(x: float, y: float) -> Vector2:
	return Vector2(x, y) - IMAGE_ORIGIN


func _build_parts() -> void:
	for entry in PartsManifest.load_entries():
		var part_id := String(entry.id)
		var bone_name := String(entry.bone)
		var bone := bones.get(bone_name) as Bone2D
		if bone == null:
			push_error("Part %s references missing bone %s" % [part_id, bone_name])
			continue
		var texture := _load_part_texture(String(entry.texture))
		if texture == null:
			push_error("Cannot load part texture: " + String(entry.texture))
			continue

		var sprite := Sprite2D.new()
		sprite.name = part_id
		sprite.texture = texture
		sprite.centered = true
		sprite.z_as_relative = false
		sprite.z_index = int(entry.z_index) + 50
		if entry.has("local_position"):
			sprite.position = Vector2(entry.local_position[0], entry.local_position[1])
		else:
			var offset := Vector2(entry.offset[0], entry.offset[1])
			var size := Vector2(entry.size[0], entry.size[1])
			var source_center := offset + size * 0.5 - IMAGE_ORIGIN
			var bone_rest: Transform2D = rest_global[bone_name]
			sprite.position = bone_rest.affine_inverse() * source_center
			sprite.rotation = -bone_rest.get_rotation()
		sprite.visible = part_id != "sword"
		bone.add_child(sprite)
		part_nodes[part_id] = sprite
		rest_part_z[part_id] = sprite.z_index


func _load_part_texture(path: String) -> Texture2D:
	if ResourceLoader.exists(path):
		return load(path) as Texture2D
	var image := Image.load_from_file(ProjectSettings.globalize_path(path))
	if image == null or image.is_empty():
		return null
	return ImageTexture.create_from_image(image)


func _build_skeleton_overlay() -> void:
	skeleton_overlay = SkeletonOverlayScript.new()
	skeleton_overlay.name = "SkeletonOverlay"
	skeleton_overlay.skeleton = skeleton
	skeleton_overlay.z_index = 100
	skeleton_overlay.visible = false
	visual_root.add_child(skeleton_overlay)


func _build_animation_library() -> void:
	var library := AnimationLibrary.new()
	library.add_animation("idle", _make_idle())
	library.add_animation("walk", _make_walk())
	library.add_animation("run", _make_run())
	library.add_animation("attack", _make_attack())
	library.add_animation("kneeling", _make_kneeling())
	library.add_animation("defeat", _make_defeat())
	animation_player.add_animation_library("", library)


func _new_animation(clip_name: String) -> Animation:
	var animation := Animation.new()
	animation.length = AnimationCatalog.duration(clip_name)
	animation.loop_mode = Animation.LOOP_LINEAR if AnimationCatalog.is_looping(clip_name) else Animation.LOOP_NONE
	return animation


func _add_rotation_track(animation: Animation, bone_name: String, times: Array, deltas_degrees: Array) -> void:
	var bone := bones[bone_name] as Bone2D
	var base_transform: Transform2D = rest_local[bone_name]
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_set_path(track, NodePath(str(get_path_to(bone)) + ":rotation"))
	animation.value_track_set_update_mode(track, Animation.UPDATE_CONTINUOUS)
	for index in range(times.size()):
		animation.track_insert_key(track, float(times[index]), base_transform.get_rotation() + deg_to_rad(float(deltas_degrees[index])))


func _add_world_foot_track(
	animation: Animation,
	side: String,
	times: Array,
	desired_world_deltas: Array,
	hips_deltas: Array,
	upper_leg_deltas: Array,
	lower_leg_deltas: Array
) -> void:
	assert(
		times.size() == desired_world_deltas.size()
		and times.size() == hips_deltas.size()
		and times.size() == upper_leg_deltas.size()
		and times.size() == lower_leg_deltas.size()
	)
	var local_foot_deltas: Array[float] = []
	for index in range(times.size()):
		local_foot_deltas.append(
			float(desired_world_deltas[index])
			- float(hips_deltas[index])
			- float(upper_leg_deltas[index])
			- float(lower_leg_deltas[index])
		)
	_add_rotation_track(animation, "foot_%s" % side, times, local_foot_deltas)


func _world_upper_leg_deltas(
	side: String,
	hips_deltas: Array,
	desired_world_angles: Array
) -> Array[float]:
	assert(hips_deltas.size() == desired_world_angles.size())
	var bone_name := "upper_leg_%s" % side
	var rest_angle := rad_to_deg((rest_global[bone_name] as Transform2D).get_rotation())
	var deltas: Array[float] = []
	for index in range(desired_world_angles.size()):
		deltas.append(
			float(desired_world_angles[index])
			- rest_angle
			- float(hips_deltas[index])
		)
	return deltas


func _knee_bend_deltas(side: String, desired_bend_angles: Array) -> Array[float]:
	var bone_name := "lower_leg_%s" % side
	var rest_angle := rad_to_deg((rest_local[bone_name] as Transform2D).get_rotation())
	var deltas: Array[float] = []
	for desired_angle in desired_bend_angles:
		deltas.append(float(desired_angle) - rest_angle)
	return deltas


func _world_upper_arm_deltas(
	side: String,
	hips_deltas: Array,
	chest_deltas: Array,
	desired_world_angles: Array
) -> Array[float]:
	assert(
		hips_deltas.size() == chest_deltas.size()
		and hips_deltas.size() == desired_world_angles.size()
	)
	var bone_name := "upper_arm_%s" % side
	var rest_angle := rad_to_deg((rest_global[bone_name] as Transform2D).get_rotation())
	var deltas: Array[float] = []
	for index in range(desired_world_angles.size()):
		deltas.append(
			float(desired_world_angles[index])
			- rest_angle
			- float(hips_deltas[index])
			- float(chest_deltas[index])
		)
	return deltas


func _joint_angle_deltas(bone_name: String, desired_joint_angles: Array) -> Array[float]:
	var rest_angle := rad_to_deg((rest_local[bone_name] as Transform2D).get_rotation())
	var deltas: Array[float] = []
	for desired_angle in desired_joint_angles:
		deltas.append(float(desired_angle) - rest_angle)
	return deltas


func _world_chest_deltas(hips_deltas: Array, desired_world_deltas: Array) -> Array[float]:
	assert(hips_deltas.size() == desired_world_deltas.size())
	var deltas: Array[float] = []
	for index in range(desired_world_deltas.size()):
		deltas.append(float(desired_world_deltas[index]) - float(hips_deltas[index]))
	return deltas


func _world_head_deltas(
	hips_deltas: Array,
	chest_deltas: Array,
	desired_world_deltas: Array
) -> Array[float]:
	assert(
		hips_deltas.size() == chest_deltas.size()
		and hips_deltas.size() == desired_world_deltas.size()
	)
	var deltas: Array[float] = []
	for index in range(desired_world_deltas.size()):
		deltas.append(
			float(desired_world_deltas[index])
			- float(hips_deltas[index])
			- float(chest_deltas[index])
		)
	return deltas


func _add_position_track(animation: Animation, bone_name: String, times: Array, offsets: Array) -> void:
	var bone := bones[bone_name] as Bone2D
	var base_transform: Transform2D = rest_local[bone_name]
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_set_path(track, NodePath(str(get_path_to(bone)) + ":position"))
	animation.value_track_set_update_mode(track, Animation.UPDATE_CONTINUOUS)
	for index in range(times.size()):
		animation.track_insert_key(track, float(times[index]), base_transform.origin + Vector2(offsets[index]))


func _add_part_z_track(animation: Animation, part_id: String, times: Array, z_indices: Array) -> void:
	assert(times.size() == z_indices.size())
	var part := part_nodes[part_id] as Sprite2D
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_set_path(track, NodePath(str(get_path_to(part)) + ":z_index"))
	animation.value_track_set_update_mode(track, Animation.UPDATE_DISCRETE)
	for index in range(times.size()):
		animation.track_insert_key(track, float(times[index]), int(z_indices[index]))


func _add_locomotion_layers(animation: Animation, times: Array) -> void:
	# NOTE: in the art's natural facing the "back_*" arm is actually the NEAR arm
	# (screen-right, drawn over the torso) and "front_*" is the FAR arm. So the near
	# (back_*) arm gets the high z band (in front of torso) and the far (front_*)
	# arm goes behind. Torso=50, pelvis=51.
	var layers := {
		# far arm — behind the torso
		"front_upper_arm": 30,
		"front_lower_arm": 31,
		"front_hand": 32,
		"torso": 50,
		"pelvis": 51,
		# near arm — in front of the torso (upper still tucked behind to hide the shoulder root)
		"back_upper_arm": 49,
		"back_lower_arm": 56,
		"back_hand": 57,
		"front_upper_leg": 50,
		"front_lower_leg": 54,
		"front_foot": 55,
	}
	for part_id in layers:
		var values: Array[int] = []
		values.resize(times.size())
		values.fill(int(layers[part_id]))
		_add_part_z_track(animation, part_id, times, values)


func _add_sword_visibility(animation: Animation, visible: bool, end_visible := false) -> void:
	var sword := part_nodes.get("sword") as Sprite2D
	if sword == null:
		return
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_set_path(track, NodePath(str(get_path_to(sword)) + ":visible"))
	animation.value_track_set_update_mode(track, Animation.UPDATE_DISCRETE)
	animation.track_insert_key(track, 0.0, visible)
	animation.track_insert_key(track, animation.length, end_visible)


func _finalize_animation(animation: Animation) -> Animation:
	for bone_name in bones:
		var bone := bones[bone_name] as Bone2D
		var base_transform: Transform2D = rest_local[bone_name]
		var base_path := str(get_path_to(bone))
		var rotation_path := NodePath(base_path + ":rotation")
		if not _animation_has_track(animation, rotation_path):
			var rotation_track := animation.add_track(Animation.TYPE_VALUE)
			animation.track_set_path(rotation_track, rotation_path)
			animation.value_track_set_update_mode(rotation_track, Animation.UPDATE_CONTINUOUS)
			animation.track_insert_key(rotation_track, 0.0, base_transform.get_rotation())
			animation.track_insert_key(rotation_track, animation.length, base_transform.get_rotation())
		var position_path := NodePath(base_path + ":position")
		if not _animation_has_track(animation, position_path):
			var position_track := animation.add_track(Animation.TYPE_VALUE)
			animation.track_set_path(position_track, position_path)
			animation.value_track_set_update_mode(position_track, Animation.UPDATE_CONTINUOUS)
			animation.track_insert_key(position_track, 0.0, base_transform.origin)
			animation.track_insert_key(position_track, animation.length, base_transform.origin)
	for part_id in part_nodes:
		var part := part_nodes[part_id] as Sprite2D
		var z_path := NodePath(str(get_path_to(part)) + ":z_index")
		if not _animation_has_track(animation, z_path):
			var z_track := animation.add_track(Animation.TYPE_VALUE)
			animation.track_set_path(z_track, z_path)
			animation.value_track_set_update_mode(z_track, Animation.UPDATE_DISCRETE)
			animation.track_insert_key(z_track, 0.0, int(rest_part_z[part_id]))
			animation.track_insert_key(z_track, animation.length, int(rest_part_z[part_id]))
	return animation


func _animation_has_track(animation: Animation, path: NodePath) -> bool:
	for track_index in range(animation.get_track_count()):
		if animation.track_get_path(track_index) == path:
			return true
	return false


func _make_idle() -> Animation:
	var animation := _new_animation("idle")
	var times := [0.0, 0.5, 1.0, 1.5, 2.0]
	_add_position_track(animation, "root", times, [Vector2.ZERO, Vector2(0, -5), Vector2.ZERO, Vector2(0, 4), Vector2.ZERO])
	_add_rotation_track(animation, "hips", times, [0, 1.5, 0, -1.2, 0])
	_add_rotation_track(animation, "chest", times, [0, -1.8, 0, 1.5, 0])
	_add_rotation_track(animation, "head", times, [0, 1.0, 0, -0.8, 0])
	_add_rotation_track(animation, "hair", times, [0, -2.0, 0, 2.5, 0])
	_add_sword_visibility(animation, false)
	return _finalize_animation(animation)


func _make_walk() -> Animation:
	var animation := _new_animation("walk")
	var times := [0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
	var hips_deltas := [-3, -1, 1, 2, 3, 1, -1, -2, -3]
	var chest_deltas := _world_chest_deltas(
		hips_deltas, [-2, -1, 0, -1, -2, -1, 0, -1, -2]
	)
	var head_deltas := _world_head_deltas(
		hips_deltas, chest_deltas, [0, -0.5, 0, 0.5, 0, -0.5, 0, 0.5, 0]
	)
	var upper_leg_front_deltas := _world_upper_leg_deltas(
		"front", hips_deltas,
		[112, 105, 95, 84, 78, 84, 95, 105, 112]
	)
	var lower_leg_front_deltas := _knee_bend_deltas(
		"front", [-5, -15, -5, -5, -25, -45, -70, -35, -5]
	)
	var upper_leg_back_deltas := _world_upper_leg_deltas(
		"back", hips_deltas,
		[78, 84, 95, 105, 112, 105, 95, 84, 78]
	)
	var lower_leg_back_deltas := _knee_bend_deltas(
		"back", [-25, -45, -70, -35, -5, -15, -5, -5, -25]
	)
	var upper_arm_front_deltas := _world_upper_arm_deltas(
		"front", hips_deltas, chest_deltas,
		[65, 72, 82, 98, 115, 98, 82, 72, 65]
	)
	var upper_arm_back_deltas := _world_upper_arm_deltas(
		"back", hips_deltas, chest_deltas,
		[115, 98, 82, 72, 65, 72, 82, 98, 115]
	)
	# Trailing-outward elbow flex (see run): forearm trails instead of curling across
	# the belly. Walk swings less than run, so a shallower curve, still flexed >=25.
	var lower_arm_front_deltas := _joint_angle_deltas(
		"lower_arm_front", [30, 34, 40, 44, 46, 44, 40, 34, 30]
	)
	var lower_arm_back_deltas := _joint_angle_deltas(
		"lower_arm_back", [46, 44, 40, 34, 30, 34, 40, 44, 46]
	)
	_add_position_track(animation, "root", times, [
		Vector2(-8, 71), Vector2(-4, 38), Vector2(0, 17), Vector2(4, 12),
		Vector2(8, 75), Vector2(4, 45), Vector2(0, 30), Vector2(-4, 37), Vector2(-8, 71),
	])
	_add_rotation_track(animation, "hips", times, hips_deltas)
	_add_rotation_track(animation, "chest", times, chest_deltas)
	_add_rotation_track(animation, "head", times, head_deltas)
	_add_rotation_track(animation, "upper_leg_front", times, upper_leg_front_deltas)
	_add_rotation_track(animation, "lower_leg_front", times, lower_leg_front_deltas)
	_add_world_foot_track(
		animation, "front", times,
		[32, 27, 7, -13, 2, 7, 17, 27, 32],
		hips_deltas, upper_leg_front_deltas, lower_leg_front_deltas
	)
	_add_rotation_track(animation, "upper_leg_back", times, upper_leg_back_deltas)
	_add_rotation_track(animation, "lower_leg_back", times, lower_leg_back_deltas)
	_add_world_foot_track(
		animation, "back", times,
		[52, 62, 77, 92, 102, 97, 77, 57, 52],
		hips_deltas, upper_leg_back_deltas, lower_leg_back_deltas
	)
	_add_rotation_track(animation, "upper_arm_front", times, upper_arm_front_deltas)
	_add_rotation_track(animation, "lower_arm_front", times, lower_arm_front_deltas)
	_add_rotation_track(animation, "hand_front", times, _joint_angle_deltas(
		"hand_front", [8, 5, 0, -5, -8, -5, 0, 5, 8]
	))
	_add_rotation_track(animation, "upper_arm_back", times, upper_arm_back_deltas)
	_add_rotation_track(animation, "lower_arm_back", times, lower_arm_back_deltas)
	_add_rotation_track(animation, "hand_back", times, _joint_angle_deltas(
		"hand_back", [-8, -5, 0, 5, 8, 5, 0, -5, -8]
	))
	_add_rotation_track(animation, "hair", times, [3, 1, -1, -3, -4, -2, 0, 3, 3])
	_add_locomotion_layers(animation, times)
	_add_sword_visibility(animation, false)
	return _finalize_animation(animation)


func _make_run() -> Animation:
	var animation := _new_animation("run")
	var times := [
		0.0, 0.0583, 0.1167, 0.175, 0.2333, 0.2917, 0.35,
		0.4083, 0.4667, 0.525, 0.5833, 0.6417, 0.7,
	]
	var hips_deltas := [-4, -2, 1, 3, 4, 2, -4, -2, 1, 3, 4, 2, -4]
	var chest_deltas := _world_chest_deltas(
		hips_deltas, [-9, -10, -11, -10, -8, -7, -9, -10, -11, -10, -8, -7, -9]
	)
	var head_deltas := _world_head_deltas(
		hips_deltas, chest_deltas, [-5, -5, -4, -4, -3, -3, -5, -5, -4, -4, -3, -3, -5]
	)
	var upper_leg_front_deltas := _world_upper_leg_deltas(
		"front", hips_deltas,
		[120, 112, 98, 78, 62, 50, 45, 62, 88, 108, 120, 125, 120]
	)
	var lower_leg_front_deltas := _knee_bend_deltas(
		"front", [-5, -25, -15, -5, -20, -60, -75, -110, -100, -70, -40, -10, -5]
	)
	var upper_leg_back_deltas := _world_upper_leg_deltas(
		"back", hips_deltas,
		[45, 62, 88, 108, 120, 125, 120, 112, 98, 78, 62, 50, 45]
	)
	var lower_leg_back_deltas := _knee_bend_deltas(
		"back", [-75, -110, -100, -70, -40, -10, -5, -25, -15, -5, -20, -60, -75]
	)
	var upper_arm_front_deltas := _world_upper_arm_deltas(
		"front", hips_deltas, chest_deltas,
		[65, 72, 84, 100, 115, 124, 128, 115, 94, 76, 65, 62, 65]
	)
	var upper_arm_back_deltas := _world_upper_arm_deltas(
		"back", hips_deltas, chest_deltas,
		[128, 115, 94, 76, 65, 62, 65, 72, 84, 100, 115, 124, 128]
	)
	# Elbow flexion. The forearm must trail OUTWARD (positive joint angle), not curl
	# inward across the belly (the old negative curve did that). Stays flexed >=25
	# the whole cycle, deepening as the upper arm swings back. Half-cycle offset.
	var lower_arm_front_deltas := _joint_angle_deltas(
		"lower_arm_front", [28, 30, 34, 40, 46, 50, 48, 42, 34, 30, 28, 26, 28]
	)
	var lower_arm_back_deltas := _joint_angle_deltas(
		"lower_arm_back", [48, 42, 34, 30, 28, 26, 28, 30, 34, 40, 46, 50, 48]
	)
	_add_position_track(animation, "root", times, [
		Vector2(-12, 110), Vector2(-8, 53.5), Vector2(-3, 22),
		Vector2(3, 20), Vector2(8, -25), Vector2(12, -30),
		Vector2(12, 112.5), Vector2(8, 58), Vector2(3, 34),
		Vector2(-3, 56), Vector2(-8, -25), Vector2(-12, -30),
		Vector2(-12, 110),
	])
	_add_rotation_track(animation, "hips", times, hips_deltas)
	_add_rotation_track(animation, "chest", times, chest_deltas)
	_add_rotation_track(animation, "head", times, head_deltas)
	_add_rotation_track(animation, "upper_leg_front", times, upper_leg_front_deltas)
	_add_rotation_track(animation, "lower_leg_front", times, lower_leg_front_deltas)
	_add_world_foot_track(
		animation, "front", times,
		[32, 27, 7, -18, -28, -13, 2, -18, -8, 32, 22, 12, 32],
		hips_deltas, upper_leg_front_deltas, lower_leg_front_deltas
	)
	_add_rotation_track(animation, "upper_leg_back", times, upper_leg_back_deltas)
	_add_rotation_track(animation, "lower_leg_back", times, lower_leg_back_deltas)
	_add_world_foot_track(
		animation, "back", times,
		[52, 62, 77, 102, 72, 52, 102, 97, 77, 62, 52, 72, 52],
		hips_deltas, upper_leg_back_deltas, lower_leg_back_deltas
	)
	_add_rotation_track(animation, "upper_arm_front", times, upper_arm_front_deltas)
	_add_rotation_track(animation, "lower_arm_front", times, lower_arm_front_deltas)
	_add_rotation_track(animation, "hand_front", times, _joint_angle_deltas(
		"hand_front", [8, 5, 0, -5, -8, -10, -8, -5, 0, 5, 8, 10, 8]
	))
	_add_rotation_track(animation, "upper_arm_back", times, upper_arm_back_deltas)
	_add_rotation_track(animation, "lower_arm_back", times, lower_arm_back_deltas)
	_add_rotation_track(animation, "hand_back", times, _joint_angle_deltas(
		"hand_back", [-8, -5, 0, 5, 8, 10, 8, 5, 0, -5, -8, -10, -8]
	))
	_add_rotation_track(animation, "hair", times, [
		10, 7, 2, -5, -11, -14, -10, -7, -2, 5, 11, 14, 10,
	])
	_add_locomotion_layers(animation, times)
	_add_sword_visibility(animation, false)
	return _finalize_animation(animation)


func _make_attack() -> Animation:
	var animation := _new_animation("attack")
	# Big horizontal slash: wind back (anticipation) -> drive the sword arm
	# forward through a wide arc -> settle. Sword is the near (back_*) hand.
	# Hips/chest counter-rotate then snap forward to sell the power.
	var times := [0.0, 0.18, 0.38, 0.58, 0.75]
	_add_position_track(animation, "root", times, [Vector2.ZERO, Vector2(-10, 0), Vector2(26, -4), Vector2(10, 0), Vector2.ZERO])
	_add_rotation_track(animation, "hips", times, [0, 8, -14, -6, 0])
	_add_rotation_track(animation, "chest", times, [0, 14, -22, -9, 0])
	_add_rotation_track(animation, "head", times, [0, 6, -10, -4, 0])
	# Sword arm: rest -> raise high & back (wind-up, key 0.18) -> drive
	# forward-and-DOWN through the slash (key 0.38, the reach extreme) ->
	# settle back toward neutral. Positive upper_arm_back raises the sword;
	# negative drives it down-forward.
	# Sword arm world-angle calibration (back arm): delta +70 -> sword raised
	# overhead/back (wind-up); delta -55 -> sword swept forward & DOWN (slash).
	# So: wind-up high at 0.18, slash forward-down at 0.38, settle at 0.58.
	_add_rotation_track(animation, "shoulder_back", times, [0, 30, -20, -8, 0])
	_add_rotation_track(animation, "upper_arm_back", times, [0, 70, -55, -22, 0])
	_add_rotation_track(animation, "lower_arm_back", times, [0, 45, -28, -10, 0])
	_add_rotation_track(animation, "hand_back", times, [0, 22, -18, -6, 0])
	# Off-hand swings the opposite way for balance.
	_add_rotation_track(animation, "upper_arm_front", times, [0, -28, 38, 14, 0])
	_add_rotation_track(animation, "lower_arm_front", times, [0, 18, -22, -8, 0])
	_add_rotation_track(animation, "hair", times, [0, 7, -12, -5, 0])
	_add_sword_visibility(animation, true, false)
	return _finalize_animation(animation)


func _make_kneeling() -> Animation:
	var animation := _new_animation("kneeling")
	# One-knee kneel: front leg stays planted (foot flat), back knee folds
	# down onto the ground. Keep the root sink modest so the back knee meets
	# the floor line instead of dropping the whole body below it.
	var times := [0.0, 0.25, 0.55, 0.8]
	_add_position_track(animation, "root", times, [Vector2.ZERO, Vector2(-4, 75), Vector2(-10, 160), Vector2(-12, 205)])
	_add_rotation_track(animation, "hips", times, [0, 4, 9, 13])
	_add_rotation_track(animation, "chest", times, [0, -2, -6, -9])
	# Front leg: thigh forward, shin drops to plant the foot flat on the floor.
	_add_rotation_track(animation, "upper_leg_front", times, [0, 14, 32, 44])
	_add_rotation_track(animation, "lower_leg_front", times, [0, -18, -42, -58])
	_add_rotation_track(animation, "foot_front", times, [0, 6, 14, 20])
	# Back leg: knee folds down onto the ground, shin trails back underneath.
	_add_rotation_track(animation, "upper_leg_back", times, [0, -6, -16, -22])
	_add_rotation_track(animation, "lower_leg_back", times, [0, 36, 86, 116])
	_add_rotation_track(animation, "foot_back", times, [0, -10, -26, -38])
	_add_rotation_track(animation, "upper_arm_front", times, [0, -7, -15, -22])
	_add_rotation_track(animation, "lower_arm_front", times, [0, 5, 11, 16])
	_add_rotation_track(animation, "upper_arm_back", times, [0, 5, 10, 14])
	_add_rotation_track(animation, "lower_arm_back", times, [0, -4, -9, -13])
	_add_rotation_track(animation, "head", times, [0, 3, 7, 10])
	_add_rotation_track(animation, "hair", times, [0, -2, -5, -7])
	_add_sword_visibility(animation, false)
	return _finalize_animation(animation)


func _make_defeat() -> Animation:
	var animation := _new_animation("defeat")
	# Backward collapse that settles ONTO the ground rather than flinging the
	# body into the air. Most of the drop is downward (y), with a small lean
	# back; final pose reads as lying near the floor line.
	var times := [0.0, 0.35, 0.75, 1.15]
	_add_position_track(animation, "root", times, [Vector2.ZERO, Vector2(8, 20), Vector2(28, 78), Vector2(48, 150)])
	_add_rotation_track(animation, "root", times, [0, 6, 16, 26])
	_add_rotation_track(animation, "hips", times, [0, 4, 10, 16])
	_add_rotation_track(animation, "chest", times, [0, 3, 11, 20])
	_add_rotation_track(animation, "head", times, [0, -3, -9, -16])
	_add_rotation_track(animation, "upper_arm_front", times, [0, 7, 20, 34])
	_add_rotation_track(animation, "lower_arm_front", times, [0, -4, -14, -26])
	_add_rotation_track(animation, "upper_arm_back", times, [0, -7, -22, -38])
	_add_rotation_track(animation, "lower_arm_back", times, [0, 6, 18, 32])
	_add_rotation_track(animation, "upper_leg_front", times, [0, 7, 18, 30])
	_add_rotation_track(animation, "lower_leg_front", times, [0, -7, -20, -34])
	_add_rotation_track(animation, "upper_leg_back", times, [0, -6, -16, -28])
	_add_rotation_track(animation, "lower_leg_back", times, [0, 8, 22, 38])
	_add_rotation_track(animation, "hair", times, [0, -2, -7, -13])
	_add_sword_visibility(animation, false)
	return _finalize_animation(animation)


func _on_animation_finished(_clip_name: StringName) -> void:
	pass
