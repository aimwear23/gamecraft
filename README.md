# gamecraft

**Agent skills for making games.** <!-- COUNT -->80<!-- /COUNT --> focused playbooks that teach Claude Code, Cursor,
Codex, Gemini CLI, Copilot and other skill-aware agents how to build games properly: engine APIs that are current,
systems that survive real players, genre rules with numbers that work, and release steps that don't get rejected.

A router skill reads your project files, works out the engine and its version, and loads only the playbooks your
task needs, so the agent stays fast and on topic.

```bash
npx skills add aimwear23/gamecraft
```

## What's inside

| Group | Skills | Covers |
|---|---|---|
| Godot | 12 | Godot 4.4+ with GDScript: scenes, signals, 2D and 3D controllers, tilemaps, physics, UI, animation, shaders, saves, export and CI |
| Unity | 10 | Unity 6: C# patterns, Input System, physics, Animator, ScriptableObjects, UI Toolkit, Addressables, builds and CI, profiling, URP |
| Unreal | 7 | Unreal Engine 5.5+: gameplay C++, Blueprints, Enhanced Input, GAS, AI, UMG and CommonUI, packaging |
| Roblox | 3 | Luau project structure and Rojo, secure remotes, data saving with session locks |
| GameMaker | 1 | Modern GML, structs, time sources and safe project-file edits |
| Web | 7 | Plain canvas, Phaser 3.90 and 4, PixiJS v8, three.js scenes and assets, shipping browser games |
| Code frameworks | 5 | Bevy, pygame-ce, LÖVE, MonoGame, raylib |
| Game systems | 16 | Game loop and timing, state machines, enemy AI, procedural generation, inventory, saves, dialogue and quests, netcode, input, cameras, game feel, HUD and menus, accessibility, audio mixing, localization, performance |
| Art and audio | 4 | Pixel art pipeline, sprite sheets, asset licences, procedural sound effects |
| Genres | 9 | Platformer, roguelike, metroidvania, tower defense, deckbuilder, idle, top-down shooter, puzzle, visual novel |
| Production | 6 | Game jams, one-page design docs, playtesting, Steam, itch.io and mobile store releases |

Every skill follows the same shape: **Check first** (what to read in your project and which version it was written
for), **Playbook** (copy-ready code and decisions), **Pitfalls** (symptom, cause, fix) and **Done when** (the checks
to run before calling it finished). The full standard is in [AUTHORING.md](AUTHORING.md).

## Install

### Any agent, with the skills CLI

```bash
npx skills add aimwear23/gamecraft            # pick skills interactively
npx skills add aimwear23/gamecraft --list     # see what's in the repo first
npx skills add aimwear23/gamecraft -g         # install for your user, not just this project
```

### Claude Code plugin marketplace

Inside Claude Code (2.1.275 or later), one line installs everything:

```
/plugin install gamecraft --marketplace aimwear23/gamecraft
```

Or install one group (each bundle includes the router):

```
/plugin install gamecraft-godot --marketplace aimwear23/gamecraft
/plugin install gamecraft-unity --marketplace aimwear23/gamecraft
/plugin install gamecraft-unreal --marketplace aimwear23/gamecraft
/plugin install gamecraft-roblox --marketplace aimwear23/gamecraft
/plugin install gamecraft-gamemaker --marketplace aimwear23/gamecraft
/plugin install gamecraft-web --marketplace aimwear23/gamecraft
/plugin install gamecraft-frameworks --marketplace aimwear23/gamecraft
/plugin install gamecraft-systems --marketplace aimwear23/gamecraft
/plugin install gamecraft-art-audio --marketplace aimwear23/gamecraft
/plugin install gamecraft-genres --marketplace aimwear23/gamecraft
/plugin install gamecraft-production --marketplace aimwear23/gamecraft
```

On older versions, add the marketplace first with `/plugin marketplace add aimwear23/gamecraft`, then
`/plugin install gamecraft@gamecraft`.

### By hand

Copy any skill folder (for example `skills/godot/godot-signals`) into your agent's skills folder:
`.claude/skills/` for Claude Code, `.cursor/skills/` for Cursor, `.agents/skills/` for Codex, Gemini CLI and
Copilot. More detail in [docs/INSTALL.md](docs/INSTALL.md).

## Ask like this

Once installed, talk to your agent the way you normally would:

- "My Godot platformer jump feels floaty. Fix it."
- "Add a save system to this Unity game that won't break when I update it."
- "Make the enemies in my Phaser game chase the player around walls."
- "Generate a dungeon for my roguelike and make sure every room is reachable."
- "Plan a 48-hour jam game with me and keep the scope honest."
- "Get my game ready for an itch.io HTML5 upload."

The `gamecraft` router skill finds the engine (`project.godot`, `ProjectVersion.txt`, `*.uproject`, `package.json`,
`Cargo.toml` and so on), reads its version, and pulls in the engine skill plus the matching system or genre skill.

## Helper scripts

Some skills ship small tools. They need only Python 3.9+ or Node 20+, never touch the network, and all support
`--help`. A few examples:

| Script | Skill | What it does |
|---|---|---|
| `tscn_check.py` | `godot-scenes-and-nodes` | Finds broken paths, uids and node references in `.tscn`/`.tres` files, and can repair paths |
| `gdscan.py` | `godot-gdscript-style` | Flags Godot 3 leftovers and untyped GDScript |
| `check_meta.py` | `unity-csharp-patterns` | Finds missing or orphan `.meta` files and duplicate GUIDs |
| `remote_audit.py` | `roblox-remotes-and-security` | Flags remote handlers that trust the client |
| `dungeon.py` | `procedural-generation` | Seeded dungeon generator that proves every room is connected |
| `astar_grid.py` | `enemy-ai` | Grid A* with weights and diagonal rules |
| `pack_sheet.py` | `sprite-sheets` | Packs PNG frames into an atlas plus JSON, with padding and extrusion |
| `sfx.py` | `sfx-synthesis` | Writes retro sound effects (jump, coin, hit, laser...) as WAV files |
| `sokoban_solve.py` | `puzzle-design` | Proves a block-pushing level is solvable |
| `wave_sim.py` | `tower-defense` | Flags waves your economy can't pay for |
| `glb_inspect.py` | `threejs-assets` | Triangle counts, texture memory and decoders a GLB needs |

## Catalog

<!-- CATALOG:START -->
### Godot (12)

Godot 4 (GDScript).

| Skill | What it does |
|---|---|
| [`godot-animation`](skills/godot/godot-animation/SKILL.md) | Animate Godot 4 games with AnimationPlayer (libraries, RESET track, method call and audio tracks), AnimationTree state machines, blend spaces and one-shots driven from code, root motion, and Tweens for procedural motion and UI juice |
| [`godot-character-2d`](skills/godot/godot-character-2d/SKILL.md) | Build responsive CharacterBody2D controllers in Godot 4 |
| [`godot-character-3d`](skills/godot/godot-character-3d/SKILL.md) | Build CharacterBody3D controllers in Godot 4 |
| [`godot-export-and-ci`](skills/godot/godot-export-and-ci/SKILL.md) | Export Godot 4 games reliably |
| [`godot-gdscript-style`](skills/godot/godot-gdscript-style/SKILL.md) | Write and review typed GDScript 2.0 the way Godot 4 expects |
| [`godot-physics`](skills/godot/godot-physics/SKILL.md) | Set up Godot 4 physics correctly |
| [`godot-save-and-resources`](skills/godot/godot-save-and-resources/SKILL.md) | Store game data in Godot 4 |
| [`godot-scenes-and-nodes`](skills/godot/godot-scenes-and-nodes/SKILL.md) | Structure Godot 4 projects as small reusable scenes |
| [`godot-shaders`](skills/godot/godot-shaders/SKILL.md) | Write Godot 4 shaders in the Godot shading language |
| [`godot-signals`](skills/godot/godot-signals/SKILL.md) | Wire Godot 4 nodes together with typed signals |
| [`godot-tilemaps`](skills/godot/godot-tilemaps/SKILL.md) | Build 2D levels with Godot 4 TileMapLayer and TileSet |
| [`godot-ui`](skills/godot/godot-ui/SKILL.md) | Build Godot 4 game UI that scales and works with mouse, keyboard and gamepad |

### Unity (10)

Unity 6 (C#).

| Skill | What it does |
|---|---|
| [`unity-addressables`](skills/unity/unity-addressables/SKILL.md) | Loads and unloads Unity content with Addressables without leaks |
| [`unity-animator`](skills/unity/unity-animator/SKILL.md) | Builds and drives Unity Animator controllers cleanly |
| [`unity-build-and-ci`](skills/unity/unity-build-and-ci/SKILL.md) | Makes Unity builds reproducible from the command line and CI |
| [`unity-csharp-patterns`](skills/unity/unity-csharp-patterns/SKILL.md) | Writes idiomatic, bug-resistant Unity C# |
| [`unity-input-system`](skills/unity/unity-input-system/SKILL.md) | Sets up Unity's Input System package properly |
| [`unity-physics`](skills/unity/unity-physics/SKILL.md) | Chooses and wires Unity physics correctly |
| [`unity-profiling`](skills/unity/unity-profiling/SKILL.md) | Finds and fixes Unity performance problems with measurements instead of guesses |
| [`unity-scriptable-objects`](skills/unity/unity-scriptable-objects/SKILL.md) | Uses ScriptableObjects for game data and decoupling |
| [`unity-ui-toolkit`](skills/unity/unity-ui-toolkit/SKILL.md) | Builds runtime game UI with UI Toolkit (UXML, USS, UIDocument, queries, Unity 6 runtime data binding, ListView) and gamepad navigation, and decides when uGUI with a Canvas Scaler is still the right choice |
| [`unity-urp-rendering`](skills/unity/unity-urp-rendering/SKILL.md) | Configures the Universal Render Pipeline for a game |

### Unreal (7)

Unreal Engine 5 (C++ and Blueprint).

| Skill | What it does |
|---|---|
| [`unreal-ai`](skills/unreal/unreal-ai/SKILL.md) | Build NPC and enemy AI in Unreal Engine 5 with AIController, Behavior Trees and Blackboards, AI Perception, NavMesh pathfinding, EQS queries and StateTree, and choose between Behavior Tree and StateTree |
| [`unreal-blueprints`](skills/unreal/unreal-blueprints/SKILL.md) | Decide what belongs in Blueprint vs C++ in Unreal Engine 5, expose C++ cleanly to Blueprint, and replace Tick and Cast chains with interfaces, event dispatchers and function libraries |
| [`unreal-cpp-gameplay`](skills/unreal/unreal-cpp-gameplay/SKILL.md) | Write Unreal Engine 5 gameplay C++ that compiles, replicates and survives garbage collection |
| [`unreal-enhanced-input`](skills/unreal/unreal-enhanced-input/SKILL.md) | Set up Unreal Engine 5 Enhanced Input end to end |
| [`unreal-gameplay-ability-system`](skills/unreal/unreal-gameplay-ability-system/SKILL.md) | Set up and use Unreal Engine 5's Gameplay Ability System (GAS) correctly |
| [`unreal-packaging`](skills/unreal/unreal-packaging/SKILL.md) | Package, cook and ship Unreal Engine 5 projects reliably |
| [`unreal-ui-umg`](skills/unreal/unreal-ui-umg/SKILL.md) | Build Unreal Engine 5 UI with UMG that performs well and works with mouse and gamepad |

### Roblox (3)

Roblox (Luau).

| Skill | What it does |
|---|---|
| [`roblox-data-saving`](skills/roblox/roblox-data-saving/SKILL.md) | Save Roblox player data without loss or duplication |
| [`roblox-luau-structure`](skills/roblox/roblox-luau-structure/SKILL.md) | Lay out a Roblox experience's code so server, client and shared logic live in the right containers |
| [`roblox-remotes-and-security`](skills/roblox/roblox-remotes-and-security/SKILL.md) | Design Roblox client-server communication that exploiters cannot abuse |

### GameMaker (1)

GameMaker (GML).

| Skill | What it does |
|---|---|
| [`gamemaker-gml`](skills/gamemaker/gamemaker-gml/SKILL.md) | Write modern GameMaker (2024+ releases) GML that is clean and frame-rate safe |

### Web (7)

Browser games: Canvas, Phaser, PixiJS, three.js.

| Skill | What it does |
|---|---|
| [`canvas-game-loop`](skills/web/canvas-game-loop/SKILL.md) | Build a plain HTML5 Canvas 2D game with no engine |
| [`phaser-physics`](skills/web/phaser-physics/SKILL.md) | Phaser Arcade Physics done right |
| [`phaser-scenes`](skills/web/phaser-scenes/SKILL.md) | Set up and structure a Phaser game |
| [`pixijs-rendering`](skills/web/pixijs-rendering/SKILL.md) | Render a 2D game with PixiJS v8 |
| [`threejs-assets`](skills/web/threejs-assets/SKILL.md) | Load and manage 3D assets in three.js |
| [`threejs-scene`](skills/web/threejs-scene/SKILL.md) | Set up a three.js game scene correctly |
| [`web-game-shipping`](skills/web/web-game-shipping/SKILL.md) | Ship a browser game |

### Code frameworks (5)

Bevy, pygame-ce, LÖVE, MonoGame, raylib.

| Skill | What it does |
|---|---|
| [`bevy-ecs`](skills/frameworks/bevy-ecs/SKILL.md) | Write Bevy games with idiomatic ECS for Bevy 0.20 |
| [`love2d`](skills/frameworks/love2d/SKILL.md) | Make 2D games in LÖVE (Love2D) 11.5 with Lua |
| [`monogame`](skills/frameworks/monogame/SKILL.md) | Build games with MonoGame 3.8.x in C# |
| [`pygame-ce`](skills/frameworks/pygame-ce/SKILL.md) | Build 2D games with pygame-ce 2.5 |
| [`raylib`](skills/frameworks/raylib/SKILL.md) | Make games with raylib 5.5-6.x in C |

### Game systems (16)

Engine-neutral systems every game needs.

| Skill | What it does |
|---|---|
| [`audio-mixing`](skills/systems/audio-mixing/SKILL.md) | Sets up a game audio mix |
| [`camera-systems`](skills/systems/camera-systems/SKILL.md) | Builds game cameras that feel smooth and never jitter |
| [`dialogue-and-quests`](skills/systems/dialogue-and-quests/SKILL.md) | Build branching dialogue and quest tracking that writers can edit without touching code |
| [`enemy-ai`](skills/systems/enemy-ai/SKILL.md) | Design and build enemy and NPC AI that is fun to fight |
| [`game-accessibility`](skills/systems/game-accessibility/SKILL.md) | Applies a practical accessibility checklist to a game |
| [`game-juice`](skills/systems/game-juice/SKILL.md) | Adds game feel to actions |
| [`game-loop-and-timing`](skills/systems/game-loop-and-timing/SKILL.md) | Build a game loop that behaves the same at 30, 60 or 240 fps |
| [`hud-and-menus`](skills/systems/hud-and-menus/SKILL.md) | Designs and builds a readable HUD and a complete menu system |
| [`input-and-rebinding`](skills/systems/input-and-rebinding/SKILL.md) | Builds an action-based input layer with stick deadzones, input buffering, player rebinding saved to disk, button prompts that follow the last used device, and hold/toggle accessibility options |
| [`inventory-and-items`](skills/systems/inventory-and-items/SKILL.md) | Build an item and inventory system that stays correct and saveable |
| [`localization`](skills/systems/localization/SKILL.md) | Makes a game translatable and correct in other languages |
| [`multiplayer-netcode`](skills/systems/multiplayer-netcode/SKILL.md) | Plan and build online multiplayer that feels responsive and resists cheating |
| [`performance-budgets`](skills/systems/performance-budgets/SKILL.md) | Sets frame-time budgets and finds what actually costs time |
| [`procedural-generation`](skills/systems/procedural-generation/SKILL.md) | Generate levels, caves, terrain and loot that are reproducible from a seed and always playable |
| [`save-systems`](skills/systems/save-systems/SKILL.md) | Build save and load that never loses progress and survives game updates |
| [`state-machines`](skills/systems/state-machines/SKILL.md) | Pick and build the right finite state machine for player controllers, enemies, doors, UI flow and game phases |

### Art and audio (4)

Pixel art, sprite sheets, sound effects, licences.

| Skill | What it does |
|---|---|
| [`asset-licensing`](skills/art-audio/asset-licensing/SKILL.md) | Checks the licences of third-party and free game assets (CC0, CC BY, CC BY-SA, NC and ND variants, SIL OFL fonts, GPL/MIT code, store EULAs), keeps an ASSETS.md inventory and an in-game credits list, and flags font, music and AI-generated-asset traps including Steam and itch.io disclosure rules |
| [`pixel-art-pipeline`](skills/art-audio/pixel-art-pipeline/SKILL.md) | Sets up a pixel art pipeline that stays crisp |
| [`sfx-synthesis`](skills/art-audio/sfx-synthesis/SKILL.md) | Makes retro and placeholder sound effects procedurally |
| [`sprite-sheets`](skills/art-audio/sprite-sheets/SKILL.md) | Packs animation frames into texture atlases and slices them in the engine |

### Genres (9)

Design rules and numbers per genre.

| Skill | What it does |
|---|---|
| [`deckbuilder`](skills/genres/deckbuilder/SKILL.md) | Builds the core of a deckbuilding card game |
| [`idle-incremental`](skills/genres/idle-incremental/SKILL.md) | Builds the maths of an idle or incremental game |
| [`metroidvania`](skills/genres/metroidvania/SKILL.md) | Plans a metroidvania world |
| [`platformer`](skills/genres/platformer/SKILL.md) | Designs and tunes a 2D platformer controller and levels |
| [`puzzle-design`](skills/genres/puzzle-design/SKILL.md) | Designs and builds puzzle games |
| [`roguelike`](skills/genres/roguelike/SKILL.md) | Structures a roguelike or roguelite |
| [`top-down-shooter`](skills/genres/top-down-shooter/SKILL.md) | Builds a top-down or twin-stick shooter |
| [`tower-defense`](skills/genres/tower-defense/SKILL.md) | Builds and balances a tower defense game |
| [`visual-novel`](skills/genres/visual-novel/SKILL.md) | Builds a visual novel or narrative game |

### Production (6)

Jams, design docs, playtests and store releases.

| Skill | What it does |
|---|---|
| [`game-design-doc`](skills/production/game-design-doc/SKILL.md) | Writes and maintains a one-page game design document kept next to the code |
| [`game-jam`](skills/production/game-jam/SKILL.md) | Plans and runs a game jam entry against the clock |
| [`itch-release`](skills/production/itch-release/SKILL.md) | Prepares and ships a game on itch.io |
| [`mobile-store-release`](skills/production/mobile-store-release/SKILL.md) | Prepares a mobile game for Google Play and the Apple App Store |
| [`playtesting`](skills/production/playtesting/SKILL.md) | Plans and runs playtests and turns them into fixes |
| [`steam-release`](skills/production/steam-release/SKILL.md) | Prepares a game for release on Steam |
<!-- CATALOG:END -->

## Repository layout

```
skills/<group>/<skill>/SKILL.md    the playbooks (plus optional references/, scripts/, templates/)
skills/gamecraft/                  the router and its generated skill index
.claude-plugin/marketplace.json    Claude Code marketplace with one bundle per group (generated)
catalog.json                       every skill's name, group, path and description (generated)
scripts/validate.py                checks every skill against AUTHORING.md
scripts/build_catalog.py           regenerates the catalog, index and marketplace from the skills
templates/SKILL.template.md                 starting point for a new skill
tests/                             tests for the repo scripts
```

## Contributing

New skills and fixes are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md), start from
[templates/SKILL.template.md](templates/SKILL.template.md), then run:

```bash
python3 scripts/validate.py --scripts
python3 scripts/build_catalog.py
python3 -m unittest discover -s tests
```

## License

[MIT](LICENSE)
