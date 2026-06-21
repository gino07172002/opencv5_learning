extends SceneTree

const FIXTURE_PATH := "res://assets/spine/character.spine.json"
const REQUIRED_CLIPS := ["idle", "walk", "run", "attack", "kneeling", "defeat"]

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	_check(FileAccess.file_exists(FIXTURE_PATH), "character Spine fixture exists")
	if not FileAccess.file_exists(FIXTURE_PATH):
		quit(failures)
		return

	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(FIXTURE_PATH))
	_check(parsed is Dictionary, "fixture is valid JSON")
	if not parsed is Dictionary:
		quit(failures)
		return

	var data := parsed as Dictionary
	var bones: Array = data.get("bones", [])
	var slots: Array = data.get("slots", [])
	var animations: Dictionary = data.get("animations", {})
	_check(bones.size() >= 18, "fixture has a complete humanoid skeleton")
	_check(_connected_bone_count(bones) >= bones.size() - 1, "bone hierarchy is connected")
	_check(slots.size() == 21, "fixture has all 21 segmented attachments")
	for slot in slots:
		var slot_name := String(slot.get("name", ""))
		var attachment := _attachment_for_slot(data, slot_name, String(slot.get("attachment", "")))
		_check(
			String(attachment.get("path", "")).ends_with(".png"),
			slot_name + " attachment points to a PNG"
		)
	for clip_name in REQUIRED_CLIPS:
		_check(animations.has(clip_name), "fixture animation " + clip_name)

	if failures == 0:
		print("PASS spine fixture")
	quit(failures)


func _connected_bone_count(bones: Array) -> int:
	var names := {}
	for spec in bones:
		names[String(spec.get("name", ""))] = true
	var count := 0
	for spec in bones:
		var parent := String(spec.get("parent", ""))
		if parent.is_empty() or names.has(parent):
			count += 1
	return count


func _attachment_for_slot(data: Dictionary, slot_name: String, attachment_name: String) -> Dictionary:
	var skins: Array = data.get("skins", [])
	if skins.is_empty():
		return {}
	var attachments: Dictionary = (skins[0] as Dictionary).get("attachments", {})
	return (attachments.get(slot_name, {}) as Dictionary).get(attachment_name, {})


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
