# 给 AI agent 的工作规则

这个专案是 Godot 4.6 的分段式 2D 角色骨架动画 demo。调整动画时**最常见的失败模式是「改完数字、测试通过、回报『好了』，但画面其实很奇怪」**。以下规则是为了堵住这个洞，必须遵守。

## 黄金规则:调完动画，先自己渲染截图看过，确认对了再回报

**禁止**只看 GDScript 里的角度数字、或只看测试通过，就跟使用者说「调好了」。

骨头在屏幕上指哪，取决于：rest 朝向 + 父骨累积旋转 + `VisualRoot.scale(0.43)` + `set_facing` 用 `scale.x` 做的水平翻转。**光看 delta 数字几乎无法预测最终画面**——必须渲染出来亲眼看。

回报时把关键帧截图一并附给使用者，让对方不用自己开 Godot 就能验收。

## 怎么渲染（已验证可行）

无头模式不能用来截图（`set_preview_clip` 会卡死，`get_image()` 也会卡）。要用**窗口模式**驱动 `AnimationPlayer` 再截 viewport：

```gdscript
extends SceneTree
func _init() -> void: call_deferred("_run")
func _run() -> void:
    var scene := (load("res://main.tscn") as PackedScene).instantiate()
    root.add_child(scene)
    await process_frame; await process_frame
    scene.control_mode = false          # 关键：否则 main.gd 每帧把姿势重设回 idle
    scene.set_physics_process(false)
    var ap := scene.character.animation_player as AnimationPlayer
    ap.play("attack"); ap.seek(0.38, true); ap.advance(0.0)   # 三步都要，纯 seek 不会套用
    await process_frame; await process_frame; await process_frame
    get_root().get_texture().get_image().save_png("res://captures/_chk.png")
    quit(0)
```

执行（**不要加 `--headless`**）：
```
cmd //c "D:\Tools\Godot\godot.cmd --path d:\opencvTest\godot-character-demo --script res://tests/<脚本>.gd"
```

## 调动作之前，先用「探针」校准方向

盲调角度几乎一定要返工。先写个临时脚本印出关键骨头的**世界角度与世界坐标**（例如剑手 `bones["hand_back"].global_position`），确认「正值是举起还是放下、往前还是往后」，**再**去改关键帧。

注意：手臂的 `back_*` 部件其实是**近侧**手（持剑那只），`front_*` 是远侧手；近侧手的角度符号往往跟直觉相反。z-order 也是按此假设写的（见 `_add_locomotion_layers`），翻转角色不会改 z_index。

## 收尾

- 临时的 probe / shot 脚本和 `_chk_*.png` 截图，验证完要删掉，别留在 `tests/` 和 `captures/`。
- 改完跑一次测试套件确认没破坏既有契约：
  ```
  test_arm_swing_occlusion / test_locomotion_cycle / test_segmented_rig / test_main_scene
  ```

## 给使用者的需求，请要求具体参照

「很奇怪」难对齐。请引导使用者给出方向（例如「attack 要明显的横砍弧线：后拉蓄力→前方大幅挥砍」），并用截图比对，通常一轮就能成。
