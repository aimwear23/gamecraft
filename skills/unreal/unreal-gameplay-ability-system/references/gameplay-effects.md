# GameplayEffect recipes (UE 5.3+ component model)

Every recipe is a `UGameplayEffect` Blueprint (or C++ subclass) configured in the editor. Since 5.3 extra behaviour
is added through the **Components** array on the GE. Numbers below are starting values to tune.

## Duration policy

| Policy | Use for | Notes |
|---|---|---|
| Instant | Damage, heals, costs, permanent stat changes | Modifies the **base** value; runs `PostGameplayEffectExecute` |
| Has Duration | Buffs, debuffs, cooldowns, timed stuns | Modifies the **current** value; removed automatically |
| Infinite | Equipment bonuses, auras, passive stats | Remove by handle or by tag when the source goes away |

Duration with *Period* set (e.g. 1.0 s) turns modifiers into periodic executions: each tick changes the base value
like an Instant effect (damage/heal over time).

## Common recipes

**Initial stats** (applied once on spawn): Instant, modifiers `Override` MaxHealth = 100, `Override` Health = 100.
Alternatively a CurveTable keyed by level for scaled stats.

**Cost**: Instant, modifier `Add` Mana = -20. Set as the ability's *Cost Gameplay Effect Class*. `CommitAbility`
checks affordability before applying.

**Cooldown**: Has Duration 3.0 s, no modifiers, component *Grant Tags to Target Actor* with `Cooldown.Dash`. Set as
the ability's *Cooldown Gameplay Effect Class*. The ability is blocked while the target owns the tag.
For one cooldown GE shared by many abilities, use a SetByCaller duration and add the tag to the spec's dynamic
granted tags in an overridden `ApplyCooldown`.

**Damage**: Instant, modifier `Add` IncomingDamage, magnitude *Set By Caller* tag `Data.Damage`. The AttributeSet
converts IncomingDamage into Health loss in `PostGameplayEffectExecute`, which is where armor, shields and death go.

**Damage with armor from both sides**: an *Execution* (`UGameplayEffectExecutionCalculation`) capturing the source's
AttackPower and the target's Armor, outputting to IncomingDamage. Use executions when the math needs both actors'
attributes; plain modifiers otherwise.

**Burn (damage over time)**: Has Duration 5.0 s, Period 1.0 s, modifier `Add` IncomingDamage SetByCaller, *Grant
Tags* `State.Burning`, a GameplayCue tag `GameplayCue.Burning` for the looping VFX.

**Speed buff**: Has Duration 8.0 s, modifier `Multiply` MoveSpeedMultiplier = 1.3 (an attribute your movement code
reads). Stacking: *Aggregate by Target*, limit 1, *Refresh duration on successful application* so re-casting extends.

**Stun**: Has Duration 2.0 s, *Grant Tags* `State.Stunned`. Abilities list `State.Stunned` in *Activation Blocked
Tags*; active abilities that should break list it in *Cancel Abilities With Tag* on the stun ability, or the
character listens for the tag with `RegisterGameplayTagEvent` and cancels.

**Immunity**: component *Immunity* with a query matching incoming effects (e.g. asset tag `Effect.Debuff`).

**Grant an ability while equipped**: Infinite, component *Grant Gameplay Abilities*, removal policy *Cancel ability
immediately* when the effect is removed.

## Modifier operations

`Add` sums, `Multiply` multiplies (multipliers add to each other first: two x1.3 become x1.6, not x1.69),
`Divide`, `Override` replaces. Evaluation order per attribute: base, then Add, then Multiply, then Divide, then
Override wins. Express percentages as multipliers around 1.0 to avoid surprises.

## Removing effects

```cpp
// Keep the handle from apply...
FActiveGameplayEffectHandle Handle = ASC->ApplyGameplayEffectSpecToSelf(*Spec.Data.Get());
// ...and remove it later.
ASC->RemoveActiveGameplayEffect(Handle);
// Or remove everything that grants a tag.
ASC->RemoveActiveEffectsWithGrantedTags(FGameplayTagContainer(MyTags::State_Stunned));
```

## Listening for changes (UI, death)

```cpp
ASC->GetGameplayAttributeValueChangeDelegate(UMyAttributeSet::GetHealthAttribute())
    .AddUObject(this, &UMyHealthWidgetController::OnHealthChanged);   // void OnHealthChanged(const FOnAttributeChangeData& Data)

ASC->RegisterGameplayTagEvent(MyTags::State_Stunned, EGameplayTagEventType::NewOrRemoved)
    .AddUObject(this, &AMyCharacter::OnStunTagChanged);              // void OnStunTagChanged(const FGameplayTag Tag, int32 NewCount)
```

## Prediction details

- Abilities with `LocalPredicted` get a prediction key; GEs applied to self inside the predicted window are applied
  on the client immediately and reconciled when the server's version arrives.
- Predicted instant effects on the client behave like temporary effects until confirmed, so UI may briefly show a
  value that is corrected - do not drive irreversible client logic from it.
- Removal of effects, periodic ticks, and effects applied to other actors are not predicted.
- Spawned actors (projectiles) are not predicted by GAS. Spawn on the server; for responsive feel, play a client-only
  cosmetic projectile and hide it when the replicated one arrives.
- `ServerOnly` abilities are fine for AI and for actions where latency does not matter (interacting with a chest).

## GameplayCues

Cosmetics (sounds, particles, camera shakes) go through GameplayCues so they replicate and predict without
gameplay code knowing about assets. Create a `GameplayCueNotify_Static` (one-shot) or `GameplayCueNotify_Actor`
(looping, follows target) whose *Gameplay Cue Tag* is `GameplayCue.Something`, and add the tag to a GE's
*GameplayCues* list or call `ExecuteGameplayCue` / `AddGameplayCue` from an ability. Make sure the cue notify assets
live under a scanned path. By default the whole `/Game` folder is scanned; if the project narrows it with
`+GameplayCueNotifyPaths=` under `[/Script/GameplayAbilities.AbilitySystemGlobals]` in `DefaultGame.ini`, cue assets
outside those paths are never found.
