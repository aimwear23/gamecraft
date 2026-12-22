#!/usr/bin/env python3
"""Serve a Godot 4 web export locally with the headers it needs, or check an export folder.

Threaded web exports (export option "Thread Support" on) need cross-origin isolation:
    Cross-Origin-Opener-Policy: same-origin
    Cross-Origin-Embedder-Policy: require-corp
Single-threaded exports (the default since Godot 4.3) work without them; use --no-isolation to test that a
build really runs on a plain host such as GitHub Pages.

Examples:
  serve_web.py build/web                 # http://127.0.0.1:8060/ with isolation headers
  serve_web.py build/web --port 9000 --no-isolation
  serve_web.py build/web --check         # verify the folder looks like a Godot web export, then exit

Only serves files under the given folder, on 127.0.0.1 unless --host is given. Standard library only.
Exit codes: 0 ok, 1 check failed, 2 usage error.
"""
import argparse
import functools
import glob
import http.server
import os
import sys

MIME = {
    ".wasm": "application/wasm",
    ".pck": "application/octet-stream",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".html": "text/html",
    ".json": "application/json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
}


class GodotWebHandler(http.server.SimpleHTTPRequestHandler):
    isolation = True
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **MIME)

    def end_headers(self):
        if self.isolation:
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")     # always load the newest export while testing
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


def check_export(root):
    problems, notes = [], []
    index = os.path.join(root, "index.html")
    htmls = glob.glob(os.path.join(root, "*.html"))
    if not htmls:
        problems.append("no .html file found")
    elif not os.path.exists(index):
        notes.append("no index.html (found %s); hosts usually expect index.html"
                     % ", ".join(os.path.basename(h) for h in htmls))
    for ext, what in ((".wasm", "engine WebAssembly"), (".pck", "game data pack"), (".js", "engine loader")):
        found = glob.glob(os.path.join(root, "*" + ext))
        if not found:
            problems.append("missing %s (*%s)" % (what, ext))
        else:
            for f in found:
                size = os.path.getsize(f)
                notes.append("%-28s %8.1f MB" % (os.path.basename(f), size / 1048576.0))
                if size == 0:
                    problems.append("%s is empty" % os.path.basename(f))
    for line in notes:
        print("  " + line)
    for p in problems:
        print("PROBLEM: " + p)
    if not problems:
        print("OK: looks like a Godot web export")
    return not problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serve or check a Godot 4 web export.",
                                 epilog=__doc__.split("Examples:", 1)[1].split("Only serves")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", help="folder containing the exported index.html")
    ap.add_argument("--port", type=int, default=8060, help="port (default 8060)")
    ap.add_argument("--host", default="127.0.0.1", help="interface to bind (default 127.0.0.1)")
    ap.add_argument("--no-isolation", action="store_true", help="do not send COOP/COEP headers")
    ap.add_argument("--check", action="store_true", help="check the export folder and exit")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("error: %s is not a folder" % root, file=sys.stderr)
        return 2
    if args.check:
        return 0 if check_export(root) else 1

    GodotWebHandler.isolation = not args.no_isolation
    handler = functools.partial(GodotWebHandler, directory=root)
    try:
        server = http.server.ThreadingHTTPServer((args.host, args.port), handler)
    except OSError as exc:
        print("error: cannot listen on %s:%d (%s)" % (args.host, args.port, exc), file=sys.stderr)
        return 2
    print("Serving %s at http://%s:%d/ (cross-origin isolation %s). Ctrl+C to stop."
          % (root, args.host, args.port, "OFF" if args.no_isolation else "ON"), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
