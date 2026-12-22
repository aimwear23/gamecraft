# Engine notes for input and rebinding

Versions: Godot 4.3+, Unity Input System 1.8+, Unreal Engine 5.3+ (Enhanced Input), evergreen browsers.
Check the project's version and look up any API that does not compile; names below are stable but not frozen.

## Godot 4

**Actions and deadzone.** Define actions in Project Settings > Input Map. Each action has its own deadzone.
`Input.get_vector()` combines four actions into a 2D vector with a circular deadzone and rescaling, which is the
scaled radial deadzone from the playbook:

```gdscript
var move := Input.get_vector("move_left", "move_right", "move_up", "move_down")
# Optional 5th argument overrides the deadzone: Input.get_vector(..., 0.18)
```

**Rebinding one action for one device class.**

```gdscript
extends Button
@export var action: StringName = &"jump"
@export var device_class := "keyboard"   # "keyboard" or "gamepad"
var listening := false

func _pressed() -> void:
	listening = true
	text = "Press a key... (Esc to cancel)"

func _input(event: InputEvent) -> void:
	if not listening:
		return
	if event is InputEventKey and event.pressed and event.physical_keycode == KEY_ESCAPE:
		_stop()
	elif device_class == "keyboard" and event is InputEventKey and event.pressed and not event.echo:
		var key := InputEventKey.new()
		key.physical_keycode = event.physical_keycode   # store position, not character
		_replace(key)
	elif device_class == "gamepad" and event is InputEventJoypadButton and event.pressed:
		var b := InputEventJoypadButton.new()
		b.button_index = event.button_index
		b.device = -1                                  # match every pad
		_replace(b)
	elif device_class == "gamepad" and event is InputEventJoypadMotion and absf(event.axis_value) > 0.5:
		var m := InputEventJoypadMotion.new()
		m.axis = event.axis
		m.axis_value = signf(event.axis_value)
		m.device = -1
		_replace(m)
	else:
		return
	get_viewport().set_input_as_handled()

func _replace(new_event: InputEvent) -> void:
	for e in InputMap.action_get_events(action):
		var same_class := (e is InputEventKey or e is InputEventMouseButton) == (device_class == "keyboard")
		if same_class:
			InputMap.action_erase_event(action, e)
	InputMap.action_add_event(action, new_event)
	_stop()
	# Persist here (see storage below).

func _stop() -> void:
	listening = false
	text = _label()

func _label() -> String:
	for e in InputMap.action_get_events(action):
		if device_class == "keyboard" and e is InputEventKey:
			var k := DisplayServer.keyboard_get_keycode_from_physical(e.physical_keycode)
			return OS.get_keycode_string(k)          # label in the user's layout
		if device_class == "gamepad" and e is InputEventJoypadButton:
			return "Button %d" % e.button_index      # replace with a glyph lookup
		if device_class == "gamepad" and e is InputEventJoypadMotion:
			return "Axis %d%s" % [e.axis, "+" if e.axis_value > 0.0 else "-"]   # triggers and sticks
	return "-"
```

Conflict swap: before `_replace`, loop over the other actions in the same context and check
`InputMap.action_has_event(other, new_event)`; if found, give `other` this action's old event.

**Storage.** Serialise events to plain dictionaries and save them in the project's settings file
(`ConfigFile` at `user://settings.cfg` is the usual place):

```gdscript
func event_to_dict(e: InputEvent) -> Dictionary:
	if e is InputEventKey: return {"t": "key", "code": e.physical_keycode}
	if e is InputEventMouseButton: return {"t": "mouse", "i": e.button_index}
	if e is InputEventJoypadButton: return {"t": "btn", "i": e.button_index}
	if e is InputEventJoypadMotion: return {"t": "axis", "a": e.axis, "d": signf(e.axis_value)}
	return {}
```

**Last device.** In an autoload's `_input`, set gamepad on `InputEventJoypadButton` or on
`InputEventJoypadMotion` with `absf(axis_value) > 0.5`; keyboard on `InputEventKey` or `InputEventMouseButton`;
touch on `InputEventScreenTouch`. `Input.get_joy_name(device)` returns the pad name for picking a glyph set.

Load `godot-ui` for building the settings screen.

## Unity (Input System package)

**Deadzones.** Sticks get the Stick Deadzone processor by default with the project-wide values in
Project Settings > Input System Package (Default Deadzone Min 0.125, Max 0.925 out of the box). It is radial and
rescales. Raise Min in a settings menu by applying a processor override, or apply the playbook function to the raw
`Vector2` yourself and remove the processor.

**Interactive rebinding with save and load.**

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

public class RebindRow : MonoBehaviour
{
    [SerializeField] InputActionReference actionRef;
    [SerializeField] int bindingIndex;          // which binding of the action (keyboard or gamepad slot)
    InputActionRebindingExtensions.RebindingOperation op;

    public void StartRebind()
    {
        var action = actionRef.action;
        action.Disable();                       // must be disabled while rebinding
        op = action.PerformInteractiveRebinding(bindingIndex)
            .WithControlsExcluding("<Mouse>/position")
            .WithControlsExcluding("<Mouse>/delta")
            .WithCancelingThrough("<Keyboard>/escape")
            .OnMatchWaitForAnother(0.1f)        // avoids grabbing a stick that is mid-motion
            .OnComplete(_ => Finish())
            .OnCancel(_ => Finish())
            .Start();
    }

    void Finish()
    {
        op.Dispose();
        op = null;
        actionRef.action.Enable();
        var json = actionRef.action.actionMap.asset.SaveBindingOverridesAsJson(); // overrides only
        PlayerPrefs.SetString("bindings", json);
        PlayerPrefs.Save();
    }

    public string Label() => actionRef.action.GetBindingDisplayString(bindingIndex);
}
```

Load at startup with `asset.LoadBindingOverridesFromJson(PlayerPrefs.GetString("bindings", ""))` (skip when
empty). Reset one binding with `action.RemoveBindingOverride(bindingIndex)`, all with
`asset.RemoveAllBindingOverrides()`. Restrict a rebind to a device class with `.WithBindingGroup("Gamepad")` or by
choosing the binding index that belongs to that control scheme.

**Last device and glyphs.** With a `PlayerInput` component, subscribe to `playerInput.onControlsChanged` and read
`playerInput.currentControlScheme`. Pick the glyph set from the device type: `DualShockGamepad` (PlayStation),
`XInputController` (Xbox), `SwitchProControllerHID` (Nintendo), otherwise generic.

**Hold vs toggle.** Use a Press interaction for the button and implement toggle in code (the playbook function);
the Hold interaction is for "hold N seconds to trigger", a different thing.

Load `unity-input-system` and `unity-ui-toolkit` for the full setup and the rebinding screen.

## Unreal Engine 5 (Enhanced Input)

**Contexts.** One Input Mapping Context per context (gameplay, menu), added by priority:

```cpp
if (APlayerController* PC = Cast<APlayerController>(GetController()))
{
    if (auto* Subsystem = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
    {
        Subsystem->AddMappingContext(GameplayContext, /*Priority*/ 0);
    }
}

void AMyCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
    auto* EIC = CastChecked<UEnhancedInputComponent>(PlayerInputComponent);
    EIC->BindAction(JumpAction, ETriggerEvent::Started, this, &AMyCharacter::OnJump);
    EIC->BindAction(MoveAction, ETriggerEvent::Triggered, this, &AMyCharacter::OnMove);
}
```

**Deadzones.** Add the Dead Zone modifier to the stick mapping with Type = Radial (Axial and Unscaled Radial also
exist; Radial rescales). Defaults are Lower Threshold 0.2, Upper Threshold 1.0. The engine's input ini files also
define per-axis dead zones for gamepad sticks; check Project Settings > Input > Axis Config before stacking a second
dead zone on top.

**Remapping.** Enable Project Settings > Enhanced Input > User Settings, mark the actions player mappable (Player
Mappable Key Settings on the Input Action, with a unique name), register the mapping contexts with the user
settings, then remap with `UEnhancedInputUserSettings::MapPlayerKey` and persist with `SaveSettings()`. The API
moved between 5.1 and 5.3; check the engine version's headers (`EnhancedInputUserSettings.h`).

**Last device and glyphs.** CommonUI's `UCommonInputSubsystem` reports the current input type
(`GetCurrentInputType()`, `OnInputMethodChangedNative`) and its controller data assets map keys to glyph textures
per platform.

**Hold vs toggle.** Bind Started for toggle (flip a bool) and Started/Completed for hold; choose by a settings
flag.

Load `unreal-enhanced-input` and `unreal-ui-umg` for full setup.

## Web (DOM + Gamepad API)

```ts
const keysDown = new Set<string>();
addEventListener("keydown", (e) => {
  keysDown.add(e.code);                                  // physical key, e.g. "KeyW"
  if (["Space", "ArrowUp", "ArrowDown"].includes(e.code)) e.preventDefault(); // stop page scroll
});
addEventListener("keyup", (e) => keysDown.delete(e.code));
addEventListener("blur", () => keysDown.clear());        // no stuck keys after alt-tab

// Poll pads every frame; the Gamepad API has no button events.
function firstPad(): Gamepad | null {
  for (const p of navigator.getGamepads()) if (p && p.connected) return p;
  return null;
}
// With p.mapping === "standard": buttons[0] south, [1] east, [2] west, [3] north,
// [8] select/back, [9] start, [12-15] d-pad up/down/left/right; axes [0,1] left stick, [2,3] right stick.
```

- Browsers expose a pad only after the user presses a button on it while the page is open.
- `p.id` contains the vendor/product string; use it for the glyph set. Pads without `mapping === "standard"` need a
  per-device table or a generic "Button 7" label.
- Key labels for the user's layout: `navigator.keyboard.getLayoutMap()` exists only in Chromium browsers; fall back
  to a readable form of `e.code`.

Load `canvas-game-loop` for where polling sits in the frame.
