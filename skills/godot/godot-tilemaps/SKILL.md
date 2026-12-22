---
name: godot-tilemaps
description: Build 2D levels with Godot 4 TileMapLayer and TileSet - atlas setup, physics/navigation/occlusion layers, terrain autotiling, custom data per tile, set_cell and terrain painting at runtime, identifying the tile a body touched, and migrating old TileMap nodes. Use when "set up a tileset", "autotile in Godot 4", "terrain painting", "tiles have no collision", "change tiles at runtime", "procedural tilemap", "TileMap is deprecated", or "which tile did the player hit".
---

# Tile maps with TileMapLayer

Since 4.3 every tile layer is its own `TileMapLayer` node that shares a `TileSet` resource. The one idea: put all
tile **meaning** (collision, navigation, terrain, custom data such as "damage" or "footstep sound") in the
TileSet once, and keep the layers as dumb grids of cell references that code can read and write.

## Check first

- Written for **Godot 4.4+**. `TileMapLayer` exists from 4.3; 4.5 merges neighbouring cell collision into larger
  shapes (`physics_quadrant_size`, default 16) which removes seam snagging; 4.6 allows rotating scene tiles.
- A `TileMap` node in the scene (one node, `layer_0`... properties) is the deprecated pre-4.3 form: migrate it
  (step 9) before adding features.
- Godot 3 TileMaps (autotile bitmasks) do not convert to terrains automatically; terrains must be repainted.
- Find the TileSet: a `.tres` shared by layers is best (`res://levels/tiles/world_tileset.tres`). If each layer
  has an embedded TileSet, save one to a file and point all layers at it.
- Note tile size (Inspector > TileSet > Tile Size) and the tile shape (square, isometric, hex).

## Playbook

### 1. TileSet setup

1. Create a `TileMapLayer`, set Tile Set > New TileSet, set `tile_size` (e.g. 16x16), then Save As `.tres`.
2. In the TileSet bottom panel, drag the texture in; accept "create tiles automatically in non-transparent
   regions". Set Texture Region margins/separation if the sheet has padding.
3. Add data layers in the Inspector on the **TileSet resource** (not the node):

| Layer | Where | Use |
|---|---|---|
| Physics Layers | TileSet > Physics Layers | Collision; each has its own `collision_layer`/`collision_mask` |
| Navigation Layers | TileSet > Navigation Layers | Walkable polygons for `NavigationAgent2D` |
| Occlusion Layers | TileSet > Occlusion Layers | `LightOccluder2D` shadows |
| Terrain Sets | TileSet > Terrain Sets | Autotiling |
| Custom Data Layers | TileSet > Custom Data Layers | Any typed value per tile (`damage: int`, `surface: String`) |

4. Then select tiles in the TileSet panel > Select tool and paint the property per tile (e.g. Physics Layer 0 >
   draw or press F to fill the full square polygon).

Use **separate physics layers** for different behaviour (solid ground on layer 1, one-way platforms on layer 3,
hazards as an Area-like check via custom data). See `godot-physics` for the layer table.

### 2. Layer nodes

```
Level (Node2D)            y_sort_enabled = true  (only for top-down games with characters among tiles)
├── Ground (TileMapLayer) z_index -1, collision_enabled = false if it is decoration only
├── Walls  (TileMapLayer) collision_enabled = true
├── Props  (TileMapLayer) y_sort_enabled = true, y_sort_origin = tile-height offset
└── Player
```

- All layers point to the same TileSet resource.
- Disable `collision_enabled` / `navigation_enabled` on layers that only draw, to save bodies and regions.
- `use_kinematic_bodies = true` only for layers you move at runtime (moving platforms made of tiles).

### 3. Terrains (autotiling)

1. TileSet > Terrain Sets > add one. Mode: **Match Corners and Sides** (47-tile "blob" sets),
   **Match Corners** (16-tile corner sets, e.g. Wang/dual-grid style) or **Match Sides** (simple paths).
2. Add terrains to the set (e.g. "grass", "dirt"), each with a colour.
3. TileSet panel > Paint > Terrains: pick the set and terrain, click each tile's centre and the peering bits that
   should connect to that terrain. Tiles that are fully the terrain have all bits set.
4. Paint in the TileMapLayer panel > Terrains tab (Connect mode for areas, Path mode for lines).

Missing tile combinations show as gaps or wrong edges; add the missing variant to the sheet or switch to a mode
that matches the art.

### 4. Read and write cells at runtime

```gdscript
@export var walls: TileMapLayer
const SOURCE_ID: int = 0                       # atlas source id shown in the TileSet panel

func world_to_cell(world_pos: Vector2) -> Vector2i:
	return walls.local_to_map(walls.to_local(world_pos))

func cell_to_world(cell: Vector2i) -> Vector2:
	return walls.to_global(walls.map_to_local(cell))   # centre of the cell

func break_block(world_pos: Vector2) -> void:
	var cell := world_to_cell(world_pos)
	var data := walls.get_cell_tile_data(cell)
	if data and data.get_custom_data("breakable"):
		walls.erase_cell(cell)

func place_crate(cell: Vector2i) -> void:
	walls.set_cell(cell, SOURCE_ID, Vector2i(3, 1))    # atlas coords of the crate tile (sample)
```

- `set_cell(coords, source_id, atlas_coords, alternative_tile)`; `erase_cell(coords)` clears.
- `get_cell_tile_data()` returns `null` for empty cells, so always check it.
- `get_custom_data("name")` returns the layer default for tiles that were never given a value.
- Bulk edits: many `set_cell` calls in one frame are fine; collision and rendering update at the end of the frame
  (call `update_internals()` if you must query physics in the same frame).
- Scene tiles (a `TileSetScenesCollectionSource`): `set_cell(cell, scenes_source_id, Vector2i.ZERO, scene_id)`.

### 5. Terrain painting from code (procedural maps)

```gdscript
const TERRAIN_SET: int = 0
const TERRAIN_GRASS: int = 0
const TERRAIN_WATER: int = 1

func paint_island(layer: TileMapLayer, center: Vector2i, radius: int) -> void:
	var grass: Array[Vector2i] = []
	for x in range(-radius, radius + 1):
		for y in range(-radius, radius + 1):
			if Vector2(x, y).length() <= radius:
				grass.append(center + Vector2i(x, y))
	layer.set_cells_terrain_connect(grass, TERRAIN_SET, TERRAIN_GRASS)
```

- `set_cells_terrain_connect` picks tiles so the painted area connects to itself and its neighbours; pass all cells
  of one terrain in one call (calling per cell is slow and gives worse edges).
- `set_cells_terrain_path` is for 1-cell-wide paths (roads, rivers).
- Terrain `-1` erases while updating neighbouring edges.
- For huge maps generate in chunks across frames (`await get_tree().process_frame` between chunks).

### 6. Which tile did a body touch?

```gdscript
# In a CharacterBody2D after move_and_slide()
func _check_tiles() -> void:
	for i in get_slide_collision_count():
		var col := get_slide_collision(i)
		var layer := col.get_collider() as TileMapLayer
		if layer == null:
			continue
		# Step just inside the surface that was hit, then ask which cell that is.
		var inside: Vector2 = col.get_position() - col.get_normal()
		var cell: Vector2i = layer.local_to_map(layer.to_local(inside))
		var data := layer.get_cell_tile_data(cell)
		if data and data.get_custom_data("damage") > 0:
			take_damage(data.get_custom_data("damage"))
```

Do not use `get_coords_for_body_rid` for this on 4.5+: bodies are merged per physics quadrant, so it returns the
quadrant, not the cell. For overlap checks (`Area2D.body_shape_entered`), sample cells with `local_to_map`, or set
`physics_quadrant_size = 1` on that layer (one body per cell, seams come back) and pass it the `body_rid`.
For "what am I standing on" without collision (footstep sounds), sample the cell under the feet with
`local_to_map`.

### 7. Per-cell runtime changes without new tiles

Override two virtuals to modify `TileData` for specific cells (e.g. open doors lose collision):

```gdscript
extends TileMapLayer

var open_doors: Dictionary[Vector2i, bool] = {}

func set_door_open(cell: Vector2i, open: bool) -> void:
	open_doors[cell] = open
	notify_runtime_tile_data_update()

func _use_tile_data_runtime_update(coords: Vector2i) -> bool:
	return open_doors.has(coords)

func _tile_data_runtime_update(coords: Vector2i, tile_data: TileData) -> void:
	if open_doors.get(coords, false):
		tile_data.set_collision_polygons_count(0, 0)   # physics layer 0: no polygons
```

This is heavier than swapping the tile; for simple open/closed states, prefer two tiles and `set_cell`.

### 8. Navigation

- Quick: give walkable tiles a navigation polygon in a TileSet navigation layer; agents path immediately.
  Tile polygons have no agent radius, so agents hug wall corners.
- Better for characters with size: a `NavigationRegion2D` with a `NavigationPolygon` whose source geometry is
  parsed from collision (Parsed Geometry Type: Static Colliders, collision mask = wall layer), baked with
  `agent_radius`. Re-bake (`bake_navigation_polygon()`) after large runtime tile edits.

### 9. Migrating from the old TileMap node

1. Back up. Select the `TileMap` node; in the TileMap bottom panel's tools menu choose
   **Extract TileMap layers as individual TileMapLayer nodes**. Each layer becomes a child `TileMapLayer`.
2. Move scripts and signals from the old node to the right layer node, then delete the empty `TileMap`.
3. Replace API calls:

| TileMap (old) | TileMapLayer |
|---|---|
| `tilemap.set_cell(layer, coords, src, atlas, alt)` | `layer_node.set_cell(coords, src, atlas, alt)` |
| `get_cell_tile_data(layer, coords)` | `get_cell_tile_data(coords)` |
| `get_used_cells(layer)` | `get_used_cells()` |
| `set_layer_enabled(layer, false)` | `layer_node.enabled = false` |
| `set_cells_terrain_connect(layer, cells, set, terrain)` | `set_cells_terrain_connect(cells, set, terrain)` |
| `set_layer_modulate(layer, c)` | `layer_node.modulate = c` |
| `force_update(layer)` | `update_internals()` |

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player falls through tiles | Tiles have no polygon on the physics layer, or layer/mask mismatch | Paint physics polygons; check the TileSet physics layer's `collision_layer` vs the player's mask |
| Player snags on seams between tiles | Per-tile boxes (before 4.5) | Upgrade to 4.5+ (merged shapes), use a capsule, or one long collider |
| Terrain paints wrong edges | Peering bits incomplete or mode mismatch | Recheck bits for every tile; match the mode to the art |
| `get_custom_data` errors | Custom data layer name typo, or cell empty | Check for `null` TileData; use the exact layer name |
| Thin lines between tiles when the camera moves | Texture filtering/bleeding at fractional positions | Use Nearest filter for pixel art, enable snap 2D transforms to pixel, or add padding to the atlas |
| Agents clip wall corners | Tile nav polygons have no agent radius | Bake a NavigationRegion2D from colliders with `agent_radius` |
| Changes to one level's tiles affect others | Shared TileSet edited at runtime | Do runtime changes per cell (step 7) or duplicate the TileSet |
| Y-sorting of characters behind tall tiles wrong | `y_sort_enabled` missing on parent or layer, wrong `y_sort_origin` | Enable on the parent Node2D and the prop layer; set the origin per tile |

## Done when

- [ ] All layers share one TileSet `.tres`; meaning lives in TileSet data layers, not in node names.
- [ ] Collision matches the art in the debug view (Debug > Visible Collision Shapes) and uses the planned layers.
- [ ] Terrain painting gives correct edges for every combination used in the levels.
- [ ] Runtime code checks for `null` TileData and converts world/cell coordinates through `local_to_map`/`map_to_local`.
- [ ] No deprecated `TileMap` node remains (or the user chose to keep it).
