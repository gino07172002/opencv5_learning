extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")
const CanonicalPose = preload("res://scripts/canonical_pose.gd")

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	scene.set_preview_clip("run", 0.0583)
	scene.character.animation_player.pause()
	await process_frame
	var contract: Variant = RigContract.load_default()
	var pose: Dictionary = CanonicalPose.sample(
		scene.character,
		contract,
		"run",
		"run_01_compression",
		"compression"
	)
	_check(pose.facing == "screen_left", "canonical pose declares screen-left facing")
	_check(
		pose.source_orientation.original_facing == "screen_left",
		"canonical pose records visually detected source facing"
	)
	_check(
		float(pose.source_orientation.confidence) >= 0.7,
		"canonical pose records source-facing confidence"
	)
	_check(
		pose.source_orientation.runtime_facing == "screen_left",
		"canonical pose records normalized runtime facing"
	)
	_check(pose.sample_id == "run_01_compression", "canonical pose keeps sample id")
	_check(pose.joints.has("near_knee"), "canonical pose exports near knee")
	_check(pose.joints.has("far_elbow"), "canonical pose exports far elbow")
	_check(
		pose.chains.near_arm.bones == contract.chain("near", "arm"),
		"canonical pose uses contract near arm mapping"
	)
	_check(
		absf(float(pose.joints.near_knee[0])) < 2.0
		and absf(float(pose.joints.near_knee[1])) < 2.0,
		"canonical joint coordinates are root-centered and normalized"
	)
	_check(pose.z_indices.has("near_lower_arm"), "canonical pose exports semantic layers")
	if failures == 0:
		print("PASS canonical pose")
	scene.queue_free()
	await process_frame
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
