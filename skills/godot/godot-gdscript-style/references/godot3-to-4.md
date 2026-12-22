# Godot 3 to Godot 4 rename and syntax table

Use after running the editor's Project > Tools > Upgrade Project. The converter handles most node renames inside
scenes; scripts usually need manual fixes for the rows marked **manual**.

## How to tell which version a project is

| File | Godot 3.x | Godot 4.x |
|---|---|---|
| `project.godot` | `config_version=4` | `config_version=5`, `config/features=PackedStringArray("4.4", ...)` |
| `.tscn` / `.tres` header | `format=2` | `format=3`, often with `uid="uid://..."` |
| Scripts | `export var`, `onready var`, `yield(` | `@export var`, `@onready var`, `await` |
| Import cache | `.import/` folder | `.godot/` folder |

## Language

| Godot 3 | Godot 4 | Notes |
|---|---|---|
| `export var x = 1` / `export(int) var x` | `@export var x: int = 1` | `export(int, 0, 10)` becomes `@export_range(0, 10)` |
| `export(String, FILE, "*.tscn")` | `@export_file("*.tscn") var path: String` | |
| `onready var n = $N` | `@onready var n: Node2D = $N` | |
| `tool` | `@tool` | Must be the first line |
| `yield(get_tree().create_timer(1), "timeout")` | `await get_tree().create_timer(1.0).timeout` | **manual** |
| `yield(obj, "sig")` | `await obj.sig` | |
| `var x setget set_x, get_x` | property `set(value):` / `get:` blocks | **manual**, see SKILL.md |
| `connect("pressed", self, "_on_pressed")` | `pressed.connect(_on_pressed)` | **manual** |
| `connect("s", self, "m", [arg])` | `s.connect(m.bind(arg))` | |
| `emit_signal("died", self)` | `died.emit(self)` | old form still works but is untyped |
| `funcref(obj, "m")` | `Callable(obj, "m")` or `obj.m` | |
| `master`, `puppet`, `remote`, `remotesync` | `@rpc("authority")`, `@rpc("any_peer", "call_local")` | **manual** |
| `.empty()` | `.is_empty()` | |
| `str2var` / `var2str` | `str_to_var` / `var_to_str` | |
| `deg2rad` / `rad2deg` | `deg_to_rad` / `rad_to_deg` | |
| `rand_range(a, b)` | `randf_range(a, b)` | `randi_range` for ints |
| `stepify(x, s)` | `snapped(x, s)` | |
| `linear_interpolate` | `lerp` | |
| `.xform(v)` / `.xform_inv(v)` | `transform * v` / `v * transform` | inverse form only for orthonormal |
| `instance()` | `instantiate()` | |
| `PoolStringArray`, `PoolVector2Array` ... | `PackedStringArray`, `PackedVector2Array` ... | |
| `OS.get_ticks_msec()` | `Time.get_ticks_msec()` | |
| `get_tree().change_scene("res://a.tscn")` | `get_tree().change_scene_to_file("res://a.tscn")` | `change_scene_to_packed()` for PackedScene |
| `update()` (CanvasItem redraw) | `queue_redraw()` | |
| `File.new()` + `open()` | `FileAccess.open(path, FileAccess.READ)` | returns null on failure |
| `Directory.new()` | `DirAccess.open(path)` | |
| `to_json` / `parse_json` | `JSON.stringify` / `JSON.parse_string` | |
| `get_world()` / `get_world_2d()` | `get_world_3d()` / `get_world_2d()` | |
| `BUTTON_LEFT` | `MOUSE_BUTTON_LEFT` | |
| `Quat`, `Transform`, `PoolRealArray` | `Quaternion`, `Transform3D`, `PackedFloat32Array` | |

## Nodes and classes

| Godot 3 | Godot 4 |
|---|---|
| `KinematicBody2D` / `KinematicBody` | `CharacterBody2D` / `CharacterBody3D` |
| `move_and_slide(velocity, Vector2.UP)` | set `velocity`, set `up_direction`, call `move_and_slide()` (no args, returns bool) |
| `Spatial` | `Node3D` |
| `Position2D` / `Position3D` | `Marker2D` / `Marker3D` |
| `YSort` | `Node2D` with `y_sort_enabled = true` |
| `TileMap` (single node, layers inside) | `TileMapLayer` nodes, one per layer (4.3+) |
| `Navigation2D` / `Navigation` | `NavigationRegion2D/3D` + `NavigationAgent2D/3D` |
| `Tween` node + `interpolate_property` | `create_tween().tween_property(...)` |
| `VisibilityNotifier2D` | `VisibleOnScreenNotifier2D` |
| `Particles2D` / `Particles` | `GPUParticles2D` / `GPUParticles3D` |
| `ARVROrigin` / `ARVRCamera` | `XROrigin3D` / `XRCamera3D` |
| `RigidBody` mode `MODE_KINEMATIC` | `AnimatableBody3D` or `freeze = true` with `freeze_mode` |

## Control (UI) properties

| Godot 3 | Godot 4 |
|---|---|
| `rect_position`, `rect_size`, `rect_min_size` | `position`, `size`, `custom_minimum_size` |
| `rect_rotation`, `rect_scale`, `rect_pivot_offset` | `rotation`, `scale`, `pivot_offset` |
| `margin_left` ... | `offset_left` ... |
| `add_color_override` | `add_theme_color_override` |
| `add_stylebox_override` | `add_theme_stylebox_override` |
| `focus_neighbour_left` | `focus_neighbor_left` |

## Shaders

| Godot 3 | Godot 4 |
|---|---|
| `hint_color` | `source_color` |
| `hint_albedo` | `source_color` |
| `SCREEN_TEXTURE` | `uniform sampler2D screen_texture : hint_screen_texture;` |
| `DEPTH_TEXTURE` | `uniform sampler2D depth_texture : hint_depth_texture;` |
| `NORMALMAP` | `NORMAL_MAP` |
| `WORLD_MATRIX` / `CAMERA_MATRIX` | `MODEL_MATRIX` / `INV_VIEW_MATRIX` |

## After the port

1. Delete the old `.import/` folder; Godot 4 rebuilds `.godot/`.
2. Run the project, fix runtime errors from the Debugger panel top to bottom.
3. Physics feel changes: retune speeds, floor snap and gravity rather than copying 3.x numbers blindly.
