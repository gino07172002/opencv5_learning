extends SceneTree

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://hscene_pool.tscn") as PackedScene
	_check(packed != null, "poolside scene loads")
	if packed == null:
		quit(failures)
		return

	var scene := packed.instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	await process_frame

	var importer = scene.importer if "importer" in scene else null
	_check(importer != null, "poolside scene creates importer")
	if importer != null:
		var girl = importer.part_nodes.get("girl_body") if importer.part_nodes else null
		_check(girl is MeshInstance2D, "poolside scene uses weighted girl mesh")
		if girl is MeshInstance2D:
			var screen_rect := _screen_rect(girl)
			_check(_rect_hits_viewport(screen_rect), "weighted girl mesh is framed in the viewport: " + str(screen_rect))

	if failures == 0:
		print("PASS poolside weighted mesh scene")
	scene.queue_free()
	await process_frame
	quit(failures)


func _screen_rect(node: MeshInstance2D) -> Rect2:
	if node.mesh == null or node.mesh.get_surface_count() == 0:
		return Rect2()
	var arrays := node.mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	if verts.is_empty():
		return Rect2()
	var first := node.to_global(Vector2(verts[0].x, verts[0].y))
	var min_v := first
	var max_v := first
	for v in verts:
		var p := node.to_global(Vector2(v.x, v.y))
		min_v = min_v.min(p)
		max_v = max_v.max(p)
	return Rect2(min_v, max_v - min_v)


func _rect_hits_viewport(rect: Rect2) -> bool:
	var viewport_rect := Rect2(Vector2.ZERO, Vector2(1280, 720))
	return rect.intersects(viewport_rect) and rect.size.x > 50.0 and rect.size.y > 50.0


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
