extends SceneTree

const SourceOrientation = preload("res://scripts/source_orientation.gd")

var failures := 0


func _init() -> void:
	var left := _orientation("screen_left", 0.92)
	var right := _orientation("screen_right", 0.94)
	_check(
		SourceOrientation.validate(left, "abc").is_empty(),
		"high-confidence left visual judgment is accepted"
	)
	_check(
		SourceOrientation.validate(right, "abc").is_empty(),
		"high-confidence right visual judgment is accepted"
	)
	_check(SourceOrientation.facing_sign(left) == -1, "left orientation resolves to -1")
	_check(SourceOrientation.facing_sign(right) == 1, "right orientation resolves to +1")
	_check(
		SourceOrientation.visual_scale_sign(-1, left) == 1,
		"left-facing source stays unmirrored when moving left"
	)
	_check(
		SourceOrientation.visual_scale_sign(1, left) == -1,
		"left-facing source mirrors when moving right"
	)
	_check(
		SourceOrientation.visual_scale_sign(1, right) == 1,
		"right-facing source stays unmirrored when moving right"
	)
	_check(
		SourceOrientation.visual_scale_sign(-1, right) == -1,
		"right-facing source mirrors when moving left"
	)
	var normalized_right := right.duplicate(true)
	normalized_right.runtime_facing = "screen_left"
	normalized_right.normalization_applied = true
	_check(
		SourceOrientation.visual_scale_sign(-1, normalized_right) == 1,
		"normalized right-facing input uses canonical runtime orientation"
	)
	_check(
		SourceOrientation.visual_scale_sign(1, normalized_right) == -1,
		"normalized right-facing input mirrors only for screen-right movement"
	)
	var inconsistent := right.duplicate(true)
	inconsistent.runtime_facing = "screen_left"
	inconsistent.normalization_applied = false
	_check(
		_has_error(SourceOrientation.validate(inconsistent, "abc"), "normalization"),
		"runtime facing cannot differ without recorded normalization"
	)

	var uncertain := _orientation("unknown", 0.41)
	_check(
		_has_error(SourceOrientation.validate(uncertain, "abc"), "confidence"),
		"ambiguous visual orientation blocks the pipeline"
	)
	var stale := _orientation("screen_left", 0.92)
	_check(
		_has_error(SourceOrientation.validate(stale, "different"), "hash"),
		"orientation from another image is rejected"
	)
	var no_evidence := _orientation("screen_left", 0.92)
	no_evidence.evidence = {}
	_check(
		_has_error(SourceOrientation.validate(no_evidence, "abc"), "evidence"),
		"direction without visual evidence is rejected"
	)
	if failures == 0:
		print("PASS source orientation")
	quit(failures)


func _orientation(facing: String, confidence: float) -> Dictionary:
	return {
		"schema_version": 1,
		"source_image": "res://assets/character_source.jpg",
		"source_sha256": "abc",
		"facing": facing,
		"confidence": confidence,
		"minimum_confidence": 0.7,
		"method": "visual_pose_landmarks",
		"evidence": {
			"nose_relative_to_shoulder_mid": -0.31 if facing == "screen_left" else 0.31,
			"review": "face profile and torso direction agree",
		},
	}


func _has_error(errors: Array[String], fragment: String) -> bool:
	for error in errors:
		if fragment.to_lower() in error.to_lower():
			return true
	return false


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
