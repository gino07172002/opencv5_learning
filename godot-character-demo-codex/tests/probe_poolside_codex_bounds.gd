extends SceneTree

const ImporterScript = preload("res://scripts/spine_importer.gd")


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var importer := ImporterScript.new()
	importer.spine_json_path = "res://assets/poolside_codex/spine/poolside_codex.spine.json"
	importer.autoplay = false
	importer.draw_gizmos = false
	var s := 0.45
	importer.scale = Vector2(s, s)
	importer.position = Vector2(640 - 384 * s, 40 - 600 * s)
	root.add_child(importer)
	await process_frame
	await process_frame

	print("importer pos=", importer.global_position, " scale=", importer.global_scale)
	for slot in importer.part_nodes.keys():
		var node: Node2D = importer.part_nodes[slot]
		var rect := Rect2(node.global_position, Vector2.ZERO)
		if node is Sprite2D and node.texture:
			var size: Vector2 = node.texture.get_size() * node.global_scale.abs()
			rect = Rect2(node.global_position - size * 0.5, size)
		elif node is MeshInstance2D and node.mesh:
			var aabb: AABB = node.mesh.get_aabb()
			var p0 := node.to_global(Vector2(aabb.position.x, aabb.position.y))
			var p1 := node.to_global(Vector2(aabb.end.x, aabb.end.y))
			rect = Rect2(p0, p1 - p0).abs()
		print(slot, " class=", node.get_class(), " pos=", node.global_position, " scale=", node.global_scale, " rect=", rect)
	quit(0)
