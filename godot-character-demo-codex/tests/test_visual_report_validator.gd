extends SceneTree

const VisualReportValidator = preload("res://scripts/visual_report_validator.gd")

var failures := 0


func _init() -> void:
	var packet := {
		"source_fingerprint": "abc123",
		"required_samples": ["walk_00_contact", "run_00_contact"],
		"defect_categories": ["reversed_knee", "broken_silhouette"],
	}
	var valid := _valid_report()
	_check(
		VisualReportValidator.validate(valid, packet).is_empty(),
		"complete visual report passes"
	)
	var wrong_hash: Dictionary = valid.duplicate(true)
	wrong_hash.source_fingerprint = "stale"
	_check(
		_has_error(VisualReportValidator.validate(wrong_hash, packet), "source_fingerprint"),
		"stale visual report is rejected"
	)
	var missing_sample: Dictionary = valid.duplicate(true)
	missing_sample.samples.pop_back()
	_check(
		_has_error(VisualReportValidator.validate(missing_sample, packet), "missing sample"),
		"report missing a required sample is rejected"
	)
	var blocking: Dictionary = valid.duplicate(true)
	blocking.findings = [{
		"sample_id": "run_00_contact",
		"category": "reversed_knee",
		"severity": "blocking",
		"chain": "near_leg",
		"evidence": "knee bends toward the travel direction",
		"requested_correction": "move ankle behind knee"
	}]
	_check(
		_has_error(VisualReportValidator.validate(blocking, packet), "blocking"),
		"blocking visual defect rejects the report"
	)
	var free_form := {
		"source_fingerprint": "abc123",
		"reviewer": "independent_visual_agent",
		"verdict": "pass",
		"notes": "looks good"
	}
	_check(
		not VisualReportValidator.validate(free_form, packet).is_empty(),
		"free-form approval cannot pass"
	)
	if failures == 0:
		print("PASS visual report validator")
	quit(failures)


func _valid_report() -> Dictionary:
	return {
		"schema_version": 1,
		"source_fingerprint": "abc123",
		"reviewer": "independent_visual_agent",
		"verdict": "pass",
		"samples": [
			_sample("walk_00_contact"),
			_sample("run_00_contact"),
		],
		"findings": [],
	}


func _sample(sample_id: String) -> Dictionary:
	return {
		"sample_id": sample_id,
		"silhouette": "pass",
		"anatomy": "pass",
		"occlusion": "pass",
		"reference_match": "pass",
		"notes": "",
	}


func _has_error(errors: Array, fragment: String) -> bool:
	for error in errors:
		if String(error).contains(fragment):
			return true
	return false


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
