class_name ReferencePoseLibrary
extends RefCounted

const DEFAULT_PATH := "res://assets/reference_poses/run_cycle_reference.json"


class LibraryData extends RefCounted:
	var data: Dictionary = {}
	var frames: Dictionary = {}
	var targets: Dictionary = {}
	var errors: Array[String] = []

	func target_for_sample(sample_id: String) -> Dictionary:
		return (targets.get(sample_id, {}) as Dictionary).duplicate(true)

	func frame(frame_id: String) -> Dictionary:
		return (frames.get(frame_id, {}) as Dictionary).duplicate(true)


static func load_default():
	return load_path(DEFAULT_PATH)


static func load_path(path: String):
	var library := LibraryData.new()
	if not FileAccess.file_exists(path):
		library.errors.append("missing reference pose file: " + path)
		return library
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		library.errors.append("reference pose root must be an object")
		return library
	library.data = parsed
	library.errors = validate(parsed)
	if not library.errors.is_empty():
		return library
	for frame in parsed.get("frames", []):
		var frame_data := frame as Dictionary
		library.frames[String(frame_data.id)] = frame_data
	for target in parsed.get("sample_targets", []):
		var target_data := target as Dictionary
		library.targets[String(target_data.sample_id)] = target_data
	return library


static func validate(candidate: Dictionary) -> Array[String]:
	var result: Array[String] = []
	for key in ["schema_version", "source_image", "coordinate_system", "frames", "sample_targets"]:
		if not candidate.has(key):
			result.append("missing required key: " + key)
	if not result.is_empty():
		return result
	var frame_ids := {}
	var frames_value: Variant = candidate.get("frames", [])
	if not frames_value is Array:
		result.append("frames must be an array")
		return result
	for frame in frames_value:
		if not frame is Dictionary:
			result.append("frame must be an object")
			continue
		var frame_id := String((frame as Dictionary).get("id", ""))
		if frame_id.is_empty():
			result.append("frame id cannot be empty")
		elif frame_ids.has(frame_id):
			result.append("duplicate frame id: " + frame_id)
		frame_ids[frame_id] = true
		if ((frame as Dictionary).get("crop", []) as Array).size() != 4:
			result.append("frame crop must contain four values: " + frame_id)
		if not (frame as Dictionary).get("landmarks", {}) is Dictionary:
			result.append("frame landmarks must be an object: " + frame_id)
	for target in candidate.get("sample_targets", []):
		if not target is Dictionary:
			result.append("sample target must be an object")
			continue
		var target_data := target as Dictionary
		var sample_id := String(target_data.get("sample_id", ""))
		var frame_id := String(target_data.get("frame_id", ""))
		if sample_id.is_empty():
			result.append("sample target id cannot be empty")
		if not frame_ids.has(frame_id):
			result.append("sample target references unknown frame: " + frame_id)
		var constraints: Variant = target_data.get("constraints", [])
		if not constraints is Array or (constraints as Array).is_empty():
			result.append("sample target requires constraints: " + sample_id)
	return result
