# Custom renderer feature with Render Graph (URP 17+, Unity 6)

Use this only when the built-in Full Screen Pass / Render Objects features can't express the effect. The example
applies a full-screen material (for example a tint or colour-grading Shader Graph) after opaques and transparents,
before post-processing.

## Feature and pass

```csharp
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.RenderGraphModule.Util;
using UnityEngine.Rendering.Universal;

public class TintRendererFeature : ScriptableRendererFeature
{
    [SerializeField] private Material material;                        // Fullscreen Shader Graph material
    [SerializeField] private RenderPassEvent passEvent = RenderPassEvent.BeforeRenderingPostProcessing;

    private TintPass pass;

    public override void Create()
    {
        pass = new TintPass { renderPassEvent = passEvent };
    }

    public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData renderingData)
    {
        if (material == null) return;
        CameraType type = renderingData.cameraData.cameraType;
        if (type != CameraType.Game && type != CameraType.SceneView) return; // skip previews and reflection probes
        pass.Setup(material);
        renderer.EnqueuePass(pass);
    }

    private class TintPass : ScriptableRenderPass
    {
        private Material material;

        public void Setup(Material mat)
        {
            material = mat;
            requiresIntermediateTexture = true; // we read the camera colour, so it can't be the back buffer
        }

        public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
        {
            UniversalResourceData resourceData = frameData.Get<UniversalResourceData>();
            if (resourceData.isActiveTargetBackBuffer) return; // cannot sample the back buffer

            TextureHandle source = resourceData.activeColorTexture;
            TextureDesc desc = renderGraph.GetTextureDesc(source);
            desc.name = "_TintColor";
            desc.clearBuffer = false;
            TextureHandle destination = renderGraph.CreateTexture(desc);

            var blit = new RenderGraphUtils.BlitMaterialParameters(source, destination, material, 0);
            renderGraph.AddBlitPass(blit, "Tint");

            resourceData.cameraColor = destination; // later passes read our result; no copy back needed
        }
    }
}
```

Notes:

- The material's shader samples the source through `_BlitTexture`. A **Fullscreen Shader Graph** does this with the
  *URP Sample Buffer* node set to **BlitSource**. A hand-written shader includes
  `Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl`, uses `#pragma vertex Vert`, and samples
  `SAMPLE_TEXTURE2D_X(_BlitTexture, sampler_LinearClamp, input.texcoord)`.
- Set per-frame material values (`material.SetFloat`) from a MonoBehaviour or from a Volume component you define,
  not by creating materials inside the pass.
- If the feature creates its own material (`CoreUtils.CreateEngineMaterial(shader)`), destroy it in
  `protected override void Dispose(bool disposing)` with `CoreUtils.Destroy(material)`.
- Look at the pass in Window > Analysis > Render Graph Viewer and in the Frame Debugger.
- The URP package ships Render Graph samples (Package Manager > Universal RP > Samples); import them when you need
  raster passes with multiple inputs, compute passes or frame data sharing between passes.

## Porting a 2022.3 (URP 14) pass

| URP 14 | URP 17 Render Graph |
|---|---|
| `Execute(ScriptableRenderContext context, ref RenderingData data)` | `RecordRenderGraph(RenderGraph rg, ContextContainer frameData)` |
| `OnCameraSetup` / `Configure` allocating `RTHandle`s | `renderGraph.CreateTexture(desc)` per frame (pooled by Render Graph) |
| `renderingData.cameraData.renderer.cameraColorTargetHandle` | `frameData.Get<UniversalResourceData>().activeColorTexture` |
| `cmd.Blit` / `Blitter.BlitCameraTexture` | `renderGraph.AddBlitPass(...)` or a raster pass with `Blitter.BlitTexture` |
| `CommandBufferPool.Get` + `context.ExecuteCommandBuffer` | `renderGraph.AddRasterRenderPass<PassData>(...)` with `builder.SetRenderFunc` |
| Compatibility Mode toggle | Removed in Unity 6.4; port instead of relying on it |

Minimal raster pass shape for drawing with your own command logic:

```csharp
private class PassData { public TextureHandle source; public Material material; }

public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
{
    var resourceData = frameData.Get<UniversalResourceData>();
    TextureHandle source = resourceData.activeColorTexture;
    TextureDesc desc = renderGraph.GetTextureDesc(source);
    desc.name = "_MyEffect"; desc.clearBuffer = false;
    TextureHandle destination = renderGraph.CreateTexture(desc);

    using (var builder = renderGraph.AddRasterRenderPass<PassData>("My Effect", out var data))
    {
        data.source = source;
        data.material = material;
        builder.UseTexture(source, AccessFlags.Read);
        builder.SetRenderAttachment(destination, 0, AccessFlags.Write);
        builder.SetRenderFunc((PassData d, RasterGraphContext ctx) =>
            Blitter.BlitTexture(ctx.cmd, d.source, new Vector4(1, 1, 0, 0), d.material, 0));
    }

    resourceData.cameraColor = destination;
}
```

Don't capture outer variables in the render function lambda; pass everything through `PassData`, because the
function runs later, when the graph executes.
