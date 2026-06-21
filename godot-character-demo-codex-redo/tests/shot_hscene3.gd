extends SceneTree
## Verify v3: man insertion + thigh rotate + FACE MESH DEFORM (mouth/blink).
## Capture mouth-closed vs mouth-open (and a blink) within 2_thrust.

const ImporterScript = preload("res://scripts/spine_importer.gd")

func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := Node2D.new(); root.add_child(world)
	var imp := ImporterScript.new()
	imp.spine_json_path = "res://assets/spine/hmissionary3.spine.json"
	imp.draw_gizmos = false
	imp.autoplay = false
	# whole scene (v2 framing) so we can quantify the face region in captures
	var s := 0.7
	imp.scale = Vector2(s, s)
	imp.position = Vector2(640 - 576 * s, 360 + 384 * s)
	world.add_child(imp)
	await process_frame
	await process_frame
	var ap: AnimationPlayer = imp.animation_player
	if ap == null:
		print("NO AnimationPlayer"); quit(); return
	print("clips: ", ap.get_animation_list())

	# 2_thrust: mouth pulses with sin(2pi*4*ph). closed near ph where sin=-1
	# (t ~ 0.375 of one cycle=0.5s) ; open near sin=+1 (t ~ 0.125)
	var shots := [
		{"t": 0.0,   "n": "_f_closed"},   # mouth ~mid
		{"t": 0.125, "n": "_f_open"},     # mouth open peak
		{"t": 0.95,  "n": "_f_blink"},    # blink window (ph~0.475)
	]
	for sh in shots:
		ap.play("2_thrust"); ap.seek(sh.t, true); ap.advance(0.0)
		await process_frame
		await process_frame
		get_root().get_texture().get_image().save_png("res://captures/%s.png" % sh.n)
		print("saved ", sh.n)
	quit()
