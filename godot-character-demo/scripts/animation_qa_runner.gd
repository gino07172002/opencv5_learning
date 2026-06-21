extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")
const CanonicalPose = preload("res://scripts/canonical_pose.gd")
const PoseGeometryAnalyzer = preload("res://scripts/pose_geometry_analyzer.gd")
const QaArtifacts = preload("res://scripts/qa_artifacts.gd")
const QaSampleCatalog = preload("res://scripts/qa_sample_catalog.gd")
const QaOverlayScript = preload("res://scripts/qa_overlay.gd")
const ReferencePoseLibrary = preload("res://scripts/reference_pose_library.gd")
const ReferencePoseComparator = preload("res://scripts/reference_pose_comparator.gd")
const SourceOrientation = preload("res://scripts/source_orientation.gd")

const OUTPUT_DIR := "res://qa/latest"
const SOURCE_PATHS := [
	"res://scripts/character_rig.gd",
	"res://scripts/canonical_pose.gd",
	"res://scripts/pose_geometry_analyzer.gd",
	"res://scripts/qa_artifacts.gd",
	"res://scripts/qa_overlay.gd",
	"res://scripts/qa_sample_catalog.gd",
	"res://scripts/reference_pose_library.gd",
	"res://scripts/reference_pose_comparator.gd",
	"res://scripts/source_orientation.gd",
	"res://scripts/visual_report_validator.gd",
	"res://assets/character_source.jpg",
	"res://assets/rig_contract.json",
	"res://assets/reference_poses/run_cycle_reference.json",
	"res://assets/source_orientation.json",
	"res://tools/character_parts.py",
	"res://tools/detect_source_orientation.js",
	"res://tools/source_facing_inference.js",
	"res://main.tscn",
]


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	_clear_directory(ProjectSettings.globalize_path(OUTPUT_DIR))
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT_DIR))
	var contract: Variant = RigContract.load_default()
	if not contract.errors.is_empty():
		push_error("Invalid rig contract: " + JSON.stringify(contract.errors))
		quit(1)
		return
	var reference_library: Variant = ReferencePoseLibrary.load_default()
	if not reference_library.errors.is_empty():
		push_error("Invalid reference pose library: " + JSON.stringify(reference_library.errors))
		quit(1)
		return
	var source_orientation: Variant = SourceOrientation.load_default()
	if not source_orientation.errors.is_empty():
		push_error(
			"Invalid source orientation: " + JSON.stringify(source_orientation.errors)
		)
		quit(1)
		return
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var analyzer: Variant = PoseGeometryAnalyzer.new(contract)
	var reference_comparator := ReferencePoseComparator.new()
	var overlay := QaOverlayScript.new()
	overlay.z_index = 1000
	overlay.visible = false
	scene.add_child(overlay)
	var poses: Array[Dictionary] = []
	var all_findings: Array[Dictionary] = []
	var reference_results: Array[Dictionary] = []
	var reference_findings: Array[Dictionary] = []
	var clean_images := {"walk": [], "run": []}
	var diagnostic_images := {"walk": [], "run": []}

	for clip_name in ["walk", "run"]:
		for sample in QaSampleCatalog.samples(clip_name):
			var sample_data := sample as Dictionary
			scene.set_preview_clip(clip_name, float(sample_data.time))
			scene.character.animation_player.pause()
			overlay.visible = false
			await process_frame
			await RenderingServer.frame_post_draw
			var clean_image := root.get_texture().get_image()
			clean_images[clip_name].append(clean_image)
			_save_image(clean_image, "%s/%s_clean.png" % [OUTPUT_DIR, sample_data.id])

			var pose: Dictionary = CanonicalPose.sample(
				scene.character,
				contract,
				clip_name,
				String(sample_data.id),
				String(sample_data.phase)
			)
			var findings: Array = analyzer.analyze_pose(pose)
			for finding in findings:
				var tagged: Dictionary = (finding as Dictionary).duplicate(true)
				tagged.sample_id = sample_data.id
				tagged.clip = clip_name
				all_findings.append(tagged)
			poses.append(pose)
			var target: Dictionary = reference_library.target_for_sample(
				String(sample_data.id)
			)
			var target_frame: Dictionary = {}
			var reference_passed := true
			if not target.is_empty():
				var reference_result: Dictionary = reference_comparator.compare(pose, target)
				reference_results.append(reference_result)
				reference_passed = reference_result.status == "pass"
				target_frame = reference_library.frame(String(target.get("frame_id", "")))
				for finding in reference_result.findings:
					var tagged: Dictionary = (finding as Dictionary).duplicate(true)
					tagged.sample_id = sample_data.id
					tagged.clip = clip_name
					tagged.frame_id = target.get("frame_id", "")
					reference_findings.append(tagged)
			overlay.configure(
				scene.character,
				contract,
				pose,
				findings.is_empty(),
				target,
				target_frame,
				reference_passed
			)
			overlay.visible = true
			await process_frame
			await RenderingServer.frame_post_draw
			var diagnostic_image := root.get_texture().get_image()
			diagnostic_images[clip_name].append(diagnostic_image)
			_save_image(
				diagnostic_image,
				"%s/%s_diagnostic.png" % [OUTPUT_DIR, sample_data.id]
			)

	for clip_name in ["walk", "run"]:
		_save_sheet(
			clean_images[clip_name],
			"%s/%s_clean_sheet.png" % [OUTPUT_DIR, clip_name]
		)
		_save_sheet(
			diagnostic_images[clip_name],
			"%s/%s_diagnostic_sheet.png" % [OUTPUT_DIR, clip_name]
		)

	var geometry_report := {
		"schema_version": 1,
		"status": "pass" if all_findings.is_empty() else "fail",
		"sample_count": poses.size(),
		"findings": all_findings,
	}
	var reference_report := {
		"schema_version": 1,
		"status": "pass" if reference_findings.is_empty() else "fail",
		"reference_path": "res://assets/reference_poses/run_cycle_reference.json",
		"sample_count": reference_results.size(),
		"results": reference_results,
		"findings": reference_findings,
	}
	_write_json(OUTPUT_DIR + "/poses.json", {"schema_version": 1, "poses": poses})
	_write_json(OUTPUT_DIR + "/geometry_report.json", geometry_report)
	_write_json(OUTPUT_DIR + "/reference_report.json", reference_report)
	var manifest: Dictionary = QaArtifacts.build_manifest(SOURCE_PATHS)
	manifest.artifacts = [
		"poses.json",
		"geometry_report.json",
		"reference_report.json",
		"visual_review_packet.json",
		"walk_clean_sheet.png",
		"walk_diagnostic_sheet.png",
		"run_clean_sheet.png",
		"run_diagnostic_sheet.png",
	]
	_write_json(OUTPUT_DIR + "/manifest.json", manifest)
	_write_json(OUTPUT_DIR + "/visual_review_packet.json", {
		"schema_version": 1,
		"source_fingerprint": manifest.source_fingerprint,
		"contract_path": "res://assets/rig_contract.json",
		"reference_path": "res://assets/run_reference.jpg",
		"reference_contract_path": "res://assets/reference_poses/run_cycle_reference.json",
		"reference_report": "reference_report.json",
		"source_orientation": {
			"original_facing": source_orientation.facing(),
			"runtime_facing": source_orientation.runtime_facing(),
			"confidence": source_orientation.confidence(),
			"method": source_orientation.data.get("method", ""),
			"normalization_applied": source_orientation.data.get(
				"normalization_applied", false
			),
		},
		"required_samples": poses.map(func(item): return item.sample_id),
		"clean_sheets": ["walk_clean_sheet.png", "run_clean_sheet.png"],
		"diagnostic_sheets": [
			"walk_diagnostic_sheet.png", "run_diagnostic_sheet.png"
		],
		"defect_categories": [
			"wrong_facing",
			"reversed_limb",
			"reversed_knee",
			"reversed_elbow",
			"implausible_torso_head",
			"foot_sliding_or_floating",
			"limb_intersection_or_detached_joint",
			"incorrect_near_far_occlusion",
			"broken_silhouette",
			"reference_phase_mismatch",
		],
		"instructions": "Review every required sample independently; free-form approval is invalid.",
	})
	print("QA_ARTIFACTS ", ProjectSettings.globalize_path(OUTPUT_DIR))
	print("QA_GEOMETRY ", geometry_report.status, " findings=", all_findings.size())
	print(
		"QA_REFERENCE ",
		reference_report.status,
		" findings=",
		reference_findings.size()
	)
	scene.queue_free()
	await process_frame
	quit(0 if all_findings.is_empty() and reference_findings.is_empty() else 2)


func _save_sheet(images: Array, path: String) -> void:
	var sheet := Image.create_empty(2560, 1440, false, Image.FORMAT_RGBA8)
	sheet.fill(Color("#071014"))
	for index in range(images.size()):
		var cell: Image = (images[index] as Image).duplicate()
		cell.resize(640, 360, Image.INTERPOLATE_LANCZOS)
		var destination := Vector2i((index % 4) * 640, int(index / 4) * 360)
		sheet.blit_rect(cell, Rect2i(Vector2i.ZERO, cell.get_size()), destination)
	_save_image(sheet, path)


func _save_image(image: Image, path: String) -> void:
	var error := image.save_png(path)
	if error != OK:
		push_error("Failed to save %s: %s" % [path, error_string(error)])


func _write_json(path: String, value: Variant) -> void:
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		push_error("Cannot write " + path)
		return
	file.store_string(JSON.stringify(value, "\t"))


func _clear_directory(path: String) -> void:
	if not DirAccess.dir_exists_absolute(path):
		return
	var directory := DirAccess.open(path)
	if directory == null:
		return
	directory.list_dir_begin()
	var entry := directory.get_next()
	while not entry.is_empty():
		var child := path.path_join(entry)
		if directory.current_is_dir():
			_clear_directory(child)
			DirAccess.remove_absolute(child)
		else:
			DirAccess.remove_absolute(child)
		entry = directory.get_next()
	directory.list_dir_end()
