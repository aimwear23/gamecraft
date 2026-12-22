---
name: monogame
description: Build games with MonoGame 3.8.x in C# - dotnet templates, the Game class lifecycle, the Content Pipeline (MGCB and its editor), SpriteBatch with correct sampler and blend states, pixel-perfect render targets, fixed vs variable timestep, keyboard/mouse/gamepad input with edge detection, and dotnet publish for Windows, macOS and Linux. Use when someone says "MonoGame project", "Content.Load can't find file", "MGCB editor", "SpriteBatch blurry", "MonoGame timestep", "IsFixedTimeStep", "MonoGame input pressed once", "publish MonoGame game", or "XNA".
---

# MonoGame 3.8

MonoGame is a C# framework descended from XNA: one `Game` subclass with `Initialize`, `LoadContent`, `Update` and
`Draw`, a content pipeline that pre-builds assets into `.xnb` files, and `SpriteBatch` for 2D drawing. The
recurring problems are content not built or loaded by the wrong name, wrong sampler/blend state, timestep
confusion, and input read as "held" instead of "pressed". Get those right and the rest is plain C#.

## Check first

- Open the `.csproj`: `MonoGame.Framework.DesktopGL` (cross-platform OpenGL), `MonoGame.Framework.WindowsDX`
  (Windows, DirectX 11) or the newer `MonoGame.Framework.Native` targets. Note the version. Written for
  **MonoGame 3.8.4 to 3.8.6** (3.8.6.1 is the current stable release as of late 2026). The `Game`/`SpriteBatch`/
  `Content` APIs below are unchanged since 3.8.0, and largely since XNA 4.0.
- .NET SDK: `dotnet --version`. MonoGame 3.8.4+ recommends the .NET 9 SDK as a minimum and supports .NET 10; older
  3.8.x projects target .NET 6 or 8. Match the project's `TargetFramework`; do not bump it as a side effect.
- 3.8.5 added experimental `DesktopVK` (Vulkan) and `WindowsDX12` targets and an early "Content Builder" (a C#
  project that builds content instead of a `.mgcb` file). Use them only if the project already does; this skill
  uses DesktopGL and MGCB, the stable path.
- Find `Content/Content.mgcb` and `.config/dotnet-tools.json` (lists `dotnet-mgcb` and `dotnet-mgcb-editor*`
  tools). Their tool versions must match the MonoGame package version.
- Existing structure: scene/screen manager, ECS library (e.g. a component framework), or everything in `Game1`?
  Extend what exists.

## Playbook

### 1. New project

```bash
dotnet new install MonoGame.Templates.CSharp         # once per machine (add @3.8.x to pin a version)
dotnet new list monogame                              # shows available template short names
dotnet new mgdesktopgl -o MyGame
cd MyGame
dotnet tool restore                                   # installs MGCB tools listed in .config/dotnet-tools.json
dotnet run
```

Open the content editor with `dotnet mgcb-editor Content/Content.mgcb` from the project folder (build once first or
run `dotnet tool restore`). In VS Code the community "MonoGame for VSCode" extension adds a button for it.

### 2. Game class lifecycle

```csharp
using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Input;

public class Game1 : Game
{
    private readonly GraphicsDeviceManager _graphics;
    private SpriteBatch _spriteBatch;
    private Texture2D _player;
    private SpriteFont _font;

    public Game1()
    {
        _graphics = new GraphicsDeviceManager(this);   // must be created in the constructor
        Content.RootDirectory = "Content";
        IsMouseVisible = true;
        Window.AllowUserResizing = true;
    }

    protected override void Initialize()
    {
        _graphics.PreferredBackBufferWidth = 1280;     // starting value
        _graphics.PreferredBackBufferHeight = 720;
        _graphics.SynchronizeWithVerticalRetrace = true;
        _graphics.ApplyChanges();                      // nothing changes until this is called
        base.Initialize();                             // calls LoadContent; keep it last
    }

    protected override void LoadContent()
    {
        _spriteBatch = new SpriteBatch(GraphicsDevice);
        _player = Content.Load<Texture2D>("sprites/player"); // asset name: path in .mgcb, no extension
        _font = Content.Load<SpriteFont>("fonts/ui");
    }

    protected override void Update(GameTime gameTime)
    {
        Input.Update();                                // see step 6
        if (Input.Pressed(Keys.Escape)) Exit();
        float dt = (float)gameTime.ElapsedGameTime.TotalSeconds;
        // game logic using dt
        base.Update(gameTime);                         // updates registered GameComponents
    }

    protected override void Draw(GameTime gameTime)
    {
        GraphicsDevice.Clear(Color.Black);
        _spriteBatch.Begin(samplerState: SamplerState.PointClamp);  // PointClamp: crisp pixel art
        _spriteBatch.Draw(_player, new Vector2(100, 100), Color.White);
        _spriteBatch.DrawString(_font, "Score: 0", new Vector2(8, 8), Color.White);
        _spriteBatch.End();
        base.Draw(gameTime);
    }
}
```

Order: constructor, `Initialize` (graphics settings, non-content setup), `LoadContent` (once, after the device
exists), then `Update`/`Draw` every frame. `Content.Load` caches by name, so loading the same asset twice returns
the same object; `Content.Unload()` disposes everything that manager loaded (use one `ContentManager` per level for
level-scoped assets: `new ContentManager(Services, "Content")`).

### 3. Content Pipeline (MGCB)

Add files with the MGCB Editor (Add > Existing Item), or edit `Content.mgcb` as text. A texture entry for pixel
art:

```
#begin sprites/player.png
/importer:TextureImporter
/processor:TextureProcessor
/processorParam:ColorKeyEnabled=False
/processorParam:GenerateMipmaps=False
/processorParam:PremultiplyAlpha=True
/processorParam:ResizeToPowerOfTwo=False
/processorParam:TextureFormat=Color
/build:sprites/player.png
```

Common importer/processor pairs:

| Asset | Importer | Processor | Load as |
|---|---|---|---|
| `.png`, `.jpg` | `TextureImporter` | `TextureProcessor` | `Texture2D` |
| `.spritefont` (XML describing a TTF) | `FontDescriptionImporter` | `FontDescriptionProcessor` | `SpriteFont` |
| `.wav` short sound | `WavImporter` | `SoundEffectProcessor` | `SoundEffect` |
| `.ogg`/`.mp3` music | `OggImporter`/`Mp3Importer` | `SongProcessor` | `Song` |
| `.fx` shader | `EffectImporter` | `EffectProcessor` | `Effect` |
| `.fbx` model | `FbxImporter` | `ModelProcessor` | `Model` |

- The `MonoGame.Content.Builder.Task` package builds content as part of `dotnet build`; output lands in
  `bin/.../Content/*.xnb`.
- Content names are case-sensitive on Linux and macOS.
- `.spritefont` files reference a font by name or a `.ttf` path next to them; ship fonts whose licence allows it.
- Loading raw files without the pipeline (mods, user content): `Texture2D.FromFile(GraphicsDevice, path)`; those
  textures are **not** premultiplied (see step 4).

### 4. SpriteBatch states that matter

```csharp
_spriteBatch.Begin(
    sortMode: SpriteSortMode.Deferred,     // draw in call order; BackToFront/FrontToBack sort by layerDepth
    blendState: BlendState.AlphaBlend,     // expects premultiplied alpha (pipeline default)
    samplerState: SamplerState.PointClamp, // pixel art; LinearClamp for smooth art
    transformMatrix: _camera.Matrix);      // world-to-screen transform (camera)
```

- Content-processed textures are premultiplied (`PremultiplyAlpha=True`), which matches `BlendState.AlphaBlend`.
  For `Texture2D.FromFile` textures use `BlendState.NonPremultiplied`, or dark fringes appear around edges.
- Fade a sprite with `Color.White * 0.5f` (premultiplied-correct), not `new Color(255, 255, 255, 128)`.
- Minimise `Begin`/`End` pairs and texture switches: pack sprites into atlases and draw with source rectangles.

Camera matrix:

```csharp
public sealed class Camera2D
{
    public Vector2 Position;      // world point at the screen centre
    public float Zoom = 1f;
    public Matrix Matrix { get; private set; }
    public void Update(Viewport vp) =>
        Matrix = Matrix.CreateTranslation(-MathF.Round(Position.X), -MathF.Round(Position.Y), 0)
               * Matrix.CreateScale(Zoom, Zoom, 1)
               * Matrix.CreateTranslation(vp.Width / 2f, vp.Height / 2f, 0);
    public Vector2 ScreenToWorld(Vector2 p) => Vector2.Transform(p, Matrix.Invert(Matrix));
}
```

### 5. Pixel-perfect scaling with a render target

```csharp
private const int VirtualW = 320, VirtualH = 180;   // starting value: logical resolution
private RenderTarget2D _target;
private Rectangle _dest;

private bool _resizing;

// LoadContent:
_target = new RenderTarget2D(GraphicsDevice, VirtualW, VirtualH);
Window.ClientSizeChanged += OnResize;
UpdateDest();

private void OnResize(object sender, EventArgs e)
{
    var c = Window.ClientBounds;
    if (_resizing || c.Width == 0 || c.Height == 0) return; // ApplyChanges may re-raise; 0 when minimised
    _resizing = true;
    _graphics.PreferredBackBufferWidth = c.Width;          // keep the back buffer equal to the window
    _graphics.PreferredBackBufferHeight = c.Height;
    _graphics.ApplyChanges();
    _resizing = false;
    UpdateDest();
}

private void UpdateDest()
{
    var b = GraphicsDevice.PresentationParameters.Bounds;
    int scale = Math.Max(1, Math.Min(b.Width / VirtualW, b.Height / VirtualH));  // integer scale
    int w = VirtualW * scale, h = VirtualH * scale;
    _dest = new Rectangle((b.Width - w) / 2, (b.Height - h) / 2, w, h);
}

protected override void Draw(GameTime gameTime)
{
    GraphicsDevice.SetRenderTarget(_target);
    GraphicsDevice.Clear(Color.CornflowerBlue);
    _spriteBatch.Begin(samplerState: SamplerState.PointClamp, transformMatrix: _camera.Matrix);
    DrawWorld();
    _spriteBatch.End();

    GraphicsDevice.SetRenderTarget(null);
    GraphicsDevice.Clear(Color.Black);                 // letterbox bars
    _spriteBatch.Begin(samplerState: SamplerState.PointClamp);
    _spriteBatch.Draw(_target, _dest, Color.White);
    _spriteBatch.End();
}
```

Mouse to virtual coordinates: `(mouse - _dest.Location) / scale`. For a camera inside the render target, use the
virtual size (`new Viewport(0, 0, VirtualW, VirtualH)`) when building the camera matrix.

### 6. Input with pressed/released detection

```csharp
public static class Input
{
    private static KeyboardState _kb, _prevKb;
    private static GamePadState _pad, _prevPad;
    private static MouseState _mouse, _prevMouse;

    public static void Update()
    {
        _prevKb = _kb; _kb = Keyboard.GetState();
        _prevPad = _pad; _pad = GamePad.GetState(PlayerIndex.One);
        _prevMouse = _mouse; _mouse = Mouse.GetState();
    }
    public static bool Down(Keys k) => _kb.IsKeyDown(k);
    public static bool Pressed(Keys k) => _kb.IsKeyDown(k) && _prevKb.IsKeyUp(k);
    public static bool Pressed(Buttons b) => _pad.IsButtonDown(b) && _prevPad.IsButtonUp(b);
    public static bool Clicked => _mouse.LeftButton == ButtonState.Pressed && _prevMouse.LeftButton == ButtonState.Released;
    public static Point MousePosition => _mouse.Position;

    public static Vector2 Move()
    {
        var v = _pad.ThumbSticks.Left * new Vector2(1, -1);   // stick Y is up-positive; screen Y is down
        if (Down(Keys.A) || Down(Keys.Left)) v.X -= 1;
        if (Down(Keys.D) || Down(Keys.Right)) v.X += 1;
        if (Down(Keys.W) || Down(Keys.Up)) v.Y -= 1;
        if (Down(Keys.S) || Down(Keys.Down)) v.Y += 1;
        return v.LengthSquared() > 1 ? Vector2.Normalize(v) : v;
    }
}
```

`GamePad.GetState` applies a default dead zone (`GamePadDeadZone.IndependentAxes`); pass
`GamePadDeadZone.Circular` for smoother analog movement. Call `Input.Update()` once at the top of `Update`; with
fixed timestep, `Update` may run several times per frame, which is fine because states are compared per update.
Mouse buttons outside the window still report; check `IsActive` before acting on clicks.

### 7. Timestep

- Default: `IsFixedTimeStep = true`, `TargetElapsedTime = 1/60 s`. `Update` is called as often as needed to catch
  up (several times per `Draw` if behind; `gameTime.IsRunningSlowly` is then true), and `ElapsedGameTime` is always
  the target. Simple and deterministic; good for most 2D games.
- On 120/144 Hz monitors with vsync, fixed 60 Hz updates make motion judder (frames repeat). For smooth high-refresh
  play: `IsFixedTimeStep = false`, keep vsync, and run your own accumulator with interpolation:

```csharp
private const double Step = 1.0 / 60.0;
private double _acc;

protected override void Update(GameTime gameTime)
{
    Input.Update();
    _acc += Math.Min(gameTime.ElapsedGameTime.TotalSeconds, 0.25);
    while (_acc >= Step) { _world.FixedUpdate((float)Step); _acc -= Step; }
    _alpha = (float)(_acc / Step);   // in Draw: position = Vector2.Lerp(prev, current, _alpha)
    base.Update(gameTime);
}
```

Pick one model per project and document it at the top of `Game1`. `InactiveSleepTime` (default 20 ms) throttles the
game when the window is unfocused; pause gameplay on `Deactivated` events too.

### 8. Audio

```csharp
SoundEffect jump = Content.Load<SoundEffect>("sfx/jump");
jump.Play(volume: 0.6f, pitch: 0f, pan: 0f);        // fire-and-forget, overlapping OK
MediaPlayer.IsRepeating = true;
MediaPlayer.Volume = 0.5f;                          // starting value
MediaPlayer.Play(Content.Load<Song>("music/theme"));
```

Use `SoundEffectInstance` (`jump.CreateInstance()`) when you need to stop, loop or change a sound while it plays.

### 9. Publish

```bash
dotnet publish -c Release -r win-x64   -p:PublishReadyToRun=false -p:TieredCompilation=false --self-contained
dotnet publish -c Release -r linux-x64 -p:PublishReadyToRun=false -p:TieredCompilation=false --self-contained
dotnet publish -c Release -r osx-arm64 -p:PublishReadyToRun=false -p:TieredCompilation=false --self-contained
```

- Output: `bin/Release/<tfm>/<rid>/publish/`. Ship the whole folder (executable, native libraries, `Content/`).
- Self-contained means players need no .NET install. ReadyToRun and tiered compilation stay off to avoid gameplay
  micro-stutters (the templates set both to `false`).
- Avoid `PublishSingleFile` for games (self-extracting, slow start). NativeAOT (`-p:PublishAot=true`) works with
  DesktopGL but not WindowsDX, forbids runtime reflection/`XmlSerializer`, and may need
  `ContentTypeReaderManager.AddTypeCreator()` for custom content readers.
- macOS: build `osx-arm64` (and `osx-x64` for Intel), wrap in an `.app` bundle with an `Info.plist`, then sign and
  notarise for distribution outside the App Store. Linux: mark the binary executable (`chmod +x`) and test on a
  clean distro.
- WindowsDX builds run only on Windows; use DesktopGL if you need all three desktops from one project.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `ContentLoadException: file not found` | Asset not in `.mgcb`, wrong name, extension included, or case mismatch | Add it in MGCB; load by path without extension; match case |
| `dotnet mgcb-editor` not found | Tools not restored | `dotnet tool restore` in the project folder |
| Content build errors after upgrading MonoGame | Tool versions in `dotnet-tools.json` differ from the package | Set tool versions to the same 3.8.x |
| Pixel art blurry | Default `LinearClamp` sampler, or fractional scale | `SamplerState.PointClamp`; integer render-target scale |
| Dark halos around sprites | Non-premultiplied texture drawn with `AlphaBlend` | `BlendState.NonPremultiplied` for `FromFile` textures |
| Window size change ignored | Forgot `ApplyChanges()` | Call it after setting preferred sizes |
| Action fires every frame while key held | Using `IsKeyDown` for one-shot actions | Compare with previous state (`Pressed`) |
| Judder on 144 Hz monitors | Fixed 60 Hz updates with vsync | Variable timestep + own accumulator + interpolation |
| Game stutters for the first minutes after launch | Tiered JIT recompiling hot paths | `TieredCompilation=false` (template default) |
| Published game crashes on another PC | Framework-dependent publish, or missing `Content` folder | `--self-contained`; ship the full publish folder |

## Done when

- [ ] `dotnet build` builds code and content with no warnings about missing assets; MGCB tool versions match the
      MonoGame package.
- [ ] All `Content.Load` names match `.mgcb` paths exactly (test on Linux/macOS or check case by hand).
- [ ] Sprites are crisp (PointClamp + integer scaling for pixel art) with no dark edges.
- [ ] One timestep model is chosen and documented; movement is correct at 60 and 144 Hz.
- [ ] One-shot actions use pressed detection; gamepad and keyboard both work.
- [ ] `dotnet publish` output for each target OS runs on a machine without the .NET SDK.
