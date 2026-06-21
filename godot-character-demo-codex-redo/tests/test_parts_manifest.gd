extends SceneTree

const REQUIRED_PARTS := [
	"back_hair",
	"back_ribbons",
	"back_upper_arm",
	"back_lower_arm",
	"back_hand",
	"back_upper_leg",
	"back_lower_leg",
	"back_foot",
	"torso",
	"pelvis",
	"neck",
	"head",
	"front_hair",
	"front_ribbon",
	"front_upper_arm",
	"front_lower_arm",
	"front_hand",
	"front_upper_leg",
	"front_lower_leg",
	"front_foot",
	"sword",
]

var failures := 0


func _init() -> void:
	if not ResourceLoader.exists("res://scripts/parts_manifest.gd"):
		_fail("parts manifest loader exists")
		finish()
		return

	var manifest_script = load("res://scripts/parts_manifest.gd")
	var entries: Array = manifest_script.load_entries()
	var by_id := {}
	for entry in entries:
		if entry is Dictionary and entry.has("id"):
			by_id[String(entry.id)] = entry

	for part_id in REQUIRED_PARTS:
		_check(by_id.has(part_id), "required part " + part_id)
		if not by_id.has(part_id):
			continue
		var entry: Dictionary = by_id[part_id]
		for key in ["texture", "bone", "pivot", "offset", "z_index"]:
			_check(entry.has(key), "%s has %s" % [part_id, key])
		if entry.has("texture"):
			_check(FileAccess.file_exists(String(entry.texture)), part_id + " texture exists")

	finish()


func finish() -> void:
	if failures == 0:
		print("PASS parts manifest")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		_fail(label)


func _fail(label: String) -> void:
	push_error("FAIL " + label)
	failures += 1
