extends SceneTree

const VisualReportValidator = preload("res://scripts/visual_report_validator.gd")


func _init() -> void:
	var arguments := OS.get_cmdline_user_args()
	var report_path := _argument_value(arguments, "--report")
	var packet_path := _argument_value(arguments, "--packet")
	if report_path.is_empty() or packet_path.is_empty():
		push_error("Usage: -- --report <path> --packet <path>")
		quit(2)
		return
	var report := _load_json(report_path)
	var packet := _load_json(packet_path)
	var errors := VisualReportValidator.validate(report, packet)
	if not errors.is_empty():
		print(JSON.stringify({"status": "fail", "errors": errors}))
		quit(1)
		return
	print(JSON.stringify({"status": "pass", "samples": (report.samples as Array).size()}))
	quit(0)


func _argument_value(arguments: PackedStringArray, name: String) -> String:
	var index := arguments.find(name)
	if index < 0 or index + 1 >= arguments.size():
		return ""
	return arguments[index + 1]


func _load_json(path: String) -> Dictionary:
	var resolved := path
	if not path.begins_with("res://") and not path.is_absolute_path():
		resolved = ProjectSettings.globalize_path("res://" + path)
	if not FileAccess.file_exists(resolved):
		return {}
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(resolved))
	return parsed if parsed is Dictionary else {}
