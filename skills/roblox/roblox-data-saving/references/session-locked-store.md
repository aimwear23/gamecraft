# Session-locked player data module (complete)

Two ModuleScripts for `ServerScriptService/Server/Data/`. Typed Luau, no external packages. Field names in the
template and the migrations are **samples** - replace them with the game's real data.

## Schema.luau

```luau
--!strict
-- Owns the save format: template, current version, migrations, reconcile.
local Schema = {}

Schema.CURRENT_VERSION = 3

-- SAMPLE template: replace with your game's fields. Only JSON-safe values (no Instances, Vector3, NaN, inf).
Schema.TEMPLATE = {
	version = 3,
	coins = 0,
	inventory = {} :: { { id: string, count: number } },
	settings = { music = true, sfx = true },
	processedReceipts = {} :: { string },  -- recent developer product PurchaseIds (keep the last ~50)
}

local function deepCopy<T>(value: T): T
	if typeof(value) ~= "table" then return value end
	local copy = {}
	for k, v in value :: any do
		copy[k] = deepCopy(v)
	end
	return copy :: any
end
Schema.deepCopy = deepCopy

-- Adds keys that exist in the template but not in the data. Never deletes unknown keys (a newer server may use them).
local function reconcile(data: { [any]: any }, template: { [any]: any })
	for k, v in template do
		if data[k] == nil then
			data[k] = deepCopy(v)
		elseif typeof(v) == "table" and typeof(data[k]) == "table" and next(v) ~= nil and #v == 0 then
			reconcile(data[k], v)  -- recurse into dictionaries, not arrays
		end
	end
end

-- SAMPLE migrations: index N upgrades a version-N save to version N+1.
local migrations: { [number]: (any) -> any } = {
	[1] = function(d)            -- v1 stored items under "items"
		d.inventory = d.items or {}
		d.items = nil
		return d
	end,
	[2] = function(d)            -- v2 had no settings
		d.settings = d.settings or { music = true, sfx = true }
		return d
	end,
}

-- Returns (data, isFromNewerVersion). Data from a newer version must not be saved by this server.
function Schema.migrate(raw: any): (any, boolean)
	if raw == nil then
		return deepCopy(Schema.TEMPLATE), false
	end
	local data = raw
	local version = if typeof(data.version) == "number" then data.version else 1
	if version > Schema.CURRENT_VERSION then
		return data, true
	end
	while version < Schema.CURRENT_VERSION do
		local step = migrations[version]
		assert(step, `missing migration from version {version}`)
		data = step(data)
		version += 1
		data.version = version
	end
	reconcile(data, Schema.TEMPLATE)
	return data, false
end

return Schema
```

## PlayerData.luau

```luau
--!strict
local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Schema = require(script.Parent.Schema)

-- Starting values; tune for your game.
local STORE_NAME = if RunService:IsStudio() then "PlayerData_Studio" else "PlayerData"
local AUTOSAVE_INTERVAL = 90      -- seconds between autosaves per player
local LOCK_EXPIRY = 600           -- a lock older than this is considered abandoned (crashed server)
local LOAD_ATTEMPTS = 8           -- attempts while another server still holds the lock
local LOCKED_RETRY_DELAY = 6      -- seconds; covers the old server finishing its release save on teleport
local MAX_RETRIES = 5             -- for transient DataStore errors
local SHUTDOWN_BUDGET = 25        -- seconds of the 30 s BindToClose window

local store = DataStoreService:GetDataStore(STORE_NAME)

type Lock = { jobId: string, time: number }
type Record = { data: any, lock: Lock? }
type Session = { data: any, readOnly: boolean, saving: boolean, closed: boolean }

local PlayerData = {}
local sessions: { [Player]: Session } = {}
local loadedCallbacks: { (Player, any) -> () } = {}

local function keyFor(player: Player): string
	return "u_" .. player.UserId
end

local function waitForBudget(requestType: Enum.DataStoreRequestType)
	while DataStoreService:GetRequestBudgetForRequestType(requestType) < 1 do
		task.wait(1)
	end
end

-- Calls fn with exponential backoff on errors. fn must be safe to repeat.
local function retry(fn: () -> ()): boolean
	for attempt = 1, MAX_RETRIES do
		waitForBudget(Enum.DataStoreRequestType.UpdateAsync)
		local ok, err = pcall(fn)
		if ok then return true end
		warn(`[PlayerData] attempt {attempt} failed: {err}`)
		task.wait(2 ^ (attempt - 1))  -- 1, 2, 4, 8, 16 s
	end
	return false
end

-- Tries once to take the session lock. Returns "ok" | "locked" | "error" and the stored data.
local function tryAcquire(player: Player): (string, any)
	local status = "error"
	local loaded: any = nil
	local ok = retry(function()
		store:UpdateAsync(keyFor(player), function(old: Record?)
			local now = os.time()
			local record: Record = old or { data = nil, lock = nil }
			local lock = record.lock
			if lock and lock.jobId ~= game.JobId and now - lock.time < LOCK_EXPIRY then
				status = "locked"
				return nil                                  -- cancel: someone else owns the session
			end
			status = "ok"
			loaded = record.data
			record.lock = { jobId = game.JobId, time = now }
			return record, { player.UserId }                -- userIds enable data-erasure requests
		end)
	end)
	if not ok then status = "error" end
	return status, loaded
end

-- Clears our lock without touching the data (player left mid-load, or read-only session ends).
local function releaseLockOnly(player: Player)
	pcall(function()
		store:UpdateAsync(keyFor(player), function(old: Record?)
			if old and old.lock and old.lock.jobId == game.JobId then
				old.lock = nil
				return old, { player.UserId }
			end
			return nil
		end)
	end)
end

local function load(player: Player)
	for _ = 1, LOAD_ATTEMPTS do
		if player.Parent ~= Players then return end       -- left while loading; we hold no lock unless "ok"
		local status, raw = tryAcquire(player)
		if status == "ok" then
			local data, fromNewer = Schema.migrate(raw)
			if player.Parent ~= Players then
				releaseLockOnly(player)                     -- left during load
				return
			end
			sessions[player] = { data = data, readOnly = fromNewer, saving = false, closed = false }
			if fromNewer then
				warn(`[PlayerData] {player.UserId} has data from a newer version; session is read-only`)
			end
			for _, callback in loadedCallbacks do
				task.spawn(callback, player, data)
			end
			return
		elseif status == "locked" then
			task.wait(LOCKED_RETRY_DELAY)
		else
			break
		end
	end
	player:Kick("Your data could not be loaded right now. Please rejoin in a minute.")
end

-- Saves the session. release = true clears the lock (player leaving / shutdown).
local function save(player: Player, release: boolean): boolean
	local session = sessions[player]
	if not session or session.closed then return true end
	if session.readOnly then
		if release then
			session.closed = true
			sessions[player] = nil
			releaseLockOnly(player)
		end
		return true
	end
	while session.saving do task.wait() end              -- one save at a time per player
	if session.closed then return true end
	session.saving = true
	local lostLock = false
	local ok = retry(function()
		store:UpdateAsync(keyFor(player), function(old: Record?)
			if old and old.lock and old.lock.jobId ~= game.JobId then
				lostLock = true
				return nil                                  -- another server took over; never overwrite it
			end
			lostLock = false
			local lock: Lock? = if release then nil else { jobId = game.JobId, time = os.time() }
			return { data = session.data, lock = lock }, { player.UserId }
		end)
	end)
	session.saving = false
	if release or lostLock then
		session.closed = true
		sessions[player] = nil
	end
	if lostLock and player.Parent == Players then
		player:Kick("Your data was opened on another server.")
	end
	return ok and not lostLock
end

-- Public API -------------------------------------------------------------

function PlayerData.get(player: Player): any?
	local session = sessions[player]
	return if session then session.data else nil
end

function PlayerData.onLoaded(callback: (Player, any) -> ())
	table.insert(loadedCallbacks, callback)
	for player, session in sessions do                  -- players already loaded
		task.spawn(callback, player, session.data)
	end
end

function PlayerData.saveNow(player: Player): boolean     -- e.g. after a developer product purchase
	return save(player, false)
end

-- Lifecycle --------------------------------------------------------------

Players.PlayerAdded:Connect(load)
for _, player in Players:GetPlayers() do task.spawn(load, player) end

Players.PlayerRemoving:Connect(function(player)
	save(player, true)
end)

task.spawn(function()
	while true do
		task.wait(AUTOSAVE_INTERVAL)
		local snapshot = {}
		for player in sessions do table.insert(snapshot, player) end  -- never iterate a table that may grow
		for _, player in snapshot do
			task.spawn(save, player, false)
			task.wait(0.5)                                -- spread requests out
		end
	end
end)

game:BindToClose(function()
	local pending = 0
	local snapshot = {}
	for player in sessions do table.insert(snapshot, player) end
	for _, player in snapshot do
		pending += 1
		task.spawn(function()
			save(player, true)
			pending -= 1
		end)
	end
	local deadline = os.clock() + SHUTDOWN_BUDGET
	while pending > 0 and os.clock() < deadline do
		task.wait(0.1)
	end
end)

return PlayerData
```

## Using it

```luau
--!strict
local PlayerData = require(path.to.PlayerData)

PlayerData.onLoaded(function(player, data)
	-- build leaderstats/UI from data
end)

local function addCoins(player: Player, amount: number): boolean
	local data = PlayerData.get(player)
	if not data then return false end                    -- not loaded yet (or read-only session closed)
	data.coins += amount
	return true
end
```

Mutate only through server-side functions like `addCoins`; never write values received from a client.

## Developer product receipts

`MarketplaceService.ProcessReceipt` must only return `Enum.ProductPurchaseDecision.PurchaseGranted` after the
grant is **saved**. Pattern: if `PlayerData.get(player)` is nil return `NotProcessedYet`; if the receipt's
`PurchaseId` is already in `data.processedReceipts` return `PurchaseGranted`; otherwise grant, append the id (trim
the list to the last ~50), call `PlayerData.saveNow(player)`, and return `PurchaseGranted` only if it returned
true. Roblox retries `NotProcessedYet` receipts later.

## Notes on the design

- The transform passed to `UpdateAsync` may run more than once and must not yield; it only reads `old` and returns
  the new record. Results are captured in upvalues and the last run wins.
- Returning `nil` from the transform cancels the write without error.
- A lock is refreshed by every autosave. A crashed server's lock is ignored after `LOCK_EXPIRY`. A server that finds
  someone else's lock while saving stops writing and kicks the player, so two servers never alternate writes.
- `readOnly` sessions protect data written by a newer server version during a rolling update.
