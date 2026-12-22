---
name: unreal-ai
description: Build NPC and enemy AI in Unreal Engine 5 with AIController, Behavior Trees and Blackboards, AI Perception, NavMesh pathfinding, EQS queries and StateTree, and choose between Behavior Tree and StateTree. Use when someone says "make an enemy chase the player in Unreal", "AI won't move / MoveTo fails", "behavior tree setup", "AI can't see the player", "AI perception sight", "find cover / best position for AI", "StateTree vs behavior tree", or "navmesh not generating".
---

# Unreal AI

Unreal AI has four layers that are easy to blur: **navigation** (can I get there - NavMesh), **perception** (what do
I know - AIPerception writes into memory), **memory** (Blackboard or StateTree parameters), and **decision**
(Behavior Tree or StateTree picks the next action). Debug them in that order: most "the AI is dumb" bugs are a
missing NavMesh or a sense that never fires, not a decision bug.

## Check first

- Written for **Unreal Engine 5.5+**, checked against 5.6. Behavior Trees are stable since UE4. StateTree is
  production-ready in 5.4+ and gains features each release (5.5/5.6 improved debugging and property binding); on
  5.3 or older prefer Behavior Trees.
- `.Build.cs`: `"AIModule", "NavigationSystem", "GameplayTasks"`. For StateTree in C++ add `"StateTreeModule"` and
  `"GameplayStateTreeModule"`, and enable the **StateTree** and **GameplayStateTree** plugins.
- Is there a `NavMeshBoundsVolume` in each level? Press **P** in the viewport: green means walkable NavMesh.
- Find the enemy Pawn/Character class and whether it already has an AIController class set
  (*AI Controller Class* and *Auto Possess AI* = "Placed in World or Spawned" on the pawn).
- Ask what the AI should do in plain states (idle, patrol, chase, attack, flee). Do not invent behaviour.

## Playbook

### 1. Navigation first

1. Place a **Nav Mesh Bounds Volume** covering walkable space. Press P to see it.
2. Moving obstacles or spawned level pieces: *Project Settings > Navigation Mesh > Runtime Generation* =
   `Dynamic` (costly) or `Dynamic Modifiers Only` (cheaper: only nav modifiers move). Static levels keep `Static`.
3. Agent size: *Project Settings > Navigation System > Supported Agents* - set radius/height to match the capsule
   of your largest AI, or big enemies path through gaps they cannot fit.
4. Test movement before any tree exists:

```cpp
// In the AIController, e.g. after possess:
const EPathFollowingRequestResult::Type Result =
    MoveToActor(TargetActor, /*AcceptanceRadius*/ 150.f);    // starting value
if (Result == EPathFollowingRequestResult::Failed) { UE_LOG(LogTemp, Warning, TEXT("No path")); }
```

Use `ReceiveMoveCompleted` / override `OnMoveCompleted(FAIRequestID, const FPathFollowingResult&)` to react.

### 2. AIController owns the brain

```cpp
// EnemyAIController.h
UCLASS()
class MYGAME_API AEnemyAIController : public AAIController
{
    GENERATED_BODY()
public:
    AEnemyAIController();
protected:
    virtual void OnPossess(APawn* InPawn) override;
    UFUNCTION() void OnTargetPerceived(AActor* Actor, FAIStimulus Stimulus);

    UPROPERTY(EditDefaultsOnly, Category = "AI") TObjectPtr<UBehaviorTree> BehaviorTree;
    UPROPERTY(VisibleAnywhere, Category = "AI") TObjectPtr<UAIPerceptionComponent> Perception;
    UPROPERTY() TObjectPtr<UAISenseConfig_Sight> SightConfig;
};
```

```cpp
// EnemyAIController.cpp
#include "EnemyAIController.h"
#include "BehaviorTree/BehaviorTree.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "Perception/AIPerceptionComponent.h"
#include "Perception/AISenseConfig_Sight.h"

AEnemyAIController::AEnemyAIController()
{
    Perception = CreateDefaultSubobject<UAIPerceptionComponent>(TEXT("Perception"));
    SightConfig = CreateDefaultSubobject<UAISenseConfig_Sight>(TEXT("SightConfig"));
    SightConfig->SightRadius = 1500.f;                 // starting values
    SightConfig->LoseSightRadius = 1800.f;             // larger than SightRadius to avoid flicker
    SightConfig->PeripheralVisionAngleDegrees = 70.f;  // half-angle
    SightConfig->SetMaxAge(5.f);                       // seconds a stimulus is remembered
    SightConfig->DetectionByAffiliation.bDetectEnemies = true;
    SightConfig->DetectionByAffiliation.bDetectNeutrals = true;   // until teams are set up (see step 4)
    SightConfig->DetectionByAffiliation.bDetectFriendlies = false;
    Perception->ConfigureSense(*SightConfig);
    Perception->SetDominantSense(SightConfig->GetSenseImplementation());
}

void AEnemyAIController::OnPossess(APawn* InPawn)
{
    Super::OnPossess(InPawn);
    if (BehaviorTree) { RunBehaviorTree(BehaviorTree); }    // also creates the Blackboard component
    Perception->OnTargetPerceptionUpdated.AddUniqueDynamic(this, &AEnemyAIController::OnTargetPerceived);
}

void AEnemyAIController::OnTargetPerceived(AActor* Actor, FAIStimulus Stimulus)
{
    UBlackboardComponent* BB = GetBlackboardComponent();
    if (!BB || !Actor || !Actor->IsA<APawn>()) { return; }
    if (Stimulus.WasSuccessfullySensed())
    {
        BB->SetValueAsObject(TEXT("TargetActor"), Actor);
    }
    else
    {
        BB->ClearValue(TEXT("TargetActor"));
        BB->SetValueAsVector(TEXT("LastKnownLocation"), Stimulus.StimulusLocation);
    }
}
```

AI runs only on the server (or standalone); clients see the replicated pawn. Perception on the **controller** is
the usual setup - it uses the pawn's eyes via `GetActorEyesViewPoint`.

### 3. Blackboard and Behavior Tree layout

Blackboard `BB_Enemy` keys (names must match code exactly): `TargetActor` (Object, base class Actor),
`LastKnownLocation` (Vector), `PatrolLocation` (Vector), `HasLineOfSight` (Bool, optional).

Behavior Tree `BT_Enemy` (top = highest priority):

```
Root
└─ Selector
   ├─ [Blackboard: TargetActor Is Set, Observer aborts: Both]  Sequence "Chase/Attack"
   │    ├─ Move To (TargetActor, Acceptable Radius 150)
   │    └─ BTT_Attack (custom task)  + Cooldown decorator 1.5 s
   ├─ [Blackboard: LastKnownLocation Is Set, aborts: Lower Priority]  Sequence "Search"
   │    ├─ Move To (LastKnownLocation)
   │    ├─ Wait 2 s
   │    └─ Clear LastKnownLocation (custom task)
   └─ Sequence "Patrol"
        ├─ Find Patrol Point (EQS or custom task -> PatrolLocation)
        ├─ Move To (PatrolLocation)
        └─ Wait 1-3 s (Random Deviation)
```

**Observer aborts** is what makes trees reactive: `Both` on the chase branch interrupts it when the target is lost
and interrupts lower branches when the target appears. Without it the AI finishes its patrol walk before reacting.
Prefer decorators and services over a Selector full of polling tasks; services (e.g. every 0.3 s) update keys like
`HasLineOfSight`.

### 4. A custom task

```cpp
// BTT_ClearKey.h
#include "BehaviorTree/Tasks/BTTask_BlackboardBase.h"
UCLASS()
class MYGAME_API UBTT_ClearKey : public UBTTask_BlackboardBase
{
    GENERATED_BODY()
public:
    UBTT_ClearKey() { NodeName = TEXT("Clear Key"); }
    virtual EBTNodeResult::Type ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory) override
    {
        if (UBlackboardComponent* BB = OwnerComp.GetBlackboardComponent())
        {
            BB->ClearValue(GetSelectedBlackboardKey());
            return EBTNodeResult::Succeeded;
        }
        return EBTNodeResult::Failed;
    }
};
```

`UBTTask_BlackboardBase` gives a key picker and resolves it for you. Latent tasks return `EBTNodeResult::InProgress`
and later call `FinishLatentTask(OwnerComp, EBTNodeResult::Succeeded)`; implement `AbortTask` too. Node instances are
shared between AI by default: per-AI state goes in node memory (`GetInstanceMemorySize`) or set `bCreateNodeInstance = true`.

Teams: implement `IGenericTeamAgentInterface` on the controllers (and on the player's controller/pawn) and return a
team id from `GetGenericTeamId()` - or call `SetGenericTeamId(FGenericTeamId(1))` on the AIController - so
`DetectionByAffiliation` can tell enemies from friends. Then turn neutral detection off.

Pawns are registered as sight sources automatically (`bAutoRegisterAllPawnsAsSources`). For non-pawn targets add a
`UAIPerceptionStimuliSourceComponent` and register the sight sense on it.

### 5. EQS for "where should I stand"

Use EQS when the answer is a location or actor chosen by scoring many candidates: cover, flank points, patrol points
on the NavMesh, best target. Build a query asset (generator: *Points: Donut* around the querier; tests: *Pathfinding*
(filter unreachable), *Trace* to target (prefer no line of sight for cover), *Distance* (score)), then use the
*Run EQS Query* task in the tree with its result written to a Blackboard key. C++ use and testing with the EQS
testing pawn are in [references/eqs-and-statetree.md](references/eqs-and-statetree.md).

### 6. Behavior Tree or StateTree

| Choose Behavior Tree when | Choose StateTree when |
|---|---|
| Priority-driven reactive behaviour ("always attack if possible, else...") | Behaviour is clearly states with transitions (idle -> alert -> combat) |
| Team already knows BTs; tons of tutorials | You want one tool for AI *and* non-AI logic (doors, bosses, Smart Objects, Mass) |
| UE 5.3 or older | UE 5.4+ and you want typed parameters instead of string-keyed Blackboards |

Do not mix both on one AI. StateTree setup (component, schema, a C++ task) is in
[references/eqs-and-statetree.md](references/eqs-and-statetree.md).

### 7. Debugging

- **Gameplay Debugger**: press `'` (apostrophe) in PIE, numpad keys toggle categories: AI, Behavior Tree, EQS,
  Perception, NavMesh. Shows the running BT branch, blackboard values and sight cones.
- Open the Behavior Tree asset while PIE runs and pick the AI in the debug dropdown to watch it execute.
- StateTree: *Window > StateTree Debugger* (5.4+) records state changes per instance.
- `Visual Logger` (*Tools > Debug > Visual Logger*) records paths, perception and BT over time; best for "it did
  something weird 30 seconds ago".

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| MoveTo fails immediately | No NavMesh, or target off NavMesh | Add bounds volume, press P; project target onto nav |
| AI never moves after spawn | Pawn not possessed by AI | *Auto Possess AI* = Placed in World or Spawned; set AI Controller Class |
| Perception never fires for player | Affiliation filters out neutrals; no team set | Detect neutrals or implement teams |
| AI keeps patrolling while player is visible | No Observer aborts on the decorator | Set aborts Both / Lower Priority |
| All enemies share state in custom task | Node instance shared | Use node memory or `bCreateNodeInstance` |
| Blackboard key "not found" silently | Name typo between code and asset | Use one constant per key name; check in debugger |
| Big enemies stuck at doorways | Single nav agent sized for player | Add a supported agent matching their capsule |
| AI logic runs on clients | Spawned AI controllers on clients or logic in pawn Tick | AI only on server; guard with `HasAuthority()` |

## Done when

- [ ] NavMesh covers every place the AI must reach (P view), with agent size matching the AI capsule.
- [ ] The AI is possessed automatically when placed and when spawned.
- [ ] Perception detects the player at the intended range and forgets after MaxAge; teams set if friend/foe matters.
- [ ] Each requested state was observed in the Gameplay Debugger, including interrupt on seeing/losing the player.
- [ ] Custom tasks end on every path and keep per-AI state in node memory.
