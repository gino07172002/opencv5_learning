extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")
const CanonicalPose = preload("res://scripts/canonical_pose.gd")
const QaSampleCatalog = preload("res://scripts/qa_sample_catalog.gd")
const ReferencePoseLibrary = preload("res://scripts/reference_pose_library.gd")
const ReferencePoseComparator = preload("res://scripts/reference_pose_comparator.gd")

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var contract: Variant = RigContract.load_default()
	var library: Variant = ReferencePoseLibrary.load_default()
	var comparator := ReferencePoseComparator.new()
	for sample in QaSampleCatalog.samples("run"):
		var sample_data := sample as Dictionary
		scene.set_preview_clip("run", float(sample_data.time))
		scene.character.animation_player.pause()
		await process_frame
		var pose := CanonicalPose.sample(
			scene.character,
			contract,
			"run",
			String(sample_data.id),
			String(sample_data.phase)
		)
		var result: Dictionary = comparator.compare(
			pose, library.target_for_sample(String(sample_data.id))
		)
		_check(
			result.status == "pass",
			"%s matches reference polarity%s" % [
				sample_data.id,
				"" if result.status == "pass" else ": " + JSON.stringify(result.findings),
			]
		)
	if failures == 0:
		print("PASS live reference pose")
	scene.queue_free()
	await process_frame
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
