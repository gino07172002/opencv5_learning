class_name VisualReportValidator
extends RefCounted

const SAMPLE_FIELDS := [
	"sample_id",
	"silhouette",
	"anatomy",
	"occlusion",
	"reference_match",
	"notes",
]


static func validate(report: Dictionary, packet: Dictionary) -> Array[String]:
	var errors: Array[String] = []
	for field in [
		"schema_version",
		"source_fingerprint",
		"reviewer",
		"verdict",
		"samples",
		"findings",
	]:
		if not report.has(field):
			errors.append("missing report field: " + field)
	if not errors.is_empty():
		return errors
	if int(report.schema_version) != 1:
		errors.append("unsupported schema_version")
	if String(report.source_fingerprint) != String(packet.get("source_fingerprint", "")):
		errors.append("source_fingerprint does not match current capture")
	if String(report.reviewer) != "independent_visual_agent":
		errors.append("reviewer must be independent_visual_agent")
	var reviewed_ids := {}
	for sample in report.samples as Array:
		if not sample is Dictionary:
			errors.append("sample verdict must be an object")
			continue
		var sample_data := sample as Dictionary
		for field in SAMPLE_FIELDS:
			if not sample_data.has(field):
				errors.append("sample verdict missing field: " + field)
		if sample_data.has("sample_id"):
			reviewed_ids[String(sample_data.sample_id)] = true
		for rating_field in ["silhouette", "anatomy", "occlusion", "reference_match"]:
			if sample_data.has(rating_field) and String(sample_data[rating_field]) not in [
				"pass", "warning", "fail"
			]:
				errors.append("invalid sample rating: " + rating_field)
	for required_id in packet.get("required_samples", []) as Array:
		if not reviewed_ids.has(String(required_id)):
			errors.append("missing sample verdict: " + String(required_id))
	var allowed_categories: Array = packet.get("defect_categories", [])
	for finding in report.findings as Array:
		if not finding is Dictionary:
			errors.append("finding must be an object")
			continue
		var finding_data := finding as Dictionary
		for field in [
			"sample_id",
			"category",
			"severity",
			"chain",
			"evidence",
			"requested_correction",
		]:
			if not finding_data.has(field):
				errors.append("finding missing field: " + field)
		if finding_data.has("category") and not allowed_categories.has(
			String(finding_data.category)
		):
			errors.append("unknown defect category: " + String(finding_data.category))
		if String(finding_data.get("severity", "")) == "blocking":
			errors.append("blocking visual finding: " + String(finding_data.get("sample_id", "")))
	if String(report.verdict) != "pass":
		errors.append("visual verdict is not pass")
	for sample in report.samples as Array:
		if sample is Dictionary:
			for rating_field in ["silhouette", "anatomy", "occlusion", "reference_match"]:
				if String((sample as Dictionary).get(rating_field, "fail")) == "fail":
					errors.append(
						"sample rating failed: %s %s" % [
							String((sample as Dictionary).get("sample_id", "")),
							rating_field,
						]
					)
	return errors
