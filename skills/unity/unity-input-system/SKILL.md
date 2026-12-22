---
name: unity-input-system
description: Sets up Unity's Input System package properly - Input Actions asset, action maps, generated C# class or PlayerInput, rebinding UI with saved overrides, and local multiplayer device pairing. Use when adding controls, "migrate from Input.GetAxis", "new input system not working", "rebind keys", "save key bindings", "gamepad support", "split screen / couch co-op", or "PlayerInput vs generated class".
---

# Unity Input System

Input should be described as **actions** ("Move", "Jump") with bindings per device, never as hard-coded keys in
gameplay scripts. The Input System does this through an `.inputactions` asset; gameplay code reads actions, the
asset maps devices, and players can override bindings at runtime with overrides saved as a JSON string.

## Check first

- Written for **Input System 1.11+ on Unity 6** (`com.unity.inputsystem` in `Packages/manifest.json`). 2022.3 LTS
  uses 1.7-1.8; everything here works there except project-wide actions (`InputSystem.actions`, added in 1.8).
- **Project Settings > Player > Active Input Handling**: `Input System Package (New)` or `Both`. If set to `Both`
  only temporarily during migration, plan to remove old `Input.GetAxis` calls; mixing them doubles the work.
- Is there already an actions asset? Unity 6 templates ship `Assets/InputSystem_Actions.inputactions` with `Player`
  and `UI` maps and may register it as project-wide actions (Project Settings > Input System Package). Reuse it rather
  than creating a second one.
- Is there an EventSystem? Its module must be **InputSystemUIInputModule**, not StandaloneInputModule (the old one
  throws `InvalidOperationException` when old input is disabled).
- Single player or local multiplayer? That decides between the generated class (single) and PlayerInput (multi).

## Playbook

### 1. Design the actions asset

Starting layout (sample names, adjust to the game):

| Map | Actions (type) | Bindings |
|---|---|---|
| `Player` | `Move` (Value, Vector2), `Look` (Value, Vector2), `Jump` (Button), `Attack` (Button), `Interact` (Button, Hold interaction), `Pause` (Button) | WASD composite + left stick; mouse delta + right stick; Space + buttonSouth... |
| `UI` | `Navigate`, `Submit`, `Cancel`, `Point`, `Click` | Required by InputSystemUIInputModule |

- **Value** actions report continuous state (sticks); **Button** actions give press/release; use **Pass Through** only
  when you need every device's input with no conflict resolution.
- Add **control schemes** (`Keyboard&Mouse`, `Gamepad`) and tick each binding's scheme. Without schemes, PlayerInput
  cannot auto-switch or pair devices.
- Put processors (dead zone, invert, scale) on bindings in the asset, not in code. Starting values: stick dead zone
  min 0.125, max 0.925 (the package defaults).
- One action map per context (gameplay, UI, vehicle). Switch maps instead of adding `if (inMenu) return;` everywhere.

### 2. Single player: generated C# class

Select the asset, tick **Generate C# Class** in the Inspector, Apply. This gives typed access and compile errors
when an action is renamed.

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

public class PlayerInputReader : MonoBehaviour
{
    private GameControls controls;          // generated from GameControls.inputactions
    public Vector2 Move { get; private set; }
    public event System.Action JumpPressed;

    private void Awake() => controls = new GameControls();

    private void OnEnable()
    {
        controls.Player.Jump.performed += OnJump;
        controls.Player.Enable();
    }

    private void OnDisable()
    {
        controls.Player.Jump.performed -= OnJump;
        controls.Player.Disable();
    }

    private void OnDestroy() => controls.Dispose();

    private void Update() => Move = controls.Player.Move.ReadValue<Vector2>();

    private void OnJump(InputAction.CallbackContext ctx) => JumpPressed?.Invoke();
}
```

- Poll continuous values (`ReadValue`) in `Update`; use callbacks or `WasPressedThisFrame()` for one-shot buttons.
  `controls.Player.Jump.WasPressedThisFrame()` is fine in Update and avoids callback bookkeeping.
- Physics code reads the cached `Move` in `FixedUpdate`. A button pressed and released between two fixed steps is
  lost if read there: latch it (`jumpQueued = true` in the callback, consume in FixedUpdate).
- Each `new GameControls()` creates **its own copy** of the asset. Rebinding overrides applied to one instance do not
  affect another - keep one instance (a service or a ScriptableObject reader) and share it.

Project-wide alternative (1.8+), no generated class: `InputAction jump = InputSystem.actions.FindAction("Player/Jump");`
Look the action up once in `Awake`, never per frame. Project-wide actions are enabled automatically.

### 3. Local multiplayer: PlayerInput + PlayerInputManager

1. Player prefab with a **PlayerInput** component: Actions = your asset, Default Map = `Player`,
   Behavior = **Invoke C# Events** (or Invoke Unity Events; avoid Send/Broadcast Messages - string-based, slow).
2. Scene object with **PlayerInputManager**: Player Prefab = that prefab, Join Behavior = *Join Players When Button
   Is Pressed*, Max Player Count = 4 (sample value), enable Split-Screen if needed.
3. Read input per player:

```csharp
[RequireComponent(typeof(PlayerInput))]
public class CoopPlayer : MonoBehaviour
{
    private PlayerInput playerInput;
    private InputAction move, jump;

    private void Awake()
    {
        playerInput = GetComponent<PlayerInput>();
        move = playerInput.actions["Move"];   // this player's own copy of the actions
        jump = playerInput.actions["Jump"];
    }

    private void Update()
    {
        Vector2 m = move.ReadValue<Vector2>();
        if (jump.WasPressedThisFrame()) { /* jump */ }
    }
}
```

- PlayerInput duplicates the asset per player and pairs devices automatically; `playerInput.playerIndex` and
  `playerInput.devices` say who is who.
- Joining from a lobby with explicit devices:
  `PlayerInput.Instantiate(prefab, controlScheme: "Gamepad", pairWithDevice: Gamepad.all[1]);`
- Two keyboard players on one keyboard need two control schemes (`KeyboardLeft`, `KeyboardRight`) both requiring
  `<Keyboard>`, and manual instantiation with `controlScheme` + `pairWithDevice: Keyboard.current`.
- Listen to `PlayerInputManager.onPlayerJoined` / `onPlayerLeft` and `PlayerInput.onDeviceLost` to show a
  "reconnect controller" prompt.
- Switch a player's map with `playerInput.SwitchCurrentActionMap("UI")`.

### 4. Rebinding UI with saved overrides

Rebinding writes **overrides** on top of the asset; the asset itself never changes. Save overrides as JSON.

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

public class RebindButton : MonoBehaviour
{
    [SerializeField] private InputActionReference action;   // e.g. Player/Jump
    [SerializeField] private int bindingIndex;              // which binding of the action to change
    [SerializeField] private TMPro.TMP_Text label;

    private InputActionRebindingExtensions.RebindingOperation op;

    private void OnEnable() => Refresh();

    public void StartRebind()
    {
        InputAction a = action.action;
        a.Disable();                                         // required: cannot rebind an enabled action
        op = a.PerformInteractiveRebinding(bindingIndex)
            .WithControlsExcluding("<Mouse>/position")
            .WithControlsExcluding("<Mouse>/delta")
            .WithCancelingThrough("<Keyboard>/escape")
            .OnMatchWaitForAnother(0.1f)                     // avoids grabbing the first noisy axis
            .OnComplete(_ => Finish(a))
            .OnCancel(_ => Finish(a))
            .Start();
        label.text = "Press a key...";
    }

    private void Finish(InputAction a)
    {
        op.Dispose();                                        // operations hold native memory
        op = null;
        a.Enable();
        Refresh();
        BindingStore.Save(a.actionMap.asset);
    }

    private void Refresh() => label.text = action.action.GetBindingDisplayString(bindingIndex);

    private void OnDisable() { op?.Cancel(); }
}

public static class BindingStore
{
    private const string Key = "input_overrides_v1";

    public static void Save(InputActionAsset asset) =>
        PlayerPrefs.SetString(Key, asset.SaveBindingOverridesAsJson());

    public static void Load(InputActionAsset asset)
    {
        string json = PlayerPrefs.GetString(Key, string.Empty);
        if (!string.IsNullOrEmpty(json)) asset.LoadBindingOverridesFromJson(json);
    }

    public static void ResetAll(InputActionAsset asset)
    {
        asset.RemoveAllBindingOverrides();
        PlayerPrefs.DeleteKey(Key);
    }
}
```

- `op?.Cancel()` is safe here because `op` is a plain C# object, not a `UnityEngine.Object`.
- Call `BindingStore.Load(asset)` at startup **before** gameplay reads actions, on the same asset instance gameplay
  uses (`controls.asset`, `playerInput.actions`, or `InputSystem.actions`).
- Composite bindings (WASD): the composite itself is index N, its parts are N+1.. Rebind the parts; find them with
  `a.bindings[i].isPartOfComposite`. Rebinding the composite index does nothing useful.
- Gamepad vs keyboard: give each scheme its own binding index and only rebind the one for the active scheme:
  `a.GetBindingIndex(InputBinding.MaskByGroup("Gamepad"))`.
- Duplicate check: after `OnComplete`, compare `a.bindings[bindingIndex].effectivePath` with other actions in the map;
  if taken, swap or call `a.RemoveBindingOverride(bindingIndex)` and tell the player.
- The Input System package ships a **Rebinding UI** sample (Package Manager > Input System > Samples) with prefabs if
  the project wants a ready-made screen.
- Prefix the save key with a version (`_v1`) so a future asset change can discard stale overrides.

### 5. Show the right button prompts

`action.GetBindingDisplayString(InputBinding.MaskByGroup(playerInput.currentControlScheme))` returns "Space" or "A"
for the active scheme. Re-run it on `PlayerInput.onControlsChanged` to swap icons when the player picks up a pad.

### 6. Migration from the old Input Manager

| Old | New |
|---|---|
| `Input.GetAxis("Horizontal")` | `move.ReadValue<Vector2>().x` |
| `Input.GetButtonDown("Jump")` | `jump.WasPressedThisFrame()` |
| `Input.GetKey(KeyCode.Space)` | `Keyboard.current.spaceKey.isPressed` (debug only; prefer actions) |
| `Input.mousePosition` | `Mouse.current.position.ReadValue()` or a `Point` action |
| `Input.GetTouch(0)` | `Touchscreen.current.primaryTouch` or EnhancedTouch API |

`Keyboard.current` / `Gamepad.current` can be null when no such device is connected - null-check them.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Actions never fire | Action map not enabled | `controls.Player.Enable()` in OnEnable |
| `InvalidOperationException` from StandaloneInputModule | Old UI module with new input only | Replace with InputSystemUIInputModule |
| Rebinding has no effect in gameplay | Overrides applied to a different asset instance | Share one instance; load overrides into the instance gameplay uses |
| Rebind immediately grabs mouse movement | Pointer controls not excluded | `WithControlsExcluding("<Mouse>/position")` and `delta` |
| Memory leak warnings after rebinding | RebindingOperation not disposed | `op.Dispose()` in complete and cancel |
| Jump missed sometimes | Button read in FixedUpdate | Latch in Update/callback, consume in FixedUpdate |
| Both players move with one gamepad | Generated class shared across players | PlayerInput per player (device pairing) |
| Stick drift moves character | Dead zone too small | Stick Deadzone processor, min about 0.125-0.2 |
| `NullReferenceException` on `Gamepad.current` | No gamepad connected | Null-check device or use actions |
| Callbacks fire after object destroyed | Not unsubscribed | Unsubscribe in OnDisable, Dispose in OnDestroy |

## Done when

- [ ] Active Input Handling is the new package (or Both, with a ticket to remove old calls).
- [ ] No `UnityEngine.Input.` calls remain in gameplay code (search the project).
- [ ] Every action map that is used is enabled, and disabled/unsubscribed on teardown.
- [ ] Keyboard and gamepad both drive Move, Jump and UI navigation in a Play test.
- [ ] Rebinding a key, restarting play mode and checking the key still works proves overrides persist.
- [ ] For co-op: two devices join as two players and control only their own character.
