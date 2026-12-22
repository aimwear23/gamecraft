---
name: unity-animator
description: Builds and drives Unity Animator controllers cleanly - hashed parameters, blend trees, layers with avatar masks, root motion with CharacterController or Rigidbody, animation events, override controllers, and knowing when a code tween is the better tool. Use when "animation doesn't play", "transition is slow / laggy", "set up locomotion blend tree", "upper body attack while running", "root motion", "animation event not firing", "SetTrigger stuck", or animating UI and props.
---

# Unity Animator

An Animator controller is a state machine that should stay small and be driven by a few well-named parameters.
Gameplay code owns the state ("speed is 3.2, grounded, attack requested"); the controller only maps that state to
clips. Keep logic out of the graph, hash every parameter once, and use tweens instead of the Animator for simple
property animation.

## Check first

- Written for **Unity 6 (6000.x)** with the Mecanim Animator. The APIs used here are unchanged since 2020 LTS, so
  they also apply to 2022.3. For the Animation Rigging or Timeline packages, check their own versions in
  `Packages/manifest.json`.
- Rig type of the imported models (Model import settings > Rig): **Humanoid** enables retargeting and avatar masks
  by body part; **Generic** needs transform-based masks. Don't mix rig types in one controller.
- Existing controllers: open them and list parameters and layers before adding new ones; reuse naming.
- What moves the character: CharacterController, Rigidbody, or root motion? Decide before building transitions.
- Parameter names are case-sensitive strings in the asset. Confirm exact spelling in the Animator window Parameters
  tab before hashing them in code.

## Playbook

### 1. Drive parameters through hashes

```csharp
using UnityEngine;

[RequireComponent(typeof(Animator))]
public class CharacterAnimator : MonoBehaviour
{
    private static readonly int SpeedHash    = Animator.StringToHash("Speed");
    private static readonly int GroundedHash = Animator.StringToHash("Grounded");
    private static readonly int AttackHash   = Animator.StringToHash("Attack");
    private static readonly int MoveXHash    = Animator.StringToHash("MoveX");
    private static readonly int MoveYHash    = Animator.StringToHash("MoveY");

    [SerializeField] private float speedDampTime = 0.1f; // starting value, seconds

    private Animator animator;

    private void Awake() => animator = GetComponent<Animator>();

    public void SetLocomotion(float speed, Vector2 localMove, bool grounded)
    {
        animator.SetFloat(SpeedHash, speed, speedDampTime, Time.deltaTime); // damped: no popping between blends
        animator.SetFloat(MoveXHash, localMove.x, speedDampTime, Time.deltaTime);
        animator.SetFloat(MoveYHash, localMove.y, speedDampTime, Time.deltaTime);
        animator.SetBool(GroundedHash, grounded);
    }

    public void PlayAttack() => animator.SetTrigger(AttackHash);
    public void CancelAttack() => animator.ResetTrigger(AttackHash);
}
```

- Call the damped `SetFloat` every frame (it smooths over time); calling it once does almost nothing.
- Triggers stay set until a transition consumes them. If the attack can't happen now (stunned), the trigger fires
  later at a surprising moment - `ResetTrigger` when the request expires, or use a Bool you clear yourself.
- Same for state names: `Animator.StringToHash("Base Layer.Attack")` for `Play`/`CrossFade` and
  `GetCurrentAnimatorStateInfo(0).shortNameHash == AttackStateHash` checks.

### 2. Build locomotion with a blend tree, not many states

- **1D blend tree** on `Speed`: Idle (0), Walk (about 1.5), Run (about 5). Thresholds = the clip's real speed in m/s
  (sample values; read them from the clips' root motion or measure) so feet don't slide. Untick *Automate
  Thresholds* to type them.
- **2D Freeform Directional** on `MoveX`/`MoveY` for strafing: idle at (0,0), walk clips at radius 1, run clips at
  radius 2 in eight directions.
- Keep one `Locomotion` blend-tree state plus a handful of action states (Jump, Fall, Land, Attack, Hit, Die).
  An Animator with 40 states wired to each other is a sign logic belongs in code.

### 3. Make transitions responsive

| Setting | Locomotion <-> action | Action -> back to locomotion |
|---|---|---|
| Has Exit Time | Off (react to the parameter immediately) | On, exit time 0.8-0.9 (sample) to finish the clip |
| Transition Duration | 0.05-0.15 s (sample) | 0.1-0.25 s (sample) |
| Fixed Duration | On (seconds, not % of clip) | On |
| Interruption Source | Current State or Next State for attacks/dodges that can be cancelled | None |

- "My animation starts late" is almost always *Has Exit Time* left on.
- Use **Any State** only for truly global states (Hit, Die) and untick *Can Transition To Self*, or the state
  restarts every frame while the condition holds.
- For code-chosen states (combo step 3, emotes), `animator.CrossFadeInFixedTime(StateHash, 0.1f, layer)` is clearer
  than wiring transitions.

### 4. Layers and avatar masks (upper-body actions while moving)

1. Create an **Avatar Mask** (Humanoid: enable spine, chest, arms, head; disable legs and root).
2. Add a layer `UpperBody`: Weight 1, Mask = that mask, Blending = **Override** (Additive only for small offsets such
   as breathing or recoil, authored as additive clips).
3. Put an `Empty` default state in the layer and transitions Empty -> Attack -> Empty.
4. Fade the layer in code when needed:

```csharp
private int upperBodyLayer;
private void Start() => upperBodyLayer = animator.GetLayerIndex("UpperBody");

private void Update()
{
    float target = isAiming ? 1f : 0f;
    float w = Mathf.MoveTowards(animator.GetLayerWeight(upperBodyLayer), target, Time.deltaTime * 5f);
    animator.SetLayerWeight(upperBodyLayer, w);
}
```

- **IK Pass** on a layer is required for `OnAnimatorIK` to be called for it (Humanoid only).
- **Sync** layers reuse the state machine of another layer with different clips (injured walk); cheaper than
  duplicating states.

### 5. Root motion

Use root motion when the clip's movement must match exactly (attacks that lunge, climbing, cinematic moves). Keep
in-place clips plus code movement for player locomotion that must be responsive.

```csharp
[RequireComponent(typeof(Animator), typeof(CharacterController))]
public class RootMotionDriver : MonoBehaviour
{
    private Animator animator;
    private CharacterController cc;
    private float verticalVelocity;

    private void Awake()
    {
        animator = GetComponent<Animator>();
        cc = GetComponent<CharacterController>();
        animator.applyRootMotion = true;
    }

    // Defining OnAnimatorMove makes this script responsible for applying root motion.
    private void OnAnimatorMove()
    {
        Vector3 delta = animator.deltaPosition;
        verticalVelocity = cc.isGrounded ? -2f : verticalVelocity + Physics.gravity.y * Time.deltaTime;
        delta.y = verticalVelocity * Time.deltaTime;  // clips drive XZ, gravity drives Y
        cc.Move(delta);
        transform.rotation *= animator.deltaRotation;
    }
}
```

- With a **Rigidbody**, set Animator Update Mode to **Animate Physics** and in `OnAnimatorMove` set
  `body.linearVelocity = animator.deltaPosition / Time.deltaTime` (keep the current Y), or use `body.MovePosition`.
- Clip import settings > Root Transform Rotation/Position (Y) "Bake Into Pose" decide which axes the clip may move.
  Bake Y for walking on flat ground; bake rotation for straight runs so they don't drift.
- If the model moves but the GameObject stays behind (snaps back at loop), root motion is off or the clip's motion is
  baked into pose.

### 6. Animation events

- Add events in the clip's import settings (Animation tab > Events) for model clips, or the Animation window for
  Unity clips. Function name must match a **public or private method on a script on the same GameObject as the
  Animator**. Allowed parameter: none, or one `float`, `int`, `string`, `Object`, or `AnimationEvent`.

```csharp
// On the same GameObject as the Animator
public class AttackEvents : MonoBehaviour
{
    [SerializeField] private Collider hitbox;
    public void HitboxOn()  => hitbox.enabled = true;   // event at the impact frame
    public void HitboxOff() => hitbox.enabled = false;  // event at end of active frames
    public void Footstep(AnimationEvent e) { if (e.animatorClipInfo.weight > 0.5f) PlayStep(); }
    private void PlayStep() { }
}
```

- During blends both clips fire events. Filter by `animatorClipInfo.weight` (as above) for footsteps.
- Events can be skipped when a transition leaves the clip before the event time, so never put cleanup (hitbox off,
  "can move again") only in an event. Also reset in the state exit: a `StateMachineBehaviour.OnStateExit`, or a
  timer in code.

### 7. Variants without duplicating controllers

Use an **Animator Override Controller** per enemy type or weapon: same states and parameters, different clips.
Swap at runtime with `animator.runtimeAnimatorController = overrideController;` (resets state - do it when idle).

### 8. When to use code tweens instead

Use the Animator for skinned characters and multi-clip state. For a door sliding, a pickup bobbing, a UI panel
fading, or a button punch-scale, an Animator is heavy (it evaluates every frame even when idle and writes all
animated properties). Use a small code tween:

```csharp
public static class Tween
{
    public static async Awaitable ScaleTo(Transform t, Vector3 to, float seconds, System.Threading.CancellationToken ct)
    {
        Vector3 from = t.localScale;
        for (float e = 0f; e < seconds; e += Time.deltaTime)
        {
            float k = 1f - Mathf.Pow(1f - e / seconds, 3f); // ease-out cubic
            t.localScale = Vector3.LerpUnclamped(from, to, k);
            await Awaitable.NextFrameAsync(ct);
        }
        t.localScale = to;
    }
}
// usage: await Tween.ScaleTo(transform, Vector3.one * 1.2f, 0.15f, destroyCancellationToken);
```

On 2022.3 write the same loop as a coroutine. If the project already uses a tween library, use that one instead of
adding this; don't add a second library.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Animation starts late | Has Exit Time on the transition | Turn it off for reactive transitions |
| Attack plays at a random later time | Trigger stayed set | `ResetTrigger`, or a Bool cleared by code |
| State restarts every frame | Any State transition with Can Transition To Self | Untick it |
| Parameter does nothing, no error | Name typo or wrong case | Copy the exact name; hash once in a static field |
| Feet slide | Blend thresholds don't match clip speeds | Set thresholds to clip speeds |
| Character drifts / snaps back at loop end | Root motion vs Bake Into Pose mismatch | Bake Y/rotation, or enable root motion |
| "AnimationEvent has no receiver" | Method not on the Animator's GameObject | Move script or add a relay |
| Upper-body attack freezes legs | No avatar mask on the layer | Mask out legs and root |
| Props snap to odd values when states change | Write Defaults mixed across states | Pick one Write Defaults setting for the whole controller |
| Animator costs CPU off-screen | Culling Mode Always Animate | Cull Update Transforms or Cull Completely for background characters |

## Done when

- [ ] All parameters and state names used in code are hashed once in `static readonly int` fields.
- [ ] Reactive transitions have Has Exit Time off and short fixed durations; Play test feels immediate.
- [ ] Locomotion is a blend tree with thresholds matching clip speeds; no foot sliding at walk and run.
- [ ] Layers that play partial-body actions have avatar masks.
- [ ] Gameplay-critical resets (hitbox off, movement unlocked) do not rely only on animation events.
- [ ] Simple prop/UI motion uses tweens, not extra Animators.
- [ ] No Console warnings about missing parameters or event receivers during a full play-through of the feature.
