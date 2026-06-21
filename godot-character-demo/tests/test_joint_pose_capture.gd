extends SceneTree

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://main.tscn") as PackedScene
	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var rig := scene.get_node("Character")

	_check(rig.has_method("apply_pose_deltas"), "pose delta helper exists")
	_check(rig.has_method("reset_pose"), "pose reset helper exists")
	if rig.has_method("apply_pose_deltas") and rig.has_method("reset_pose"):
		rig.animation_player.stop()
		rig.reset_pose()
		var torso_before: Transform2D = rig.part_nodes["torso"].global_transform
		var pelvis_before: Transform2D = rig.part_nodes["pelvis"].global_transform
		var arm_before: Transform2D = rig.part_nodes["front_lower_arm"].global_transform
		var leg_before: Transform2D = rig.part_nodes["front_lower_leg"].global_transform
		rig.apply_pose_deltas({
			"upper_arm_front": 35.0,
			"lower_arm_front": 65.0,
			"upper_leg_front": 35.0,
			"lower_leg_front": 70.0,
		})
		await process_frame
		_check(not rig.part_nodes["front_lower_arm"].global_transform.is_equal_approx(arm_before), "forearm moves independently")
		_check(not rig.part_nodes["front_lower_leg"].global_transform.is_equal_approx(leg_before), "shin moves independently")
		_check(rig.part_nodes["torso"].global_transform.is_equal_approx(torso_before), "arm rotation leaves torso unchanged")
		_check(rig.part_nodes["pelvis"].global_transform.is_equal_approx(pelvis_before), "leg rotation leaves pelvis unchanged")
		for part_id in rig.part_nodes:
			var part := rig.part_nodes[part_id] as Sprite2D
			_check(part.scale.is_equal_approx(Vector2.ONE), str(part_id) + " remains rigid")

	if failures == 0:
		print("PASS joint pose")
	scene.queue_free()
	await process_frame
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
