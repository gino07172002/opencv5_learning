class_name QaOverlay
extends Node2D

var rig
var contract
var pose: Dictionary = {}
var geometry_ok := false
var reference_target: Dictionary = {}
var reference_frame: Dictionary = {}
var reference_ok := true


func configure(
	character_rig,
	rig_contract,
	canonical_pose: Dictionary,
	passed: bool,
	target := {},
	target_frame := {},
	target_passed := true
) -> void:
	rig = character_rig
	contract = rig_contract
	pose = canonical_pose
	geometry_ok = passed
	reference_target = (target as Dictionary).duplicate(true)
	reference_frame = (target_frame as Dictionary).duplicate(true)
	reference_ok = bool(target_passed)
	queue_redraw()


func _draw() -> void:
	if rig == null or contract == null or pose.is_empty():
		return
	var cyan := Color("#42e8dc")
	var amber := Color("#ffbd59")
	var red := Color("#ff6b6b")
	var green := Color("#8ee3a1")
	draw_rect(Rect2(392, 12, 600, 100), Color(0.02, 0.06, 0.08, 0.88), true)
	draw_rect(Rect2(392, 12, 600, 100), Color("#31515a"), false, 1.0)
	draw_string(
		ThemeDB.fallback_font,
		Vector2(408, 35),
		"%s  %s  %s" % [
			String(pose.get("clip", "")).to_upper(),
			String(pose.get("phase", "")).to_upper(),
			String(pose.get("sample_id", "")),
		],
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		16,
		Color.WHITE
	)
	draw_string(
		ThemeDB.fallback_font,
		Vector2(408, 62),
		"MOVEMENT  <---  SCREEN LEFT",
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		18,
		cyan
	)
	var source_orientation: Dictionary = pose.get("source_orientation", {})
	draw_string(
		ThemeDB.fallback_font,
		Vector2(408, 86),
		"SOURCE %s -> RUNTIME %s  %.0f%%" % [
			_short_facing(String(source_orientation.get("original_facing", "unknown"))),
			_short_facing(String(source_orientation.get("runtime_facing", "unknown"))),
			float(source_orientation.get("confidence", 0.0)) * 100.0,
		],
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		13,
		Color("#c4b5fd")
	)
	draw_string(
		ThemeDB.fallback_font,
		Vector2(808, 62),
		"GEOMETRY: " + ("PASS" if geometry_ok else "FAIL"),
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		16,
		green if geometry_ok else red
	)
	draw_line(Vector2(80, 680), Vector2(1200, 680), amber, 2.0)
	_draw_chain("near", "arm", cyan, Vector2(12, -12))
	_draw_chain("near", "leg", cyan, Vector2(12, 18))
	_draw_chain("far", "arm", amber, Vector2(-55, -12))
	_draw_chain("far", "leg", amber, Vector2(-55, 18))
	_draw_reference_panel()


func _draw_chain(side: String, limb: String, color: Color, label_offset: Vector2) -> void:
	var bone_names: Array = contract.chain(side, limb)
	var points: Array[Vector2] = []
	for bone_name in bone_names:
		points.append((rig.bones[String(bone_name)] as Bone2D).global_position)
	for index in range(points.size() - 1):
		draw_line(points[index], points[index + 1], color, 4.0)
	for point in points:
		draw_circle(point, 6.0, Color(0.02, 0.04, 0.05, 0.95))
		draw_circle(point, 4.0, color)
	draw_string(
		ThemeDB.fallback_font,
		points[0] + label_offset,
		("%s %s" % [side, limb]).to_upper(),
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		14,
		color
	)


func _draw_reference_panel() -> void:
	var panel := Rect2(1030, 12, 230, 160)
	draw_rect(panel, Color(0.02, 0.06, 0.08, 0.9), true)
	draw_rect(panel, Color("#7f5aa8"), false, 1.0)
	if reference_target.is_empty() or reference_frame.is_empty():
		draw_string(
			ThemeDB.fallback_font,
			Vector2(1044, 38),
			"REFERENCE: N/A",
			HORIZONTAL_ALIGNMENT_LEFT,
			-1,
			15,
			Color("#9db0b7")
		)
		return
	var magenta := Color("#e58cff")
	var status_color := Color("#8ee3a1") if reference_ok else Color("#ff6b6b")
	draw_string(
		ThemeDB.fallback_font,
		Vector2(1044, 35),
		"REFERENCE %s  %s" % [
			String(reference_target.get("frame_id", "")).trim_prefix("run_ref_"),
			"PASS" if reference_ok else "FAIL",
		],
		HORIZONTAL_ALIGNMENT_LEFT,
		-1,
		15,
		status_color
	)
	var landmarks: Dictionary = reference_frame.get("landmarks", {})
	var origin := Vector2(1050, 48)
	var size := Vector2(190, 103)
	var points := {}
	for landmark_name in landmarks:
		var coordinates := landmarks[landmark_name] as Array
		points[landmark_name] = origin + Vector2(
			float(coordinates[0]) * size.x,
			float(coordinates[1]) * size.y
		)
	for pair in [
		["head", "hips"],
		["hips", "lead_ankle"],
		["hips", "trail_ankle"],
		["hips", "lead_wrist"],
		["hips", "trail_wrist"],
	]:
		if points.has(pair[0]) and points.has(pair[1]):
			draw_line(points[pair[0]], points[pair[1]], magenta, 2.0)
	for point in points.values():
		draw_circle(point, 3.5, magenta)


func _short_facing(value: String) -> String:
	if value == "screen_left":
		return "LEFT"
	if value == "screen_right":
		return "RIGHT"
	return "UNKNOWN"
