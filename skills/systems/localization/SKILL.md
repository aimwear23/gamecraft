---
name: localization
description: Makes a game translatable and correct in other languages - string tables with keys, named placeholders, ICU plural and gender rules, font fallback for CJK and Arabic/Hebrew right-to-left text, layout that survives text expansion, pseudo-localization (script included), locale-aware dates and numbers, and the gettext/CSV tooling per engine. Use when the user says "localize my game", "add translations", "translate to Japanese/Arabic/German", "i18n", "string table", "plurals", "text doesn't fit in German", "Chinese characters show as boxes", "right-to-left", "pseudo-localization" or "Godot CSV translation".
---

# Localization

Localization is mostly done before any translator sees a file: every visible string comes from a table by key,
sentences are whole messages with named placeholders, layouts stretch, fonts cover the target scripts, and numbers
and dates are formatted per locale. Pseudo-localization proves all of that in English before money is spent on
translation.

## Check first

- **Engine localization system.** Godot: `TranslationServer`, `tr()`, CSV or gettext `.po` (Godot 4.x). Unity: the
  Localization package (`com.unity.localization`, String Table Collections, Smart Strings). Unreal: `FText` with
  `LOCTEXT`/`NSLOCTEXT` and the Localization Dashboard (5.x). Web: JSON tables with an ICU library (FormatJS
  `intl-messageformat`) or i18next, plus the `Intl` APIs. Use the engine's system; versions differ in plural and
  RTL support, so check the docs of the project's version.
- **Hard-coded strings.** Search for string literals in UI code, scene/prefab text fields, and text baked into
  textures. Each needs a key.
- **Target languages.** They decide fonts (CJK, Arabic, Thai, Cyrillic), layout (right-to-left) and plural rules.
  Ask the user; never assume.
- **Fonts in use and their licences.** Pixel and display fonts often lack accented Latin, Cyrillic or CJK glyphs
  (licensing: `asset-licensing`).

## Playbook

### 1. Keys and the string table

Use stable semantic keys, grouped by area, and give translators context:

```csv
keys,context,max_len,en,fr,de,ja
menu.main.play,Main menu button,12,Play,Jouer,Spielen,プレイ
menu.main.quit,Main menu button,12,Quit,Quitter,Beenden,終了
hud.coins,"HUD counter; {count} is a number",,"{count, plural, one {# coin} other {# coins}}",,,
dialog.npc_greet,"Shopkeeper greets player; {name} = player's chosen name",,"Welcome back, {name}!",,,
```

- Keys never change once shipped; English text can. Avoid English text as the key unless the workflow is
  gettext, where the source string is the id by design.
- Every row gets context: where it appears, what each placeholder is, character limit if the UI is fixed.
- One table per area (menus, items, dialogue) keeps merges small. Keep text in images out of the game, or keep the
  layered source files so the text layer can be translated.
- Missing translation falls back along a chain (for example `pt-BR` -> `pt` -> `en`), and in development builds
  shows the key wrapped in markers so gaps are visible.

### 2. Whole sentences with named placeholders

Never build sentences from pieces. Word order changes between languages:

```ts
// Wrong: "You found " + count + " " + itemName + "!"   (cannot be translated correctly)
// Right: one message with named placeholders; translators can move them.
t("loot.found", { count: 3, item: t("item.potion") });
// en: "You found {count} × {item}!"    de: "Du hast {count} × {item} gefunden!"
```

- Named placeholders (`{item}`), not positional `%s`, so translators know what each one is.
- Do not insert translated nouns into sentences where grammar depends on the noun (gender, case, articles). Either
  write a message per item, or use `select` on a gender attribute stored with the item.

### 3. Plurals and gender with ICU MessageFormat

Plural rules differ: English has one/other, French treats 0 and 1 alike, Russian and Polish use one/few/many,
Arabic uses six categories, Japanese and Chinese use only other. Let the table hold the forms and the locale's
rules choose:

```
{count, plural, =0 {No coins} one {# coin} other {# coins}}
{gender, select, female {She joined} male {He joined} other {They joined}}
{place, selectordinal, one {#st} two {#nd} few {#rd} other {#th}}
```

`#` is replaced by the number, formatted for the locale. In TypeScript the category comes from the platform:

```ts
const rules = new Intl.PluralRules("ru");              // "one" | "few" | "many" | "other" ...
rules.select(1);   // "one"    rules.select(3); // "few"    rules.select(5); // "many"
// In production use an ICU formatter (e.g. intl-messageformat) rather than a hand-written parser.
```

Per engine:

- **Godot:** gettext `.po` files support plural forms; use `tr_n("%d coin", "%d coins", n) % n`, which picks the
  form from the `.po` plural rule. CSV tables hold one string per key (check your version's docs for newer CSV
  features); for plurals prefer `.po`, or keep one key per form and choose the category yourself.
- **Unity:** Smart Strings in the Localization package have a plural formatter that follows each locale's rules,
  and a choose formatter for gender-like selection.
- **Unreal:** `FText::Format(LOCTEXT("Coins", "{Count} {Count}|plural(one=coin,other=coins)"), Args)`; gender with
  `|gender(...)`; ordinals with `|ordinal(...)`.
- **Web:** ICU messages with `intl-messageformat`, or i18next plural suffixes (`_one`, `_few`, `_other`).

### 4. Fonts and fallback

- Build a fallback chain per language: game font (Latin) -> a broad-coverage font for the script -> a last-resort
  font. Open-licence families with wide coverage (for example Noto, under the SIL Open Font License) are common
  choices; check every font's licence before shipping.
- Chinese (Simplified/Traditional), Japanese and Korean share many code points but draw some characters
  differently. Select the CJK font by **locale**, not by "has a CJK glyph", or Japanese players see Chinese forms.
- CJK fonts are large (often 10-20 MB per weight). Use dynamic/runtime glyph atlases, or subset to the characters
  that the translated text actually uses, re-run after every text change.
- Line height: CJK and Thai need more vertical room; Thai, Arabic and Devanagari need shaping (step 5).
- Pixel fonts: plan a matching pixel font per script early, or switch to a clean vector font for those locales.

Engine notes: Godot `Font` resources have `fallbacks` (and `SystemFont` can use OS fonts); Unity TextMeshPro font
assets have a Fallback Font Asset list and dynamic atlas mode, UI Toolkit uses font assets with fallbacks too;
Unreal composite fonts define sub-font families by character range and culture; web CSS `font-family` lists act as
fallbacks and `:lang(ja)` can pick per locale.

### 5. Right-to-left: Arabic and Hebrew

Two separate problems:

1. **Shaping:** Arabic letters change form by position and join; drawing code points one by one in reverse is
   wrong. The text renderer must shape (HarfBuzz-style) and apply the bidirectional algorithm.
2. **Layout mirroring:** right-aligned text, menus and progress bars flow right to left, back arrows flip, but
   numbers, clocks, media controls and Latin brand names stay left to right.

Engine support (check your version):

- **Godot 4:** the default advanced text server shapes text and supports bidi; set `layout_direction` on Controls
  (or let it follow the locale) to mirror containers.
- **Unity:** UI Toolkit's Advanced Text Generator (Unity 6, enabled in Project Settings > UI Toolkit) supports RTL
  scripts. TextMeshPro's RTL option alone does not shape Arabic; it needs a shaping step or a plugin.
- **Unreal:** Slate text uses ICU and HarfBuzz for shaping and bidi; set flow direction on widgets for mirroring.
- **Web:** the browser shapes; use `dir="rtl"` on the DOM UI, `ctx.direction = "rtl"` for canvas text.

### 6. Text expansion and layout

- Typical growth from English: German, French and Spanish about 20-35% longer; very short strings (labels,
  buttons) can double. CJK is usually shorter but needs a bigger font size to stay legible.
- Buttons and labels grow with their text or wrap; avoid fixed-width boxes. Where space is truly fixed, set
  `max_len` in the table and enable shrink-to-fit with a minimum size.
- Keep text out of sprites. Keep UI icons separate from words.
- Test with pseudo-localization (step 7) and the longest real language.

### 7. Pseudo-localization (script)

`scripts/pseudo_loc.py` turns a CSV or JSON string table into accented, padded, bracketed text and keeps
placeholders, ICU plural/select keywords, printf tokens and tags intact:

```
python3 scripts/pseudo_loc.py strings.csv -o strings_pseudo.csv          # adds a "pseudo" column
python3 scripts/pseudo_loc.py strings.csv --source-col en --out-col qps -o out.csv
python3 scripts/pseudo_loc.py locale/en.json -o locale/qps.json --skip-key '^id$'
python3 scripts/pseudo_loc.py --text 'You have {count, plural, one {# life} other {# lives}}'
# -> [Ýöû ĥáṽé {count, plural, one {# ļîƒé} other {# ļîṽéš}} ~~~~~~]
```

Options: `--expand 0.35` (padding fraction), `--pad-char`, `--open/--close` markers, `--keep REGEX` for extra
tokens. It exits non-zero on unbalanced braces or if a placeholder would change. Run `--help` for everything.

Load the pseudo table as its own locale and play the game. Look for:

- English text without accents: hard-coded or missed string.
- Missing brackets at either end: truncated text or a string split into pieces.
- Overlapping or clipped text: layout that cannot expand.
- Boxes instead of letters: font without the needed glyphs.

### 8. Numbers, dates and units

- Format for display with the locale: `1,234.5` (en) is `1.234,5` (de) and `1 234,5` (fr, with a narrow no-break
  space). Never parse or save locale-formatted numbers; save files use invariant formats (see `save-systems`).
- TypeScript: `new Intl.NumberFormat(locale).format(n)`, `new Intl.DateTimeFormat(locale, { dateStyle: "medium"
  }).format(d)`, `Intl.RelativeTimeFormat` for "3 days ago".
- Unity/C#: `value.ToString("N0", CultureInfo.GetCultureInfo("de-DE"))`; use `CultureInfo.InvariantCulture` for
  saves. Unreal: `FText::AsNumber`, `FText::AsDate`, `FText::AsCurrencyBase` follow the current culture. Godot has
  no locale-aware number formatter built in; format with a small helper per locale (thousands and decimal
  separators in the string table).
- Time: 24-hour vs 12-hour depends on locale; durations ("2:05") are usually safe.

### 9. Workflow with translators

- Export one file per language (CSV, `.po` or XLIFF, whatever the vendor or community tool takes), with keys,
  context, character limits and screenshots for UI strings.
- Keep a glossary (game terms, character names, what not to translate) and lock keys that are code identifiers.
- Freeze strings before translation starts; new strings after freeze get flagged.
- Import automatically and run a check: every key exists in every language, placeholders match the source, no
  string over its `max_len`.

Engine tooling:

- **Godot 4:** import a CSV (first column keys, one column per locale code; the importer writes `.translation`
  files) or `.po` files; add them under Project Settings > Localization > Translations; generate a `.pot` template
  from scenes and scripts in Localization > POT Generation; switch with `TranslationServer.set_locale("fr")`.
  Control nodes translate their text automatically (`auto_translate_mode`, 4.3+). Load `godot-ui`.
- **Unity:** Localization package: Locales, String Table Collections, `LocalizedString` / Localize String Event on UI;
  CSV, Google Sheets and XLIFF import/export extensions; Smart Strings for placeholders and plurals. Load
  `unity-ui-toolkit`.
- **Unreal:** wrap text in `LOCTEXT`/`NSLOCTEXT` (C++) or mark Text properties localizable (Blueprint/UMG); Localization
  Dashboard: Gather Text -> Export (`.po`) -> translate -> Import -> Compile; test with the `-culture=fr` command-line
  argument. Load `unreal-ui-umg`.
- **Web:** one JSON per locale, loaded on demand; ICU messages via a library; `<html lang>` and `dir` set from the
  locale.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Untranslated English in a pseudo build | Hard-coded string or text in a texture | Move to a key; check scene/prefab text fields |
| Translator returns grammatically broken sentences | Concatenated fragments | One message per sentence, named placeholders |
| "1 coins" or wrong Russian/Arabic forms | `n == 1 ? a : b` logic | ICU plural / engine plural support |
| Boxes or blank squares for CJK | Font lacks glyphs, no fallback | Fallback chain per script, dynamic atlas or subset |
| Japanese shows Chinese glyph shapes | CJK font chosen by glyph coverage | Choose CJK font by locale |
| Arabic letters disconnected and reversed | Renderer without shaping | Use a shaping text system (Godot TextServer, Unity ATG, Slate, browser) |
| German text overflows buttons | Fixed widths | Auto-size/wrap, `max_len`, test with pseudo-loc |
| Save file breaks after changing language | Locale-formatted numbers saved | Invariant culture for saves |
| Placeholder `{name}` translated to `{nom}` | Translators had no context or protection | Context column, placeholder check on import |

## Done when

- [ ] No visible string is hard-coded; a pseudo-localized build shows accents and brackets on every string.
- [ ] Every sentence is a single message with named placeholders; plurals use the locale's rules.
- [ ] Each target language renders with correct glyphs (CJK by locale), and RTL languages shape and mirror
      correctly if targeted.
- [ ] UI survives +35% text and the longest real language without clipping.
- [ ] Numbers and dates on screen follow the locale; save files use invariant formats.
- [ ] An import check verifies keys, placeholders and length limits for every language.
- [ ] Language can be changed at runtime from the settings menu (or on restart, if that is the chosen design).
