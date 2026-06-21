class_name QaSampleCatalog
extends RefCounted

const SAMPLE_COUNT := 16
const DURATIONS := {"walk": 1.0, "run": 0.7}
const WALK_PHASES := [
	"contact", "down", "passing", "up",
	"contact", "down", "passing", "up",
]
const RUN_PHASES := [
	"contact", "compression", "passing", "push", "flight", "flight",
	"contact", "compression", "passing", "push", "flight", "flight",
]


static func samples(clip_name: String) -> Array[Dictionary]:
	if not DURATIONS.has(clip_name):
		return []
	var result: Array[Dictionary] = []
	var duration := float(DURATIONS[clip_name])
	for index in range(SAMPLE_COUNT):
		var normalized_time := float(index) / float(SAMPLE_COUNT)
		var phase := _phase_at(clip_name, normalized_time)
		result.append({
			"id": "%s_%02d_%s" % [clip_name, index, phase],
			"clip": clip_name,
			"index": index,
			"time": duration * normalized_time,
			"phase": phase,
		})
	return result


static func allowed_phases(clip_name: String) -> Array:
	return (
		["contact", "down", "passing", "up"]
		if clip_name == "walk"
		else ["contact", "compression", "passing", "push", "flight"]
	)


static func _phase_at(clip_name: String, normalized_time: float) -> String:
	if clip_name == "walk":
		var index := mini(int(floor(normalized_time * 8.0)), WALK_PHASES.size() - 1)
		return WALK_PHASES[index]
	var run_index := mini(int(floor(normalized_time * 12.0)), RUN_PHASES.size() - 1)
	return RUN_PHASES[run_index]
