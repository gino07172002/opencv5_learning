extends MeshInstance2D
## Weighted (skinned) mesh for the Spine importer — TRUE skeletal deformation.
##
## Each vertex is bound to one or more bones with weights. Every frame the vertex
## world position = Σ weight_i * (bone_i.global_transform * bind_local_i), so the
## mesh follows the bones (rotations bend it smoothly, no rigid seams). Plus an
## optional deform timeline (per-vertex offsets) for facial expression on top.

var uvs: PackedVector2Array = PackedVector2Array()
var indices: PackedInt32Array = PackedInt32Array()
# per vertex: Array of [bone: Bone2D, weight: float, rest_world: Vector2]
# rest_world = vertex rest position in SKELETON-LOCAL (Godot Y-down) space.
# On first rebuild (bones settled) we convert to each bone's local bind space.
var bindings: Array = []
var _skel: Skeleton2D = null
var _bind_ready := false

# optional deform (facial): keyframes {time, offsets: PackedVector2Array}
var _keys: Array = []

var deform_time: float = 0.0:
	set(value):
		deform_time = value
		queue_redraw()
		_rebuild()


func setup(uv: PackedVector2Array, idx: PackedInt32Array, binds: Array,
		tex: Texture2D, skel: Skeleton2D, pre_bound := true) -> void:
	# binds: per vertex Array of [bone, weight, bind_local]. With pre_bound the
	# bind_local is ALREADY in bone-local space (standard Spine format) — skip the
	# capture pass. (pre_bound=false keeps the old "rest_world" path.)
	uvs = uv
	indices = idx
	bindings = binds
	texture = tex
	_skel = skel
	_bind_ready = pre_bound
	_rebuild()


func add_deform_key(t: float, offsets: PackedVector2Array) -> void:
	_keys.append({"time": t, "offsets": offsets})
	_keys.sort_custom(func(a, b): return a.time < b.time)


func has_deform() -> bool:
	return _keys.size() > 0


func _process(_dt: float) -> void:
	# bones move every frame (driven by AnimationPlayer); reskin continuously.
	_rebuild()


func _current_offsets() -> PackedVector2Array:
	var n := bindings.size()
	if _keys.is_empty():
		return PackedVector2Array()
	if deform_time <= _keys[0].time:
		return _keys[0].offsets
	if deform_time >= _keys[_keys.size() - 1].time:
		return _keys[_keys.size() - 1].offsets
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


func capture_bind() -> void:
	# Convert each binding's rest_world (skeleton-local) into the bone's local
	# bind space, using the CURRENT (must be REST) bone transforms. The importer
	# calls this after building bones and BEFORE building animations, so bones
	# are at rest and the bind pose is correct.
	if _bind_ready or not is_inside_tree():
		return
	var skel_g := _skel.global_transform
	for i in bindings.size():
		for b in bindings[i]:
			var bone: Bone2D = b[0]
			var rest_world: Vector2 = b[2]
			b[2] = bone.global_transform.affine_inverse() * (skel_g * rest_world)
	_bind_ready = true


func _ensure_bind() -> void:
	capture_bind()


func _rebuild() -> void:
	if bindings.is_empty() or indices.is_empty() or _skel == null:
		return
	if not is_inside_tree():
		return
	_ensure_bind()
	var inv := _skel.global_transform.affine_inverse()
	var offs := _current_offsets()
	var n := bindings.size()
	var v3 := PackedVector3Array(); v3.resize(n)
	for i in n:
		var acc := Vector2.ZERO
		for b in bindings[i]:
			var bone: Bone2D = b[0]
			var wt: float = b[1]
			var lp: Vector2 = b[2]
			# bone world -> skeleton-local
			acc += wt * (inv * (bone.global_transform * lp))
		if i < offs.size():
			acc += offs[i]
		v3[i] = Vector3(acc.x, acc.y, 0.0)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v3
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_INDEX] = indices
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	mesh = m
