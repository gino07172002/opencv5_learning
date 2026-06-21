extends MeshInstance2D
## A deformable textured mesh for the Spine importer (POC-A mesh-deform support).
##
## Holds the rest mesh (base verts + triangles + uvs) and a set of deform
## keyframes (per-vertex offset arrays at times). The AnimationPlayer animates
## the `deform_time` property; the setter rebuilds the surface, interpolating
## offsets between the surrounding keyframes. No spine-godot runtime needed.

var base_verts: PackedVector2Array = PackedVector2Array()
var uvs: PackedVector2Array = PackedVector2Array()
var indices: PackedInt32Array = PackedInt32Array()

# deform keyframes: sorted arrays of {time:float, offsets:PackedVector2Array}
var _keys: Array = []
var _dirty := true

var deform_time: float = 0.0:
	set(value):
		deform_time = value
		_dirty = true
		_rebuild()


func setup(verts: PackedVector2Array, uv: PackedVector2Array,
		idx: PackedInt32Array, tex: Texture2D) -> void:
	base_verts = verts
	uvs = uv
	indices = idx
	texture = tex
	_rebuild_with(base_verts)


func add_deform_key(t: float, offsets: PackedVector2Array) -> void:
	_keys.append({"time": t, "offsets": offsets})
	_keys.sort_custom(func(a, b): return a.time < b.time)


func has_deform() -> bool:
	return _keys.size() > 0


func _current_offsets() -> PackedVector2Array:
	var n := base_verts.size()
	if _keys.is_empty():
		return PackedVector2Array()
	# clamp before first / after last
	if deform_time <= _keys[0].time:
		return _keys[0].offsets
	if deform_time >= _keys[_keys.size() - 1].time:
		return _keys[_keys.size() - 1].offsets
	# find bracketing keys and lerp
	for i in range(_keys.size() - 1):
		var k0: Dictionary = _keys[i]
		var k1: Dictionary = _keys[i + 1]
		if deform_time >= k0.time and deform_time <= k1.time:
			var span: float = max(0.00001, k1.time - k0.time)
			var f: float = (deform_time - k0.time) / span
			var o0: PackedVector2Array = k0.offsets
			var o1: PackedVector2Array = k1.offsets
			var out := PackedVector2Array(); out.resize(n)
			for j in n:
				var a: Vector2 = o0[j] if j < o0.size() else Vector2.ZERO
				var b: Vector2 = o1[j] if j < o1.size() else Vector2.ZERO
				out[j] = a.lerp(b, f)
			return out
	return _keys[0].offsets


func _rebuild() -> void:
	if not _dirty or base_verts.is_empty():
		return
	_dirty = false
	var offs := _current_offsets()
	if offs.is_empty():
		_rebuild_with(base_verts)
		return
	var v := PackedVector2Array(); v.resize(base_verts.size())
	for i in base_verts.size():
		v[i] = base_verts[i] + (offs[i] if i < offs.size() else Vector2.ZERO)
	_rebuild_with(v)


func _rebuild_with(verts: PackedVector2Array) -> void:
	if verts.is_empty() or indices.is_empty():
		return
	var v3 := PackedVector3Array(); v3.resize(verts.size())
	for i in verts.size():
		v3[i] = Vector3(verts[i].x, verts[i].y, 0.0)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v3
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_INDEX] = indices
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	mesh = m
