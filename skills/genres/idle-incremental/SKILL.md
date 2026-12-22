---
name: idle-incremental
description: Builds the maths of an idle or incremental game - big-number storage and formatting, exponential cost scaling with bulk-buy formulas, prestige currency and resets, safe offline progress, and pacing curves, with a script that prints time-to-buy for N generators and flags plateaus. Use when the user says "make an idle game", "clicker game", "incremental game", "numbers overflow to Infinity", "cost scaling formula", "buy max", "prestige system", "offline earnings" or "the game gets too slow".
---

# Idle / incremental

An idle game is a pacing curve: costs grow exponentially, production grows by adding and multiplying generators, and
the player feels progress as long as the next purchase is never too far away. Write the core as a few closed-form
formulas (cost, bulk cost, max affordable, prestige gain), keep numbers in a type that cannot overflow, and check the
curve with a simulation before players find the walls.

## Check first

- How currency is stored now. JavaScript `number` and C# `double` overflow to `Infinity` near 1.8e308; `int`/`long`
  overflow far sooner. Decide early (step 1) because changing number types later touches every system and the save.
- Tick model: fixed tick (for example 10 per second) or delta time per frame. Production must be computed from elapsed
  time, never from frame count.
- Where the save lives and whether it stores a timestamp (needed for offline progress).
- Engine-neutral; code in TypeScript. Load `save-systems` for persistence, `game-juice` for number pops, and
  `canvas-game-loop` (web) or the engine skill for the tick loop.
- The script needs Python 3.9+ (standard library only).

## Playbook

### 1. Big numbers

- If the design tops out below about 1e300, plain doubles are fine and much faster. Most games pass that only with
  prestige layers.
- Beyond that, store mantissa and exponent: `{ m: number, e: number }` with `1 <= m < 10`. Do maths in log space:

```ts
class Big {
  constructor(public m: number, public e: number) { this.norm(); }
  static of(x: number) { return x === 0 ? new Big(0, 0) : new Big(x, 0); }
  norm() {
    if (this.m === 0) { this.e = 0; return this; }
    const k = Math.floor(Math.log10(Math.abs(this.m)));
    this.m /= 10 ** k; this.e += k; return this;
  }
  mul(o: Big) { return new Big(this.m * o.m, this.e + o.e); }
  div(o: Big) { return new Big(this.m / o.m, this.e - o.e); }
  add(o: Big) {
    if (this.m === 0) return o; if (o.m === 0) return this;
    const [a, b] = this.e >= o.e ? [this, o] : [o, this];
    const d = a.e - b.e;
    return d > 15 ? a : new Big(a.m + b.m / 10 ** d, a.e);   // b too small to matter
  }
  log10() { return Math.log10(this.m) + this.e; }
  gte(o: Big) { return this.log10() >= o.log10(); }          // fine for positive values
  toJSON() { return `${this.m}e${this.e}`; }                 // save as text, never as a double
}
```

- Format for players: suffixes up to about 1e33 (K, M, B, T, Qa, Qi, Sx, Sp, Oc, No, Dc), then scientific
  (`1.23e45`). Offer a setting for scientific or engineering notation; many players prefer it.
- Show 3 significant digits. Do not show more precision than the number really has.

### 2. Exponential cost scaling and bulk buying

Price of the next generator when you own `n`: `price(n) = base * r^n`. Common `r` is 1.07-1.15; lower `r` makes buying
many of one generator worthwhile for longer.

```ts
// Cost of buying k more when you own n: geometric series.
function bulkCost(base: number, r: number, n: number, k: number): number {
  return base * r ** n * (r ** k - 1) / (r - 1);
}

// Largest k you can afford with cash c.
function maxAffordable(base: number, r: number, n: number, c: number): number {
  return Math.floor(Math.log((c * (r - 1)) / (base * r ** n) + 1) / Math.log(r));
}
```

Use these for the Buy x10 / x100 / Max buttons instead of looping one purchase at a time. With `Big`, do the same in
log10 space.

Tier ladder as a starting point: each tier costs 10-15x the previous to unlock and produces 6-10x as much. A milestone
multiplier (x2 production at 25, 50, 100 owned) gives the player targets and breaks up the curve.

### 3. Production and the tick

```ts
function tick(state: State, dt: number) {               // dt in seconds
  let rate = 0;
  for (const g of state.generators) rate += g.owned * g.baseProd * g.mult;
  rate *= state.globalMult * prestigeMult(state.prestige);
  state.cash += rate * dt;
  state.lifetimeEarned += rate * dt;
}
```

Clamp `dt` per frame (for example to 1 s) and hand larger gaps to offline progress, so a paused tab does not run a
giant single step through game logic with side effects.

### 4. Prestige

A prestige resets most progress in exchange for a permanent multiplier. Gain should grow slower than the earnings that
produce it, usually as a root of lifetime earnings:

```ts
// Sample curve: first prestige point at 1e9 lifetime earnings, square-root growth after that.
function prestigeGain(lifetime: number, alreadyHave: number): number {
  return Math.max(0, Math.floor(Math.sqrt(lifetime / 1e9)) - alreadyHave);
}
function prestigeMult(points: number): number { return 1 + 0.1 * points; }   // +10% per point
```

- Root exponent 0.5 is gentle; 0.3-0.4 makes each prestige level take longer. Pick the first-prestige threshold so it
  arrives after about 1-2 hours of play, then check the new run reaches the old peak noticeably faster (aim for 2-4x).
- Show the gain the player would get right now, and how it changes, before they confirm.
- Say exactly what resets and what stays, on the confirm screen.
- Later layers repeat the pattern on prestige points (prestige of prestige) once the first layer slows.

### 5. Offline progress

```ts
function applyOffline(state: State, nowMs: number) {
  const elapsed = (nowMs - state.lastSavedMs) / 1000;
  if (!(elapsed > 0)) return;                          // clock moved backwards or NaN: grant nothing
  const capped = Math.min(elapsed, OFFLINE_CAP_S);     // e.g. 8-12 hours
  const earned = currentRate(state) * capped * OFFLINE_EFFICIENCY;   // e.g. 0.5-1.0
  state.cash += earned;
  showWelcomeBack(capped, earned);
}
```

- Save `lastSavedMs` with every autosave (every 10-30 s) and on page hide / app pause.
- Use the production rate at save time; simulating every purchase offline is not needed unless automation buys things.
- Cap the time and say so ("Offline earnings are capped at 8 hours"). The cap is also the main guard against clock
  tampering for a single-player game; for online leaderboards, use server time.

### 6. Pacing curve and plateau check

Targets that work as starting values: something new to buy every 10-30 s in the first minutes, a new tier or upgrade
every 2-5 minutes in the first hour, and income doubling time growing slowly. A sudden jump in doubling time is a wall;
put a new tier, an upgrade, or the first prestige just before it.

`scripts/idle_curve.py` simulates a player buying generators with the best payback and prints tier unlock times, income
doubling times and plateaus:

```
python3 scripts/idle_curve.py --help
python3 scripts/idle_curve.py --generators 5 --base-cost 10 --cost-step 12 --growth 1.15 \
        --base-prod 0.5 --prod-step 8 --horizon 21600
python3 scripts/idle_curve.py --generators 8 --growth 1.07 --every 50 --json
```

A plateau is a doubling that takes more than `--plateau-factor` (default 2.5) times as long as the previous one. The
script exits 1 when it finds plateaus or a tier that never unlocks within the horizon. Plateaus late in a run are
expected; that is where prestige goes. Plateaus in the first 30 minutes usually mean the cost step between tiers is
too large compared with the production step. Upgrades and multipliers are not modelled; run it on the bare generator
ladder, then account for upgrades by hand.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Currency shows `Infinity` or `NaN` | Double overflow past ~1.8e308, or `0 * Infinity` | Mantissa/exponent type; guard divisions |
| Save corrupts large numbers | Big values written as JSON doubles | Save as strings and parse back |
| Buy Max freezes the game | Looping one purchase at a time | Closed-form `maxAffordable` and `bulkCost` |
| Huge offline earnings after changing the system clock | Uncapped elapsed time | Cap offline time; ignore negative elapsed |
| Production speed depends on frame rate | Income added per frame | Multiply by `dt` in seconds |
| Players quit at the same point | Doubling time jumps (wall) | Run `idle_curve.py`; add a tier, upgrade or prestige before it |
| Prestige never feels worth it | Gain too small or multiplier too weak | Show projected gain; tune so a new run reaches the old peak 2-4x faster |

## Done when

- [ ] The number type cannot overflow for the planned range, and saves store big numbers as text.
- [ ] Costs use `base * r^n`; Buy x10/x100/Max use the closed-form formulas.
- [ ] Production depends on elapsed time; large gaps go through offline progress with a cap and a negative-time guard.
- [ ] Prestige shows projected gain and exactly what resets; the first prestige lands at the time the user chose.
- [ ] `scripts/idle_curve.py` has been run on the real generator numbers and early plateaus were fixed or accepted.
