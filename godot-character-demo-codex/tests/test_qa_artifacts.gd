extends SceneTree

const QaArtifacts = preload("res://scripts/qa_artifacts.gd")

var failures := 0


func _init() -> void:
	var sources := [
		"res://scripts/character_rig.gd",
		"res://assets/rig_contract.json",
		"res://main.tscn",
	]
	var manifest: Dictionary = QaArtifacts.build_manifest(sources, 42.0)
	_check(manifest.source_hashes.size() == 3, "manifest hashes every required source")
	_check(String(manifest.source_fingerprint).length() == 64, "manifest has SHA-256 fingerprint")
	_check(QaArtifacts.is_fresh(manifest, sources, 41.0), "matching source manifest is fresh")
	var changed: Dictionary = manifest.duplicate(true)
	changed.source_hashes["res://main.tscn"] = "stale"
	_check(not QaArtifacts.is_fresh(changed, sources, 41.0), "source hash mismatch is stale")
	_check(not QaArtifacts.is_fresh(manifest, sources, 43.0), "capture older than source is stale")
	if failures == 0:
		print("PASS qa artifacts")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
