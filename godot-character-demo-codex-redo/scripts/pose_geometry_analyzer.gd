class_name PoseGeometryAnalyzer
extends RefCounted

var contract


func _init(rig_contract) -> void:
	contract = rig_contract


func analyze_pose(pose: Dictionary) -> Array[Dictionary]:
	var findings: Array[Dictionary] = []
	if String(pose.get("facing", "")) != contract.canonical_facing():
		findings.append(_finding("wrong_facing", "blocking", "pose facing differs from rig contract"))
	_check_chain_mappings(pose, findings)
	_check_bend(pose, findings, "near", "elbow", "near_shoulder", "near_elbow", "near_wrist")
	_check_bend(pose, findings, "far", "elbow", "far_shoulder", "far_elbow", "far_wrist")
	_check_bend(pose, findings, "near", "knee", "near_hip", "near_knee", "near_ankle")
	_check_bend(pose, findings, "far", "knee", "far_hip", "far_knee", "far_ankle")
	return findings


func _check_chain_mappings(pose: Dictionary, findings: Array[Dictionary]) -> void:
	var chains: Dictionary = pose.get("chains", {})
	for side in ["near", "far"]:
		for limb in ["arm", "leg"]:
			var key := "%s_%s" % [side, limb]
			var chain_data: Dictionary = chains.get(key, {})
			var actual: Array = chain_data.get("bones", [])
			if actual != contract.chain(side, limb):
				findings.append(_finding(
					"near_far_mismatch",
					"blocking",
					"%s uses the wrong source-art chain" % key,
					key
				))


func _check_bend(
	pose: Dictionary,
	findings: Array[Dictionary],
	side: String,
	joint_type: String,
	parent_name: String,
	joint_name: String,
	child_name: String
) -> void:
	var joints: Dictionary = pose.get("joints", {})
	if not joints.has(parent_name) or not joints.has(joint_name) or not joints.has(child_name):
		findings.append(_finding(
			"missing_joint",
			"blocking",
			"missing points for %s_%s" % [side, joint_type],
			"%s_%s" % [side, joint_type]
		))
		return
	var parent := _point(joints[parent_name])
	var joint := _point(joints[joint_name])
	var child := _point(joints[child_name])
	var cross := (joint - parent).cross(child - joint)
	var epsilon: float = contract.tolerance("bend_cross_epsilon", 0.0001)
	var expected_sign: int = contract.bend_sign("%s_%s" % [side, joint_type])
	if absf(cross) <= epsilon or signf(cross) != float(expected_sign):
		findings.append(_finding(
			"reversed_" + joint_type,
			"blocking",
			"%s %s bends on the forbidden screen side" % [side, joint_type],
			"%s_%s" % [side, joint_type],
			{"cross": cross, "expected_sign": expected_sign}
		))


func _point(value: Variant) -> Vector2:
	var coordinates := value as Array
	return Vector2(float(coordinates[0]), float(coordinates[1]))


func _finding(
	code: String,
	severity: String,
	message: String,
	chain := "",
	measurements := {}
) -> Dictionary:
	return {
		"code": code,
		"severity": severity,
		"message": message,
		"chain": chain,
		"measurements": measurements,
	}
