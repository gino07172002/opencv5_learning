extends SceneTree

const CharacterState = preload("res://scripts/character_state.gd")

var failures := 0


func _init() -> void:
	_check(CharacterState.locomotion_clip(0.0, false) == "idle", "zero input idles")
	_check(CharacterState.locomotion_clip(1.0, false) == "walk", "movement walks")
	_check(CharacterState.locomotion_clip(-1.0, true) == "run", "shift movement runs")
	_check(CharacterState.can_start_action("walk", "attack"), "attack overrides walk")
	_check(not CharacterState.can_start_action("defeat", "attack"), "attack cannot override defeat")
	_check(CharacterState.recovery_clip("attack", 0.0, false) == "idle", "attack recovers to idle")
	_check(CharacterState.recovery_clip("attack", 1.0, true) == "run", "attack recovers to locomotion")
	_check(CharacterState.holds_final_pose("kneeling"), "kneeling holds")
	_check(CharacterState.holds_final_pose("defeat"), "defeat holds")
	_check(not CharacterState.holds_final_pose("attack"), "attack does not hold")
	_check(CharacterState.reset_clip() == "idle", "reset returns idle")
	if failures == 0:
		print("PASS character state")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
