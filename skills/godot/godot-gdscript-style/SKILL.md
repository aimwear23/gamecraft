---
name: godot-gdscript-style
description: Write and review typed GDScript 2.0 the way Godot 4 expects - static types, @export/@onready, class_name, warnings as errors, a fixed code layout, and porting Godot 3 scripts. Use when writing a new .gd script, "add types to this script", "clean up my GDScript", "turn on static typing warnings", "port this Godot 3 script to Godot 4", or fixing errors like "Identifier not declared" after an upgrade.
---

# GDScript style for Godot 4

Typed GDScript catches mistakes in the editor instead of at runtime, gives better autocompletion and runs faster
(typed code uses optimized opcodes). The one idea: every variable, parameter and return value has a type, and the
project is set so that untyped or unsafe code is an error, not a suggestion.

## Check first

- Written for **Godot 4.4+**; notes mark 4.5+ features (`@abstract`, variadic `...args`).
- Read `project.godot`: `config_version=5` and `config/features=PackedStringArray("4.x", ...)` give the version.
  `config_version=4` (or `.tscn` files with `format=2`) means a **Godot 3 project**: read
  [references/godot3-to-4.md](references/godot3-to-4.md) before touching code, and never mix 3.x syntax into 4.x files.
- Look at two or three existing scripts and match their naming and file layout if they are already consistent.
- Check the `[debug]` section of `project.godot` for existing `gdscript/warnings/*` levels before changing them.
- Run the scanner to see what needs work:
  `python3 scripts/gdscan.py <project-dir>` (Godot 3 leftovers) and
  `python3 scripts/gdscan.py <project-dir> --types` (also missing type hints). `--help` lists options.

## Playbook

### 1. Make the editor enforce types

Add to `project.godot` (or Project Settings > Debug > GDScript with Advanced Settings on). Levels: 0 ignore,
1 warn, 2 error.

```ini
[debug]

gdscript/warnings/untyped_declaration=2
gdscript/warnings/unsafe_property_access=1
gdscript/warnings/unsafe_method_access=1
gdscript/warnings/unsafe_cast=1
gdscript/warnings/unsafe_call_argument=1
gdscript/warnings/return_value_discarded=0
```

Start the `unsafe_*` group at warn (1); raise to 2 once the warning list is clean. Addons are skipped by
default, so third-party code does not break your build (4.8: `gdscript/warnings/directory_rules` maps `res://addons`
to 0; older versions: `exclude_addons`). Silence a single justified line with
`@warning_ignore("unsafe_method_access")`, or a region with `@warning_ignore_start(...)` /
`@warning_ignore_restore(...)`.

### 2. Type everything

```gdscript
var speed: float = 200.0            # explicit type
var direction := Vector2.ZERO       # inferred from a literal is fine and still static
var target: Node2D = null           # nullable object types are allowed
var items: Array[Item] = []         # typed array
var stock: Dictionary[StringName, int] = {}   # typed dictionary (4.4+)

func take_damage(amount: int, source: Node = null) -> void:
	pass

func find_nearest(enemies: Array[Enemy]) -> Enemy:
	return null
```

- `:=` only when the right side has an obvious type. `var x := get_node("A")` infers `Node`, which loses the
  real type; write `var x: Sprite2D = $A` instead.
- Casting: `var body := collider as CharacterBody2D` yields `null` on mismatch (no error). Check with `if body:` or
  use `if collider is CharacterBody2D:` first.
- `Array[Array[int]]` (nested typed collections) is not supported; wrap the inner list in a class or Resource.
- Mark methods that return nothing `-> void`; it lets the editor flag accidental `return value`.

### 3. Exports and onready

```gdscript
@export var max_health: int = 100
@export_range(0.0, 1000.0, 10.0, "suffix:px/s") var speed: float = 300.0
@export var weapon_scene: PackedScene
@export_file("*.tscn") var next_level: String
@export_enum("Melee", "Ranged") var attack_kind: int = 0
@export_group("Jump")
@export var jump_height: float = 64.0
@export_flags_2d_physics var hit_mask: int = 1

@onready var _sprite: Sprite2D = $Sprite2D
@onready var _hurtbox: Area2D = %Hurtbox     # unique name, survives re-parenting
```

- `@onready` runs just before `_ready()`; it is the only safe place to grab child nodes at declaration.
- Exported node references (`@export var target: Node2D`) beat hard-coded paths for anything outside the scene.
- `@export_tool_button("Rebuild") var rebuild_action := rebuild` (4.4+) adds an inspector button in `@tool` scripts.

### 4. class_name and file layout

Give reusable scripts a `class_name` so other scripts can type against them. Keep one class per file,
file name `snake_case.gd`, class `PascalCase`. Order inside a file:

```gdscript
@tool                                  # 1. annotations that apply to the file (only if needed)
class_name Enemy                       # 2. class_name
extends CharacterBody2D                # 3. extends (then an optional doc-comment line starting with two hashes)

signal died(enemy: Enemy)              # 4. signals
enum State { IDLE, CHASE, ATTACK }     # 5. enums
const SPEED_MULT: float = 1.5          # 6. constants
const BulletScene: PackedScene = preload("res://enemies/bullet.tscn")

@export var max_health: int = 3        # 7. @export vars
var state: State = State.IDLE          # 8. public vars
var _health: int                       # 9. private vars (leading underscore)
@onready var _anim: AnimationPlayer = $AnimationPlayer   # 10. @onready vars

func _init() -> void: pass             # 11. built-in virtuals: _init, _enter_tree, _ready,
func _ready() -> void:                 #     _process, _physics_process, _input, _unhandled_input
	_health = max_health

func hit(amount: int) -> void:         # 12. public methods
	_health -= amount
	if _health <= 0:
		_die()

func _die() -> void:                   # 13. private methods
	died.emit(self)
	queue_free()

class AttackShape:                     # 14. inner classes last
	var radius: float = 8.0
```

Naming: `snake_case` for variables, functions and signals (signals in past tense: `died`, `health_changed`);
`CONSTANT_CASE` for constants and enum members; `PascalCase` for classes, enums and preloaded scene constants.
Indent with tabs (the editor default). Use `StringName` literals (`&"jump"`) for action names and animation names
on hot paths.

### 5. 4.5+ language features (use only if the project is on 4.5+)

```gdscript
@abstract class_name Weapon extends Node2D    # cannot be instantiated directly
@abstract func fire() -> void                  # subclasses must implement

func log_all(...values: Array) -> void:        # variadic parameter
	for v in values:
		print(v)
```

### 6. Porting from Godot 3

1. Commit or back up first. Open the project in Godot 4 and use Project > Tools > Upgrade Project
   (it converts scenes, renames nodes and many API calls).
2. Run `python3 scripts/gdscan.py <project-dir>` to list what the converter missed.
3. Fix by the table in [references/godot3-to-4.md](references/godot3-to-4.md): `export` to `@export`,
   `onready` to `@onready`, `yield` to `await`, `connect("sig", self, "m")` to `sig.connect(m)`,
   `KinematicBody2D` to `CharacterBody2D` with `velocity` + `move_and_slide()`, `setget` to property syntax.
4. Add types as you go, then turn on the warnings from step 1.

Property syntax replacing `setget`:

```gdscript
var health: int = 100:
	set(value):
		health = clampi(value, 0, max_health)
		health_changed.emit(health)
	get:
		return health
```

### Scripts in this skill

- `scripts/gdscan.py` - scans `.gd`, `.tscn` and `project.godot` for Godot 3 leftovers (with the 4.x replacement)
  and, with `--types`, untyped declarations and functions without return types.
  Usage: `python3 scripts/gdscan.py path/to/project [--types] [--json]`. Exit code 1 when findings exist.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `Identifier "X" not declared` for a `class_name` | Global class cache not rebuilt (new file, CI, or script never opened) | Open/save the project in the editor or run `godot --headless --import` once |
| `Cannot infer the type of "x"` | `:=` on a Variant result (`dict["k"]`, `get_node()`) | Write the type explicitly: `var x: int = dict["k"]` |
| Variable is `null` after `as` cast | `as` returns null on type mismatch silently | Check with `is` first, or assert the result |
| `Invalid access to property or key` only at runtime | Untyped code path, no editor check | Type the variable; turn on `unsafe_property_access` |
| Exported value ignored | Value set in the scene overrides the script default | Change it in the Inspector or reset the property (revert arrow) |
| `$Child` is null in `_init()` | Children are not in the tree yet | Use `@onready` or `_ready()` |
| `Cyclic reference` / preload loop | Two scripts `preload` each other | Use `load()` at runtime for one side, or type against `class_name` without preloading |
| Typed array assignment error `Array[Node]` vs `Array` | Plain `Array` result assigned to typed array | `var a: Array[Enemy] = []` then `a.assign(untyped_array)` |
| Godot 3 tutorial code fails to parse | 3.x syntax (`export`, `yield`, `onready`) | Port with the reference table; check tutorial version before copying |

## Done when

- [ ] Every new or edited script has types on vars, params and returns (`gdscan.py --types` is clean for those files).
- [ ] No parse errors or new warnings in the Godot editor's Errors panel / Output.
- [ ] File layout follows the order above; private members start with `_`.
- [ ] `project.godot` has the typing warnings set (if the user agreed to enabling them).
- [ ] For a port: `gdscan.py` reports no Godot 3 leftovers and the main scene runs.
