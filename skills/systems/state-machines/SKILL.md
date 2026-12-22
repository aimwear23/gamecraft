---
name: state-machines
description: Pick and build the right finite state machine for player controllers, enemies, doors, UI flow and game phases - enum FSM, state objects, hierarchical states, pushdown stack for menus, data-driven transition tables, on-screen debug overlay - and know when to switch to a behaviour tree. Use when code is full of isJumping/isAttacking booleans, "player can attack while dead", menus that forget where to return, spaghetti if/else in update, or you ask "how do I structure character states".
---

# State machines

A state machine replaces a pile of booleans with one answer to "what is this thing doing right now", plus a
single place where that answer changes. The core rule: only the machine changes state, every change goes through
one `transition()` function that runs exit and enter hooks, and illegal combinations become unrepresentable.

## Check first

- Engine-neutral; examples are TypeScript. Engine notes were checked against Godot 4.4, Unity 6, Unreal 5.5.
- Look for an existing machine before adding one: `grep -ri "state" src/ | grep -i "enum\|class\|machine"`.
  Extend the project's pattern rather than introducing a second style.
- Count the states and the boolean flags they would replace. Under ~6 states with simple rules: enum FSM
  (step 1). States with their own data and logic: state objects (step 2). Many states sharing behaviour:
  hierarchical (step 3). Screens that stack: pushdown (step 4).
- Engine tools exist: Godot `AnimationTree` state machine (animation only), Unity Animator (animation; avoid
  putting gameplay logic in `StateMachineBehaviour` unless the project already does), Unreal StateTree plugin
  (gameplay and AI). For gameplay logic a small code FSM is usually clearer and easier to test. Load the engine
  skill (`godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `bevy-ecs`) for those tools.

## Playbook

### 1. Enum FSM: the default for small machines

```ts
enum PState { Idle, Run, Jump, Fall, Attack, Dead }

class Player {
  state = PState.Idle;
  stateTime = 0;                       // seconds in current state: drives timers and animation

  transition(to: PState) {
    if (to === this.state) return;
    this.onExit(this.state);
    const from = this.state;
    this.state = to;
    this.stateTime = 0;
    this.onEnter(to, from);
  }

  update(dt: number, input: Input) {
    this.stateTime += dt;
    switch (this.state) {
      case PState.Idle:
        if (input.jumpPressed && this.grounded) return this.transition(PState.Jump);
        if (input.attackPressed) return this.transition(PState.Attack);
        if (input.moveX !== 0) return this.transition(PState.Run);
        break;
      case PState.Run:
        this.vx = input.moveX * RUN_SPEED;
        if (input.jumpPressed && this.grounded) return this.transition(PState.Jump);
        if (!this.grounded) return this.transition(PState.Fall);
        if (input.moveX === 0) return this.transition(PState.Idle);
        break;
      case PState.Attack:
        if (this.stateTime >= ATTACK_DURATION) return this.transition(PState.Idle);
        break;
      case PState.Dead:
        break;                         // nothing leaves Dead except respawn(), which calls transition
      // ...
    }
  }

  onEnter(s: PState, from: PState) {
    if (s === PState.Jump) this.vy = JUMP_VELOCITY;
    if (s === PState.Attack) this.spawnHitbox();
    this.playAnimation(PState[s]);
  }
  onExit(s: PState) {
    if (s === PState.Attack) this.removeHitbox(); // cleanup always runs, even when interrupted
  }
}
```

Rules that keep it clean:
- `return this.transition(...)` so one update does at most one transition (no state flicker in a frame).
- Side effects of entering (velocity kick, sound, hitbox) go in `onEnter`, never in the code that decided to
  transition. Then every route into Attack behaves the same.
- Global interrupts (death, stun, cutscene) are checked before the switch:
  `if (this.hp <= 0 && this.state !== PState.Dead) return this.transition(PState.Dead);`

### 2. State objects: when states have their own data

When the switch grows past a screen or states need private fields, give each state a class.

```ts
interface State<T> {
  enter?(owner: T, from?: State<T>): void;
  update(owner: T, dt: number): State<T> | null;   // return next state or null to stay
  exit?(owner: T): void;
  readonly name: string;
}

class StateMachine<T> {
  current: State<T>;
  constructor(private owner: T, initial: State<T>) { this.current = initial; initial.enter?.(owner); }
  update(dt: number) {
    const next = this.current.update(this.owner, dt);
    if (next && next !== this.current) this.change(next);
  }
  change(next: State<T>) {
    this.current.exit?.(this.owner);
    const prev = this.current;
    this.current = next;
    next.enter?.(this.owner, prev);
    this.onChange?.(prev, next);           // hook for debug overlay, analytics, animation
  }
  onChange?: (from: State<T>, to: State<T>) => void;
}

class ChargeAttack implements State<Enemy> {
  name = "ChargeAttack";
  private elapsed = 0;                    // private data: lives and dies with the state
  enter(e: Enemy) { this.elapsed = 0; e.telegraph("charge"); }
  update(e: Enemy, dt: number) {
    this.elapsed += dt;
    if (this.elapsed < 0.6) return null;  // wind-up (starting value 0.6 s: readable for players)
    e.dashTowards(e.lastSeenTarget, dt);
    return this.elapsed > 1.4 ? new Recover() : null;
  }
}
```

Create a new state instance per transition when the state holds data (as above). Shared singleton instances
are fine for stateless states, but then data must live on the owner.

### 3. Hierarchical states: share behaviour without copy-paste

Run, Idle and Crouch all handle "fall off ledge" and "take hit". Put that in a parent `Grounded` state.

```ts
abstract class Grounded implements State<Player> {
  abstract name: string;
  update(p: Player, dt: number): State<Player> | null {
    if (p.hp <= 0) return new Dead();
    if (!p.grounded) return new Fall();
    if (p.input.jumpPressed) return new Jump();
    return this.updateGrounded(p, dt);    // child-specific logic only runs if parent didn't transition
  }
  protected abstract updateGrounded(p: Player, dt: number): State<Player> | null;
}

class Idle extends Grounded {
  name = "Grounded/Idle";
  protected updateGrounded(p: Player) { return p.input.moveX !== 0 ? new Run() : null; }
}
```

Inheritance works for two levels. For deeper hierarchies or when parents need their own enter/exit, use a
real HFSM: each state has an optional parent, `change()` exits up to the common ancestor and enters down to the
target. Keep depth at 3 or less; deeper is usually a sign you want a behaviour tree.

### 4. Pushdown automaton for menus and overlays

A stack answers "where do I go back to": Title > Options > Controls, or Gameplay > Pause > Inventory.

```ts
class ScreenStack {
  private stack: Screen[] = [];
  push(s: Screen) { this.top()?.pause(); this.stack.push(s); s.enter(); }
  pop() { const s = this.stack.pop(); s?.exit(); this.top()?.resume(); }
  replace(s: Screen) { this.stack.pop()?.exit(); this.stack.push(s); s.enter(); }
  top() { return this.stack[this.stack.length - 1]; }
  update(dt: number) {
    // update top always; lower screens only if the top is an overlay that lets them run
    for (let i = this.stack.length - 1; i >= 0; i--) {
      this.stack[i].update(dt);
      if (!this.stack[i].isTransparentToUpdate) break;
    }
  }
}
```

- `pause()`/`resume()` let gameplay freeze under the pause menu and continue exactly where it was.
- Draw from the bottom up to the first opaque screen so overlays show the game behind them.
- The same structure handles player states that interrupt and return ("stunned, then back to whatever I was
  doing"): push Stunned, pop when it ends.

### 5. Transition tables: data instead of code

For machines designers edit (doors, quests, simple NPCs), store legal transitions as data.

```ts
type DoorState = "Closed" | "Opening" | "Open" | "Closing" | "Locked";
type DoorEvent = "use" | "finished" | "unlock" | "lock";

const DOOR: Record<DoorState, Partial<Record<DoorEvent, DoorState>>> = {
  Locked:  { unlock: "Closed" },
  Closed:  { use: "Opening", lock: "Locked" },
  Opening: { finished: "Open" },
  Open:    { use: "Closing" },
  Closing: { finished: "Closed", use: "Opening" },   // reverse mid-swing
};

function fire(door: Door, ev: DoorEvent) {
  const next = DOOR[door.state][ev];
  if (!next) { log.debug(`door ${door.id}: ${ev} ignored in ${door.state}`); return false; }
  door.state = next;
  door.onEnter(next);
  return true;
}
```

Event-driven machines like this suit things that change rarely. Load the table from JSON so a test can assert
every state is reachable and no state is a dead end unless intended.

### 6. Debug overlay: make the state visible

Every machine should be able to show itself. This turns "it sometimes gets stuck" into a screenshot.

```ts
const history: string[] = [];             // ring buffer of the last 10 transitions
machine.onChange = (from, to) => {
  history.push(`${clock.tick} ${from.name} -> ${to.name}`);
  if (history.length > 10) history.shift();
};

function drawDebug(ctx: Ctx, e: Entity) {
  if (!debugFlags.states) return;           // toggle with a dev key (F3)
  ctx.text(e.x, e.y - 40, `${e.machine.current.name} ${e.stateTime.toFixed(2)}s`);
}
```

Also log transitions with entity id and tick in dev builds. In Godot draw with a `Label` child or
`draw_string`; in Unity use `OnGUI` or Gizmos `Handles.Label`; in Unreal `DrawDebugString` or the Gameplay
Debugger.

### 7. When to move to a behaviour tree (or something else)

| Sign | Move to |
|---|---|
| Transitions per state approaching the number of states (everything connects to everything) | Behaviour tree: priorities replace transitions |
| AI needs "try A, else B, else C" fallbacks and reusable sub-behaviours | Behaviour tree |
| Many options scored by circumstance (hunger, threat, ammo) | Utility AI |
| AI must plan multi-step sequences to reach goals | GOAP |
| Player controller, door, UI flow, weapon reload, boss phases | Stay with an FSM; these are naturally state-shaped |

Common hybrid: an FSM for high-level mode (Patrol, Combat, Flee) with a behaviour tree inside Combat. See
`enemy-ai` for those techniques.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player can attack while dead | Booleans checked independently instead of a single state | One state variable; global interrupt check before the switch |
| Hitbox stays active after being hit mid-attack | Cleanup in the attack's normal end, not in `exit` | All cleanup in `onExit`/`exit()`; it runs on every way out |
| Jump velocity applied twice / sound plays twice | Side effect in the deciding code and in `onEnter` | Side effects only in `onEnter` |
| State flickers between two states each frame | Two conditions both true; multiple transitions per update | Return after first transition; add hysteresis (enter at 5 m, leave at 7 m) |
| Back button goes to the wrong menu | Hard-coded "previous screen" | Pushdown stack |
| Animation and logic out of sync | Animator transitions decide gameplay state | Code FSM is the source of truth; it tells the animator what to play |
| Bug only reproduces sometimes | Can't see state history | Overlay plus transition ring buffer with tick numbers |
| Adding a state means editing ten others | Fully connected graph | Hierarchical states, or move to a behaviour tree |

## Done when

- [ ] Each entity has exactly one current-state value; the boolean flags it replaced are deleted.
- [ ] All state changes go through one transition function; enter/exit hooks own every side effect and cleanup.
- [ ] Interrupting each state (hit, death, pause) leaves no stray hitboxes, sounds or timers.
- [ ] A debug overlay shows current state and time-in-state, toggled by a dev key.
- [ ] Menus use a stack, and Back always returns to the screen that opened the current one.
- [ ] Data-driven tables have a test that every state is reachable and every non-final state has an exit.
