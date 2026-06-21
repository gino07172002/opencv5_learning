class_name SkeletonOverlay
extends Node2D

var skeleton: Skeleton2D


func _process(_delta: float) -> void:
	if visible:
		queue_redraw()


func _draw() -> void:
	if skeleton == null:
		return
	for bone in _collect_bones(skeleton):
		var start := to_local(bone.global_position)
		var finish := to_local(bone.to_global(Vector2(bone.get_length(), 0)))
		draw_line(start, finish, Color(0.1, 0.85, 1.0, 0.95), 5.0, true)
		draw_circle(start, 7.0, Color(1.0, 0.75, 0.15, 1.0))
		draw_circle(start, 3.0, Color("#172033"))
		draw_circle(finish, 4.0, Color(0.1, 0.85, 1.0, 1.0))


func _collect_bones(parent: Node) -> Array[Bone2D]:
	var result: Array[Bone2D] = []
	for child in parent.get_children():
		if child is Bone2D:
			result.append(child)
			result.append_array(_collect_bones(child))
	return result
