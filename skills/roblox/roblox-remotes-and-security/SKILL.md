---
name: roblox-remotes-and-security
description: Design Roblox client-server communication that exploiters cannot abuse - RemoteEvent, RemoteFunction and UnreliableRemoteEvent usage, server authority, validating every client argument, rate limiting, and sanity-checking hits, purchases and movement. Use when someone says "my Roblox game is getting exploited", "how do I use RemoteEvents", "FireServer / OnServerEvent", "client sends damage / coins", "remote spam", "should I use RemoteFunction", "validate remote arguments", or "anti-cheat for Roblox".
---

# Roblox remotes and security

Exploiters run their own code on their client: they can read every replicated script, fire any remote with any
arguments at any rate, and move their own character freely. So the client may only send **intent** ("I want to buy
item X", "I swung at this target"), and the server decides **outcome** after checking every argument's type, range,
ownership and timing. Assume each remote will be called by an attacker with garbage, then make that harmless.

## Check first

- Written for **current Roblox (late 2026)**, typed Luau with `--!strict`. `UnreliableRemoteEvent` exists since
  2023; payloads over **1000 bytes are dropped** and delivery/order are not guaranteed.
- Find every remote: search for `RemoteEvent`, `RemoteFunction`, `UnreliableRemoteEvent`, `FireServer`,
  `InvokeServer`, `OnServerEvent`, `OnServerInvoke`. Also run the audit script (step 7).
- Find where currency, damage, inventory and cooldowns are computed. Anything computed on the client and sent up is
  a vulnerability.
- Folder conventions: remotes usually live in `ReplicatedStorage.Remotes`; follow the project's existing setup.

## Playbook

### 1. Pick the remote type

| Need | Use | Notes |
|---|---|---|
| Client asks the server to do something | `RemoteEvent` `:FireServer(...)` / `.OnServerEvent` | Server gets `player` as the first argument automatically |
| Server notifies clients | `RemoteEvent` `:FireClient(player, ...)` / `:FireAllClients(...)` | |
| Client needs an answer (shop price check, can I craft?) | `RemoteFunction` `:InvokeServer()` / `.OnServerInvoke` | Yields the client; keep handlers fast |
| Frequent, loss-tolerant updates (aim direction, cosmetic effects) | `UnreliableRemoteEvent` | < 1000 bytes, unordered, may drop |
| Server asks a client for an answer | **Don't** (`InvokeClient`) | A client can yield forever or error; use events both ways |

### 2. Server authority rules

- The `player` argument of `OnServerEvent` / `OnServerInvoke` is trustworthy - it is set by the engine. Any player,
  userId or character the client *sends* is not.
- Never accept values the server can compute: prices, damage, rewards, cooldown remaining, positions of other things.
- Re-check preconditions on the server each time: does the player own the item, is the target alive and in range, is
  the cooldown over, can they afford it.
- The client owns its character's physics (network ownership), so speed, flying and teleporting are possible.
  Validate movement-dependent actions on the server (distance checks) and add server-side sanity checks for travel.
- Keep the client fast by predicting visually (play the swing animation immediately) while the server decides the
  real result.

### 3. A small validation module

```luau
--!strict
-- ServerScriptService/Server/Util/Guard.luau
local Guard = {}

function Guard.number(v: unknown, min: number, max: number): number?
	if typeof(v) ~= "number" then return nil end
	if v ~= v or v == math.huge or v == -math.huge then return nil end  -- NaN and infinities
	if v < min or v > max then return nil end
	return v
end

function Guard.integer(v: unknown, min: number, max: number): number?
	local n = Guard.number(v, min, max)
	if n == nil or math.floor(n) ~= n then return nil end
	return n
end

function Guard.string(v: unknown, maxLength: number): string?
	if typeof(v) ~= "string" then return nil end
	if #v == 0 or #v > maxLength or utf8.len(v) == nil then return nil end  -- utf8.len nil = invalid UTF-8
	return v
end

function Guard.oneOf(v: unknown, allowed: { [string]: true }): string?
	if typeof(v) == "string" and allowed[v] then return v end
	return nil
end

function Guard.instanceIn(v: unknown, className: string, ancestor: Instance): Instance?
	if typeof(v) ~= "Instance" then return nil end
	if not v:IsA(className) or not v:IsDescendantOf(ancestor) then return nil end
	return v
end

function Guard.vector3(v: unknown, maxMagnitude: number): Vector3?
	if typeof(v) ~= "Vector3" then return nil end
	if v.X ~= v.X or v.Y ~= v.Y or v.Z ~= v.Z or v.Magnitude > maxMagnitude then return nil end
	return v
end

return Guard
```

What clients can send that surprises people:
- `nil` in place of anything; extra or missing arguments.
- NaN and `math.huge` (break comparisons: `NaN < 0` and `NaN > 0` are both false).
- Instances that exist only on their client arrive as `nil`; Instances from anywhere replicated, including other
  players' characters.
- Tables of any shape and size, deep nesting, mixed keys (non-string dictionary keys and array holes do not survive
  the trip intact). Avoid tables in client-to-server payloads; when you must accept one, check every field and cap
  sizes.
- Very long strings. Cap length before using them, and pass any text other players will see through
  `TextService:FilterStringAsync` + the appropriate `GetChatForUserAsync`/`GetNonChatStringForBroadcastAsync`.

### 4. Rate limiting

```luau
--!strict
-- ServerScriptService/Server/Util/RateLimiter.luau  (token bucket per player)
local Players = game:GetService("Players")

local RateLimiter = {}
RateLimiter.__index = RateLimiter

type Bucket = { tokens: number, last: number }
type Fields = { capacity: number, refillPerSecond: number, buckets: { [Player]: Bucket } }
export type RateLimiter = typeof(setmetatable({} :: Fields, RateLimiter))

function RateLimiter.new(capacity: number, refillPerSecond: number): RateLimiter
	local self = setmetatable({ capacity = capacity, refillPerSecond = refillPerSecond, buckets = {} } :: Fields, RateLimiter)
	Players.PlayerRemoving:Connect(function(player)
		self.buckets[player] = nil
	end)
	return self
end

function RateLimiter.allow(self: RateLimiter, player: Player): boolean
	local now = os.clock()
	local bucket = self.buckets[player]
	if not bucket then
		bucket = { tokens = self.capacity, last = now }
		self.buckets[player] = bucket
	end
	bucket.tokens = math.min(self.capacity, bucket.tokens + (now - bucket.last) * self.refillPerSecond)
	bucket.last = now
	if bucket.tokens < 1 then return false end
	bucket.tokens -= 1
	return true
end

return RateLimiter
```

Starting values: a shop purchase remote `RateLimiter.new(5, 1)` (burst of 5, one per second sustained); a weapon
fire remote sized to the weapon's real fire rate plus 20% for latency jitter. Silently drop over-limit calls; log
repeated violations; kick only on clearly impossible behaviour (hundreds of calls per second), since lag can bunch
legitimate events together.

### 5. A remote handler, end to end

```luau
--!strict
-- ServerScriptService/Server/Services/ShopService.luau (excerpt)
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Guard = require(script.Parent.Parent.Util.Guard)
local RateLimiter = require(script.Parent.Parent.Util.RateLimiter)

local CATALOG: { [string]: { price: number } } = {}   -- fill from your game's item config (server-side)
local buyLimiter = RateLimiter.new(5, 1)

local remotes = ReplicatedStorage:WaitForChild("Remotes")
local buyRemote = Instance.new("RemoteEvent")
buyRemote.Name = "BuyItem"
buyRemote.Parent = remotes

buyRemote.OnServerEvent:Connect(function(player: Player, rawItemId: unknown, rawQuantity: unknown)
	if not buyLimiter:allow(player) then return end
	local itemId = Guard.string(rawItemId, 64)
	local quantity = Guard.integer(rawQuantity, 1, 99)
	if not itemId or not quantity then return end
	local entry = CATALOG[itemId]
	if not entry then return end
	local cost = entry.price * quantity                -- price comes from the server, never the client
	-- DataService.trySpend(player, cost) and DataService.addItem(...) do the ownership/balance checks atomically
end)
```

Client side only states intent: `Remotes.BuyItem:FireServer("sword_basic", 1)`.

Hit validation pattern for melee/projectiles: client sends `(target: Instance, hitTime: number)`; server checks the
target is a living character model in `workspace`, the attacker has the weapon equipped and off cooldown (server
clock), the distance between the attacker's and target's `HumanoidRootPart` is within weapon range plus a latency
allowance (starting value: range + 4 studs), and optionally a server raycast for line of sight. Damage numbers come
from the server's weapon config.

### 6. RemoteFunction safety

```luau
local getPrice = Instance.new("RemoteFunction")
getPrice.Name = "GetPrice"
getPrice.Parent = remotes
getPrice.OnServerInvoke = function(player: Player, rawItemId: unknown): number?
	local itemId = Guard.string(rawItemId, 64)
	local entry = itemId and CATALOG[itemId]
	return if entry then entry.price else nil
end
```

Only one `OnServerInvoke` callback exists per RemoteFunction (assigning replaces it). Errors in the handler propagate
to the client's `InvokeServer` call, so wrap client calls in `pcall`. Do not yield for long in handlers.

### 7. Audit existing code

Script: `scripts/remote_audit.py` scans `.lua`/`.luau` files and flags remote handlers with no visible argument
checks, `InvokeClient` use, server handlers in client files, client `FireServer` calls that send values with names
like coins/damage/price, and `loadstring`. It is a heuristic reviewer aid; read each flagged handler.

```
python3 scripts/remote_audit.py src/ --json
```

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Players give themselves currency | Client sends amount or price | Client sends item id; server looks up price and checks balance |
| Server errors spam from one player | Handler indexes unchecked args (`nil.Name`) | Validate types first; `return` on bad input |
| Kill-all exploit | Damage remote trusts target list/damage | Server computes damage, checks range, cooldown, line of sight |
| Remote fired 1000x/second | No rate limit | Per-player token bucket |
| Server thread hangs | `InvokeClient` on a client that never returns | Use RemoteEvents both ways |
| Unreliable event never arrives | Payload > 1000 bytes or dropped by design | Keep it tiny; use RemoteEvent for state that must arrive |
| NaN breaks a range check | Comparisons with NaN are false | Check `v ~= v` before range checks |
| Legit laggy players kicked | Rate limit or distance tolerance too strict | Add latency allowance; log before kicking |

## Done when

- [ ] Every `OnServerEvent`/`OnServerInvoke` validates each argument's type and range before use.
- [ ] No remote accepts a value the server can compute (price, damage, reward, cooldown, other players).
- [ ] Remotes that change state are rate-limited per player; limiter state is cleared on `PlayerRemoving`.
- [ ] No `InvokeClient`; client `InvokeServer` calls are wrapped in `pcall`.
- [ ] `remote_audit.py` flags were each reviewed, and a test firing remotes with `nil`, NaN, huge strings and wrong types produced no server errors and no state change.
