---
name: save-systems
description: Build save and load that never loses progress and survives game updates - choosing what to save, a versioned save schema, atomic writes with temp file and rename, a backup copy, save slots and autosave, a migration chain for old saves, cloud save conflicts, and corruption detection with a checksum. Use when adding save/load, "save game", "save slots", "autosave", players report corrupted or lost saves, a patch broke old saves, Steam Cloud or cross-device sync conflicts, or choosing JSON vs binary for saves.
---

# Save systems

A save file is a contract with every past version of your game. Three habits make it reliable: write a small,
explicit **schema with a version number** (never dump live objects), **write atomically** so a crash mid-save
leaves the previous save intact, and **upgrade old saves through a chain of migrations** on load. A checksum
and a backup copy turn the rare corrupted file into "you lost five minutes" instead of "you lost everything".

## Check first

- Engine-neutral; reference code is Python. Engine notes checked against Godot 4.4, Unity 6, Unreal 5.5,
  browsers with `localStorage`/IndexedDB.
- Is there an existing save format already shipped to players? If yes, it becomes version 1 of the chain;
  never change it in place.
- Where does the engine want saves? Godot `user://`, Unity `Application.persistentDataPath`, Unreal
  `Saved/SaveGames` via `UGameplayStatics`, browsers `localStorage`/IndexedDB, consoles: the platform save API
  (required; plain files are not allowed there).
- Is there a platform cloud (Steam Cloud, console cloud, mobile cloud saves)? It changes the conflict plan
  (step 7).
- Load the engine skill for file APIs: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`,
  `bevy-ecs`, `pygame-ce`, `love2d`. Item data specifics: `inventory-and-items`.

## Playbook

### 1. Decide what to save

Save the **minimum state that can't be rebuilt**. Everything else is reconstructed on load.

| Save | Don't save |
|---|---|
| Player stats, position, current level id | Meshes, textures, item definitions, anything in game files |
| Inventory as item ids + counts + instance fields | Derived values (total armor, max carry weight): recompute |
| World changes: opened chests, killed bosses, moved objects (by stable id) | Every enemy's state in a level that resets on reload |
| Quest and dialogue variables, flags | Engine object references, node paths, pointers, memory addresses |
| RNG seeds needed to regenerate procedural content | The generated content itself (unless edited by the player) |
| Settings in a separate file | Settings mixed into game progress (players share saves, not settings) |

Give every saveable world object a stable id authored in the editor (`"chest_forest_03"`), not a runtime
instance id that changes each launch.

### 2. Write a schema, not a dump

```json
{
  "format": "mygame-save",
  "version": 3,
  "checksum": "sha256:...",
  "data": {
    "meta":     { "saved_at": "2026-12-21T18:40:00Z", "play_seconds": 5412, "level": "forest_2", "build": "1.4.0" },
    "player":   { "hp": 62, "max_hp": 100, "pos": [14.0, 3.0] },
    "inventory":[ { "id": "potion", "count": 2 }, { "id": "iron_sword", "count": 1 } ],
    "world":    { "opened": ["chest_forest_03"], "flags": { "met_blacksmith": true } },
    "settings_ref": null
  }
}
```

- Build this dict explicitly from game state (`to_save()` per system) and rebuild state from it on load
  (`from_save()`). Never serialize engine objects or whole classes with reflection: renaming a field then
  breaks every save.
- JSON is the right default: readable, diffable, easy to migrate. Compress it (gzip) if size matters. Go binary
  only for very large worlds, and then still keep a version header.
- `meta` is small and loaded alone to fill the slot list (level name, playtime, timestamp, thumbnail path)
  without parsing the whole save.

### 3. Atomic write with a backup

A crash, power cut or full disk during a plain overwrite leaves a truncated file and no good copy. Write the new
save beside the old one, then swap with renames.

```python
import os, tempfile

def atomic_write_bytes(path: str, payload: bytes) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".save", dir=folder)   # same folder = same volume
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())              # bytes are on disk before we swap
        if os.path.exists(path):
            os.replace(path, path + ".bak")    # previous good save becomes the fallback
        os.replace(tmp, path)                  # atomic rename
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
```

Loader order: main file, then `.bak`. If the main file fails validation, load the backup and tell the player
("Your last save was damaged; loaded the previous one.").

Engine forms of the same three steps (write temp, keep old as backup, rename temp into place):
- **Godot 4:** `FileAccess.open("user://slot1.tmp", FileAccess.WRITE)` (null on failure: read
  `FileAccess.get_open_error()`), `store_string(json)`, check `file.get_error() == OK`, then `close()` (4.1+). Rename with
  `DirAccess.rename_absolute(from, to)` after removing any old `.bak` with `DirAccess.remove_absolute()`, so
  each rename goes to a name that doesn't exist yet.
- **Unity:** `File.WriteAllText(tmp, json)`, then `File.Replace(tmp, path, path + ".bak")` when `path` exists,
  else `File.Move(tmp, path)`. `File.Replace` is not available on every platform (WebGL, consoles); there use
  the platform save API or the delete-then-rename order above.
- **Unreal:** `UGameplayStatics::SaveGameToSlot` / `AsyncSaveGameToSlot` handle the file; keep atomicity by
  alternating two slots (`Slot1_A`, `Slot1_B`) with a sequence number in the save and loading the newest valid
  one.
- **Browser:** `localStorage.setItem` replaces a key in one step, but catch `QuotaExceededError` (budget about
  5 MB per origin). For larger saves use IndexedDB and write a new record before deleting the old one.

### 4. Detect corruption with a checksum

```python
import hashlib, json

def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def checksum(version: int, data: dict) -> str:
    return "sha256:" + hashlib.sha256(canonical({"version": version, "data": data})).hexdigest()
```

Compute over canonical JSON (sorted keys, fixed separators) so formatting changes don't break it. On load,
mismatch = treat as corrupt and fall back to `.bak`.

This catches accidental damage only. Anything the game computes, a player can recompute, so a checksum or even
an HMAC with a key in the binary only stops casual edits. Competitive or economy data belongs on a server.

### 5. Versioning and the migration chain

```python
CURRENT_VERSION = 3

def _v1_to_v2(d):            # v1 had flat "hp"; v2 nests player stats
    d = dict(d); hp = d.pop("hp", 100)
    d["player"] = {"hp": hp, "max_hp": max(hp, 100), "pos": d.pop("pos", [0, 0])}
    return d

def _v2_to_v3(d):            # v2 stored inventory as names; v3 stores {id, count}
    d = dict(d); counts = {}
    for name in d.pop("inventory", []):
        key = name.strip().lower().replace(" ", "_")
        counts[key] = counts.get(key, 0) + 1
    d["inventory"] = [{"id": k, "count": v} for k, v in sorted(counts.items())]
    return d

MIGRATIONS = {1: _v1_to_v2, 2: _v2_to_v3}

def migrate(version, data):
    if version > CURRENT_VERSION:
        raise SaveError(f"save from a newer build (v{version}); refusing to load")
    while version < CURRENT_VERSION:
        data = MIGRATIONS[version](data)
        version += 1
    return data
```

Rules:
1. Bump the version every time the shape of `data` changes, even for an added field.
2. One migration per step; never edit a migration that has shipped. Old saves of any age walk the chain.
3. Migrations are pure functions on dicts. They must not call live game code, which will change later.
4. Refuse saves from newer builds instead of loading and silently dropping fields.
5. Keep a folder of real saves from each released version in the repo and load all of them in a test.
6. After a successful migrated load, write back at the current version only on the next normal save, so the
   player can still roll back the game update.

### 6. Slots and autosave

- Manual slots: `slot1..slotN.save`, each with its own `.bak`. Slot list reads only `meta`.
- Autosave rotation: `auto1..auto3`, overwrite the oldest. Never let autosave overwrite a manual slot.
- Autosave at safe points: level transition, after a checkpoint, after closing a menu. Not mid-combat, mid-air,
  or during a cutscene, or players reload into a death loop.
- Avoid hitches: snapshot state into a plain dict on the main thread (fast), then serialize and write on a
  worker thread or async task. Block a second save until the first finishes.
- Show a "saving" icon and tell players not to quit while it shows (console certification usually requires
  this).
- On quit: save settings always; save progress only if the design allows save-anywhere.

### 7. Cloud saves and conflicts

A conflict happens when two devices both changed the save since the last sync.

1. Keep in `meta`: `saved_at` (UTC), `play_seconds`, a per-device id, and a monotonically increasing
   `save_counter`.
2. On conflict, show both: "This device: Forest 2, 5h 12m, today 18:40" vs "Cloud: Castle 1, 6h 03m,
   yesterday". Let the player choose. Don't pick by timestamp alone; device clocks are wrong.
3. Auto-merge only data that is safe to union: unlocked achievements, codex entries, cosmetics owned. Never
   merge progress fields (position, inventory) automatically.
4. Platform services (Steam Cloud, console cloud, mobile cloud saves) sync files you write in their configured
   folder and have their own conflict UI. Keep files small and few, and still version them as above.
5. Your own backend: store the save with its `save_counter`; reject uploads whose base counter is older than the
   server's (optimistic concurrency) and send the client into the conflict screen.

### 8. Reference script

`scripts/save_migrate_demo.py` implements everything above (migration chain, atomic write with `.bak`,
canonical-JSON SHA-256, newer-version refusal, fallback on corruption) and is a good spec to port.

```
python3 scripts/save_migrate_demo.py demo --dir /tmp/savedemo   # v1 save -> migrate -> save -> corrupt -> recover
python3 scripts/save_migrate_demo.py check /tmp/savedemo/slot1.save
python3 scripts/save_migrate_demo.py load path/to/file.save       # validate, migrate, print data
python3 scripts/save_migrate_demo.py self-test
```

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Save file empty or truncated after a crash | Overwrote the file in place | Temp file, fsync, rename; keep `.bak` |
| Old saves crash after an update | Field renamed, no version or migration | Version every shape change; migration chain; test real old saves |
| Save works in editor, fails in build | Writing next to the executable or into the project folder | Use the engine's user data path |
| Loaded game references missing objects | Saved runtime ids or node paths | Stable authored ids for world objects |
| Item balance patch ignored by old saves | Saved full item definitions | Save ids and instance fields only |
| Hitch when saving | Serializing and writing on the main thread | Snapshot on main thread, write async |
| "Loaded the wrong save" across devices | Picked newest by device timestamp | Show both with meta, let the player choose |
| Players edit saves to cheat | Expected checksum to be security | Accept it offline; server-side for competitive data |
| Save from beta build silently loses data | Older build loaded a newer save | Refuse versions newer than current |

## Done when

- [ ] Saves are an explicit schema with `format`, `version`, `checksum` and `data`; no engine objects inside.
- [ ] Writes go through temp file + rename with a `.bak`; killing the process mid-save leaves a loadable save.
- [ ] A corrupted main file (truncate it by hand) loads from `.bak` with a message to the player.
- [ ] Every past release's sample save loads through the migration chain in an automated test.
- [ ] Saves from a newer version are refused with a clear message.
- [ ] Autosave runs only at safe points, rotates, and never overwrites manual slots.
- [ ] If cloud sync exists: a forced conflict shows both saves and loads the one the player picks.
