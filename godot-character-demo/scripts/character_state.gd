class_name CharacterState
extends RefCounted

const AnimationCatalog = preload("res://scripts/animation_catalog.gd")


static func locomotion_clip(axis: float, running: bool) -> String:
	if absf(axis) < 0.01:
		return "idle"
	return "run" if running else "walk"


static func can_start_action(current_clip: String, requested_clip: String) -> bool:
	if not AnimationCatalog.has_clip(requested_clip):
		return false
	if not AnimationCatalog.blocks_movement(requested_clip):
		return true
	return AnimationCatalog.action_priority(requested_clip) >= AnimationCatalog.action_priority(current_clip)


static func recovery_clip(action_clip: String, axis: float, running: bool) -> String:
	if holds_final_pose(action_clip):
		return action_clip
	return locomotion_clip(axis, running)


static func holds_final_pose(clip_name: String) -> bool:
	return clip_name == "kneeling" or clip_name == "defeat"


static func reset_clip() -> String:
	return "idle"
