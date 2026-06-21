extends SceneTree

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://main.tscn") as PackedScene
	_check(packed != null, "main scene loads")
	if packed == null:
		quit(failures)
		return

	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame

	var rig := scene.get_node("Character")
	_check(rig.has_node("VisualRoot/PartsRoot"), "parts root exists")
	_check(not rig.has_node("VisualRoot/CharacterMesh"), "full body mesh removed")
	var part_nodes = rig.get("part_nodes")
	_check(part_nodes is Dictionary, "part node registry exists")
	if part_nodes is Dictionary:
		_check(part_nodes.size() == 21, "21 independent parts")
		_check(_parent_name(part_nodes, "front_lower_arm") == "lower_arm_front", "front forearm owns its bone")
		_check(_parent_name(part_nodes, "front_lower_leg") == "lower_leg_front", "front shin owns its bone")
		_check(_parent_name(part_nodes, "torso") == "chest", "torso owns chest bone")
		_check(_parent_name(part_nodes, "pelvis") == "hips", "pelvis owns hips bone")
		for part_id in part_nodes:
			var part := part_nodes[part_id] as Sprite2D
			_check(part.z_index > 0, str(part_id) + " renders above stage background")

	if failures == 0:
		print("PASS segmented rig")
	scene.queue_free()
	await process_frame
	quit(failures)


func _parent_name(part_nodes: Dictionary, part_id: String) -> String:
	if not part_nodes.has(part_id):
		return ""
	var node := part_nodes[part_id] as Node
	if node == null or node.get_parent() == null:
		return ""
	return node.get_parent().name


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
