extends SceneTree
## Prototype v2: deformable textured mesh via MeshInstance2D + ArrayMesh
## (the reliable way to draw an arbitrary triangle mesh in Godot 2D).

func _init() -> void:
	call_deferred("_run")


func _build_mesh(verts: PackedVector2Array, uvs: PackedVector2Array,
		idx: PackedInt32Array, tex: Texture2D) -> MeshInstance2D:
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	# MeshInstance2D wants 3D vertex array; embed 2D as (x,y,0)
	var v3 := PackedVector3Array()
	for v in verts:
		v3.append(Vector3(v.x, v.y, 0.0))
	arr[Mesh.ARRAY_VERTEX] = v3
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance2D.new()
	mi.mesh = mesh
	mi.texture = tex
	return mi


func _run() -> void:
	var world := Node2D.new()
	root.add_child(world)
	var tex: Texture2D = load("res://assets/spine/girl_full.png")
	var W := float(tex.get_width()); var H := float(tex.get_height())
	var cols := 6; var rows := 6

	var verts := PackedVector2Array(); var uvs := PackedVector2Array()
	for r in rows + 1:
		for c in cols + 1:
			verts.append(Vector2(W * c / cols, H * r / rows))
			uvs.append(Vector2(float(c) / cols, float(r) / rows))
	var idx := PackedInt32Array()
	for r in rows:
		for c in cols:
			var a := r * (cols + 1) + c
			idx.append_array([a, a + 1, a + cols + 1,
							   a + 1, a + cols + 2, a + cols + 1])

	var mi := _build_mesh(verts, uvs, idx, tex)
	var s := 0.7
	mi.scale = Vector2(s, s)
	mi.position = Vector2(640 - W * 0.5 * s, 360 - H * 0.5 * s)
	world.add_child(mi)
	await process_frame; await process_frame
	get_root().get_texture().get_image().save_png("res://captures/_mesh_rest.png")
	print("saved rest")

	# deform central verts
	var dv := PackedVector2Array(verts)
	for i in dv.size():
		var v := dv[i]
		var nx := v.x / W - 0.5; var ny := v.y / H - 0.5
		var fo: float = max(0.0, 1.0 - (abs(nx) + abs(ny)) * 1.6)
		dv[i] = v + Vector2(nx * 80.0, -ny * 50.0) * fo
	world.remove_child(mi)
	var mi2 := _build_mesh(dv, uvs, idx, tex)
	mi2.scale = mi.scale; mi2.position = mi.position
	world.add_child(mi2)
	await process_frame; await process_frame
	get_root().get_texture().get_image().save_png("res://captures/_mesh_deform.png")
	print("saved deform")
	quit()
