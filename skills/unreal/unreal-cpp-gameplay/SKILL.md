---
name: unreal-cpp-gameplay
description: Write Unreal Engine 5 gameplay C++ that compiles, replicates and survives garbage collection - UCLASS/UPROPERTY/UFUNCTION specifiers, GameMode/GameState/PlayerController/Pawn/PlayerState roles, TObjectPtr, Live Coding vs full rebuild, .Build.cs module dependencies. Use when someone says "add a C++ class in Unreal", "my UPROPERTY isn't showing in the editor", "pointer became null / crash after a while", "unresolved external symbol", "where should this logic live, GameMode or PlayerController", or "Live Coding broke my Blueprint".
---

# Unreal C++ gameplay

Unreal C++ is ordinary C++ plus a reflection layer (UHT) that generates code from macros. Almost every "weird"
Unreal bug is a mismatch with that layer: a pointer the garbage collector cannot see, a class in the wrong
Gameplay Framework role, a header change that Live Coding cannot patch, or a module missing from `.Build.cs`.
Put logic in the class whose lifetime and network role match it, and make every UObject reference visible to GC.

## Check first

- Written for **Unreal Engine 5.5+**; checked against 5.6. Read `EngineAssociation` in the `.uproject` file. On
  5.0–5.4 everything here applies except where marked; on 4.x replace `TObjectPtr<T>` members with raw `T*`.
- Find the game module: `Source/<Module>/<Module>.Build.cs`, and whether the project uses a `Public/` `Private/`
  split or a flat folder. Match it.
- Find the export macro (`<MODULE>_API`, all caps of the module name). Classes other modules use need it.
- Check `Config/DefaultEngine.ini` `[/Script/EngineSettings.GameMapsSettings]` for the default GameMode and maps
  before adding a new GameMode, so you do not create a second one that nothing uses.
- Ask whether the game is multiplayer. It changes where state lives (step 3).

## Playbook

### 1. A class skeleton that is correct by default

```cpp
// Public/Pickups/CoinPickup.h
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "CoinPickup.generated.h"          // always the last include

class USphereComponent;                    // forward-declare in headers, include in .cpp

UCLASS(Blueprintable)
class MYGAME_API ACoinPickup : public AActor
{
    GENERATED_BODY()

public:
    ACoinPickup();

    UFUNCTION(BlueprintCallable, Category = "Pickup")
    int32 GetValue() const { return Value; }

protected:
    virtual void BeginPlay() override;

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
    TObjectPtr<USphereComponent> Trigger;

    // Starting value: designers tune per Blueprint child.
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Pickup", meta = (ClampMin = "1"))
    int32 Value = 1;

    UFUNCTION()                            // bound to a dynamic delegate, so it must be a UFUNCTION
    void OnOverlap(UPrimitiveComponent* OverlappedComp, AActor* OtherActor, UPrimitiveComponent* OtherComp,
                   int32 OtherBodyIndex, bool bFromSweep, const FHitResult& SweepResult);
};
```

```cpp
// Private/Pickups/CoinPickup.cpp
#include "Pickups/CoinPickup.h"
#include "Components/SphereComponent.h"

ACoinPickup::ACoinPickup()
{
    PrimaryActorTick.bCanEverTick = false;  // opt out; turn on only if you need per-frame work
    Trigger = CreateDefaultSubobject<USphereComponent>(TEXT("Trigger"));
    Trigger->InitSphereRadius(48.f);        // starting value
    SetRootComponent(Trigger);
}

void ACoinPickup::BeginPlay()
{
    Super::BeginPlay();                     // forgetting Super breaks components and Blueprint BeginPlay
    Trigger->OnComponentBeginOverlap.AddDynamic(this, &ACoinPickup::OnOverlap);
}
```

Bind delegates in `BeginPlay` (or `PostInitializeComponents`), not the constructor: constructor bindings are
baked into the class default object and can be serialised into Blueprint children.

### 2. Specifiers you actually need

| Want | UPROPERTY specifiers |
|---|---|
| Designer sets it on the class only | `EditDefaultsOnly` |
| Designer sets it per placed instance | `EditAnywhere` |
| Visible, not editable (components) | `VisibleAnywhere` |
| Blueprint reads / reads+writes | `BlueprintReadOnly` / `BlueprintReadWrite` |
| Replicate to clients | `Replicated` or `ReplicatedUsing = OnRep_X` (plus `GetLifetimeReplicatedProps`) |
| Save with SaveGame archive | `SaveGame` |
| Not saved, not edited, GC-visible only | `UPROPERTY()` with nothing else, or `Transient` |

| Want | UFUNCTION specifiers |
|---|---|
| Call from Blueprint | `BlueprintCallable` (`BlueprintPure` if no side effects and const) |
| Implemented in Blueprint, called from C++ | `BlueprintImplementableEvent` |
| C++ default, Blueprint may override | `BlueprintNativeEvent` + implement `Foo_Implementation` |
| Client asks server | `Server, Reliable` (or `Unreliable`) + `Foo_Implementation` |
| Server tells owning client / everyone | `Client, Reliable` / `NetMulticast, Unreliable` |
| Console command on PlayerController/Cheat manager | `Exec` |

Always give `Category`. Blueprint-exposed properties cannot be `private` without
`meta = (AllowPrivateAccess = "true")`.

### 3. Put logic in the right Gameplay Framework class

| Class | Exists on | Lifetime | Put here |
|---|---|---|---|
| `AGameModeBase` / `AGameMode` | Server only | One per level load | Rules: spawning, scoring rules, win/lose, which Pawn/Controller classes |
| `AGameStateBase` / `AGameState` | Server + all clients | Per level | Shared match state clients must see: timer, team scores, phase |
| `APlayerController` | Server + owning client | Per connected player, survives Pawn death | Input routing, UI creation, camera, server RPCs "on behalf of" the player |
| `APlayerState` | Server + all clients | Per player, survives Pawn death | Per-player replicated data: name, score, team, (GAS ASC for players) |
| `APawn` / `ACharacter` | Server + all relevant clients | Dies and respawns | Body: movement, health component, animation-facing state |
| `AHUD` / widgets | Owning client only | Local | Presentation only |
| `UGameInstance` (+ subsystems) | Each process | Whole app run | Cross-level state: settings, session, save slot in memory |

Rules that follow: clients cannot read the GameMode (`GetAuthGameMode()` returns null on clients) - put what
they need on GameState. Score that must survive death goes on PlayerState, not the Pawn. Use
`UGameInstanceSubsystem` / `UWorldSubsystem` instead of singletons; they are created and destroyed for you.

Single-player games still benefit from this split; it costs nothing and makes adding co-op possible later.

### 4. Garbage collection and pointers

The GC only follows references it can see. Pick the type by ownership:

| Situation | Use |
|---|---|
| UObject member of a UObject/Actor | `UPROPERTY() TObjectPtr<T>` |
| Observe without keeping alive (target, owner back-pointer) | `TWeakObjectPtr<T>` (UPROPERTY optional) |
| Asset you load later | `TSoftObjectPtr<T>` / `TSoftClassPtr<T>` with `UPROPERTY(EditDefaultsOnly)` |
| Class picked in editor | `TSubclassOf<T>` |
| Plain C++ object or Slate code holding a UObject | `TStrongObjectPtr<T>`, or implement `FGCObject::AddReferencedObjects` |
| Function parameters and locals | Raw `T*` is fine |
| Containers | `UPROPERTY() TArray<TObjectPtr<T>>`, `TMap<FName, TObjectPtr<T>>` |

- A raw `T*` member without `UPROPERTY()` is a dangling pointer waiting to happen: the object is collected and
  the address reused. The crash shows up minutes later, far from the cause.
- Destroyed Actors are not freed immediately; check with `IsValid(Ptr)` (null and pending-kill), not `Ptr != nullptr`.
- Create UObjects with `NewObject<T>(Outer)`; Actors with `GetWorld()->SpawnActor<T>(Class, Transform, Params)`;
  components in constructors with `CreateDefaultSubobject`. Never `new` a UObject.
- Avoid `AddToRoot()` except for true process-lifetime objects; it leaks if you forget `RemoveFromRoot()`.

### 5. Replication in four lines

```cpp
// .h
UPROPERTY(ReplicatedUsing = OnRep_Health, BlueprintReadOnly, Category = "Health")
float Health = 100.f;                       // starting value
UFUNCTION() void OnRep_Health(float OldHealth);
virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

// .cpp
#include "Net/UnrealNetwork.h"
void AMyCharacter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
    Super::GetLifetimeReplicatedProps(OutLifetimeProps);
    DOREPLIFETIME(AMyCharacter, Health);    // DOREPLIFETIME_CONDITION(..., COND_OwnerOnly) for private data
}
```

Actors need `bReplicates = true` in the constructor. Change replicated values only where `HasAuthority()`; OnRep
does not run on the server, so call the same handler manually there if the server also needs the side effect.

### 6. Live Coding vs full rebuild

Live Coding (Ctrl+Alt+F11 in the editor) patches function bodies in a running editor. Use it for `.cpp` edits.
Close the editor and build from the IDE (or `Engine/Build/BatchFiles/Build.bat <Project>Editor Win64 Development -Project="<path>.uproject" -WaitMutex`) when you:

- add, remove or reorder `UPROPERTY`/`UFUNCTION`, or change any `UCLASS`/`USTRUCT`/`UENUM` declaration;
- add a new class or file, change a constructor's default subobjects, or change `.Build.cs`/`.uproject`/plugins;
- see Blueprints with "REINST_" or "HOTRELOADED" class names, or properties reset to defaults.

Live Coding's re-instancing exists but treat it as best-effort. If a Blueprint got corrupted by a bad patch,
close without saving, rebuild, reopen. Never save assets right after a Live Coding patch that touched headers.

### 7. Module dependencies

`unresolved external symbol` / `undefined reference` while the include compiled means the module is missing from
`.Build.cs`:

```csharp
// Source/MyGame/MyGame.Build.cs
PublicDependencyModuleNames.AddRange(new string[] {
    "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput"
});
PrivateDependencyModuleNames.AddRange(new string[] {
    "UMG", "Slate", "SlateCore"   // Private: used only in .cpp files of this module
});
```

Public = your public headers include that module's headers; Private = only your `.cpp` files do. Modules that live
in plugins (EnhancedInput, GameplayAbilities, CommonUI, StateTree...) also need the plugin enabled in the
`.uproject` `Plugins` list. After editing `.Build.cs`, regenerate project files and do a full build.

Script: `scripts/build_cs_deps.py` scans your sources for includes of common engine/plugin modules and lists any
that are missing from the `.Build.cs`:

```
python3 scripts/build_cs_deps.py path/to/Source/MyGame
```

It knows a fixed table of common headers only; a clean report is not proof, a missing entry is a strong hint.

### 8. Logging and asserts

```cpp
DECLARE_LOG_CATEGORY_EXTERN(LogMyGame, Log, All);   // header
DEFINE_LOG_CATEGORY(LogMyGame);                     // one .cpp
UE_LOG(LogMyGame, Warning, TEXT("Coin %s picked by %s"), *GetName(), *GetNameSafe(OtherActor));
if (!ensureMsgf(Trigger, TEXT("Trigger missing on %s"), *GetName())) { return; }  // logs once, continues
check(Value > 0);                                   // crashes in Development builds: true invariants only
```

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Crash in a random place minutes into play | UObject member without `UPROPERTY()` was collected | Add `UPROPERTY()` + `TObjectPtr`, or `TWeakObjectPtr` and check `IsValid` |
| Property missing in Details panel | No `Edit*`/`Visible*` specifier, or editor not rebuilt after header change | Add specifier, close editor, full build |
| `unresolved external symbol` for engine type | Module not in `.Build.cs` (or class lacks `_API`) | Add module dependency; add export macro |
| Delegate never fires | Handler not a `UFUNCTION()` for `AddDynamic`, or bound in constructor | Mark `UFUNCTION()`, bind in `BeginPlay` |
| Client sees null GameMode | GameMode is server-only | Move shared data to GameState |
| Score resets on respawn | Stored on Pawn | Store on PlayerState |
| Blueprint child lost values after compile | Live Coding patched a header change | Close editor without saving, full rebuild |
| `OnRep` never called on listen server host | OnRep only runs on clients | Call handler manually after setting on authority |
| Generated.h error "must be last include" | Include order | Put `X.generated.h` last |

## Done when

- [ ] The project builds from a closed editor with no warnings in the touched files.
- [ ] Every UObject member is `UPROPERTY()` + `TObjectPtr`, weak, soft, or deliberately tracked.
- [ ] Each piece of state sits in the Gameplay Framework class that matches its lifetime and network role.
- [ ] `scripts/build_cs_deps.py` reports no missing modules for the touched sources, and needed plugins are enabled.
- [ ] Multiplayer state is changed only under `HasAuthority()` and tested with Play As Client, 2 players.
- [ ] Blueprint children of changed classes open and compile cleanly after the rebuild.
