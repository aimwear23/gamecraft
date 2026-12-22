# Ink and Yarn Spinner: overview and integration

Both tools let writers script branching dialogue in plain text files with variables and conditions, then a
runtime library plays the compiled script in the game. Check the version of the plugin in the project before
copying syntax; the samples below are standard Ink 1.x and Yarn Spinner 2.x/3.x syntax.

## The same scene in both

Ink (`.ink`, compiled to JSON by inklecate or the editor plugin):

```ink
VAR gold = 60
VAR wolves_state = "not_started"

=== blacksmith ===
Blacksmith: Need something forged?
* {gold >= 50} [Buy a sword]
    ~ gold -= 50
    Blacksmith: Fine steel. Don't lose it.
* {wolves_state == "not_started"} [Ask about the wolves]
    Blacksmith: They've been taking sheep. Thin them out for me?
    ~ wolves_state = "active"
+ [Leave]
- -> END
```

Yarn Spinner (`.yarn`):

```yarn
title: Blacksmith
---
Blacksmith: Need something forged?
-> Buy a sword <<if $gold >= 50>>
    <<set $gold to $gold - 50>>
    Blacksmith: Fine steel. Don't lose it.
-> Ask about the wolves <<if $wolves_state == "not_started">>
    Blacksmith: They've been taking sheep. Thin them out for me?
    <<set $wolves_state to "active">>
-> Leave
===
```

(Sample content for illustration.)

Things that differ:
- Ink `*` choices disappear once chosen; `+` choices are sticky. Yarn options are always offered unless their
  condition fails (Yarn Spinner 3 adds `<<once>>` for one-time content).
- Ink structures stories as knots and stitches with diverts (`-> knot`); Yarn as nodes with `<<jump Node>>`.
- Ink has no speaker concept: the `Name:` prefix is plain text you parse, or you use tags (`# speaker:blacksmith`).
  Yarn treats `Name:` at line start as the character name.
- Engine actions: Ink uses tags (`# camera:closeup`) or external functions; Yarn uses commands
  (`<<camera closeup>>`) that you register in the engine.

## Runtimes and engine plugins

| Engine | Ink | Yarn Spinner |
|---|---|---|
| Unity | Official ink-unity-integration (C# runtime) | Official Yarn Spinner for Unity |
| Godot 4 | Community plugins (C# runtime required; check the plugin supports your Godot version) | Yarn Spinner for Godot (C#/.NET build of Godot) |
| Unreal | Community plugins; check maintenance status for your engine version | Check the Yarn Spinner site for current Unreal support |
| Web (Phaser, canvas) | inkjs (official JavaScript port) | Community JavaScript runtimes; check maintenance |

GDScript-only Godot projects often use a GDScript-native dialogue addon instead; both Ink and Yarn plugins for
Godot generally need the .NET build.

## Driving the runtime

Every runtime has the same loop, so wrap it behind the same interface as the JSON runner in the main skill
(`onLine`, `choose`). Ink with inkjs as an example:

```ts
import { Story } from "inkjs";

const story = new Story(compiledJson);            // compiled JSON from inklecate
story.ChoosePathString("blacksmith");

function advance(ui: DialogueUI) {
  while (story.canContinue) {
    const line = story.Continue()!.trim();        // one line of text
    const tags = story.currentTags ?? [];         // ["speaker:blacksmith", "camera:closeup"]
    ui.showLine(line, tags);                      // in a real UI, wait for the player before continuing
  }
  if (story.currentChoices.length > 0) {
    ui.showChoices(story.currentChoices.map(c => c.text), (i: number) => {
      story.ChooseChoiceIndex(i);
      advance(ui);
    });
  } else {
    ui.end();
  }
}
```

## Connecting to the rest of the game

- **Variables:** keep one source of truth. Either the script owns story variables and the game reads them
  (Ink: `story.variablesState["gold"]`; Yarn: the variable storage component), or the game owns them and the
  script reads through functions. Sync both ways only with an observer (Ink `ObserveVariable`) and test it.
- **Quests:** have the script emit events (`# event:quest_start:wolves` tag or `<<start_quest wolves>>`
  command) and let the quest system handle them, rather than writing quest state from inside dialogue.
- **Saving:** Ink saves the whole story state with `story.state.ToJson()` / `LoadJson()`; Yarn exposes its
  variable storage for you to serialize. Put that blob inside your versioned save. Recompiling a script can
  invalidate saved Ink state for stories that changed structurally, so save at conversation boundaries.
- **Localization:** Yarn Spinner generates line ids (`#line:abc123`) and string tables for translation. Ink has
  no built-in line ids; common practice is tagging lines with ids (`# id:blacksmith_greet`) and looking up the
  translated text in your string table by that tag.
- **Voice-over:** use the same line id as the audio file name.
