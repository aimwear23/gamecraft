#!/usr/bin/env python3
"""Report engine/plugin modules whose headers a module includes but its .Build.cs does not list.

Usage:
  python3 build_cs_deps.py <module source dir> [--build-cs PATH] [--json]

The module source dir is the folder holding <Module>.Build.cs (for example Source/MyGame).
Exit code: 0 = nothing missing, 1 = missing modules found, 2 = usage or file error.

Only a fixed table of common headers is known, so a clean report is a hint, not proof.
"""
import argparse
import json
import os
import re
import sys

# Header path prefix or file name -> module that provides it.
HEADER_TO_MODULE = [
    ("EnhancedInputComponent.h", "EnhancedInput"),
    ("EnhancedInputSubsystems.h", "EnhancedInput"),
    ("InputMappingContext.h", "EnhancedInput"),
    ("InputAction.h", "EnhancedInput"),
    ("InputActionValue.h", "EnhancedInput"),
    ("UserSettings/EnhancedInputUserSettings.h", "EnhancedInput"),
    ("AbilitySystemComponent.h", "GameplayAbilities"),
    ("AbilitySystemInterface.h", "GameplayAbilities"),
    ("AbilitySystemBlueprintLibrary.h", "GameplayAbilities"),
    ("AttributeSet.h", "GameplayAbilities"),
    ("GameplayEffect.h", "GameplayAbilities"),
    ("Abilities/", "GameplayAbilities"),
    ("GameplayTagContainer.h", "GameplayTags"),
    ("GameplayTagsManager.h", "GameplayTags"),
    ("NativeGameplayTags.h", "GameplayTags"),
    ("GameplayTask.h", "GameplayTasks"),
    ("AIController.h", "AIModule"),
    ("BehaviorTree/", "AIModule"),
    ("Perception/", "AIModule"),
    ("EnvironmentQuery/", "AIModule"),
    ("NavigationSystem.h", "NavigationSystem"),
    ("NavMesh/", "NavigationSystem"),
    ("StateTreeTaskBase.h", "StateTreeModule"),
    ("StateTreeExecutionContext.h", "StateTreeModule"),
    ("Components/StateTreeAIComponent.h", "GameplayStateTreeModule"),
    ("Blueprint/UserWidget.h", "UMG"),
    ("Components/TextBlock.h", "UMG"),
    ("Components/Button.h", "UMG"),
    ("Components/Image.h", "UMG"),
    ("Components/ProgressBar.h", "UMG"),
    ("Blueprint/WidgetBlueprintLibrary.h", "UMG"),
    ("Framework/Application/SlateApplication.h", "Slate"),
    ("CommonActivatableWidget.h", "CommonUI"),
    ("CommonUserWidget.h", "CommonUI"),
    ("CommonButtonBase.h", "CommonUI"),
    ("Widgets/CommonActivatableWidgetContainer.h", "CommonUI"),
    ("CommonInputSubsystem.h", "CommonInput"),
    ("MVVMViewModelBase.h", "ModelViewViewModel"),
    ("NiagaraComponent.h", "Niagara"),
    ("NiagaraFunctionLibrary.h", "Niagara"),
    ("Net/UnrealNetwork.h", "Engine"),
    ("OnlineSubsystem.h", "OnlineSubsystem"),
    ("OnlineSubsystemUtils.h", "OnlineSubsystemUtils"),
    ("Http.h", "HTTP"),
    ("HttpModule.h", "HTTP"),
    ("Json.h", "Json"),
    ("JsonObjectConverter.h", "JsonUtilities"),
    ("PhysicsEngine/", "PhysicsCore"),
    ("ChaosVehicleMovementComponent.h", "ChaosVehicles"),
    ("GeometryCollection/", "GeometryCollectionEngine"),
    ("LevelSequence", "LevelSequence"),
    ("MovieScene", "MovieScene"),
    ("MediaPlayer.h", "MediaAssets"),
    ("Kismet/GameplayStatics.h", "Engine"),
]

INCLUDE_RE = re.compile(r'^\s*#\s*include\s*[<"]([^">]+)[">]', re.MULTILINE)
MODULE_LIST_RE = re.compile(r'(Public|Private)DependencyModuleNames\s*\.\s*(?:AddRange|Add)\s*\(([^;]*?)\)\s*;', re.S)
STRING_RE = re.compile(r'"([^"]+)"')


def find_build_cs(src_dir):
    for name in sorted(os.listdir(src_dir)):
        if name.endswith(".Build.cs"):
            return os.path.join(src_dir, name)
    return None


def listed_modules(build_cs_text):
    mods = set()
    for _kind, body in MODULE_LIST_RE.findall(build_cs_text):
        mods.update(STRING_RE.findall(body))
    return mods


def module_for(include):
    for key, module in HEADER_TO_MODULE:
        if key.endswith("/"):
            if include.startswith(key):
                return module
        elif include == key or include.endswith("/" + key) or include.startswith(key):
            return module
    return None


def scan(src_dir):
    needed = {}  # module -> list of (file, include)
    for root, _dirs, files in os.walk(src_dir):
        for fn in files:
            if not fn.endswith((".h", ".cpp", ".hpp", ".inl")):
                continue
            path = os.path.join(root, fn)
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError as exc:
                print(f"warning: cannot read {path}: {exc}", file=sys.stderr)
                continue
            for inc in INCLUDE_RE.findall(text):
                mod = module_for(inc)
                if mod:
                    needed.setdefault(mod, []).append((os.path.relpath(path, src_dir), inc))
    return needed


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="List engine/plugin modules included by a UE module's sources but missing from its .Build.cs.")
    ap.add_argument("src_dir", help="module source folder that contains <Module>.Build.cs")
    ap.add_argument("--build-cs", help="explicit path to the .Build.cs file")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.src_dir):
        print(f"error: not a directory: {args.src_dir}", file=sys.stderr)
        return 2
    build_cs = args.build_cs or find_build_cs(args.src_dir)
    if not build_cs or not os.path.isfile(build_cs):
        print("error: no .Build.cs found; pass --build-cs", file=sys.stderr)
        return 2
    with open(build_cs, encoding="utf-8", errors="replace") as fh:
        listed = listed_modules(fh.read())

    needed = scan(args.src_dir)
    # Engine is always present in a game module; CoreUObject/Core likewise.
    implicit = {"Engine", "Core", "CoreUObject"} & listed
    missing = {m: v for m, v in needed.items() if m not in listed and m not in implicit}

    if args.json:
        print(json.dumps({"build_cs": build_cs, "listed": sorted(listed),
                          "missing": {m: [f"{f}: {i}" for f, i in v] for m, v in missing.items()}}, indent=2))
    else:
        print(f"Build.cs: {build_cs}")
        print(f"Listed modules: {', '.join(sorted(listed)) or '(none)'}")
        if not missing:
            print("No missing modules found for known headers.")
        for mod in sorted(missing):
            refs = missing[mod]
            print(f"MISSING {mod}  ({len(refs)} include(s), e.g. {refs[0][0]}: {refs[0][1]})")
        if missing:
            print("Add these to Public (used in your headers) or Private (only .cpp) DependencyModuleNames,"
                  " enable any plugin that owns them, regenerate project files and rebuild.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
