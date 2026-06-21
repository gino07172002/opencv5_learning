extends SceneTree

const AnimationCatalog = preload("res://scripts/animation_catalog.gd")

var failures := 0


func _init() -> void:
	var expected := ["idle", "walk", "run", "attack", "kneeling", "defeat"]
	_check(AnimationCatalog.clip_names() == expected, "required clip order")
	_check(AnimationCatalog.is_looping("idle"), "idle loops")
	_check(AnimationCatalog.is_looping("walk"), "walk loops")
	_check(AnimationCatalog.is_looping("run"), "run loops")
	_check(not AnimationCatalog.is_looping("attack"), "attack is one-shot")
	_check(AnimationCatalog.blocks_movement("kneeling"), "kneeling blocks movement")
	_check(AnimationCatalog.blocks_movement("defeat"), "defeat blocks movement")
	_check(AnimationCatalog.action_priority("defeat") > AnimationCatalog.action_priority("attack"), "defeat outranks attack")
	if failures == 0:
		print("PASS animation contract")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
