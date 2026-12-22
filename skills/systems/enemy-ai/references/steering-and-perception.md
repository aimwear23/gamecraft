# Steering behaviours and perception: full reference

Read this when you implement your own movement (2D frameworks, custom engines) or tune perception. Engines
with a navmesh agent already do seek/arrive/avoidance; use these only for custom movement or flocking.

## Vector helpers (TypeScript)

```ts
type V2 = { x: number; y: number };
const v = (x: number, y: number): V2 => ({ x, y });
const add = (a: V2, b: V2) => v(a.x + b.x, a.y + b.y);
const sub = (a: V2, b: V2) => v(a.x - b.x, a.y - b.y);
const scale = (a: V2, s: number) => v(a.x * s, a.y * s);
const len = (a: V2) => Math.hypot(a.x, a.y);
const dot = (a: V2, b: V2) => a.x * b.x + a.y * b.y;
const normalize = (a: V2) => { const l = len(a); return l > 1e-6 ? scale(a, 1 / l) : v(0, 0); };
const truncate = (a: V2, max: number) => { const l = len(a); return l > max ? scale(a, max / l) : a; };
```

## The agent model

Each behaviour returns a **steering force**: desired velocity minus current velocity. Forces are summed with
weights, clamped to `maxForce`, applied as acceleration, and velocity is clamped to `maxSpeed`. Run this in the
fixed step (see `game-loop-and-timing`).

```ts
interface Agent { pos: V2; vel: V2; maxSpeed: number; maxForce: number; radius: number; }

function integrate(a: Agent, force: V2, dt: number) {
  const accel = truncate(force, a.maxForce);        // mass = 1
  a.vel = truncate(add(a.vel, scale(accel, dt)), a.maxSpeed);
  a.pos = add(a.pos, scale(a.vel, dt));
}
```

Starting values for a human-sized 2D enemy in pixels: `maxSpeed` 140 px/s, `maxForce` 600 px/s². Higher
`maxForce` means snappier turns; lower means floaty, vehicle-like motion.

## Behaviours

```ts
function seek(a: Agent, target: V2): V2 {
  const desired = scale(normalize(sub(target, a.pos)), a.maxSpeed);
  return sub(desired, a.vel);
}

function flee(a: Agent, threat: V2, panicRadius = 200): V2 {
  const away = sub(a.pos, threat);
  if (len(away) > panicRadius) return v(0, 0);
  return sub(scale(normalize(away), a.maxSpeed), a.vel);
}

function arrive(a: Agent, target: V2, slowRadius = 80): V2 {
  const to = sub(target, a.pos);
  const d = len(to);
  if (d < 1) return scale(a.vel, -1);
  const speed = d < slowRadius ? a.maxSpeed * (d / slowRadius) : a.maxSpeed;
  return sub(scale(to, speed / d), a.vel);
}

// Pursue: seek where the target will be, not where it is
function pursue(a: Agent, t: Agent): V2 {
  const lookAhead = len(sub(t.pos, a.pos)) / (a.maxSpeed + len(t.vel));
  return seek(a, add(t.pos, scale(t.vel, lookAhead)));
}

// Separation: push away from close neighbours, stronger when closer
function separation(a: Agent, neighbours: Agent[], desiredGap = 2.5): V2 {
  let force = v(0, 0);
  for (const n of neighbours) {
    if (n === a) continue;
    const away = sub(a.pos, n.pos);
    const d = len(away);
    const minD = (a.radius + n.radius) * desiredGap * 0.5;
    if (d > 0 && d < minD) force = add(force, scale(normalize(away), (minD - d) / minD));
  }
  return scale(force, a.maxForce);
}

// Path following: head for the current waypoint, advance when close, arrive at the last one
function followPath(a: Agent, path: V2[], state: { i: number }, reachRadius: number): V2 {
  if (state.i >= path.length) return arrive(a, path[path.length - 1]);
  if (len(sub(path[state.i], a.pos)) < reachRadius) state.i++;
  return state.i >= path.length - 1
    ? arrive(a, path[path.length - 1])
    : seek(a, path[Math.min(state.i, path.length - 1)]);
}

// Wander: smooth random roaming. Keep wanderAngle per agent; use the cosmetic RNG.
function wander(a: Agent, s: { angle: number }, rng: () => number): V2 {
  s.angle += (rng() - 0.5) * 0.6;                        // jitter per step (starting value)
  const ahead = add(a.pos, scale(normalize(a.vel.x || a.vel.y ? a.vel : v(1, 0)), 60));
  const offset = v(Math.cos(s.angle) * 30, Math.sin(s.angle) * 30);
  return seek(a, add(ahead, offset));
}
```

## Combining

```ts
const force =
  add(add(scale(followPath(a, path, ps, a.radius * 1.5), 1.0),
          scale(separation(a, nearby, 2.5), 1.5)),       // separation wins over path when crowded
      scale(avoidWalls(a, walls), 2.0));                 // walls win over everything
integrate(a, force, dt);
```

Weighted sum is simple but behaviours can cancel each other (agent stalls between two pulls). If that happens,
use **priority blending**: add forces in priority order and stop once the accumulated magnitude reaches
`maxForce`.

Neighbour queries: never loop over all agents for each agent beyond ~100 agents. Use a uniform spatial hash
(cell size = largest query radius) and only check the 9 surrounding cells.

## Flocking (boids)

Separation + alignment (match neighbours' average velocity) + cohesion (seek neighbours' average position).
Starting weights 1.5 / 1.0 / 1.0, neighbour radius about 5 agent radii. Good for birds, fish, swarms; bad for
enemies that need to look intentional.

## Perception details

### Sight cone in 3D

Same dot-product test as 2D, using the eye's forward vector. Raycast to two or three points on the target
(head, chest, feet) and count partial visibility: seeing only the head fills the awareness meter slower.

### Awareness meter

```ts
// called at perception rate; returns updated awareness in 0..1
function updateAwareness(aw: number, seen: boolean, dist: number, range: number, dt: number) {
  if (seen) {
    const closeness = 1 - Math.min(dist / range, 1);        // 0 far .. 1 adjacent
    const rate = 0.5 + 2.5 * closeness;                     // starting values: 2 s far, 0.33 s close
    return Math.min(1, aw + rate * dt);
  }
  return Math.max(0, aw - 0.25 * dt);                       // forget over about 4 s
}
// thresholds (starting values): > 0.3 Suspicious, >= 1.0 Alert
```

Show the meter to the player (an icon filling over the enemy's head). Visible stealth rules are what make
stealth games fair.

### Hearing

```ts
interface Noise { pos: V2; radius: number; loudness: number; source: "footstep" | "gunshot" | "object" }
function hear(agent: Agent, n: Noise): number {
  const d = len(sub(n.pos, agent.pos));
  if (d > n.radius) return 0;
  return n.loudness * (1 - d / n.radius);                   // add to suspicion, store n.pos to investigate
}
```

Emit noises from gameplay code (footsteps by movement speed, landing, weapons, thrown objects) into a list the
perception pass reads once per tick. Thrown-object distractions come for free.

### Team knowledge

When one enemy goes Alert, it can share `lastKnownPos` with allies within a radius after a short delay
(starting value 1 s) and a bark ("Over here!"). Instant global alerts feel like cheating.
