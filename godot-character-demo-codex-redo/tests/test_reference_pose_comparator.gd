extends SceneTree

const ReferencePoseComparator = preload("res://scripts/reference_pose_comparator.gd")

var failures := 0


func _init() -> void:
	var comparator := ReferencePoseComparator.new()
	var target := {
		"sample_id": "run_00_contact",
		"frame_id": "run_ref_01",
		"phase": "contact",
		"constraints": [
			{"type": "x_order", "a": "near_ankle", "b": "far_ankle", "min_gap": 0.04},
			{"type": "x_order", "a": "head", "b": "hips", "min_gap": 0.005},
			{"type": "x_order", "a": "near_wrist", "b": "far_wrist", "min_gap": 0.02},
		],
	}
	var valid := _pose()
	var result: Dictionary = comparator.compare(valid, target)
	_check(result.status == "pass", "reference-aligned pose passes")
	_check(result.metrics.size() == 3, "comparison records every measurement")

	var mirrored: Dictionary = valid.duplicate(true)
	for joint_name in mirrored.joints:
		mirrored.joints[joint_name][0] = -float(mirrored.joints[joint_name][0])
	var mirrored_result: Dictionary = comparator.compare(mirrored, target)
	_check(mirrored_result.status == "fail", "horizontal mirror is rejected")
	_check(
		_has_code(mirrored_result.findings, "reference_polarity_mismatch"),
		"mirror failure identifies reference polarity"
	)

	var wrong_phase: Dictionary = valid.duplicate(true)
	wrong_phase.phase = "flight"
	var phase_result: Dictionary = comparator.compare(wrong_phase, target)
	_check(_has_code(phase_result.findings, "reference_phase_mismatch"), "wrong phase is rejected")

	var swapped: Dictionary = valid.duplicate(true)
	var near_ankle: Array = swapped.joints.near_ankle
	swapped.joints.near_ankle = swapped.joints.far_ankle
	swapped.joints.far_ankle = near_ankle
	var swapped_result: Dictionary = comparator.compare(swapped, target)
	_check(swapped_result.status == "fail", "swapped lead and trail legs are rejected")
	if failures == 0:
		print("PASS reference pose comparator")
	quit(failures)


func _pose() -> Dictionary:
	return {
		"sample_id": "run_00_contact",
		"phase": "contact",
		"joints": {
			"hips": [0.0, 0.0],
			"head": [-0.03, -0.12],
			"near_ankle": [-0.12, 0.20],
			"far_ankle": [0.16, 0.08],
			"near_wrist": [-0.08, -0.04],
			"far_wrist": [0.01, 0.02],
		},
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
