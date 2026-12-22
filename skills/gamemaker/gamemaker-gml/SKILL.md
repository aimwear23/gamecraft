---
name: gamemaker-gml
description: Write modern GameMaker (2024+ releases) GML that is clean and frame-rate safe - objects and event order, structs and constructors, methods and scope, instance vs object references, rooms, sequences, time sources, delta_time movement, saving with JSON, and safe editing of .yyp/.yy project files from outside the IDE. Use when someone says "GameMaker code", "GML", "how do structs/constructors work in GameMaker", "obj_enemy.hp changed every enemy", "movement speed depends on FPS", "play a sequence from code", "room_goto", "with/other", or asks you to add objects or events by editing project files.
---

# GameMaker GML

Modern GML is two languages layered together: the classic **object/event** model (instances with Create, Step and
Draw events placed in rooms) and a modern **struct/function** model (constructors, methods, closures, arrays). Use
objects for things that live in a room and need events or collisions; use structs for data and logic (stats,
inventories, state machines, save data). Keep each event short and call functions from scripts.

## Check first

- Written for **GameMaker 2024.x and later** (Monthly and LTS 2024+). Checks: structs, constructors, `static`,
  `method()`, `new`, `is_instanceof`, `struct_*` and `array_*` higher-order functions, string templates `$"..."`,
  `instance_create_layer` with a variable struct. On 2.3-2022 most code works; replace `is_instanceof` with
  `instanceof(s) == "Name"` and `struct_get`/`struct_set` with `variable_struct_get`/`variable_struct_set`.
  On 1.4/2.2 (no structs or functions in scripts) this skill does not apply.
- Find the project file `<Name>.yyp`, the `IDEVersion` in its `MetaData`, and the folder layout (`objects/`,
  `scripts/`, `rooms/`, `sequences/`, `sprites/`). Match naming prefixes already used (`obj_`, `spr_`, `rm_`, `scr_`,
  `seq_`, `snd_` are common).
- Game speed: *Game Options > Main > Game frames per second* (`game_get_speed(gamespeed_fps)`). Decide with the user
  whether movement is per-frame (simple, fixed speed) or delta-time based (step 6).
- Is the GameMaker IDE open on this project? Close it before editing project files from outside (step 9).

## Playbook

### 1. Event order you can rely on

Per step: **Begin Step -> (alarms) -> Step -> (collisions, built-in motion) -> End Step -> Draw Begin -> Draw ->
Draw End -> Draw GUI Begin -> Draw GUI -> Draw GUI End**. Order between instances in the same event is not guaranteed;
if A must update before B, use Begin Step/End Step or have a manager object call both in order.

On room start, for each placed instance: **Create event, then its instance creation code**; then the room creation
code; then **Room Start** events. `Game Start` runs in the first room only. Use **Clean Up** (not Destroy) to free
resources - it runs on destroy, room end (non-persistent) and game end.

Rules: logic in Step, drawing only in Draw events (drawing in Step does nothing visible), HUD in Draw GUI (screen
coordinates, unaffected by camera). If an object has a Draw event, call `draw_self()` or the sprite disappears.

### 2. Instances, objects and scope

```gml
// obj_enemy.hp = 0;            // WRONG for one enemy: with an object index this targets every instance
var _target = instance_nearest(x, y, obj_enemy);   // an instance id
if (instance_exists(_target)) {
    _target.hp -= 10;            // one specific instance
}

with (obj_enemy) {               // run code as each instance: self = that enemy, other = the caller
    if (point_distance(x, y, other.x, other.y) < 64) {
        hp -= other.damage;
    }
}
```

- Reading `obj_enemy.hp` reads the *first* instance found - almost never what you want. Store instance ids.
- `noone` means "no instance"; always `instance_exists(id)` before using a stored id (it may be destroyed).
- Instance variables are declared in Create (or the *Variable Definitions* panel); `var` makes a local that dies at
  the end of the event/function; `global.name` for globals (keep few); `#macro NAME value` for constants.
- Pass values at creation without a second step - the struct's variables are set **before** the Create event runs:

```gml
var _bullet = instance_create_layer(x, y, "Instances", obj_bullet, {
    move_dir: image_angle,
    move_speed: 480,        // pixels per second (starting value)
    owner: id,
});
```

### 3. Structs and constructors

```gml
// scripts/scr_stats/scr_stats.gml
function Stats(_max_hp, _attack) constructor {
    max_hp = _max_hp;
    hp = _max_hp;
    attack = _attack;
    damage_scale = 1;                 // multiplier on incoming damage

    static take_damage = function(_amount) {
        hp = max(0, hp - max(0, _amount * damage_scale));
        return hp <= 0;               // true when dead
    };
    static heal = function(_amount) {
        hp = min(max_hp, hp + _amount);
    };
}

// Inheritance: the parent constructor runs first, then the child body.
function BossStats(_max_hp, _attack, _phases) : Stats(_max_hp, _attack) constructor {
    phases = _phases;
    damage_scale = 0.5;               // sample rule: bosses take half damage
}

// obj_enemy Create:
stats = new Stats(30, 5);
// later:
if (stats.take_damage(other.stats.attack)) instance_destroy();
if (is_instanceof(stats, Stats)) { /* true for Stats and BossStats */ }
```

- Put methods behind `static` so they are created once per constructor, not once per struct.
- Prefer data (fields like `damage_scale`) over overriding methods and calling the parent version; parent-method
  calls from an override are easy to get wrong in GML.
- Structs, arrays and methods are garbage collected. `ds_*` structures, surfaces, buffers, particle systems, time
  sources and sequences instances are not: destroy them in Clean Up.
- Prefer arrays and structs over `ds_list`/`ds_map` in new code (`array_push`, `array_delete`, `struct_exists`,
  `struct_get_names`, `array_foreach`, `array_filter`, `array_map`, `array_sort`).

### 4. Methods and binding

A function declared inside an event or constructor becomes a method bound to that instance/struct. A function from
a script file is unbound and runs in the caller's scope.

```gml
// obj_button Create:
on_click = function() { show_debug_message($"clicked {id}"); };   // bound to this button

// Rebinding explicitly:
var _f = method(other, scr_some_function);   // _f runs with self = other

// Callbacks capture nothing automatically: pass data via a bound struct.
var _ctx = { bonus: 5 };
var _add_bonus = method(_ctx, function(_v) { return _v + bonus; });
var _boosted = array_map([1, 2, 3], _add_bonus);    // [6, 7, 8]
```

Local `var`s are **not** captured by nested functions - use a bound struct as above (or `static`/instance vars).

### 5. Rooms

`room_goto(rm_level_2)`, `room_restart()`, `room_goto_next()`. Instances are destroyed on room change unless their
object (or the instance) is **persistent**; use one persistent `obj_game` controller (created in the first room) for
global state, music and save/load, and make sure only one exists (`if (instance_number(obj_game) > 1) instance_destroy();`
in its Create). A persistent room keeps its state when you leave and return - useful for hubs, memory-heavy otherwise.

### 6. Frame-rate independent movement

`delta_time` is microseconds since the previous step.

```gml
// obj_player Step
var _dt = min(delta_time / 1000000, 1 / 15);   // seconds; cap so a hitch does not teleport the player
var _input_x = keyboard_check(vk_right) - keyboard_check(vk_left);
var _input_y = keyboard_check(vk_down) - keyboard_check(vk_up);
var _len = point_distance(0, 0, _input_x, _input_y);
if (_len > 0) { _input_x /= _len; _input_y /= _len; }   // no faster diagonals

var _speed = 240;                                       // pixels per second (starting value)
move_and_collide(_input_x * _speed * _dt, _input_y * _speed * _dt, obj_wall);
```

Built-in per-step systems ignore `delta_time`: `speed`/`hspeed`/`gravity`, `alarm[]`, `image_speed` with
frames-per-game-frame sprites, and path speed. Either keep the game frame-based (fixed `game_set_speed(60,
gamespeed_fps)`, per-frame values, simplest and fine for most 2D games), or go delta-time everywhere and replace
alarms with time sources. Do not mix both for the same object.

### 7. Timers: alarms vs time sources

```gml
// One-shot after 2 seconds, independent of game speed changes:
spawn_timer = time_source_create(time_source_game, 2, time_source_units_seconds, function() {
    instance_create_layer(x, y, "Instances", obj_enemy);
}, [], 1);
time_source_start(spawn_timer);

// Clean Up event:
if (time_source_exists(spawn_timer)) time_source_destroy(spawn_timer);
```

Alarms count game steps (`alarm[0] = game_get_speed(gamespeed_fps) * 2;` for about two seconds at a fixed game
speed) and are fine for frame-based games. Pause every game-parented timer at once with
`time_source_pause(time_source_game)` and resume with `time_source_resume(time_source_game)`.

### 8. Sequences from code

```gml
// Play a sequence asset on a layer and remove it when done.
fx = layer_sequence_create("Effects", x, y, seq_explosion);   // returns an element id
layer_sequence_play(fx);

// Step:
if (fx != -1 && layer_sequence_exists("Effects", fx) && layer_sequence_is_finished(fx)) {
    layer_sequence_destroy(fx);
    fx = -1;
}
```

Sequences can send *Broadcast Messages* from their timeline; objects receive them in the **Broadcast Message**
event, reading `event_data[? "message"]`. Use that to trigger gameplay (spawn, shake) at exact animation frames.

### 9. Editing project files from outside the IDE

The `.yyp` and `.yy` files are JSON-like text (GameMaker writes trailing commas, so strict JSON parsers reject them).
Code lives in plain `.gml` files: `scripts/<name>/<name>.gml` and `objects/<obj>/<Event>_<n>.gml`.

Safe without the IDE:
- Editing the contents of existing `.gml` files.
- Small value edits in an existing `.yy` (a sprite name reference, a property value), keeping the file's formatting.

Risky - prefer the IDE, or follow the checklist in [references/project-files.md](references/project-files.md):
- Adding resources (needs a folder, a `.yy`, and an entry in the `.yyp` `resources` list).
- Adding events (needs an `eventList` entry in the object `.yy`; a `.gml` file with no entry is silently ignored).
- Renaming resources (names appear in many files).

Close the IDE first (it caches the project and may overwrite external edits), keep the project under git, and run
the checker after every external edit:

```
python3 scripts/yyp_check.py path/to/MyGame.yyp
```

It parses the `.yyp` and every `.yy` it references, reports missing files, broken resource references, duplicate
names, object events whose `.gml` is missing, and `.gml` files no event points to.

### 10. Saving data as JSON

```gml
function save_game(_path, _data) {
    var _json = json_stringify(_data);
    var _buf = buffer_create(string_byte_length(_json) + 1, buffer_fixed, 1);
    buffer_write(_buf, buffer_string, _json);
    buffer_save(_buf, _path);
    buffer_delete(_buf);
}

function load_game(_path) {
    if (!file_exists(_path)) return undefined;
    var _buf = buffer_load(_path);
    var _json = buffer_read(_buf, buffer_string);
    buffer_delete(_buf);
    try { return json_parse(_json); } catch (_e) { return undefined; }   // corrupted file
}
```

Save a plain struct (`{ version: 1, level: room_get_name(room), coins: global.coins }`), not instances. Include a
`version` and upgrade old saves on load. Files go to the sandboxed save area (`game_save_id`).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Every enemy changed at once | Assigned through the object index (`obj_enemy.hp`) | Use an instance id or `with` deliberately |
| Sprite vanished after adding Draw event | Draw event replaces default drawing | `draw_self()` |
| Speed differs on 144 Hz / slow PCs | Per-frame movement with variable frame rate, or mixed models | Fixed game speed, or delta-time everywhere with a cap |
| Nested function cannot see a `var` | Locals are not captured | Bind a struct with `method()` |
| Memory grows over time | `ds_*`, surfaces, time sources not destroyed | Free in Clean Up |
| Two game controllers after returning to first room | Persistent object placed in a room that is revisited | Create once or destroy duplicates in Create |
| New event code never runs | `.gml` added without `eventList` entry | Add the event in the IDE (or the `.yy` entry) and run `yyp_check.py` |
| IDE reverted my external edits | Edited while IDE had project open | Close the IDE before editing project files |
| `json_parse` crash on load | Corrupted/partial save | `try/catch`, versioned saves, write to temp then rename if needed |

## Done when

- [ ] Logic is in Step/Begin/End Step, drawing in Draw/Draw GUI, and resources are freed in Clean Up.
- [ ] No object-index assignments meant for one instance; stored instance ids are checked with `instance_exists`.
- [ ] Data/logic types are constructors with `static` methods; nothing leaks `ds_*` or time sources.
- [ ] Movement uses one model (fixed frame rate or capped delta time) consistently.
- [ ] After any external project-file edit, `yyp_check.py` reports no errors and the project opens and runs in the IDE.
