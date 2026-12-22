---
name: audio-mixing
description: Sets up a game audio mix - bus layout (master, music, sfx, voice, ui), volume sliders that map to decibels properly, ducking under dialogue, adaptive music with layers, stingers and beat-synced transitions, sound variation with pitch/volume randomisation and round robin, voice limits, and loudness targets. Use when the user says "volume slider doesn't feel right", "set up audio buses", "audio mixer", "music too loud over dialogue", "ducking", "adaptive music", "dynamic music", "switch music on the beat", "same sound gets annoying", "too many sounds at once", "audio clipping" or "how loud should my game be".
---

# Audio mixing

A game mix is a small tree of buses with one rule per bus: every sound plays through exactly one bus, players
control buses not sounds, and the master never clips. Add perceptual volume sliders, ducking for dialogue, a
voice limit per sound and a loudness check on recorded gameplay, and the mix stays clear as content grows.

## Check first

- **Engine audio system or middleware.** Godot `AudioServer` buses (`default_bus_layout.tres`); Unity `AudioMixer`;
  Unreal Sound Classes, Sound Mixes and Submixes (MetaSounds, Quartz); Web Audio API; or FMOD/Wwise. With
  middleware, build buses and ducking there and keep engine code thin.
- **Existing buses and how sounds are played.** Search for direct `play()` calls with hard-coded volumes. Each will
  need a bus and should go through one `playSfx()` helper.
- **Settings file.** Volume settings are stored as slider positions (0-1), not decibels.
- **Target platforms.** They decide the loudness target (step 8).

Written against Godot 4.3+, Unity 2022.3+/6, Unreal 5.3+, current browsers. On older versions check that the named
classes exist (Godot's interactive/synchronized music streams arrived in 4.3).

## Playbook

### 1. Bus layout

```
Master  (limiter at the end, ceiling -1 dBTP)
├── Music
├── SFX
│   ├── Gameplay     (weapons, impacts, footsteps)
│   └── Ambience     (wind, room tone, loops)
├── Voice            (dialogue, barks)
└── UI               (menus, notifications; never paused, never ducked by gameplay)
```

- Sliders for Master, Music, SFX, Voice, UI (see `hud-and-menus` for the settings screen).
- Paused game: pause or heavily low-pass Gameplay and Ambience, keep Music lower, keep UI unchanged. Use a bus
  snapshot/state, not per-sound code.
- Mix with sub-buses well below 0 dB (start with faders around -6 dB) so the sum has headroom before the limiter.

### 2. Decibels and slider mapping

Gain is multiplicative; people hear roughly in decibels. Never drive a bus with a raw linear slider value.

```ts
const dbToGain = (db: number) => Math.pow(10, db / 20);
const gainToDb = (g: number) => (g <= 0 ? -Infinity : 20 * Math.log10(g));

// Slider 0..1 -> decibels. 60*log10(s) is the same as gain = s^3: a common perceptual taper.
// 100% = 0 dB, 50% = -18 dB, 25% = -36 dB, 10% = -60 dB, 0% = silent.
function sliderToDb(s: number): number {
  if (s <= 0.001) return -80;            // engines treat -80 dB as silence; Infinity breaks some APIs
  return Math.max(-80, 60 * Math.log10(s));
}
```

- Store the slider value, convert when applying. Show 0-100 in the UI.
- The plain `20*log10(s)` mapping gives -6 dB at half, so the bottom half of the slider barely changes anything.
- Fades: fade in decibels (or with gain on an exponential curve), not linear gain, or fades sound abrupt at the end.

### 3. Ducking under dialogue

When voice plays, pull Music down 6-10 dB and SFX down 3-6 dB, with a quick attack and slow release:

```ts
// Starting values: duck depth -8 dB music / -4 dB sfx, attack 0.08 s, release 0.6 s.
let duckDb = 0;
function updateDuck(voiceActive: boolean, dt: number) {
  const target = voiceActive ? -8 : 0;
  const time = target < duckDb ? 0.08 : 0.6;      // fast down, slow up
  duckDb = target + (duckDb - target) * Math.exp(-dt / time);
  setBusDb("Music", sliderToDb(settings.music) + duckDb);
  setBusDb("SFX", sliderToDb(settings.sfx) + duckDb * 0.5);
}
```

- Engine side-chain compressors do this from the actual voice signal; the code above is the simple, predictable
  version driven by "is a line playing".
- Ducking should be subtle; if music disappears during dialogue the duck is too deep.

### 4. Sound variation

Repeated identical samples are the fastest way to make a game sound cheap.

```ts
class SoundBank {
  private last = -1;
  constructor(private clips: Clip[], private pitchSemis = 1.0, private volDb = 1.5) {}
  next(): { clip: Clip; pitch: number; gain: number } {
    let i = Math.floor(Math.random() * this.clips.length);
    if (this.clips.length > 1 && i === this.last) i = (i + 1) % this.clips.length; // never repeat
    this.last = i;
    const semis = (Math.random() * 2 - 1) * this.pitchSemis;       // +/- 1 semitone (starting value)
    const db = -Math.random() * this.volDb;                        // 0 to -1.5 dB
    return { clip: this.clips[i], pitch: Math.pow(2, semis / 12), gain: dbToGain(db) };
  }
}
```

- 3-5 recorded or generated variations for frequent sounds (footsteps, hits, shots); 1-2 for rare ones.
- Pitch range: small for voices and musical sounds (+/- 0.5 semitone), wider for impacts (+/- 2).
- Layer sounds for impact (transient + body + tail; see `game-juice`), randomise each layer independently.
- Placeholder variations can be generated with `sfx-synthesis`.

### 5. Voice limits and priorities

```ts
const MAX_PER_SOUND = 4;       // starting value; footsteps 2-3, gunshots 4-6, UI 1-2
const MIN_INTERVAL = 0.04;     // seconds; same sound inside this window is merged
const playing = new Map<string, { voice: Voice; started: number }[]>();

function playLimited(id: string, now: number, start: () => Voice) {
  const list = (playing.get(id) ?? []).filter(v => v.voice.isPlaying());
  if (list.length && now - list[list.length - 1].started < MIN_INTERVAL) return; // avoid phasing stacks
  if (list.length >= MAX_PER_SOUND) list.shift()!.voice.stop(0.03);              // steal oldest, short fade
  list.push({ voice: start(), started: now });
  playing.set(id, list);
}
```

- Give each sound a priority (dialogue and player feedback high, ambience low) for the engine's global voice limit.
- Distant or off-screen sounds stop first; cull sounds below audibility instead of playing them silently.
- Stop with a 20-50 ms fade, never a hard cut (clicks).

### 6. Adaptive music

Three tools, usually combined:

- **Vertical layers:** stems of one piece (drums, bass, pads, lead) start together and stay in sync; raise or lower
  layers with game intensity (exploration: pads; combat: all). Fade layers over 1-2 s.
- **Horizontal sections:** separate segments (calm loop, combat loop, victory ending); switch only on a bar or beat
  boundary, optionally through a transition segment.
- **Stingers:** short one-shots (item found, enemy spotted) placed on the next beat, over the music.

Schedule on the audio clock, never on frame time:

```ts
// bpm and beatsPerBar come from the music track's metadata (the composer or the user supplies them).
function nextBoundary(now: number, songStart: number, bpm: number, beats = 1): number {
  const step = (60 / bpm) * beats;                 // beats=1: next beat; beats=beatsPerBar: next bar
  const elapsed = now - songStart;
  return songStart + Math.ceil((elapsed + 0.005) / step) * step;   // small margin so we never schedule in the past
}
// Web Audio: source.start(nextBoundary(ctx.currentTime, songStart, 120, 4));
```

- Loops need exact sample-length loop points; export music with the loop region baked, and keep tails separate.
- Keep all layers the same length and tempo so they cannot drift.

### 7. Engine mapping

- **Godot 4:** buses in the Audio panel; set volume with
  `AudioServer.set_bus_volume_db(AudioServer.get_bus_index("Music"), db)`; `linear_to_db()`/`db_to_linear()`
  helpers; ducking with a Compressor effect on Music whose `sidechain` is the Voice bus; `AudioStreamRandomizer`
  for random clip, pitch and volume (playback mode "Random (Avoid Repetitions)"); `max_polyphony` on players for
  per-sound limits; `AudioStreamSynchronized` (layers), `AudioStreamInteractive` (clip transitions on beat or bar)
  and `AudioStreamPlaylist` (4.3+) for adaptive music.
- **Unity:** `AudioMixer` groups; expose a volume parameter and set it with `mixer.SetFloat("MusicVolume", db)`;
  Duck Volume effect on Music fed by a Send from the Voice group; snapshots for pause; `AudioSource.priority`;
  Project Settings > Audio > Max Real Voices; schedule music with `AudioSource.PlayScheduled(AudioSettings.dspTime
  + delay)`.
- **Unreal:** Sound Classes (volume per category) with Sound Class Mixes for sliders and passive Sound Mix modifiers
  for ducking; Submixes for effects and the master limiter; Sound Concurrency assets for voice limits (max count,
  resolution rule "stop oldest"); MetaSounds for randomisation; Quartz for beat-quantised playback.
- **Web Audio:** one `GainNode` per bus into a master `GainNode` into a `DynamicsCompressorNode` (high ratio, fast
  attack) as a limiter, then `ctx.destination`. Create or `resume()` the `AudioContext` after a user gesture.
  Schedule with `ctx.currentTime`. Ramp gains with `gain.setTargetAtTime(dbToGain(db), ctx.currentTime, 0.05)` to
  avoid zipper noise.

### 8. Loudness targets and checks

Measure **integrated loudness** of recorded gameplay (30 minutes or more, a typical mix of play), not of single
files. Commonly used targets:

| Platform | Integrated loudness | True peak |
|---|---|---|
| Console / PC played on TV or speakers | about -24 LUFS (+/- 2) | at most -1 dBTP |
| Mobile / handheld / headphones | about -18 LUFS (+/- 2) | at most -1 dBTP |

Check with ffmpeg on a gameplay recording:

```
ffmpeg -i gameplay.wav -af ebur128=peak=true -f null -
```

Read the "I:" (integrated, LUFS) and "Peak:" lines of the summary. If the platform holder or publisher gives its
own target, use theirs.

- Use dialogue as the anchor: set voice level first, then music and effects around it.
- Normalise asset files consistently (dialogue lines to the same loudness, effects by peak) so in-game faders mean
  something.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Slider does nothing until the last quarter | Linear slider into gain or `20*log10` | `60*log10(s)` (gain = s^3) taper; -80 dB at 0 |
| Volume setting resets after restart | Saved decibels or never saved | Save the 0-1 slider value, apply on boot |
| Distortion in big fights | Too many voices summing into a master with no headroom | Voice limits, sub-buses below 0 dB, limiter on master |
| Machine-gun effect on footsteps | Same clip, same pitch | Round robin + pitch/volume randomisation |
| Dialogue lost under music | No ducking | Duck Music 6-10 dB while voice plays |
| UI clicks muffled in pause | UI on the SFX bus | Separate UI bus that pause does not touch |
| Music transition lands off-beat | Scheduled with frame time | Schedule on the audio clock at the next beat/bar |
| Click at end of sounds or loops | Hard stop, bad loop points | 20-50 ms fades; sample-exact loops |
| Web build silent | AudioContext created before a user gesture | Create/resume on first click or key press |
| Game much louder than others on the platform | No loudness measurement | Measure integrated LUFS on gameplay; hit target |

## Done when

- [ ] Every sound plays through exactly one named bus, and Master, Music, SFX, Voice and UI sliders exist.
- [ ] Sliders use a decibel taper, reach true silence at 0, and persist as 0-1 values.
- [ ] Dialogue ducks music audibly but not completely.
- [ ] Frequent sounds have variations, randomised pitch/volume and per-sound voice limits.
- [ ] Music transitions and stingers land on the beat or bar.
- [ ] A recording of busy gameplay never exceeds -1 dBTP and its integrated loudness is near the platform target.
- [ ] Pause behaves as designed (gameplay paused, UI audible) and nothing clicks on stop.
