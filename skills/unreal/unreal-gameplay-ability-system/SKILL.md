---
name: unreal-gameplay-ability-system
description: Set up and use Unreal Engine 5's Gameplay Ability System (GAS) correctly - AbilitySystemComponent placement, AttributeSets, GameplayEffects, native GameplayTags, abilities with costs and cooldowns, and client prediction basics, plus when GAS is overkill. Use when someone says "set up GAS", "add health/mana attributes", "make a dash/fireball ability", "buffs and debuffs", "cooldown not working", "ability works on server but not client", "InitAbilityActorInfo", or "should I use the Gameplay Ability System".
---

# Unreal Gameplay Ability System

GAS is a framework for things characters *can do* (abilities), *numbers that change* (attributes) and *rules that
change them* (effects), all keyed by hierarchical gameplay tags and replicated with client prediction. It pays off
when a game has many abilities, stacking buffs, multiplayer, or designers who need to build abilities from data. The
one idea: **attributes only change through GameplayEffects, and abilities only talk to each other through tags.**

## Check first

- Written for **Unreal Engine 5.5+**, checked against 5.6. Since 5.3 GameplayEffects are built from
  *GE Components* (older tutorials set `InheritableOwnedTagsContainer` etc. directly - that is deprecated), and
  `UAbilitySystemGlobals::InitGlobalData()` is called by the engine (older guides call it from an AssetManager; it
  is harmless but unnecessary). In 5.5 `NonInstanced` abilities are deprecated - use `InstancedPerActor`.
- Is GAS warranted? Skip it and write a small `UHealthComponent` + timers if all of these are true:
  single-player, fewer than ~10 abilities, no stacking/temporary stat modifiers, no designers authoring abilities.
  GAS adds a lot of boilerplate and a learning curve; adopting it later is possible.
- Enable the **Gameplay Abilities** plugin in the `.uproject`. `.Build.cs`:
  `"GameplayAbilities", "GameplayTags", "GameplayTasks"` (GameplayTasks is needed for ability tasks).
- Check for an existing ASC, AttributeSet and tag file (`Config/DefaultGameplayTags.ini` or `Config/Tags/*.ini`,
  or C++ native tags). Extend, do not duplicate.

## Playbook

### 1. Decide where the ASC lives

| Actor | ASC on | Replication mode | Why |
|---|---|---|---|
| Player character, multiplayer | `APlayerState` | `Mixed` | Survives pawn death/respawn; owner gets full GE info, others minimal |
| AI / simple enemies | The pawn itself | `Minimal` | No player state; cheaper replication |
| Single-player game | Pawn or PlayerState | `Full` | Simplest |

ASC on PlayerState requires the PlayerState to update often: in its constructor call `SetNetUpdateFrequency(100.f)`
(starting value; 5.5+ uses the setter, older versions set `NetUpdateFrequency` directly).

### 2. AttributeSet

```cpp
// MyAttributeSet.h
#pragma once
#include "AttributeSet.h"
#include "AbilitySystemComponent.h"
#include "MyAttributeSet.generated.h"

#define MYGAME_ATTRIBUTE_ACCESSORS(ClassName, PropertyName) \
    GAMEPLAYATTRIBUTE_PROPERTY_GETTER(ClassName, PropertyName) \
    GAMEPLAYATTRIBUTE_VALUE_GETTER(PropertyName) \
    GAMEPLAYATTRIBUTE_VALUE_SETTER(PropertyName) \
    GAMEPLAYATTRIBUTE_VALUE_INITTER(PropertyName)

UCLASS()
class MYGAME_API UMyAttributeSet : public UAttributeSet
{
    GENERATED_BODY()
public:
    virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
    virtual void PreAttributeChange(const FGameplayAttribute& Attribute, float& NewValue) override;
    virtual void PostGameplayEffectExecute(const struct FGameplayEffectModCallbackData& Data) override;

    UPROPERTY(BlueprintReadOnly, ReplicatedUsing = OnRep_Health, Category = "Attributes")
    FGameplayAttributeData Health;
    MYGAME_ATTRIBUTE_ACCESSORS(UMyAttributeSet, Health)

    UPROPERTY(BlueprintReadOnly, ReplicatedUsing = OnRep_MaxHealth, Category = "Attributes")
    FGameplayAttributeData MaxHealth;
    MYGAME_ATTRIBUTE_ACCESSORS(UMyAttributeSet, MaxHealth)

    // Meta attribute: not replicated, a scratch value damage effects write into.
    UPROPERTY(BlueprintReadOnly, Category = "Attributes")
    FGameplayAttributeData IncomingDamage;
    MYGAME_ATTRIBUTE_ACCESSORS(UMyAttributeSet, IncomingDamage)

protected:
    UFUNCTION() void OnRep_Health(const FGameplayAttributeData& OldValue);
    UFUNCTION() void OnRep_MaxHealth(const FGameplayAttributeData& OldValue);
};
```

```cpp
// MyAttributeSet.cpp
#include "MyAttributeSet.h"
#include "GameplayEffectExtension.h"
#include "Net/UnrealNetwork.h"

void UMyAttributeSet::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
    Super::GetLifetimeReplicatedProps(OutLifetimeProps);
    DOREPLIFETIME_CONDITION_NOTIFY(UMyAttributeSet, Health, COND_None, REPNOTIFY_Always);
    DOREPLIFETIME_CONDITION_NOTIFY(UMyAttributeSet, MaxHealth, COND_None, REPNOTIFY_Always);
}

void UMyAttributeSet::OnRep_Health(const FGameplayAttributeData& OldValue)
{ GAMEPLAYATTRIBUTE_REPNOTIFY(UMyAttributeSet, Health, OldValue); }
void UMyAttributeSet::OnRep_MaxHealth(const FGameplayAttributeData& OldValue)
{ GAMEPLAYATTRIBUTE_REPNOTIFY(UMyAttributeSet, MaxHealth, OldValue); }

void UMyAttributeSet::PreAttributeChange(const FGameplayAttribute& Attribute, float& NewValue)
{
    Super::PreAttributeChange(Attribute, NewValue);
    // Clamps the *current* value for UI/queries; does not change the stored base value.
    if (Attribute == GetHealthAttribute()) { NewValue = FMath::Clamp(NewValue, 0.f, GetMaxHealth()); }
}

void UMyAttributeSet::PostGameplayEffectExecute(const FGameplayEffectModCallbackData& Data)
{
    Super::PostGameplayEffectExecute(Data);
    if (Data.EvaluatedData.Attribute == GetIncomingDamageAttribute())
    {
        const float Damage = GetIncomingDamage();
        SetIncomingDamage(0.f);
        SetHealth(FMath::Clamp(GetHealth() - Damage, 0.f, GetMaxHealth()));
        // Death: broadcast from here or let the owner listen to the Health change delegate.
    }
    else if (Data.EvaluatedData.Attribute == GetHealthAttribute())
    {
        SetHealth(FMath::Clamp(GetHealth(), 0.f, GetMaxHealth()));   // instant heals/damage hit the base value
    }
}
```

`PostGameplayEffectExecute` runs only on the server and only for instant/periodic executions; that is where
permanent consequences (damage, death) belong.

### 3. ASC owner and avatar wiring (ASC on PlayerState)

```cpp
// MyPlayerState.h  (implements IAbilitySystemInterface)
UPROPERTY(VisibleAnywhere, Category = "GAS") TObjectPtr<UAbilitySystemComponent> AbilitySystemComponent;
UPROPERTY() TObjectPtr<UMyAttributeSet> Attributes;
virtual UAbilitySystemComponent* GetAbilitySystemComponent() const override { return AbilitySystemComponent; }

// MyPlayerState.cpp
AMyPlayerState::AMyPlayerState()
{
    AbilitySystemComponent = CreateDefaultSubobject<UAbilitySystemComponent>(TEXT("AbilitySystemComponent"));
    AbilitySystemComponent->SetIsReplicated(true);
    AbilitySystemComponent->SetReplicationMode(EGameplayEffectReplicationMode::Mixed);
    Attributes = CreateDefaultSubobject<UMyAttributeSet>(TEXT("Attributes"));  // subobject of ASC owner = auto-registered
    SetNetUpdateFrequency(100.f);
}
```

```cpp
// MyCharacter.cpp (also implements IAbilitySystemInterface, returning the PlayerState's ASC)
void AMyCharacter::PossessedBy(AController* NewController)      // server
{
    Super::PossessedBy(NewController);
    InitAbilityActorInfo();
    GrantStartupAbilitiesAndEffects();                           // server only, once per PlayerState
}

void AMyCharacter::OnRep_PlayerState()                           // owning + simulated clients
{
    Super::OnRep_PlayerState();
    InitAbilityActorInfo();
}

void AMyCharacter::InitAbilityActorInfo()
{
    if (AMyPlayerState* PS = GetPlayerState<AMyPlayerState>())
    {
        PS->GetAbilitySystemComponent()->InitAbilityActorInfo(/*Owner*/ PS, /*Avatar*/ this);
    }
}
```

For an ASC on the pawn itself: `InitAbilityActorInfo(this, this)` in `PossessedBy` (server) and in
`AcknowledgePossession` or `BeginPlay` for clients.

Grant abilities on the server only, and guard against regranting on respawn:

```cpp
void AMyCharacter::GrantStartupAbilitiesAndEffects()
{
    UAbilitySystemComponent* ASC = GetAbilitySystemComponent();
    if (!HasAuthority() || !ASC || ASC->GetActivatableAbilities().Num() > 0) { return; }
    for (const TSubclassOf<UGameplayAbility>& AbilityClass : StartupAbilities)   // EditDefaultsOnly TArray
    {
        ASC->GiveAbility(FGameplayAbilitySpec(AbilityClass, /*Level*/ 1, INDEX_NONE, this));
    }
    FGameplayEffectContextHandle Ctx = ASC->MakeEffectContext();
    Ctx.AddSourceObject(this);
    const FGameplayEffectSpecHandle Spec = ASC->MakeOutgoingSpec(InitStatsEffect, 1, Ctx);  // sets Health/MaxHealth
    if (Spec.IsValid()) { ASC->ApplyGameplayEffectSpecToSelf(*Spec.Data.Get()); }
}
```

### 4. Native gameplay tags

```cpp
// MyGameplayTags.h
#pragma once
#include "NativeGameplayTags.h"
namespace MyTags
{
    UE_DECLARE_GAMEPLAY_TAG_EXTERN(Ability_Dash);
    UE_DECLARE_GAMEPLAY_TAG_EXTERN(Cooldown_Dash);
    UE_DECLARE_GAMEPLAY_TAG_EXTERN(Data_Damage);
    UE_DECLARE_GAMEPLAY_TAG_EXTERN(State_Stunned);
}
// MyGameplayTags.cpp
#include "MyGameplayTags.h"
namespace MyTags
{
    UE_DEFINE_GAMEPLAY_TAG(Ability_Dash, "Ability.Dash");
    UE_DEFINE_GAMEPLAY_TAG(Cooldown_Dash, "Cooldown.Dash");
    UE_DEFINE_GAMEPLAY_TAG(Data_Damage, "Data.Damage");
    UE_DEFINE_GAMEPLAY_TAG(State_Stunned, "State.Stunned");
}
```

Native tags are typo-proof in C++ and still appear in editor pickers. Keep a flat, documented hierarchy:
`Ability.*`, `Cooldown.*`, `State.*`, `Data.*` (SetByCaller keys), `Event.*`, `GameplayCue.*`.

### 5. An ability

```cpp
UCLASS()
class MYGAME_API UGA_Dash : public UGameplayAbility
{
    GENERATED_BODY()
public:
    UGA_Dash()
    {
        InstancingPolicy = EGameplayAbilityInstancingPolicy::InstancedPerActor;
        NetExecutionPolicy = EGameplayAbilityNetExecutionPolicy::LocalPredicted;
    }
    virtual void ActivateAbility(const FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* ActorInfo,
        const FGameplayAbilityActivationInfo ActivationInfo, const FGameplayEventData* TriggerEventData) override
    {
        if (!CommitAbility(Handle, ActorInfo, ActivationInfo))    // pays Cost GE, applies Cooldown GE
        {
            EndAbility(Handle, ActorInfo, ActivationInfo, /*bReplicateEndAbility*/ true, /*bWasCancelled*/ true);
            return;
        }
        if (ACharacter* Character = Cast<ACharacter>(ActorInfo->AvatarActor.Get()))
        {
            Character->LaunchCharacter(Character->GetActorForwardVector() * DashStrength, true, false);
        }
        EndAbility(Handle, ActorInfo, ActivationInfo, true, false);
    }
protected:
    UPROPERTY(EditDefaultsOnly, Category = "Dash") float DashStrength = 1500.f;   // starting value
};
```

Make a Blueprint child `GA_Dash` and set in its defaults: *Asset Tags* `Ability.Dash`, *Cost Gameplay Effect
Class*, *Cooldown Gameplay Effect Class* (a Has Duration GE that grants `Cooldown.Dash` to the target),
*Activation Owned Tags*, *Activation Blocked Tags* (`State.Stunned`). Abilities with latent work (montages, waiting
for input or targets) use Ability Tasks (`UAbilityTask_PlayMontageAndWait`, `UAbilityTask_WaitGameplayEvent`) and
call `EndAbility` from their callbacks - every code path must end the ability or it stays active forever.

Activate from input (Enhanced Input binding on the character):

```cpp
void AMyCharacter::OnDashPressed()
{
    if (UAbilitySystemComponent* ASC = GetAbilitySystemComponent())
    {
        ASC->TryActivateAbilitiesByTag(FGameplayTagContainer(MyTags::Ability_Dash));
    }
}
```

### 6. GameplayEffects

Damage with a SetByCaller magnitude (the GE modifies `IncomingDamage`, Add, magnitude SetByCaller tag
`Data.Damage`):

```cpp
void ApplyDamage(UAbilitySystemComponent* SourceASC, UAbilitySystemComponent* TargetASC,
                 TSubclassOf<UGameplayEffect> DamageEffect, float Amount)
{
    FGameplayEffectContextHandle Ctx = SourceASC->MakeEffectContext();
    FGameplayEffectSpecHandle Spec = SourceASC->MakeOutgoingSpec(DamageEffect, 1, Ctx);
    if (!Spec.IsValid()) { return; }
    Spec.Data->SetSetByCallerMagnitude(MyTags::Data_Damage, Amount);
    SourceASC->ApplyGameplayEffectSpecToTarget(*Spec.Data.Get(), TargetASC);
}
```

Recipes for cost, cooldown, buffs, damage over time, stacking, immunity and executions are in
[references/gameplay-effects.md](references/gameplay-effects.md), together with what prediction does and does not cover.

### 7. Prediction in one paragraph

`LocalPredicted` abilities run immediately on the owning client and on the server; the server confirms or rejects.
Predicted: activation, `CommitAbility` cost and cooldown, GEs applied to yourself, montages, and most ability tasks.
Not predicted: effect removal, periodic ticks, effects applied to other actors, and actor spawning - do damage to
others and spawning projectiles on the server (`HasAuthority()` / `K2_HasAuthority`), and play cosmetic feedback
through GameplayCues so it shows up on all clients.

### 8. Debugging

- `showdebug abilitysystem` in PIE: attributes, owned tags, active effects, abilities. Page with PageUp/PageDown.
- Console `AbilitySystem.Debug.NextCategory`, and the *Gameplay Debugger* (apostrophe key) GAS category.
- Log category `LogAbilitySystem` set to Verbose in `DefaultEngine.ini` `[Core.Log]`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Abilities do nothing on clients | `InitAbilityActorInfo` not called on clients | Call it in `OnRep_PlayerState` (ASC on PS) |
| Attributes show 0 on clients | AttributeSet not replicated or not created as ASC-owner subobject | `DOREPLIFETIME_CONDITION_NOTIFY`, create in owner constructor |
| Health goes above max after heal | Clamped only in `PreAttributeChange` (current value) | Also clamp in `PostGameplayEffectExecute` |
| Cooldown never applies | Cooldown GE does not grant a tag, or ability lacks Cooldown GE class | Grant `Cooldown.X` via the Grant Tags GE component |
| Ability can only be used once | `EndAbility` never called on some path | End on every branch and every task callback |
| Abilities duplicated after respawn | Granted again in `PossessedBy` | Guard by checking existing specs or a flag on PlayerState |
| Laggy ability on PlayerState ASC | PlayerState default net update frequency is low | `SetNetUpdateFrequency(100.f)` |
| Old tutorial fields missing on GE | 5.3+ GE Components | Add the matching component in the GE asset |
| Damage applied twice | Applied on both client and server | Apply to others on authority only |

## Done when

- [ ] GAS was chosen on purpose (or rejected with a simpler component) and the reason is noted.
- [ ] ASC location and replication mode match the table; `InitAbilityActorInfo` runs on server and owning client.
- [ ] Attributes change only via GameplayEffects; clamping happens in both hooks; damage goes through a meta attribute.
- [ ] Every ability ends on all paths; cost and cooldown work and `showdebug abilitysystem` shows the cooldown tag.
- [ ] Tested in PIE with 2 players as listen server and as client, with `Net PktLag=100` for prediction.
