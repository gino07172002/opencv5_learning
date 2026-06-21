extends Node2D
## Button-driven player for the missionary h-scene (v2: insertion + limb motion).
## On-screen buttons switch the 4 phases; you can also press 1-4 / Space.

const ImporterScript = preload("res://scripts/spine_importer.gd")
const PHASES := ["1_insert", "2_thrust", "3_speedup", "4_climax"]
const LABELS := ["1 插入", "2 抽動", "3 加速", "4 高潮"]

var importer: Node2D
var ap: AnimationPlayer
var _buttons: Array[Button] = []
var _cur := 0


func _ready() -> void:
	importer = ImporterScript.new()
	importer.spine_json_path = "res://assets/spine/hmissionary2.spine.json"
	importer.draw_gizmos = false
	importer.autoplay = false
	var s := 0.7
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640 - 576 * s, 360 + 384 * s)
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
	hint.text = "點按鈕或按 1-4 切換 · Space 暫停"
	hint.position = Vector2(24, 84)
	hint.add_theme_color_override("font_color", Color(0.9, 0.9, 0.9))
	layer.add_child(hint)


func _play(i: int) -> void:
	_cur = clampi(i, 0, PHASES.size() - 1)
	if ap and ap.has_animation(PHASES[_cur]):
		ap.play(PHASES[_cur])
	for j in _buttons.size():
		_buttons[j].modulate = Color(1, 0.85, 0.3) if j == _cur else Color.WHITE


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		match e.keycode:
			KEY_1: _play(0)
			KEY_2: _play(1)
			KEY_3: _play(2)
			KEY_4: _play(3)
			KEY_SPACE:
				if ap: ap.speed_scale = 0.0 if ap.speed_scale > 0 else 1.0
