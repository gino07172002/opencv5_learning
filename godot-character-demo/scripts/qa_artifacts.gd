class_name QaArtifacts
extends RefCounted


static func build_manifest(source_paths: Array, capture_unix := -1.0) -> Dictionary:
	var timestamp := capture_unix
	if timestamp < 0.0:
		timestamp = Time.get_unix_time_from_system()
	var hashes := {}
	var newest_source := 0.0
	for source_path in source_paths:
		var path := String(source_path)
		hashes[path] = FileAccess.get_sha256(path)
		newest_source = maxf(newest_source, float(FileAccess.get_modified_time(path)))
	return {
		"schema_version": 1,
		"captured_at_unix": timestamp,
		"captured_at_utc": Time.get_datetime_string_from_unix_time(int(timestamp)),
		"newest_source_unix": newest_source,
		"source_hashes": hashes,
		"source_fingerprint": fingerprint(hashes),
	}


static func fingerprint(source_hashes: Dictionary) -> String:
	var paths := source_hashes.keys()
	paths.sort()
	var components: Array[String] = []
	for path in paths:
		components.append("%s=%s" % [String(path), String(source_hashes[path])])
	return "\n".join(components).sha256_text()


static func is_fresh(
	manifest: Dictionary,
	source_paths: Array,
	newest_source_override := -1.0
) -> bool:
	if not manifest.has("source_hashes") or not manifest.has("captured_at_unix"):
		return false
	var stored_hashes: Dictionary = manifest.source_hashes
	var newest_source := newest_source_override
	for source_path in source_paths:
		var path := String(source_path)
		if not stored_hashes.has(path):
			return false
		if String(stored_hashes[path]) != FileAccess.get_sha256(path):
			return false
		if newest_source < 0.0:
			newest_source = maxf(newest_source, float(FileAccess.get_modified_time(path)))
	return float(manifest.captured_at_unix) >= newest_source
