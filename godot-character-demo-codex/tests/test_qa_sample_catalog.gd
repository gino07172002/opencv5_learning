extends SceneTree

const QaSampleCatalog = preload("res://scripts/qa_sample_catalog.gd")

var failures := 0


func _init() -> void:
	for clip_name in ["walk", "run"]:
		var samples: Array = QaSampleCatalog.samples(clip_name)
		_check(samples.size() == 16, clip_name + " QA catalog has 16 samples")
		var ids := {}
		for sample in samples:
			var sample_data := sample as Dictionary
			ids[sample_data.id] = true
			_check(
				QaSampleCatalog.allowed_phases(clip_name).has(sample_data.phase),
				"%s uses a valid phase" % sample_data.id
			)
		_check(ids.size() == 16, clip_name + " QA sample ids are unique")
	if failures == 0:
		print("PASS qa sample catalog")
	quit(failures)


func _check(condition: bool, label: String) -> void:
	if condition:
		print("PASS ", label)
	else:
		push_error("FAIL " + label)
		failures += 1
