---
name: phaser-physics
description: Phaser Arcade Physics done right - bodies and hitboxes, colliders vs overlaps, physics groups with object pooling, Tiled JSON tilemaps with tile collision and object-layer spawns, platformer jump feel, and when to switch to Matter. Use when someone says "Phaser collision not working", "Arcade physics", "bullet pool", "group.get", "Tiled map in Phaser", "setCollisionByProperty", "player falls through tiles", "one-way platform", or "Phaser Matter vs Arcade".
---

# Phaser Physics: Arcade, Pools and Tilemaps

Arcade Physics is axis-aligned boxes and circles with no rotation: cheap, predictable and right for most 2D action
games. Almost every Arcade bug is one of four things: the body is not the size you think, the collider was never
registered (or registered against the wrong object), a pooled object kept stale state, or the Tiled map was
exported in a format Phaser skips. This skill covers each, plus the signals that mean you need Matter instead.

## Check first

- Phaser version in `package.json`. Written for **Phaser 3.90** and **Phaser 4.3**; Arcade, Matter and tilemap APIs
  are the same in both (Phaser 4 only adds `TilemapGPULayer` for large static layers). On 3.50-3.88 this all works
  except `fixedStep` defaults (added 3.60) and collision categories (3.70+).
- Game config `physics.default`: `'arcade'` or `'matter'`. Do not mix both on one object.
- Scale: are tiles 16, 32 or 64 px? Gravity and speeds below are starting values for 16 px tiles at 320x180; for
  32 px tiles roughly double them.
- Tiled maps: run the checker on every exported map before debugging code:
  `python3 scripts/tiled_check.py public/assets/maps/level1.json --key level1`
  It reports external tilesets, compressed layers, wrong margin/spacing and missing images, and prints matching
  Phaser code. Exit code 1 means Phaser will skip something.

## Playbook

### 1. World config

```js
physics: {
  default: 'arcade',
  arcade: {
    gravity: { x: 0, y: 900 },  // px/s^2, starting value for a 16px-tile platformer; 0 for top-down
    debug: false,               // true draws bodies (magenta) and velocity lines; toggle while tuning
    fixedStep: true,            // default true: physics steps at `fps` regardless of display refresh
    fps: 60,                    // raise to 120 if fast objects tunnel through thin walls
    tileBias: 16,               // default 16; set to tile size if fast fallers sink into tiles
  },
},
```

Toggle debug at runtime: `this.physics.world.drawDebug = !this.physics.world.drawDebug;` and create the graphic
once with `this.physics.world.createDebugGraphic()` if debug started false.

### 2. Bodies and hitboxes

```js
this.player = this.physics.add.sprite(32, 32, 'hero');
this.player.body.setSize(10, 14);          // hitbox smaller than the 16x16 frame (starting values)
this.player.body.setOffset(3, 2);          // from the frame's top-left
this.player.setCollideWorldBounds(true);
this.player.setMaxVelocity(140, 400);      // cap fall speed so the player never tunnels
this.player.setDragX(900);                 // ground friction feel; set 0 if you set velocity directly
```

Rules:
- `setSize` before `setOffset`; after scaling a sprite, call `setSize` again (body size is in unscaled frame pixels
  multiplied by scale).
- Frames of different sizes in one animation shift the body: give all frames the same canvas size.
- Static bodies (`this.physics.add.staticImage`, static groups) do not follow the sprite. After you move or scale
  one, call `refreshBody()`.
- Floor checks: `body.blocked.down` (touching tiles/world bounds) or `body.touching.down` (touching other bodies).
  `body.onFloor()` checks `blocked.down` only.

### 3. Platformer movement with coyote time and jump buffer

```js
// in create()
this.keys = this.input.keyboard.addKeys('LEFT,RIGHT,UP,SPACE');
this.coyote = 0;      // ms left in which a jump is still allowed after leaving a ledge
this.jumpBuffer = 0;  // ms left in which an early jump press still counts on landing

// in update(time, delta)
const k = this.keys, body = this.player.body;
const onGround = body.blocked.down || body.touching.down;
this.coyote = onGround ? 100 : Math.max(0, this.coyote - delta);       // 100 ms: starting value
if (Phaser.Input.Keyboard.JustDown(k.SPACE) || Phaser.Input.Keyboard.JustDown(k.UP)) this.jumpBuffer = 120;
else this.jumpBuffer = Math.max(0, this.jumpBuffer - delta);

const dir = (k.RIGHT.isDown ? 1 : 0) - (k.LEFT.isDown ? 1 : 0);
this.player.setAccelerationX(dir * 1200);                              // starting value
if (dir !== 0) this.player.setFlipX(dir < 0);

if (this.jumpBuffer > 0 && this.coyote > 0) {
  this.player.setVelocityY(-330);                                      // starting value: ~3.5 tiles high
  this.jumpBuffer = 0; this.coyote = 0;
}
if (body.velocity.y < 0 && !k.SPACE.isDown && !k.UP.isDown) {
  body.velocity.y *= 0.5;                                              // variable jump height on release
}
```

### 4. Colliders vs overlaps

```js
// solid: separates bodies, then calls the callback
this.physics.add.collider(this.player, this.groundLayer);
this.physics.add.collider(this.enemies, this.groundLayer);

// trigger: no separation, just a callback (pickups, damage zones, checkpoints)
this.physics.add.overlap(this.player, this.coins, (player, coin) => {
  coin.disableBody(true, true);   // hide + disable; reuse later instead of destroy()
  this.addScore(10);
});

// processCallback (4th arg) decides per pair whether to collide at all
this.physics.add.collider(this.player, this.enemies, this.hitEnemy, (player, enemy) => !player.invulnerable, this);
```

- Register colliders once in `create()`, never in `update()` (that adds a new collider every frame).
- A collider keeps working on group members added later; you do not need a collider per bullet.
- Callback argument order follows the order you passed objects, except sprite-vs-group where the sprite comes
  first. With tilemap layers the second argument is a `Tile`, not a sprite.
- To stop a collider (e.g. after death): keep the return value and set `collider.active = false` or `destroy()` it.

### 5. Groups and pooling

Create a pool once; `get()` returns an inactive member or creates one until `maxSize`.

```js
// src/objects/Bullet.js
import Phaser from 'phaser';
export class Bullet extends Phaser.Physics.Arcade.Sprite {
  constructor(scene, x, y) { super(scene, x, y, 'bullet'); }

  fire(x, y, vx, vy) {
    this.enableBody(true, x, y, true, true);  // reset position + velocity, activate, show
    this.body.setAllowGravity(false);
    this.setVelocity(vx, vy);                 // set AFTER enableBody: reset=true zeroes velocity
    this.lifespan = 1200;                     // ms (starting value)
  }

  preUpdate(time, delta) {
    super.preUpdate(time, delta);             // keeps animations running
    this.lifespan -= delta;
    if (this.lifespan <= 0 || !this.scene.physics.world.bounds.contains(this.x, this.y)) this.kill();
  }

  kill() { this.disableBody(true, true); }    // inactive + invisible: back in the pool
}
```

```js
// in the scene's create()
this.bullets = this.physics.add.group({ classType: Bullet, maxSize: 40, runChildUpdate: false });
this.physics.add.collider(this.bullets, this.groundLayer, (bullet) => bullet.kill());
this.physics.add.overlap(this.bullets, this.enemies, (bullet, enemy) => { bullet.kill(); enemy.damage(1); });

// firing
const b = this.bullets.get();                 // null when the pool is exhausted
if (b) b.fire(this.player.x, this.player.y, this.player.flipX ? -300 : 300, 0);
```

- Members of a group with `classType` get `preUpdate` called automatically while active (they are added to the
  scene's update list); `runChildUpdate: true` is only needed if you put logic in `update()` instead.
- Never `destroy()` pooled objects during play; `disableBody(true, true)` returns them.
- Reset every field you change in `fire()`/`spawn()` (tint, alpha, scale, flip, health). Pool bugs are almost
  always "the object remembered its last life".
- Enemies with different behaviour: one pool per type is simpler than one pool with a type switch.

### 6. Tilemaps from Tiled

Tiled export settings that Phaser needs: tilesets **embedded** in the map, tile layer format **CSV** or
**Base64 (uncompressed)**, JSON export (`.tmj` or `.json`). Give solid tiles a bool custom property
`collides = true` in the tileset editor.

```js
// preload (or in the pack file)
this.load.tilemapTiledJSON('level1', 'assets/maps/level1.json');
this.load.image('terrain', 'assets/maps/terrain-extruded.png');

// create
const map = this.make.tilemap({ key: 'level1' });
const tiles = map.addTilesetImage('terrain', 'terrain', 16, 16, 1, 2); // name in Tiled, texture key, tile w/h, margin, spacing
this.groundLayer = map.createLayer('Ground', tiles, 0, 0);
map.createLayer('Decor', tiles, 0, 0);                                  // no collision
this.groundLayer.setCollisionByProperty({ collides: true });
// alternative without properties: this.groundLayer.setCollisionByExclusion([-1]); (every non-empty tile)

this.physics.world.setBounds(0, 0, map.widthInPixels, map.heightInPixels);
this.cameras.main.setBounds(0, 0, map.widthInPixels, map.heightInPixels);
this.physics.add.collider(this.player, this.groundLayer);
```

Spawning from an object layer (object names/types come from the user's map):

```js
const spawn = map.findObject('Objects', (o) => o.name === 'player');
this.player.setPosition(spawn.x, spawn.y);

this.coins = this.physics.add.group({ defaultKey: 'coin', allowGravity: false, immovable: true });
for (const o of map.getObjectLayer('Objects').objects) {
  if (o.type === 'coin') this.coins.get(o.x + 8, o.y - 8);   // tile object: origin is bottom-left
}
```

Tiled origin rules: point and rectangle objects use their top-left; **tile objects** (placed from a tileset, have a
`gid`) use their bottom-left. Hence the `+ 8, - 8` above to centre a 16 px tile object. Phaser reads an object's
Class from the JSON `type` field, which Tiled 1.10+ writes; maps last saved in Tiled 1.9 used `class` instead, so
re-save them in a current Tiled.

One-way platforms (jump up through, land on top), for tiles with a custom property `oneWay`:

```js
this.groundLayer.forEachTile((tile) => {
  if (tile.properties.oneWay) tile.setCollision(false, false, true, false); // left, right, up, down faces
});
```

Thin seams between tiles while the camera moves: extrude the tileset by 1 px (any "tile extruder" tool), load the
extruded image, and pass `margin 1, spacing 2` as above. `pixelArt: true` and integer camera positions help too.

Debug tile collision:

```js
this.groundLayer.renderDebug(this.add.graphics().setAlpha(0.6), {
  tileColor: null, collidingTileColor: new Phaser.Display.Color(243, 134, 48, 200),
});
```

### 7. When to use Matter instead

Stay on Arcade unless the game needs one of: rotating bodies that collide while rotated, real slopes or arbitrary
polygons, stacking/toppling, joints, ropes or constraints, or realistic bounce between many objects. Matter is
heavier and less predictable (bodies sleep, jitter, need tuning), so do not switch for one slope.

```js
// config
physics: { default: 'matter', matter: { gravity: { x: 0, y: 1 }, debug: true } }, // y:1 = normal gravity scale

// create
this.matter.world.setBounds(0, 0, 640, 360);
const crate = this.matter.add.image(200, 50, 'crate');                     // box body from texture size
const ball = this.matter.add.image(260, 50, 'ball', null, { shape: { type: 'circle', radius: 8 }, restitution: 0.6 });
const player = this.matter.add.sprite(100, 50, 'hero').setFixedRotation(); // characters should not tip over

this.matter.world.convertTilemapLayer(this.groundLayer); // tiles with collision become static Matter bodies
this.matter.world.on('collisionstart', (event) => {
  for (const { bodyA, bodyB } of event.pairs) {
    const a = bodyA.gameObject, b = bodyB.gameObject;   // may be null for world bounds or tiles
    if ((a === player || b === player) && (a === ball || b === ball)) this.sound.play('bonk');
  }
});
```

Matter velocities are per step, not per second (`setVelocityX(3)` moves ~3 px per step). Retune every speed when
porting from Arcade.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Player falls through the tilemap | No collider, collision never set on tiles, or layer was skipped (compressed) | `setCollisionByProperty`, add `collider(player, layer)`, run `tiled_check.py` |
| Console: "External tilesets unsupported" | Tileset saved as separate `.tsx` | Embed the tileset in Tiled and re-export |
| Map draws but some tiles are wrong/blank | Wrong margin/spacing or tileset name mismatch in `addTilesetImage` | Use the exact Tiled tileset name; match margin/spacing; checker prints both |
| Hitbox offset from the sprite | `setSize` without `setOffset`, or animation frames of different sizes | Set both; use uniform frame sizes |
| Static platform collides at the old spot | Moved a static body without refreshing | `refreshBody()` after moving/scaling |
| Bullets fly with zero velocity | Velocity set before `enableBody(true, ...)` | Set velocity after `enableBody` |
| Pooled enemy respawns dead/tinted | State kept from previous use | Reset all fields in `spawn()` |
| Game slows down over time | Colliders created in `update()` or objects destroyed/created every shot | Create colliders once; pool objects |
| Fast objects pass through walls | Moving more than a body width per step | Cap velocity, raise `fps`, enlarge bodies, raise `tileBias` |
| `body.onFloor()` false while standing on a moving platform | `onFloor` checks only `blocked` (tiles/bounds) | Also check `body.touching.down` |
| Thin lines between tiles when scrolling | Texture bleeding at fractional camera positions | Extruded tileset with margin/spacing, `pixelArt: true`, `roundPixels` |
| Matter objects jitter or fall asleep mid-air | Default Matter settings, sleeping enabled | Keep sizes > 8 px, avoid huge mass ratios, `setSleepThreshold` or disable sleeping |

## Done when

- [ ] `tiled_check.py` exits 0 for every map in the project.
- [ ] With `debug: true`, every body outline matches its sprite's visible shape, and the player stands exactly on
      tiles (no sinking, no hovering).
- [ ] Colliders and overlaps are all created in `create()`; none inside `update()`.
- [ ] Firing or spawning for a minute keeps the pool size at or below `maxSize` (log `group.getLength()`), with no
      steady growth in object count.
- [ ] Restarting the level resets all pooled objects (no leftover bullets, enemies or tints).
- [ ] Movement constants are labelled as tuned values in one config object, not scattered magic numbers.
- [ ] Debug drawing is off in the production build.
