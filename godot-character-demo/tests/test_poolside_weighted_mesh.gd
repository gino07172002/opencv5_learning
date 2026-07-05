extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")

var failures := 0


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside/spine/poolside.spine.json"
	importer.autoplay = false
	importer.draw_gizmos = false
	root.add_child(importer)
	await process_frame
	await process_frame

	_check(importer.part_nodes.has("girl_body"), "poolside girl attachment is imported")
	var girl = importer.part_nodes.get("girl_body")
	_check(girl is MeshInstance2D, "girl_body is a MeshInstance2D")
	if girl is MeshInstance2D:
		var rest_rect := _mesh_rect(girl)
		_check(_rect_is_reasonable(rest_rect), "rest weighted girl mesh has a sane bounding box: " + str(rest_rect))

		var ap := importer.animation_player as AnimationPlayer
		_check(ap != null and ap.has_animation("2_thrust"), "poolside thrust animation exists")
		if ap != null and ap.has_animation("2_thrust"):
			ap.play("2_thrust")
			ap.seek(0.20, true)
			ap.advance(0.0)
			await process_frame
			await process_frame
			var moved_rect := _mesh_rect(girl)
			_check(_rect_is_reasonable(moved_rect), "animated weighted girl mesh stays sane: " + str(moved_rect))
			_check(rest_rect.position.distance_to(moved_rect.position) > 0.1, "animated weighted girl mesh actually moves")

	if failures == 0:
		print("PASS poolside weighted mesh")
	importer.queue_free()
	await process_frame
	quit(failures)


func _mesh_rect(node: MeshInstance2D) -> Rect2:
	if node.mesh == null or node.mesh.get_surface_count() == 0:
		return Rect2()
	var arrays := node.mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	if verts.is_empty():
		return Rect2()
	var min_v := Vector2(verts[0].x, verts[0].y)
	var max_v := min_v
	for v in verts:
		var p := Vector2(v.x, v.y)
		min_v = min_v.min(p)
		max_v = max_v.max(p)
	return Rect2(min_v, max_v - min_v)


func _rect_is_reasonable(rect: Rect2) -> bool:
	if rect.size.x <= 1.0 or rect.size.y <= 1.0:
		return false
	if rect.size.x > 2200.0 or rect.size.y > 2200.0:
		return false
	if absf(rect.position.x) > 3000.0 or absf(rect.position.y) > 3000.0:
		return false
	return true


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
