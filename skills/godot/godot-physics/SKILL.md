---
name: godot-physics
description: Set up Godot 4 physics correctly - choosing StaticBody, CharacterBody, RigidBody, AnimatableBody and Area nodes, a named collision layer/mask table, hitboxes and hurtboxes, raycasts and shape queries through PhysicsDirectSpaceState, Jolt Physics in 4.4+, physics tick rate and physics interpolation. Use when "objects pass through each other", "set up collision layers", "Area2D not detecting", "raycast from the camera", "which physics body should I use", "switch to Jolt", "physics jitter", or "RigidBody teleport" in Godot.
---

# Physics in Godot 4

Most physics bugs are configuration bugs: the wrong body type, or a layer/mask pair that does not overlap. The one
idea: write down a **layer table** first (what each layer is, who scans it), name the layers in Project Settings,
and set every body from that table.

## Check first

- Written for **Godot 4.4+**. 4.4 added Jolt as a built-in 3D engine option and 3D physics interpolation (2D
  interpolation exists from 4.3). From 4.6, **new** projects use Jolt for 3D by default; upgraded projects keep
  their setting. 2D always uses Godot Physics 2D.
- Read `project.godot`: `[physics]` for `3d/physics_engine`, `common/physics_ticks_per_second`,
  `common/physics_interpolation`; `[layer_names]` for named layers. Print them with
  `python3 scripts/layers.py project.godot`.
- Grep scripts for magic mask numbers (`collision_mask = 6`) before changing any layer meaning.

## Playbook

### 1. Pick the body type

| Node | Moves by | Use for |
|---|---|---|
| `StaticBody2D/3D` | Never (or `constant_linear_velocity` for conveyors) | Walls, floors, level geometry |
| `AnimatableBody2D/3D` | Code or AnimationPlayer, pushes others | Moving platforms, doors, elevators |
| `CharacterBody2D/3D` | Your code: `velocity` + `move_and_slide()` | Player, enemies, NPCs |
| `RigidBody2D/3D` | The physics engine (forces, impulses) | Crates, debris, balls, ragdoll parts |
| `Area2D/3D` | Does not collide; detects overlap | Hitboxes, pickups, triggers, water/gravity zones |

Rules: never set `position` on a `RigidBody` every frame (use forces or `_integrate_forces`); never use a
`RigidBody` for the player unless the game is physics-driven (ball, vehicle).

### 2. Layer table

Layers say "what I am"; masks say "what I look for". A body moved by code (`move_and_slide`, `move_and_collide`)
stops at what **its own mask** includes; two rigid bodies collide if either one's mask includes the other's layer;
an Area detects what its own mask includes (it needs `monitoring` on; a detected Area needs `monitorable` on).

Sample table for a 2D action game (adapt names to the project):

| # | Name | Who is on it | Mask (scans) |
|---|---|---|---|
| 1 | world | TileMap walls, static bodies | - |
| 2 | player | Player body | world, enemy, oneway |
| 3 | oneway | One-way platforms | - |
| 4 | enemy | Enemy bodies | world, oneway |
| 5 | player_hurtbox | Area2D on player | enemy_hitbox |
| 6 | enemy_hurtbox | Area2D on enemies | player_hitbox |
| 7 | player_hitbox | Player attack areas | - (monitorable only) |
| 8 | enemy_hitbox | Enemy attacks, spikes | - |
| 9 | pickup | Coins, items | - |

Write the names into the project (Project Settings > Layer Names, or):

```
python3 scripts/layers.py project.godot --define 1=world 2=player 3=oneway 4=enemy 5=player_hurtbox \
    6=enemy_hurtbox 7=player_hitbox 8=enemy_hitbox 9=pickup
python3 scripts/layers.py project.godot --mask world enemy oneway     # -> integer for a mask
python3 scripts/layers.py project.godot --gd > res_physics_layers.gd  # constants file (move into the project)
```

In code use layer **numbers** with the helpers (1-based, same as the editor), not raw bits:

```gdscript
set_collision_layer_value(2, true)
set_collision_mask_value(3, false)      # e.g. drop through one-way platforms
```

### 3. Hitbox and hurtbox

```gdscript
# hurtbox.gd on an Area2D (layer: player_hurtbox, mask: enemy_hitbox)
class_name Hurtbox
extends Area2D

signal hurt(damage: int, from: Node2D)

func _ready() -> void:
	area_entered.connect(_on_area_entered)

func _on_area_entered(area: Area2D) -> void:
	var hitbox := area as Hitbox
	if hitbox:
		hurt.emit(hitbox.damage, hitbox.owner as Node2D)
```

```gdscript
# hitbox.gd on an Area2D (layer: enemy_hitbox, mask: none, monitoring off, monitorable on)
class_name Hitbox
extends Area2D

@export var damage: int = 1
```

- Turn hitboxes on and off with `set_deferred("monitorable", ...)` or by toggling the `CollisionShape2D.disabled`
  with `set_deferred`; direct changes inside physics callbacks raise errors.
- `area_entered` fires once on entry; for damage-over-time, check `get_overlapping_areas()` on a timer.
- An Area that is already overlapping when it becomes active fires `entered` on the next physics frame, not
  instantly.

### 4. Raycasts and shape queries

Persistent checks (ground probe, line of sight every frame): a `RayCast2D/3D` or `ShapeCast2D/3D` node, read after
`force_raycast_update()` if you moved it this frame. One-off checks: query the space state inside
`_physics_process`.

```gdscript
# 2D: line of sight from enemy to player
func can_see(target: Node2D) -> bool:
	var space := get_world_2d().direct_space_state
	var query := PhysicsRayQueryParameters2D.create(global_position, target.global_position, 1)  # mask: world
	query.exclude = [get_rid()]
	var hit: Dictionary = space.intersect_ray(query)
	return hit.is_empty()           # nothing in between

# 3D: what is under the mouse cursor
func pick_under_mouse(camera: Camera3D, max_distance: float = 1000.0) -> Dictionary:
	var mouse := get_viewport().get_mouse_position()
	var from := camera.project_ray_origin(mouse)
	var to := from + camera.project_ray_normal(mouse) * max_distance
	var query := PhysicsRayQueryParameters3D.create(from, to)
	query.collide_with_areas = true
	return camera.get_world_3d().direct_space_state.intersect_ray(query)
	# keys: position, normal, collider, collider_id, rid, shape (+ face_index in 3D)

# 2D: everything inside a circle (explosion)
func bodies_in_radius(center: Vector2, radius: float, mask: int) -> Array[Node2D]:
	var shape := CircleShape2D.new()
	shape.radius = radius
	var params := PhysicsShapeQueryParameters2D.new()
	params.shape = shape
	params.transform = Transform2D(0.0, center)
	params.collision_mask = mask
	var result: Array[Node2D] = []
	for hit in get_world_2d().direct_space_state.intersect_shape(params, 64):
		var node := hit["collider"] as Node2D
		if node:
			result.append(node)
	return result
```

The direct space state is only safe to use during `_physics_process` (or `_integrate_forces`); outside it,
results can be stale or locked.

### 5. RigidBody essentials

```gdscript
extends RigidBody3D

func kick(direction: Vector3, strength: float) -> void:
	apply_central_impulse(direction.normalized() * strength)   # one-off push, mass-aware

var _teleport_to: Variant = null

func teleport(target: Vector3) -> void:
	_teleport_to = target
	sleeping = false              # a sleeping body never runs _integrate_forces

func _integrate_forces(state: PhysicsDirectBodyState3D) -> void:
	if _teleport_to != null:
		state.transform.origin = _teleport_to
		state.linear_velocity = Vector3.ZERO
		_teleport_to = null
```

- `body_entered` on a RigidBody needs `contact_monitor = true` and `max_contacts_reported` > 0.
- Fast small objects tunnel through thin walls: enable `continuous_cd`, thicken walls, or raise physics ticks.
- `freeze = true` with `freeze_mode = FREEZE_MODE_KINEMATIC` to carry a body by code temporarily.
- Use `mass`, `physics_material_override` (friction, bounce) instead of scaling forces by hand.

### 6. Jolt Physics (3D)

Enable: Project Settings > Physics > 3D > Physics Engine = **Jolt Physics**, restart the editor. Its settings live
under `physics/jolt_physics_3d/`. Why: more stable stacking and contacts, better performance with many bodies.

Differences that break projects when switching:

| Behaviour | Godot Physics | Jolt |
|---|---|---|
| Area3D detecting StaticBody3D | Yes | Yes on 4.8. Older versions that have the setting `physics/jolt_physics_3d/simulation/areas_detect_static_bodies` need it on |
| Raycast `face_index` | Returned | `-1` unless Queries > Enable Ray Cast Face Index is on |
| Shape margins | Ignored | Used as a convex radius (rounded edges); tune Collisions > Collision Margin Fraction |
| Joint softness/bias/damping properties | Supported | Mostly unsupported, warning at runtime |
| Single-body joints | Body treated as `node_a` | Body is `node_b` (limits invert); Joints > World Node restores old behaviour |
| SoftBody3D area wind/gravity | Supported | Not supported |

After switching, play-test triggers on static geometry, any joints, and anything reading `face_index`.

### 7. Tick rate and interpolation

- `physics/common/physics_ticks_per_second` = 60 (default). Raise to 120 only for fast precise games; it costs
  CPU. All physics-related code goes in `_physics_process(delta)`.
- On high-refresh monitors, movement stepped at 60 Hz looks jittery. Turn on
  `physics/common/physics_interpolation = true` (2D 4.3+, 3D 4.4+). Then:
  - move bodies only in `_physics_process`;
  - after a teleport or spawn, call `reset_physics_interpolation()` on the node so it does not slide from the old
    position;
  - cameras that follow a body in `_process` should read `get_global_transform_interpolated()` (3D) and turn off
    interpolation on themselves;
  - set `physics/common/physics_jitter_fix` to 0 when interpolation is on.
- `Engine.time_scale` slows everything including physics; `Engine.physics_ticks_per_second` can be changed at
  runtime but rarely should be.

### Scripts in this skill

- `scripts/layers.py` - prints the named physics layers as a table, converts names to a mask integer and back,
  generates a GDScript constants class, and writes names into `project.godot`.
  Usage: `python3 scripts/layers.py project.godot [--dim 2d|3d] [--mask NAMES... | --decode INT | --gd | --define N=NAME...]`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Things pass through each other | Mask of neither side includes the other's layer | Check against the layer table; Debug > Visible Collision Shapes |
| Area never fires | `monitoring` off, mask wrong, or target has no collision shape | Set mask to the target's layer, keep `monitoring` on |
| Area3D ignores walls/floors under Jolt | Older versions skip static bodies for areas by default | Enable `areas_detect_static_bodies` (gone in 4.8, where it just works) |
| "Can't change this state while flushing queries" | Toggling shapes/monitoring or freeing inside a physics callback | `set_deferred(...)` / `call_deferred(...)` / `queue_free()` |
| RigidBody snaps back after setting position | Engine overwrites the transform | Teleport inside `_integrate_forces` via `state.transform` |
| RigidBody `body_entered` never fires | Contact monitoring off | `contact_monitor = true`, `max_contacts_reported = 4` |
| Bullets tunnel through walls | Too fast per tick | Raycast bullets, `continuous_cd`, or thicker colliders |
| Jitter on 144 Hz screens | No physics interpolation | Enable it; move only in `_physics_process` |
| Object slides from old spot after respawn | Interpolation between old and new position | `reset_physics_interpolation()` after teleport |
| Scaled collision shapes behave oddly | Non-uniform scale on bodies/shapes | Change the shape's size properties, keep body scale 1 |

## Done when

- [ ] A layer table exists (in the project's docs or comments) and Layer Names are set in Project Settings.
- [ ] Every body/area uses the table; no unexplained magic mask numbers in code.
- [ ] Physics changes happen in `_physics_process` / `_integrate_forces`, and state changes in callbacks are deferred.
- [ ] Debug > Visible Collision Shapes shows shapes matching the art.
- [ ] If Jolt was enabled: triggers on static geometry, joints and raycasts were re-tested.
- [ ] If interpolation is on: teleports call `reset_physics_interpolation()` and motion is smooth at high refresh rates.
