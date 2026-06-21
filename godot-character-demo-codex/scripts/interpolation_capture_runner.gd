extends SceneTree

const CLIPS := {
	"walk": 1.0,
	"run": 0.7,
}
const SAMPLE_COUNT := 16


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	for clip_name in CLIPS:
		for index in range(SAMPLE_COUNT):
			var sample_time: float = float(CLIPS[clip_name]) * float(index) / float(SAMPLE_COUNT)
			scene.set_preview_clip(clip_name, sample_time)
			scene.character.animation_player.pause()
			await process_frame
			await RenderingServer.frame_post_draw
			var image := root.get_texture().get_image()
			var path := "res://captures/qa_%s_%02d.png" % [clip_name, index]
			var error := image.save_png(path)
			if error != OK:
				push_error("Failed to save " + path)
				quit(1)
				return
	scene.queue_free()
	await process_frame
	quit()
