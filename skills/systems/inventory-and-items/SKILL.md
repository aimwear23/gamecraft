---
name: inventory-and-items
description: Build an item and inventory system that stays correct and saveable - item definitions as data versus item instances with their own state, stacking rules, slot grids, equipment slots, crafting recipes in JSON, serialization by id, and UI that updates through events instead of polling. Use when adding an inventory, "item system", stackable items, hotbar, equipment or gear slots, crafting, loot with random stats, "items duplicate when I drag them", or inventory UI that gets out of sync.
---

# Inventory and items

Split every item into two things: a **definition** (what a Health Potion is: name, icon, max stack, effects;
shared, read-only, authored as data) and an **instance** (this particular stack of 3 potions, or this sword with
37 durability and a fire affix). The inventory stores only instances, instances point to definitions by a
stable string id, and all changes go through a few functions that emit events the UI listens to.

## Check first

- Engine-neutral; examples are TypeScript. Engine notes checked against Godot 4.4, Unity 6, Unreal 5.5.
- Where are item definitions now? Look for hard-coded item classes, JSON files, Godot `.tres` Resources, Unity
  ScriptableObjects or Unreal Data Assets/DataTables. Keep the project's authoring format; the instance and
  inventory code below works with any.
- What kind of inventory does the design call for: a list (RPG with weight limit), fixed slots (survival
  hotbar), a grid with item sizes (Diablo-style), or unlimited by category (JRPG)? This skill builds fixed
  slots; the other shapes change only `add()` placement.
- Is it multiplayer? Then the server owns inventory and clients send requests (see `multiplayer-netcode`).
- Is there a save system? Instances must serialize (see `save-systems`).

## Playbook

### 1. Definitions as data

```json
{
  "potion_health": { "name": "item.potion_health.name", "icon": "icons/potion_red.png",
                     "maxStack": 20, "tags": ["consumable"], "use": { "heal": 50 } },
  "sword_iron":    { "name": "item.sword_iron.name", "icon": "icons/sword_iron.png",
                     "maxStack": 1, "tags": ["weapon", "melee"], "equipSlot": "main_hand",
                     "stats": { "damage": 12 }, "maxDurability": 100 },
  "wood":          { "name": "item.wood.name", "icon": "icons/wood.png", "maxStack": 99, "tags": ["material"] }
}
```

(Sample data. Item names and numbers come from the game's design.)

```ts
interface ItemDef {
  id: string; name: string; icon: string; maxStack: number; tags: string[];
  equipSlot?: EquipSlot; stats?: Record<string, number>; maxDurability?: number;
  use?: Record<string, number>;
}
const ITEM_DB = new Map<string, ItemDef>();
function loadItemDefs(json: Record<string, Omit<ItemDef, "id">>) {
  for (const [id, d] of Object.entries(json)) {
    if (d.maxStack < 1) throw new Error(`${id}: maxStack must be >= 1`);
    if (d.maxDurability && d.maxStack !== 1) throw new Error(`${id}: items with durability can't stack`);
    ITEM_DB.set(id, { id, ...d });
  }
}
const def = (id: string) => ITEM_DB.get(id) ?? (() => { throw new Error(`unknown item ${id}`); })();
```

- Ids are stable strings (`"sword_iron"`), never array indexes or engine asset paths. Renaming a file must not
  break saves. If an id must change, keep an alias table for old saves.
- `name` is a localization key, not display text.
- Validate the whole database at load and fail loudly: duplicate ids, missing icons, unknown tags.

### 2. Instances

```ts
interface ItemStack {
  defId: string;
  count: number;
  // per-instance state; omit for plain stackables
  uid?: string;                       // only for unique items (traded, tracked, enchanted)
  durability?: number;
  affixes?: { stat: string; value: number }[];
}

function canStack(a: ItemStack, b: ItemStack): boolean {
  return a.defId === b.defId && def(a.defId).maxStack > 1
      && !a.uid && !b.uid && a.durability === undefined && b.durability === undefined
      && !a.affixes && !b.affixes;
}
```

Rule: two stacks merge only if they are interchangeable. Anything with its own state has `maxStack` 1.

### 3. The inventory: few functions, all changes inside

```ts
type Listener = (slots: number[]) => void;

class Inventory {
  readonly slots: (ItemStack | null)[];
  private listeners: Listener[] = [];
  constructor(size: number) { this.slots = Array(size).fill(null); }

  onChanged(fn: Listener) { this.listeners.push(fn); return () => this.listeners = this.listeners.filter(l => l !== fn); }
  // public so Equipment and crafting code can report the slots they touched
  notify(changed: number[]) { if (changed.length) for (const l of this.listeners) l(changed); }

  /** Adds as much as fits. Returns how many did NOT fit (caller drops them on the ground). */
  add(item: ItemStack): number {
    let remaining = item.count;
    const changed: number[] = [];
    const max = def(item.defId).maxStack;
    // 1. top up existing stacks first
    for (let i = 0; i < this.slots.length && remaining > 0; i++) {
      const s = this.slots[i];
      if (s && canStack(s, item) && s.count < max) {
        const moved = Math.min(max - s.count, remaining);
        s.count += moved; remaining -= moved; changed.push(i);
      }
    }
    // 2. then fill empty slots
    for (let i = 0; i < this.slots.length && remaining > 0; i++) {
      if (this.slots[i] === null) {
        const moved = Math.min(max, remaining);
        this.slots[i] = { ...item, count: moved };        // copy: never share instance objects
        remaining -= moved; changed.push(i);
      }
    }
    this.notify(changed);
    return remaining;
  }

  /** Removes `count` of an item across stacks. All-or-nothing: returns false and changes nothing if short. */
  remove(defId: string, count: number): boolean {
    if (this.countOf(defId) < count) return false;
    const changed: number[] = [];
    for (let i = this.slots.length - 1; i >= 0 && count > 0; i--) {   // take from the last stacks first
      const s = this.slots[i];
      if (s?.defId !== defId) continue;
      const taken = Math.min(s.count, count);
      s.count -= taken; count -= taken;
      if (s.count === 0) this.slots[i] = null;
      changed.push(i);
    }
    this.notify(changed);
    return true;
  }

  countOf(defId: string) { return this.slots.reduce((n, s) => n + (s?.defId === defId ? s.count : 0), 0); }

  /** Drag and drop: merge if stackable, otherwise swap. Works between two inventories. */
  move(from: number, to: Inventory, toIndex: number, amount?: number): void {
    const src = this.slots[from];
    if (!src || (to === this && from === toIndex)) return;
    const n = Math.min(amount ?? src.count, src.count);
    const dst = to.slots[toIndex];
    if (dst === null) {
      to.slots[toIndex] = { ...src, count: n };
      src.count -= n;
    } else if (canStack(dst, src)) {
      const moved = Math.min(def(dst.defId).maxStack - dst.count, n);
      dst.count += moved; src.count -= moved;
    } else if (n === src.count) {
      to.slots[toIndex] = src; this.slots[from] = dst;          // full swap
    } else {
      return;                                                    // can't split onto a different item
    }
    if (this.slots[from]?.count === 0) this.slots[from] = null;
    this.notify([from]);
    to.notify([toIndex]);                                          // same object if to === this; fine
  }
}
```

Why this shape: every mutation is in one class, counts can never go negative, items are copied rather than
shared between slots (shared references are the classic duplication bug), and `add` reports overflow instead of
silently deleting items.

Test the invariants: total count of each `defId` across all inventories is the same before and after any
`move`; no slot ever has `count <= 0` or `count > maxStack`.

### 4. Equipment

```ts
type EquipSlot = "head" | "chest" | "main_hand" | "off_hand" | "ring1" | "ring2";

class Equipment {
  readonly worn = new Map<EquipSlot, ItemStack>();
  changed = new Set<(slot: EquipSlot) => void>();

  equip(inv: Inventory, index: number, slot: EquipSlot): boolean {
    const item = inv.slots[index];
    if (!item) return false;
    const d = def(item.defId);
    if (d.equipSlot !== slot && !(d.equipSlot === "ring1" && slot === "ring2")) return false;
    const previous = this.worn.get(slot) ?? null;
    inv.slots[index] = previous;                 // swap: old gear goes where the new one was
    this.worn.set(slot, item);
    inv.notify([index]);
    this.changed.forEach(f => f(slot));
    return true;
  }
}

function totalStats(base: Record<string, number>, eq: Equipment) {
  const out = { ...base };
  for (const it of eq.worn.values()) {
    for (const [k, v] of Object.entries(def(it.defId).stats ?? {})) out[k] = (out[k] ?? 0) + v;
    for (const a of it.affixes ?? []) out[a.stat] = (out[a.stat] ?? 0) + a.value;
  }
  return out;                                    // recompute on change; never patch stats incrementally
}
```

Recompute derived stats from scratch whenever equipment changes. Incremental `+=`/`-=` patching drifts after a
few hundred equips and is the source of "my strength went negative" bugs.

### 5. Crafting recipes as data

```json
[
  { "id": "craft_torch", "inputs": [{ "item": "wood", "count": 1 }, { "item": "coal", "count": 1 }],
    "outputs": [{ "item": "torch", "count": 4 }], "station": null, "time": 0 },
  { "id": "craft_sword_iron", "inputs": [{ "item": "iron_bar", "count": 3 }, { "item": "wood", "count": 1 }],
    "outputs": [{ "item": "sword_iron", "count": 1 }], "station": "anvil", "time": 2.0 }
]
```

```ts
function craft(inv: Inventory, r: Recipe, atStation: string | null): boolean {
  if (r.station && r.station !== atStation) return false;
  if (!r.inputs.every(i => inv.countOf(i.item) >= i.count)) return false;
  // check output space BEFORE consuming inputs, using a dry run on a copy
  const probe = new Inventory(inv.slots.length);
  inv.slots.forEach((s, i) => probe.slots[i] = s && { ...s });
  r.inputs.forEach(i => probe.remove(i.item, i.count));
  if (r.outputs.some(o => probe.add(newInstance(o.item, o.count)) > 0)) return false;
  r.inputs.forEach(i => inv.remove(i.item, i.count));
  r.outputs.forEach(o => inv.add(newInstance(o.item, o.count)));
  return true;
}
```

Validate recipes at load: every item id exists, no recipe produces its own input (unless intended), and every
craftable item has a path from raw materials. Index recipes by output for a "how do I make this?" UI.

`newInstance(defId, count)` sets per-instance fields from the definition: `durability = maxDurability`, a fresh
`uid` for unique items, rolled affixes from the loot RNG.

### 6. Serialization

Save only instance data plus ids; definitions come from the game files.

```ts
const saveInv = (inv: Inventory) => inv.slots.map(s => s && { ...s });      // plain JSON: defId, count, extras
function loadInv(data: (ItemStack | null)[], size: number): Inventory {
  const inv = new Inventory(size);
  data.forEach((s, i) => {
    if (!s) return;
    const id = ITEM_ALIASES[s.defId] ?? s.defId;   // renamed items
    if (!ITEM_DB.has(id)) { console.warn(`dropping unknown item ${s.defId}`); return; }
    inv.slots[i] = { ...s, defId: id, count: Math.min(s.count, def(id).maxStack) };
  });
  return inv;
}
```

Never serialize the definition object (icons, stats) into saves: a balance patch would never reach old saves.
Keep the save schema versioned (see `save-systems`).

### 7. UI sync through events

- The UI subscribes to `onChanged` and redraws only the listed slots. It never mutates inventory data directly;
  a drag calls `inventory.move(...)`, which validates and emits.
- Drag visuals: show a ghost of the item while dragging but leave the data untouched until drop. Cancel = no
  change. This alone removes most duplication and vanishing-item bugs.
- Unsubscribe when the UI closes (the `onChanged` return value) or listeners leak and fire on freed nodes.
- Engine forms: Godot custom `signal changed(slots: Array[int])` on an inventory `RefCounted`/`Resource`;
  Unity C# `event Action<int[]> Changed`; Unreal a dynamic multicast delegate the UMG widget binds to.

### 8. Engine mapping for definitions

| Engine | Definition asset | Instance |
|---|---|---|
| Godot 4 | `class_name ItemDef extends Resource` with `@export` fields, saved as `.tres` | Plain class or Dictionary with `def_id` |
| Unity | `ScriptableObject` with `[CreateAssetMenu]`; give it a string `id` field, don't rely on asset name | `[Serializable] class ItemStack` |
| Unreal 5 | `UPrimaryDataAsset` subclass (Asset Manager can load by id) or a DataTable row struct | `USTRUCT` with `FName DefId` |
| Web / Phaser / LÖVE / pygame-ce | JSON loaded at boot | Plain object / table / dataclass |

Load the engine skill for exact syntax: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`,
`bevy-ecs`, `pygame-ce`, `love2d`.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Item duplicated after drag and drop | Same object referenced by two slots, or data changed on drag start and again on drop | Copy instances; mutate only on drop through `move()` |
| Picked-up items vanish when bag is full | `add` ignores overflow | Return leftover count; spawn the rest back in the world |
| Crafting eats materials but gives nothing | Inputs removed before checking output space | Dry run on a copy first |
| Two swords with different durability merged | Stack check compares only item type | `canStack` requires no per-instance state; maxStack 1 for stateful items |
| Old saves crash after renaming an item | Saved asset path or index instead of stable id | String ids plus an alias table |
| Balance change doesn't affect existing items | Whole definition serialized into the save | Save ids and instance fields only |
| Stats drift after many equips | Incremental stat patching | Recompute totals from base + gear |
| UI shows stale counts | UI polls or caches its own copy | Event-driven redraw of changed slots |
| Errors after closing inventory screen | Listeners not removed | Unsubscribe on close |

## Done when

- [ ] Definitions load from data with validation; instances reference them by stable string id.
- [ ] All mutations go through the inventory's functions; the UI never writes slot data.
- [ ] Tests prove item totals are conserved by `move`, `add` reports overflow, `remove` is all-or-nothing.
- [ ] Equipment changes recompute stats from scratch.
- [ ] Crafting checks inputs and output space before consuming anything; recipes are validated at load.
- [ ] Inventory round-trips through save/load, including an item id that was renamed.
- [ ] UI updates only through change events and unsubscribes when closed.
