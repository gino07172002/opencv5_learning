extends Node2D
## Button-driven player for the missionary h-scene (v2: insertion + limb motion).
## On-screen buttons switch the 4 phases; you can also press 1-4 / Space.

const ImporterScript = preload("res://scripts/spine_importer.gd")
const PHASES := ["1_insert", "2_thrust", "3_speedup", "4_climax"]
const LABELS := ["1 插入", "2 抽動", "3 加速", "4 高潮"]

var importer: Node2D
var ap: AnimationPlayer
var _buttons: Array[Button] = []
var _dbg_buttons: Array[Button] = []
var _cur := 0


func _ready() -> void:
	importer = ImporterScript.new()
	importer.spine_json_path = "res://assets/spine/hskeleton.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	# center the content: skeleton origin = canvas center (576,384); the importer
	# draws image-space Y-down, so map content center to the screen center.
	var s := 0.8
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640, 360)
	add_child(importer)

	_build_ui()
	await get_tree().process_frame
	ap = importer.animation_player
	if ap:
		for p in PHASES:
			if ap.has_animation(p):
				ap.get_animation(p).loop_mode = Animation.LOOP_LINEAR
		_play(0)


func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.position = Vector2(24, 24)
	layer.add_child(row)
	for i in PHASES.size():
		var b := Button.new()
		b.text = LABELS[i]
		b.custom_minimum_size = Vector2(120, 48)
		b.add_theme_font_size_override("font_size", 22)
		b.pressed.connect(_play.bind(i))
		row.add_child(b)
		_buttons.append(b)
	var hint := Label.new()
	hint.text = "點按鈕或按 1-4 切換 · Space 暫停 · B 骨架 · M 網格 · V 頂點"
	hint.position = Vector2(24, 84)
	hint.add_theme_color_override("font_color", Color(0.9, 0.9, 0.9))
	layer.add_child(hint)

	# debug-view toggle row
	var drow := HBoxContainer.new()
	drow.add_theme_constant_override("separation", 10)
	drow.position = Vector2(24, 112)
	layer.add_child(drow)
	_dbg_buttons = []
	var defs := [["Bone 骨架", "bone"], ["Mesh 網格", "mesh"], ["Vertex 頂點", "vert"]]
	for d in defs:
		var b := Button.new()
		b.text = d[0]
		b.toggle_mode = true
		b.custom_minimum_size = Vector2(110, 36)
		b.toggled.connect(_on_debug_toggled)
		drow.add_child(b)
		_dbg_buttons.append(b)


func _play(i: int) -> void:
	_cur = clampi(i, 0, PHASES.size() - 1)
	if ap and ap.has_animation(PHASES[_cur]):
		ap.play(PHASES[_cur])
	for j in _buttons.size():
		_buttons[j].modulate = Color(1, 0.85, 0.3) if j == _cur else Color.WHITE


func _on_debug_toggled(_pressed: bool) -> void:
	_apply_debug()


func _apply_debug() -> void:
	if importer == null or _dbg_buttons.size() < 3:
		return
	importer.set_debug(_dbg_buttons[0].button_pressed,
					   _dbg_buttons[1].button_pressed,
					   _dbg_buttons[2].button_pressed)


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		match e.keycode:
			KEY_1: _play(0)
			KEY_2: _play(1)
			KEY_3: _play(2)
			KEY_4: _play(3)
			KEY_SPACE:
				if ap: ap.speed_scale = 0.0 if ap.speed_scale > 0 else 1.0
			KEY_B:
				_dbg_buttons[0].button_pressed = not _dbg_buttons[0].button_pressed
				_apply_debug()
			KEY_M:
				_dbg_buttons[1].button_pressed = not _dbg_buttons[1].button_pressed
				_apply_debug()
			KEY_V:
				_dbg_buttons[2].button_pressed = not _dbg_buttons[2].button_pressed
				_apply_debug()
