extends Node2D
## POC-A: native Spine 4.x JSON -> Godot Skeleton2D importer.
##
## Reads a Spine JSON export (produced by the D:/claude editor via
## tools/spine_export_headless.js) and builds a live Skeleton2D / Bone2D
## hierarchy plus region-attachment placements. No spine-godot runtime, no
## engine recompile -- runs in the stock Godot 4.6 editor/runtime.
##
## Scope: bone hierarchy + rigid region attachments + **mesh attachments with
## deform timelines** (MeshInstance2D/ArrayMesh, see mesh_deform_attachment.gd).
## Weighted skinning and constraints are still out of scope (POC-B / official
## spine-godot runtime).
##
## Coordinate handling: Spine is Y-up, Godot is Y-down. The exporter wraps the
## rig under a "__export_root_yup" bone (scaleY -1). We honor that by flipping
## the skeleton root on Y, so all child bone x/y/rotation carry over directly.

@export var spine_json_path := "res://assets/spine/hscene.spine.json"
@export var draw_gizmos := true
@export var autoplay := true

var skeleton: Skeleton2D
var bones: Dictionary = {}
var bone_order: Array = []          # Bone2D in JSON/Spine index order
var rest_rotation: Dictionary = {}
var rest_position: Dictionary = {}
var rest_scale: Dictionary = {}
var part_nodes: Dictionary = {}
var animation_player: AnimationPlayer
var _gizmo_segments: Array = []
var facing := -1
var source_orientation


func _ready() -> void:
	source_orientation = SourceOrientation.load_default()
	var data := _load_json(spine_json_path)
	if data.is_empty():
		push_error("Spine importer: could not load " + spine_json_path)
		return
	skeleton = Skeleton2D.new()
	skeleton.name = "SpineSkeleton"
	add_child(skeleton)
	_build_bones(data)
	_build_attachments(data)
	# Capture weighted-mesh bind poses while bones are at REST (before animations
	# can move them). force_update_transform makes global_transform valid now.
	skeleton.force_update_transform()
	for n in part_nodes.values():
		if n.has_method("capture_bind"):
			n.force_update_transform()
			n.capture_bind()
	_build_animations(data)
	set_facing(facing)
	_build_debug_overlay()
	print("Spine import OK: %d bones, %d slots, %d anims" % [
		(data.get("bones", []) as Array).size(),
		(data.get("slots", []) as Array).size(),
		(data.get("animations", {}) as Dictionary).size(),
	])
	queue_redraw()


const DebugOverlayScript = preload("res://scripts/debug_overlay.gd")
var debug_overlay: Node2D = null

func _build_debug_overlay() -> void:
	# collect mesh-bearing nodes (weighted or deform) for the mesh/vertex view
	var meshes := []
	for n in part_nodes.values():
		if n is MeshInstance2D:
			meshes.append(n)
	debug_overlay = DebugOverlayScript.new()
	debug_overlay.name = "DebugOverlay"
	add_child(debug_overlay)
	debug_overlay.setup(self, bones, meshes)

## Toggle the debug views (bones / mesh wireframe / vertices). Call from the UI.
func set_debug(show_bones: bool, show_mesh: bool, show_verts: bool) -> void:
	if debug_overlay != null:
		debug_overlay.set_flags(show_bones, show_mesh, show_verts)


const SourceOrientation = preload("res://scripts/source_orientation.gd")


func play_clip(clip_name: String, custom_blend := 0.12) -> bool:
	if animation_player == null or not animation_player.has_animation(clip_name):
		push_error("Missing imported animation: " + clip_name)
		return false
	animation_player.play(clip_name, custom_blend)
	return true


func current_clip() -> String:
	if animation_player == null:
		return ""
	return String(animation_player.current_animation)


func set_speed_scale(value: float) -> void:
	if animation_player != null:
		animation_player.speed_scale = value


func set_facing(direction: int) -> void:
	if direction == 0:
		return
	facing = 1 if direction > 0 else -1
	var magnitude := absf(scale.x)
	var sign_value := facing
	if source_orientation != null and source_orientation.errors.is_empty():
		sign_value = source_orientation.visual_scale_sign(facing)
	scale.x = magnitude * float(sign_value)


func set_skeleton_visible(enabled: bool) -> void:
	draw_gizmos = enabled
	queue_redraw()


func _load_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var text := FileAccess.get_file_as_string(path)
	var parsed: Variant = JSON.parse_string(text)
	return parsed if parsed is Dictionary else {}


func _build_bones(data: Dictionary) -> void:
	# Spine bone transform is local: translate (x,y) then rotate, in the
	# parent's space. Build Bone2D rest transforms the same way.
	var bone_specs: Array = data.get("bones", [])
	for spec in bone_specs:
		var bname := String(spec.get("name", ""))
		var bone := Bone2D.new()
		bone.name = bname
		bone.set_autocalculate_length_and_angle(false)

		var parent_name := String(spec.get("parent", ""))
		var parent_node: Node = bones.get(parent_name, null) if not parent_name.is_empty() else null
		if parent_node == null:
			skeleton.add_child(bone)
		else:
			parent_node.add_child(bone)

		var x := float(spec.get("x", 0.0))
		var y := float(spec.get("y", 0.0))
		var rot_deg := float(spec.get("rotation", 0.0))
		var scale_x := float(spec.get("scaleX", 1.0))
		var scale_y := float(spec.get("scaleY", 1.0))
		var length := float(spec.get("length", 0.0))

		# Spine Y-up -> Godot Y-down: negate Y translation and rotation sign.
		var local := Transform2D(
			deg_to_rad(-rot_deg),
			Vector2(scale_x, scale_y),
			0.0,
			Vector2(x, -y)
		)
		bone.transform = local
		bone.rest = local
		bone.set_length(length)
		bone.set_bone_angle(0.0)
		bones[bname] = bone
		bone_order.append(bone)
		rest_rotation[bname] = local.get_rotation()
		rest_position[bname] = local.origin
		rest_scale[bname] = local.get_scale()

	# Cache global head/tip for gizmo drawing.
	for bname in bones:
		var bone: Bone2D = bones[bname]
		var head: Vector2 = bone.global_position
		var tip: Vector2 = bone.to_global(Vector2(bone.get_length(), 0.0))
		_gizmo_segments.append([head, tip])


func _build_attachments(data: Dictionary) -> void:
	# slots map a bone + an attachment name; the skin holds the region geometry.
	var slots: Array = data.get("slots", [])
	var skins: Variant = data.get("skins", [])
	var skin := _first_skin(skins)
	var skin_atts: Dictionary = skin.get("attachments", {}) if skin else {}

	for slot_index in range(slots.size()):
		var slot: Dictionary = slots[slot_index]
		var slot_name := String(slot.get("name", ""))
		var bone_name := String(slot.get("bone", ""))
		var att_name := String(slot.get("attachment", ""))
		var bone: Bone2D = bones.get(bone_name, null)
		if bone == null or att_name.is_empty():
			continue
		var slot_map: Dictionary = skin_atts.get(slot_name, {})
		var att: Dictionary = slot_map.get(att_name, {})
		if att.is_empty():
			continue

		var ax := float(att.get("x", 0.0))
		var ay := float(att.get("y", 0.0))
		var aw := float(att.get("width", 0.0))
		var ah := float(att.get("height", 0.0))
		var arot := float(att.get("rotation", 0.0))
		var tex_path := _attachment_texture_path(att, att_name)

		var att_type := String(att.get("type", "region"))

		# Standard Spine "mesh": weighted is detected by vertices.length != uvs.length
		# (unweighted = plain x,y pairs, same count as uvs). Weighted -> skinned
		# node parented to the skeleton; unweighted -> deform node on the bone.
		if att_type == "mesh":
			var uvs_n := (att.get("uvs", []) as Array).size()
			var verts_n := (att.get("vertices", []) as Array).size()
			if verts_n != uvs_n:                          # weighted
				var wnode := _build_weighted_mesh_node(att, tex_path)
				if wnode != null:
					wnode.name = slot_name
					wnode.z_as_relative = false
					wnode.z_index = 50 + slot_index
					skeleton.add_child(wnode)
					part_nodes[slot_name] = wnode
					continue
			else:                                         # unweighted
				var mnode := _build_mesh_node(att, tex_path)
				if mnode != null:
					mnode.name = slot_name
					mnode.z_as_relative = false
					mnode.z_index = 50 + slot_index
					bone.add_child(mnode)
					part_nodes[slot_name] = mnode
					continue

		var node: Node2D
		if tex_path != "" and ResourceLoader.exists(tex_path):
			var sprite := Sprite2D.new()
			sprite.texture = load(tex_path)
			sprite.centered = true
			sprite.z_as_relative = false
			sprite.z_index = 50 + slot_index
			node = sprite
		else:
			# No atlas/PNG shipped with this fixture: draw a labeled placeholder
			# rect so the skeleton+attachment layout is still verifiable.
			var ph := _make_placeholder(slot_name, aw, ah)
			node = ph
		node.name = slot_name
		node.position = Vector2(ax, -ay)
		node.rotation = deg_to_rad(-arot)
		node.scale = Vector2(
			float(att.get("scaleX", 1.0)),
			float(att.get("scaleY", 1.0))
		)
		bone.add_child(node)
		part_nodes[slot_name] = node


const MeshDeformScript = preload("res://scripts/mesh_deform_attachment.gd")
const WeightedMeshScript = preload("res://scripts/weighted_mesh_attachment.gd")

func _build_weighted_mesh_node(att: Dictionary, tex_path: String) -> Node2D:
	# STANDARD Spine weighted mesh. `vertices` is a flat array; each vertex is
	#   [boneCount, boneIdx, bx, by, weight, boneIdx, bx, by, weight, ...]
	# where boneIdx indexes the bones array and (bx,by) is the vertex position in
	# that bone's SETUP (bind) space (Spine Y-up). That's exactly the bone-local
	# bind we need — pass it straight in (Y-up -> Godot Y-down), no capture pass.
	if tex_path == "" or not ResourceLoader.exists(tex_path):
		return null
	var raw_uv: Array = att.get("uvs", [])
	var raw_tri: Array = att.get("triangles", [])
	var flat: Array = att.get("vertices", [])
	if raw_uv.is_empty() or raw_tri.is_empty() or flat.is_empty():
		return null
	var uvs := PackedVector2Array()
	for i in range(0, raw_uv.size() - 1, 2):
		uvs.append(Vector2(float(raw_uv[i]), float(raw_uv[i + 1])))
	var idx := PackedInt32Array()
	for t in raw_tri:
		idx.append(int(t))
	var binds := []
	var p := 0
	while p < flat.size():
		var n := int(flat[p]); p += 1
		var per := []
		for _k in range(n):
			var bi := int(flat[p]); var bx := float(flat[p + 1])
			var by := float(flat[p + 2]); var wt := float(flat[p + 3])
			p += 4
			if bi >= 0 and bi < bone_order.size():
				# bone-local bind pos, Spine Y-up -> Godot Y-down
				per.append([bone_order[bi], wt, Vector2(bx, -by)])
		binds.append(per)
	var node = WeightedMeshScript.new()
	node.setup(uvs, idx, binds, load(tex_path), skeleton, true)
	return node


func _build_mesh_node(att: Dictionary, tex_path: String) -> Node2D:
	# Spine non-weighted mesh: vertices = flat [x,y,...] in attachment space
	# (Y-up), uvs = flat normalized [u,v,...], triangles = index list.
	if tex_path == "" or not ResourceLoader.exists(tex_path):
		return null
	var raw_v: Array = att.get("vertices", [])
	var raw_uv: Array = att.get("uvs", [])
	var raw_tri: Array = att.get("triangles", [])
	if raw_v.is_empty() or raw_uv.is_empty() or raw_tri.is_empty():
		return null
	var verts := PackedVector2Array()
	for i in range(0, raw_v.size() - 1, 2):
		# Y-up -> Y-down
		verts.append(Vector2(float(raw_v[i]), -float(raw_v[i + 1])))
	var uvs := PackedVector2Array()
	for i in range(0, raw_uv.size() - 1, 2):
		uvs.append(Vector2(float(raw_uv[i]), float(raw_uv[i + 1])))
	var idx := PackedInt32Array()
	for t in raw_tri:
		idx.append(int(t))
	var node = MeshDeformScript.new()
	node.setup(verts, uvs, idx, load(tex_path))
	return node


func _make_placeholder(label: String, w: float, h: float) -> Node2D:
	var holder := Node2D.new()
	var rect := ColorRect.new()
	var ww := maxf(w, 8.0)
	var hh := maxf(h, 8.0)
	rect.size = Vector2(ww, hh)
	rect.position = Vector2(-ww * 0.5, -hh * 0.5)
	rect.color = Color(0.35, 0.65, 0.95, 0.28)
	holder.add_child(rect)
	return holder


func _first_skin(skins: Variant) -> Dictionary:
	if skins is Array and not (skins as Array).is_empty():
		return (skins as Array)[0]
	if skins is Dictionary:
		for k in (skins as Dictionary):
			return (skins as Dictionary)[k]
	return {}


func _attachment_texture_path(att: Dictionary, att_name: String) -> String:
	var explicit_path := String(att.get("path", ""))
	if explicit_path.begins_with("res://"):
		return explicit_path
	var base := spine_json_path.get_base_dir()
	var p := explicit_path if not explicit_path.is_empty() else att_name
	if p.ends_with(".png"):
		return base.path_join(p)
	return "%s/parts/%s.png" % [base, p]


func _build_animations(data: Dictionary) -> void:
	var anims: Dictionary = data.get("animations", {})
	if anims.is_empty():
		return
	animation_player = AnimationPlayer.new()
	animation_player.name = "AnimationPlayer"
	add_child(animation_player)
	# Track paths are resolved relative to this importer node.
	animation_player.root_node = animation_player.get_path_to(self)
	var lib := AnimationLibrary.new()

	for anim_name in anims:
		var anim_data: Dictionary = anims[anim_name]
		var animation := Animation.new()
		var bone_anims: Dictionary = anim_data.get("bones", {})
		var max_time := 0.0

		for bone_name in bone_anims:
			if not bones.has(bone_name):
				continue
			var bone: Bone2D = bones[bone_name]
			var channels: Dictionary = bone_anims[bone_name]
			var rot_keys: Array = channels.get("rotate", [])
			if not rot_keys.is_empty():
				var track := _new_value_track(animation, bone, "rotation")
				for k in rot_keys:
					var t := float(k.get("time", 0.0))
					var value := float(k.get("value", k.get("angle", 0.0)))
					var delta := deg_to_rad(-value)
					animation.track_insert_key(track, t, rest_rotation[bone_name] + delta)
					max_time = maxf(max_time, t)

			var translate_keys: Array = channels.get("translate", [])
			if not translate_keys.is_empty():
				var track := _new_value_track(animation, bone, "position")
				for k in translate_keys:
					var t := float(k.get("time", 0.0))
					var delta := Vector2(float(k.get("x", 0.0)), -float(k.get("y", 0.0)))
					animation.track_insert_key(track, t, Vector2(rest_position[bone_name]) + delta)
					max_time = maxf(max_time, t)

			var scale_keys: Array = channels.get("scale", [])
			if not scale_keys.is_empty():
				var track := _new_value_track(animation, bone, "scale")
				for k in scale_keys:
					var t := float(k.get("time", 0.0))
					var factor := Vector2(float(k.get("x", 1.0)), float(k.get("y", 1.0)))
					animation.track_insert_key(track, t, Vector2(rest_scale[bone_name]) * factor)
					max_time = maxf(max_time, t)

		var slot_anims: Dictionary = anim_data.get("slots", {})
		for slot_name in slot_anims:
			var node := part_nodes.get(slot_name) as Node2D
			if node == null:
				continue
			var attachment_keys: Array = (slot_anims[slot_name] as Dictionary).get("attachment", [])
			if attachment_keys.is_empty():
				continue
			var track := _new_value_track(animation, node, "visible", Animation.UPDATE_DISCRETE)
			for k in attachment_keys:
				var t := float(k.get("time", 0.0))
				animation.track_insert_key(track, t, k.get("name", null) != null)
				max_time = maxf(max_time, t)

		# Deform timeline: deform.{skin}.{slot}.{attachment} = [{time, offset, vertices}]
		var deform_data: Dictionary = anim_data.get("deform", {})
		for skin_name in deform_data:
			var slot_map: Dictionary = deform_data[skin_name]
			for slot_name in slot_map:
				var node = part_nodes.get(slot_name)
				if node == null or not node.has_method("add_deform_key"):
					continue
				var att_map: Dictionary = slot_map[slot_name]
				for att_name in att_map:
					var keys: Array = att_map[att_name]
					var n_verts: int = 0
					if "base_verts" in node:
						n_verts = node.base_verts.size()
					elif "bindings" in node:
						n_verts = node.bindings.size()
					node._keys.clear()
					for k in keys:
						var t := float(k.get("time", 0.0))
						var offset := int(k.get("offset", 0))
						var flat: Array = k.get("vertices", [])
						var offs := PackedVector2Array(); offs.resize(n_verts)
						for vi in n_verts:
							offs[vi] = Vector2.ZERO
						# flat deltas start at vertex (offset/2), pairs (dx,dy) Y-up
						var vi0 := offset / 2
						for j in range(0, flat.size() - 1, 2):
							var idx := vi0 + j / 2
							if idx < n_verts:
								offs[idx] = Vector2(float(flat[j]), -float(flat[j + 1]))
						node.add_deform_key(t, offs)
						max_time = maxf(max_time, t)
					# value track scrubbing deform_time on this node
					var dt_track := _new_value_track(animation, node, "deform_time")
					for k in keys:
						var t := float(k.get("time", 0.0))
						animation.track_insert_key(dt_track, t, t)

		animation.length = maxf(max_time, float(anim_data.get("duration", max_time)))
		animation.loop_mode = (
			Animation.LOOP_LINEAR if bool(anim_data.get("loop", true)) else Animation.LOOP_NONE
		)
		lib.add_animation(StringName(anim_name), animation)

	animation_player.add_animation_library("", lib)
	if autoplay and not anims.is_empty():
		animation_player.play(StringName(anims.keys()[0]))


func _new_value_track(
	animation: Animation,
	node: Node,
	property: String,
	update_mode := Animation.UPDATE_CONTINUOUS
) -> int:
	var track := animation.add_track(Animation.TYPE_VALUE)
	animation.track_set_path(track, NodePath(str(get_path_to(node)) + ":" + property))
	animation.value_track_set_update_mode(track, update_mode)
	return track


func _rel_bone_path(bone: Bone2D) -> String:
	# AnimationPlayer is a child of this Node2D; bone paths are relative to it.
	return str(get_path_to(bone))


func _draw() -> void:
	if not draw_gizmos:
		return
	for seg in _gizmo_segments:
		var head: Vector2 = to_local(seg[0])
		var tip: Vector2 = to_local(seg[1])
		draw_line(head, tip, Color(1.0, 0.8, 0.2, 0.9), 2.0)
		draw_circle(head, 4.0, Color(1.0, 1.0, 1.0, 0.95))
