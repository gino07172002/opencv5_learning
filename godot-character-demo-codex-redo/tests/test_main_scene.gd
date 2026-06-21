extends SceneTree

const REQUIRED_BONES := 18

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://main.tscn") as PackedScene
	_check(packed != null, "main scene loads")
	if packed == null:
		quit(failures)
		return
	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame

	var skeleton := scene.get_node_or_null("Character/VisualRoot/Skeleton2D") as Skeleton2D
	var imported := scene.get_node_or_null("ImportedCharacter")
	var parts_root := scene.get_node_or_null("Character/VisualRoot/PartsRoot") as Node2D
	var sword := scene.get_node_or_null("Character/VisualRoot/Skeleton2D/root/hips/spine/chest/shoulder_back/upper_arm_back/lower_arm_back/hand_back/sword")
	var player := scene.get_node_or_null("Character/AnimationPlayer") as AnimationPlayer
	_check(skeleton != null, "Skeleton2D exists")
	_check(imported != null, "Spine JSON comparison character exists")
	_check(parts_root != null, "segmented parts root exists")
	_check(scene.character.part_nodes.size() == 21, "all cutout parts loaded")
	_check(scene.get_node_or_null("Character/VisualRoot/CharacterMesh") == null, "legacy weighted mesh removed")
	_check(skeleton != null and skeleton.get_bone_count() >= REQUIRED_BONES, "humanoid bone count")
	_check(sword != null, "sword is attached to hand")
	_check(player != null, "AnimationPlayer exists")
	if player != null:
		for clip_name in ["idle", "walk", "run", "attack", "kneeling", "defeat"]:
			_check(player.has_animation(clip_name), "animation " + clip_name)
			if player.has_animation(clip_name):
				var animation := player.get_animation(clip_name)
				_check(
					skeleton != null and animation.get_track_count() >= skeleton.get_bone_count() * 2,
					clip_name + " resets every bone channel"
				)
			if imported != null:
				_check(
					imported.animation_player.has_animation(clip_name),
					"comparison animation " + clip_name
				)
	var animation_buttons := scene.get_tree().get_nodes_in_group("animation_button")
	_check(animation_buttons.size() == 6, "six animation buttons")
	_check(scene.find_child("ModeToggle", true, false) != null, "mode toggle exists")
	_check(scene.find_child("PauseButton", true, false) != null, "pause button exists")
	_check(scene.find_child("SpeedSlider", true, false) != null, "speed slider exists")
	_check(scene.find_child("SkeletonToggle", true, false) != null, "skeleton toggle exists")
	_check(scene.find_child("CurrentAnimationLabel", true, false) != null, "animation status exists")
	var overlay := scene.find_child("SkeletonOverlay", true, false) as Node2D
	_check(overlay != null, "runtime skeleton overlay exists")
	if overlay != null:
		scene.character.set_skeleton_visible(true)
		_check(overlay.visible, "runtime skeleton overlay toggles")

	if imported != null:
		scene.set_preview_clip("run", 0.2)
		_check(scene.character.current_clip() == "run", "authored rig previews run")
		_check(imported.current_clip() == "run", "imported rig previews run")
		_check(
			is_equal_approx(
				scene.character.animation_player.current_animation_position,
				imported.animation_player.current_animation_position
			),
			"comparison rigs seek to the same phase"
		)
		scene._set_speed(1.4)
		_check(
			is_equal_approx(scene.character.animation_player.speed_scale, 1.4)
			and is_equal_approx(imported.animation_player.speed_scale, 1.4),
			"speed control is synchronized"
		)
		scene._set_skeletons_visible(true)
		_check(imported.draw_gizmos, "imported skeleton visibility is synchronized")
		scene._toggle_pause()
		_check(
			not scene.character.animation_player.is_playing()
			and not imported.animation_player.is_playing(),
			"pause is synchronized"
		)
		scene._toggle_pause()
		scene.set_preview_clip("defeat", 1.15)
		await process_frame
		await process_frame
		_check(
			"DEFEAT" in scene.animation_label.text,
			"held final pose keeps its animation label"
		)

	if failures == 0:
		print("PASS main scene")
	scene.queue_free()
	await process_frame
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
