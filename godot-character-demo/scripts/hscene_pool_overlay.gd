extends CanvasLayer
## Runtime HUD and feedback for the poolside clicker scene.

@export var player_path: NodePath

const BAR_H := 392.0
const LINES := {
	"1_insert": ["Find the rhythm.", "Tap to begin."],
	"2_thrust": ["Hold the pace.", "Keep it steady."],
	"3_speedup": ["Faster now.", "Do not lose the beat."],
	"4_climax": ["Peak rhythm.", "Ride it out."],
}
const STATE_BANDS := [
	{"max": 0.33, "label": "calm", "color": Color(1.0, 1.0, 1.0, 0.0)},
	{"max": 0.66, "label": "warm", "color": Color(1.0, 0.35, 0.48, 0.10)},
	{"max": 0.9, "label": "hot", "color": Color(1.0, 0.24, 0.46, 0.18)},
	{"max": 2.0, "label": "peak", "color": Color(1.0, 0.18, 0.44, 0.26)},
]

var player: Node
var _t := 0.0
var _blink_phase := 0.0
var _prev_stroke_in := false
var _sfx_timer := 0.0
var _phase_flash := 0.0
var _pulse_serial := 0
var _pulses: Array = []

@onready var phase_flash: ColorRect = $PhaseFlash
@onready var bar_fill: ColorRect = $BarBg/Fill
@onready var heart: Label = $BarBg/Heart
@onready var dialogue: Label = $DialogueBox/Line
@onready var state_lbl: Label = $StateLabel
@onready var blush: ColorRect = $Blush
@onready var sfx: Label = $Sfx
@onready var pulse_layer: Node2D = $ClickPulseLayer


func _ready() -> void:
	if player_path:
		player = get_node(player_path)
	else:
		player = get_parent()


func pulse_click(strength := 1.0) -> void:
	var label := Label.new()
	label.text = "+"
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_font_size_override("font_size", 30)
	label.add_theme_color_override("font_color", Color(1.0, 0.72, 0.86, 1.0))
	var lane := _pulse_serial % 5
	_pulse_serial += 1
	var pos := Vector2(1168.0 + lane * 8.0, 548.0 - minf(strength, 1.0) * 230.0)
	label.position = pos
	label.scale = Vector2.ONE * (0.82 + minf(strength, 1.0) * 0.28)
	pulse_layer.add_child(label)
	_pulses.append({"node": label, "age": 0.0, "life": 0.46, "origin": pos})


func phase_changed(_phase: String) -> void:
	_phase_flash = 0.28


func _process(delta: float) -> void:
	if player == null:
		return
	_t += delta
	var progress: float = clampf(player.progress, 0.0, 1.0)
	var phase: String = player.phase
	var climaxing: bool = player.climaxing

	_update_bar(progress, climaxing, delta)
	_update_state(progress)
	_update_dialogue(phase)
	_update_gspot(delta)
	_update_phase_flash(delta)
	_update_pulses(delta)


func _update_bar(progress: float, climaxing: bool, delta: float) -> void:
	bar_fill.size.y = BAR_H * progress
	bar_fill.position.y = BAR_H - bar_fill.size.y
	var near := progress >= 0.72
	if near or climaxing:
		var hz := 3.0 + 10.0 * clampf((progress - 0.72) / 0.28, 0.0, 1.0)
		if climaxing:
			hz = 15.0
		_blink_phase += delta * hz * TAU
		var on := sin(_blink_phase) > 0.0
		heart.visible = on
		bar_fill.color = Color(1.0, 0.28, 0.55) if on else Color(1.0, 0.68, 0.78)
	else:
		heart.visible = true
		bar_fill.color = Color(1.0, 0.34, 0.58)


func _update_state(progress: float) -> void:
	var band: Dictionary = STATE_BANDS[STATE_BANDS.size() - 1]
	for b in STATE_BANDS:
		if progress <= float(b["max"]):
			band = b
			break
	blush.color = band["color"]
	state_lbl.text = String(band["label"])


func _update_dialogue(phase: String) -> void:
	var lines: Array = LINES.get(phase, LINES["2_thrust"])
	dialogue.text = String(lines[int(_t / 2.2) % lines.size()])


func _update_gspot(delta: float) -> void:
	_sfx_timer = maxf(0.0, _sfx_timer - delta)
	var depth := 0.0
	if player.has_method("get_stroke_depth"):
		depth = player.get_stroke_depth()
	var fast: bool = player.click_rate >= 4.0 or player.climaxing
	var stroke_in := depth > 0.8 and fast
	if stroke_in and not _prev_stroke_in and _sfx_timer <= 0.0:
		_fire_hit()
		_sfx_timer = 0.12
	_prev_stroke_in = stroke_in
	if sfx.modulate.a > 0.0:
		sfx.modulate.a = maxf(0.0, sfx.modulate.a - delta * 3.6)
		sfx.scale += Vector2.ONE * delta * 1.8


func _update_phase_flash(delta: float) -> void:
	_phase_flash = maxf(0.0, _phase_flash - delta)
	var a := 0.22 * clampf(_phase_flash / 0.28, 0.0, 1.0)
	phase_flash.color = Color(1.0, 0.28, 0.54, a)


func _update_pulses(delta: float) -> void:
	for i in range(_pulses.size() - 1, -1, -1):
		var pulse: Dictionary = _pulses[i]
		pulse.age = float(pulse.age) + delta
		var f := clampf(float(pulse.age) / float(pulse.life), 0.0, 1.0)
		var node := pulse.node as Label
		if node == null or f >= 1.0:
			if node != null:
				node.queue_free()
			_pulses.remove_at(i)
			continue
		node.position = Vector2(pulse.origin) + Vector2(0.0, -42.0 * f)
		node.modulate.a = 1.0 - f
		node.scale = Vector2.ONE * (0.9 + 0.55 * f)


func _fire_hit() -> void:
	sfx.text = "HIT"
	sfx.modulate.a = 1.0
	sfx.scale = Vector2.ONE
