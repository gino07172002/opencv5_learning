class_name PartsManifest
extends RefCounted

const MANIFEST_PATH := "res://assets/parts_manifest.json"
const REQUIRED_KEYS := ["id", "texture", "bone", "pivot", "offset", "z_index"]


static func load_entries() -> Array:
	if not FileAccess.file_exists(MANIFEST_PATH):
		push_error("Missing parts manifest: " + MANIFEST_PATH)
		return []

	var file := FileAccess.open(MANIFEST_PATH, FileAccess.READ)
	if file == null:
		push_error("Cannot open parts manifest: " + MANIFEST_PATH)
		return []

	var parsed = JSON.parse_string(file.get_as_text())
	if not parsed is Array:
		push_error("Parts manifest root must be an array")
		return []

	var entries: Array = parsed
	for entry in entries:
		if not entry is Dictionary:
			push_error("Parts manifest entries must be objects")
			return []
		for key in REQUIRED_KEYS:
			if not entry.has(key):
				push_error("Part %s is missing %s" % [entry.get("id", "<unknown>"), key])
				return []
	return entries
