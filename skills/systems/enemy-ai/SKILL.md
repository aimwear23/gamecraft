---
name: enemy-ai
description: Design and build enemy and NPC AI that is fun to fight - choose between FSM, behaviour tree, utility AI and GOAP, pathfind with A* or a navmesh, move with steering behaviours, perceive with sight cones and hearing, and keep it fair and readable with telegraphs, reaction delays and attack tokens. Use when enemies feel dumb or unfair, "enemy AI", "make the enemy chase the player", "pathfinding", "line of sight", "patrol and alert", "enemies all attack at once", or choosing an AI architecture.
---

# Enemy AI

Good game AI is not smart, it is legible: the player can read what an enemy is about to do, react, and feel
clever for winning. Build it as three layers that you can test separately: **perception** (what does it know),
**decision** (what does it want), **movement** (how does it get there), with deliberate fairness rules on top.

## Check first

- Engine-neutral; examples are Python or TypeScript. Engine notes checked against Godot 4.4, Unity 6 with the
  AI Navigation package 2.x, Unreal 5.5.
- What does the engine give you? Godot `NavigationServer`/`NavigationAgent2D/3D`, Unity `NavMeshAgent` +
  `NavMeshSurface`, Unreal Navigation System + Behavior Trees/StateTree + AI Perception. Use the built-in
  navmesh in 3D; hand-written A* is mainly for grids, tile games and web/2D frameworks.
- Is the world a grid (tiles, tactics), open 2D, or 3D terrain? Grid: A* on tiles (script below). 3D: navmesh.
- How many agents at once? Over ~50 pathing agents, plan for time-slicing, shared flow fields or fewer repaths.
- Load the engine skill for APIs: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`,
  `bevy-ecs`, `pygame-ce`, `love2d`. For the FSM layer see `state-machines`.

## Playbook

### 1. Choose the decision architecture

| Technique | Pick it when | Cost |
|---|---|---|
| FSM | Under ~8 behaviours, clear modes (patrol, chase, attack, flee). Most action games. | Transitions explode as behaviours grow |
| Behaviour tree | Priorities and fallbacks ("attack, else take cover, else flank"), reusable subtrees, designers editing | More machinery; must re-evaluate carefully |
| Utility AI | Many options weighted by circumstance (survival sims, companions, The Sims-like needs) | Tuning curves takes time; less predictable |
| GOAP | Agents must chain actions to reach goals in changing worlds (get key, open door, attack) | Planner cost, hard to debug; overkill for most games |

Default: FSM for enemies with a handful of behaviours. Move up only when a sign from the table hits you.

### 2. Behaviour tree in 40 lines

```ts
type Status = "success" | "failure" | "running";
type Node = (ctx: Ctx, dt: number) => Status;

// Selector: try children in order until one doesn't fail (priorities / fallbacks)
const selector = (...kids: Node[]): Node => (c, dt) => {
  for (const k of kids) { const s = k(c, dt); if (s !== "failure") return s; }
  return "failure";
};
// Sequence: run children in order until one doesn't succeed (steps of a plan)
const sequence = (...kids: Node[]): Node => (c, dt) => {
  for (const k of kids) { const s = k(c, dt); if (s !== "success") return s; }
  return "success";
};
const cond = (f: (c: Ctx) => boolean): Node => c => (f(c) ? "success" : "failure");

const enemyBrain = selector(
  sequence(cond(c => c.self.hp < 0.25 * c.self.maxHp), fleeToCover),
  sequence(cond(c => c.canSeeTarget && c.distToTarget < 2), cond(c => c.hasAttackToken), meleeAttack),
  sequence(cond(c => c.canSeeTarget), chaseTarget),
  sequence(cond(c => c.lastKnownPos !== null), investigateLastKnown),
  patrol,
);
// Every AI tick: enemyBrain(ctx, dt)
```

This is a stateless tree: it re-evaluates from the root each tick, so higher priorities interrupt lower ones
automatically. Actions that started something (an attack animation) must handle being abandoned: track the
running action and call its `abort()` when a different branch wins. Tick the brain at 5-10 Hz (starting value),
not every frame; movement still updates every frame.

### 3. Utility AI in one function

```python
import math

def score_attack(ctx):  return (1.0 - ctx.dist / ctx.attack_range) * ctx.health_frac if ctx.sees_target else 0.0
def score_heal(ctx):    return (1.0 - ctx.health_frac) ** 2 if ctx.has_potion else 0.0   # urgent when low
def score_flee(ctx):    return 1.0 / (1.0 + math.exp(12 * (ctx.health_frac - 0.2))) # sigmoid: kicks in below ~20%
def score_wander(ctx):  return 0.1                                                    # floor: always an option

ACTIONS = {"attack": score_attack, "heal": score_heal, "flee": score_flee, "wander": score_wander}

def choose(ctx, current, commitment=0.15):
    scores = {name: f(ctx) for name, f in ACTIONS.items()}
    scores[current] = scores.get(current, 0) + commitment    # inertia: stop dithering between near-ties
    return max(scores, key=scores.get)
```

Keep every score in 0..1, shape inputs with curves (linear, quadratic, sigmoid), and show scores in a debug
overlay. Add a small random jitter only if you want personality; never let it pick a clearly bad option.

### 4. Pathfinding

**Grid A*:** `scripts/astar_grid.py` is a tested reference (4/8-way, weighted cells, no corner cutting,
deterministic tie-breaks). Port it to your language.

```
python3 scripts/astar_grid.py --demo                 # 4-way on a sample map, prints ASCII path
python3 scripts/astar_grid.py --demo --diagonal      # 8-way with octile heuristic
python3 scripts/astar_grid.py --map level.txt --diagonal --start 0,0 --goal 9,4
python3 scripts/astar_grid.py --self-test
```

Key correctness points (all in the script):
- Heuristic must never overestimate: Manhattan for 4-way, octile for 8-way, scaled by the cheapest cell cost.
- Use a binary heap with lazy deletion (skip already-closed nodes on pop); don't scan a list for the minimum.
- Block diagonal moves that clip a wall corner, or agents get stuck on corners.
- Break ties consistently (counter in the heap tuple) so the same query returns the same path.

**Navmesh (3D and open 2D):** use the engine's. Bake on load or at build time, give agents a radius that matches
their collider, and mark off-mesh links for jumps/ladders. Ask for a path, then follow it with steering.

**Performance rules:**
- Repath on events (target moved more than 1-2 m, path blocked), not every frame. Starting value: at most every
  0.25-0.5 s per agent.
- Spread requests: a queue that processes N path queries per frame.
- Many agents to one goal (tower defence, RTS): one Dijkstra flow field from the goal, each agent reads the
  gradient under it.
- Smooth grid paths: string-pull (drop waypoints while there is clear line of sight to the one after).

### 5. Steering: turning a path into movement

Path gives waypoints; steering gives smooth motion and local avoidance. Core: `seek`, `arrive` (slow near the
target), `separation` (don't overlap allies), `path follow`. Combine as weighted forces with a max speed and max
force. Full code and weights: [references/steering-and-perception.md](references/steering-and-perception.md).

```ts
function arrive(pos: V2, vel: V2, target: V2, maxSpeed: number, slowRadius: number): V2 {
  const to = sub(target, pos);
  const d = len(to);
  if (d < 0.01) return scale(vel, -1);                          // brake
  const speed = d < slowRadius ? maxSpeed * (d / slowRadius) : maxSpeed;
  return sub(scale(to, speed / d), vel);                        // desired velocity minus current
}
```

In engines: Godot `NavigationAgent` has built-in RVO avoidance (`avoidance_enabled`), Unity `NavMeshAgent`
does obstacle avoidance and steering, Unreal has RVO and Detour Crowd. Use theirs before writing your own.

### 6. Perception: what the enemy knows

Enemies should act on what they perceive, not on the player's true position. That single rule produces
stealth, flanking and "lost you" moments for free.

```ts
function canSee(self: Agent, target: Agent): boolean {
  const to = sub(target.pos, self.pos);
  const dist = len(to);
  if (dist > self.sightRange) return false;                     // starting value: 12 m
  const cosHalf = Math.cos((self.fovDeg * 0.5) * Math.PI / 180); // starting value: 110 deg FOV
  if (dot(normalize(to), self.forward) < cosHalf) return false;  // outside cone (dot product, no acos)
  return !raycastBlocked(self.eyePos, target.centerPos);         // walls block sight
}
```

- Awareness meter instead of instant detection: fill by `dt * rate`, faster when close or the target is lit,
  drain when unseen. States: Unaware > Suspicious (look, "huh?") > Alert (hunt) > Searching (last known
  position) > back to Unaware after a timeout.
- Hearing: gameplay events emit noise `{pos, radius}` (footstep 4 m, gunshot 30 m, as starting values). Agents
  inside the radius get a suspicion bump and a position to investigate. Check path distance, not straight-line,
  if walls should muffle sound.
- Memory: store `lastKnownPos` and `lastSeenTime`; search there before giving up.
- Run perception at 5-10 Hz and stagger agents across frames; raycasts are the expensive part.
- Unreal: AI Perception component (Sight, Hearing senses). Godot/Unity: write the function above with
  `PhysicsRayQueryParameters3D` / `Physics.Raycast`.

### 7. Fair and readable: the rules that make AI fun

1. **Telegraph every attack.** Wind-up animation, sound or flash before damage. Starting value: 0.4-0.8 s for
   melee, longer for big hits. The player should die to their mistake, not to surprise.
2. **Reaction time.** Delay before reacting to seeing the player: starting value 0.2-0.4 s. Humans cannot
   react in one frame; AI shouldn't.
3. **Attack tokens.** A shared pool limits how many enemies attack at once (starting value: 1-2 melee,
   2-3 ranged). Others circle, reposition or taunt. This is how brawlers feel crowded but fair.
4. **Intentional misses.** Ranged enemies miss the first shot or two, or aim at where the player was. Make
   accuracy rise the longer the player stays exposed.
5. **Bark their state.** "Where'd they go?", "Reloading!" tell the player what the AI knows. Barks are the
   cheapest readability tool (see `dialogue-and-quests`).
6. **Don't cheat visibly.** Using the true player position to make the AI dumber (or to find a hiding player)
   destroys trust once noticed. Small cheats for fun (rubber-banding pursuit speed off screen) are fine.
7. **Difficulty knobs, not new brains.** Expose reaction time, accuracy, aggression, token count. Tune those per
   difficulty.

### 8. Debug views

Draw sight cones, hearing radii, current path, current state/BT branch, utility scores and awareness value
above each agent, toggled with a dev key. Most "AI bugs" are perception bugs you can see instantly this way.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Enemy sees through walls | Cone test without a raycast, or ray hits its own collider | Raycast eye to target; exclude self; use a sight collision layer |
| Enemies stack on one spot | Same target point, no separation | Separation steering or engine avoidance; spread target slots around the player |
| Agents vibrate at waypoints | Seek overshoots; waypoint radius too small | `arrive` behaviour; advance when within radius (starting value: agent radius x 1.5) |
| Game stutters when many enemies chase | Every agent repaths every frame | Event-based repath, request queue, flow field for shared goals |
| Stuck on wall corners | Diagonal corner cutting, or agent radius larger than baked radius | Block corner cuts; bake navmesh with the real agent radius |
| AI dithers between two actions | Near-equal scores or conditions | Commitment bonus, hysteresis, minimum time in action |
| Combat feels unfair | No telegraphs, instant reaction, all attack at once | Section 7 rules |
| BT attack animation cut off oddly | Higher branch won, running action never aborted | Track running action, call abort/cleanup on switch |
| A* returns a weird long path | Heuristic overestimates (e.g., Euclidean x weight) | Admissible heuristic scaled by minimum cell cost |

## Done when

- [ ] Perception, decision and movement are separate functions or components, each testable alone.
- [ ] Enemies act on perceived information (last known position), visible in a debug overlay.
- [ ] Sight is blocked by walls; noises alert nearby enemies at sensible ranges.
- [ ] Every damaging attack has a telegraph; reaction delay and attack tokens are in place and tunable.
- [ ] Pathing handles an unreachable target without freezing or spamming queries.
- [ ] Frame time stays within budget with the maximum expected enemy count on screen (measure it).
- [ ] If A* was ported: it reproduces `astar_grid.py --demo` path costs (30.00 for 4-way, 28.24 for 8-way).
