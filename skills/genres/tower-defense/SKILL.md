---
name: tower-defense
description: Builds and balances a tower defense game - fixed paths versus player mazing, a JSON wave data format, enemy archetypes, tower targeting modes, gold economy curves and difficulty spikes, with a script that simulates income and spend per wave and flags waves the economy can't support. Use when the user says "make a tower defense", "wave design", "tower targeting first/last/strongest", "mazing", "TD economy", "this wave is too hard" or "balance my waves".
---

# Tower defense

A tower defense game is an economy puzzle wearing a combat costume: enemies bring gold, gold becomes towers, towers turn
into damage, and each wave asks whether the player converted well enough. Keep waves, enemies and towers as data, check
that data with a simulator before playtests, and most difficulty problems show up as numbers instead of complaints.

## Check first

- Fixed path or mazing? It changes pathfinding, tower placement rules and balance. Ask the user if it is not obvious.
- Where wave data lives now (hard-coded arrays, scriptable objects, JSON). Move it to one data file the simulator can
  read; the format in step 3 is what `scripts/wave_sim.py` expects.
- Map scale: path length in tiles and enemy speeds, which give time-in-range, the most important hidden number.
- Engine-neutral. Load `enemy-ai` (pathfinding/flow fields), `canvas-game-loop` or the engine's physics skill
  (`godot-character-2d`, `unity-physics`, `phaser-physics`) for movement, `game-juice` for hits and kills, and
  `save-systems` for level progress.
- Written for Python 3.9+ (the script uses the standard library only).

## Playbook

### 1. Paths versus mazing

| | Fixed path | Mazing (open field) |
|---|---|---|
| Player skill | Placement and tower choice | Path shaping plus placement |
| Pathfinding | Waypoint list or spline | Flow field from the exit, recomputed when a tower is placed |
| Hard rule | None | A placement that fully blocks the path is refused |
| Balance lever | Path length per map | Minimum and maximum path length the field allows |

For mazing, recompute one flow field (breadth-first from the exit over walkable cells) per placement, not per enemy.
Before confirming a placement, test it: place, run the BFS, and refuse if any spawn cannot reach the exit or any enemy
on the field would be enclosed. Show the predicted path as a line while placing.

### 2. Enemy archetypes

Start with 4-6 archetypes, each asking a different question of the defence:

| Archetype | Speed | HP | Question it asks |
|---|---|---|---|
| Grunt | 1.0x | 1x | Baseline damage |
| Runner | 1.8x | 0.4x | Coverage along the path, slow effects |
| Tank | 0.6x | 6x | Single-target DPS |
| Swarm | 1.2x | 0.2x, many | Splash damage |
| Armoured | 0.9x | 2x, flat armour | High-damage-per-hit towers |
| Flyer | 1.0x | 1x, ignores path | Anti-air coverage |

Bounty roughly proportional to `hp`, a little higher for awkward types so killing them feels worth it. Leak cost
(lives lost) 1 for normal enemies, 3-5 for tanks and bosses.

### 3. Wave data format

```json
{
  "_comment": "SAMPLE numbers. Generate a starter file with: python3 scripts/wave_sim.py --example",
  "start_gold": 250,
  "start_lives": 20,
  "interest": {"rate": 0.05, "cap": 50},
  "path_time_s": 25,
  "enemies": {"runner": {"hp": 30, "bounty": 3, "leak": 1}, "tank": {"hp": 600, "bounty": 40, "leak": 3}},
  "towers":  {"dart": {"cost": 100, "dps": 18}, "cannon": {"cost": 250, "dps": 50}},
  "waves": [
    {"spawns": [{"enemy": "runner", "count": 10}], "clear_bonus": 25},
    {"spawns": [{"enemy": "tank", "count": 2}], "clear_bonus": 40, "path_time_s": 30, "hp_mult": 1.1}
  ]
}
```

The game can add fields (spawn interval, lane, delay); the simulator ignores keys it does not use. `path_time_s` is
how long an enemy spends crossing the defended area; set it per wave when the map or speed changes.

### 4. Tower targeting modes

Implement targeting as a sort over enemies in range, chosen per tower:

```ts
type Mode = "first" | "last" | "strongest" | "weakest" | "closest";

function pickTarget(tower: Tower, enemies: Enemy[]): Enemy | undefined {
  const inRange = enemies.filter(e => dist2(e.pos, tower.pos) <= tower.range * tower.range && e.alive);
  if (inRange.length === 0) return undefined;
  const key: Record<Mode, (e: Enemy) => number> = {
    first:     e => -e.pathProgress,     // furthest along the path
    last:      e => e.pathProgress,
    strongest: e => -e.hp,
    weakest:   e => e.hp,
    closest:   e => dist2(e.pos, tower.pos),
  };
  const score = key[tower.mode];
  return inRange.reduce((best, e) => (score(e) < score(best) ? e : best));
}
```

- Default to `first`; it is what players expect.
- `pathProgress` is distance travelled along the path (or the flow-field distance to the exit, negated).
- Re-pick targets on a short timer (every 0.1-0.2 s) or when the current target dies or leaves range, not every frame.
- Projectiles that home should drop the target if it dies and continue straight, or they waste damage (overkill).
  Track "incoming damage" per enemy so towers skip targets that are already dead on arrival.

### 5. Economy curve

- Income per wave = bounties + clear bonus (+ interest on banked gold, capped). Interest rewards saving; a cap stops
  turtling.
- Starting gold buys 2-3 basic towers. Wave 1 should be beatable with what the starting gold buys.
- Tower cost per DPS should rise slowly with tier (better towers are slightly less efficient per gold but solve a
  specific archetype), otherwise players only buy one type.
- Upgrades: each level costs about 1.5x the previous and gives about 1.3-1.4x damage; selling refunds 70-80%.
- Total wave HP usually grows 10-20% per wave, with bounties growing a little slower, so the player has to become more
  efficient over time.

### 6. Difficulty spikes, on purpose

- Every 5th or 10th wave is a spike: a boss, a new archetype, or a mixed wave. Announce it in the wave preview.
- Before a new archetype, give the player a wave of slack (coverage well above 100%) so they can afford the counter.
- Never stack two new questions in one wave (new archetype plus a much bigger count).
- Show the next wave's composition before it starts; good TD is about preparation, not surprise.

### 7. Simulate the economy

`scripts/wave_sim.py` buys towers greedily (best DPS per gold first) with the gold available before each wave,
compares the damage those towers deal in `path_time_s` (scaled by an efficiency factor for overkill and range gaps)
against the wave's total HP, then pays bounties for the share killed. Waves where affordable damage falls short are
flagged.

```
python3 scripts/wave_sim.py --help
python3 scripts/wave_sim.py --example > waves.json        # sample file to start from
python3 scripts/wave_sim.py waves.json                    # table, exit 1 if any wave is flagged
python3 scripts/wave_sim.py waves.json --efficiency 0.5 --reserve 0.2 --json
```

Read the table: `cover` under 100% means the economy cannot buy enough damage for that wave even with perfect play,
so the wave will leak. Fix in this order: raise earlier bounties or clear bonuses (economy), lower the flagged wave's HP
or count (difficulty), add path time (map), lower tower costs (last, it changes everything). Aim for 110-160% cover on
normal waves and 95-110% on spike waves; the gap is what player skill (placement, targeting, upgrades) closes. Run with
`--efficiency 0.4` for a weak player and `0.8` for a strong one and show the user both.

The model ignores placement, range and splash. It answers "is it possible with this gold", not "is it fun".

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Players stack one tower type | That tower has the best DPS per gold against everything | Give each tower a niche (splash, armour piercing, anti-air) and raise its cost per DPS |
| Enemies walk through towers in mazing | Flow field not rebuilt after placement | Rebuild once per placement and validate before confirming |
| Towers waste shots on dying enemies | No incoming-damage tracking | Track pending damage and skip enemies that will die |
| Wave 1 is lost on a new map | Starting gold too low for that map's path length | Simulate per map with its own `path_time_s` |
| Late game is trivial | Bounties grow as fast as HP and interest has no cap | Grow HP faster than bounties; cap interest |
| Sudden wall at wave N | New archetype plus big count in one wave | Split the questions over two waves; add a slack wave before |
| Simulator says fine, players fail | Efficiency set too high | Re-run at 0.4-0.5 and compare with playtest leaks |

## Done when

- [ ] Enemies, towers and waves live in one data file the game and the simulator both read.
- [ ] Each archetype has a clear counter tower; targeting modes `first`, `last`, `strongest`, `weakest`, `closest` work.
- [ ] Mazing (if used) refuses placements that block every path, and the predicted path is shown.
- [ ] `scripts/wave_sim.py` runs on the real wave file at efficiency 0.4, 0.6 and 0.8; flagged waves were fixed or
      accepted by the user as intended spikes.
- [ ] Spike waves are previewed in game, and each new archetype has a slack wave before it.
