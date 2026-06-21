extends Node2D

const ImporterScript = preload("res://scripts/spine_importer.gd")

const CLIP_IDLE := "phase_1_idle"
const CLIP_BEAT := "phase_2_beat"
const CLIP_FAST := "phase_3_fast"
const CLIP_PEAK := "phase_4_finale"

var importer: Node2D
var ap: AnimationPlayer
var tap_times: Array[float] = []
var demo_rate := -1.0
var click_rate := 0.0
var focus := 0.0
var finished := false

var focus_bar: ProgressBar
var rate_label: Label
var state_label: Label
var cue_label: Label


func _ready() -> void:
	_build_stage()
	_build_ui()
	set_process(true)


func _build_stage() -> void:
	var world := Node2D.new()
	world.name = "World"
	add_child(world)

	var bg := Sprite2D.new()
	bg.name = "CleanBackground"
	bg.texture = load("res://assets/poolside_redo/clean_background.png")
	bg.centered = true
	bg.position = Vector2(1024 * 0.5, 1536 * 0.5)
	world.add_child(bg)

	importer = ImporterScript.new()
	importer.name = "PoolsideRedoImporter"
	importer.spine_json_path = "res://assets/poolside_redo/spine/poolside_redo.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	importer.facing = 0
	world.add_child(importer)

	world.scale = Vector2(0.45, 0.45)
	world.position = Vector2(640 - 1024 * 0.45 * 0.5, 12)


func _build_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "HUD"
	add_child(layer)

	var panel := PanelContainer.new()
	panel.position = Vector2(24, 24)
	panel.custom_minimum_size = Vector2(330, 118)
	layer.add_child(panel)

	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	panel.add_child(box)

	state_label = Label.new()
	state_label.text = "Ready"
	box.add_child(state_label)

	rate_label = Label.new()
	rate_label.text = "Rhythm 0.00 Hz"
	box.add_child(rate_label)

	focus_bar = ProgressBar.new()
	focus_bar.min_value = 0.0
	focus_bar.max_value = 100.0
	focus_bar.value = 0.0
	focus_bar.custom_minimum_size = Vector2(300, 22)
	box.add_child(focus_bar)

	cue_label = Label.new()
	cue_label.position = Vector2(24, 662)
	cue_label.text = "Tap or click to build rhythm"
	layer.add_child(cue_label)


func _process(delta: float) -> void:
	_bind_animation_player()
	_update_rate()
	_update_focus(delta)
	_update_animation()
	_update_ui()


func _bind_animation_player() -> void:
	if ap == null and importer != null:
		ap = importer.get("animation_player") as AnimationPlayer


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed:
		register_tap()
	if event is InputEventKey and event.pressed and event.keycode == KEY_SPACE:
		register_tap()


func register_tap() -> void:
	var now := Time.get_ticks_msec() / 1000.0
	tap_times.append(now)
	focus = minf(100.0, focus + 7.5)
	demo_rate = -1.0


func set_demo_rate(rate_hz: float) -> void:
	demo_rate = maxf(rate_hz, 0.0)
	click_rate = demo_rate
	focus = clampf(rate_hz * 34.0, 0.0, 92.0)
	finished = false


func force_finish() -> void:
	demo_rate = 2.6
	click_rate = demo_rate
	focus = 100.0
	finished = true


func _update_rate() -> void:
	if demo_rate >= 0.0:
		click_rate = demo_rate
		return
	var now := Time.get_ticks_msec() / 1000.0
	while not tap_times.is_empty() and now - tap_times[0] > 2.0:
		tap_times.pop_front()
	if tap_times.size() < 2:
		click_rate = 0.0
	else:
		var span: float = maxf(tap_times[-1] - tap_times[0], 0.001)
		click_rate = float(tap_times.size() - 1) / span


func _update_focus(delta: float) -> void:
	if finished:
		return
	if demo_rate < 0.0:
		focus = maxf(0.0, focus - delta * 8.0)
	if click_rate >= 1.1:
		focus = minf(100.0, focus + delta * click_rate * 7.0)
	if focus >= 100.0:
		finished = true


func _clip_for_rate() -> String:
	if finished:
		return CLIP_PEAK
	if click_rate < 0.8:
		return CLIP_IDLE
	if click_rate < 1.7:
		return CLIP_BEAT
	if click_rate < 2.35:
		return CLIP_FAST
	return CLIP_PEAK


func _update_animation() -> void:
	if ap == null:
		return
	var clip := _clip_for_rate()
	if not ap.has_animation(clip):
		return
	if ap.current_animation != clip:
		ap.play(clip, 0.12)
	var base_hz := 1.0
	match clip:
		CLIP_BEAT:
			base_hz = 1.35
		CLIP_FAST:
			base_hz = 1.958
		CLIP_PEAK:
			base_hz = 2.498
		_:
			base_hz = 1.0
	ap.speed_scale = clampf(maxf(click_rate, 0.6) / base_hz, 0.55, 1.35)


func _update_ui() -> void:
	if focus_bar != null:
		focus_bar.value = focus
	if rate_label != null:
		rate_label.text = "Rhythm %.2f Hz" % click_rate
	if state_label != null:
		if finished:
			state_label.text = "Complete"
		elif click_rate < 0.8:
			state_label.text = "Ready"
		elif click_rate < 1.7:
			state_label.text = "Steady"
		elif click_rate < 2.35:
			state_label.text = "Fast"
		else:
			state_label.text = "Peak"
	if cue_label != null:
		cue_label.text = "Focus %.0f%%  |  Space / click taps" % focus
