---
name: godot-character-3d
description: Build CharacterBody3D controllers in Godot 4 - first-person with captured mouse look, third-person with a SpringArm3D camera and camera-relative movement, gravity from get_gravity(), jumping, slopes, and stepping up stairs. Use when "make an FPS controller", "third person camera", "mouse look in Godot", "camera clips through walls", "player can't climb stairs", "slides down slopes", or "character jitters" in a Godot 3D project.
---

# 3D character controllers (CharacterBody3D)

`CharacterBody3D` moves by `velocity` and `move_and_slide()` and reports floor, wall and ceiling contacts. The one
idea: rotate the **body** for yaw and a **child pivot** for pitch, then build the move direction from the yaw only,
so looking up or down never changes walking speed.

## Check first

- Written for **Godot 4.4+**. `get_gravity()` needs 4.3+; `InputEventMouseMotion.screen_relative` needs 4.3+
  (use `relative` on older 4.x). Godot 3 `KinematicBody` must be ported to `CharacterBody3D`.
- Physics engine: Project Settings > Physics > 3D > Physics Engine. 4.4/4.5 projects default to Godot Physics;
  Jolt is the default for **new** projects from 4.6. Both work with this code; Jolt is steadier on stairs and
  piles of bodies (see `godot-physics`).
- Input actions used: `move_forward`, `move_back`, `move_left`, `move_right`, `jump`, `sprint`. Reuse the project's
  names if they exist.
- Units: 1 unit = 1 metre. Numbers below are **starting values** for a human-sized capsule (height 1.8, radius 0.4).
- If physics interpolation is on (Project Settings > Physics > Common), keep all movement in `_physics_process`.

## Playbook

### 1. First-person scene

```
Player (CharacterBody3D)        script: fps_player.gd
├── CollisionShape3D             CapsuleShape3D height 1.8 radius 0.4, position y 0.9
└── Head (Node3D)                position y 1.6  (eye height)
    └── Camera3D                 current = true, fov 75
```

### 2. First-person controller

```gdscript
class_name FpsPlayer
extends CharacterBody3D

# Starting values
@export var walk_speed: float = 5.0          # m/s
@export var sprint_speed: float = 8.0
@export var ground_accel: float = 40.0       # m/s^2; high = snappy
@export var air_accel: float = 8.0
@export var jump_height: float = 1.1         # m
@export var mouse_sensitivity: float = 0.0025  # rad per screen pixel
@export var max_pitch_deg: float = 89.0

@onready var _head: Node3D = $Head

func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	floor_max_angle = deg_to_rad(46.0)
	floor_snap_length = 0.3                    # stay glued going down slopes and small steps

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var motion := event as InputEventMouseMotion
		rotate_y(-motion.screen_relative.x * mouse_sensitivity)          # yaw on the body
		_head.rotate_x(-motion.screen_relative.y * mouse_sensitivity)    # pitch on the head
		var limit: float = deg_to_rad(max_pitch_deg)
		_head.rotation.x = clampf(_head.rotation.x, -limit, limit)
	elif event.is_action_pressed(&"ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif event is InputEventMouseButton and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _physics_process(delta: float) -> void:
	var gravity: Vector3 = get_gravity()       # project gravity plus any Area3D overrides
	if not is_on_floor():
		velocity += gravity * delta
	elif Input.is_action_just_pressed(&"jump"):
		velocity.y = sqrt(2.0 * gravity.length() * jump_height)

	var input: Vector2 = Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back")
	var wish_dir: Vector3 = (transform.basis * Vector3(input.x, 0.0, input.y)).normalized()
	var speed: float = sprint_speed if Input.is_action_pressed(&"sprint") else walk_speed
	var accel: float = ground_accel if is_on_floor() else air_accel

	var horizontal := Vector3(velocity.x, 0.0, velocity.z)
	horizontal = horizontal.move_toward(wish_dir * speed, accel * delta)
	velocity.x = horizontal.x
	velocity.z = horizontal.z

	move_and_slide()
```

Why: mouse look runs in `_unhandled_input` so UI clicks are not stolen; `screen_relative` ignores the window
stretch scale, so sensitivity stays the same at any resolution. Jump speed from `sqrt(2 g h)` makes `jump_height`
an actual height in metres.

### 3. Third-person scene and controller

```
Player (CharacterBody3D)         script: tps_player.gd
├── CollisionShape3D              CapsuleShape3D
├── Model (Node3D)                the visible mesh; rotated to face movement
└── CameraPivot (Node3D)          position y 1.5; top_level = true (does not inherit body rotation)
    └── SpringArm3D               spring_length 4.0, margin 0.1, shape SphereShape3D radius 0.25
        └── Camera3D
```

```gdscript
class_name TpsPlayer
extends CharacterBody3D

@export var speed: float = 5.0               # starting values
@export var accel: float = 30.0
@export var turn_speed: float = 12.0         # rad/s-ish smoothing for the model
@export var jump_height: float = 1.2
@export var mouse_sensitivity: float = 0.003
@export var pitch_min_deg: float = -60.0
@export var pitch_max_deg: float = 30.0
@export var camera_height: float = 1.5

@onready var _model: Node3D = $Model
@onready var _pivot: Node3D = $CameraPivot
@onready var _arm: SpringArm3D = $CameraPivot/SpringArm3D

func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_arm.add_excluded_object(get_rid())      # never let the arm collide with the player
	floor_snap_length = 0.3

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var motion := event as InputEventMouseMotion
		_pivot.rotation.y -= motion.screen_relative.x * mouse_sensitivity
		_pivot.rotation.x = clampf(_pivot.rotation.x - motion.screen_relative.y * mouse_sensitivity,
				deg_to_rad(pitch_min_deg), deg_to_rad(pitch_max_deg))

func _physics_process(delta: float) -> void:
	var gravity: Vector3 = get_gravity()
	if not is_on_floor():
		velocity += gravity * delta
	elif Input.is_action_just_pressed(&"jump"):
		velocity.y = sqrt(2.0 * gravity.length() * jump_height)

	var input: Vector2 = Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back")
	# Camera-relative: rotate input by the camera yaw only.
	var dir: Vector3 = Vector3(input.x, 0.0, input.y).rotated(Vector3.UP, _pivot.rotation.y).normalized()

	var horizontal := Vector3(velocity.x, 0.0, velocity.z).move_toward(dir * speed, accel * delta)
	velocity.x = horizontal.x
	velocity.z = horizontal.z
	move_and_slide()

	if dir != Vector3.ZERO:
		var target_yaw: float = atan2(-dir.x, -dir.z)    # model faces -Z
		_model.rotation.y = lerp_angle(_model.rotation.y, target_yaw, 1.0 - exp(-turn_speed * delta))

	# Pivot is top_level, so follow the body manually.
	_pivot.global_position = global_position + Vector3.UP * camera_height
```

- SpringArm3D `collision_mask`: set to world layers only, so enemies and pickups do not push the camera in.
- If the model faces +Z in its source file, rotate the `Model` child 180 degrees once in the scene rather than
  changing the formula.
- With physics interpolation on, move the pivot in `_process` instead, set
  `_pivot.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF`, and follow the interpolated body:
  `_pivot.global_position = get_global_transform_interpolated().origin + Vector3.UP * camera_height`.

### 4. Slopes

| Property | Starting value | Effect |
|---|---|---|
| `floor_max_angle` | 45-46 deg | Steeper counts as wall |
| `floor_snap_length` | 0.2-0.4 m | Keeps contact walking down slopes and off small ledges |
| `floor_stop_on_slope` | true (default) | No sliding when idle |
| `floor_constant_speed` | true for arcade feel | Same speed up and down slopes |
| `floor_block_on_wall` | true (default) | Cannot climb walls by pushing |
| `max_slides` | 6 (default) | Raise to 8 only if stuck in tight geometry |

### 5. Stairs

1. **Preferred:** give stairs an invisible ramp collider (a sloped box or a simplified collision mesh) and keep the
   stair mesh visual only. Zero code, smooth camera, works with any physics engine.
2. **When ramps are not possible** (procedural levels, many small steps), step up with a motion test. Call this
   before `move_and_slide()`; it raises the body onto the step and lets `move_and_slide()` carry it forward.

```gdscript
@export var max_step_height: float = 0.35     # starting value, metres

func _step_up(delta: float) -> void:
	if not is_on_floor():
		return
	var motion := Vector3(velocity.x, 0.0, velocity.z) * delta
	if motion.length_squared() < 0.000001:
		return
	var hit := KinematicCollision3D.new()
	if not test_move(global_transform, motion, hit, 0.001, false, 4):
		return                                     # nothing in the way: no step needed
	var riser: int = -1
	for i in hit.get_collision_count():            # the body may also touch the edge it stands on
		if hit.get_angle(i, up_direction) > floor_max_angle:
			riser = i
			break
	if riser == -1:
		return                                     # a slope or low edge: move_and_slide() handles it
	# Read the height of the tread with a ray just behind the riser. Testing with the body's own shape fails for
	# capsules: their round bottom touches the step edge, which looks like a steep slope.
	var into: Vector3 = -hit.get_normal(riser)
	into.y = 0.0
	into = into.normalized()
	var probe: Vector3 = hit.get_position(riser) + into * 0.05
	probe.y = global_position.y                    # assumes the body's origin is at its feet
	var query := PhysicsRayQueryParameters3D.create(
			probe + Vector3.UP * (max_step_height + 0.01), probe, collision_mask, [get_rid()])
	var tread: Dictionary = get_world_3d().direct_space_state.intersect_ray(query)
	if tread.is_empty():
		return                                     # taller than max_step_height: it is a wall
	if (tread["normal"] as Vector3).angle_to(up_direction) > floor_max_angle:
		return                                     # landing surface too steep
	var gained: float = (tread["position"] as Vector3).y - global_position.y
	if gained < 0.01:
		return
	var up := Vector3.UP * (gained + 0.01)
	if test_move(global_transform, up):
		return                                     # ceiling too low
	if test_move(global_transform.translated(up), into * 0.15):
		return                                     # no room on top of the step
	global_position += up
```

Add `_step_up(delta)` right before `move_and_slide()`. The pop up is instant; smooth the head/camera height with
a small lerp if it is visible, or enable physics interpolation.

### 6. Pausing and menus

Release the mouse when a menu opens (`Input.mouse_mode = Input.MOUSE_MODE_VISIBLE`) and capture it again on
resume. Browsers only allow capture after a click, so on Web capture inside an input event handler.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Looking down slows walking | Move direction built from the camera basis including pitch | Use the body yaw (`transform.basis`) or `rotated(Vector3.UP, yaw)` |
| Mouse look speed changes with window size | Using `relative` with a stretch mode | Use `screen_relative` (4.3+) |
| Camera flips past straight up/down | Pitch not clamped | Clamp head/pivot `rotation.x` to about +-89 deg |
| Camera passes through walls | No SpringArm3D, or arm collides with the player | SpringArm3D with `add_excluded_object(get_rid())` and a world-only mask |
| Camera snaps in and out near walls | SpringArm3D ray shape | Give it a `SphereShape3D` and a small `margin` |
| Character bounces going down slopes | `floor_snap_length` 0 | 0.2-0.4 m |
| Stuck on small steps / stair edges | No step logic or ramp | Ramp collider, or the step-up function |
| Jittery camera at high refresh rates | Movement in physics, camera follows in `_process` without interpolation | Enable physics interpolation, follow via `get_global_transform_interpolated()` |
| Mouse never captures on Web | Capture requested outside a user gesture | Capture in `_unhandled_input` on a click |

## Done when

- [ ] Yaw on the body, pitch on a child; pitch is clamped; mouse look uses `screen_relative`.
- [ ] Walking speed is the same looking up, down, or level; diagonals are not faster.
- [ ] Gravity comes from `get_gravity()`; jump height matches `jump_height` in metres.
- [ ] Third person: camera does not clip through walls and does not collide with the player.
- [ ] Slopes and the project's stairs can be walked up and down without bouncing or sticking.
- [ ] Escape releases the mouse; clicking recaptures it.
