extends Node2D
## Interactive player for the generated missionary h-scene.
## Plays the 4 phases (insert → thrust → speedup → climax). Auto-advances
## through them as a sequence, or press 1-4 to jump, Space to pause.

const ImporterScript = preload("res://scripts/spine_importer.gd")

const PHASES := ["1_insert", "2_thrust", "3_speedup", "4_climax"]
# how long to stay in each phase before auto-advancing (climax loops)
const PHASE_HOLD := {"1_insert": 1.4, "2_thrust": 4.0, "3_speedup": 4.0,
					 "4_climax": 999.0}

var importer: Node2D
var ap: AnimationPlayer
var _phase := 0
var _t := 0.0


func _ready() -> void:
	importer = ImporterScript.new()
	importer.spine_json_path = "res://assets/spine/hmissionary.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	var s := 0.62
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640 - 576 * s, 360 + 384 * s)
	add_child(importer)
	await get_tree().process_frame
	ap = importer.animation_player
	if ap:
		for p in PHASES:
			if ap.has_animation(p):
				ap.get_animation(p).loop_mode = Animation.LOOP_LINEAR
		_play(0)


func _play(i: int) -> void:
	_phase = clampi(i, 0, PHASES.size() - 1)
	_t = 0.0
	if ap and ap.has_animation(PHASES[_phase]):
		ap.play(PHASES[_phase])


func _process(delta: float) -> void:
	if ap == null:
		return
	_t += delta
	var phase_name: String = PHASES[_phase]
	if _t >= float(PHASE_HOLD.get(phase_name, 4.0)) and _phase < PHASES.size() - 1:
		_play(_phase + 1)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_1: _play(0)
			KEY_2: _play(1)
			KEY_3: _play(2)
			KEY_4: _play(3)
			KEY_SPACE:
				if ap: ap.speed_scale = 0.0 if ap.speed_scale > 0 else 1.0
