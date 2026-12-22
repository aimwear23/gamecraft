---
name: unreal-enhanced-input
description: Set up Unreal Engine 5 Enhanced Input end to end - Input Actions, Input Mapping Contexts with priorities, triggers and modifiers, binding in C++ with UEnhancedInputComponent, and player key rebinding through Enhanced Input User Settings. Use when someone says "input not working in Unreal", "how do I add a jump/move/look action", "WASD moves diagonally wrong", "hold to interact", "switch controls when entering a vehicle or menu", "BindAction", "add key rebinding / remap controls", or "migrate from the old input system / BindAxis".
---

# Unreal Enhanced Input

Enhanced Input separates *what the player wants* (an Input Action like `IA_Jump` with a value type) from *which
hardware produces it* (mappings inside an Input Mapping Context). Contexts are stacked per local player with a
priority, so changing control schemes is adding or removing a context, never rewriting bindings. Code binds to
actions only; keys live in data assets and in the player's saved settings.

## Check first

- Written for **Unreal Engine 5.5+**, checked against 5.6. Enhanced Input is the default since 5.1; the legacy
  `BindAxis`/`BindAction(FName)` API and Project Settings > Input "Action/Axis Mappings" are deprecated.
- Confirm *Project Settings > Engine > Input > Default Classes* uses `EnhancedPlayerInput` and
  `EnhancedInputComponent`. If it does not, `CastChecked<UEnhancedInputComponent>` will assert.
- `.Build.cs` needs `"EnhancedInput"` (and `"InputCore"` for `FKey`/`EKeys`). The plugin is enabled by default.
- Look for existing `IA_*` and `IMC_*` assets (template projects ship `IA_Move`, `IA_Look`, `IA_Jump`, `IMC_Default`).
  Reuse them; ask the user for names rather than inventing duplicates.
- Decide where input is bound: on the **Pawn** (`SetupPlayerInputComponent`) for body controls that change with the
  possessed pawn, on the **PlayerController** (`SetupInputComponent`) for things that persist (pause, menus, chat).

## Playbook

### 1. Create the assets

| Asset | Value type | Typical mappings |
|---|---|---|
| `IA_Move` | Axis2D (Vector2D) | W/A/S/D with modifiers, Gamepad Left Thumbstick 2D-Axis |
| `IA_Look` | Axis2D | Mouse XY 2D-Axis, Gamepad Right Thumbstick 2D-Axis |
| `IA_Jump` | Digital (bool) | Space Bar, Gamepad Face Button Bottom |
| `IA_Interact` | Digital | E, Gamepad Face Button Left; Hold trigger |

WASD into one Axis2D action needs modifiers so each key writes the right axis:

| Key | Modifiers | Result |
|---|---|---|
| W | Swizzle Input Axis Values (YXZ) | +Y |
| S | Swizzle (YXZ), Negate | -Y |
| A | Negate | -X |
| D | (none) | +X |

Gamepad stick: add **Dead Zone** (Type Radial; 0.2 lower threshold is a sensible starting value). Mouse look:
add **Negate** on Y only if your pitch feels inverted (the third-person template negates Y because
`AddControllerPitchInput` pitches down for positive values).

### 2. Add the mapping context for the local player

```cpp
// MyPlayerController.cpp
#include "EnhancedInputSubsystems.h"
#include "InputMappingContext.h"

void AMyPlayerController::BeginPlay()
{
    Super::BeginPlay();
    if (UEnhancedInputLocalPlayerSubsystem* Subsystem =
            ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
    {
        Subsystem->AddMappingContext(DefaultContext, /*Priority*/ 0);
    }
}
```

`DefaultContext` is `UPROPERTY(EditDefaultsOnly, Category="Input") TObjectPtr<UInputMappingContext>`. Only local
controllers have a `ULocalPlayer`; on a dedicated server `GetLocalPlayer()` is null and the `if` skips it.

Priorities: higher number wins when two contexts map the **same key**. The higher context consumes the key and the
lower mapping for it is ignored (unless the action has *Consume Input* off). Suggested scheme (starting values):

| Context | Priority | When |
|---|---|---|
| `IMC_Default` (on foot) | 0 | Always while playing |
| `IMC_Vehicle` | 1 | Added on enter, removed on exit |
| `IMC_Menu` / `IMC_Dialogue` | 10 | While a modal UI is open |

Switch schemes with `AddMappingContext` / `RemoveMappingContext`; `ClearAllMappings()` is for full resets only.

### 3. Bind actions in C++

```cpp
// MyCharacter.h
UPROPERTY(EditDefaultsOnly, Category = "Input") TObjectPtr<UInputAction> MoveAction;
UPROPERTY(EditDefaultsOnly, Category = "Input") TObjectPtr<UInputAction> LookAction;
UPROPERTY(EditDefaultsOnly, Category = "Input") TObjectPtr<UInputAction> JumpAction;
void Move(const FInputActionValue& Value);
void Look(const FInputActionValue& Value);

// MyCharacter.cpp
#include "EnhancedInputComponent.h"
#include "InputActionValue.h"

void AMyCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
    Super::SetupPlayerInputComponent(PlayerInputComponent);
    UEnhancedInputComponent* EIC = CastChecked<UEnhancedInputComponent>(PlayerInputComponent);
    EIC->BindAction(MoveAction, ETriggerEvent::Triggered, this, &AMyCharacter::Move);
    EIC->BindAction(LookAction, ETriggerEvent::Triggered, this, &AMyCharacter::Look);
    EIC->BindAction(JumpAction, ETriggerEvent::Started,   this, &ACharacter::Jump);
    EIC->BindAction(JumpAction, ETriggerEvent::Completed, this, &ACharacter::StopJumping);
}

void AMyCharacter::Move(const FInputActionValue& Value)
{
    const FVector2D Axis = Value.Get<FVector2D>();
    if (!Controller) { return; }
    const FRotator Yaw(0.f, Controller->GetControlRotation().Yaw, 0.f);
    AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), Axis.Y);   // forward
    AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), Axis.X);   // right
}

void AMyCharacter::Look(const FInputActionValue& Value)
{
    const FVector2D Axis = Value.Get<FVector2D>();
    AddControllerYawInput(Axis.X);
    AddControllerPitchInput(Axis.Y);
}
```

`BindAction` returns `FEnhancedInputActionEventBinding&`; keep its handle (`GetHandle()`) if you must remove one
binding later with `RemoveBindingByHandle`. Bindings on a Pawn are dropped automatically when it is unpossessed.

### 4. Trigger events and triggers

`ETriggerEvent` (what you bind to):

| Event | Fires |
|---|---|
| `Started` | First frame the trigger begins evaluating (press) |
| `Ongoing` | While a trigger is still deciding (e.g. holding before Hold threshold) |
| `Triggered` | Every frame the trigger condition is met (axis held, hold completed) |
| `Completed` | Trigger finished after having triggered (release) |
| `Canceled` | Trigger stopped before it triggered (released a Hold too early) |

Triggers (set on the mapping or on the action; action-level applies to all its mappings):

| Need | Trigger | Bind to |
|---|---|---|
| Fire once on press | Pressed | `Triggered` |
| Continuous while held (axes) | none (implicit Down) | `Triggered` |
| Hold E for 0.5 s to interact | Hold, Hold Time Threshold 0.5, One Shot on | `Triggered`; show progress on `Ongoing`, reset on `Canceled` |
| Tap vs hold on one button | Tap on one mapping, Hold on another action | separate actions |
| Shift + key | Chorded Action (chord = `IA_Modifier`) | `Triggered` |

If a digital action fires every frame while held and you wanted one shot, you bound `Triggered` with no trigger.
Add a Pressed trigger or bind `Started`.

### 5. Player rebinding (Enhanced Input User Settings)

1. *Project Settings > Engine > Enhanced Input > User Settings*: enable **Enable User Settings**
   (labelled experimental in 5.5/5.6; it is what Lyra uses). Ini: `[/Script/EnhancedInput.EnhancedInputDeveloperSettings]`
   `bEnableUserSettings=True`.
2. On each remappable Input Action, set *Player Mappable Key Settings* with a unique **Name** (e.g. `Jump`) and a
   display name/category. Mappings inherit it; set a mapping's *Setting Behavior* to override or ignore if needed.
3. Register the contexts once the local player exists, then rebind:

```cpp
#include "EnhancedInputSubsystems.h"
#include "UserSettings/EnhancedInputUserSettings.h"

UEnhancedInputUserSettings* AMyPlayerController::GetInputSettings() const
{
    const UEnhancedInputLocalPlayerSubsystem* Subsystem =
        ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer());
    return Subsystem ? Subsystem->GetUserSettings() : nullptr;   // null if user settings are disabled
}

void AMyPlayerController::RegisterRemappableContexts()
{
    if (UEnhancedInputUserSettings* Settings = GetInputSettings())
    {
        Settings->RegisterInputMappingContext(DefaultContext);
    }
}

bool AMyPlayerController::RebindKey(FName MappingName, FKey NewKey)
{
    UEnhancedInputUserSettings* Settings = GetInputSettings();
    if (!Settings) { return false; }
    FMapPlayerKeyArgs Args;
    Args.MappingName = MappingName;                 // the Player Mappable Key Settings Name
    Args.Slot = EPlayerMappableKeySlot::First;      // Second for an alternate binding
    Args.NewKey = NewKey;
    FGameplayTagContainer Failure;
    Settings->MapPlayerKey(Args, Failure);
    if (!Failure.IsEmpty()) { return false; }
    Settings->ApplySettings();
    Settings->SaveSettings();                       // AsyncSaveSettings() to avoid a hitch
    return true;
}
```

Reset with `ResetAllPlayerKeysInRow(Args, Failure)` or the profile's reset. Read current keys for the UI with
`GetCurrentKeyProfile()->FindKeyMapping(...)` / `FindCurrentMappingForSlot(MappingName, Slot)`. Settings are saved
per local player to a save-game slot; to change where, subclass `UEnhancedInputUserSettings` and set *User Settings
Class*. Capture the new key in the UI with a `UInputKeySelector` widget or CommonUI's key capture.

Rebinding UI must refuse or warn on conflicts (same key on two actions in the same context) - the settings object
will happily map both.

### 6. Blueprint and UI interplay

- Blueprint: *Enhanced Input Action* events (`IA_Jump`) appear in any actor with input enabled. Use C++ bindings or
  Blueprint events for a given action, not both, or it fires twice.
- Opening a menu: add `IMC_Menu` at high priority and switch input mode (`SetInputMode(FInputModeUIOnly())` or
  CommonUI's input config). Removing game contexts is clearer than relying on priority to block them.
- `Subsystem->InjectInputForAction(Action, FInputActionValue(...), {}, {})` simulates input for tests and tutorials.
- Console: `showdebug enhancedinput` shows active contexts, actions and their values live.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Nothing responds | Mapping context never added, or added before the local player existed | Add in `BeginPlay`/`OnPossess` of a local controller; check `showdebug enhancedinput` |
| `CastChecked` assert on UEnhancedInputComponent | Default input component class still legacy | Set Default Classes in Project Settings > Input |
| W moves sideways | Missing Swizzle on W/S | YXZ swizzle on W and S, Negate on S and A |
| Diagonal faster than straight | Raw sum of axes | Fine for most games; clamp `Axis.GetSafeNormal()` * size if it matters |
| Jump fires every frame while held | Bound `Triggered` with implicit Down | Bind `Started`, or add Pressed trigger |
| Key works on foot but not in vehicle | Higher-priority context maps the same key and consumes it | Remove on-foot context or turn off Consume Input |
| `GetUserSettings()` returns null | User settings not enabled | Enable User Settings in Enhanced Input project settings |
| Rebind applies but resets on restart | Not saved | `SaveSettings()` after `ApplySettings()` |
| Action fires twice | Bound in both C++ and Blueprint, or bound twice after re-possess on controller | Bind in one place; Pawn bindings for pawn actions |

## Done when

- [ ] Every action used in code has an `IA_` asset with the right value type and is mapped for keyboard/mouse and gamepad.
- [ ] Contexts are added for local players only, with a written priority scheme.
- [ ] `showdebug enhancedinput` shows the expected contexts in each game state (play, vehicle, menu).
- [ ] Digital actions fire once per press; hold interactions cancel cleanly on early release.
- [ ] If rebinding is in scope: user settings enabled, contexts registered, rebinding saved and restored after restart, conflicts handled.
