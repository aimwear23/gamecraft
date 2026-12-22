---
name: bevy-ecs
description: Write Bevy games with idiomatic ECS for Bevy 0.20 - App and plugins, components with required components, systems and queries, resources, buffered messages vs observers and events, States with OnEnter/DespawnOnExit, FixedUpdate and system sets, asset loading, and fast compile settings - with version-drift warnings. Use when someone says "Bevy game", "Bevy system not running", "Bevy query", "EventWriter not found", "MessageWriter", "Bevy observer", "Bevy states", "Bevy compile is slow", "Bevy plugin", or "upgrade Bevy".
---

# Bevy ECS

Bevy is data-driven: entities are IDs, components are plain structs, systems are functions whose parameters
declare what data they read and write, and the scheduler runs them in parallel. Good Bevy code is many small
systems grouped into plugins, ordered by system sets, gated by states, and communicating through components,
resources, messages and observers rather than shared mutable objects.

## Check first

- **Bevy breaks its API every release (roughly every 3-4 months).** Read the `bevy` version in `Cargo.toml` before
  writing any code. This skill is written for and type-checked against **Bevy 0.20** (October 2026). Code copied from
  tutorials for older versions is the main source of compile errors.
- Version map for the most-hit renames (use the project's version, not the newest):
  - 0.15: required components, `Camera2d`/`Sprite`/`Mesh3d` replace `*Bundle` types.
  - 0.16: `Query::single()`/`single_mut()` return `Result`; systems may return `Result`; `children!` macro;
    `despawn()` is recursive.
  - 0.17: buffered events renamed to **messages** (`#[derive(Message)]`, `MessageWriter::write`, `MessageReader`,
    `add_message`); `Event` now means observer events; `Trigger<E>` became `On<E>`; `StateScoped` became
    `DespawnOnExit`.
  - 0.18: `next_state.set(x)` re-runs `OnExit`/`OnEnter` even if already in `x` (use `set_if_neq` for the old
    behaviour); input sources behind cargo features when default features are off; `AmbientLight` is a component.
  - 0.19: `Resource` types are also components (a type cannot derive both); lifecycle event `Replace` renamed
    `Discard`; scenes renamed (`SceneRoot` to `WorldAssetRoot`).
  - 0.20: lifecycle observers are `On<Add<T>>` (was `On<Add, T>`); `set_if_neq` renamed `set_if_different`;
    pointer events flattened (`Pointer<Press>` to `PointerPress`); built-in schedules use weaker set ordering;
    sprites with equal Z may draw in a different order.
- For any other version, open that version's migration guide on bevy.org ("Learn > Migration Guides") and docs.rs
  for the exact type names before writing code. Never mix APIs from two versions.
- Check `Cargo.toml` features (`default-features = false` means input, audio, windowing may be off) and whether
  `.cargo/config.toml` already has linker settings.
- Third-party crates (physics, tilemaps, input managers) pin to one Bevy minor version; check their compatibility
  table before upgrading Bevy.

## Playbook

### 1. Cargo.toml with fast iteration

```toml
[package]
name = "my_game"
version = "0.1.0"
edition = "2024"

[dependencies]
bevy = "0.20"

[features]
dev = ["bevy/dynamic_linking", "bevy/file_watcher"]  # cargo run --features dev

# compile your crate fast, dependencies optimised (Bevy is unusably slow at opt-level 0)
[profile.dev]
opt-level = 1
[profile.dev.package."*"]
opt-level = 3

[profile.release]
codegen-units = 1
lto = "thin"
```

- `dynamic_linking` links Bevy as a dylib: incremental builds drop from tens of seconds to a few. Development
  only; never ship it (the game then needs the dylib next to it).
- `file_watcher` hot-reloads changed assets.
- Linker: on Linux x86-64, Rust 1.90+ already uses `lld` by default; `mold` is faster still if installed. On
  Windows use `rust-lld` via `.cargo/config.toml`:
  `[target.x86_64-pc-windows-msvc] linker = "rust-lld.exe"`. macOS needs nothing.
- Linux system packages for default features: ALSA and udev development headers (`libasound2-dev libudev-dev` on
  Debian/Ubuntu) plus Wayland/X11 headers. Missing ones show up as `alsa-sys` / `libudev-sys` build failures.
- Bevy needs a recent stable Rust; run `rustup update` when a dependency says it needs a newer `rustc`.

### 2. App, plugins, states

```rust
use bevy::prelude::*;

#[derive(States, Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
enum AppState { #[default] Loading, Menu, InGame, GameOver }

fn main() {
    App::new()
        .add_plugins(DefaultPlugins
            .set(WindowPlugin {
                primary_window: Some(Window { title: "My Game".into(), ..default() }),
                ..default()
            })
            .set(ImagePlugin::default_nearest()))      // pixel art: no texture smoothing
        .init_state::<AppState>()
        .init_resource::<Score>()
        .insert_resource(Time::<Fixed>::from_hz(60.0))  // FixedUpdate rate (64 Hz is the default)
        .add_message::<Scored>()
        .add_plugins((PlayerPlugin, EnemyPlugin))
        .add_systems(Startup, (setup_camera, load_assets))
        .add_systems(Update, check_loaded.run_if(in_state(AppState::Loading)))
        .run();
}

fn setup_camera(mut commands: Commands) { commands.spawn(Camera2d); }
```

One plugin per feature (player, enemies, UI, audio), each in its own module:

```rust
pub struct PlayerPlugin;
impl Plugin for PlayerPlugin {
    fn build(&self, app: &mut App) {
        app.add_systems(OnEnter(AppState::InGame), spawn_player)
            .add_systems(FixedUpdate, (
                read_input.in_set(GameSet::Input),
                apply_velocity.in_set(GameSet::Movement),
            ).run_if(in_state(AppState::InGame)));
    }
}
```

A plain `fn enemy_plugin(app: &mut App) { ... }` also works as a plugin (`.add_plugins(enemy_plugin)`).

### 3. Components and required components

```rust
#[derive(Component, Default)]
#[require(Transform, Velocity, Health)]   // spawning Player inserts these too, using Default
struct Player;

#[derive(Component, Default)]
#[require(Health(5), Velocity)]           // value for a required component: tuple-struct shorthand
struct Boss;

#[derive(Component, Default, Deref, DerefMut)]
struct Velocity(Vec2);

#[derive(Component)]
struct Health(u32);
impl Default for Health { fn default() -> Self { Health(3) } } // starting value
```

Marker components (`Player`, `Enemy`) are cheap and make queries precise. Prefer several small components over one
large "GameObject" struct; systems then touch only the data they need and run in parallel.

### 4. Spawning, children, cleanup by state

```rust
#[derive(Resource)]
struct GameAssets { hero: Handle<Image> }

fn load_assets(mut commands: Commands, asset_server: Res<AssetServer>) {
    commands.insert_resource(GameAssets { hero: asset_server.load("sprites/hero.png") }); // path under assets/
}

fn check_loaded(assets: Res<GameAssets>, server: Res<AssetServer>, mut next: ResMut<NextState<AppState>>) {
    if server.is_loaded_with_dependencies(&assets.hero) { next.set(AppState::Menu); }
}

fn spawn_player(mut commands: Commands, assets: Res<GameAssets>) {
    commands.spawn((
        Name::new("Player"),
        Player,
        Sprite::from_image(assets.hero.clone()),
        Transform::from_xyz(0.0, 0.0, 1.0),
        DespawnOnExit(AppState::InGame),       // removed automatically when leaving InGame
        children![(                            // health bar follows the player
            Sprite::from_color(Color::srgb(1.0, 0.2, 0.2), Vec2::new(16.0, 2.0)),
            Transform::from_xyz(0.0, 12.0, 0.1),
        )],
    ));
}
```

`commands.entity(e).despawn()` removes the entity and its children. Commands are applied later in the frame (at
sync points), so an entity spawned with `Commands` is not visible to queries in the same system.

### 5. Systems and queries

```rust
const SPEED: f32 = 200.0; // starting value, world units per second

fn read_input(keys: Res<ButtonInput<KeyCode>>, mut q: Query<&mut Velocity, With<Player>>) {
    let Ok(mut vel) = q.single_mut() else { return };  // zero or several players: skip this frame
    let mut dir = Vec2::ZERO;
    if keys.pressed(KeyCode::KeyA) || keys.pressed(KeyCode::ArrowLeft) { dir.x -= 1.0; }
    if keys.pressed(KeyCode::KeyD) || keys.pressed(KeyCode::ArrowRight) { dir.x += 1.0; }
    if keys.pressed(KeyCode::KeyW) || keys.pressed(KeyCode::ArrowUp) { dir.y += 1.0; }
    if keys.pressed(KeyCode::KeyS) || keys.pressed(KeyCode::ArrowDown) { dir.y -= 1.0; }
    **vel = dir.normalize_or_zero() * SPEED;
}

fn apply_velocity(time: Res<Time>, mut q: Query<(&mut Transform, &Velocity)>) {
    for (mut t, v) in &mut q {
        t.translation += v.extend(0.0) * time.delta_secs(); // in FixedUpdate, Time is the fixed clock
    }
}

// Single<...> fails validation (system skipped) unless exactly one entity matches
fn collide(
    mut commands: Commands,
    player: Single<(Entity, &Transform), With<Player>>,
    enemies: Query<(Entity, &Transform), (With<Enemy>, Without<Player>)>,
    mut scored: MessageWriter<Scored>,
) {
    let (pe, pt) = *player;
    for (e, t) in &enemies {
        if pt.translation.distance(t.translation) < 12.0 {
            commands.entity(e).despawn();
            commands.trigger(Damage { entity: pe, amount: 1 });
            scored.write(Scored(10));
        }
    }
}

// systems can return Result and use `?`. Unhandled errors PANIC by default; to log them instead:
// app.set_error_handler(bevy::ecs::error::warn);
fn log_player(q: Query<&Transform, With<Player>>) -> Result {
    let t = q.single()?;
    debug!("player at {:?}", t.translation);
    Ok(())
}
```

Query rules: two queries in one system that could touch the same component mutably conflict at startup with a
panic (B0001); make them disjoint with `Without<T>` filters or use a `ParamSet`. `Changed<T>` and `Added<T>` filters
skip unchanged entities. Read-only parameters (`Res`, `&T`) let systems run in parallel; `ResMut`/`&mut T` serialise.

### 6. Ordering: schedules and system sets

```rust
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
enum GameSet { Input, Movement, Collision }

app.configure_sets(FixedUpdate, (GameSet::Input, GameSet::Movement, GameSet::Collision).chain())
   .add_systems(FixedUpdate, collide.in_set(GameSet::Collision).run_if(in_state(AppState::InGame)));
```

- `Update` runs once per rendered frame: input sampling for UI, animation, camera, audio.
- `FixedUpdate` runs 0..n times per frame at the fixed rate: movement, physics, gameplay rules. Read
  `Res<Time<Fixed>>::overstep_fraction()` to interpolate visuals.
- Systems without an ordering constraint run in any order. If B must see A's result, use `.chain()`,
  `.before()`/`.after()` or sets; do not rely on registration order. In 0.20 several built-in schedules order their
  sets weakly, so add explicit `.after(...)` against engine sets you depend on.
- `just_pressed` inside `FixedUpdate` can miss or double-count presses (0 or 2 fixed steps in a frame). Read
  edge-triggered input in `Update` into a resource or component, consume it in `FixedUpdate`.

### 7. Messages vs observers

| Need | Use |
|---|---|
| Many producers, processed in batch by a system at a known point in the schedule (score, sounds, analytics) | Message: `#[derive(Message)]`, `MessageWriter<T>::write`, `MessageReader<T>::read` |
| React immediately to one thing, possibly targeted at an entity (damage, death, door opened) | Observer: `#[derive(Event)]` or `#[derive(EntityEvent)]`, `commands.trigger(...)`, `add_observer` / `.observe` |
| React to a component being added/removed | Lifecycle observer: `On<Add<T>>`, `On<Remove<T>>` (0.20 syntax) |

```rust
#[derive(Message)] struct Scored(u32);
#[derive(Event)] struct GameOver;
#[derive(EntityEvent)] struct Damage { entity: Entity, amount: u32 } // `entity` field = target

fn add_score(mut reader: MessageReader<Scored>, mut score: ResMut<Score>, mut commands: Commands) {
    for Scored(n) in reader.read() { score.0 += n; }
    if score.0 >= 1000 { commands.trigger(GameOver); } // threshold is a sample value
}

// global observers
app.add_observer(|_ev: On<GameOver>, mut next: ResMut<NextState<AppState>>| next.set(AppState::GameOver));
app.add_observer(|ev: On<Add<Enemy>>, mut commands: Commands| {
    commands.entity(ev.entity).insert(Name::new("Enemy"));
});

// entity-scoped observer: runs only for Damage targeted at this entity
commands.spawn((Player, /* ... */)).observe(|ev: On<Damage>, mut q: Query<&mut Health>| {
    if let Ok(mut h) = q.get_mut(ev.entity) { h.0 = h.0.saturating_sub(ev.amount); }
});
```

Messages must be registered with `add_message::<T>()`; otherwise the system using them fails parameter
validation. Messages are kept for two frames; a
system that does not run every frame (state-gated) can miss them.

### 8. Resources and timers

```rust
#[derive(Resource, Default)]
struct Score(u32);

#[derive(Resource)]
struct SpawnTimer(Timer);

fn spawn_enemies(mut commands: Commands, time: Res<Time>, mut timer: ResMut<SpawnTimer>) {
    if timer.0.tick(time.delta()).just_finished() {
        commands.spawn((Enemy, Transform::from_xyz(100.0, 0.0, 0.0), DespawnOnExit(AppState::InGame)));
    }
}
// on entering InGame: commands.insert_resource(SpawnTimer(Timer::from_seconds(1.5, TimerMode::Repeating)));
```

Reset per-run resources in an `OnEnter(AppState::InGame)` system; resources persist across state changes.

### 9. States

- `next.set(AppState::InGame)` applies at the next `StateTransition` (early in the frame): `OnExit(old)`, then
  `OnTransition`, then `OnEnter(new)`.
- Restarting a level by setting the same state works on 0.18+ (re-runs exit/enter). For "only if different", use
  `set_if_different` (0.20) / `set_if_neq` (0.18-0.19).
- Gate systems with `.run_if(in_state(...))`; spawn with `DespawnOnExit(state)` so leaving cleans up.
- Pause menus: `SubStates` or a separate `#[derive(States)] enum Paused`; gate gameplay systems on both.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `cannot find type EventWriter`/`EventReader` | Code from Bevy 0.16 or older on 0.17+ | `MessageWriter`/`MessageReader`, `#[derive(Message)]`, `add_message` |
| `Trigger` not found / `On<Add, T>` type errors | Observer syntax changed in 0.17 and 0.20 | `On<E>`; lifecycle `On<Add<T>>` on 0.20 |
| `SpriteBundle` / `Camera2dBundle` not found | Bundles removed in 0.15 | Spawn `Sprite`, `Camera2d` components directly |
| System silently never runs | Not added to the app, gated by wrong state, or a `Single` param did not match | Check `add_systems`, `run_if`; use `Query` + `single()` to see the error |
| Panic B0001 at startup | Two queries borrow the same component mutably | `Without<T>` filters or `ParamSet` |
| Spawned entity "missing" right after spawn | Commands are deferred | Act on it next frame, or chain systems so a sync point runs between |
| Movement faster on high-refresh monitors | Moving per frame without `delta_secs()` | Multiply by `time.delta_secs()`; put gameplay in `FixedUpdate` |
| Jump input sometimes ignored | `just_pressed` read in `FixedUpdate` | Buffer input in `Update` |
| Overlapping sprites flicker draw order after upgrading to 0.20 | Equal Z values, new sprite batching | Give overlapping sprites distinct Z |
| Incremental builds take 30+ s | Static linking, opt-level settings missing | `dynamic_linking` in dev, dev profile opt-levels, lld/mold |
| `alsa-sys` or `libudev-sys` build failure on Linux | Missing system headers | Install `libasound2-dev libudev-dev` (or disable audio/gilrs features) |
| Plugin crate fails to compile after Bevy upgrade | Crate targets another Bevy minor | Upgrade the crate to its matching release or wait for it |

## Done when

- [ ] `Cargo.toml` Bevy version noted, and every API used matches that version (no pre-0.17 events, no bundles).
- [ ] `cargo build` has no warnings from your crate; `cargo clippy` is clean or justified.
- [ ] Gameplay runs in `FixedUpdate` with explicit set ordering; edge input is buffered from `Update`.
- [ ] Entering and leaving every state twice leaves no stray entities (check with an inspector or by counting
      `Query<Entity>` in a debug system).
- [ ] All messages are registered; observers are attached where the reaction belongs (global vs entity-scoped).
- [ ] Dev builds use the fast-compile settings; the release build does not include `dynamic_linking`.
