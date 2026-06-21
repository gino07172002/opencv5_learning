extends SceneTree


func _init() -> void:
	for type_name in ["Polygon2D", "Bone2D", "Skeleton2D", "Animation"]:
		print("== ", type_name, " ==")
		for method in ClassDB.class_get_method_list(type_name):
			if method.name in ["add_bone", "erase_bone", "clear_bones", "set_bone_weights", "get_bone_weights", "set_bone_path", "get_bone_path", "add_track", "track_set_path"]:
				print(method)
		for property in ClassDB.class_get_property_list(type_name):
			if property.name in ["skeleton", "rest", "length", "bone_angle", "autocalculate_length_and_angle", "polygon", "uv", "polygons"]:
				print(property)
		if type_name == "Bone2D":
			for method in ClassDB.class_get_method_list(type_name):
				print(method.name)
	quit()
