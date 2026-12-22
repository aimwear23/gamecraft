---
name: godot-signals
description: Wire Godot 4 nodes together with typed signals - declaring and emitting, connecting with Callables and bind, one-shot and deferred connections, an event-bus autoload, the signal-up/call-down rule, and await for timers, animations and custom signals. Use when "connect a signal in code", "how do nodes talk to each other", "signal not firing", "make a global event bus", "wait until the animation finishes", "await a timer", or porting connect("signal", self, "method") from Godot 3.
---

# Signals in Godot 4

Signals are Godot's observer pattern: a node announces that something happened and does not care who listens.
The one idea: **call down, signal up**. A parent may call methods on its children (it owns them); a child never
reaches up into its parent, it emits a signal and whoever owns it decides what to do.

## Check first

- Written for **Godot 4.4+** (syntax is the same from 4.0; `Tween.tween_await()` is 4.7+).
- Search for `connect("` with a string first argument and `self` as second: that is Godot 3 syntax and must be
  ported (see step 3).
- Check whether the project already has an event bus autoload (`[autoload]` in `project.godot`, often `Events`,
  `EventBus` or `Signals`) before creating one.
- Check how existing code connects: in the editor (green connection icon in the Node dock, stored as
  `[connection]` lines in `.tscn`) or in `_ready()`. Match the project; never connect the same pair both ways.

## Playbook

### 1. Declare and emit typed signals

```gdscript
class_name Health
extends Node

signal health_changed(current: int, maximum: int)
signal died

@export var max_health: int = 10
var current: int

func _ready() -> void:
	current = max_health

func damage(amount: int) -> void:
	if current <= 0:
		return
	current = maxi(current - amount, 0)
	health_changed.emit(current, max_health)
	if current == 0:
		died.emit()
```

- Name signals in the past tense for events (`died`, `item_picked_up`) and `_requested` for asks
  (`pause_requested`).
- Parameter types document the signal and drive the editor's generated handler; they are not checked when you
  emit, so emit exactly what you declared.
- Emit after state is updated, so listeners read consistent data.

### 2. Connect with Callables

```gdscript
@onready var _health: Health = %Health
@onready var _bar: ProgressBar = %HealthBar

func _ready() -> void:
	_health.health_changed.connect(_on_health_changed)
	_health.died.connect(_on_died, CONNECT_ONE_SHOT)       # disconnects itself after the first emit
	%RetryButton.pressed.connect(get_tree().reload_current_scene)

func _on_health_changed(current: int, maximum: int) -> void:
	_bar.max_value = maximum
	_bar.value = current

func _on_died() -> void:
	%GameOver.show()
```

Extra arguments with `bind` (appended after the signal's own arguments):

```gdscript
for child in %Slots.get_children():
	var slot := child as InventorySlot
	slot.clicked.connect(_on_slot_clicked.bind(slot.index))

func _on_slot_clicked(button: int, index: int) -> void:   # signal arg first, bound arg last
	pass
```

Lambdas for tiny handlers; store them if you must disconnect later:

```gdscript
var _on_timeout := func() -> void: %Label.text = "Time!"

func _ready() -> void:
	$Timer.timeout.connect(_on_timeout)

func _exit_tree() -> void:
	if $Timer.timeout.is_connected(_on_timeout):
		$Timer.timeout.disconnect(_on_timeout)
```

Flags (combine with `|`):

| Flag | Use |
|---|---|
| `CONNECT_ONE_SHOT` | Fire once, then auto-disconnect |
| `CONNECT_DEFERRED` | Run the handler at idle time (end of frame); use when the handler frees or adds physics nodes |
| `CONNECT_REFERENCE_COUNTED` | Allow the same pair to be connected several times; needs the same number of disconnects |

Connecting the same signal to the same Callable twice errors ("already connected"); guard with `is_connected`
if code paths can repeat. Connections to a freed object are removed automatically; lambdas that capture a freed
node are not safe, so prefer bound methods.

### 3. Port Godot 3 connections

| Godot 3 | Godot 4 |
|---|---|
| `$Button.connect("pressed", self, "_on_pressed")` | `$Button.pressed.connect(_on_pressed)` |
| `connect("hit", self, "_on_hit", [5])` | `hit.connect(_on_hit.bind(5))` |
| `emit_signal("died")` | `died.emit()` |
| `yield($Anim, "animation_finished")` | `await $Anim.animation_finished` |
| `disconnect("pressed", self, "_on_pressed")` | `pressed.disconnect(_on_pressed)` |

### 4. Signal up, call down

```
Level (owns everything below, wires them together)
├── Player      emits: died, coins_changed(total)
├── HUD         method: set_coins(total), show_game_over()
└── Door        method: open()
```

```gdscript
# level.gd - the common parent connects siblings
func _ready() -> void:
	%Player.coins_changed.connect(%HUD.set_coins)
	%Player.died.connect(%HUD.show_game_over)
	%Switch.toggled_on.connect(%Door.open)
```

Player and HUD never reference each other, so either can be tested or replaced alone. Use this before reaching
for a global bus.

### 5. Event bus for cross-scene events

When emitter and listener live in unrelated scenes (an enemy in the level and an achievement tracker in an
autoload), use one autoload that only declares signals.

```gdscript
# res://autoload/events.gd  - registered as autoload "Events"
extends Node

@warning_ignore_start("unused_signal")   # signals are emitted from other scripts
signal enemy_killed(enemy_type: StringName, at: Vector2)
signal coins_collected(amount: int)
signal level_completed(level_id: StringName)
@warning_ignore_restore("unused_signal")
```

```gdscript
# enemy.gd
func _die() -> void:
	Events.enemy_killed.emit(&"slime", global_position)
	queue_free()

# achievements.gd (another autoload or a UI scene)
func _ready() -> void:
	Events.enemy_killed.connect(_on_enemy_killed)
```

Keep the bus small: only events many unrelated systems care about. Parent-child and sibling wiring still goes
through the owning scene (step 4). Disconnect in `_exit_tree()` for listeners that are not freed with their scene
(e.g. a listener that is itself an autoload is fine; a node that is removed and kept for reuse is not).

### 6. await

`await` pauses the function and resumes it when the signal fires; the caller continues immediately (the function
becomes a coroutine).

```gdscript
func play_death() -> void:
	set_physics_process(false)
	_anim.play(&"die")
	await _anim.animation_finished                  # AnimationPlayer / AnimationTree (AnimationMixer)
	await get_tree().create_timer(0.5).timeout      # simple delay; keeps running while the tree is paused
	queue_free()

func flash() -> void:
	var tween := create_tween()
	tween.tween_property(self, "modulate", Color.RED, 0.05)
	tween.tween_property(self, "modulate", Color.WHITE, 0.15)
	await tween.finished
```

- A signal with one argument returns that value: `var anim_name: StringName = await _anim.animation_finished`.
  With several arguments `await` returns an `Array`.
- To wait for the result of a coroutine, the caller must also `await` it: `await play_death()`.
- `create_timer(time, process_always := true, process_in_physics := false, ignore_time_scale := false)`: pass
  `false` as the second argument so the timer stops while the tree is paused.
- If the node is freed while awaiting, the function never resumes. Do not put cleanup after an `await` that
  might never return; check `is_instance_valid(self)` / `is_inside_tree()` after long waits.
- 4.7+: `tween.tween_await(some_signal)` pauses a tween sequence until a signal fires.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Handler never runs | Connected after the signal already fired (e.g. in a sibling's `_ready` order) | Connect in the common parent's `_ready`, or emit later / deferred |
| Handler runs twice | Connected in both the editor and code | Remove one; check the Node dock for green connection icons |
| `Signal 'x' is already connected` error | `connect` called again on re-entry | Guard with `is_connected` or connect once in `_ready` |
| Wrong argument order in handler | `bind()` args go after the signal's args | Put bound params last in the handler signature |
| `Method expected N arguments` | Handler signature does not match the signal | Match the declared parameters (add defaults or `_unused` params) |
| `unused_signal` warnings on the event bus | Signals emitted only from other scripts | `@warning_ignore_start("unused_signal")` around them |
| Coroutine code after `await` never runs | Node freed or timer/tween killed before the signal | Check validity; avoid awaiting on objects that may be freed |
| "Can't change this state while flushing queries" in a handler | Handler of a physics signal adds/removes physics nodes | Connect with `CONNECT_DEFERRED` or use `call_deferred` |
| Godot 3 `connect("sig", self, "m")` fails | Old API | Use `sig.connect(m)` |

## Done when

- [ ] No child script references its parent or siblings directly; it emits signals instead.
- [ ] Every signal is declared with typed parameters and emitted with `.emit(...)`.
- [ ] Each connection exists in one place only (code or editor), and handler signatures match.
- [ ] Event bus (if any) holds only cross-scene events and has the `unused_signal` warning silenced.
- [ ] Coroutines that use `await` are safe if the node is freed mid-wait, and callers `await` them when they need
      the result.
