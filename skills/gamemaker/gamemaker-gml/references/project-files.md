# GameMaker project files (2.3 and later, incl. 2024+)

GameMaker stores a project as one `<Name>.yyp` plus one folder per resource. All metadata files are JSON-like text
written by the IDE: keys in a fixed order, **trailing commas** after the last item of objects and arrays, and in the
2023.8+ format extra keys such as `"$GMObject":""`, `"%Name":"obj_player"`, `"resourceType"`, `"resourceVersion"`.
Never reformat these files with a generic JSON tool; edit them as text and keep the existing style.

## Layout

```
MyGame.yyp
objects/obj_player/obj_player.yy        object metadata (sprite, parent, events list, properties)
objects/obj_player/Create_0.gml         one .gml per event
objects/obj_player/Step_0.gml
scripts/scr_stats/scr_stats.yy
scripts/scr_stats/scr_stats.gml
rooms/rm_start/rm_start.yy              layers and placed instances
sprites/spr_player/spr_player.yy        plus image files and layer folders
sequences/seq_explosion/seq_explosion.yy
```

The `.yyp` has a `resources` array: one entry per resource with `{"id":{"name":"obj_player","path":"objects/obj_player/obj_player.yy"}}`.
`Folders` lists the virtual folders shown in the Asset Browser (paths like `folders/Objects.yy`, which are not
real files). `RoomOrderNodes` sets room order (the first one is the start room). Each resource `.yy` has a `parent`
naming its virtual folder.

## Event files

An object event exists only if its `.yy` has an entry in `eventList` (with `eventType`, `eventNum` and, for
collisions, `collisionObjectId`). The code goes in a file named from those numbers:

| Event | eventType | eventNum | File |
|---|---|---|---|
| Create | 0 | 0 | `Create_0.gml` |
| Destroy | 1 | 0 | `Destroy_0.gml` |
| Alarm N | 2 | N (0-11) | `Alarm_N.gml` |
| Step / Begin Step / End Step | 3 | 0 / 1 / 2 | `Step_0.gml` / `Step_1.gml` / `Step_2.gml` |
| Collision with obj_wall | 4 | 0 | `Collision_obj_wall.gml` (named after the other object) |
| Keyboard (held) key K | 5 | key code | `Keyboard_K.gml` |
| Mouse | 6 | mouse event number | `Mouse_N.gml` |
| Other: Game Start / Room Start / Room End | 7 | 2 / 4 / 5 | `Other_2.gml` / `Other_4.gml` / `Other_5.gml` |
| Other: Animation End | 7 | 7 | `Other_7.gml` |
| Other: User Event N | 7 | 10 + N | `Other_10.gml` ... `Other_25.gml` |
| Draw / Draw GUI | 8 | 0 / 64 | `Draw_0.gml` / `Draw_64.gml` |
| Draw Begin / Draw End | 8 | 72 / 73 | `Draw_72.gml` / `Draw_73.gml` |
| Draw GUI Begin / Draw GUI End | 8 | 74 / 75 | `Draw_74.gml` / `Draw_75.gml` |
| Key Press / Key Release key K | 9 / 10 | key code | `KeyPress_K.gml` / `KeyRelease_K.gml` |
| Clean Up | 12 | 0 | `CleanUp_0.gml` |

Async events are Other events with numbers in the 60s-70s (e.g. HTTP, Save/Load, Networking); add those in the IDE.

## Checklist for adding a resource without the IDE

Prefer the IDE. If you must do it externally (for example in an automated tool):

1. Close the GameMaker IDE. Commit or back up the project.
2. Copy an existing resource of the same kind (folder and `.yy`) to the new name.
3. In the copied `.yy`, replace every occurrence of the old name: `%Name` (2023.8+ format) and `name`, and any
   self-references. Keep the `parent` folder or point it at an existing virtual folder from the `.yyp` `Folders`.
4. For objects: edit `eventList` to the events you need and make sure a matching `.gml` exists for each; remove
   `.gml` files for events you removed. Clear or fix `spriteId`/`parentObjectId` references.
5. Add one entry to the `.yyp` `resources` array in the same style as its neighbours (the IDE keeps them sorted
   by name; order is not required for loading but keeps diffs small).
6. For rooms also add a `RoomOrderNodes` entry if the room should be reachable by `room_goto_next`.
7. Run `python3 scripts/yyp_check.py MyGame.yyp`, then open the project in the IDE and let it resave. Review the
   resulting diff: the IDE normalising formatting is fine; it deleting your resource means a reference was wrong.

## Renaming

Renaming in the IDE updates references in `.yy` files and offers to update code. Outside the IDE you must change
the folder name, file names, `name`/`%Name`, the `.yyp` entry, every `.yy` that references it (rooms, parents,
collision events and their file names) and every use in `.gml` code. Use the IDE.

## Merge conflicts

`.yyp` conflicts are usually two branches adding resources: keep both entries. `.yy` conflicts in rooms are hard to
merge by hand - pick one side and re-place instances in the IDE. Run the checker after resolving.
