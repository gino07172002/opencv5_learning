extends Node2D
## Live debug overlay for the Spine importer: draws the skeleton (bones), the
## mesh wireframe, and the mesh vertices — all following the animation each frame.
##
## Set by the importer via setup(); toggle with show_bones / show_mesh /
## show_verts. Drawn in the importer's local space (this node is a child of the
## importer, same transform), so it lines up with the rendered character.

var importer: Node2D = null
var bones: Dictionary = {}              # name -> Bone2D
var mesh_nodes: Array = []              # MeshInstance2D (weighted or deform)

var show_bones := false
var show_mesh := false
var show_verts := false


func setup(imp: Node2D, bone_dict: Dictionary, meshes: Array) -> void:
	importer = imp
	bones = bone_dict
	mesh_nodes = meshes
	z_index = 1000                       # on top of everything
	z_as_relative = false


func set_flags(b: bool, m: bool, v: bool) -> void:
	show_bones = b
	show_mesh = m
	show_verts = v
	queue_redraw()


func _process(_dt: float) -> void:
	if show_bones or show_mesh or show_verts:
		queue_redraw()


func _draw() -> void:
	if importer == null:
		return
	if show_mesh or show_verts:
		_draw_meshes()
	if show_bones:
		_draw_bones()


# --- bones: head->tip live, following the animated transforms ---------------
func _draw_bones() -> void:
	for name in bones:
		var bone: Bone2D = bones[name]
		if bone == null:
			continue
		var head_w: Vector2 = bone.global_position
		var length := bone.get_length()
		if length <= 1.0:
			length = 24.0                # give jointless bones a stub to see
		var tip_w: Vector2 = bone.to_global(Vector2(length, 0.0))
		var head := to_local(head_w)
		var tip := to_local(tip_w)
		draw_line(head, tip, Color(1.0, 0.8, 0.2, 0.95), 2.0)
		# joint dot + small outline
		draw_circle(head, 5.0, Color(0.1, 0.1, 0.1, 0.9))
		draw_circle(head, 3.5, Color(1.0, 1.0, 1.0, 1.0))


# --- mesh wireframe + vertices, reading each node's current ArrayMesh --------
func _draw_meshes() -> void:
	for mn_any in mesh_nodes:
		var mn: MeshInstance2D = mn_any
		if mn == null or mn.mesh == null:
			continue
		var arrays: Array = mn.mesh.surface_get_arrays(0)
		if arrays.is_empty():
			continue
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
		# mesh node local -> overlay local
		var to_world: Transform2D = mn.global_transform
		var pts := PackedVector2Array(); pts.resize(verts.size())
		for i in verts.size():
			var w: Vector2 = to_world * Vector2(verts[i].x, verts[i].y)
			pts[i] = to_local(w)
		if show_mesh and idx.size() >= 3:
			var col := Color(0.2, 0.9, 1.0, 0.55)
			for t in range(0, idx.size() - 2, 3):
				var a := pts[idx[t]]; var b := pts[idx[t + 1]]; var c := pts[idx[t + 2]]
				draw_line(a, b, col, 1.0)
				draw_line(b, c, col, 1.0)
				draw_line(c, a, col, 1.0)
		if show_verts:
			for p in pts:
				draw_circle(p, 2.5, Color(1.0, 0.2, 0.4, 0.95))
