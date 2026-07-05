extends SceneTree

const SHOTS := [
	{"name": "_pool_play_00_idle", "seconds": 0.25, "clicks_per_second": 0.0},
	{"name": "_pool_play_01_thrust", "seconds": 1.6, "clicks_per_second": 2.5},
	{"name": "_pool_play_02_speedup", "seconds": 2.0, "clicks_per_second": 6.0},
	{"name": "_pool_play_03_climax_gate", "seconds": 6.5, "clicks_per_second": 9.0},
	{"name": "_pool_play_04_after", "seconds": 1.0, "clicks_per_second": 0.0},
]


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://hscene_pool.tscn") as PackedScene
	if packed == null:
		push_error("Cannot load hscene_pool.tscn")
		quit(1)
		return

	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	await process_frame

	_save(scene, "_pool_play_00_start")
	for step in SHOTS:
		await _drive(scene, float(step["seconds"]), float(step["clicks_per_second"]))
		_save(scene, String(step["name"]))

	scene.queue_free()
	await process_frame
	quit(0)


func _drive(scene: Node, seconds: float, clicks_per_second: float) -> void:
	var elapsed := 0.0
	var click_acc := 0.0
	while elapsed < seconds:
		var delta := 1.0 / 60.0
		if clicks_per_second > 0.0 and scene.has_method("register_click"):
			click_acc += clicks_per_second * delta
			while click_acc >= 1.0:
				scene.register_click()
				click_acc -= 1.0
		await create_timer(delta).timeout
		elapsed += delta


func _save(scene: Node, name: String) -> void:
	var img := get_root().get_texture().get_image()
	img.save_png("res://captures/%s.png" % name)
	var phase := String(scene.phase) if "phase" in scene else ""
	var progress := float(scene.progress) if "progress" in scene else 0.0
	var click_rate := float(scene.click_rate) if "click_rate" in scene else 0.0
	var climaxing := bool(scene.climaxing) if "climaxing" in scene else false
	print("%s phase=%s progress=%.3f click_rate=%.3f climaxing=%s" % [
		name,
		phase,
		progress,
		click_rate,
		str(climaxing),
	])
