---
name: gamecraft
description: Start here for any game-development task - works out which engine or framework the project uses from its files, then loads only the gamecraft skills that fit (engine skills, engine-neutral systems, genre rules, art and audio, shipping). Use when the user says "make a game", "add a feature to my game", "my player/enemy/camera/save/UI doesn't work", names an engine (Godot, Unity, Unreal, Roblox, GameMaker, Phaser, PixiJS, three.js, Bevy, pygame, LÖVE, MonoGame, raylib) or a genre (platformer, roguelike, tower defense, deckbuilder, idle, visual novel), or asks about a game jam, playtest or Steam/itch/mobile release.
---

# gamecraft: pick the right game-dev skills

gamecraft is a set of focused playbooks. Each one covers a single engine topic, a system, a genre or a release
step. This router keeps the context small: find out what the project is, then read only the two to four skills the
task actually needs. The full list, with every skill's description, is in
[references/catalog.md](references/catalog.md).

## Check first

1. **Is there a project?** Look at the working folder before asking anything. An empty folder means a new game:
   go to step 3 of the playbook and help choose an engine.
2. **Which engine?** Use the detection table below. Trust files over what a README claims.
3. **Which version?** Most skills name the version they were written for. Read the version from the project
   (table below) and keep it in mind: an older or newer engine changes APIs, and each skill says how to adapt.

| Look for | Engine | Version lives in | Load first |
|---|---|---|---|
| `project.godot` | Godot | `config/features=PackedStringArray("4.4", ...)` in `project.godot`; `config_version=4` means Godot 3 | `godot-gdscript-style` |
| `Assets/` + `ProjectSettings/ProjectVersion.txt` | Unity | `m_EditorVersion` in `ProjectVersion.txt` | `unity-csharp-patterns` |
| `*.uproject` | Unreal Engine | `"EngineAssociation"` in the `.uproject` | `unreal-cpp-gameplay` |
| `default.project.json`, `*.rbxl`, `*.rbxlx`, `.luau` files | Roblox | (always current) | `roblox-luau-structure` |
| `*.yyp` | GameMaker | `"resourceVersion"` and IDE version in the `.yyp` | `gamemaker-gml` |
| `package.json` with `phaser` | Phaser | dependency version | `phaser-scenes` |
| `package.json` with `pixi.js` | PixiJS | dependency version | `pixijs-rendering` |
| `package.json` with `three` | three.js | dependency version | `threejs-scene` |
| `index.html` + `<canvas>` and no engine dependency | Plain canvas | n/a | `canvas-game-loop` |
| `Cargo.toml` with `bevy` | Bevy | `bevy = "0.x"` | `bevy-ecs` |
| `requirements.txt`/`pyproject.toml` with `pygame-ce` or `pygame` | pygame-ce | package version | `pygame-ce` |
| `main.lua` + `conf.lua` | LÖVE | `t.version` in `conf.lua` | `love2d` |
| `*.csproj` referencing `MonoGame.Framework` | MonoGame | package version | `monogame` |
| `#include "raylib.h"` or raylib in `CMakeLists.txt` | raylib | header `RAYLIB_VERSION` | `raylib` |

If two engines match (for example a Unity project with a web landing page), work in the one that holds the game code
and ask only if it is still unclear.

## Playbook

1. **Read the request for its topic.** Most requests touch one engine skill plus one or two engine-neutral skills.
   Use the topic map below to pick them, then open [references/catalog.md](references/catalog.md) only if the map
   doesn't settle it.
2. **Load skills in this order:** the engine's base skill (language and structure), then the engine skill for the
   topic, then the engine-neutral system or genre skill. The engine skill wins on API details; the system skill wins
   on design decisions.
3. **New game, no engine yet?** Recommend from the user's goals, in one line each, and let them choose:
   - 2D, free, small download, fast iteration: Godot (`godot-*`).
   - Browser-first or jam games that must run from a link: Phaser or plain canvas (`phaser-scenes`, `canvas-game-loop`).
   - 3D with a large asset store or mobile ports: Unity (`unity-*`).
   - High-end 3D, large teams, C++: Unreal (`unreal-*`).
   - Code-only and lightweight: pygame-ce for Python, LÖVE for Lua, raylib for C, MonoGame for C#, Bevy for Rust.
   - An audience already on a platform: Roblox (`roblox-*`).
4. **Keep the user's facts.** Game names, story, numbers, art and prices come from the user. When a skill needs a
   value they haven't given, use the skill's labelled starting value and say it is a starting value.
5. **Finish with the skill's "Done when" list.** Run what can be run (the engine's headless check, a script's
   self-test, a build). Say plainly what could not be tested here.

### Topic map

| The request is about | Engine-neutral skill | Engine skills to pair with it |
|---|---|---|
| Player movement, jumping, controllers | `platformer` (side view), `top-down-shooter` (twin stick) | `godot-character-2d`, `godot-character-3d`, `unity-physics`, `phaser-physics` |
| Physics, collisions, hitboxes | `game-loop-and-timing` | `godot-physics`, `unity-physics`, `phaser-physics` |
| Frame-rate bugs, jitter, slow motion, pause | `game-loop-and-timing` | the engine's base skill |
| Enemies, NPCs, pathfinding | `enemy-ai`, `state-machines` | `unreal-ai`, `godot-tilemaps` (navigation layers) |
| Levels, dungeons, random maps | `procedural-generation` | `godot-tilemaps`, `phaser-physics` (Tiled maps) |
| Inventory, items, crafting | `inventory-and-items` | `unity-scriptable-objects`, `godot-save-and-resources` |
| Saving and loading | `save-systems` | `godot-save-and-resources`, `roblox-data-saving` |
| Dialogue, quests, story | `dialogue-and-quests`, `visual-novel` | the engine's UI skill |
| Online multiplayer | `multiplayer-netcode` | `roblox-remotes-and-security`, `unreal-cpp-gameplay` (replication) |
| Controls, gamepads, rebinding | `input-and-rebinding` | `unity-input-system`, `unreal-enhanced-input` |
| Camera follow, shake, split screen | `camera-systems` | `godot-character-3d` (SpringArm3D) |
| "Make it feel better", impact, polish | `game-juice` | `godot-animation`, `unity-animator` |
| HUD, menus, settings screen | `hud-and-menus`, `game-accessibility` | `godot-ui`, `unity-ui-toolkit`, `unreal-ui-umg` |
| Accessibility | `game-accessibility` | the engine's UI and input skills |
| Music and sound mix | `audio-mixing`, `sfx-synthesis` | the engine's base skill |
| Translation, languages, fonts | `localization` | the engine's UI skill |
| Slow game, stutter, memory | `performance-budgets` | `unity-profiling`, `web-game-shipping` |
| Shaders, effects, lighting | `game-juice` | `godot-shaders`, `unity-urp-rendering` |
| Animation | `game-juice` | `godot-animation`, `unity-animator` |
| Abilities, buffs, cooldowns | `state-machines` | `unreal-gameplay-ability-system` |
| Pixel art, sprites, atlases | `pixel-art-pipeline`, `sprite-sheets` | `godot-ui` (stretch settings) |
| Free assets, fonts, music licences | `asset-licensing` | n/a |
| Builds, exports, CI | `performance-budgets` (budgets) | `godot-export-and-ci`, `unity-build-and-ci`, `unreal-packaging`, `web-game-shipping` |
| Game jam | `game-jam`, `game-design-doc` | the engine's base skill |
| Design doc, scope | `game-design-doc` | n/a |
| Playtests, feedback | `playtesting` | n/a |
| Releasing | `steam-release`, `itch-release`, `mobile-store-release` | the engine's export skill |
| A genre named outright | the genre skill (`roguelike`, `metroidvania`, `tower-defense`, `deckbuilder`, `idle-incremental`, `puzzle-design`, ...) | the engine skills for its core verbs |

### Things that are always the user's call

Publishing a build, uploading to a store, paying fees, setting prices, accepting a store's terms and submitting for
review are the developer's actions. The release skills prepare everything up to that point and then stop and ask.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Code uses APIs the project doesn't have | Skill written for a newer or older engine than the project | Read the version from the table above first; follow the skill's adaptation notes |
| Too much context, slow answers | Loaded whole groups "just in case" | Load the two to four skills the topic map names, nothing more |
| Design advice fights engine advice | System skill and engine skill both loaded | Engine skill decides API details, system skill decides design |
| Godot 3 project treated as Godot 4 | Only looked for `project.godot` | Check `config_version` (4 = Godot 3, 5 = Godot 4) |
| Invented numbers presented as facts | A skill's starting values used silently | Say "starting value" and keep the user's own numbers |

## Done when

- [ ] The engine and its version were read from project files, not guessed.
- [ ] Only the skills the task needs were loaded, and each skill's own "Done when" list was followed.
- [ ] Anything that could not be run or tested here is named in the final answer.
- [ ] No publishing, uploading, payment or store submission happened without the user's say-so.
