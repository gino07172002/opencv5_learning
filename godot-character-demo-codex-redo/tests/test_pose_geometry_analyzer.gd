extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")
const PoseGeometryAnalyzer = preload("res://scripts/pose_geometry_analyzer.gd")

var failures := 0


func _init() -> void:
	var contract: Variant = RigContract.load_default()
	var analyzer: Variant = PoseGeometryAnalyzer.new(contract)
	var valid := _valid_pose(contract)
	_check(analyzer.analyze_pose(valid).is_empty(), "valid pose passes geometry gate")

	var reversed_knee: Dictionary = valid.duplicate(true)
	reversed_knee.joints.near_ankle = [-0.6, 0.8]
	_check(
		_has_code(analyzer.analyze_pose(reversed_knee), "reversed_knee"),
		"mirrored knee is rejected"
	)

	var reversed_elbow: Dictionary = valid.duplicate(true)
	reversed_elbow.joints.near_wrist = [0.0, 0.1]
	_check(
		_has_code(analyzer.analyze_pose(reversed_elbow), "reversed_elbow"),
		"mirrored elbow is rejected"
	)

	var swapped: Dictionary = valid.duplicate(true)
	swapped.chains.near_arm.bones = contract.chain("far", "arm")
	_check(
		_has_code(analyzer.analyze_pose(swapped), "near_far_mismatch"),
		"near and far source chains cannot be swapped"
	)
	if failures == 0:
		print("PASS pose geometry analyzer")
	quit(failures)


func _valid_pose(contract: Variant) -> Dictionary:
	return {
		"sample_id": "run_00_contact",
		"facing": "screen_left",
		"phase": "contact",
		"joints": {
			"near_hip": [0.0, 0.0],
			"near_knee": [-0.2, 0.5],
			"near_ankle": [0.2, 0.8],
			"far_hip": [0.1, 0.0],
			"far_knee": [0.3, 0.5],
			"far_ankle": [0.7, 0.8],
			"near_shoulder": [0.0, -0.5],
			"near_elbow": [-0.3, -0.2],
			"near_wrist": [-0.6, -0.3],
			"far_shoulder": [0.1, -0.5],
			"far_elbow": [0.4, -0.2],
			"far_wrist": [0.1, -0.3]
		},
		"chains": {
			"near_arm": {"bones": contract.chain("near", "arm")},
			"far_arm": {"bones": contract.chain("far", "arm")},
			"near_leg": {"bones": contract.chain("near", "leg")},
			"far_leg": {"bones": contract.chain("far", "leg")}
		}
	}


func _has_code(findings: Array, code: String) -> bool:
	for finding in findings:
		if String((finding as Dictionary).get("code", "")) == code:
			return true
	return false


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
