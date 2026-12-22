---
name: roblox-data-saving
description: Save Roblox player data without loss or duplication - DataStoreService with UpdateAsync, session locking across servers, retries that respect request budgets, BindToClose shutdown saves, versioned save schemas with migrations, developer product receipts, and when to use MemoryStore or OrderedDataStore instead. Use when someone says "save player data in Roblox", "data loss / data reset", "DataStore throttled / request was added to queue", "players duplicating items by server hopping", "BindToClose", "migrate my save format", "leaderboard", or "share data between servers".
---

# Roblox data saving

Player data breaks in three ways: a write fails and nobody retries, two servers write the same key (teleporting,
rejoining fast, crashed servers) so one overwrites the other or items duplicate, or a code update reads an old save
format wrongly. The cure is one module that owns all saving: **load with a session lock, keep data in memory, save
with UpdateAsync on an interval and on leave/shutdown, and version the schema.** Game code never calls DataStore APIs
directly.

## Check first

- Written for **current Roblox (late 2026)** DataStoreService (standard data stores, `UpdateAsync` with
  `DataStoreKeyInfo`, request budgets) and MemoryStoreService (sorted maps, queues, hash maps).
- Search for existing `GetDataStore`, `SetAsync`, `UpdateAsync`, `GetAsync`, and libraries (ProfileStore,
  ProfileService, DataStore2, Lapis). If a maintained library is already in use, keep it and fix usage rather than
  replacing it; migrating live data between libraries needs a migration plan.
- Studio testing: *Game Settings > Security > Enable Studio Access to API Services* must be on, and Studio uses the
  **live** data stores of the published experience. Use a different store name in Studio (see the module) so tests
  do not touch real players.
- Ask what data exists and its rough size. Never invent fields; the template below is a sample.

## Playbook

### 1. Rules

1. **Use `UpdateAsync`, not `SetAsync`**, for player data. It reads the current value and writes atomically, so you
   can refuse to overwrite a record another server owns. `SetAsync` blindly overwrites.
2. **Session lock**: when a server loads a player, it stamps `{jobId, time}` into the record. Other servers wait
   while a fresh lock exists. Every save checks the lock is still ours; leaving clears it.
3. **Load once, save periodically**: keep data in a table in memory; autosave every 60-120 s (starting value 90 s),
   save on `PlayerRemoving` and in `BindToClose`.
4. **Retry with backoff and check budget**: wrap calls in `pcall`; wait for
   `DataStoreService:GetRequestBudgetForRequestType(...)` before calling.
5. **Version the schema**: a `version` field plus ordered migrations. Never delete unknown fields on load.
6. **Serialisable data only**: tables of strings/numbers/booleans/arrays/string-keyed dictionaries. No Instances,
   Vector3/CFrame/Color3 (store components), no NaN/inf, no mixed array/dictionary tables. Max ~4 MB per key.
7. **Never save what a client sent** without server validation (see the remotes skill).

### 2. The UpdateAsync transform

```luau
store:UpdateAsync(key, function(old: any, keyInfo: DataStoreKeyInfo?)
	-- Runs possibly several times; must not yield; only compute the new value.
	if shouldCancel(old) then
		return nil                       -- cancels the write, no error
	end
	return newValue, { player.UserId }   -- userIds tag the key for data-erasure (GDPR/right-to-be-forgotten) handling
end)
```

Capture results in upvalues (the last run wins). Anything with side effects (kicking, granting items) happens after
`UpdateAsync` returns.

### 3. Session-locked load and save

Core of the load step:

```luau
store:UpdateAsync(keyFor(player), function(old)
	local now = os.time()
	local record = old or { data = nil, lock = nil }
	local lock = record.lock
	if lock and lock.jobId ~= game.JobId and now - lock.time < LOCK_EXPIRY then
		status = "locked"                -- another live server owns it: wait and retry
		return nil
	end
	status = "ok"
	loaded = record.data
	record.lock = { jobId = game.JobId, time = now }
	return record, { player.UserId }
end)
```

Core of the save step: refuse if someone else's lock is present (and kick the player here, since another server now
owns them); otherwise write `{ data = session.data, lock = release and nil or { jobId, now } }`.

Starting values: lock expiry 600 s (a crashed server's lock is ignored after that), retry a locked load every 6 s
up to 8 times (covers teleport handoff where the old server is still saving), then kick with a friendly message.

The complete module - load, autosave, release on leave, BindToClose, read-only sessions for newer data, receipts -
is in [references/session-locked-store.md](references/session-locked-store.md). Copy it rather than rewriting the
edge cases.

### 4. Retries and budgets

```luau
local function retry(fn: () -> ()): boolean
	for attempt = 1, 5 do
		while DataStoreService:GetRequestBudgetForRequestType(Enum.DataStoreRequestType.UpdateAsync) < 1 do
			task.wait(1)
		end
		local ok, err = pcall(fn)
		if ok then return true end
		warn(`DataStore attempt {attempt} failed: {err}`)
		task.wait(2 ^ (attempt - 1))
	end
	return false
end
```

Server request budgets per minute are roughly `60 + 40 x players` for reads and writes on standard stores (lower
for ordered stores and list calls; check the current limits page if you are near them). Writing the same key is
also throttled by per-key throughput, so do not save on every coin pickup - mark data dirty and let autosave write.
"Request was added to queue" warnings mean you are over budget: save less often or batch.

### 5. Shutdown and leaving

```luau
Players.PlayerRemoving:Connect(function(player) save(player, true) end)

game:BindToClose(function()
	-- Up to 30 s total. Save all sessions in parallel and wait for them (or a ~25 s deadline).
	local pending = 0
	for _, player in Players:GetPlayers() do
		pending += 1
		task.spawn(function() save(player, true); pending -= 1 end)
	end
	local deadline = os.clock() + 25
	while pending > 0 and os.clock() < deadline do task.wait(0.1) end
end)
```

`save` must be idempotent per player (a `saving`/`closed` flag): on shutdown both `PlayerRemoving` and
`BindToClose` fire for the same player.

### 6. Schema versions and migrations

```luau
-- SAMPLE: replace fields with your game's data.
Schema.CURRENT_VERSION = 3
local migrations: { [number]: (any) -> any } = {
	[1] = function(d) d.inventory = d.items or {}; d.items = nil; return d end,   -- v1 -> v2
	[2] = function(d) d.settings = d.settings or { music = true }; return d end,  -- v2 -> v3
}
```

- On load: missing data -> deep copy of the template; `version < CURRENT` -> run migrations in order; then
  reconcile (add template keys that are missing).
- `version > CURRENT` means a newer server wrote it during a rolling update: load **read-only** and never save it
  from this server.
- Adding a field: bump the version only if old data needs transforming; plain additions are handled by reconcile.
- Renaming or restructuring: always a migration. Keep migrations forever; players return after a year.
- Moving from an unversioned legacy format (raw table under the same key, or a different store): treat a record
  without `data`/`version` as version 1, or read the old store once on load and copy it into the new one, keeping
  the old key untouched for rollback.

### 7. Rollback and support

Standard data stores keep previous versions of each key for a limited time (30 days). Use
`ListVersionsAsync`/`GetVersionAsync` from a server-side admin tool or Open Cloud to restore a player's data after a
bug. Log the `version` field and a save counter in the record to make support easier.

### 8. Leaderboards and cross-server data

| Need | Use |
|---|---|
| Persistent per-player data | Standard DataStore with the module above |
| All-time leaderboard | `OrderedDataStore` (`SetAsync` integer score, `GetSortedAsync(false, 50)`), refreshed every few minutes |
| Live cross-server state (matchmaking queue, global event progress, "is this trade item locked") | `MemoryStoreService` (`GetSortedMap`, `GetQueue`, `GetHashMap`) - fast, expires (set an expiration on every write), not durable |
| Broadcast to all servers (announcements, shutdown notices) | `MessagingService` `PublishAsync` / `SubscribeAsync` - fire-and-forget, small messages |

Never store player saves only in MemoryStore: items expire and memory is quota-limited per experience. Use
MemoryStore `UpdateAsync` (sorted map / hash map) for atomic cross-server counters and locks that must be fast.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Random data resets | Load failed, server wrote the template over real data | Never save if load failed; kick or retry instead |
| Items duplicated by server hopping | No session lock; old server saved after new one loaded | Session lock checked in every UpdateAsync |
| Data lost on server shutdown | No BindToClose or it returns before saves finish | Wait for parallel saves up to ~25 s |
| "Request was added to queue" | Over request budget | Autosave interval, dirty flag, budget check |
| Error "cannot store ... in data store" | Instances, Vector3, NaN or mixed tables in data | Serialise to plain tables, sanitise numbers |
| Studio tests change real player data | Studio uses live stores | Separate store name in Studio |
| Update broke old saves | Field renamed without migration | Versioned migrations; never delete unknown fields |
| Player stuck "loading" after teleport | Old server still holds lock | Retry loop with delay; lock expiry for crashes |
| Developer product granted twice / not at all | Returned PurchaseGranted before save, or no receipt id check | Record PurchaseId in data; grant after save succeeds |

## Done when

- [ ] All saving goes through one module; no `SetAsync` on player data and no DataStore calls from game code.
- [ ] Session lock acquire, refresh (autosave) and release work; joining a second server while the first still holds the lock waits then loads.
- [ ] Failed loads never lead to a save; failed saves are retried with backoff and budget checks.
- [ ] BindToClose saves every loaded player; tested by stopping a test server with players in it.
- [ ] Data has a `version`, migrations cover every older format, and newer-version data is read-only.
- [ ] Studio uses a separate store name; saved values are JSON-safe and well under 4 MB.
