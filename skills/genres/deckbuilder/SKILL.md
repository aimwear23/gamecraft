---
name: deckbuilder
description: Builds the core of a deckbuilding card game - card data with a small effect interpreter, draw/hand/discard/exhaust piles, energy, status effects, a deterministic action queue for trigger ordering, reward pools, and balance testing by simulated battles. Use when the user says "make a deckbuilder", "card game like a roguelike deckbuilder", "card effects system", "draw and discard pile", "status effects like poison and block", "trigger order bug" or "balance my cards".
---

# Deckbuilder

A deckbuilder is a rules engine with cards as its data. If each card is written as code, a hundred cards become a
hundred special cases and trigger bugs; if each card is a short list of effect steps run by one small interpreter
through one action queue, cards are easy to add, triggers resolve in a predictable order, and the same engine can run
headless to balance the game by simulation.

## Check first

- Existing card definitions: code classes, scriptable objects, spreadsheets, JSON? Plan to move them to data that the
  interpreter in step 2 reads. Keep ids stable; saves and unlocks refer to them.
- Is randomness seeded? Shuffles, random targets and reward rolls should use one seeded RNG per run (see the
  `roguelike` skill for a small PRNG and seed streams).
- UI and rules separation: the rules engine must run with no rendering so it can be tested and simulated. Animations
  listen to events the engine emits.
- Engine-neutral, TypeScript for the engine. Load `roguelike` for run maps and meta-progression, `save-systems` for
  mid-run saves, `game-juice` for card play feedback.

## Playbook

### 1. Card data

```json
{
  "_comment": "SAMPLE cards",
  "strike":  {"name": "Strike", "cost": 1, "type": "attack", "target": "enemy", "rarity": "starter",
              "effects": [{"op": "damage", "amount": 6}]},
  "defend":  {"name": "Defend", "cost": 1, "type": "skill", "target": "self", "rarity": "starter",
              "effects": [{"op": "block", "amount": 5}]},
  "toxic_cut": {"name": "Toxic Cut", "cost": 1, "type": "attack", "target": "enemy", "rarity": "common",
              "effects": [{"op": "damage", "amount": 4}, {"op": "status", "id": "poison", "stacks": 3}]},
  "second_wind": {"name": "Second Wind", "cost": 0, "type": "skill", "target": "self", "rarity": "uncommon",
              "exhaust": true,
              "effects": [{"op": "draw", "amount": 2}, {"op": "energy", "amount": 1}]},
  "flurry": {"name": "Flurry", "cost": 2, "type": "attack", "target": "enemy", "rarity": "rare",
              "effects": [{"op": "repeat", "times": {"count": "hand"}, "do": [{"op": "damage", "amount": 2}]}]}
}
```

Keep the set of ops small (10-20). A new card should almost always be a new combination of existing ops, not a new op.
Values can be numbers or simple expressions like `{"count": "hand"}` or `{"stat": "block"}` resolved at run time.

### 2. A small interpreter

```ts
type Effect = { op: string; [k: string]: any };
type Ctx = { battle: Battle; source: Unit; target?: Unit; card?: CardInstance };

const OPS: Record<string, (e: Effect, c: Ctx) => void> = {
  damage: (e, c) => c.battle.queue.push({ kind: "damage", from: c.source, to: c.target!, amount: val(e.amount, c) }),
  block:  (e, c) => { c.source.block += val(e.amount, c); },
  draw:   (e, c) => c.battle.draw(val(e.amount, c)),
  energy: (e, c) => { c.battle.energy += val(e.amount, c); },
  status: (e, c) => addStatus(e.self ? c.source : c.target!, e.id, val(e.stacks, c), c.battle),
  repeat: (e, c) => { for (let i = 0; i < val(e.times, c); i++) run(e.do, c); },
};

function run(effects: Effect[], c: Ctx) {
  for (const e of effects) {
    const fn = OPS[e.op];
    if (!fn) throw new Error(`unknown op ${e.op} on card ${c.card?.id}`);
    fn(e, c);
  }
}

function val(v: any, c: Ctx): number {
  if (typeof v === "number") return v;
  if (v?.count === "hand") return c.battle.hand.length;
  if (v?.stat) return (c.source as any)[v.stat] ?? 0;
  throw new Error(`bad value ${JSON.stringify(v)}`);
}
```

Validate every card at load time: unknown ops, missing fields and bad value shapes should fail the build, not a battle.

### 3. Piles and the turn loop

Piles: `draw`, `hand`, `discard`, `exhaust` (removed for the battle). The deck outside battle is a separate list of
card instances; a battle copies it into the draw pile and shuffles.

```ts
draw(n: number) {
  for (let i = 0; i < n; i++) {
    if (this.drawPile.length === 0) {
      if (this.discard.length === 0) return;            // nothing left to draw
      this.drawPile = shuffle(this.discard, this.rng);  // reshuffle only when empty
      this.discard = [];
      this.emit("reshuffle");
    }
    if (this.hand.length >= HAND_LIMIT) { this.discard.push(this.drawPile.pop()!); continue; }
    this.hand.push(this.drawPile.pop()!);
  }
}
```

Starting values: 5 cards drawn per turn, hand limit 10, 3 energy per turn, unspent energy lost, block cleared at the
start of the owner's turn. Turn order: start-of-turn triggers, draw, player acts, end-of-turn triggers, discard hand
(except retained cards), enemies act (intents were shown last turn), loop.

Use a Fisher-Yates shuffle with the run's seeded RNG.

### 4. Status effects

Each status is data plus a few hook functions. Decide timing and stacking explicitly:

| Status (sample) | Stacking | When it acts | Decay |
|---|---|---|---|
| Poison | stacks add | start of owner's turn: lose HP = stacks | -1 per turn |
| Weak | duration adds | outgoing attack damage x0.75 | -1 at end of owner's turn |
| Vulnerable | duration adds | incoming attack damage x1.5 | -1 at end of owner's turn |
| Strength | stacks add | +stacks to each damage instance | permanent this battle |

Damage formula, applied in this fixed order: base + strength, then x weak (0.75), then x vulnerable (1.5), floor to an
integer, subtract block, then HP. Write it once in the damage action, never in cards.

### 5. Trigger ordering: one action queue

Every state change goes through one FIFO queue. Triggers (relics, statuses, "when you take damage" effects) push new
actions to the queue instead of acting immediately.

```ts
resolve() {
  let guard = 0;
  while (this.queue.length) {
    if (++guard > 1000) throw new Error("action loop: check for triggers that re-trigger themselves");
    const a = this.queue.shift()!;
    this.apply(a);                         // changes state
    this.emit(a.kind, a);                  // UI animates; listeners may push more actions
    for (const t of this.triggersFor(a))   // ordered by a fixed key, e.g. (priority, slot)
      t.react(a, this);
  }
}
```

- Order triggers by a stable key (priority, then the order they were gained). Never rely on dictionary iteration order.
- Decide and document: does a trigger's action run before the next card effect step, or after the whole card? FIFO
  (queue at the back) means after; push to the front for "immediately". Pick one default and use the other rarely.
- Deaths are checked after each action. A dying enemy's "on death" triggers go into the queue; the battle ends when
  the queue is empty and all enemies are dead.

### 6. Reward pools

- After a normal fight: choose 1 of 3 cards (or skip). Rarity weights as a start: common 60, uncommon 35, rare 5,
  with rare chance rising slowly each time a rare is not offered ("pity"), reset when one is.
- Draw the three offers without repeats. Weight towards cards that share tags with the player's deck a little (for
  example 1.3x), so builds can form without being forced.
- Always allow skipping; deck thinning is a real strategy. Offer card removal at shops.

### 7. Balance by simulation

Because the engine runs headless, simulate battles:
- Bot policy: play the affordable card with the best simple score (damage + block weighted by incoming intent), end
  turn when out of energy. It is not smart, but it is consistent, and relative numbers are what matter.
- For each card: run 2,000 battles of a starter deck plus that card against a fixed encounter set; compare win rate
  and average turns to the starter deck alone. Cards far above the rest of their rarity are outliers.
- Track per encounter: win rate, HP lost, turns. An early fight costing over 25-30% HP on average is too hard.
- Keep the simulator output in a CSV per build so balance changes can be compared over time.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Same card does different damage in similar situations | Modifiers applied in pickup order | One damage formula with a fixed order |
| Infinite loop on some combos | A trigger re-triggers itself | Loop guard in the queue; triggers ignore actions they caused |
| Relics fire in a different order after loading | Order from a hash map | Sort triggers by a stable key |
| Card draws nothing although discard is full | Reshuffle not done mid-draw | Reshuffle inside the draw loop when the pile empties |
| Shuffle differs on replay | Engine global random used | Seeded RNG passed into the battle |
| UI shows HP that the rules disagree with | UI changes state directly | Only actions change state; UI listens to events |
| New card needs engine edits | Op set too narrow or card written as code | Add a general op once, then express cards as data |

## Done when

- [ ] Cards are data, validated at load; unknown ops or bad values fail fast.
- [ ] Draw, hand, discard and exhaust piles work, including reshuffle mid-draw and the hand limit.
- [ ] All state changes go through one action queue with a loop guard and a stable trigger order.
- [ ] Status timing, stacking and decay are written down and the damage formula is in one place.
- [ ] Rules run headless; a simulator has run every card against the encounter set and outliers were shown to the user.
