# EQS and StateTree details (UE 5.5+)

## EQS from C++

```cpp
#include "EnvironmentQuery/EnvQueryManager.h"
#include "EnvironmentQuery/EnvQuery.h"

// .h
UPROPERTY(EditDefaultsOnly, Category = "AI") TObjectPtr<UEnvQuery> CoverQuery;
void OnCoverQueryFinished(TSharedPtr<FEnvQueryResult> Result);

// .cpp - in the AIController
void AEnemyAIController::FindCover()
{
    if (!CoverQuery || !GetPawn()) { return; }
    FEnvQueryRequest Request(CoverQuery, GetPawn());   // querier = pawn
    Request.Execute(EEnvQueryRunMode::SingleResult, this, &AEnemyAIController::OnCoverQueryFinished);
}

void AEnemyAIController::OnCoverQueryFinished(TSharedPtr<FEnvQueryResult> Result)
{
    if (Result.IsValid() && Result->IsSuccessful())
    {
        GetBlackboardComponent()->SetValueAsVector(TEXT("CoverLocation"), Result->GetItemAsLocation(0));
    }
}
```

Run modes: `SingleResult` (best item, cheapest), `RandomBest5Pct` / `RandomBest25Pct` (variety between AI),
`AllMatching` (all items, then `GetAllAsLocations`).

### Query design tips

- Generator density: *Points: Donut* with inner radius 300, outer 1200, 3 rings, 16 points per ring is a reasonable
  starting set for cover around an AI. More points = more traces.
- Put cheap filters first (Distance, Dot) and expensive ones last (Trace, Pathfinding). EQS runs tests in the order
  of cost class, but filtering early still saves work.
- Contexts: `EnvQueryContext_Querier` is built in. For "the target", write a `UEnvQueryContext` subclass that reads
  the Blackboard target in `ProvideContext`, or a Blueprint context.
- Test queries without play: place an `EQSTestingPawn` in the level, assign the query, and move it around; scores are
  drawn as coloured spheres.
- Many AI running queries every tick will cost frame time. Run from a service every 0.5-1 s, or only on events.

## StateTree for AI

### Setup

1. Enable plugins **StateTree** and **GameplayStateTree**.
2. Create a StateTree asset with the schema **StateTree AI Component Schema** (gives you the AIController and Actor
   as context).
3. Add a `StateTreeAIComponent` to the AIController (Blueprint or C++) and assign the asset. Its *Start Logic
   Automatically* option starts the tree on possess; otherwise call `StartLogic()`.
4. Build states: `Idle`, `Patrol`, `Chase`, `Attack`. Each state has **Tasks** (run while active), **Enter
   conditions**, and **Transitions** (on completed/failed/tick/event to another state). Evaluators and global tasks
   provide data (e.g. the current target) bound into task parameters.

Events are how perception drives transitions: from the AIController, send a StateTree event with a gameplay tag
(e.g. `AI.Event.TargetSeen`) via the component's `SendStateTreeEvent`, and give the Patrol state a transition on
that event to Chase.

### A C++ task

```cpp
// STT_MoveToTarget.h
#pragma once
#include "StateTreeTaskBase.h"
#include "STT_MoveToTarget.generated.h"

class AAIController;

USTRUCT()
struct FSTT_MoveToTargetInstanceData
{
    GENERATED_BODY()

    UPROPERTY(EditAnywhere, Category = "Context")
    TObjectPtr<AAIController> AIController = nullptr;

    UPROPERTY(EditAnywhere, Category = "Input")
    TObjectPtr<AActor> Target = nullptr;

    UPROPERTY(EditAnywhere, Category = "Parameter")
    float AcceptanceRadius = 150.f;     // starting value
};

USTRUCT(meta = (DisplayName = "Move To Target"))
struct MYGAME_API FSTT_MoveToTarget : public FStateTreeTaskCommonBase
{
    GENERATED_BODY()
    using FInstanceDataType = FSTT_MoveToTargetInstanceData;

    virtual const UStruct* GetInstanceDataType() const override { return FInstanceDataType::StaticStruct(); }
    virtual EStateTreeRunStatus EnterState(FStateTreeExecutionContext& Context,
                                           const FStateTreeTransitionResult& Transition) const override;
    virtual EStateTreeRunStatus Tick(FStateTreeExecutionContext& Context, const float DeltaTime) const override;
};
```

```cpp
// STT_MoveToTarget.cpp
#include "STT_MoveToTarget.h"
#include "AIController.h"
#include "StateTreeExecutionContext.h"

EStateTreeRunStatus FSTT_MoveToTarget::EnterState(FStateTreeExecutionContext& Context,
                                                  const FStateTreeTransitionResult& Transition) const
{
    FInstanceDataType& Data = Context.GetInstanceData(*this);
    if (!Data.AIController || !Data.Target) { return EStateTreeRunStatus::Failed; }
    Data.AIController->MoveToActor(Data.Target, Data.AcceptanceRadius);
    return EStateTreeRunStatus::Running;
}

EStateTreeRunStatus FSTT_MoveToTarget::Tick(FStateTreeExecutionContext& Context, const float DeltaTime) const
{
    const FInstanceDataType& Data = Context.GetInstanceData(*this);
    if (!Data.AIController || !Data.Target) { return EStateTreeRunStatus::Failed; }
    const EPathFollowingStatus::Type Status = Data.AIController->GetMoveStatus();
    return Status == EPathFollowingStatus::Moving ? EStateTreeRunStatus::Running : EStateTreeRunStatus::Succeeded;
}
```

Task structs are `const`: all mutable state goes in the instance data struct. In the editor, bind `AIController` to
the schema's context and `Target` to an evaluator or a parameter. Category names `Context`, `Input`, `Parameter`,
`Output` control how properties bind in the editor.

Blueprint tasks (subclass *StateTree Task Blueprint Base*) are fine for prototyping; call *Finish Task* to complete.

### Debugging

*Window > StateTree Debugger* records which states were active and why transitions fired. Pick the running
instance and scrub the timeline.
