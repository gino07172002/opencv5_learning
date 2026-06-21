extends SceneTree

const AnimationCatalog = preload("res://scripts/animation_catalog.gd")
const OUTPUT_PATH := "res://assets/spine/character.spine.json"


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://main.tscn") as PackedScene
	if packed == null:
		push_error("Cannot load main scene")
		quit(1)
		return
	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame

	var rig = scene.character
	var data := {
		"skeleton": {
			"spine": "4.2.22",
			"hash": "godot-character-demo",
			"images": "../parts/",
		},
		"bones": _export_bones(rig),
		"slots": _export_slots(rig),
		"skins": [_export_skin(rig)],
		"animations": _export_animations(rig),
	}
	var file := FileAccess.open(OUTPUT_PATH, FileAccess.WRITE)
	if file == null:
		push_error("Cannot write " + OUTPUT_PATH)
		quit(1)
		return
	file.store_string(JSON.stringify(data, "\t"))
	file.close()
	print("wrote ", OUTPUT_PATH)
	scene.queue_free()
	await process_frame
	quit(0)


func _export_bones(rig) -> Array:
	var result: Array = []
	for bone in _ordered_bones(rig.skeleton):
		var parent: Node = bone.get_parent()
		var rest: Transform2D = rig.rest_local[String(bone.name)]
		var spec := {
			"name": String(bone.name),
			"x": rest.origin.x,
			"y": -rest.origin.y,
			"rotation": -rad_to_deg(rest.get_rotation()),
			"length": bone.get_length(),
			"scaleX": rest.get_scale().x,
			"scaleY": rest.get_scale().y,
		}
		if parent is Bone2D:
			spec.parent = String(parent.name)
		result.append(spec)
	return result


func _ordered_bones(parent: Node) -> Array:
	var result: Array = []
	for child in parent.get_children():
		if child is Bone2D:
			result.append(child)
			result.append_array(_ordered_bones(child))
	return result


func _export_slots(rig) -> Array:
	var entries: Array = []
	for part_id in rig.part_nodes:
		var sprite := rig.part_nodes[part_id] as Sprite2D
		entries.append({
			"name": String(part_id),
			"bone": String(sprite.get_parent().name),
			"attachment": String(part_id),
			"z": sprite.z_index,
		})
	entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return int(a.z) < int(b.z))
	for entry in entries:
		entry.erase("z")
	return entries


func _export_skin(rig) -> Dictionary:
	var attachments := {}
	for part_id in rig.part_nodes:
		var sprite := rig.part_nodes[part_id] as Sprite2D
		var texture_path := String(sprite.texture.resource_path)
		var size := sprite.texture.get_size()
		attachments[String(part_id)] = {
			String(part_id): {
				"path": texture_path,
				"x": sprite.position.x,
				"y": -sprite.position.y,
				"rotation": -rad_to_deg(sprite.rotation),
				"scaleX": sprite.scale.x,
				"scaleY": sprite.scale.y,
				"width": size.x,
				"height": size.y,
			},
		}
	return {"name": "default", "attachments": attachments}


func _export_animations(rig) -> Dictionary:
	var result := {}
	for clip_name in AnimationCatalog.clip_names():
		var animation: Animation = rig.animation_player.get_animation(clip_name)
		var out := {
			"duration": animation.length,
			"loop": AnimationCatalog.is_looping(clip_name),
			"bones": {},
			"slots": {},
		}
		for track_index in range(animation.get_track_count()):
			var path := String(animation.track_get_path(track_index))
			var property := path.get_slice(":", 1)
			var node_name := path.get_slice(":", 0).get_file()
			if rig.bones.has(node_name):
				_export_bone_track(rig, animation, track_index, node_name, property, out.bones)
			elif rig.part_nodes.has(node_name) and property == "visible":
				_export_attachment_track(animation, track_index, node_name, out.slots)
		_add_scale_setup_track(out.bones)
		result[clip_name] = out
	return result


func _export_bone_track(
	rig,
	animation: Animation,
	track_index: int,
	bone_name: String,
	property: String,
	bone_tracks: Dictionary
) -> void:
	if property not in ["rotation", "position", "scale"]:
		return
	if not bone_tracks.has(bone_name):
		bone_tracks[bone_name] = {}
	var keys: Array = []
	var rest: Transform2D = rig.rest_local[bone_name]
	for key_index in range(animation.track_get_key_count(track_index)):
		var time := animation.track_get_key_time(track_index, key_index)
		var value: Variant = animation.track_get_key_value(track_index, key_index)
		match property:
			"rotation":
				keys.append({
					"time": time,
					"value": -rad_to_deg(float(value) - rest.get_rotation()),
				})
			"position":
				var delta := Vector2(value) - rest.origin
				keys.append({"time": time, "x": delta.x, "y": -delta.y})
			"scale":
				var scale := Vector2(value)
				keys.append({"time": time, "x": scale.x, "y": scale.y})
	bone_tracks[bone_name][
		"rotate" if property == "rotation" else ("translate" if property == "position" else "scale")
	] = keys


func _export_attachment_track(
	animation: Animation,
	track_index: int,
	part_id: String,
	slot_tracks: Dictionary
) -> void:
	var keys: Array = []
	for key_index in range(animation.track_get_key_count(track_index)):
		keys.append({
			"time": animation.track_get_key_time(track_index, key_index),
			"name": part_id if bool(animation.track_get_key_value(track_index, key_index)) else null,
		})
	slot_tracks[part_id] = {"attachment": keys}


func _add_scale_setup_track(bone_tracks: Dictionary) -> void:
	if not bone_tracks.has("root"):
		bone_tracks.root = {}
	if not bone_tracks.root.has("scale"):
		bone_tracks.root.scale = [{"time": 0.0, "x": 1.0, "y": 1.0}]
