---
name: unity-urp-rendering
description: Configures the Universal Render Pipeline for a game - URP asset and renderer setup per quality level, renderer features (including Render Graph custom passes), Shader Graph basics, post-processing Volumes, baked vs realtime lighting with light probes, and the 2D Renderer with 2D lights and shadows. Use when "set up URP", "post processing not showing", "bloom doesn't work", "make a custom shader", "outline / full screen effect", "lighting looks flat", "bake lighting", "2D lights", or "pink materials after switching to URP".
---

# Unity URP rendering

URP is configured by assets, not code: a **URP Asset** (quality and features) points to one or more **Renderer
assets** (Universal or 2D), cameras pick a renderer, and **Volumes** layer post-processing on top. Most "it doesn't
render" problems are a setting on one of those three. Set them up deliberately per quality level, bake what doesn't
move, and only write code (renderer features) for effects the built-in features can't do.

## Check first

- Written for **Unity 6 (6000.x) with URP 17+**, where **Render Graph** is the only path for custom passes from
  Unity 6.4 (Compatibility Mode was removed; on 6.0-6.3 it still exists but is deprecated). Custom passes written
  for 2022.3 (`Execute(ScriptableRenderContext, ref RenderingData)`, `cmd.Blit`) must be ported
  ([references/renderer-feature.md](references/renderer-feature.md)). On **2022.3 LTS** (URP 14) the asset/Volume/
  lighting parts below apply; custom passes use the older API.
- Which pipeline is active: Project Settings > Graphics > Default Render Pipeline, and Project Settings > Quality >
  each level's Render Pipeline Asset. A quality level with no asset falls back to the Graphics default.
- Find the existing assets (often `Assets/Settings/`): `*_RPAsset`/`URP-*.asset`, `*_Renderer.asset`,
  `DefaultVolumeProfile`, `UniversalRenderPipelineGlobalSettings`. Edit them; don't create parallel ones.
- 2D or 3D game? 2D lights only work with the **2D Renderer**; 3D lights and the 2D Renderer don't mix on one camera.
- Pink/magenta materials mean shaders not compatible with URP (usually Built-in Standard). Use
  Window > Rendering > Render Pipeline Converter (Material Upgrade) for built-in materials; custom shaders need
  rewriting or Shader Graph.

## Playbook

### 1. URP Asset per quality level

Create one URP Asset per quality tier and assign it in Project Settings > Quality. Starting values (tune per game):

| Setting | Low (mobile) | Medium | High (desktop) |
|---|---|---|---|
| Rendering Path (on the Renderer) | Forward | Forward+ | Forward+ |
| HDR | Off | On | On |
| MSAA | Off | 2x | 4x (or off + TAA/FXAA) |
| Render Scale | 0.8 | 1.0 | 1.0 |
| Main light shadows / resolution | On / 1024 | On / 2048 | On / 4096 |
| Shadow distance | 30 | 50 | 80-150 |
| Cascades | 1 | 2 | 4 |
| Additional lights | Per vertex or off | Per pixel, no shadows | Per pixel, shadows |
| Soft shadows | Off | On (low) | On (medium/high) |
| SRP Batcher | On | On | On |
| Depth / Opaque Texture | Only if a shader needs it | Same | Same |

- **Forward+** removes the per-object light limit and is required for GPU Resident Drawer; plain Forward is
  cheapest with few lights.
- Turn off what nothing uses (Depth Texture, Opaque Texture, HDR on mobile): each costs memory bandwidth.
- Cameras: one Base camera renders the scene; overlay cameras (UI, weapon) go in its Stack. Each extra base camera
  renders the whole pipeline again.

### 2. Renderer features

Add on the Renderer asset (Add Renderer Feature). Built-in features to try before writing code:

| Feature | Use |
|---|---|
| **Full Screen Pass Renderer Feature** | Full-screen effects with a Fullscreen Shader Graph material (vignette pulse, damage flash, screen distortion) |
| **Render Objects** | Re-render a layer with an override material or depth test: characters visible through walls, first-person weapon on top |
| **Decal** | Projected decals (bullet holes, blood, road markings) |
| **Screen Space Ambient Occlusion** | Contact shadows on desktop |

Write a custom `ScriptableRendererFeature` only when these can't express the effect; Unity 6 template and porting
notes: [references/renderer-feature.md](references/renderer-feature.md).

### 3. Shader Graph basics

- Create > Shader Graph > URP > **Lit** (reacts to lights), **Unlit** (stylised, UI-like), **Sprite Lit/Unlit**
  (2D Renderer), **Fullscreen** (for Full Screen Pass), **Decal**.
- Expose properties in the Blackboard (Reference names like `_BaseColor`, `_Tint`) and set them from code with
  `material.SetColor("_Tint", c)` - or better, cache `Shader.PropertyToID("_Tint")` and pass the int.
- Changing `renderer.material` creates a material instance per object (memory, breaks batching). For per-object
  variation in URP prefer a few shared material variants, or the `renderer.sharedMaterial` when the change should
  affect all users. MaterialPropertyBlocks work but make the renderer SRP Batcher incompatible.
- Common recipes: rim/fresnel (Fresnel Effect node -> Emission), dissolve (Simple Noise > Step against a `_Cutoff`
  property -> Alpha Clip), scrolling texture (Time * speed -> Tiling And Offset), world-space triplanar (Triplanar
  node) for rocks.
- Keep keyword count low (Boolean/Enum keywords multiply variants); use regular float properties + branches for
  rarely-toggled options when build size or compile time grows.

### 4. Post-processing with Volumes

1. The camera must have **Post Processing** ticked (Camera Inspector > Rendering). This is the number one reason
   "bloom doesn't work".
2. Add a GameObject with a **Volume** component, Mode = Global, Profile = new Volume Profile.
3. Add overrides: Tonemapping (ACES or Neutral), Bloom (threshold 1, intensity 0.5 - starting values, needs HDR for
   good results), Color Adjustments, Vignette. Each parameter must have its override checkbox ticked.
4. Local volumes (Mode = Local + a collider) blend in when the camera enters (caves, underwater). Priority decides
   which wins; Blend Distance smooths the transition.
5. Project-wide defaults live in the Default Volume Profile (Project Settings > Graphics > URP Global Settings).

Change at runtime:

```csharp
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

public class DamageVignette : MonoBehaviour
{
    [SerializeField] private Volume volume;
    private Vignette vignette;

    private void Awake()
    {
        // volume.profile returns an instance owned by this Volume (doesn't modify the asset); sharedProfile edits the asset
        if (!volume.profile.TryGet(out vignette))
            vignette = volume.profile.Add<Vignette>(true);
    }

    public void SetIntensity(float value)
    {
        vignette.intensity.Override(Mathf.Clamp01(value));
    }
}
```

Mobile: Bloom (with High Quality Filtering off), Tonemapping and Color Adjustments are usually affordable; Depth of
Field, Motion Blur and SSAO usually are not.

### 5. Lighting: baked vs realtime

| Object / light | Mode | Why |
|---|---|---|
| Sun in an outdoor level with day/night cycle | Realtime | Moves |
| Sun in a static level | Mixed (Baked Indirect or Shadowmask) | Realtime direct + baked bounce |
| Interior fill lights, lamps that never change | Baked | Free at runtime |
| Muzzle flash, explosions | Realtime, no shadows, short range | Transient |
| Level geometry that never moves | Contribute GI = on (Static), receives lightmaps | Gets baked lighting |
| Characters, props that move | Not static, lit by light probes | Can't have lightmaps |

Workflow:

1. Mark static geometry (Static dropdown > Contribute GI). Check its mesh import has **Generate Lightmap UVs** (or
   authored UV2).
2. Window > Rendering > Lighting: create a Lighting Settings asset. Starting values: Lightmapper = Progressive GPU,
   Lightmap Resolution 10-20 texels/unit for medium levels, Max Lightmap Size 2048, Directional Mode = Directional,
   compression on.
3. Light probes for moving objects: in Unity 6 URP prefer **Adaptive Probe Volumes** (URP Asset > Lighting > Light
   Probe System = Adaptive Probe Volumes, then add an Adaptive Probe Volume covering the level). Otherwise place a
   Light Probe Group with denser probes where lighting changes (doorways, shadow edges).
4. Reflection probes in each distinct area (box projection for interiors), baked.
5. Generate Lighting. Rebake whenever static geometry or baked lights change; commit the lighting data assets with
   the scene.

Dynamic objects looking flat/black in a baked level = no probes nearby. Lightmap seams/blotches = too low
resolution or overlapping UVs (Scene view draw mode "Baked Lightmap" and "UV Overlap" show them).

### 6. 2D Renderer and 2D lights

1. Create > Rendering > URP Asset (with 2D Renderer). Assign it (Graphics and Quality settings), or add the 2D
   Renderer to the existing URP Asset's renderer list and select it on the camera.
2. Sprites use **Sprite-Lit-Default** to receive 2D lights (Sprite-Unlit-Default ignores them).
3. Add a **Global Light 2D** (ambient, intensity 0.2-0.4 for night scenes - starting value) plus Spot/Freeform/Sprite
   Light 2D for local lights. Each light's **Target Sorting Layers** must include the sprites' sorting layers.
4. Shadows: add **Shadow Caster 2D** to occluders (or Composite Shadow Caster 2D for tilemaps) and enable shadows on
   the light (Shadow Strength > 0).
5. Normal maps: add the normal map as a sprite Secondary Texture named `_NormalMap` in the Sprite Editor, and enable
   Normal Maps on the light (Quality: Accurate for close-up, Fast otherwise).
6. 2D post-processing works the same way (camera Post Processing + Volume).
7. Pixel art: add the **Pixel Perfect Camera** component (URP version) with reference resolution and assets PPU
   matching the art.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Post-processing does nothing | Camera Post Processing unticked, override checkbox unticked, Volume layer mask | Tick both; check camera Volume Mask |
| Pink materials | Built-in shaders | Render Pipeline Converter; Shader Graph for custom shaders |
| Changes to URP Asset seem ignored | Quality level uses a different URP Asset | Check Project Settings > Quality for the active level |
| Custom renderer feature does nothing on Unity 6 | Old `Execute`/`cmd.Blit` API; Render Graph ignores it | Implement `RecordRenderGraph` |
| 2D light doesn't affect sprite | Sprite-Unlit material or sorting layer not targeted | Sprite-Lit-Default; add layer to Target Sorting Layers |
| Moving objects dark in baked level | No light probes | Adaptive Probe Volume or Light Probe Group |
| Lightmap blotches/seams | Low resolution, overlapping UVs | Raise resolution; Generate Lightmap UVs |
| Frame time doubles with UI camera | Second Base camera | Make it Overlay in the base camera's Stack |
| Bloom blows out everything | Threshold too low, no tonemapping | Threshold ~1, add Tonemapping |
| Draw calls rise after colour change | `renderer.material` instanced materials | Shared material variants; cache property IDs |

## Done when

- [ ] Every quality level has an intended URP Asset assigned; unused features (depth/opaque texture, HDR on mobile)
      are off.
- [ ] Post-processing is visible in the Game view and in a build; Volume overrides are ticked.
- [ ] No pink materials remain (search the project for Built-in Standard shaders).
- [ ] Static geometry is baked; moving objects get probe lighting; lighting data is committed.
- [ ] Custom renderer features (if any) implement `RecordRenderGraph` and show in Frame Debugger as their own pass.
- [ ] 2D projects: lights target the right sorting layers, sprites use Sprite-Lit, shadows cast where intended.
- [ ] Frame time measured on the lowest target device with the Low quality asset (see unity-profiling).
