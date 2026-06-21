extends SceneTree

const ReferencePoseLibrary = preload("res://scripts/reference_pose_library.gd")

var failures := 0


func _init() -> void:
	var library: Variant = ReferencePoseLibrary.load_default()
	_check(library.errors.is_empty(), "reference pose library loads")
	_check(library.frames.size() == 12, "reference sheet defines all 12 frames")
	var target: Dictionary = library.target_for_sample("run_00_contact")
	_check(not target.is_empty(), "run sample resolves to a reference target")
	_check(String(target.get("frame_id", "")) == "run_ref_01", "sample maps to expected frame")
	_check(
		(target.get("constraints", []) as Array).size() >= 2,
		"target includes measurable pose constraints"
	)
	_check(
		library.target_for_sample("walk_00_contact").is_empty(),
		"run reference does not pretend to validate walk"
	)
	if failures == 0:
		print("PASS reference pose library")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
