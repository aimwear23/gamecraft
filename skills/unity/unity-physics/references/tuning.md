# Physics tuning notes (Unity 6)

## Timestep

- `Time.fixedDeltaTime` default 0.02 s (50 Hz). Starting values: 50 Hz for most games, 60 Hz when physics drives a
  fast player character on 60 fps targets, 100+ Hz only for vehicles/racing where tyre stability needs it.
- Raising the rate costs CPU linearly. Measure `Physics.Simulate` / `FixedUpdate.PhysicsFixedUpdate` in the Profiler.
- **Maximum Allowed Timestep** (Project Settings > Time, default 0.333 s) caps how many fixed steps run after a hitch.
  Lower it (for example 0.1) to avoid the "spiral of death" on slow devices; the game slows down instead of stalling.
- Changing `Time.timeScale` scales fixed steps too; for slow motion keep `fixedDeltaTime` proportional
  (`Time.fixedDeltaTime = 0.02f * Time.timeScale`) to keep motion smooth.

## Tunnelling (fast objects passing through)

| Detection mode | Use for | Cost |
|---|---|---|
| Discrete | Most objects | Lowest |
| Continuous | Fast object vs static geometry | Medium |
| Continuous Dynamic | Fast object vs static and other moving bodies | Higher |
| Continuous Speculative | Fast spinning objects, kinematic bodies | Medium; can produce ghost contacts |

For bullets, skip rigidbodies entirely: raycast (or spherecast) from last position to new position each step.

```csharp
Vector3 next = position + velocity * Time.fixedDeltaTime;
if (Physics.Raycast(position, velocity.normalized, out RaycastHit hit, (next - position).magnitude, hitMask,
        QueryTriggerInteraction.Ignore))
{
    OnHit(hit);
}
position = next;
```

2D: set `Rigidbody2D.collisionDetectionMode = CollisionDetectionMode2D.Continuous`.

## Solver

- Project Settings > Physics > Default Solver Iterations (default 6) and Velocity Iterations (default 1). Raise per
  body with `body.solverIterations = 12` for stacked or jointed objects instead of globally.
- Keep mass ratios between touching bodies under about 10:1; heavier ratios jitter.
- Use real scale: 1 unit = 1 metre. A 100-unit-tall character falls "slowly" because gravity is 9.81 units/s^2.
- Sleeping: bodies sleep below `Sleep Threshold`. A sleeping body does not wake when you change its transform -
  call `body.WakeUp()` after teleporting it.

## Physics materials

- Friction combine Minimum for characters so they don't stick to walls: create a material with dynamic and static
  friction 0 and Friction Combine = Minimum, put it on the character's collider.
- Unity 6 class name is `PhysicsMaterial` (3D); 2022.3 calls it `PhysicMaterial`. 2D uses `PhysicsMaterial2D` in both.

## Joints quick picks

| Effect | 3D | 2D |
|---|---|---|
| Door hinge | HingeJoint (with limits) | HingeJoint2D |
| Rope segment | ConfigurableJoint or CharacterJoint chain | HingeJoint2D chain / DistanceJoint2D |
| Spring | SpringJoint | SpringJoint2D |
| Glue two bodies, breakable | FixedJoint with `breakForce` | FixedJoint2D with `breakForce` |
| Wheels | WheelCollider (on a Rigidbody vehicle) | WheelJoint2D |

## Moving platforms carrying a player

- Platform: kinematic Rigidbody, interpolation on, moved with `MovePosition` in FixedUpdate.
- Dynamic-body player: friction carries it; add the platform's velocity on landing if it slides.
- CharacterController player: track the platform's delta each frame (`platform.position - lastPlatformPos`) and add
  it to the `Move` call; do not parent the controller to the platform if the platform rotates or scales.

## Physics debugging

- **Window > Analysis > Physics Debugger** shows colliders, contacts and queries (3D).
- Gizmos for queries: draw `Gizmos.DrawWireSphere` in `OnDrawGizmosSelected` with the same center/radius you query.
- 2D: Project Settings > Physics 2D > Gizmos shows contacts and AABBs.
