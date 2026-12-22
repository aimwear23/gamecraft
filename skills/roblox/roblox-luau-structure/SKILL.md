---
name: roblox-luau-structure
description: Lay out a Roblox experience's code so server, client and shared logic live in the right containers - services, Script vs LocalScript vs ModuleScript, RunContext, ReplicatedStorage/ServerScriptService layout, single entry points, Rojo file-based projects and strict typed Luau. Use when someone says "how should I organize my Roblox scripts", "LocalScript not running", "require returns nil / infinite yield", "where do I put ModuleScripts", "set up Rojo", "use VS Code for Roblox", "RunContext", or "add types / --!strict to Luau".
---

# Roblox Luau project structure

Where a script lives decides whether it runs, on which machine, and who can read it. Get the containers right, make
each side (server, client) start from **one entry script** that requires ModuleScripts in a known order, and keep the
code in files with Rojo so it can be versioned, reviewed and type-checked. Everything else in a Roblox codebase builds
on that skeleton.

## Check first

- Written for **current Roblox (late 2026)**: Luau with `task` library, `RunContext`, typed Luau, Rojo **7.x**.
  Older code using `wait()`, `spawn()`, `delay()` still runs but use `task.wait/spawn/delay` in new code.
- Is the project Studio-only or file-based? Look for `default.project.json` (Rojo), `rokit.toml` / `aftman.toml` /
  `foreman.toml` (toolchain managers), `wally.toml` (packages), `selene.toml`, `.luaurc`, `sourcemap.json`.
- If Studio-only, ask before converting: moving to Rojo changes how the team edits code.
- Read the existing layout before adding files; follow its naming (PascalCase module names are the convention).

## Playbook

### 1. Know what runs where

| Container | Replicated to clients? | `Script` (server) runs? | `LocalScript` runs? | Use for |
|---|---|---|---|---|
| `ServerScriptService` | No | Yes | No | Server entry script and server-only modules |
| `ServerStorage` | No | No | No | Server-only assets, maps, server modules |
| `ReplicatedStorage` | Yes | No (Legacy) | No | Shared modules, remotes, shared assets |
| `ReplicatedFirst` | Yes, first | No | Yes | Loading screen only |
| `StarterPlayer > StarterPlayerScripts` | Copied to each player | No | Yes | Client entry script |
| `StarterPlayer > StarterCharacterScripts` | Copied into each character | Yes | Yes | Per-character scripts (rerun on respawn) |
| `StarterGui` | Copied to PlayerGui | No | Yes | UI (or build UI from code) |
| `Workspace` | Yes | Yes (Legacy) | Only inside the player's character | Avoid scripts here |

**Never put secrets or server logic in a ModuleScript under ReplicatedStorage**: exploiters can read every
replicated script's source.

Script kinds:
- `Script` - runs on the server (with `RunContext = Legacy`, only in server-run containers above).
- `LocalScript` - runs on one client, only in the client containers above.
- `ModuleScript` - runs once per environment (server, each client) when first `require`d; returns a cached value
  for every later `require`.
- `RunContext` on a `Script`: `Legacy` (location rules above), `Server` (runs on the server anywhere, including
  ReplicatedStorage), `Client` (runs on every client wherever it is replicated - including ReplicatedStorage and
  Workspace). Client-context Scripts in a replicated container run on **all** clients; do not drop them into
  per-player containers too or they run twice. Use the Legacy locations unless you have a reason not to.

### 2. Standard layout

```
ReplicatedStorage/
  Shared/                ModuleScripts used by both sides (types, config, pure helpers)
  Remotes/               RemoteEvents/RemoteFunctions (create on the server or keep as instances)
  Packages/              Wally packages (shared)
ServerScriptService/
  Server/
    Main.server.luau     the only server Script
    Services/            ModuleScripts: DataService, CombatService, ...
ServerStorage/
  Assets/                server-only models and maps
StarterPlayer/StarterPlayerScripts/
  Client/
    Main.client.luau     the only client LocalScript
    Controllers/         ModuleScripts: InputController, UIController, ...
```

### 3. One entry point per side

Many independent Scripts start in an undefined order and race each other. One entry script makes order explicit:

```luau
--!strict
-- ServerScriptService/Server/Main.server.luau
local ServerScriptService = game:GetService("ServerScriptService")

local servicesFolder = ServerScriptService.Server.Services
local order = { "DataService", "CombatService", "ShopService" }  -- explicit dependency order

local loaded = {}
for _, name in order do
	local service = require(servicesFolder:FindFirstChild(name) :: ModuleScript) :: any
	if service.Init then service.Init() end           -- wire up, no yielding
	table.insert(loaded, service)
end
for _, service in loaded do
	if service.Start then task.spawn(service.Start) end  -- may yield; one failure does not block others
end
```

```luau
--!strict
-- ServerScriptService/Server/Services/ShopService.luau
local Players = game:GetService("Players")

local ShopService = {}

local prices: { [string]: number } = {}  -- filled from your game's config

function ShopService.Init()
	-- connect events, read config; do not yield here
end

function ShopService.Start()
	Players.PlayerAdded:Connect(function(player: Player)
		-- per-player setup
	end)
end

function ShopService.GetPrice(itemId: string): number?
	return prices[itemId]
end

return ShopService
```

Modules return a table; they do not run game logic at require time. Circular requires (A requires B requires A)
error with "Requested module was required recursively"; break the cycle by passing dependencies into `Init`.

On the client, wait for what you need explicitly: `ReplicatedStorage:WaitForChild("Remotes")` (with a timeout in
production code if a missing instance should error rather than hang), and `player.CharacterAdded` for the character.

### 4. Services and common globals

Always get services with `game:GetService("Name")` at the top of the file (works even for services not yet created,
and survives renames). Use `task.wait`, `task.spawn`, `task.defer`, `task.delay`, `task.cancel`; use `os.clock()`
for timing and `workspace:GetServerTimeNow()` for a clock shared between server and clients.

### 5. Rojo project

`default.project.json` (Rojo 7):

```json
{
  "name": "MyExperience",
  "emitLegacyScripts": true,
  "tree": {
    "$className": "DataModel",
    "ReplicatedStorage": {
      "Shared": { "$path": "src/shared" },
      "Packages": { "$path": "Packages" }
    },
    "ServerScriptService": {
      "Server": { "$path": "src/server" }
    },
    "StarterPlayer": {
      "StarterPlayerScripts": {
        "Client": { "$path": "src/client" }
      }
    }
  }
}
```

File-to-instance rules:

| File | Becomes |
|---|---|
| `Foo.luau` / `Foo.lua` | ModuleScript `Foo` |
| `Foo.server.luau` | Script `Foo` |
| `Foo.client.luau` | LocalScript `Foo` (or Script with RunContext Client when `emitLegacyScripts` is false) |
| folder with `init.luau` | ModuleScript named after the folder; other files become its children |
| folder with `init.server.luau` / `init.client.luau` | Script / LocalScript named after the folder |
| `Foo.meta.json` | Properties for the sibling `Foo` instance |
| `Foo.model.json`, `Foo.rbxm` | Instances defined as JSON or a binary model |

Workflow: `rojo serve` and connect from the Rojo Studio plugin; `rojo build -o build.rbxl` for CI;
`rojo sourcemap default.project.json -o sourcemap.json` for luau-lsp. Rojo syncs files into Studio; script edits made
in Studio to synced scripts are overwritten on the next sync, so edit code only in files. Things Rojo does not
manage (maps, models built in Studio) stay in the place file - leave them out of the tree, and keep
`$ignoreUnknownInstances` default behaviour in mind for folders that mix both.

Toolchain: pin tool versions with a manager such as Rokit (`rokit add rojo-rbx/rojo`), plus `luau-lsp` (VS Code
extension), `selene` (lint), `StyLua` (format), `wally` (packages, installed into `Packages/`).

### 6. Typed Luau

Put `--!strict` at the top of new files (`--!nonstrict` is the default mode; `--!nocheck` disables checks). Rules
that keep strict mode useful:

```luau
--!strict
-- ReplicatedStorage/Shared/Types.luau
export type ItemId = string

export type InventoryItem = {
	id: ItemId,
	count: number,
	equipped: boolean?,          -- optional field
}

export type PlayerProfile = {
	coins: number,
	inventory: { InventoryItem },        -- array
	settings: { [string]: boolean },     -- dictionary
	version: number,
}

return {}
```

```luau
--!strict
local Types = require(game:GetService("ReplicatedStorage").Shared.Types)

local function addItem(profile: Types.PlayerProfile, id: Types.ItemId, count: number): ()
	for _, item in profile.inventory do
		if item.id == id then
			item.count += count
			return
		end
	end
	table.insert(profile.inventory, { id = id, count = count })
end
```

- Annotate function parameters and return types of module APIs; let locals infer.
- Narrow unknown values with `typeof(x) == "number"` / `type(x)`; cast with `::` only after checking.
- Instances found by path are typed loosely: `local remote = Remotes:WaitForChild("Buy") :: RemoteEvent`.
- Type checking runs in Studio's Script Analysis and in luau-lsp; results can differ slightly between them (Roblox
  has been rolling out a new type solver), so treat both as advisory and keep code free of warnings in the one the
  team uses.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| LocalScript never runs | Placed in Workspace/ServerScriptService/ReplicatedStorage | Move to StarterPlayerScripts etc., or use a Script with RunContext Client |
| Server Script in ReplicatedStorage does nothing | Legacy RunContext does not run there | Move to ServerScriptService |
| `Infinite yield possible on WaitForChild` | Instance created later, renamed, or server-only | Check name/location; create remotes before clients need them |
| Module code runs twice | Required on both server and client (separate environments) | Expected; keep side effects out of module bodies |
| "Requested module was required recursively" | Circular requires | Inject dependencies in `Init` |
| Studio edits vanish | Rojo sync overwrote them | Edit files, not Studio, for synced scripts |
| Exploiters copy your server logic | Server code in ReplicatedStorage | Server modules in ServerScriptService/ServerStorage |
| Script runs on each client twice | Client-context Script placed in a per-player container and a replicated one | One location only |

## Done when

- [ ] Each side has exactly one entry script; services/controllers are ModuleScripts initialised in a stated order.
- [ ] No server-only logic, secrets or admin checks live in replicated containers.
- [ ] New files start with `--!strict` and have no type errors in Script Analysis or luau-lsp.
- [ ] If Rojo is used: `rojo build` succeeds, the project file maps every source folder, and a sourcemap is generated for tooling.
- [ ] Playtest (server + 2 clients in Studio's Test tab) shows no infinite-yield warnings at startup.
