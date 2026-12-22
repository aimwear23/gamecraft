---
name: roguelike
description: Structures a roguelike or roguelite - run and floor structure, seeded procedural floors, permadeath with meta-progression, item pools and synergies, daily seeded runs, and balancing with automated run simulations. Use when the user says "make a roguelike", "roguelite run structure", "procedural dungeon floors", "permadeath", "meta progression", "item synergies", "daily run with a seed" or "the runs feel samey".
---

# Roguelike

A roguelike is a loop of short, different runs that the player loses and starts again. Variety comes from a seeded
generator, decisions come from choosing between items that combine, and long-term motivation comes from what survives
death. The one rule that holds it together: every random thing in a run comes from the run's seed, so any run can be
replayed exactly, shared, tested and balanced by simulation.

## Check first

- What survives death today, if anything (currency, unlocks, character upgrades)? This decides roguelike (nothing but
  knowledge) versus roguelite (meta-progression). Ask the user which they want; it is a design call.
- Where randomness comes from: search for `Math.random`, `randf`, `Random.Range`, `random.random`. Every call inside run
  logic must move to a seeded RNG object passed in (step 2).
- Turn-based or real-time, and how long a run should take (15-45 minutes is common). Floors and pacing follow that.
- Existing content counts: number of enemies, items, room templates. Under ~30 items, synergies matter more than count.
- Engine-neutral; code is TypeScript-style pseudocode. Load `procedural-generation` for floor algorithms,
  `enemy-ai` for monsters, `save-systems` for meta-progression and mid-run saves, and `game-juice` for pickups.

## Playbook

### 1. Run structure

Write the run as data before building it:

```ts
const RUN = {
  acts: 3,                 // each act ends in a boss
  floorsPerAct: 4,
  floor: { rooms: [8, 12], shops: 1, treasure: [1, 2], elites: [1, 2] },
  targetMinutes: 30,
};
```

Pacing rules that work as starting values:
- First floor is a tutorial in disguise: no elites, one guaranteed weapon or item.
- Every floor offers at least one choice of risk (elite, cursed chest, shortcut) for more reward.
- Power should feel ahead of the difficulty curve just after a boss, behind it just before the next boss.
- A full run is 30-60 meaningful decisions; count them in the design, not only the rooms.

### 2. Seeds and the RNG

Use one small, deterministic PRNG you own, not the engine's global one, so results match across platforms and
versions. Split it into streams so that adding a loot roll does not change the map:

```ts
class Rng {                              // mulberry32: fast, 32-bit state, fine for games (not crypto)
  constructor(private s: number) {}
  next(): number {
    let t = (this.s = (this.s + 0x6d2b79f5) | 0);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  int(lo: number, hi: number) { return lo + Math.floor(this.next() * (hi - lo + 1)); }
  pick<T>(a: T[]): T { return a[Math.floor(this.next() * a.length)]; }
}

function hashSeed(text: string): number {     // FNV-1a, turns "DAILY-2026-12-21" into a number
  let h = 0x811c9dc5;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 0x01000193);
  return h >>> 0;
}

function streams(runSeed: number) {
  return {
    map:   (floor: number) => new Rng(hashSeed(`${runSeed}:map:${floor}`)),
    loot:  (floor: number) => new Rng(hashSeed(`${runSeed}:loot:${floor}`)),
    combat: new Rng(hashSeed(`${runSeed}:combat`)),
  };
}
```

Show the seed on the pause and death screens and let players type one in. Store it in every bug report.

### 3. Procedural floors

Generate a room graph first, then fill rooms from hand-made templates. Hand-made rooms plus random arrangement is easier
to keep fun than fully random geometry.

1. Place the start and the exit (or boss) as far apart as the graph allows.
2. Grow a main path of 5-8 rooms, then branch side rooms off it (dead ends hold rewards).
3. Assign room types by rules: shop never adjacent to start, treasure in dead ends, elite off the main path.
4. Pick a template per room that fits its doors and type, then spawn enemies from a budget:
   `budget = 10 + 4 * floorIndex`, each enemy has a cost, spend until the budget is gone.
5. Validate: every room reachable, exit reachable without keys you cannot get, no room with zero exits. If validation
   fails, regenerate with the next sub-seed (`hashSeed(seed + ":retry:" + n)`), never loop forever.

Load `procedural-generation` for graph growth, BSP, cellular caves and template stitching.

### 4. Items and synergies

Item data, effect as small tagged modifiers rather than one-off code per item:

```ts
type Item = {
  id: string; rarity: "common" | "uncommon" | "rare"; tags: string[];  // e.g. ["fire", "projectile"]
  mods: { stat: string; op: "add" | "mul"; value: number }[];
  on?: { event: "hit" | "kill" | "hurt" | "roomClear"; effect: string; chance?: number }[];
};
```

- Synergies come from tags: an item that says "fire projectiles split" automatically combines with every fire source.
  Design items in pairs or trios that share a tag, and make sure each tag has 4+ items.
- Apply stat mods in a fixed order: all `add` then all `mul`, so pickup order never changes the result.
- Offer a choice of 2-3 items rather than one forced pickup; choice is where the skill is.
- Rarity weights as a starting point: common 60, uncommon 30, rare 10. Shift towards rare on later floors.
- Remove an item from the pool once taken (no duplicates) unless stacking is a designed feature.
- Guard against infinite loops: an `on hit` effect that deals damage must not trigger `on hit` again. Pass a depth
  counter and stop at 1.

### 5. Permadeath and meta-progression

- On death: show the seed, floor reached, cause of death, items taken, and what was earned for the meta layer.
- Meta-progression options, from least to most power creep: new items added to the pool, new characters, cosmetic,
  starting choices, flat stat upgrades. Prefer unlocks that add variety over raw stats; stat upgrades make early
  difficulty meaningless after a few hours.
- Write meta state separately from run state. Mid-run saves are "suspend": save on quit, delete on load, so they cannot
  be used to undo a death.

### 6. Daily runs

- Seed from the UTC date: `hashSeed("DAILY-" + yyyy_mm_dd)`. Same seed for everyone that day.
- Lock everything else that changes outcomes: character, unlocked items (use a fixed pool), game version. Put the game
  version in the seed string if a patch would change generation.
- One attempt per day if there is a leaderboard; record the run's input log or final state to check suspicious scores.

### 7. Balance by simulation

Write a headless run simulator that uses the same data and RNG streams, plays with a simple bot policy (greedy item
choice, always fight), and runs thousands of seeds:

```python
# sim_runs.py - sample shape; plug in your own game rules
import random, statistics, json

def play(seed, items, policy):
    rng = random.Random(seed)
    hp, power, floor = 100, 10, 0
    while hp > 0 and floor < 12:
        floor += 1
        offer = rng.sample(items, 3)
        power += policy(offer)["power"]
        hp -= max(0, 8 * floor - power) + rng.randint(0, 6)
    return floor

items = json.load(open("items.json"))
best = lambda offer: max(offer, key=lambda i: i["power"])
floors = [play(s, items, best) for s in range(5000)]
print("median floor", statistics.median(floors), "win rate", sum(f >= 12 for f in floors) / len(floors))
```

Read the results for: win rate per character (target set with the user, often 5-30% for a skilled bot), item pick rate
versus win rate when picked (outliers are over- or under-powered), and the floor where most runs die (a single spike
means a difficulty wall).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Same seed gives a different map | Global RNG used somewhere, or iteration over an unordered map/set | Pass the seeded stream in; sort keys before iterating |
| Adding a new item changes every map | Loot and map share one RNG stream | Split streams per purpose and per floor |
| Runs feel samey | Few templates or items without tags that interact | More room templates; design items in tagged groups |
| Late floors trivial after a few hours | Flat stat meta-upgrades | Shift meta rewards to unlocks; scale difficulty with an opt-in heat/ascension level |
| Game freezes on some seeds | Generator retries forever on a failed layout | Cap retries, fall back to a known-good layout |
| One item in every winning run | Overpowered or no counterplay | Check pick/win rates in the simulator and nerf or add a cost |
| Save-scumming deaths | Mid-run save kept after load | Delete the suspend save when it is loaded |

## Done when

- [ ] All run randomness comes from seeded streams; replaying a seed gives the same floors and loot (tested).
- [ ] The seed is shown on pause and death screens and can be entered.
- [ ] Floor generation validates reachability and has a retry cap with a fallback.
- [ ] Item effects are data with tags; stat mods apply in a fixed order; trigger chains are depth-limited.
- [ ] Meta state and run state are saved separately; quitting mid-run cannot undo a death.
- [ ] A headless simulator has run at least 1,000 seeds and its win rate and item stats were shown to the user.
