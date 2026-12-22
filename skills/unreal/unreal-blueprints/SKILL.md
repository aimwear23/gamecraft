---
name: unreal-blueprints
description: Decide what belongs in Blueprint vs C++ in Unreal Engine 5, expose C++ cleanly to Blueprint, and replace Tick and Cast chains with interfaces, event dispatchers and function libraries. Use when someone says "should this be Blueprint or C++", "my Blueprint graph is spaghetti", "too many Cast To nodes", "how do I call C++ from Blueprint", "Blueprint interface vs event dispatcher", "Event Tick is slow", or asks you to edit a .uasset you cannot read.
---

# Unreal Blueprints

Blueprints are best as the thin, data-and-content layer on top of C++ classes: designers pick meshes, tune numbers
and script one-off level events, while systems, math and anything called every frame live in C++. The working rule:
**C++ defines the class and its API, a Blueprint child fills in assets and small behaviours.** Communication between
Blueprints goes through interfaces and dispatchers, not hard casts.

## Check first

- Written for **Unreal Engine 5.5+** (also valid on 5.6). Nothing here changed meaningfully since 5.0; on 4.27 the
  same patterns work.
- `.uasset` and `.umap` files are binary. You cannot read or edit them as text, and you must never write to them
  with a text tool - it corrupts the asset. Work from: the C++ parent class, the user's description or screenshots
  of the graph, `Config/*.ini`, and names visible in the Content Browser (ask the user to paste them).
- Check whether the project has a `Source/` folder. A Blueprint-only project needs a C++ class added through
  *Tools > New C++ Class* before any C++ can exist; that converts it to a code project (needs a compiler).
- Ask what is already in Blueprint before moving it: re-parenting a large Blueprint to a new C++ class is safe,
  rewriting it is not free.

## Playbook

### 1. Decide where code goes

| Put it in C++ | Put it in Blueprint |
|---|---|
| Runs every frame, loops over many items, math-heavy | One-off level scripting (open door when trigger entered) |
| Core systems other code depends on (inventory, damage, save) | Picking assets: meshes, sounds, VFX, widget classes |
| Replication, RPCs, anything security-relevant | Tuning numbers on child classes |
| Anything you want to diff, review and merge in git | Timelines and visual animation of a value |
| Base classes, interfaces, data structs, enums | Prototypes you expect to delete |

Merge conflicts in Blueprints cannot be resolved by text merge; one person edits a Blueprint at a time. That alone
is a reason to keep shared systems in C++.

### 2. Expose C++ to Blueprint (the API designers see)

```cpp
UCLASS(Abstract, Blueprintable)
class MYGAME_API AInteractableBase : public AActor
{
    GENERATED_BODY()
public:
    // Blueprint calls this.
    UFUNCTION(BlueprintCallable, Category = "Interact")
    void Interact(APawn* Instigator);

    // C++ calls this; a Blueprint child MUST implement it to do anything.
    UFUNCTION(BlueprintImplementableEvent, Category = "Interact")
    void OnInteracted(APawn* Instigator);

    // C++ has a default; Blueprint child may override and call Parent.
    UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Interact")
    bool CanInteract(APawn* Instigator) const;

protected:
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Interact")
    FText Prompt;                                       // shown in UI; set per child
};

// .cpp
bool AInteractableBase::CanInteract_Implementation(APawn* Instigator) const { return IsValid(Instigator); }
void AInteractableBase::Interact(APawn* Instigator)
{
    if (CanInteract(Instigator)) { OnInteracted(Instigator); }  // call the generated thunk, not _Implementation
}
```

Use `Abstract` on base classes so no one places the bare C++ class in a level. Use `meta = (ExposeOnSpawn = true)`
on `EditAnywhere, BlueprintReadWrite` properties that should appear on the *Spawn Actor* node.

### 3. Interfaces instead of Cast chains

A `Cast To BP_Door` node creates a hard reference: loading the caller loads the door and everything it references.
Ten casts later the player Blueprint loads half the game. Use an interface when the caller should not care what the
target is.

```cpp
// Interactable.h
UINTERFACE(MinimalAPI, Blueprintable)
class UInteractable : public UInterface { GENERATED_BODY() };

class MYGAME_API IInteractable
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Interact")
    void Interact(APawn* Instigator);
};
```

Calling it from C++ works for both C++ and Blueprint implementers:

```cpp
if (Hit.GetActor() && Hit.GetActor()->Implements<UInteractable>())
{
    IInteractable::Execute_Interact(Hit.GetActor(), Pawn);   // never Cast<IInteractable>() for BP implementers
}
```

In Blueprint: *Class Settings > Implemented Interfaces > Add*, then implement the event; callers use the
"Interact (Message)" node, which silently does nothing on actors that do not implement it.

### 4. Event dispatchers instead of polling

Use a dispatcher when one object announces something and any number of listeners react (health changed, door
opened). The announcer does not know who listens.

```cpp
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnHealthChanged, float, NewHealth, float, MaxHealth);

UPROPERTY(BlueprintAssignable, Category = "Health")
FOnHealthChanged OnHealthChanged;

// when it changes:
OnHealthChanged.Broadcast(Health, MaxHealth);
```

The HUD binds once (*Bind Event to On Health Changed*) and updates only when the value changes, instead of reading
health every frame. Unbind in the listener's `Destruct`/`EndPlay` if the announcer outlives it.

Choosing: **interface** = "I want to ask this thing to do X" (caller knows the target, not its type).
**Dispatcher** = "tell whoever cares that X happened" (announcer does not know listeners).
**Direct reference + cast** = only to your own known component or a C++ base class, never to another Blueprint asset.

### 5. Get off Event Tick

Order of preference:
1. **Events**: overlap, hit, input, dispatchers, OnRep. Most "check every frame" logic is really "react when X".
2. **Timers**: `Set Timer by Event` (or `GetWorldTimerManager().SetTimer(Handle, this, &AFoo::Check, 0.25f, true)`)
   for periodic checks; 0.1-0.5 s is a typical starting interval for AI-ish checks.
3. **Timelines** for a value animated over a fixed duration (doors, fades).
4. **Tick in C++** with a reduced rate (`PrimaryActorTick.TickInterval = 0.1f`) when it truly must run often.

Turn *Start with Tick Enabled* off on Blueprints that do not use Tick (C++: `PrimaryActorTick.bCanEverTick = false`).

### 6. Blueprint Function Libraries for stateless helpers

```cpp
UCLASS()
class MYGAME_API UMyGameStatics : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintPure, Category = "MyGame|Math")
    static float DamageAfterArmor(float Damage, float Armor) { return Damage * 100.f / (100.f + FMath::Max(0.f, Armor)); }

    UFUNCTION(BlueprintCallable, Category = "MyGame", meta = (WorldContext = "WorldContextObject"))
    static AMyGameState* GetMyGameState(const UObject* WorldContextObject);
};
```

The `WorldContext` meta hides the parameter in Blueprint and fills it automatically. Keep libraries stateless; state
goes in a subsystem. Note that `BlueprintPure` nodes re-run once per connected output pin read - make expensive pure
functions `BlueprintCallable` instead.

### 7. Soft references for heavy assets

Use `TSoftObjectPtr<UTexture2D>` / `TSoftClassPtr<AActor>` properties (Blueprint: *Soft Object Reference*) for
anything not needed the moment the owner loads, and load with *Async Load Asset*. Check with *Reference Viewer* and
*Size Map* (right-click the asset) that the player Blueprint does not pull in every level's content.

### 8. Working on Blueprints you cannot see

When the user asks you to change Blueprint logic:
1. Ask for the parent class, the variables list, and a screenshot or a written list of nodes for the event.
2. Prefer moving the logic into a C++ function on the parent class (`BlueprintCallable` or a `NativeEvent`) and
   giving the user one node to place. You can write and verify C++; you cannot verify a graph.
3. When it must stay in Blueprint, give numbered node-by-node steps with exact node names, pin connections and
   variable types, e.g. "Event BeginPlay -> Get Player Controller (index 0) -> Cast To BP_PlayerController -> ...".
4. For data the Blueprint stores, suggest a `UDataAsset`/`UPrimaryDataAsset` or a DataTable backed by a C++ `USTRUCT`
   so values become reviewable rows instead of hidden defaults.
5. Never claim you checked a Blueprint you did not see.

To re-parent an existing Blueprint onto a new C++ base: *Class Settings > Parent Class*. Variables in the Blueprint
with the same name as a new C++ property must be renamed or deleted first, or values are lost.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player Blueprint takes seconds to load, huge Size Map | Casts / hard references to many Blueprint assets | Interfaces, soft references, cast only to C++ bases |
| "Accessed None" errors in log | Reference not set or actor destroyed | `Is Valid` node before use; find who should set it |
| Interface call does nothing | Actor does not implement it, or C++ used `Cast<IFoo>` on a BP implementer | Use `Implements<>` + `Execute_` |
| Pure node runs expensive code many times | Pure functions evaluate per output read | Make it Callable, cache in a local variable |
| Frame time high with many actors | Event Tick on every instance | Events, timers, or C++ Tick with TickInterval |
| Blueprint merge conflict | Binary asset edited by two people | Lock/check-out workflow; move shared logic to C++ |
| Variables reset after re-parenting | Name clash with new C++ property | Rename BP variables before re-parenting |
| `_Implementation` called directly skips BP override | Calling the wrong function | Call the generated function (`CanInteract(...)`) |

## Done when

- [ ] Every new C++ API the Blueprint uses has a `Category` and compiles; Blueprint children compile with no warnings.
- [ ] No new Event Tick where an event, timer or timeline would do.
- [ ] Cross-Blueprint communication uses interfaces or dispatchers; casts only target C++ classes or own components.
- [ ] Size Map of the main character/controller Blueprint was checked when references changed.
- [ ] No `.uasset`/`.umap` was opened or written as text; Blueprint changes were given as explicit steps the user applied.
