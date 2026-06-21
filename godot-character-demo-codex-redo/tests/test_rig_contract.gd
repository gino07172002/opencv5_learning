extends SceneTree

const RigContract = preload("res://scripts/rig_contract.gd")

var failures := 0


func _init() -> void:
	var contract: Variant = RigContract.load_default()
	_check(contract.errors.is_empty(), "default rig contract is valid")
	_check(contract.canonical_facing() == "screen_left", "canonical facing is screen-left")
	_check(
		contract.chain("near", "arm") == [
			"upper_arm_back", "lower_arm_back", "hand_back"
		],
		"near arm maps to source-art back chain"
	)
	_check(
		contract.chain("far", "arm") == [
			"upper_arm_front", "lower_arm_front", "hand_front"
		],
		"far arm maps to source-art front chain"
	)
	_check(
		contract.chain("near", "leg") == [
			"upper_leg_front", "lower_leg_front", "foot_front"
		],
		"near leg maps to source-art front chain"
	)
	var invalid: Dictionary = contract.data.duplicate(true)
	invalid.erase("bend_signs")
	_check(
		not RigContract.validate(invalid).is_empty(),
		"contract without bend signs is rejected"
	)
	if failures == 0:
		print("PASS rig contract")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
