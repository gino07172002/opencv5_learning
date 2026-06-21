class_name ReferencePoseComparator
extends RefCounted


func compare(pose: Dictionary, target: Dictionary) -> Dictionary:
	var findings: Array[Dictionary] = []
	var metrics: Array[Dictionary] = []
	var sample_id := String(pose.get("sample_id", ""))
	var target_phase := String(target.get("phase", ""))
	if String(pose.get("phase", "")) != target_phase:
		findings.append(_finding(
			"reference_phase_mismatch",
			"blocking",
			"rendered phase does not match annotated reference phase",
			{"actual": pose.get("phase", ""), "expected": target_phase}
		))
	var joints: Dictionary = pose.get("joints", {})
	for constraint in target.get("constraints", []):
		var rule := constraint as Dictionary
		var rule_type := String(rule.get("type", ""))
		if rule_type not in ["x_order", "y_order"]:
			findings.append(_finding(
				"unsupported_reference_constraint",
				"blocking",
				"unsupported reference constraint: " + rule_type
			))
			continue
		var a_name := String(rule.get("a", ""))
		var b_name := String(rule.get("b", ""))
		if not joints.has(a_name) or not joints.has(b_name):
			findings.append(_finding(
				"missing_reference_joint",
				"blocking",
				"reference comparison is missing %s or %s" % [a_name, b_name]
			))
			continue
		var axis := 0 if rule_type == "x_order" else 1
		var a_value := float((joints[a_name] as Array)[axis])
		var b_value := float((joints[b_name] as Array)[axis])
		var actual_gap := b_value - a_value
		var minimum_gap := float(rule.get("min_gap", 0.0))
		var passed := actual_gap >= minimum_gap
		metrics.append({
			"type": rule_type,
			"a": a_name,
			"b": b_name,
			"actual_gap": actual_gap,
			"minimum_gap": minimum_gap,
			"passed": passed,
		})
		if not passed:
			findings.append(_finding(
				"reference_polarity_mismatch",
				"blocking",
				"%s must precede %s on reference %s-axis" % [
					a_name, b_name, "x" if axis == 0 else "y"
				],
				{
					"a": a_name,
					"b": b_name,
					"actual_gap": actual_gap,
					"minimum_gap": minimum_gap,
				}
			))
	return {
		"schema_version": 1,
		"sample_id": sample_id,
		"frame_id": String(target.get("frame_id", "")),
		"phase": target_phase,
		"status": "pass" if findings.is_empty() else "fail",
		"metrics": metrics,
		"findings": findings,
	}


func _finding(
	code: String,
	severity: String,
	message: String,
	measurements := {}
) -> Dictionary:
	return {
		"code": code,
		"severity": severity,
		"message": message,
		"measurements": measurements,
	}
