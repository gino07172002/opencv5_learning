class_name SourceOrientation
extends RefCounted

const DEFAULT_PATH := "res://assets/source_orientation.json"
const ALLOWED_METHODS := ["visual_agent", "visual_pose_landmarks", "user_confirmed_visual"]


class OrientationData extends RefCounted:
	var data: Dictionary = {}
	var errors: Array[String] = []

	func facing() -> String:
		return String(data.get("facing", "unknown"))

	func facing_sign() -> int:
		return -1 if facing() == "screen_left" else 1

	func runtime_facing() -> String:
		return String(data.get("runtime_facing", facing()))

	func runtime_facing_sign() -> int:
		return -1 if runtime_facing() == "screen_left" else 1

	func confidence() -> float:
		return float(data.get("confidence", 0.0))

	func visual_scale_sign(desired_facing: int) -> int:
		var desired := 1 if desired_facing > 0 else -1
		return 1 if desired == runtime_facing_sign() else -1


static func load_default():
	return load_path(DEFAULT_PATH)


static func load_path(path: String):
	var orientation := OrientationData.new()
	if not FileAccess.file_exists(path):
		orientation.errors.append("missing source orientation file: " + path)
		return orientation
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		orientation.errors.append("source orientation root must be an object")
		return orientation
	orientation.data = parsed
	var source_path := String(parsed.get("source_image", ""))
	var actual_hash := FileAccess.get_sha256(source_path) if FileAccess.file_exists(source_path) else ""
	orientation.errors = validate(parsed, actual_hash)
	return orientation


static func validate(candidate: Dictionary, actual_source_hash: String) -> Array[String]:
	var errors: Array[String] = []
	for key in [
		"schema_version",
		"source_image",
		"source_sha256",
		"facing",
		"confidence",
		"minimum_confidence",
		"method",
		"evidence",
	]:
		if not candidate.has(key):
			errors.append("missing source orientation field: " + key)
	if not errors.is_empty():
		return errors
	if String(candidate.source_sha256) != actual_source_hash:
		errors.append("source image hash does not match visual orientation evidence")
	var facing := String(candidate.facing)
	if facing not in ["screen_left", "screen_right"]:
		errors.append("visual facing must be screen_left or screen_right")
	var runtime_facing := String(candidate.get("runtime_facing", facing))
	if runtime_facing not in ["screen_left", "screen_right"]:
		errors.append("runtime_facing must be screen_left or screen_right")
	var normalization_applied := bool(candidate.get("normalization_applied", false))
	if (runtime_facing != facing) != normalization_applied:
		errors.append(
			"normalization_applied must record any original/runtime facing change"
		)
	var confidence := float(candidate.confidence)
	var minimum := float(candidate.minimum_confidence)
	if confidence < minimum:
		errors.append(
			"visual orientation confidence %.3f is below minimum %.3f" % [
				confidence, minimum
			]
		)
	if String(candidate.method) not in ALLOWED_METHODS:
		errors.append("unsupported visual orientation method")
	var evidence: Variant = candidate.evidence
	if not evidence is Dictionary or (evidence as Dictionary).is_empty():
		errors.append("visual orientation evidence is required")
	return errors


static func facing_sign(candidate: Dictionary) -> int:
	return -1 if String(candidate.get("facing", "unknown")) == "screen_left" else 1


static func visual_scale_sign(desired_facing: int, candidate: Dictionary) -> int:
	var desired := 1 if desired_facing > 0 else -1
	var runtime_facing := String(
		candidate.get("runtime_facing", candidate.get("facing", "unknown"))
	)
	var runtime_sign := -1 if runtime_facing == "screen_left" else 1
	return 1 if desired == runtime_sign else -1
