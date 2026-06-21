extends Node2D

const AnimationCatalog = preload("res://scripts/animation_catalog.gd")
const CharacterState = preload("res://scripts/character_state.gd")

@onready var character: CharacterRig = $Character
@onready var imported_character = $ImportedCharacter

const AUTHORED_HOME := Vector2(601, 554)
const IMPORTED_HOME := Vector2(1045, 554)

var control_mode := true
var special_action := ""
var paused := false
var mode_toggle: Button
var pause_button: Button
var speed_slider: HSlider
var skeleton_toggle: CheckButton
var mode_label: Label
var animation_label: Label


func _ready() -> void:
	_build_ui()
	character.animation_player.animation_finished.connect(_on_animation_finished)
	imported_character.animation_player.animation_finished.connect(_on_imported_animation_finished)
	queue_redraw()


func _physics_process(_delta: float) -> void:
	if not control_mode:
		character.velocity = Vector2.ZERO
		return
	if not special_action.is_empty():
		character.velocity = Vector2.ZERO
		character.move_and_slide()
		_update_status()
		return

	var axis := 0.0
	if Input.is_key_pressed(KEY_LEFT) or Input.is_key_pressed(KEY_A):
		axis -= 1.0
	if Input.is_key_pressed(KEY_RIGHT) or Input.is_key_pressed(KEY_D):
		axis += 1.0
	var running := Input.is_key_pressed(KEY_SHIFT)
	var clip_name := CharacterState.locomotion_clip(axis, running)
	character.velocity = Vector2.ZERO
	if axis != 0.0:
		_set_facing(int(signf(axis)))
	if character.current_clip() != clip_name:
		_play_clip(clip_name)
	_update_status()


func _unhandled_key_input(event: InputEvent) -> void:
	if not event is InputEventKey or not event.pressed or event.echo:
		return
	match event.keycode:
		KEY_SPACE:
			_start_special_action("attack")
		KEY_K:
			_start_special_action("kneeling")
		KEY_F:
			_start_special_action("defeat")
		KEY_R:
			reset_character()
		KEY_TAB:
			mode_toggle.button_pressed = not mode_toggle.button_pressed
			_set_control_mode(mode_toggle.button_pressed)


func _draw() -> void:
	draw_rect(Rect2(0, 0, 1280, 720), Color("#101827"))
	for x in range(0, 1281, 64):
		draw_line(Vector2(x, 0), Vector2(x, 720), Color(0.15, 0.22, 0.34, 0.35), 1.0)
	for y in range(0, 721, 64):
		draw_line(Vector2(0, y), Vector2(1280, y), Color(0.15, 0.22, 0.34, 0.35), 1.0)
	draw_line(Vector2(80, 680), Vector2(1200, 680), Color("#4b6584"), 3.0)
	draw_line(Vector2(820, 92), Vector2(820, 660), Color(0.30, 0.45, 0.65, 0.45), 2.0)


func set_preview_clip(clip_name: String, sample_time := -1.0) -> void:
	if not AnimationCatalog.has_clip(clip_name):
		push_error("Unknown preview clip: " + clip_name)
		return
	mode_toggle.button_pressed = false
	_set_control_mode(false)
	special_action = clip_name if AnimationCatalog.blocks_movement(clip_name) else ""
	if sample_time >= 0.0:
		_play_clip(clip_name, 0.0)
		character.animation_player.seek(sample_time, true)
		imported_character.animation_player.seek(sample_time, true)
		character.animation_player.advance(0.0)
		imported_character.animation_player.advance(0.0)
	else:
		_play_clip(clip_name)
	_update_status()


func reset_character() -> void:
	special_action = ""
	character.global_position = AUTHORED_HOME
	imported_character.position = IMPORTED_HOME
	_set_facing(-1)
	_play_clip(CharacterState.reset_clip())
	_update_status()


func _start_special_action(clip_name: String) -> void:
	if not control_mode:
		set_preview_clip(clip_name)
		return
	var current := special_action if not special_action.is_empty() else character.current_clip()
	if not CharacterState.can_start_action(current, clip_name):
		return
	special_action = clip_name
	_play_clip(clip_name, 0.08)
	_update_status()


func _on_animation_finished(clip_name: StringName) -> void:
	var finished := String(clip_name)
	if finished != special_action:
		return
	if CharacterState.holds_final_pose(finished):
		_update_status()
		return
	special_action = ""
	if control_mode:
		var axis := float(
			int(Input.is_key_pressed(KEY_RIGHT) or Input.is_key_pressed(KEY_D))
			- int(Input.is_key_pressed(KEY_LEFT) or Input.is_key_pressed(KEY_A))
		)
		_play_clip(CharacterState.recovery_clip(finished, axis, Input.is_key_pressed(KEY_SHIFT)))
	_update_status()


func _on_imported_animation_finished(_clip_name: StringName) -> void:
	pass


func _set_control_mode(enabled: bool) -> void:
	control_mode = enabled
	special_action = ""
	mode_toggle.text = "Control Mode: ON" if enabled else "Preview Mode"
	if enabled:
		_play_clip("idle")
	_update_status()


func _toggle_pause() -> void:
	paused = not paused
	if paused:
		character.animation_player.pause()
		imported_character.animation_player.pause()
		pause_button.text = "Resume"
	else:
		character.animation_player.play()
		imported_character.animation_player.play()
		pause_button.text = "Pause"
	_update_status()


func _play_clip(clip_name: String, custom_blend := 0.12) -> void:
	character.play_clip(clip_name, custom_blend)
	imported_character.play_clip(clip_name, custom_blend)


func _set_facing(direction: int) -> void:
	character.set_facing(direction)
	imported_character.set_facing(direction)


func _set_speed(value: float) -> void:
	character.animation_player.speed_scale = value
	imported_character.set_speed_scale(value)


func _set_skeletons_visible(enabled: bool) -> void:
	character.set_skeleton_visible(enabled)
	imported_character.set_skeleton_visible(enabled)


func _build_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "UI"
	add_child(layer)
	var panel := PanelContainer.new()
	panel.name = "Panel"
	panel.position = Vector2(22, 22)
	panel.size = Vector2(350, 676)
	var panel_style := StyleBoxFlat.new()
	panel_style.bg_color = Color(0.035, 0.06, 0.11, 0.94)
	panel_style.border_color = Color("#365375")
	panel_style.set_border_width_all(2)
	panel_style.corner_radius_top_left = 14
	panel_style.corner_radius_top_right = 14
	panel_style.corner_radius_bottom_left = 14
	panel_style.corner_radius_bottom_right = 14
	panel_style.shadow_color = Color(0, 0, 0, 0.45)
	panel_style.shadow_size = 10
	panel.add_theme_stylebox_override("panel", panel_style)
	layer.add_child(panel)

	var margin := MarginContainer.new()
	margin.add_theme_constant_override("margin_left", 20)
	margin.add_theme_constant_override("margin_right", 20)
	margin.add_theme_constant_override("margin_top", 18)
	margin.add_theme_constant_override("margin_bottom", 18)
	panel.add_child(margin)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 12)
	margin.add_child(column)

	var title := Label.new()
	title.text = "SKELETAL MOTION LAB"
	title.add_theme_font_size_override("font_size", 22)
	title.add_theme_color_override("font_color", Color("#7dd3fc"))
	column.add_child(title)
	var subtitle := Label.new()
	subtitle.text = "Godot 4 segmented cutout rig"
	subtitle.add_theme_font_size_override("font_size", 13)
	subtitle.add_theme_color_override("font_color", Color("#94a3b8"))
	column.add_child(subtitle)
	column.add_child(_separator())

	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override("h_separation", 8)
	grid.add_theme_constant_override("v_separation", 8)
	column.add_child(grid)
	for clip_name in AnimationCatalog.clip_names():
		var button := Button.new()
		button.name = clip_name.capitalize() + "Button"
		button.text = clip_name.capitalize()
		button.custom_minimum_size = Vector2(145, 42)
		button.add_to_group("animation_button")
		button.pressed.connect(set_preview_clip.bind(clip_name, -1.0))
		grid.add_child(button)

	column.add_child(_separator())
	mode_toggle = Button.new()
	mode_toggle.name = "ModeToggle"
	mode_toggle.toggle_mode = true
	mode_toggle.button_pressed = true
	mode_toggle.text = "Control Mode: ON"
	mode_toggle.toggled.connect(_set_control_mode)
	column.add_child(mode_toggle)

	var transport := HBoxContainer.new()
	transport.add_theme_constant_override("separation", 8)
	column.add_child(transport)
	pause_button = Button.new()
	pause_button.name = "PauseButton"
	pause_button.text = "Pause"
	pause_button.custom_minimum_size = Vector2(145, 38)
	pause_button.pressed.connect(_toggle_pause)
	transport.add_child(pause_button)
	var reset_button := Button.new()
	reset_button.name = "ResetButton"
	reset_button.text = "Reset"
	reset_button.custom_minimum_size = Vector2(145, 38)
	reset_button.pressed.connect(reset_character)
	transport.add_child(reset_button)

	var speed_row := HBoxContainer.new()
	column.add_child(speed_row)
	var speed_label := Label.new()
	speed_label.text = "Speed"
	speed_label.custom_minimum_size = Vector2(68, 0)
	speed_row.add_child(speed_label)
	speed_slider = HSlider.new()
	speed_slider.name = "SpeedSlider"
	speed_slider.min_value = 0.25
	speed_slider.max_value = 2.0
	speed_slider.step = 0.05
	speed_slider.value = 1.0
	speed_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	speed_slider.value_changed.connect(_set_speed)
	speed_row.add_child(speed_slider)

	skeleton_toggle = CheckButton.new()
	skeleton_toggle.name = "SkeletonToggle"
	skeleton_toggle.text = "Show Skeleton"
	skeleton_toggle.toggled.connect(_set_skeletons_visible)
	column.add_child(skeleton_toggle)
	column.add_child(_separator())

	mode_label = Label.new()
	mode_label.name = "ModeLabel"
	mode_label.add_theme_color_override("font_color", Color("#fbbf24"))
	column.add_child(mode_label)
	animation_label = Label.new()
	animation_label.name = "CurrentAnimationLabel"
	animation_label.add_theme_font_size_override("font_size", 18)
	animation_label.add_theme_color_override("font_color", Color("#f8fafc"))
	column.add_child(animation_label)

	var help := Label.new()
	help.text = "A/D or arrows  Move\nShift  Run     Space  Attack\nK  Kneel      F  Defeat\nR  Reset      Tab  Toggle mode"
	help.add_theme_font_size_override("font_size", 14)
	help.add_theme_color_override("font_color", Color("#cbd5e1"))
	help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(help)

	var authored_label := Label.new()
	authored_label.position = Vector2(475, 26)
	authored_label.text = "HAND AUTHORED"
	authored_label.add_theme_font_size_override("font_size", 18)
	authored_label.add_theme_color_override("font_color", Color("#fbbf24"))
	layer.add_child(authored_label)
	var imported_label := Label.new()
	imported_label.position = Vector2(888, 26)
	imported_label.text = "SPINE JSON IMPORT"
	imported_label.add_theme_font_size_override("font_size", 18)
	imported_label.add_theme_color_override("font_color", Color("#7dd3fc"))
	layer.add_child(imported_label)
	_update_status()


func _separator() -> HSeparator:
	var separator := HSeparator.new()
	separator.modulate = Color("#365375")
	return separator


func _update_status() -> void:
	if mode_label == null or animation_label == null:
		return
	mode_label.text = "MODE  " + ("CONTROL" if control_mode else "PREVIEW")
	var suffix := "  [PAUSED]" if paused else ""
	var displayed_clip := special_action if not special_action.is_empty() else character.current_clip()
	animation_label.text = "ANIMATION  " + displayed_clip.to_upper() + suffix
