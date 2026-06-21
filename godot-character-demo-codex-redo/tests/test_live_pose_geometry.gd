extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")
const CanonicalPose = preload("res://scripts/canonical_pose.gd")
const PoseGeometryAnalyzer = preload("res://scripts/pose_geometry_analyzer.gd")

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var contract: Variant = RigContract.load_default()
	var analyzer: Variant = PoseGeometryAnalyzer.new(contract)
	for sample in [
		{"clip": "walk", "time": 0.0, "id": "walk_00_contact", "phase": "contact"},
		{"clip": "walk", "time": 0.25, "id": "walk_02_passing", "phase": "passing"},
		{"clip": "walk", "time": 0.5, "id": "walk_04_contact", "phase": "contact"},
		{"clip": "walk", "time": 0.75, "id": "walk_06_passing", "phase": "passing"},
		{"clip": "run", "time": 0.0, "id": "run_00_contact", "phase": "contact"},
		{"clip": "run", "time": 0.0583, "id": "run_01_compression", "phase": "compression"},
		{"clip": "run", "time": 0.175, "id": "run_03_push", "phase": "push"},
		{"clip": "run", "time": 0.2917, "id": "run_05_flight", "phase": "flight"},
		{"clip": "run", "time": 0.35, "id": "run_06_contact", "phase": "contact"},
		{"clip": "run", "time": 0.4083, "id": "run_07_compression", "phase": "compression"},
		{"clip": "run", "time": 0.525, "id": "run_09_push", "phase": "push"},
		{"clip": "run", "time": 0.6417, "id": "run_11_flight", "phase": "flight"},
	]:
		scene.set_preview_clip(sample.clip, sample.time)
		scene.character.animation_player.pause()
		await process_frame
		var pose := CanonicalPose.sample(
			scene.character, contract, sample.clip, sample.id, sample.phase
		)
		var findings: Array = analyzer.analyze_pose(pose)
		_check(
			findings.is_empty(),
			"%s passes live geometry gate%s" % [
				sample.id,
				"" if findings.is_empty() else ": " + JSON.stringify(findings),
			]
		)
	if failures == 0:
		print("PASS live pose geometry")
	scene.queue_free()
	await process_frame
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
