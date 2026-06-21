extends SceneTree


func _init() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	await process_frame
	await process_frame
	var mesh := scene.get_node("Character/VisualRoot/CharacterMesh") as Polygon2D
	var skeleton := scene.get_node("Character/VisualRoot/Skeleton2D") as Skeleton2D
	var rows := []
	for index in range(mesh.get_bone_count()):
		rows.append({
			"path": mesh.get_bone_path(index),
			"weights": mesh.get_bone_weights(index).size(),
		})
	print({
		"texture": mesh.texture != null,
		"polygon": mesh.polygon.size(),
		"triangles": mesh.polygons.size(),
		"skeleton_path": mesh.skeleton,
		"skeleton_bones": skeleton.get_bone_count(),
		"mesh_bones": mesh.get_bone_count(),
		"bone_rows": rows,
		"visible": mesh.visible,
		"global_transform": mesh.global_transform,
	})
	scene.queue_free()
	await process_frame
	quit()
