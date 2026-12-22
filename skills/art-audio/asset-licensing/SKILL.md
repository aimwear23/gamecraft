---
name: asset-licensing
description: Checks the licences of third-party and free game assets (CC0, CC BY, CC BY-SA, NC and ND variants, SIL OFL fonts, GPL/MIT code, store EULAs), keeps an ASSETS.md inventory and an in-game credits list, and flags font, music and AI-generated-asset traps including Steam and itch.io disclosure rules. Use when the user says "can I use this asset", "is this free for commercial use", "CC BY attribution", "credits file", "what licence is this font", "can I use this music in my game", "Content ID claim", "AI art on Steam", "AI disclosure itch.io" or "audit my game's assets".
---

# Asset licensing

Every file in a shipped game that someone else made needs a known licence that allows the use, and a record of
where it came from. The work is mostly bookkeeping: one inventory file kept up to date as assets arrive, a short
check of each licence's conditions against how the game is sold and distributed, and the attributions those
licences require. This skill explains common licence terms; it is not legal advice, and for contracts, disputes or
large commercial releases the user should ask a lawyer.

## Check first

- **Which assets are third-party.** Art, audio, music, fonts, shaders, code libraries, plugins, engine marketplace
  packs, AI-generated material. Search the asset folders and ask the user where each pack came from.
- **How the game is distributed.** Free or paid, ads or in-app purchases, Steam, itch.io, consoles, mobile
  stores, open-source repository. NC licences, GPL and store EULAs hinge on these.
- **Existing records.** Look for `ASSETS.md`, `CREDITS`, `LICENSES/`, a credits scene, licence text files inside
  downloaded packs. Keep using whatever exists.
- **The real licence text.** Read the licence file shipped with the asset and the source page, not a forum
  summary. Save a copy (licences on web pages change).

## Playbook

### 1. Keep an inventory: ASSETS.md

One row per asset or pack, added the day it enters the project:

```markdown
# Third-party assets

| Path in project | Asset | Author | Source | Licence | Changes | Obtained | Proof |
|---|---|---|---|---|---|---|---|
| art/tiles/forest/ | <pack title> | <author name as they want credit> | <URL of the page> | CC-BY-4.0 | recoloured, cropped | 2026-03-01 | licenses/forest-tiles.txt |
| audio/sfx/ui_click.wav | <title> | <author> | <URL> | CC0-1.0 | none | 2026-03-04 | licenses/ui-click.txt |
| fonts/<font>.ttf | <font family> | <foundry/designer> | <URL> | OFL-1.1 | none | 2026-03-05 | fonts/OFL.txt |
| music/theme.ogg | <track> | <composer> | contract / invoice | custom licence | none | 2026-04-10 | licenses/theme-contract.pdf |
| art/portraits/ | <description> | AI-generated with <tool>, edited by <who> | prompts in licenses/ai-log.md | tool terms | overpainted | 2026-05-02 | licenses/ai-log.md |
```

- Use SPDX identifiers for the licence column (`CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `OFL-1.1`, `MIT`,
  `GPL-3.0-only`) so it can be searched and checked.
- Store each licence text or receipt under `licenses/` and keep it in version control.
- Placeholder rows above are a template; fill every field from the actual source, never from memory.

### 2. What the common licences allow

| Licence | Commercial game | Modify | Must do | Watch out |
|---|---|---|---|---|
| CC0 / public domain dedication | Yes | Yes | Nothing required | Crediting anyway is polite; confirm the uploader actually owned it |
| CC BY (4.0, 3.0) | Yes | Yes | Credit: title, author, source, licence, and say if you changed it | Credit must be reasonable to find (credits screen + ASSETS.md) |
| CC BY-SA | Yes | Yes | Credit, and adaptations of the asset must be shared under the same licence | Keep SA assets as separate files; your modified versions become BY-SA; avoid for assets you merge into your own art |
| CC BY-NC (any -NC) | **No**, if the game earns money in any way (sales, ads, donations tied to access, paid DLC) | Yes | Credit, non-commercial only | Treat NC as unusable unless the game is truly free and stays free; ask the author for a commercial licence |
| CC BY-ND (any -ND) | Yes (if not NC) | **No** | Credit; use unchanged | Recolouring, cropping, cutting audio count as changes |
| SIL OFL 1.1 (fonts) | Yes, embed and bundle freely | Yes | Ship the licence text with the font; do not sell the font by itself | A modified font may not use the Reserved Font Name; rename it |
| MIT / BSD / zlib (code) | Yes | Yes | Keep the copyright and licence notice (in docs or an about/licences screen) | zlib/BSD variants differ slightly; copy each notice exactly |
| Apache 2.0 (code) | Yes | Yes | Keep notices and the NOTICE file; state changes | Includes a patent clause |
| GPL (v2/v3) | Only if the whole game is released under the GPL with source | Yes | Distribute the combined work's source under the GPL | Incompatible with closed-source releases and console SDK terms; LGPL allows dynamic linking with conditions |
| "Free for personal use" | **No** | Varies | - | Means a commercial licence must be bought |
| Store EULAs (engine asset stores, marketplaces) | Yes, inside your game | Yes | Follow seat/project terms | Raw source assets may not be redistributed, so do not commit them to a public repository |

Rules of thumb:

- When a pack page and the licence file disagree, or no licence is stated at all, treat the asset as **not
  licensed** and ask the author in writing.
- Packs can mix licences per file; check the readme for exceptions.
- Licence versions matter only in details (CC 4.0 is clearer about attribution form); record the exact version.

### 3. Attribution that satisfies CC BY

Use title, author, source, licence and changes:

```
"<Title>" by <Author> (<source URL>), licensed under CC BY 4.0 (<licence URL>). Recoloured and resized.
```

- Put attributions in the in-game credits screen and in ASSETS.md; add them to the store page if the licence or the
  author asks.
- Credit authors exactly as they ask to be credited (handle, studio name).
- Credits come from the inventory, never from memory: generate the credits text from ASSETS.md so they cannot drift.

### 4. Fonts: the embedding trap

- A desktop font licence (installing on your computer for documents) usually does **not** cover embedding the font
  file in an app or game, or baking it into bitmap fonts. Commercial foundries sell separate app/game or embedding
  licences, often priced by title or install count.
- Web font licences are another separate licence (web games may need it).
- Open fonts (many families on large free font sites use OFL 1.1 or Apache 2.0) can be embedded; ship the licence
  text and check each family's licence individually.
- Fonts that come with the operating system are licensed for the OS, not for redistribution in your build.
- Check glyph coverage before committing: a font without the target languages' characters forces a second font
  later (see `localization`).

### 5. Music: the expensive traps

- **"Royalty-free" is not "free".** It usually means one payment with no per-sale royalties, with conditions (number
  of projects, trailers included or not, streaming rights).
- **Content ID.** If a track is registered with a video platform's content identification system, players' and
  streamers' videos of the game get claimed. Ask the composer or library whether tracks are registered and get a
  whitelist process or a written promise in the licence; consider a "streamer mode" that swaps licensed tracks.
- **Trailers** may need their own licence, separate from in-game use.
- **Commissioned music:** the contract states who owns the copyright, whether the composer may reuse or sell the
  track, and whether a soundtrack album can be sold. Without a contract, the composer usually keeps the rights.
- **Covers, samples and remixes** need permission for the underlying composition and recordings; a "free" remix
  of a famous song is almost never cleared.
- Performance rights organisations: composers who are members may expect cue sheets or fees for some uses; ask up
  front.

### 6. AI-generated assets

- **Steam:** the Steamworks content survey asks developers to disclose AI use: *pre-generated* content made with AI
  during development and *live-generated* content made while the game runs (which also requires describing
  guardrails against illegal content). In January 2026 Valve clarified that the disclosure is about AI-generated
  content players experience (in the game, on the store page, in marketing), not tools used only behind the scenes.
  Read the current wording in Steamworks before submitting.
- **itch.io:** since late 2024 asset pages must declare whether generative AI was used, and there are tags for
  disclosing AI use in games. Check the current form fields when publishing.
- **Other stores and publishers** have their own rules; check each.
- **Ownership:** in the United States, material generated by AI without human authorship is not protected by
  copyright (US Copyright Office guidance and its 2025 report); human selection, arrangement and editing can be.
  So purely generated assets may be copyable by others. Other countries differ.
- **Tool terms:** read the generator's terms of service for commercial use, ownership of outputs and any
  restrictions.
- **Record it:** for each AI-assisted asset, log the tool and version, date, prompt or input, and what a human
  changed (`licenses/ai-log.md`). This is what disclosure forms ask for.
- Never prompt with another artist's name or copyrighted characters to imitate them, and never ship generated
  assets that reproduce recognisable copyrighted or trademarked material.

### 7. Engine, library and platform notices

- Open-source engines and libraries require their licence notices in the shipped game (for example Godot is MIT
  licensed and its third-party components have their own notices; it exposes them through
  `Engine.get_license_text()`, `Engine.get_copyright_info()` and `Engine.get_license_info()` for a licences
  screen).
- Commercial engines have their own EULAs (revenue share, splash screen or logo rules); check the version the
  project uses.
- Add a "Licences" screen or a `THIRD_PARTY_NOTICES.txt` in the build folder generated from ASSETS.md and library
  notices.

### 8. Audit an existing project

1. List every asset folder and every plugin/library.
2. For each item, find its row in ASSETS.md; for items with no row, find the source (file metadata, pack readme,
   download history, the user's memory) and fill the row.
3. Flag: no known source, NC licence in a commercial game, ND asset that was modified, GPL code in a closed game,
   desktop-only font licence, unregistered music rights, undisclosed AI assets.
4. For each flag: replace the asset, buy a licence, get written permission, or remove it. Record the outcome.
5. Regenerate the credits screen and notices file from the updated inventory.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Takedown or claim after release | Asset with unknown or NC licence | Inventory before shipping; replace or license unknowns |
| Streamers' videos claimed | Music registered with content ID | Written whitelist terms or unregistered tracks; streamer mode |
| Font licence invoice after launch | Desktop licence used for embedding | Buy app/game embedding licence or switch to OFL font |
| Modified CC BY-ND sprite in the game | ND forbids changes | Use unchanged, ask for permission, or replace |
| Open-source repo contains paid asset-store packs | Store EULA forbids redistribution | Keep paid assets out of public repos (separate private storage) |
| Credits list missing names | Credits typed from memory | Generate credits from ASSETS.md |
| Steam review asks about AI content | Disclosure skipped | Keep an AI log; answer the content survey accurately |
| Unsure whether a CC BY-SA edit infects the whole game | SA applies to adaptations of the asset | Keep SA assets separate and unmerged; ask a lawyer for edge cases |

## Done when

- [ ] Every third-party file in the build has a row in ASSETS.md with source, licence (SPDX id) and saved proof.
- [ ] No NC, ND-modified, personal-use-only, unlicensed or GPL-in-closed-game items remain (or each has written
      permission on file).
- [ ] Fonts have licences that cover embedding, and their licence texts ship with the game.
- [ ] Music rights cover in-game use, trailers and streaming, in writing.
- [ ] AI-assisted assets are logged and the store disclosures (Steam, itch.io or others) are filled in accordingly.
- [ ] In-game credits and a licence notices file are generated from the inventory and include every required
      attribution and notice.
