# Minimal headless GDScript test runner (Godot 4.4+)

Two files, no addon. Tests are plain scripts named `test_*.gd` in `res://tests/` with methods named `test_*`.
Each test method runs on a fresh instance. The runner exits with code 0 when all pass and 1 otherwise, so CI
fails on a broken test.

Limits: tests are synchronous (no `await`), and the runner script itself is compiled before autoloads exist,
so do not reference autoload globals by name in the runner. Test pure logic (damage formulas, inventory,
save migration, pathing helpers) here; use GUT or gdUnit4 for scene and signal-heavy tests.

## res://tests/test_case.gd

```gdscript
extends RefCounted
## Base class for tests. Extend it by path so it works without the global class cache:
##     extends "res://tests/test_case.gd"

var failures: PackedStringArray = []

func check(condition: bool, message: String = "check failed") -> void:
	if not condition:
		failures.append(message)

func check_eq(actual: Variant, expected: Variant, message: String = "") -> void:
	if typeof(actual) != typeof(expected) or actual != expected:
		failures.append("%sexpected %s (%s), got %s (%s)" % [
			message + ": " if message else "",
			var_to_str(expected), type_string(typeof(expected)),
			var_to_str(actual), type_string(typeof(actual))])

func check_almost(actual: float, expected: float, tolerance: float = 0.0001, message: String = "") -> void:
	if absf(actual - expected) > tolerance:
		failures.append("%sexpected %f +- %f, got %f" % [message + ": " if message else "", expected, tolerance, actual])

## Optional hooks
func before_each() -> void:
	pass

func after_each() -> void:
	pass
```

`check_eq` compares types too, so `100` vs `100.0` (a common JSON loading bug) fails loudly. Use `check_almost`
for floats.

## res://tests/run_tests.gd

```gdscript
extends SceneTree
## Usage: godot --headless --path . --script res://tests/run_tests.gd [-- --filter=name_part]

const TEST_DIR: String = "res://tests"

func _initialize() -> void:
	var filter: String = ""
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--filter="):
			filter = arg.trim_prefix("--filter=")

	var total: int = 0
	var failed: int = 0
	var files: PackedStringArray = DirAccess.get_files_at(TEST_DIR)
	files.sort()
	for file in files:
		if not (file.begins_with("test_") and file.ends_with(".gd")) or file == "test_case.gd":
			continue
		var path: String = TEST_DIR.path_join(file)
		var script := load(path) as GDScript
		if script == null or not script.can_instantiate():
			print("FAIL  %s: script did not load (parse error?)" % path)
			failed += 1
			total += 1
			continue
		for method in script.get_script_method_list():
			var name: String = method["name"]
			if not name.begins_with("test_"):
				continue
			if filter and not (file + "::" + name).contains(filter):
				continue
			total += 1
			var suite: Object = script.new()
			suite.call("before_each")
			suite.call(name)
			suite.call("after_each")
			var problems: PackedStringArray = suite.get("failures")
			if problems.is_empty():
				print("ok    %s::%s" % [file, name])
			else:
				failed += 1
				print("FAIL  %s::%s" % [file, name])
				for p in problems:
					print("        " + p)
			if suite is Node:
				(suite as Node).free()

	print("\n%d test(s), %d failed" % [total, failed])
	quit(1 if failed > 0 or total == 0 else 0)
```

`total == 0` counts as failure so a misnamed folder does not pass silently. A runtime error inside a test
(null access, wrong type) prints an error and returns from that method; its earlier checks still count, so also
assert the final state you expect.

## Example test: res://tests/test_save_migration.gd

```gdscript
extends "res://tests/test_case.gd"

const SaveManagerScript: GDScript = preload("res://autoload/save_manager.gd")   # sample path

func test_v1_save_is_migrated() -> void:
	var manager: Node = SaveManagerScript.new()
	var old: Dictionary = {"version": 1, "hp": 42}
	var migrated: Dictionary = manager.call("_migrate", old)
	check_eq(migrated.get("version"), 2, "version")
	check(migrated.has("player"), "player section created")
	check_eq(int(migrated["player"]["health"]), 42, "health carried over")
	manager.free()
```

Load the autoload's script directly (as above) instead of using the autoload instance, so the test does not depend
on the running game state.

## Running

```bash
godot --headless --path . --import          # once per fresh clone
godot --headless --path . --script res://tests/run_tests.gd
godot --headless --path . --script res://tests/run_tests.gd -- --filter=migration
echo $?                                      # 0 = all passed
```

Exclude `tests/*` in every export preset's exclude filter.
