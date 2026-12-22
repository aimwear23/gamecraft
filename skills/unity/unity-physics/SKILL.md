---
name: unity-physics
description: Chooses and wires Unity physics correctly - dynamic vs kinematic Rigidbody vs CharacterController, FixedUpdate rules, interpolation, layers and the collision matrix, allocation-free raycasts and overlaps, triggers, and 2D vs 3D differences. Use when "character jitters", "falls through floor", "OnTriggerEnter not called", "raycast hits myself", "Rigidbody vs CharacterController", "velocity is obsolete", or setting up collisions in 2D or 3D.
---

# Unity physics

Physics bugs come from mixing two clocks (frame rate and fixed timestep) and from letting everything collide with
everything. The fix is a body type chosen on purpose, all physics writes in `FixedUpdate` through the Rigidbody API,
interpolation for what the camera sees, and layers that state who may touch whom.

## Check first

- Written for **Unity 6 (6000.x)**. API renames that matter:

  | Unity 6 | 2022.3 LTS |
  |---|---|
  | `Rigidbody.linearVelocity` | `Rigidbody.velocity` |
  | `Rigidbody.linearDamping` / `angularDamping` | `drag` / `angularDrag` |
  | `Rigidbody2D.linearVelocity`, `linearDamping`, `angularDamping` | `velocity`, `drag`, `angularDrag` |
  | `Physics2D.Raycast(origin, dir, ContactFilter2D, results, distance)` | same (the `...NonAlloc` 2D methods are obsolete since 2023.1) |

  Old names still compile in Unity 6 with obsolete warnings - fix them rather than suppressing.
- 2D or 3D? `Rigidbody2D`/`Collider2D`/`Physics2D` and `Rigidbody`/`Collider`/`Physics` are separate engines
  (Box2D vs PhysX) and never interact. Check which components the project uses before writing code.
- Read **Project Settings > Time > Fixed Timestep** (default 0.02 = 50 Hz) and **Physics / Physics 2D** settings:
  gravity, layer collision matrix, `Auto Sync Transforms` (should be off), `Queries Hit Triggers`.
- Look for existing layers in **Tags and Layers** before adding new ones; layers are a shared, limited (32) resource.

## Playbook

### 1. Pick the body type

| Need | Use | Why |
|---|---|---|
| Crates, ragdolls, balls, vehicles - things pushed by the world | Dynamic `Rigidbody` | Full simulation |
| Moving platforms, doors, scripted movers that push others | Kinematic `Rigidbody` + `MovePosition` | Not affected by forces, still pushes dynamics |
| Player character with tight, non-physical controls (3D) | `CharacterController` | Built-in slopes and steps, `Move` with collisions |
| Player character that must react to explosions, ride physics objects | Dynamic `Rigidbody`, rotation frozen | Physics-driven, more tuning |
| Static level geometry | Collider only, no Rigidbody | Cheapest; never move it at runtime |
| Trigger volumes (pickups, zones) | Collider with Is Trigger | One side of a trigger pair needs a Rigidbody (kinematic is fine) |

2D has no CharacterController; 2D characters use a dynamic `Rigidbody2D` (freeze Z rotation) or a kinematic body
with `Rigidbody2D.Cast`/`Slide`-style manual collision. Rule of thumb: choose dynamic unless the design needs
pixel-exact, non-physical movement.

### 2. FixedUpdate rules

- Read input in `Update`, store it; apply forces/velocity in `FixedUpdate`.
- Never move a Rigidbody object through `transform.position`; it teleports, skips collision and breaks
  interpolation. Use `linearVelocity`, `AddForce`, or `MovePosition`/`MoveRotation`.
- Don't multiply forces by `Time.deltaTime` in FixedUpdate; `AddForce` already integrates over the step. Use
  `ForceMode.VelocityChange` or `Impulse` for instant changes (jumps).
- One-shot inputs (jump) are latched in Update and consumed in FixedUpdate, or they get lost at high frame rates.

```csharp
using UnityEngine;

[RequireComponent(typeof(Rigidbody))]
public class RigidbodyMover : MonoBehaviour
{
    [SerializeField] private float moveSpeed = 6f;     // starting value, m/s
    [SerializeField] private float acceleration = 40f; // starting value, m/s^2
    [SerializeField] private float jumpSpeed = 5f;     // starting value, m/s
    [SerializeField] private LayerMask groundMask;

    private Rigidbody body;
    private Vector2 moveInput;
    private bool jumpQueued;

    private void Awake()
    {
        body = GetComponent<Rigidbody>();
        body.interpolation = RigidbodyInterpolation.Interpolate;
        body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic; // fast player only
        body.freezeRotation = true;
    }

    // Called from your input reader in Update
    public void SetInput(Vector2 move, bool jumpPressed)
    {
        moveInput = move;
        if (jumpPressed) jumpQueued = true;
    }

    private void FixedUpdate()
    {
        Vector3 target = new Vector3(moveInput.x, 0f, moveInput.y) * moveSpeed;
        Vector3 v = body.linearVelocity;
        Vector3 horizontal = Vector3.MoveTowards(new Vector3(v.x, 0f, v.z), target, acceleration * Time.fixedDeltaTime);
        body.linearVelocity = new Vector3(horizontal.x, v.y, horizontal.z);

        if (jumpQueued && IsGrounded())
            body.AddForce(Vector3.up * jumpSpeed, ForceMode.VelocityChange);
        jumpQueued = false;
    }

    private bool IsGrounded() =>
        Physics.CheckSphere(body.position + Vector3.up * 0.4f, 0.45f, groundMask, QueryTriggerInteraction.Ignore);
}
```

The ground-check numbers assume a 1 m radius-0.5 capsule with the pivot at the feet; adjust to the collider.

### 3. CharacterController pattern (3D)

```csharp
[RequireComponent(typeof(CharacterController))]
public class SimpleCharacter : MonoBehaviour
{
    [SerializeField] private float speed = 5f;        // starting value
    [SerializeField] private float gravity = -20f;    // starting value; stronger than -9.81 feels less floaty
    [SerializeField] private float jumpHeight = 1.2f; // starting value, metres

    private CharacterController cc;
    private float verticalVelocity;

    private void Awake() => cc = GetComponent<CharacterController>();

    public void Tick(Vector2 move, bool jumpPressed) // call once per frame from Update
    {
        if (cc.isGrounded && verticalVelocity < 0f) verticalVelocity = -2f; // keep it pressed to the ground
        if (jumpPressed && cc.isGrounded) verticalVelocity = Mathf.Sqrt(jumpHeight * -2f * gravity);
        verticalVelocity += gravity * Time.deltaTime;

        Vector3 motion = transform.TransformDirection(new Vector3(move.x, 0f, move.y)) * speed;
        motion.y = verticalVelocity;
        cc.Move(motion * Time.deltaTime); // exactly one Move per frame; isGrounded is from the last Move
    }
}
```

- CharacterController moves in `Update` (it is not simulated), ignores forces and does not push Rigidbodies - push
  them yourself in `OnControllerColliderHit`.
- To teleport: `cc.enabled = false; transform.position = p; cc.enabled = true;` or call
  `Physics.SyncTransforms()` after setting the position, otherwise the next `Move` snaps back.

### 4. Interpolation

- Turn on **Interpolate** for any Rigidbody the camera follows or the player watches closely. Leave it off for the
  hundreds of debris bodies (cost).
- With interpolation, read `body.position` (simulation pose) in physics code and `transform.position` (smoothed
  pose) for visuals and cameras. Move the camera in `LateUpdate`.
- Kinematic movers must use `MovePosition` for interpolation and for carrying riders correctly.

### 5. Layers and the collision matrix

Starting layer set (sample; reuse existing names): `Player`, `Enemy`, `PlayerProjectile`, `EnemyProjectile`,
`Environment`, `Trigger`, `Ragdoll`, `IgnoreRaycast` (built-in).

- Untick pairs that should never collide in **Project Settings > Physics > Layer Collision Matrix** (and Physics 2D
  separately). Example: `PlayerProjectile` x `Player` off, `PlayerProjectile` x `PlayerProjectile` off.
- Queries take a `LayerMask`; expose it as `[SerializeField] LayerMask` rather than building masks from strings each
  call. If built in code, cache it: `static readonly int GroundMask = LayerMask.GetMask("Environment");`
- `gameObject.layer` is an index (0-31); a mask is a bit field. Test membership with `(mask.value & (1 << layer)) != 0`.

### 6. Queries without garbage

```csharp
private readonly RaycastHit[] hits = new RaycastHit[16];   // starting size; raise if counts hit the cap
private readonly Collider[] overlaps = new Collider[32];

bool TryAim(Ray ray, out RaycastHit closest)
{
    int count = Physics.RaycastNonAlloc(ray, hits, 100f, aimMask, QueryTriggerInteraction.Ignore);
    closest = default;
    float best = float.MaxValue;
    for (int i = 0; i < count; i++)                // NonAlloc results are NOT sorted
        if (hits[i].distance < best) { best = hits[i].distance; closest = hits[i]; }
    return count > 0;
}

int FindEnemiesInRadius(Vector3 center, float radius) =>
    Physics.OverlapSphereNonAlloc(center, radius, overlaps, enemyMask, QueryTriggerInteraction.Collide);
```

- For a single closest hit, plain `Physics.Raycast(ray, out hit, dist, mask)` does not allocate - use it.
- `RaycastAll`, `OverlapSphere`, `SphereCastAll` allocate a new array every call; avoid in hot paths.
- A cast starting inside a collider does not report that collider. Exclude self with layers, not by filtering names.

2D equivalents (Unity 6 and 2022.3):

```csharp
[SerializeField] private LayerMask groundMask;
private readonly List<RaycastHit2D> hits2D = new(8);  // System.Collections.Generic
private ContactFilter2D groundFilter;

private void Awake()
{
    groundFilter = new ContactFilter2D();
    groundFilter.SetLayerMask(groundMask);
    groundFilter.useTriggers = false;
}

bool IsGrounded2D(Rigidbody2D rb) =>
    Physics2D.Raycast(rb.position, Vector2.down, groundFilter, hits2D, 0.1f) > 0; // results sorted by distance
```

`Rigidbody2D.Cast(direction, groundFilter, hitArray, distance)` sweeps the body's own colliders - best for
kinematic 2D characters.

### 7. Triggers and collisions

| Callback fires when | Requirements |
|---|---|
| `OnCollisionEnter` | Both non-trigger colliders, at least one dynamic Rigidbody |
| `OnTriggerEnter` | One collider Is Trigger, at least one Rigidbody (kinematic OK) on either object |
| 2D versions (`OnTriggerEnter2D(Collider2D)`) | Same, with 2D components; signatures must match exactly |

- The callback runs on scripts attached to the object with the collider **and** on the Rigidbody's object (for
  compound colliders on children).
- Kinematic-vs-kinematic and kinematic-vs-static pairs give no collision callbacks by default (3D: enable
  Physics > Contact Pairs Mode; 2D: `Rigidbody2D.useFullKinematicContacts`).
- Destroying or disabling an object inside a trigger does not send `OnTriggerExit`. Track occupants and clean up in
  `OnDisable` of the occupant.
- Compare tags with `other.CompareTag("Player")` (no allocation), or better, `other.TryGetComponent(out Health h)`.

More detail on tunnelling, solver settings and joints: [references/tuning.md](references/tuning.md).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Character jitters while camera follows | No interpolation, or camera moved in Update/FixedUpdate | Interpolate + camera in LateUpdate |
| Object passes through walls | Fast body with Discrete detection, thin colliders | Continuous/ContinuousDynamic, thicker colliders, smaller step |
| `OnTriggerEnter` never called | No Rigidbody on either side, wrong 2D/3D signature, layers don't collide | Add kinematic Rigidbody, fix signature, check matrix |
| Raycast hits the shooter | Ray starts inside own collider / mask includes own layer | Exclude own layer from the mask |
| CharacterController snaps back after teleport | Transform changed without sync | Disable/enable controller or `Physics.SyncTransforms()` |
| `velocity` obsolete warning | Unity 6 rename | `linearVelocity` |
| Jump sometimes ignored | Input read in FixedUpdate | Latch in Update |
| Rigidbody falls slowly / floaty | Mass/damping misunderstood; gravity -9.81 at large scale | Use real-world scale (1 unit = 1 m), raise gravity for feel, lower `linearDamping` |
| Stacks explode or vibrate | Overlapping spawns, extreme mass ratios (>10:1) | Spawn apart, keep mass ratios moderate, raise solver iterations |
| `isGrounded` flickers | Moving CC up and down each frame | Keep a small downward velocity (-2) when grounded |

## Done when

- [ ] Every moving object has a deliberate body type (table in step 1); static geometry has no Rigidbody.
- [ ] No Rigidbody is moved via `transform.position`; physics writes happen in FixedUpdate.
- [ ] Player-visible bodies interpolate; camera updates in LateUpdate.
- [ ] Layer collision matrix has unused pairs unticked; queries use serialized LayerMasks.
- [ ] No `RaycastAll`/`OverlapSphere` allocating calls in per-frame code (search the project).
- [ ] No obsolete physics API warnings in the Console.
- [ ] Play-tested at 30 fps and at uncapped frame rate: movement speed and jump height match.
