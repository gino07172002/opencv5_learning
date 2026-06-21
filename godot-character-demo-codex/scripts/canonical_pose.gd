class_name CanonicalPose
extends RefCounted


static func sample(
	rig,
	contract,
	clip_name: String,
	sample_id: String,
	phase: String
) -> Dictionary:
	var origin: Vector2 = (rig.bones["root"] as Bone2D).global_position
	var height := float(contract.data.get("normalization_height_pixels", 1300.0))
	var facing_scale := 1.0 if int(rig.facing) < 0 else -1.0
	var joints := {
		"root": _normalized_bone(rig, "root", origin, height, facing_scale),
		"hips": _normalized_bone(rig, "hips", origin, height, facing_scale),
		"chest": _normalized_bone(rig, "chest", origin, height, facing_scale),
		"head": _normalized_bone(rig, "head", origin, height, facing_scale),
		"near_shoulder": _normalized_bone(
			rig, String(contract.chain("near", "arm")[0]), origin, height, facing_scale
		),
		"near_elbow": _normalized_bone(
			rig, String(contract.chain("near", "arm")[1]), origin, height, facing_scale
		),
		"near_wrist": _normalized_bone(
			rig, String(contract.chain("near", "arm")[2]), origin, height, facing_scale
		),
		"far_shoulder": _normalized_bone(
			rig, String(contract.chain("far", "arm")[0]), origin, height, facing_scale
		),
		"far_elbow": _normalized_bone(
			rig, String(contract.chain("far", "arm")[1]), origin, height, facing_scale
		),
		"far_wrist": _normalized_bone(
			rig, String(contract.chain("far", "arm")[2]), origin, height, facing_scale
		),
		"near_hip": _normalized_bone(
			rig, String(contract.chain("near", "leg")[0]), origin, height, facing_scale
		),
		"near_knee": _normalized_bone(
			rig, String(contract.chain("near", "leg")[1]), origin, height, facing_scale
		),
		"near_ankle": _normalized_bone(
			rig, String(contract.chain("near", "leg")[2]), origin, height, facing_scale
		),
		"far_hip": _normalized_bone(
			rig, String(contract.chain("far", "leg")[0]), origin, height, facing_scale
		),
		"far_knee": _normalized_bone(
			rig, String(contract.chain("far", "leg")[1]), origin, height, facing_scale
		),
		"far_ankle": _normalized_bone(
			rig, String(contract.chain("far", "leg")[2]), origin, height, facing_scale
		),
	}
	return {
		"schema_version": 1,
		"clip": clip_name,
		"sample_id": sample_id,
		"phase": phase,
		"facing": contract.canonical_facing(),
		"source_orientation": {
			"original_facing": rig.source_orientation.facing(),
			"runtime_facing": rig.source_orientation.runtime_facing(),
			"confidence": rig.source_orientation.confidence(),
			"normalization_applied": bool(
				rig.source_orientation.data.get("normalization_applied", false)
			),
		},
		"ground_y": (680.0 - origin.y) / height,
		"joints": joints,
		"chains": {
			"near_arm": {"bones": contract.chain("near", "arm")},
			"far_arm": {"bones": contract.chain("far", "arm")},
			"near_leg": {"bones": contract.chain("near", "leg")},
			"far_leg": {"bones": contract.chain("far", "leg")},
		},
		"z_indices": _semantic_z_indices(rig, contract),
	}


static func _normalized_bone(
	rig,
	bone_name: String,
	origin: Vector2,
	height: float,
	facing_scale: float
) -> Array[float]:
	var point: Vector2 = (rig.bones[bone_name] as Bone2D).global_position - origin
	point.x *= facing_scale
	return [point.x / height, point.y / height]


static func _semantic_z_indices(rig, contract) -> Dictionary:
	var result := {}
	var semantic_parts: Dictionary = contract.data.get("parts", {})
	for group_name in semantic_parts:
		var part_ids: Array = semantic_parts[group_name]
		for index in range(part_ids.size()):
			var side := String(group_name).trim_suffix("_arm").trim_suffix("_leg")
			var semantic_name := ""
			if String(group_name).ends_with("_arm"):
				semantic_name = [
					"%s_upper_arm" % side,
					"%s_lower_arm" % side,
					"%s_hand" % side,
				][index]
			else:
				semantic_name = [
					"%s_upper_leg" % side,
					"%s_lower_leg" % side,
					"%s_foot" % side,
				][index]
			var part := rig.part_nodes.get(String(part_ids[index])) as Sprite2D
			if part != null:
				result[semantic_name] = part.z_index
	return result
