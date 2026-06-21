class_name AnimationCatalog
extends RefCounted

const CLIPS := {
	"idle": {"loop": true, "blocks_movement": false, "priority": 0, "duration": 2.0},
	"walk": {"loop": true, "blocks_movement": false, "priority": 0, "duration": 1.0},
	"run": {"loop": true, "blocks_movement": false, "priority": 0, "duration": 0.7},
	"attack": {"loop": false, "blocks_movement": true, "priority": 10, "duration": 0.75},
	"kneeling": {"loop": false, "blocks_movement": true, "priority": 20, "duration": 0.8},
	"defeat": {"loop": false, "blocks_movement": true, "priority": 30, "duration": 1.15},
}


static func clip_names() -> Array[String]:
	return ["idle", "walk", "run", "attack", "kneeling", "defeat"]


static func has_clip(clip_name: String) -> bool:
	return CLIPS.has(clip_name)


static func is_looping(clip_name: String) -> bool:
	return bool(CLIPS.get(clip_name, {}).get("loop", false))


static func blocks_movement(clip_name: String) -> bool:
	return bool(CLIPS.get(clip_name, {}).get("blocks_movement", false))


static func action_priority(clip_name: String) -> int:
	return int(CLIPS.get(clip_name, {}).get("priority", -1))


static func duration(clip_name: String) -> float:
	return float(CLIPS.get(clip_name, {}).get("duration", 1.0))
