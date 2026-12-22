#!/usr/bin/env python3
"""Print (or write) a RunUAT BuildCookRun command line for an Unreal Engine 5 project. Never runs it.

Examples:
  python3 buildcookrun.py --engine "C:/Program Files/Epic Games/UE_5.6" \
      --project D:/Projects/MyGame/MyGame.uproject --platform Win64 --config Shipping \
      --archive D:/Builds/MyGame --shell bat
  python3 buildcookrun.py --engine ~/UnrealEngine --project ~/MyGame/MyGame.uproject \
      --platform Linux --config Development --iterate --shell sh --write build.sh

Exit code 0 on success, 2 on invalid arguments.
"""
import argparse
import os
import shlex
import sys

PLATFORMS = ["Win64", "Linux", "LinuxArm64", "Mac", "Android", "IOS", "TVOS"]
CONFIGS = ["Debug", "DebugGame", "Development", "Test", "Shipping"]


def bat_quote(arg):
    if not arg or any(c in arg for c in ' \t&()^|<>"'):
        return '"' + arg.replace('"', '""') + '"'
    return arg


def flag_with_path(name, value, shell):
    # UAT expects -name=value; quote the whole token's value part for the target shell.
    if shell == "bat":
        return f"-{name}={bat_quote(value)}" if " " in value else f"-{name}={value}"
    return shlex.quote(f"-{name}={value}")


def build_args(a):
    if a.shell == "bat":
        runuat = os.path.join(a.engine, "Engine", "Build", "BatchFiles", "RunUAT.bat").replace("/", "\\")
    else:
        runuat = os.path.join(a.engine, "Engine", "Build", "BatchFiles", "RunUAT.sh")

    args = ["BuildCookRun", flag_with_path("project", a.project, a.shell),
            "-noP4", "-utf8output", "-unattended", f"-platform={a.platform}", f"-clientconfig={a.config}"]
    if not a.no_build:
        args.append("-build")
    if a.skip_cook:
        args.append("-skipcook")
    else:
        args.append("-cook")
        if a.iterate:
            args.append("-iterate")
    args += ["-stage", "-pak"]
    if not a.no_iostore:
        args.append("-iostore")
    if not a.no_compress:
        args.append("-compressed")
    if a.platform == "Win64" and not a.no_prereqs:
        args.append("-prereqs")
    if a.maps:
        args.append("-map=" + "+".join(a.maps))
    if a.distribution:
        args.append("-distribution")
    if a.clean:
        args.append("-clean")
    if a.server:
        args += ["-server", f"-serverplatform={a.server_platform or a.platform}", f"-serverconfig={a.config}"]
        if a.server_only:
            args.append("-noclient")
    if a.release_version:
        args.append(f"-createreleaseversion={a.release_version}")
    if a.patch_from:
        args += [f"-basedonreleaseversion={a.patch_from}", "-generatepatch"]
    if a.archive:
        args += ["-archive", flag_with_path("archivedirectory", a.archive, a.shell)]
    for extra in a.extra or []:
        args.append(extra)
    return runuat, args


def render(runuat, args, shell):
    if shell == "bat":
        head = bat_quote(runuat)
        return head + " " + " ^\n  ".join(args) + "\n"
    head = shlex.quote(runuat)
    return head + " " + " \\\n  ".join(args) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate a RunUAT BuildCookRun command for packaging a UE5 project "
                                             "(prints it; never executes anything).")
    ap.add_argument("--engine", required=True, help="engine root folder (contains Engine/)")
    ap.add_argument("--project", required=True, help="path to the .uproject file")
    ap.add_argument("--platform", default="Win64", choices=PLATFORMS)
    ap.add_argument("--config", default="Development", choices=CONFIGS, help="client configuration")
    ap.add_argument("--archive", help="archive output folder")
    ap.add_argument("--maps", nargs="+", help="cook only these maps (names or /Game paths)")
    ap.add_argument("--iterate", action="store_true", help="iterative cook (local/CI per-commit builds)")
    ap.add_argument("--skip-cook", action="store_true", help="reuse the previous cook")
    ap.add_argument("--no-build", action="store_true", help="skip compiling (Blueprint-only projects)")
    ap.add_argument("--no-iostore", action="store_true", help="plain pak files without IoStore")
    ap.add_argument("--no-compress", action="store_true", help="do not compress packages")
    ap.add_argument("--no-prereqs", action="store_true", help="omit VC++ redistributable installer (Win64)")
    ap.add_argument("--distribution", action="store_true", help="distribution/store build")
    ap.add_argument("--clean", action="store_true", help="full rebuild and recook")
    ap.add_argument("--server", action="store_true", help="also package a dedicated server (source engine)")
    ap.add_argument("--server-platform", choices=PLATFORMS, help="server platform (default: --platform)")
    ap.add_argument("--server-only", action="store_true", help="with --server: skip the client (-noclient)")
    ap.add_argument("--release-version", help="create release metadata for this version (e.g. 1.0.0)")
    ap.add_argument("--patch-from", help="generate a patch based on this release version")
    ap.add_argument("--extra", nargs="*", help="extra raw UAT arguments, e.g. -nodebuginfo")
    ap.add_argument("--shell", choices=["bat", "sh"], default="bat" if os.name == "nt" else "sh",
                    help="quote for Windows cmd (bat) or POSIX shell (sh)")
    ap.add_argument("--write", help="write the command into this script file instead of only printing")
    a = ap.parse_args(argv)

    if not a.project.lower().endswith(".uproject"):
        print("error: --project must point to a .uproject file", file=sys.stderr)
        return 2
    if a.server_only and not a.server:
        print("error: --server-only needs --server", file=sys.stderr)
        return 2
    if a.release_version and a.patch_from:
        print("error: use either --release-version or --patch-from, not both", file=sys.stderr)
        return 2
    if a.iterate and a.skip_cook:
        print("error: --iterate and --skip-cook conflict", file=sys.stderr)
        return 2

    runuat, args = build_args(a)
    text = render(runuat, args, a.shell)
    if a.write:
        header = "@echo off\r\n" if a.shell == "bat" else "#!/usr/bin/env bash\nset -euo pipefail\n"
        body = text.replace("\n", "\r\n") if a.shell == "bat" else text
        with open(a.write, "w", newline="") as fh:
            fh.write(header + body)
        if a.shell == "sh":
            os.chmod(a.write, 0o755)
        print(f"wrote {a.write}")
    sys.stdout.write(text)
    if a.config == "Shipping" and not a.archive:
        print("note: Shipping build without --archive; output stays in the project's Saved/StagedBuilds",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
