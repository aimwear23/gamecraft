---
name: godot-scenes-and-nodes
description: Structure Godot 4 projects as small reusable scenes - composition, instancing from code, unique node names (%), autoloads, node ownership, safe text edits of .tscn files, and repairing broken res:// paths and uid:// references. Use when "how should I structure my scenes", "instance a scene from code", "get_node returns null", "make a global singleton/autoload", "moved files and now scenes are broken", "invalid UID" warnings, or editing a .tscn by hand.
---

# Scenes and nodes in Godot 4

A Godot game is a tree of scenes, each one a self-contained unit (player, enemy, door, HUD) that can be dropped into
any other scene. The one idea: a scene owns everything inside it and talks to the outside only through its root
node's script (exported properties, methods, signals), so it can be moved, reused and tested alone.

## Check first

- Written for **Godot 4.4+**. 4.4 added `.uid` sidecar files for scripts and shaders; they must be committed next to
  the file they belong to. On 4.0-4.3 there are no `.uid` files and `ext_resource` lines for scripts may lack `uid=`.
- `config_version=4` in `project.godot` or `format=2` in `.tscn` headers means Godot 3 (see `godot-gdscript-style`
  for porting); the text format below is Godot 4 only.
- Look at the folder layout. Prefer feature folders (`actors/player/player.tscn`, `player.gd`, `player.png`) over
  type folders (`scenes/`, `scripts/`, `textures/`) unless the project already uses type folders consistently.
- Check `[autoload]` in `project.godot` before adding another global.
- Before and after moving files, run `python3 scripts/tscn_check.py <project-dir>`.

## Playbook

### 1. Compose scenes

- One scene per reusable thing. Root node type = what the thing is (`CharacterBody2D` for a player, `Area2D` for a
  pickup, `Control` for a menu).
- Children that the root script needs get a **unique name**: right-click > Access as Unique Name, then use `%Name`.
  It keeps working when the child is moved inside the scene.

```gdscript
@onready var _health_bar: ProgressBar = %HealthBar
@onready var _muzzle: Marker2D = %Muzzle
```

- `%Name` only finds nodes owned by the same scene as the calling script. It does not reach into an instanced
  child scene's internals; ask that scene's root for what you need instead.
- Expose configuration with `@export` on the root script, never by reaching into children from outside:
  `enemy.max_health = 5`, not `enemy.get_node("Stats").max_health = 5`.

### 2. Instance scenes from code

```gdscript
const BulletScene: PackedScene = preload("res://actors/bullet/bullet.tscn")

func shoot() -> void:
	var bullet := BulletScene.instantiate() as Bullet   # Bullet = class_name on bullet.gd
	bullet.global_position = %Muzzle.global_position    # set before add_child so _ready sees it
	bullet.direction = Vector2.RIGHT.rotated(global_rotation)
	get_tree().current_scene.add_child(bullet)          # not a child of the shooter, or it moves with it
```

- `preload` for scenes always used by this script (loaded with the script); `load()` or threaded loading
  (`godot-save-and-resources`) for big, optional content.
- Adding nodes during a physics callback (e.g. inside `body_entered`) can error with
  "Can't change this state while flushing queries"; use `add_child.call_deferred(node)`.
- Free with `queue_free()`, never `free()` on nodes that may still be processing this frame.
- Changing level: `get_tree().change_scene_to_file("res://levels/level_2.tscn")` or
  `change_scene_to_packed(scene)`. The old scene is freed at the end of the frame.

### 3. Get nodes safely

| Need | Use |
|---|---|
| Own child, fixed position in scene | `$Sprite2D` / `@onready var s: Sprite2D = $Sprite2D` |
| Own child that may move in the hierarchy | `%Sprite` (unique name) |
| Node in another scene | `@export var target: Node2D` assigned in the editor, or a signal |
| One of many similar nodes | Groups: `add_to_group("enemies")`, `get_tree().get_nodes_in_group("enemies")` |
| Optional child | `get_node_or_null("Shield") as Shield` then `if shield:` |
| Truly global service | Autoload (step 4) |

Avoid `get_parent().get_parent()` chains and absolute paths like `/root/Main/World/Player`; they break on any
restructure.

### 4. Autoloads (globals)

Use for services that must survive scene changes: game state, audio manager, event bus, save system. Not for
the player or the current level.

```ini
[autoload]

GameState="*res://autoload/game_state.gd"
Events="*res://autoload/events.gd"
```

The `*` makes it a global name usable from any script. Autoloads are added to `/root` before the main scene, in the
order listed. An autoload can be a `.gd` script or a `.tscn` scene (use a scene if it needs child nodes such as
`AudioStreamPlayer`s). Do not also give the autoload script a `class_name` with the same name; Godot reports a
conflict.

### 5. Ownership (tool scripts and runtime-built scenes)

`owner` decides which scene file a node is saved into. Nodes added by code in `@tool` scripts or before
`PackedScene.pack()` are silently dropped unless their owner is set.

```gdscript
@tool
func _build() -> void:
	var marker := Marker2D.new()
	marker.name = "SpawnPoint"
	add_child(marker, true)                              # true = readable unique name
	marker.owner = get_tree().edited_scene_root          # editor: saves into the open scene

func save_branch(root: Node, path: String) -> Error:
	for child in root.find_children("*", "", true, false):
		if child.owner == null:
			child.owner = root                           # runtime: needed before pack()
	var packed := PackedScene.new()
	var err := packed.pack(root)
	if err != OK:
		return err
	return ResourceSaver.save(packed, path)
```

### 6. Edit .tscn files as text safely

Godot 4 text scene layout (keep this order):

```ini
[gd_scene format=3 uid="uid://c4l2m0yq3k8xa"]

[ext_resource type="Script" uid="uid://b8f1v5n2p6r0w" path="res://actors/player/player.gd" id="1_k2j4p"]
[ext_resource type="Texture2D" uid="uid://dx0q7a1c3e5g7" path="res://actors/player/player.png" id="2_m8n1q"]
[ext_resource type="PackedScene" uid="uid://cw3e5r7t9y1u3" path="res://items/gun/gun.tscn" id="3_x9y8z"]

[sub_resource type="RectangleShape2D" id="RectangleShape2D_a1b2c"]
size = Vector2(12, 28)

[node name="Player" type="CharacterBody2D"]
script = ExtResource("1_k2j4p")

[node name="Sprite2D" type="Sprite2D" parent="."]
texture = ExtResource("2_m8n1q")

[node name="CollisionShape2D" type="CollisionShape2D" parent="."]
shape = SubResource("RectangleShape2D_a1b2c")

[node name="Gun" parent="." instance=ExtResource("3_x9y8z")]

[node name="Hurtbox" type="Area2D" parent="."]

[connection signal="body_entered" from="Hurtbox" to="." method="_on_hurtbox_body_entered"]
```

Rules for hand edits (uid values above are samples):

1. Close the scene in the editor first, or the editor overwrites your change on next save.
2. The root node has no `parent=`. Children use `parent="."` or a path relative to the root (`parent="Body/Arm"`),
   and a parent must appear above its children.
3. Every `ExtResource("id")` / `SubResource("id")` must match a declared `id=`. New ids only need to be unique in
   the file; any short string works.
4. Leave out `uid=` on a new `ext_resource` if you do not know the target's uid; Godot resolves by path and adds the
   uid on the next save. A **wrong** uid is worse than none: Godot loads whatever file owns that uid.
5. `load_steps` in the header (if present) is a hint only; it does not have to be exact.
6. Prefer the editor for anything involving instanced scenes with overridden children; text edits there are easy
   to get wrong.

### 7. Moving files and fixing broken references

- Move and rename files **inside the Godot FileSystem dock**; it updates every reference. Moving in the OS file
  manager or with `git mv` leaves old `path=` values behind.
- Always move `.uid` and `.import` files together with their source file.
- After moves outside the editor, run `python3 scripts/tscn_check.py <project-dir>`. With uids intact Godot still
  loads the right files (it resolves `uid://` first) and rewrites paths when scenes are re-saved;
  `--fix` rewrites the stale `path=` values now.
- "Invalid UID ... using text path instead" means the uid is unknown (deleted `.uid` file, or a file copied from
  another project). Re-save the scene, or remove the bad `uid="..."` attribute.
- Duplicate uids (a file copied in the OS file manager) make two files fight for one id: delete the copy's `.uid`
  file (or the `uid=` in its header) and let Godot generate a new one, or duplicate through the FileSystem dock.

### Scripts in this skill

- `scripts/tscn_check.py` - scans every `.tscn`/`.tres` for missing paths, uid mismatches, unknown uids, dangling
  `ExtResource`/`SubResource` ids, duplicate ids and uids, bad parents and connections to missing nodes.
  Usage: `python3 scripts/tscn_check.py path/to/project [--fix] [--quiet]`. Exit 1 when problems exist.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `get_node: Node not found` in `_ready` | Path wrong, or node is in another scene | Use `%Name` or an exported node reference; print `get_tree().current_scene.get_tree_string()` |
| `@onready` var is null | Script on a node whose scene lacks that child, or name typo | Check the path in the scene that actually runs; prefer `%Name` |
| Nodes added in a `@tool` script vanish after reopening | `owner` not set | Set `owner = get_tree().edited_scene_root` |
| "Can't change this state while flushing queries" | `add_child`/`queue_free` on physics objects inside a physics callback | `call_deferred` / `set_deferred` |
| Bullets move with the player | Spawned as child of the moving node | Add to `current_scene` or a dedicated `Projectiles` node |
| Scene opens with "Load errors" / missing dependencies dialog | File moved outside the editor | Use the dialog's Fix Dependencies, or `tscn_check.py --fix` |
| Two scripts or scenes swap content unexpectedly | Duplicate uid after an OS-level copy | Delete the copy's `.uid` / header uid and re-save |
| Autoload name "hides a global class" error | Autoload name equals a `class_name` | Rename one of them |
| Changes to an instanced child are lost | Edited the child inside the parent scene without Editable Children | Edit the child's own scene, or enable Editable Children on purpose |

## Done when

- [ ] Each reusable thing is its own scene with a typed root script; outside code uses only its public API.
- [ ] No hard-coded absolute node paths or `get_parent()` chains were added.
- [ ] `tscn_check.py` reports no problems (or only ones the user knows about).
- [ ] Scene opens in the editor with no load errors and runs.
- [ ] `.uid` and `.import` files were moved/committed together with their source files.
