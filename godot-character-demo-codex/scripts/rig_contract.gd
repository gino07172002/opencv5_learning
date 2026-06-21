class_name RigContract
extends RefCounted

const DEFAULT_PATH := "res://assets/rig_contract.json"


class ContractData extends RefCounted:
	var data: Dictionary = {}
	var errors: Array[String] = []

	func canonical_facing() -> String:
		return String(data.get("canonical_facing", ""))

	func chain(side: String, limb: String) -> Array:
		var sides: Dictionary = data.get("sides", {})
		var side_data: Dictionary = sides.get(side, {})
		return (side_data.get(limb, []) as Array).duplicate()

	func bend_sign(name: String) -> int:
		return int((data.get("bend_signs", {}) as Dictionary).get(name, 0))

	func tolerance(name: String, fallback := 0.0) -> float:
		return float((data.get("tolerances", {}) as Dictionary).get(name, fallback))


static func load_default():
	return load_path(DEFAULT_PATH)


static func load_path(path: String):
	var contract := ContractData.new()
	if not FileAccess.file_exists(path):
		contract.errors.append("missing contract file: " + path)
		return contract
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		contract.errors.append("contract root must be an object")
		return contract
	contract.data = parsed
	contract.errors = validate(contract.data)
	return contract


static func validate(candidate: Dictionary) -> Array[String]:
	var result: Array[String] = []
	for key in [
		"schema_version",
		"coordinate_system",
		"canonical_facing",
		"movement_direction",
		"sides",
		"bend_signs",
		"parts",
		"layer_relations",
		"phases",
		"tolerances",
	]:
		if not candidate.has(key):
			result.append("missing required key: " + key)
	if not result.is_empty():
		return result
	if candidate.canonical_facing not in ["screen_left", "screen_right"]:
		result.append("canonical_facing must be screen_left or screen_right")
	var sides: Dictionary = candidate.sides
	for side in ["near", "far"]:
		if not sides.has(side):
			result.append("missing side: " + side)
			continue
		for limb in ["arm", "leg"]:
			if not (sides[side] as Dictionary).has(limb):
				result.append("missing chain: %s.%s" % [side, limb])
			elif ((sides[side] as Dictionary)[limb] as Array).size() != 3:
				result.append("chain must contain three bones: %s.%s" % [side, limb])
	var bend_signs: Dictionary = candidate.bend_signs
	for bend_name in ["near_elbow", "far_elbow", "near_knee", "far_knee"]:
		if not bend_signs.has(bend_name):
			result.append("missing bend sign: " + bend_name)
		elif int(bend_signs[bend_name]) not in [-1, 1]:
			result.append("bend sign must be -1 or 1: " + bend_name)
	return result
