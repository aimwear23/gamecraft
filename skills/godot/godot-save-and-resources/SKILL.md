---
name: godot-save-and-resources
description: Store game data in Godot 4 - custom Resource classes for authored data (items, enemies, levels), save games and settings in user:// with JSON, ConfigFile, binary store_var or .tres, safe atomic writes, versioned save migration, and background loading with ResourceLoader.load_threaded_request plus a loading screen. Use when "save and load the game", "make an item database", "custom resource", "settings file", "where does user:// go", "save file got corrupted", "old saves break after update", "loading screen", or "load a level without freezing".
---

# Saving, loading and custom Resources

Godot has two kinds of data: **authored data** you create in the editor (item stats, enemy definitions) and
**player data** written at runtime (progress, settings). The one idea: authored data is custom `Resource` files in
`res://` (read-only in exports); player data is a small, versioned, plain dictionary written atomically to
`user://`, never a Resource that can carry code.

## Check first

- Written for **Godot 4.4+** (typed `Dictionary[K, V]` exports and `JSON.from_native` / `JSON.to_native` need 4.4;
  `Resource.duplicate_deep()` needs 4.5).
- Look for an existing save system (an autoload like `SaveManager`, files using `FileAccess`, `ConfigFile`,
  `ResourceSaver`). Extend it instead of adding a second format.
- `res://` is read-only in exported games. Anything written at runtime goes to `user://`:
  Windows `%APPDATA%\Godot\app_userdata\<project name>`, Linux `~/.local/share/godot/app_userdata/<name>`,
  macOS `~/Library/Application Support/Godot/app_userdata/<name>`. With Project Settings > Application > Config >
  Use Custom User Dir, the `Godot/app_userdata/<name>` part is replaced by the custom folder name. Web uses browser storage (IndexedDB).
  `OS.get_user_data_dir()` prints the real path.
- Ask the user whether saves must be shareable or hand-editable (JSON) or just compact (binary).

## Playbook

### 1. Choose the format

| Data | Format | Why |
|---|---|---|
| Authored items/enemies/levels | Custom `Resource` `.tres` in `res://` | Inspector editing, typed, references other assets |
| Settings (volume, keybinds, display) | `ConfigFile` in `user://settings.cfg` | INI-like, readable, keeps Godot types (Vector2, Color) |
| Save games, readable/debuggable | JSON in `user://` | Human-readable, safe to parse, easy migrations |
| Save games, compact | `FileAccess.store_var(data)` binary | Keeps Godot types, smaller, still safe with `full_objects = false` |
| Save games as `.tres` via `ResourceSaver` | Only for single-player saves players never exchange | A `.tres` can embed a script that runs on load: code injection risk |

### 2. Custom Resources for authored data

```gdscript
# res://data/item_data.gd
class_name ItemData
extends Resource

enum Kind { CONSUMABLE, WEAPON, KEY }

@export var id: StringName                 # stable id used in saves; never rename once shipped
@export var display_name: String
@export var icon: Texture2D
@export var kind: Kind = Kind.CONSUMABLE
@export_range(1, 999) var max_stack: int = 1
@export var value: int = 0
@export_multiline var description: String
```

```gdscript
# res://data/item_db.gd  - one resource listing all items
class_name ItemDatabase
extends Resource

@export var items: Array[ItemData] = []

func get_item(id: StringName) -> ItemData:
	for item in items:
		if item.id == id:
			return item
	return null
```

- Create instances with FileSystem > New Resource > ItemData, saved as `res://data/items/potion.tres`.
- Loaded Resources are **shared and cached**: changing `potion.max_stack` at runtime changes it for every user.
  For per-instance runtime state, keep it outside the Resource (an `ItemStack` with `item: ItemData` and
  `count: int`), or copy: `duplicate()` (shallow), `duplicate(true)` (nested arrays/dicts and internal
  subresources), `duplicate_deep(Resource.DEEP_DUPLICATE_ALL)` (4.5+, every subresource).
- `resource_local_to_scene = true` gives each scene instance its own copy (useful for materials, shapes).
- In saves, store `id`, not the Resource or its path.

### 3. Save game as versioned JSON with atomic writes

```gdscript
# res://autoload/save_manager.gd  - autoload "SaveManager"
extends Node

const SAVE_VERSION: int = 2
const SAVE_PATH: String = "user://save_1.json"

signal saved
signal loaded

func save_game(data: Dictionary) -> Error:
	data["version"] = SAVE_VERSION
	var text: String = JSON.stringify(JSON.from_native(data), "\t")
	return _write_atomic(SAVE_PATH, text)

func load_game() -> Dictionary:
	for path: String in [SAVE_PATH, SAVE_PATH + ".bak"]:
		if not FileAccess.file_exists(path):
			continue
		var text: String = FileAccess.get_file_as_string(path)
		var parsed: Variant = JSON.parse_string(text)
		if parsed is Dictionary:
			# from_native wraps a dictionary as {"type": "Dictionary", "args": [...]}; older saves may be plain JSON.
			var wrapped: bool = parsed.get("type") is String and parsed.get("args") is Array
			var data: Variant = JSON.to_native(parsed) if wrapped else parsed
			if data is Dictionary and not data.is_empty():
				return _migrate(data)
		push_warning("Save %s is corrupt, trying backup" % path)
	return {}

func _write_atomic(path: String, text: String) -> Error:
	var tmp: String = path + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		return FileAccess.get_open_error()
	f.store_string(text)
	f.close()                                         # flush before renaming
	var dir := DirAccess.open("user://")
	if dir.file_exists(path.get_file()):
		if dir.file_exists(path.get_file() + ".bak"):
			dir.remove(path.get_file() + ".bak")
		dir.rename(path.get_file(), path.get_file() + ".bak")   # keep the last good save
	var err: Error = dir.rename(tmp.get_file(), path.get_file())
	if err == OK:
		saved.emit()
	return err
```

Why: writing to a temp file and renaming means a crash mid-write never destroys the existing save, and the `.bak`
gives one fallback if the newest file is somehow bad.

What goes in `data` (sample shape, keep it plain):

```gdscript
func collect_save() -> Dictionary:
	var inventory: Array[Dictionary] = []
	for stack: ItemStack in %Player.inventory:
		inventory.append({"id": stack.item.id, "count": stack.count})
	return {
		"player": {"position": %Player.global_position, "health": %Player.health},
		"inventory": inventory,
		"flags": GameState.flags.duplicate(),     # e.g. {"met_elder": true}
		"level": get_tree().current_scene.scene_file_path,
	}
```

JSON notes:
- `JSON.from_native` / `to_native` (4.4+) keep `Vector2`, `Color` and other built-in types through the round trip.
  With plain `JSON.stringify`, a `Vector2` becomes the string `"(1, 2)"`.
- `from_native` / `to_native` also keep `int` as `int`. In plain JSON every number comes back as `float`: cast with
  `int(data["health"])` when loading.
- Leave `full_objects`/`allow_objects` false so no objects (and no scripts) can be created from a save file.

### 4. Migrate old saves

Bump `SAVE_VERSION` whenever the shape changes, and add one step per version. Never edit an old step.

```gdscript
func _migrate(data: Dictionary) -> Dictionary:
	var version: int = int(data.get("version", 1))
	if version > SAVE_VERSION:
		push_error("Save is from a newer game version (%d)" % version)
		return {}
	while version < SAVE_VERSION:
		match version:
			1:
				# v1 stored "hp" at top level; v2 nests player data
				data["player"] = {"health": data.get("hp", 100), "position": Vector2.ZERO}
				data.erase("hp")
		version += 1
	data["version"] = SAVE_VERSION
	return data
```

Keep a few real old save files in a test folder and load them in a test (see `godot-export-and-ci`).

### 5. Settings with ConfigFile

```gdscript
const SETTINGS_PATH: String = "user://settings.cfg"

func save_settings(master_db: float, fullscreen: bool) -> void:
	var cfg := ConfigFile.new()
	cfg.set_value("audio", "master_db", master_db)
	cfg.set_value("display", "fullscreen", fullscreen)
	cfg.save(SETTINGS_PATH)

func load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SETTINGS_PATH) != OK:
		return                                         # first run: keep defaults
	var db: float = cfg.get_value("audio", "master_db", 0.0)
	AudioServer.set_bus_volume_db(AudioServer.get_bus_index(&"Master"), db)
	var fs: bool = cfg.get_value("display", "fullscreen", false)
	DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if fs else DisplayServer.WINDOW_MODE_WINDOWED)
```

Always pass a default to `get_value` so new settings work with old files.

### 6. Binary saves

```gdscript
func save_binary(path: String, data: Dictionary) -> Error:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return FileAccess.get_open_error()
	f.store_var(data)            # full_objects defaults to false: objects are not stored
	return OK

func load_binary(path: String) -> Dictionary:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return {}
	var v: Variant = f.get_var()  # allow_objects defaults to false: safe
	return v if v is Dictionary else {}
```

Light tamper resistance: `FileAccess.open_encrypted_with_pass(path, mode, pass)`. The key ships in the game, so
this deters casual editing only.

### 7. Background loading with a loading screen

```gdscript
# loading_screen.gd
extends Control

@export var progress_bar: ProgressBar
var _path: String

func load_scene(path: String) -> void:
	_path = path
	var err := ResourceLoader.load_threaded_request(path)
	if err != OK:
		push_error("Cannot start loading %s (%s)" % [path, error_string(err)])
		return
	set_process(true)

func _ready() -> void:
	set_process(false)

func _process(_delta: float) -> void:
	var progress: Array = []
	match ResourceLoader.load_threaded_get_status(_path, progress):
		ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			progress_bar.value = progress[0] * 100.0
		ResourceLoader.THREAD_LOAD_LOADED:
			set_process(false)
			var scene := ResourceLoader.load_threaded_get(_path) as PackedScene
			get_tree().change_scene_to_packed(scene)
		ResourceLoader.THREAD_LOAD_FAILED, ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			set_process(false)
			push_error("Loading %s failed" % _path)
```

- Call `load_threaded_get` exactly once per request; it blocks if loading is not finished.
- Progress jumps in steps (per dependency), so smooth the bar with a Tween if it looks jerky.
- Preload small, frequently used assets; thread-load levels and large optional content.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Saving works in editor, fails in export | Writing to `res://` | Write to `user://` |
| Changing one enemy's stats changes all | Shared cached Resource | Keep runtime state outside, or `duplicate()` |
| Loaded health is `100.0` and int checks fail | Plain JSON numbers are floats | Cast on load: `int(...)` |
| Vector2 loads as a String | Plain `JSON.stringify` | `JSON.from_native` / `to_native` (4.4+) or store x/y |
| Save lost after crash during save | Writing directly over the file | Temp file + rename + `.bak` (step 3) |
| Old saves crash after update | No version field / migration | Version every save; migrate step by step |
| Downloaded save runs code | `.tres` save or `allow_objects = true` | JSON/ConfigFile/store_var with objects disabled |
| `FileAccess.open` returns null | Missing folder or permissions | `DirAccess.make_dir_recursive_absolute("user://saves")`; check `get_open_error()` |
| Game freezes when loading a level | Synchronous `load()` of a big scene | `load_threaded_request` + loading screen |
| Custom Resource fields empty after reload | Field not `@export`ed | Only exported (storage) properties are saved |

## Done when

- [ ] Authored data uses typed custom Resources with stable `id`s; runtime state is not written into shared Resources.
- [ ] Player data lives in `user://`, written atomically, with a `version` field and a migration path.
- [ ] Save files cannot instantiate objects or scripts when loaded.
- [ ] Save, quit, relaunch and load restores the same state; a corrupted save falls back to the backup or a fresh game.
- [ ] Big scenes load in the background with visible progress.
