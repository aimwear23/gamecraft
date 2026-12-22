# Networking stacks by engine

Each section: what the stack gives you, the minimal shape of server-authoritative code, and what you still have
to write yourself. APIs change between versions; check the installed package version and its docs before
copying. Versions named are the ones these notes were checked against.

## Godot 4 (high-level multiplayer)

Built in: `MultiplayerAPI` over a `MultiplayerPeer` (`ENetMultiplayerPeer` for UDP on desktop and mobile,
`WebSocketMultiplayerPeer` and `WebRTCMultiplayerPeer` for web exports). Each node has a multiplayer authority
(peer id; the server is always id 1). `MultiplayerSpawner` replicates node creation, `MultiplayerSynchronizer`
replicates chosen properties at a set interval.

```gdscript
extends Node

const PORT := 7777

func host() -> void:
	var peer := ENetMultiplayerPeer.new()
	var err := peer.create_server(PORT, 8)          # max 8 clients (sample value)
	if err != OK:
		push_error("could not host: %s" % err)
		return
	multiplayer.multiplayer_peer = peer

func join(address: String) -> void:
	var peer := ENetMultiplayerPeer.new()
	peer.create_client(address, PORT)
	multiplayer.multiplayer_peer = peer

# Client -> server input. Only the server acts on it, and it checks who sent it.
@rpc("any_peer", "call_remote", "unreliable_ordered")
func submit_input(seq: int, move: Vector2) -> void:
	if not multiplayer.is_server():
		return
	var sender := multiplayer.get_remote_sender_id()
	var player := get_player_for_peer(sender)       # your lookup; reject unknown senders
	if player:
		player.queue_input(seq, move.limit_length(1.0))  # validate: clamp to unit length

# client side, each physics tick:
# submit_input.rpc_id(1, seq, move_vector)
```

You still write: prediction and reconciliation for the local player, interpolation buffers if
`MultiplayerSynchronizer`'s built-in smoothing isn't enough, lag compensation. Godot ships no network
condition simulator; use OS tools.

## Unity: Netcode for GameObjects (NGO) 2.x

Built in: `NetworkManager` (with Unity Transport), `NetworkObject` on replicated prefabs, `NetworkBehaviour`
scripts, `NetworkVariable<T>` for replicated state (server-write by default), RPCs, `NetworkTransform`
(server- or owner-authoritative), scene management. Topologies: client-server (host or dedicated) and, in 2.x,
distributed authority with Unity's service. Default tick rate 30 (`NetworkConfig.TickRate`).

```csharp
using Unity.Netcode;
using UnityEngine;

public class PlayerNet : NetworkBehaviour
{
    public NetworkVariable<int> Health = new(100);         // only the server writes by default

    void Update()
    {
        if (!IsOwner) return;
        var move = new Vector2(Input.GetAxisRaw("Horizontal"), Input.GetAxisRaw("Vertical"));
        SubmitInputRpc(move);                               // in a real game: per tick, with a sequence number
    }

    [Rpc(SendTo.Server)]                                    // NGO 1.8+ universal RPC; name must end in "Rpc"
    void SubmitInputRpc(Vector2 move, RpcParams rpcParams = default)
    {
        if (rpcParams.Receive.SenderClientId != OwnerClientId) return;   // ownership check
        ApplyMove(Vector2.ClampMagnitude(move, 1f));                     // server validates and simulates
    }

    void ApplyMove(Vector2 move) { /* shared movement code */ }
}
```

Older NGO versions use `[ServerRpc]` / `[ClientRpc]` attributes; follow the version in `Packages/manifest.json`.

You still write: full client prediction/reconciliation (recent NGO versions add anticipation helpers such as
`AnticipatedNetworkVariable`, which help with simple cases), lag compensation. Use Multiplayer Play Mode to run
several clients in the editor, and the Unity Transport simulator for latency.

## Unity: Fish-Net and Mirror

- **Fish-Net:** open source, server-authoritative, ships client-side prediction and reconciliation, lag
  compensation, and interest management. Pick it when a Unity action game needs prediction without writing it.
- **Mirror:** open source, mature, large community, simple API (`[Command]`, `[ClientRpc]`, `[SyncVar]`).
  Prediction is mostly yours to write. Good for co-op and games that tolerate server-authoritative movement
  with interpolation.
- **Netcode for Entities:** for DOTS/ECS projects; prediction, interpolation and lag compensation are built in.

Don't mix two of these in one project.

## Unreal Engine 5

Built in: server-authoritative replication. Actors with `bReplicates = true` exist on server and clients;
`UPROPERTY(Replicated)` / `ReplicatedUsing` fields sync from server to clients; RPCs are `Server`, `Client` or
`NetMulticast`. `UCharacterMovementComponent` already does client prediction, reconciliation and smoothing for
characters. The Gameplay Ability System predicts ability activation. Iris is the newer replication system,
opt-in in 5.x.

```cpp
// MyPawn.h
UPROPERTY(ReplicatedUsing = OnRep_Health)
float Health = 100.f;

UFUNCTION()
void OnRep_Health();                                       // runs on clients when Health changes

UFUNCTION(Server, Unreliable)
void ServerSubmitInput(FVector2D Move, int32 Seq);

// MyPawn.cpp
#include "Net/UnrealNetwork.h"

AMyPawn::AMyPawn() { bReplicates = true; }

void AMyPawn::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
    Super::GetLifetimeReplicatedProps(OutLifetimeProps);
    DOREPLIFETIME(AMyPawn, Health);
}

void AMyPawn::ServerSubmitInput_Implementation(FVector2D Move, int32 Seq)
{
    Move = Move.GetClampedToMaxSize(1.f);                 // validate on the server
    // apply with the same movement code the client used to predict
}
```

Notes:
- Use `ACharacter` with Character Movement for player movement before writing custom prediction; custom
  movement modes can extend it.
- Update frequency and relevancy (net cull distance, `IsNetRelevantFor`) are the main bandwidth controls.
- Test with Play settings "Number of Players" and "Net Mode: Play As Client", plus console
  `Net PktLag=100` and `Net PktLoss=2`.

## Web: Colyseus

Node.js server framework with rooms (one match = one room). Room state is a `Schema` that Colyseus diff-syncs
to clients automatically at the patch rate; clients send messages. Checked against 0.16/0.17; room typing and
state assignment changed between them.

```ts
import { Room, Client } from "colyseus";
import { Schema, MapSchema, type } from "@colyseus/schema";

class Player extends Schema {
  @type("number") x = 0;
  @type("number") y = 0;
}
class MatchState extends Schema {
  @type({ map: Player }) players = new MapSchema<Player>();
}

export class MatchRoom extends Room {
  state = new MatchState();       // 0.17 style. In 0.16: `extends Room<MatchState>` and setState() in onCreate
  maxClients = 8;                 // sample value
  private inputs = new Map<string, { x: number; y: number }>();

  onCreate() {
    this.setSimulationInterval(dt => this.tick(dt), 1000 / 30);   // 30 Hz server tick
    this.setPatchRate(1000 / 20);                                 // 20 Hz state patches
    this.onMessage("input", (client, msg: { x: number; y: number }) => {
      const len = Math.hypot(msg.x, msg.y);
      this.inputs.set(client.sessionId, len > 1 ? { x: msg.x / len, y: msg.y / len } : msg);  // validate
    });
  }
  onJoin(client: Client) { this.state.players.set(client.sessionId, new Player()); }
  onLeave(client: Client) { this.state.players.delete(client.sessionId); this.inputs.delete(client.sessionId); }

  private tick(dtMs: number) {
    const dt = dtMs / 1000;
    this.state.players.forEach((p, id) => {
      const i = this.inputs.get(id);
      if (i) { p.x += i.x * 200 * dt; p.y += i.y * 200 * dt; }   // 200 px/s: sample speed
    });
  }
}
```

You still write: client prediction and interpolation (the schema gives you the latest state, not a buffer),
lag compensation. Browsers can't use raw UDP: Colyseus uses WebSockets (TCP), so keep the patch rate moderate
and interpolate.

## Web and cross-platform: Nakama

Open-source game server (accounts, matchmaking, leaderboards, storage, chat) with two realtime modes:
**relayed** matches (server forwards messages; one client acts as host) and **authoritative** matches written
in its runtime (Go, Lua, or TypeScript compiled to JavaScript). An authoritative match registers handlers:
`matchInit` (returns initial state and `tickRate`), `matchJoinAttempt`, `matchJoin`, `matchLeave`, `matchLoop`
(runs every tick with the queued messages), `matchTerminate`, `matchSignal`. Client SDKs exist for Unity,
Godot, Unreal, JavaScript and others. Pick it when you also want the backend services, not only netcode.

## Choosing quickly

| Situation | Pick |
|---|---|
| Godot, co-op or small matches | Built-in high-level multiplayer |
| Unity, co-op or casual, want official support | Netcode for GameObjects |
| Unity, competitive action, want prediction included | Fish-Net (or Netcode for Entities if already on DOTS) |
| Unreal | Built-in replication with Character Movement; don't replace it |
| Browser game, room-based matches | Colyseus |
| Need accounts, matchmaking, leaderboards plus realtime | Nakama |
| Fighting game | A rollback library for your engine plus a deterministic simulation |
