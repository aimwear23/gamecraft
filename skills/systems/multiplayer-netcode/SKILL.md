---
name: multiplayer-netcode
description: Plan and build online multiplayer that feels responsive and resists cheating - choose an authority model (server-authoritative, host, P2P lockstep, rollback), set tick and send rates, snapshot interpolation, client-side prediction with server reconciliation, lag compensation for hit detection, bandwidth budgets, cheat basics, and the right engine stack (Godot high-level multiplayer, Unity Netcode for GameObjects, Fish-Net, Mirror, Unreal replication, Colyseus, Nakama). Use when adding online multiplayer or co-op, "netcode", "players rubber-band", "movement feels laggy online", "shots miss on my screen", lag, desync, choosing a networking library, or estimating server bandwidth.
---

# Multiplayer netcode

Every online game answers one question first: **who decides what is true?** Once that is fixed (usually the
server), the rest is hiding latency: the local player predicts their own actions immediately, other players are
shown slightly in the past by interpolating between server snapshots, and the server rewinds time when judging
hits. Pick the model, keep the simulation on a fixed tick, and only send what changed.

## Check first

- Engine-neutral; examples are TypeScript. Engine notes checked against Godot 4.4, Unity 6 with Netcode for
  GameObjects 2.x, Unreal 5.5, Colyseus 0.16/0.17, Nakama 3.x. Library APIs move quickly: confirm against the
  installed package version before writing code.
- Genre and player count decide the model (step 1). Ask: competitive or co-op? How many players per match?
  Does the game already have deterministic simulation (see `game-loop-and-timing`)?
- Is the simulation on a fixed tick? Netcode needs it. If movement lives in a variable-step update, fix that
  first.
- Is there a networking package already installed (`manifest.json`, `.uplugin`, `package.json`, Godot
  `project.godot` multiplayer settings)? Stay with it unless it cannot do what the design needs.
- Budget for servers: dedicated servers cost money per match-hour; host and P2P models don't, but are easier to
  cheat in.
- Load the engine skill next: `godot-*`, `unity-*`, `unreal-*`, `phaser-*`, `canvas-game-loop`, `bevy-ecs`.

## Playbook

### 1. Choose the authority model

| Model | How it works | Use for | Trade-offs |
|---|---|---|---|
| Dedicated server-authoritative | Server simulates; clients send inputs, get state | Competitive shooters, MMOs, anything with ranked play or an economy | Server hosting cost; needs prediction and interpolation |
| Listen server / host | One player's game is the server | Co-op, small casual matches, friends lobbies | Host has zero latency and can cheat; match ends if host leaves (unless host migration) |
| Deterministic lockstep (P2P or relayed) | Everyone sends inputs; every machine simulates the same tick once all inputs arrive | RTS, large unit counts, turn-like games | Requires bit-exact determinism; input delay equals slowest peer; full game state visible to all (map hacks) |
| Rollback (P2P, GGPO-style) | Predict missing remote inputs, simulate ahead, roll back and resimulate on correction | Fighting games, 2-4 player precise action games | Determinism plus fast save/restore of whole state; CPU cost of resimulation |
| Client-authoritative | Each client owns its own character state | Prototypes, trusted co-op, very casual games | Trivial to cheat; fine only if nobody cares |

Default for most action games: server-authoritative with a host or dedicated server. Turn-based games need none
of the latency hiding below: send moves reliably, validate on the server.

### 2. Tick rate and send rate

- **Simulation tick** (server and client run the same fixed step): starting value 30 Hz for most games, 60 Hz
  for fast shooters and fighting games.
- **Snapshot send rate** (server to clients): starting value 20-30 Hz. It can be lower than the tick rate;
  interpolation fills the gaps.
- **Input send rate** (client to server): every tick, bundling the last 2-3 inputs in each packet so one lost
  packet loses nothing.
- Number everything: every input has a sequence number, every snapshot a server tick. All the techniques below
  depend on these numbers.

### 3. Message design

```ts
// client -> server, unreliable, every tick
interface InputMsg { seq: number; tick: number; moveX: number; moveY: number; buttons: number; aimYaw: number; }

// server -> client, unreliable, at send rate
interface Snapshot {
  tick: number;                     // server tick this state belongs to
  ackSeq: number;                   // last input seq the server processed for THIS client
  entities: { id: number; x: number; y: number; vx: number; vy: number; yaw: number; hp: number }[];
}
// reliable channel: chat, joins/leaves, match events, inventory changes, anything that must arrive once
```

Unreliable for state that is replaced by newer state (positions); reliable for one-off events. Sending positions
reliably over TCP or a reliable channel causes stalls when one packet is lost (head-of-line blocking).

### 4. Snapshot interpolation for other players

Render remote entities a fixed delay in the past, between two snapshots you already have.

```ts
const INTERP_DELAY = 0.1;            // seconds; starting value ~2-3 snapshot intervals at 20-30 Hz
const buffer: { time: number; snap: Snapshot }[] = [];   // time = server time of snap.tick, sorted

function onSnapshot(s: Snapshot) {
  buffer.push({ time: s.tick * TICK_DT, snap: s });
  while (buffer.length > 32) buffer.shift();
}

function renderRemote(estimatedServerTime: number) {
  const renderTime = estimatedServerTime - INTERP_DELAY;
  let i = buffer.length - 2;
  while (i >= 0 && buffer[i].time > renderTime) i--;
  if (i < 0) return;                                      // not enough history yet
  const a = buffer[i], b = buffer[i + 1] ?? a;
  const t = b === a ? 1 : Math.min(1, (renderTime - a.time) / (b.time - a.time));
  for (const eb of b.snap.entities) {
    if (eb.id === localPlayerId) continue;                // local player is predicted, not interpolated
    const ea = a.snap.entities.find(e => e.id === eb.id) ?? eb;
    drawEntity(eb.id, lerp(ea.x, eb.x, t), lerp(ea.y, eb.y, t), lerpAngle(ea.yaw, eb.yaw, t));
  }
}
```

- `estimatedServerTime`: keep an offset updated from snapshot arrival times, smoothed (exponential decay) so it
  doesn't jump. Speed time up or slow it slightly (by 1-5%) to re-sync instead of snapping.
- If the buffer runs dry (packet loss), hold the last position or extrapolate for at most ~100-250 ms, then
  freeze. Long extrapolation looks worse than a brief stop.

### 5. Client prediction and server reconciliation for the local player

Apply your own input immediately, remember it, and when the server's authoritative state arrives, rewind to it
and replay inputs the server hasn't processed yet.

```ts
const pending: InputMsg[] = [];        // inputs sent but not yet acknowledged
let seq = 0;

function clientTick(raw: RawInput) {
  const input: InputMsg = { seq: ++seq, tick: clientTickNo, ...raw };
  send(input);                         // bundled with the previous 2 in the real packet
  pending.push(input);
  applyInput(localPlayer, input, TICK_DT);   // SAME function the server runs
}

function onServerState(s: Snapshot) {
  const me = s.entities.find(e => e.id === localPlayerId);
  if (!me) return;
  while (pending.length && pending[0].seq <= s.ackSeq) pending.shift();   // drop confirmed inputs

  const before = { x: localPlayer.x, y: localPlayer.y };
  Object.assign(localPlayer, { x: me.x, y: me.y, vx: me.vx, vy: me.vy }); // rewind to server truth
  for (const inp of pending) applyInput(localPlayer, inp, TICK_DT);      // replay the rest

  // hide small corrections: carry the visual error and decay it over a few frames
  visualError.x += before.x - localPlayer.x;
  visualError.y += before.y - localPlayer.y;
}
// each frame: visualError = damp(visualError, 0, 15, dt); draw at localPlayer + visualError
```

- `applyInput` must be shared code with identical constants on client and server. A mismatch shows up as
  constant rubber-banding.
- Predict only what the player directly controls (movement, own weapon animation, ability start). Never predict
  other players, damage dealt, or item pickups as final; show them as tentative and confirm from the server.
- Large corrections (over ~1-2 m, starting value) should snap rather than slide.

### 6. Lag compensation for hits

A client aims at enemies drawn `latency + INTERP_DELAY` in the past. The server should judge the shot against
that past, not against the present.

```ts
// server: keep recent hitbox history per player
const history = new Map<number, { tick: number; box: AABB }[]>();   // ring buffer, ~1 s

function onFire(shooter: Player, shot: { tick: number; origin: V3; dir: V3; viewTick: number }) {
  const maxRewindTicks = Math.round(0.25 / TICK_DT);       // cap: starting value 250 ms
  const target = Math.max(shot.viewTick, serverTick - maxRewindTicks);
  for (const [id, boxes] of history) {
    if (id === shooter.id) continue;
    const box = interpolateBoxAt(boxes, target);          // where the shooter SAW them
    if (box && rayHits(shot.origin, shot.dir, box)) return applyHit(shooter, id);
  }
}
```

- The client sends which tick it was rendering (`viewTick` = render time of interpolated entities).
- Cap the rewind so players with huge ping don't shoot people who are already behind cover for everyone else.
- The trade-off is "shot behind the wall" for the victim. That is accepted in most shooters because the
  shooter's experience matters more; tune the cap to your game.

### 7. Bandwidth budget

Estimate before building:

```
per-client downstream = send_rate x (header + entities_visible x bytes_per_entity)
example (sample numbers): 20 Hz x (40 B + 24 players x 18 B) = 20 x 472 B = 9.4 KB/s = about 76 kbit/s
server upstream total  = per-client x players = 24 x 9.4 KB/s = about 226 KB/s per match
```

Reduce it, in order of payoff:
1. **Relevancy / interest management:** send only entities near or visible to that client.
2. **Delta compression:** send only fields changed since the last snapshot the client acknowledged.
3. **Quantization:** positions as 16-bit fixed point within the map bounds, angles as 8-16 bits, health as a
   byte. Floats as 32-bit are rarely needed.
4. **Lower rates for far or unimportant entities** (5 Hz for distant players, 1 Hz for doors).

Starting target: keep per-client downstream under ~100 kbit/s for action games so mobile and poor connections
cope; measure with the engine's network profiler.

### 8. Cheating basics

- The server never trusts a client's claim of results: clients send inputs and intents ("fire at this
  direction"), never outcomes ("I hit player 7 for 50", "my position is x").
- Validate inputs: clamp movement to max speed, enforce fire-rate cooldowns and ammo on the server, check
  interaction range for pickups and doors.
- Don't send what a client shouldn't know: enemy positions behind walls, hidden cards, fog of war. Lockstep
  cannot do this, so RTS games accept map-hack risk.
- RPCs and messages: every server handler checks that the sender owns the object and is allowed to act.
- Rate-limit messages per connection; drop and disconnect floods.
- Anti-cheat software is a separate product decision; server authority is the part only you can do.

### 9. Lockstep and rollback specifics

- Both need a deterministic simulation: fixed tick, seeded RNG, stable iteration order, and usually fixed-point
  math across platforms (see `game-loop-and-timing` step 7).
- Lockstep: add input delay (starting value 2-4 ticks at 30 Hz) so inputs usually arrive in time; exchange state
  hashes every N ticks to detect desyncs early.
- Rollback: save the whole simulation state every tick (must be fast: plain arrays, no engine objects), predict
  remote inputs as "same as last tick", on correction restore and resimulate up to ~7-8 ticks (starting value).
  Pair with 1-3 frames of input delay to reduce visible rollbacks.

### 10. Test under bad networks from day one

Always develop with simulated latency (100-150 ms), jitter (20-30 ms) and 1-5% loss; LAN testing hides
every netcode bug.
- Windows: Clumsy. Linux: `tc qdisc add dev lo root netem delay 100ms 20ms loss 2%`.
  macOS: Network Link Conditioner.
- Unreal: console `Net PktLag=100`, `Net PktLoss=2`. Unity: Unity Transport network simulator /
  Multiplayer Tools. Run two or more clients locally (Unity Multiplayer Play Mode, Godot Debug > Customize
  Run Instances (4.3+), Unreal "Number of Players" in Play settings).

### 11. Engine and library options

Short version; full notes, code shapes and when to pick each:
[references/engine-options.md](references/engine-options.md).

| Stack | Built-in authority | Prediction |
|---|---|---|
| Godot 4 high-level multiplayer (ENet, WebSocket, WebRTC) | Per-node multiplayer authority, `@rpc`, `MultiplayerSpawner`/`MultiplayerSynchronizer` | Write your own (this skill) |
| Unity Netcode for GameObjects | Server-authoritative or distributed authority (2.x) | Client anticipation helpers in recent versions; full prediction is yours |
| Unity Fish-Net / Mirror | Server-authoritative | Fish-Net ships client-side prediction; Mirror is mostly DIY |
| Unreal replication | Server-authoritative, property replication + RPCs | Character Movement Component predicts movement; GAS predicts abilities |
| Colyseus (Node.js) | Authoritative rooms with schema state sync | DIY on the client |
| Nakama | Authoritative matches in Go/Lua/TypeScript runtime, or relayed matches | DIY |

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Local player rubber-bands constantly | Client and server run different movement code or constants | One shared `applyInput`; same tick rate both sides |
| Input feels delayed by ping | No client prediction | Predict local movement; reconcile on server state |
| Other players jitter or teleport | Drawing latest snapshot directly | Interpolation buffer with ~100 ms delay |
| Everything stalls on packet loss | Positions sent reliably/in order | Unreliable channel for state; reliable only for events |
| "I hit him on my screen" complaints | Server tests hits against present positions | Lag compensation with hitbox history |
| Victims shot behind walls | Unlimited rewind | Cap rewind (starting value 250 ms) |
| Lockstep games desync after minutes | Non-determinism (floats, RNG, iteration order) | Determinism checklist; periodic state hashes |
| Speed hacks, teleport hacks | Server accepts client positions | Server simulates from inputs; validate speed |
| Bandwidth too high with many players | Sending every entity to every client every tick | Relevancy, delta compression, quantization |
| Works on LAN, breaks online | Never tested with latency | Network simulation in daily development |

## Done when

- [ ] The authority model is written down with the reason (genre, cheating risk, hosting cost).
- [ ] Simulation runs on a fixed tick; inputs carry sequence numbers and snapshots carry server ticks.
- [ ] With 150 ms latency and 2% loss simulated: local movement responds instantly and corrects smoothly;
      remote players move smoothly.
- [ ] Hit detection uses lag compensation with a rewind cap (or the design documents why it doesn't need it).
- [ ] Measured per-client bandwidth at the maximum player count is within the budget.
- [ ] Server validates every client message (ownership, speed, cooldowns, range).
- [ ] Two or more local clients plus a server can be launched from one command or editor setting.
