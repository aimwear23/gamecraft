---
name: top-down-shooter
description: Builds a top-down or twin-stick shooter - stick and mouse aiming with dead zones, bullet patterns, object pooling for thousands of bullets, a spawn director that paces enemies, hit feedback, and difficulty ramps. Use when the user says "twin-stick shooter", "top-down shooter", "bullet hell patterns", "too many bullets lag", "object pool for bullets", "enemy spawner", "waves of enemies" or "make shooting feel good".
---

# Top-down shooter

A top-down shooter runs on three loops at once: the player's move-and-aim loop, a flood of short-lived bullets, and a
director that decides how much pressure to apply right now. Make aiming forgiving, never allocate during play, and let
a director that reads the player's state choose spawns, rather than fixed timers, and the game can be both intense and
fair.

## Check first

- Input devices to support: gamepad twin-stick, mouse + keyboard, touch. Each needs its own aim path (step 1).
- How bullets exist now: one node/GameObject/sprite per bullet created and destroyed, or pooled. Count how many are
  alive at peak; over a few hundred, pooling and simple collision become mandatory.
- Collision approach: engine physics for everything, or engine physics for walls plus a custom circle check for
  bullets. Engine physics per bullet is the usual cause of slowdowns.
- Engine-neutral, TypeScript-style pseudocode. Load `godot-character-2d`, `unity-physics` or `phaser-physics` for
  bodies, `enemy-ai` for steering and chase behaviour, `game-juice` for feedback, `camera-systems` for shake and
  look-ahead, and `canvas-game-loop` for a plain web build.

## Playbook

### 1. Movement and aim

```ts
const MOVE = { speed: 220, accelTime: 0.06, decelTime: 0.08 };   // px/s and seconds
const DEADZONE = 0.2;           // radial, on the stick's magnitude

function stick(x: number, y: number): [number, number] {
  const mag = Math.hypot(x, y);
  if (mag < DEADZONE) return [0, 0];
  const scaled = Math.min(1, (mag - DEADZONE) / (1 - DEADZONE));   // rescale so output starts at 0
  return [(x / mag) * scaled, (y / mag) * scaled];
}
```

- Use a radial dead zone, not per-axis, or diagonals snap to the axes.
- Gamepad aim: keep the last non-zero right-stick direction when the stick returns to centre, so the player does not
  snap to aiming right. Fire when the right stick passes about 0.5 magnitude (twin-stick standard) or on a trigger.
- Mouse aim: aim at the cursor in world space (convert with the camera). Draw a crosshair; hide the OS cursor.
- Light aim assist for gamepad: if an enemy is within 8-12 degrees of the aim direction and in range, bend the shot
  towards it. Never on mouse.
- Movement uses accel/decel times like a platformer's run (short, 0.05-0.1 s). Facing follows aim, not movement.

### 2. Weapons as data

```ts
type Weapon = {
  fireRate: number;      // shots per second
  bulletSpeed: number;   // px/s
  damage: number;
  spreadDeg: number;     // random cone per shot
  count: number;         // bullets per shot (shotgun > 1)
  arcDeg: number;        // fixed fan width when count > 1
  lifetime: number;      // seconds
};
```

Fire on an accumulator so the rate is exact at any frame rate:

```ts
cooldown -= dt;
while (firing && cooldown <= 0) { fire(weapon); cooldown += 1 / weapon.fireRate; }
if (!firing) cooldown = Math.max(cooldown, 0);
```

### 3. Pool every bullet

Pre-allocate, recycle, never create or destroy during play.

```ts
class BulletPool {
  private x = new Float32Array(N); private y = new Float32Array(N);
  private vx = new Float32Array(N); private vy = new Float32Array(N);
  private life = new Float32Array(N); private alive = new Uint8Array(N);
  private free: number[] = Array.from({ length: N }, (_, i) => N - 1 - i);

  spawn(x: number, y: number, vx: number, vy: number, life: number) {
    const i = this.free.pop();
    if (i === undefined) return;                  // pool full: drop the shot, never allocate
    this.x[i] = x; this.y[i] = y; this.vx[i] = vx; this.vy[i] = vy; this.life[i] = life; this.alive[i] = 1;
  }
  update(dt: number) {
    for (let i = 0; i < N; i++) {
      if (!this.alive[i]) continue;
      this.x[i] += this.vx[i] * dt; this.y[i] += this.vy[i] * dt;
      if ((this.life[i] -= dt) <= 0 || outOfBounds(this.x[i], this.y[i])) this.kill(i);
    }
  }
  kill(i: number) { this.alive[i] = 0; this.free.push(i); }
}
```

- Size `N` from the measured peak plus 25%. Log when the pool runs dry during testing.
- Collide bullets with circles against a spatial grid (cell size about 2x the largest enemy radius), not with physics
  bodies. Walls: check the tile under the bullet's new position.
- Render with one batched draw (sprite batch, `MultiMesh`, GPU instancing, Phaser blitter/particles) rather than one
  object per bullet when counts are high.
- Pool enemies, pickups, particles and damage numbers the same way.

### 4. Bullet patterns

Patterns are functions of time that call `spawn`. Three building blocks cover most designs:

```ts
function ring(cx: number, cy: number, n: number, speed: number, offsetDeg = 0) {
  for (let k = 0; k < n; k++) {
    const a = ((offsetDeg + (360 * k) / n) * Math.PI) / 180;
    pool.spawn(cx, cy, Math.cos(a) * speed, Math.sin(a) * speed, 6);
  }
}
// Spiral: a ring of 1-4 bullets every 0.05 s with offset += 11 degrees each time.
// Aimed fan: 5 bullets across 40 degrees centred on the angle to the player.
```

Fairness rules for enemy bullets:
- Enemy bullets are slower than the player (40-70% of player speed) and visually distinct from player bullets.
- Player hitbox is smaller than the sprite (often 30-50% of it); show it while focusing/slow-moving if precision matters.
- Every pattern leaves a gap a player can see and reach. Telegraph big attacks 0.3-0.6 s ahead.
- Cap enemy bullets on screen; when the cap is reached, the director holds new attacks.

### 5. Spawn director

Instead of fixed timers, keep an intensity value and spend a budget:

```ts
let intensity = 0;                 // 0..1, rises with recent danger
let budget = 0;

function directorUpdate(dt: number, t: number) {
  intensity = Math.max(0, intensity - dt * 0.08);                 // cools down over ~12 s
  const rampPerSec = 0.5 + t / 120;                               // budget income grows over the run
  const relax = intensity > 0.75 ? 0.2 : 1;                       // back off when the player is under pressure
  budget += rampPerSec * relax * dt;

  if (budget >= 3 && aliveEnemies() < MAX_ENEMIES) {
    const pick = weightedPick(enemyTypes.filter(e => e.cost <= budget && e.minTime <= t));
    budget -= pick.cost;
    spawnOffscreen(pick, 1.15);    // just outside the camera, never on top of the player
  }
}
// On player damage: intensity += 0.3. On close calls (bullet within 20 px): intensity += 0.05.
```

- Spawn just outside the view, preferring the side the player is moving away from or behind cover, and never within
  about 3 player-widths of the player.
- Alternate build-up, peak and relief: after a peak (boss, swarm), give 10-20 s of low pressure with pickups.
- Load `enemy-ai` for chase, flank and keep-distance behaviours; mix 2-3 behaviours at once so the player must
  prioritise.

### 6. Hit feedback

For every hit, layer several small signals; each alone is weak:
- Enemy: white flash 1-2 frames, knockback 40-120 px/s along the bullet direction, a hit sound with random pitch
  (+-5%), damage number only if the design uses numbers.
- Kill: particles, a slightly longer sound, small screen shake (2-4 px, 0.1 s), and a hit-stop of 30-60 ms on big kills
  only.
- Player hurt: stronger shake, red vignette, brief invulnerability (0.6-1 s) with blinking.
- Weapon: muzzle flash, small recoil kick on the sprite and the camera along the aim direction.
Load `game-juice` and `camera-systems` for the implementations, and offer a screen-shake slider (including off).

### 7. Difficulty ramp

- Ramp by mixing, not only by HP: new enemy types (via `minTime`), faster spawn budget, more aggressive patterns, then
  modest HP scaling (5-10% per minute or per wave).
- Player power should grow too (upgrades, weapons), so difficulty is a race; check that the player's DPS curve stays
  close to enemy HP growth.
- Offer an assist option (bigger hitbox margin, slower bullets) rather than only a difficulty select at the start.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Frame drops with many bullets | Creating/destroying objects or one physics body per bullet | Pool with typed arrays; circle checks on a grid; batched draw |
| Aim snaps to the right on gamepad | Aim reset when stick is centred | Keep last non-zero aim direction |
| Diagonal movement faster | Input vector not normalised | Normalise and use a radial dead zone |
| Fire rate changes with FPS | One shot per frame when off cooldown | Cooldown accumulator with a while loop |
| Enemies spawn on the player | Spawn points inside the view or random anywhere | Spawn outside the camera with a minimum distance |
| Deaths feel unfair | Hitbox same as sprite, bullets too fast, no telegraph | Smaller hitbox, slower enemy bullets, telegraph attacks |
| Constant pressure tires players | Director never relaxes | Intensity value with relief periods |

## Done when

- [ ] Gamepad (radial dead zone, kept aim) and mouse aim both work; diagonal speed equals straight speed.
- [ ] Bullets, enemies and effects are pooled; peak bullet count runs at target frame rate on the target device.
- [ ] Enemy bullet patterns are telegraphed, slower than the player, visually distinct and leave visible gaps.
- [ ] A spawn director paces enemies with build-up and relief, spawning off-screen at a safe distance.
- [ ] Hits, kills and player damage each have layered feedback, and screen shake can be turned down or off.
