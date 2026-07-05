extends Node2D
## Interactive CLICKER H-scene (poolside, weighted-mesh girl + piston male).
##
## Player clicks rapidly → click_rate (smoothed, decaying) drives:
##   - which phase animation plays (emergent, not key-jumped)
##   - the AnimationPlayer speed_scale (faster clicks = faster thrust)
##   - a progress value (rises while clicking fast, decays when idle)
## Climax gate: progress full AND click_rate held high for HOLD seconds → 4_climax.
##
## Rhythm/phase params from docs/rhythm/rhythm_evs0032.json.
## Overlays (heart bar, SFX, dialogue) are added in Stage 5 as child layers; this
## script exposes `progress`, `click_rate`, `phase`, and `climaxing` for them.

const ImporterScript = preload("res://scripts/spine_importer.gd")

# phase → the click_rate (clicks/sec) at/above which we enter it
const PHASE_ENTER := [
	{"name": "1_insert",  "rate": 0.0},
	{"name": "2_thrust",  "rate": 1.0},
	{"name": "3_speedup", "rate": 4.0},
	{"name": "4_climax",  "rate": 7.0},
]

const PROGRESS_RISE := 0.42      # per sec at max sustained rate (from rhythm json)
const PROGRESS_DECAY := 0.08     # per sec when not clicking
const CLIMAX_RATE := 7.0         # rate that counts as "high" for the climax gate
const CLIMAX_HOLD := 0.25        # secs of (full progress + high rate) to trigger
const RATE_DECAY := 2.8          # how fast click_rate falls toward 0 when idle
const RATE_PER_CLICK := 1.35     # how much one click adds to click_rate
const RATE_MAX := 9.0

var importer: Node2D
var ap: AnimationPlayer

var click_rate := 0.0
var progress := 0.0
var phase := "1_insert"
var climaxing := false
var _climax_timer := 0.0
var _cur_anim := ""


func _ready() -> void:
	importer = ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside/spine/poolside.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	var s := 0.45
	importer.scale = Vector2(s, s)
	importer.position = Vector2(410, 705)
	add_child(importer)
	await get_tree().process_frame
	ap = importer.animation_player
	if ap:
		for ph in PHASE_ENTER:
			var n: String = ph["name"]
			if ap.has_animation(n):
				ap.get_animation(n).loop_mode = Animation.LOOP_LINEAR
		_set_phase("1_insert")


func register_click() -> void:
	click_rate = minf(click_rate + RATE_PER_CLICK, RATE_MAX)
	var overlay := get_node_or_null("Overlay")
	if overlay != null and overlay.has_method("pulse_click"):
		overlay.pulse_click(click_rate / RATE_MAX)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		register_click()
	elif event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_SPACE:
		register_click()


func _process(delta: float) -> void:
	if ap == null:
		return

	# decay click_rate toward 0
	click_rate = maxf(0.0, click_rate - RATE_DECAY * delta)

	if climaxing:
		_drive_climax(delta)
		return

	# progress rises with sustained rate, decays when slow
	var rate_frac := clampf(click_rate / RATE_MAX, 0.0, 1.0)
	if click_rate > 1.0:
		progress = minf(1.0, progress + PROGRESS_RISE * rate_frac * delta)
	else:
		progress = maxf(0.0, progress - PROGRESS_DECAY * delta)

	# phase emerges from click_rate
	var target := "1_insert"
	for ph in PHASE_ENTER:
		if ph["name"] == "4_climax":
			continue   # climax only via the gate, not raw rate
		if click_rate >= float(ph["rate"]):
			target = ph["name"]
	_set_phase(target)

	# thrust speed scales with rate within the active phase
	ap.speed_scale = 0.6 + 1.4 * rate_frac

	# climax gate: full progress + sustained high rate
	if progress >= 1.0 and click_rate >= CLIMAX_RATE:
		_climax_timer += delta
		if _climax_timer >= CLIMAX_HOLD:
			_enter_climax()
	else:
		_climax_timer = maxf(0.0, _climax_timer - delta)


func _enter_climax() -> void:
	climaxing = true
	_climax_timer = 0.0
	_set_phase("4_climax")
	ap.speed_scale = 1.0


func _drive_climax(delta: float) -> void:
	# during climax: hold full, ride it out, then afterglow back to thrust
	_climax_timer += delta
	if _climax_timer > 3.0:
		climaxing = false
		progress = 0.55
		_climax_timer = 0.0


func _set_phase(name: String) -> void:
	if name == phase and _cur_anim == name:
		return
	var changed := name != phase
	phase = name
	if ap and ap.has_animation(name) and _cur_anim != name:
		_cur_anim = name
		ap.play(name)
	if changed:
		var overlay := get_node_or_null("Overlay")
		if overlay != null and overlay.has_method("phase_changed"):
			overlay.phase_changed(name)


# Stroke depth 0..1 = how far the male_piston is into its thrust right now.
# Used by the overlay's G-spot SFX. Derived from the piston bone's offset from
# its rest position, normalized by the phase's max amplitude.
func get_stroke_depth() -> float:
	if importer == null:
		return 0.0
	var bone = importer.bones.get("male_piston") if importer.bones else null
	if bone == null:
		return 0.0
	var rest: Vector2 = importer.rest_position.get("male_piston", bone.position)
	var off: float = (bone.position - rest).length()
	return clampf(off / 160.0, 0.0, 1.0)
