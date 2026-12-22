---
name: unreal-ui-umg
description: Build Unreal Engine 5 UI with UMG that performs well and works with mouse and gamepad - C++ widget bases with BindWidget, event-driven updates instead of property bindings, input modes, CommonUI activatable widgets for gamepad navigation, and the MVVM viewmodel plugin. Use when someone says "make a HUD / health bar / main menu in Unreal", "UMG binding is slow", "gamepad can't navigate my menu", "mouse cursor stuck / input goes to game while menu open", "CommonUI setup", "back button", or "MVVM viewmodel in UMG".
---

# Unreal UI with UMG

UMG widgets are Blueprint-authored layouts on top of Slate. Keep layout and styling in the Widget Blueprint, but
put the widget's API and data flow in a C++ parent class: game code pushes changes into the UI when they happen,
and the UI never polls game state. For anything a gamepad must drive (menus, pause, settings), use CommonUI so focus,
back and input routing are handled for you.

## Check first

- Written for **Unreal Engine 5.5+**, checked against 5.6. CommonUI and the **UMG Viewmodel** (MVVM) plugin are
  both shipped engine plugins; MVVM was marked Beta through 5.3 and is usable in production in 5.5+, but check the
  plugin's status label in your version's Plugins window.
- `.Build.cs`: `"UMG"`, `"Slate"`, `"SlateCore"`; add `"CommonUI"`, `"CommonInput"` for CommonUI and
  `"ModelViewViewModel"` for MVVM in C++.
- Find existing UI: a HUD class, a root layout widget, a `UI/` content folder, style assets. Ask the user for
  visual design (fonts, colours, layouts) rather than inventing it; keep placeholder styling obviously temporary.
- Is gamepad or console support in scope? If yes, start with CommonUI now; retrofitting focus handling is painful.

## Playbook

### 1. C++ parent class with bound widgets

```cpp
// HealthBarWidget.h
#pragma once
#include "Blueprint/UserWidget.h"
#include "HealthBarWidget.generated.h"

class UProgressBar;
class UTextBlock;

UCLASS(Abstract)
class MYGAME_API UHealthBarWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category = "UI")
    void SetHealth(float Current, float Max);

protected:
    UPROPERTY(meta = (BindWidget)) TObjectPtr<UProgressBar> HealthBar;     // must exist in the WBP with this name
    UPROPERTY(meta = (BindWidget)) TObjectPtr<UTextBlock> HealthText;
    UPROPERTY(meta = (BindWidgetOptional)) TObjectPtr<UTextBlock> Label;   // may be absent

    UFUNCTION(BlueprintImplementableEvent, Category = "UI")
    void OnDamagedFlash();                                                 // animation lives in the WBP
};

// HealthBarWidget.cpp
#include "HealthBarWidget.h"
#include "Components/ProgressBar.h"
#include "Components/TextBlock.h"

void UHealthBarWidget::SetHealth(float Current, float Max)
{
    const float Pct = Max > 0.f ? Current / Max : 0.f;
    if (Pct < HealthBar->GetPercent()) { OnDamagedFlash(); }
    HealthBar->SetPercent(Pct);
    HealthText->SetText(FText::AsNumber(FMath::CeilToInt(Current)));
}
```

Create the Widget Blueprint `WBP_HealthBar` with parent `UHealthBarWidget` and widgets named exactly `HealthBar` and
`HealthText`; the Blueprint will not compile until they exist. Use `NativeOnInitialized` for one-time setup (button
bindings), `NativeConstruct`/`NativeDestruct` for things tied to being on screen.

### 2. Create and own widgets from the PlayerController (or HUD)

```cpp
// MyPlayerController.h
UPROPERTY(EditDefaultsOnly, Category = "UI") TSubclassOf<UHealthBarWidget> HealthBarClass;
UPROPERTY() TObjectPtr<UHealthBarWidget> HealthBar;

// MyPlayerController.cpp
void AMyPlayerController::BeginPlay()
{
    Super::BeginPlay();
    if (IsLocalController() && HealthBarClass)
    {
        HealthBar = CreateWidget<UHealthBarWidget>(this, HealthBarClass);
        HealthBar->AddToViewport(/*ZOrder*/ 0);
    }
}
```

Widgets are local-only: never create them on a dedicated server, and always guard with `IsLocalController()`.
Keep the pointer in a `UPROPERTY()` or the widget may be collected after `RemoveFromParent()`.

### 3. Push updates, do not bind properties

The *Bind* dropdown next to a widget property creates a function that runs **every frame** for every bound
property. Twenty bindings on a HUD is twenty Blueprint calls per frame for values that change a few times a minute.

Instead, listen to a change event and set the value once:

```cpp
// When the pawn is possessed (or the ASC/health component is available):
HealthComponent->OnHealthChanged.AddDynamic(this, &AMyPlayerController::HandleHealthChanged);

void AMyPlayerController::HandleHealthChanged(float NewHealth, float MaxHealth)
{
    if (HealthBar) { HealthBar->SetHealth(NewHealth, MaxHealth); }
}
```

For larger UIs, use MVVM (step 6) so widgets bind declaratively to viewmodel fields that only broadcast on change.
Also: wrap static, rarely-changing panels in an **Invalidation Box** so Slate caches them, and mark only the
animated children *Volatile*. Use `Collapsed` (no layout cost) rather than `Hidden` for things not shown.

### 4. Input modes and the cursor

```cpp
void AMyPlayerController::OpenPauseMenu()
{
    PauseMenu = CreateWidget<UUserWidget>(this, PauseMenuClass);
    PauseMenu->AddToViewport(10);
    FInputModeUIOnly Mode;
    Mode.SetWidgetToFocus(PauseMenu->TakeWidget());
    Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
    SetInputMode(Mode);
    SetShowMouseCursor(true);
    SetPause(true);
}

void AMyPlayerController::ClosePauseMenu()
{
    if (PauseMenu) { PauseMenu->RemoveFromParent(); PauseMenu = nullptr; }
    SetInputMode(FInputModeGameOnly());
    SetShowMouseCursor(false);
    SetPause(false);
}
```

| Mode | Use |
|---|---|
| `FInputModeGameOnly` | Gameplay; UI does not take input |
| `FInputModeUIOnly` | Modal menus; game input stops (Enhanced Input actions do not fire) |
| `FInputModeGameAndUI` | Inventory over live gameplay, RTS UI; set `SetHideCursorDuringCapture(false)` |

A paused game still needs the menu's input to work: Enhanced Input actions used to close the menu must have
*Trigger when Paused* enabled. With CommonUI, do not call `SetInputMode` yourself - activatable widgets set it (step 5).

### 5. CommonUI for gamepad-friendly menus

Setup once:
1. Enable plugins **Common UI** (pulls in CommonInput).
2. *Project Settings > Engine > General Settings > Game Viewport Client Class* = `CommonGameViewportClient`.
3. Create a `CommonUIInputData` Blueprint with *Default Click Action* and *Default Back Action* (data table rows or,
   with *Enable Enhanced Input Support* in Common Input settings, Input Actions) and assign it in
   *Project Settings > Game > Common Input Settings*. Set platform controller data (icons) per platform.

Structure: one root layout widget (added to viewport once) containing `UCommonActivatableWidgetStack` layers, e.g.
`GameLayer`, `MenuLayer`, `ModalLayer`. Screens are `UCommonActivatableWidget` subclasses pushed onto a stack:

```cpp
// PauseMenuWidget.h
#include "CommonActivatableWidget.h"
#include "CommonButtonBase.h"        // full type needed: ResumeButton is returned as UWidget*
UCLASS(Abstract)
class MYGAME_API UPauseMenuWidget : public UCommonActivatableWidget
{
    GENERATED_BODY()
protected:
    virtual TOptional<FUIInputConfig> GetDesiredInputConfig() const override
    {
        return FUIInputConfig(ECommonInputMode::Menu, EMouseCaptureMode::NoCapture);
    }
    virtual UWidget* NativeGetDesiredFocusTarget() const override { return ResumeButton; }  // gamepad focus start

    UPROPERTY(meta = (BindWidget)) TObjectPtr<UCommonButtonBase> ResumeButton;
};

// Root layout pushes it:
MenuStack->AddWidget<UPauseMenuWidget>(PauseMenuClass);
// Closing: the widget calls DeactivateWidget(); set "Is Back Handler" in its defaults so the Back action closes it.
```

Use `UCommonButtonBase` (Blueprint subclasses with a style) instead of plain `UButton` so buttons get focus,
hover/selected states and input icons. Gameplay HUD widgets that should not take input use
`ECommonInputMode::Game` or are plain `UCommonUserWidget`s outside the stacks.

### 6. MVVM viewmodels

Enable **UMG Viewmodel**. A viewmodel is a UObject whose properties notify the view when they change:

```cpp
// PlayerStatsViewModel.h
#include "MVVMViewModelBase.h"
#include "PlayerStatsViewModel.generated.h"

UCLASS(BlueprintType)
class MYGAME_API UPlayerStatsViewModel : public UMVVMViewModelBase
{
    GENERATED_BODY()
public:
    void SetHealth(float InValue)
    {
        if (UE_MVVM_SET_PROPERTY_VALUE(Health, InValue))
        {
            UE_MVVM_BROADCAST_FIELD_VALUE_CHANGED(GetHealthPercent);   // derived field depends on Health
        }
    }
    void SetMaxHealth(float InValue)
    {
        if (UE_MVVM_SET_PROPERTY_VALUE(MaxHealth, InValue)) { UE_MVVM_BROADCAST_FIELD_VALUE_CHANGED(GetHealthPercent); }
    }
    float GetHealth() const { return Health; }
    float GetMaxHealth() const { return MaxHealth; }

    UFUNCTION(BlueprintPure, FieldNotify)
    float GetHealthPercent() const { return MaxHealth > 0.f ? Health / MaxHealth : 0.f; }

private:
    UPROPERTY(BlueprintReadWrite, FieldNotify, Setter, Getter, meta = (AllowPrivateAccess))
    float Health = 0.f;
    UPROPERTY(BlueprintReadWrite, FieldNotify, Setter, Getter, meta = (AllowPrivateAccess))
    float MaxHealth = 0.f;
};
```

In the Widget Blueprint: *Window > Viewmodels*, add `UPlayerStatsViewModel`, choose a creation type, then in the
*View Bindings* panel bind `HealthBar.Percent` to `GetHealthPercent` (one way, to widget).

| Creation type | When |
|---|---|
| Manual | Game code creates the viewmodel and assigns it (most control) |
| Create Instance | Widget creates its own; fine for self-contained widgets |
| Global Viewmodel Collection | Shared app-wide data (settings, account) |
| Property Path | Pull from a property/function on the widget or its owner |

With *Manual*, the Widget Blueprint gets a *Set <ViewmodelName>* node; call it after `CreateWidget`. From C++:

```cpp
#include "View/MVVMView.h"
if (UMVVMView* View = Widget->GetExtension<UMVVMView>())
{
    View->SetViewModel(TEXT("PlayerStats"), StatsViewModel);   // name as shown in the Viewmodels panel
}
```

Game code (PlayerController, a component, or a `ULocalPlayerSubsystem`) owns the viewmodel and calls `SetHealth`
when health changes. Widgets never reach into game objects.

### 7. Text, scaling and accessibility basics

- All player-facing strings are `FText` (localisable) - `NSLOCTEXT` / `LOCTEXT` in C++, text properties in WBPs.
- *Project Settings > User Interface > DPI Scaling* curve: keep the default shortest-side rule and lay out for 1080p
  with anchors; test at 720p and 4K.
- Minimum readable body text at 1080p is about 18-24 px (starting value); expose a UI scale option if text is small.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| HUD costs milliseconds | Property bindings / Tick in widgets | Event-driven updates or MVVM; Invalidation Box |
| WBP fails to compile after adding C++ parent | `BindWidget` name or type mismatch | Name widgets exactly; match types |
| Widget disappears / crashes later | Only reference was a local | Store in `UPROPERTY()` |
| Gamepad cannot select anything | No focus target, plain UButtons, no CommonUI | `NativeGetDesiredFocusTarget`, CommonButtonBase |
| Clicking menu also fires weapon | Game input still active | UI-only input mode or CommonUI Menu input config |
| Menu cannot be closed while paused | Close action not set to trigger when paused | Enable *Trigger when Paused* on the action |
| Widget created on dedicated server log spam | Missing local-controller guard | `IsLocalController()` before creating |
| CommonUI input config ignored | Viewport client not CommonGameViewportClient | Set it in General Settings |
| MVVM binding never updates | Changed member directly, no broadcast | Use `UE_MVVM_SET_PROPERTY_VALUE` / setter |

## Done when

- [ ] Widgets have C++ parents for logic; WBPs contain layout, style and animation only.
- [ ] No per-frame property bindings on HUD widgets; updates are pushed on change or via MVVM.
- [ ] Opening and closing every menu leaves input mode and cursor correct, also while paused.
- [ ] If gamepad is in scope: every screen is navigable with a gamepad only, starts with focus, and Back closes it.
- [ ] Tested at two resolutions; strings are `FText`.
