---
name: metroidvania
description: Plans a metroidvania world - ability gating graph, interconnected map layout, backtracking shortcuts, save rooms, automated sequence-break and softlock checks, and minimap data with explored state. Use when the user says "make a metroidvania", "ability gates", "lock and key progression", "map design for backtracking", "shortcut doors", "where to put save rooms", "check for sequence breaks", "softlock" or "minimap".
---

# Metroidvania

A metroidvania is one connected world that opens up as the player gains movement abilities. The world is really a
graph: rooms are nodes, connections are edges, and each edge may need an ability. Keep that graph as data and check it
with a script, and you can answer the hard questions (can the player get stuck, can they skip the boss, is this area
reachable) before anyone playtests.

## Check first

- How rooms exist today: one scene per room, a single big tilemap, or a world file from a level editor (LDtk, Tiled,
  Godot scenes, Unity scenes). The world graph in step 2 should be generated from or kept next to that data.
- The ability list the user wants (double jump, dash, wall climb, swim, key items). Do not invent it; ask, and label any
  examples as samples.
- Save format: is there one yet? Abilities, opened shortcuts, collected items and explored map cells all need saving.
- Engine-neutral, with Python for the checker. Load `godot-character-2d` / `unity-physics` / `phaser-physics` for
  movement abilities, `save-systems` for persistence, `camera-systems` for room transitions and `enemy-ai` for bosses.

## Playbook

### 1. Abilities as gates and keys

Each ability opens one or more gate types. Design the gate so it is visible before the player can pass it: the
player should see a high ledge, a cracked wall or deep water and remember it.

| Gate type (sample) | Opened by | Visual tell |
|---|---|---|
| High ledge | double jump | ledge just above max single jump |
| Long gap | dash | gap wider than running jump |
| Cracked wall | bomb/heavy attack | distinct crack texture |
| Water | swim | water with no floor |
| Locked door | key item | coloured door frame |

Rules:
- Every ability opens at least 3 gates spread over different areas, including at least one in an area already visited.
- Each ability also adds to combat or traversal everywhere, not only at its gates.
- Abilities come in an order with 2-3 open options at a time where possible, so the world does not feel like a corridor.

### 2. Keep the world as a graph

```json
{
  "_comment": "SAMPLE world, replace with the real rooms",
  "start": "crash_site",
  "rooms": {
    "crash_site":  {"area": "caves", "save": true},
    "caves_hub":   {"area": "caves"},
    "dash_shrine": {"area": "caves", "grants": "dash"},
    "high_ledge":  {"area": "caves"},
    "tower_base":  {"area": "tower", "save": true},
    "jump_altar":  {"area": "tower", "grants": "double_jump"},
    "boss_1":      {"area": "tower", "boss": true}
  },
  "edges": [
    ["crash_site", "caves_hub", []],
    ["caves_hub", "dash_shrine", []],
    ["caves_hub", "tower_base", ["dash"]],
    ["tower_base", "jump_altar", []],
    ["caves_hub", "high_ledge", ["double_jump"]],
    ["tower_base", "boss_1", ["double_jump"]],
    ["high_ledge", "crash_site", [], "oneway"]
  ]
}
```

Edges are two-way unless marked `oneway`. A requirement list means "needs all of these". Shortcut doors that open from
one side are a one-way edge until opened, then a two-way edge (track their state in the save).

### 3. Check reachability, order and softlocks

Run this every time the graph changes:

```python
# world_check.py - reads the world JSON above
import json, sys
from collections import deque

def reachable(world, have):
    adj = {}
    for e in world["edges"]:
        a, b, req = e[0], e[1], set(e[2])
        oneway = len(e) > 3 and e[3] == "oneway"
        adj.setdefault(a, []).append((b, req))
        if not oneway:
            adj.setdefault(b, []).append((a, req))
    seen, q = {world["start"]}, deque([world["start"]])
    while q:
        r = q.popleft()
        for n, req in adj.get(r, []):
            if n not in seen and req <= have:
                seen.add(n); q.append(n)
    return seen

def progression(world):
    have, order = set(), []
    while True:
        rooms = reachable(world, have)
        new = {world["rooms"][r]["grants"] for r in rooms if "grants" in world["rooms"][r]} - have
        if not new:
            return have, rooms, order
        order.append(sorted(new)); have |= new

world = json.load(open(sys.argv[1]))
have, rooms, order = progression(world)
print("ability order (each step lists what is available at once):", order)
missing = set(world["rooms"]) - rooms
print("unreachable rooms:", sorted(missing) or "none")
sys.exit(1 if missing else 0)
```

Add these checks as the world grows:
- **Softlock:** for every room the player can reach, can they still get back to a save room? Run `reachable` from that
  room with the abilities they would have there; a one-way drop into an area with no exit is a softlock.
- **Boss skip:** remove the boss room's outgoing edges from the graph and confirm the next ability is unreachable.
- **Intended breaks:** model known tricks (damage boost, wall clip) as fake abilities like `tech_dash_jump`, add them to
  `have`, and list which gates fall. Decide with the user whether each break stays as a reward for experts or gets
  closed.

### 4. Map layout and backtracking

- Draw areas as blocks on a grid first (one cell = one screen). Each area has a distinct look, music and a hub room.
- Loops beat dead ends: after a new ability, the path should lead forward and come back to a known hub through a
  shortcut, not force the player to walk the whole way back.
- Shortcuts: a door or lift that opens only from the far side. The player sees it locked early and opens it later from
  behind, cutting a long walk to seconds. Aim for one per area.
- Backtracking budget: returning to an old gate should take under about 2 minutes from the nearest save or fast-travel
  point. Add fast travel once the world has more than 4-5 areas.
- Items behind old gates should be worth the trip: health/energy upgrades, map pieces, lore. Count them per area so
  revisits always pay.

### 5. Save rooms

- One save room roughly every 3-6 minutes of new exploration, at area entrances, before bosses and after long one-way
  sections.
- Saving restores health, so their spacing sets difficulty; space them wider on purpose for hard areas.
- Save the full progression state: abilities, keys, opened shortcuts, collected pickups (by stable id, never by array
  index), boss flags, explored map cells, current save room.

```ts
type Save = {
  version: number; room: string; abilities: string[]; flags: Record<string, boolean>;  // "shortcut_tower_lift": true
  pickups: string[];                       // ids like "caves_hub/heart_1"
  explored: Record<string, string>;        // room id -> bitmask of explored cells as base64 or hex
};
```

### 6. Minimap data

Store the map as cells, generated from room bounds, so the minimap is never drawn by hand:

```ts
type MapCell = { room: string; gx: number; gy: number;            // world grid position
                 walls: number;                                  // bitmask: 1=N 2=E 4=S 8=W
                 doors: number;                                  // same bits, where a door is
                 icon?: "save" | "boss" | "item" | "shortcut" };
```

- Mark a cell explored when the player's centre enters it, not when the room loads.
- Three states: unknown (hidden), mapped (from a map pickup, drawn faint), explored (drawn full).
- Show icons only for things the player has seen. Item markers that disappear when collected help completionists.
- Gate colours on the map (a blue door edge) remind the player what ability opens it.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player stuck with no way out | One-way drop into an area that needs an ability they lack | Run the softlock check; add an exit or move the drop |
| Boss can be skipped by accident | Second route to the next ability bypasses the boss room | Boss-skip check; gate the other route |
| Players forget where gates were | Gates not visible or not shown on the map | Clear visual tell; draw gate markers on explored cells |
| Backtracking feels like a chore | No shortcuts, no fast travel, empty revisits | Add one shortcut per area and rewards behind old gates |
| Collected items respawn after an update | Pickups saved by array index | Save stable string ids |
| Minimap and level disagree | Map drawn by hand | Generate cells from room bounds at build time |

## Done when

- [ ] The world graph exists as data and matches the rooms in the project.
- [ ] The checker passes: no unreachable rooms, ability order matches the plan, boss-skip and softlock checks pass.
- [ ] Each known sequence break is listed and the user decided to keep or close it.
- [ ] Every ability opens at least 3 gates, each gate has a visible tell, and each area has a shortcut.
- [ ] Save rooms sit at area entrances and before bosses; the save holds abilities, flags, pickup ids and explored cells.
- [ ] The minimap is generated from room data and shows unknown, mapped and explored states.
