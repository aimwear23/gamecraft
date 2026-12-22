---
name: godot-animation
description: Animate Godot 4 games with AnimationPlayer (libraries, RESET track, method call and audio tracks), AnimationTree state machines, blend spaces and one-shots driven from code, root motion, and Tweens for procedural motion and UI juice. Use when "set up an AnimationTree", "state machine travel", "blend walk and run", "play attack animation once", "call a function at a frame", "animation_finished not firing", "tween a property", "screen shake", or "AnimationPlayer play does nothing".
---

# Animation in Godot 4

Godot has three tools that overlap: `AnimationPlayer` (authored keyframes), `AnimationTree` (blends and
state machines on top of an AnimationPlayer's clips) and `Tween` (motion computed in code). The one idea:
authored character motion lives in AnimationPlayer clips, **which clip plays** is decided by an AnimationTree fed
by gameplay parameters, and one-off procedural motion (UI pops, hit flashes, doors) uses Tweens.

## Check first

- Written for **Godot 4.4+**. `AnimationPlayer` and `AnimationTree` both extend `AnimationMixer` (4.2+), which owns
  `animation_finished`, libraries and root motion. 4.7 adds `Tween.tween_await(signal)`; 4.6 brings back 3D IK
  nodes (`TwoBoneIK3D`, `ChainIK3D` as `SkeletonModifier3D`s).
- Find what drives each character: an `AnimationTree` with `active = true` takes over its AnimationPlayer, so
  `AnimationPlayer.play()` calls then do nothing visible.
- Check animation names and libraries in the Animation panel: clips in a non-default library are addressed as
  `"library_name/clip"`; clips in the default library by name only.
- Imported 3D models: clips live in the imported scene; set loop modes in the import dock (Advanced Import Settings
  > Animation), not on the instance, or the change is lost on reimport.

## Playbook

### 1. AnimationPlayer basics

```gdscript
@onready var _anim: AnimationPlayer = $AnimationPlayer

func _ready() -> void:
	_anim.animation_finished.connect(_on_animation_finished)

func attack() -> void:
	_anim.play(&"attack")                     # restarts only if a different clip is playing
	_anim.queue(&"idle")                      # plays after attack ends (attack must not loop)

func _on_animation_finished(anim_name: StringName) -> void:
	if anim_name == &"attack":
		pass                                  # e.g. allow input again
```

- `play(name, custom_blend := -1, custom_speed := 1.0, from_end := false)`; `play_backwards(name)`;
  `stop()` resets, `pause()` keeps position; `seek(time, true)` jumps and updates.
- `animation_finished` never fires for looping clips. Use `animation_looped` for loop counts.
- Cross-fade globally with `playback_default_blend_time` (0.1-0.2 s, starting value) or per-pair in the
  Blend Times dialog.
- **RESET track**: create a `RESET` animation (Animation menu > New > enable "Reset on Save") holding default
  values. It restores properties that other clips change and keeps the saved scene clean.
- Animate in the physics step when the clip moves bodies or hitboxes:
  `callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_PHYSICS`.

### 2. Method call, audio and property tracks

- **Call Method track**: add a track targeting the node with the script, insert a key, choose the method and
  arguments. Use it for footsteps, spawning projectiles at the release frame, enabling hitboxes.

```gdscript
# Called by the "attack" clip's Call Method track at the active frames
func enable_hitbox() -> void:
	%Hitbox/CollisionShape2D.set_deferred("disabled", false)

func disable_hitbox() -> void:
	%Hitbox/CollisionShape2D.set_deferred("disabled", true)
```

- Method tracks do not fire while scrubbing in the editor unless the script is `@tool`; test by running the game.
- Method keys can be skipped when the clip is jumped over with `seek()` or blended out early; put critical state
  resets (like disabling a hitbox) also in the `animation_finished`/state-exit code path.
- **Audio Playback track** keys an `AudioStreamPlayer` with a stream and start offset; better than method calls for
  sounds that must stay in sync when the clip speed changes.
- Property tracks can key any property, including exported script variables and shader parameters
  (`material:shader_parameter/flash_amount`).

### 3. AnimationTree state machine

Setup: add `AnimationTree`, set `anim_player` to the AnimationPlayer, `tree_root` = New AnimationNodeStateMachine.
In the graph add states (each an Animation node or a BlendSpace), connect transitions, and mark the start state.

```
Locomotion (BlendSpace1D: idle 0 / walk 0.5 / run 1)  <->  Jump  <->  Fall
     \--> Attack (switch_mode At End back to Locomotion)
```

Driving it from code:

```gdscript
@onready var _tree: AnimationTree = $AnimationTree
@onready var _playback: AnimationNodeStateMachinePlayback = _tree.get("parameters/playback")

func _physics_process(_delta: float) -> void:
	var speed_ratio: float = Vector2(velocity.x, velocity.z).length() / run_speed
	_tree.set("parameters/Locomotion/blend_position", speed_ratio)

	if not is_on_floor():
		_playback.travel(&"Jump" if velocity.y > 0.0 else &"Fall")
	elif _playback.get_current_node() in [&"Jump", &"Fall"]:
		_playback.travel(&"Locomotion")

func attack() -> void:
	_playback.travel(&"Attack")
```

- `travel(state)` follows transitions (with their cross-fades) along the shortest path; `start(state)` jumps
  immediately with no blend. If no path exists, `travel` teleports.
- Transition **advance conditions** (`parameters/conditions/<name>`) or **advance expressions** (evaluated on
  `advance_expression_base_node`, e.g. `is_on_floor()`) let the graph switch states without code calls; pick one
  style per tree and do not mix it with `travel()` for the same transitions.
- Parameter paths are shown in the Inspector when the AnimationTree is selected (hover a parameter > copy path).
  A typo in the path fails silently.

### 4. Blend spaces

- `BlendSpace1D` for speed (idle/walk/run); `BlendSpace2D` for strafing (x = right, y = forward) or aim offsets.
- Feed normalized values: `blend_position` in the range you placed points in (e.g. -1..1).
- `blend_mode` Discrete for 2D sprite directions (no blending between frames), Interpolated for 3D.

```gdscript
# 8-direction top-down sprite set in a BlendSpace2D with Discrete blend mode
func _update_facing(input: Vector2) -> void:
	if input != Vector2.ZERO:
		_tree.set("parameters/Walk/blend_position", input)
		_tree.set("parameters/Idle/blend_position", input)
```

### 5. One-shots layered on top (BlendTree)

For an attack or hit reaction that plays over locomotion: make `tree_root` an `AnimationNodeBlendTree`, put the
state machine in it, and add a `OneShot` node (or `Blend2` with a bone filter for upper-body only).

```gdscript
func play_hit_reaction() -> void:
	_tree.set("parameters/HitShot/request", AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)

func is_hit_playing() -> bool:
	return _tree.get("parameters/HitShot/active")
```

Enable filters on the OneShot/Blend2 node and tick only the upper-body bones for "attack while running".

### 6. Root motion (3D)

1. On the AnimationTree set `root_motion_track` to the root bone's position track (e.g. `Skeleton3D:Root`).
2. Apply it in physics:

```gdscript
func _physics_process(delta: float) -> void:
	var root_motion: Vector3 = _tree.get_root_motion_position()
	var planar: Vector3 = (quaternion * root_motion) / delta   # local motion rotated by the body's facing
	velocity.x = planar.x
	velocity.z = planar.z
	if not is_on_floor():
		velocity += get_gravity() * delta                     # keep vertical speed from gravity
	move_and_slide()
```

Use root motion for melee lunges and authored dodges; for player locomotion, code-driven velocity usually feels
better and is easier to tune.

### 7. Tweens

```gdscript
func pop_in(node: Control) -> void:
	node.pivot_offset = node.size / 2.0
	node.scale = Vector2.ZERO
	var tween := create_tween()                            # bound to this node: dies with it
	tween.tween_property(node, "scale", Vector2.ONE, 0.25) \
		.set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)

func hit_flash(sprite: CanvasItem) -> void:
	var tween := create_tween()
	tween.tween_property(sprite, "modulate", Color(3, 3, 3), 0.04)   # overbright white
	tween.tween_property(sprite, "modulate", Color.WHITE, 0.12)

func fade_out_and_free(node: CanvasItem) -> void:
	var tween := create_tween().set_parallel()
	tween.tween_property(node, "modulate:a", 0.0, 0.3)
	tween.tween_property(node, "position:y", -16.0, 0.3).as_relative()   # drift up 16 px
	tween.chain().tween_callback(node.queue_free)
```

Tween rules:
- Kill the previous tween before starting one on the same property, or both fight:

```gdscript
var _shake_tween: Tween

func shake_camera(camera: Camera2D, strength: float = 6.0, duration: float = 0.25) -> void:
	if _shake_tween and _shake_tween.is_valid():
		_shake_tween.kill()
	_shake_tween = create_tween()
	var steps: int = 6
	for i in steps:
		var falloff: float = 1.0 - float(i) / steps
		var offset := Vector2(randf_range(-1, 1), randf_range(-1, 1)) * strength * falloff
		_shake_tween.tween_property(camera, "offset", offset, duration / steps)
	_shake_tween.tween_property(camera, "offset", Vector2.ZERO, duration / steps)
```

- Steps run in sequence; `set_parallel()` runs them together; `chain()` returns to sequence for the next step.
- `tween_property(...).from(value)` sets the start value; `.as_relative()` adds to the current value.
- `tween_method(callable, from, to, duration)` animates a value passed to a function (counters, shader params).
- `set_loops()` (0 = infinite) for idle bobbing; infinite loops with zero-duration steps error.
- `set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)` keeps UI tweens running while the tree is paused.
- `set_process_mode(Tween.TWEEN_PROCESS_PHYSICS)` for tweens that move physics bodies.
- `await tween.finished` to sequence code after it.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `AnimationPlayer.play()` does nothing | An active AnimationTree controls the player | Drive the tree (travel/parameters) or set `active = false` |
| `animation_finished` never fires | Clip loops, or signal connected on the player while a tree plays | Disable loop; connect to the AnimationTree's `animation_finished` |
| State machine stuck | No transition path, or `switch_mode` At End on a looping clip | Add the transition; make the clip non-looping |
| Parameter set but nothing changes | Wrong parameter path | Copy the path from the Inspector; print `_tree.get_property_list()` |
| Properties stay wrong after a clip ends | Clip changed a property no other clip resets | Add the property to RESET, or key it in every clip |
| Imported clip loop setting lost | Changed on the instance | Set loop in Advanced Import Settings |
| Hitbox stays on after attack interrupted | Disable key skipped | Also disable on state exit / `animation_finished` |
| Two tweens jitter the same property | Old tween still running | Keep a reference and `kill()` it first |
| Error "Tween without commands, aborting" | `create_tween()` called but nothing added that frame | Only create when you add steps immediately |
| UI tween frozen in pause menu | Tween bound to a pausable node | `set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)` |

## Done when

- [ ] Each animated character has one controller: either AnimationPlayer calls or an AnimationTree, not both.
- [ ] Gameplay sets only tree parameters/travel; no clip names are scattered across unrelated scripts.
- [ ] A RESET track exists for properties that clips change.
- [ ] Method-track side effects (hitboxes, spawns) are also cleaned up when the clip is interrupted.
- [ ] Tweens on shared properties kill the previous tween; no "Tween without commands" errors in the Output.
