#!/usr/bin/env python3
"""Pseudo-localize a CSV or JSON string table.

Each translatable string becomes accented, padded by about 35% and wrapped in
brackets, so untranslated, truncated or concatenated text is easy to spot:

    "Press {button} to jump"  ->  "[Ƥŕéšš {button} ţö ĵûɱƥ ~~~~~~~~]"

Placeholders and markup are copied byte for byte:
  {name} {0}            simple placeholders
  {n, number} {d, date, short}
  {count, plural, one {# coin} other {# coins}}   ICU plural/select: keywords
                        are kept, the inner messages are pseudo-localized
  %s %d %1$s %.2f %%    printf style
  {{name}}              double-brace templates
  <b> </b> [color=red]  tags (HTML/BBCode style)
  \\n \\t               literal escape sequences

Only the Python 3.9+ standard library is used. Nothing touches the network.
"""
import argparse
import csv
import io
import json
import math
import re
import sys

ACCENTS = {
    "a": "á", "b": "ƀ", "c": "ç", "d": "ð", "e": "é", "f": "ƒ", "g": "ĝ", "h": "ĥ",
    "i": "î", "j": "ĵ", "k": "ķ", "l": "ļ", "m": "ɱ", "n": "ñ", "o": "ö", "p": "ƥ",
    "q": "ʠ", "r": "ŕ", "s": "š", "t": "ţ", "u": "û", "v": "ṽ", "w": "ŵ", "x": "ẋ",
    "y": "ý", "z": "ž",
    "A": "Å", "B": "Ɓ", "C": "Ç", "D": "Ð", "E": "É", "F": "Ƒ", "G": "Ĝ", "H": "Ĥ",
    "I": "Î", "J": "Ĵ", "K": "Ķ", "L": "Ļ", "M": "Ṁ", "N": "Ñ", "O": "Ö", "P": "Ƥ",
    "Q": "Ǫ", "R": "Ŕ", "S": "Š", "T": "Ţ", "U": "Û", "V": "Ṽ", "W": "Ŵ", "X": "Ẋ",
    "Y": "Ý", "Z": "Ž",
}

# Tokens copied verbatim when they appear in plain text (outside {...}).
VERBATIM = re.compile(
    r"\{\{[^{}]*\}\}"                                  # {{mustache}}
    r"|%(?:\d+\$)?[-+ #0]*\d*(?:\.\d+)?[sdifuxXeEgGcpo%@]"  # printf
    r"|</?[A-Za-z][^<>]*>"                             # <tag attr="x">
    r"|\[/?[A-Za-z][^\[\]]*\]"                         # [bbcode=x]
    r"|\\[nrt\"'\\]"                                   # literal escapes
)

ICU_COMPLEX = ("plural", "select", "selectordinal")


class PseudoError(ValueError):
    pass


def accent(text):
    return "".join(ACCENTS.get(ch, ch) for ch in text)


def _find_close(s, i):
    """Index of the '}' matching the '{' at s[i]."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    raise PseudoError("unbalanced braces in: %r" % s)


class Converter:
    def __init__(self, extra=None, collect=False):
        self.extra = re.compile(extra) if extra else None
        self.visible = 0  # count of characters actually accented
        self.collect = collect  # True: change nothing, record protected tokens
        self.kept = []

    def plain(self, s, in_plural):
        out, pos = [], 0
        patterns = [VERBATIM] + ([self.extra] if self.extra else [])
        while pos < len(s):
            best = None
            for pat in patterns:
                m = pat.search(s, pos)
                if m and (best is None or m.start() < best.start()):
                    best = m
            end = best.start() if best else len(s)
            chunk = s[pos:end]
            for ch in chunk:
                if self.collect or (in_plural and ch == "#"):
                    out.append(ch)
                else:
                    out.append(accent(ch))
                    if not ch.isspace():
                        self.visible += 1
            if best is None:
                break
            out.append(best.group(0))
            self.kept.append(best.group(0))
            pos = best.end() if best.end() > best.start() else best.end() + 1
        return "".join(out)

    def message(self, s, in_plural=False):
        out, i, start = [], 0, 0
        while i < len(s):
            ch = s[i]
            if ch == "'" and i + 1 < len(s) and s[i + 1] in "{}'":
                # ICU apostrophe escaping: copy the quoted run verbatim.
                out.append(self.plain(s[start:i], in_plural))
                close = s.find("'", i + 1)
                close = len(s) - 1 if close == -1 else close
                out.append(s[i:close + 1])
                i = start = close + 1
                continue
            if ch == "{":
                if s.startswith("{{", i):
                    j = s.find("}}", i + 2)
                    if j == -1:
                        raise PseudoError("unclosed '{{' in: %r" % s)
                    i = j + 2
                    continue
                out.append(self.plain(s[start:i], in_plural))
                j = _find_close(s, i)
                out.append(self.argument(s[i:j + 1]))
                i = start = j + 1
                continue
            if ch == "}":
                raise PseudoError("stray '}' in: %r" % s)
            i += 1
        out.append(self.plain(s[start:], in_plural))
        return "".join(out)

    def argument(self, arg):
        inner = arg[1:-1]
        parts = inner.split(",", 2)
        if len(parts) < 3 or parts[1].strip() not in ICU_COMPLEX:
            self.kept.append(arg)
            return arg  # {name}, {0}, {n, number}, {d, date, short}
        head = parts[0] + "," + parts[1] + ","
        self.kept.append(head)
        body = parts[2]
        out, i = [head], 0
        is_plural = parts[1].strip() in ("plural", "selectordinal")
        while i < len(body):
            if body[i] == "{":
                j = _find_close(body, i)
                out.append("{" + self.message(body[i + 1:j], is_plural) + "}")
                i = j + 1
            else:
                out.append(body[i])  # keywords, offset:1, =0, whitespace
                i += 1
        return "{" + "".join(out) + "}"


REVERSE = {v: k for k, v in ACCENTS.items()}


def deaccent(text):
    return "".join(REVERSE.get(ch, ch) for ch in text)


def protected(s, extra):
    """Placeholders/tags/ICU heads in order, read without changing anything."""
    conv = Converter(extra, collect=True)
    conv.message(s)
    return conv.kept


def pseudo(s, args):
    if not s or not s.strip():
        return s
    conv = Converter(args.keep)
    body = conv.message(s)
    pad = max(1, math.ceil(conv.visible * args.expand)) if conv.visible else 0
    result = args.open + body + (" " + args.pad_char * pad if pad else "") + args.close
    # Safety net: same protected tokens in the same order, same text underneath.
    if protected(s, args.keep) != protected(body, args.keep) or deaccent(body) != deaccent(s):
        raise PseudoError("placeholder or text changed in %r -> %r" % (s, result))
    return result


def walk_json(node, args, path="$"):
    if isinstance(node, str):
        return pseudo(node, args)
    if isinstance(node, list):
        return [walk_json(v, args, "%s[%d]" % (path, i)) for i, v in enumerate(node)]
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if args.skip_key and re.search(args.skip_key, k):
                out[k] = v
            else:
                out[k] = walk_json(v, args, path + "." + k)
        return out
    return node


def do_csv(text, args):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise PseudoError("CSV is empty")
    header = rows[0]
    if len(header) < 2:
        raise PseudoError("CSV needs a key column and at least one text column")
    src = args.source_col or header[1]
    if src not in header:
        raise PseudoError("source column %r not in header %r" % (src, header))
    si = header.index(src)
    if args.out_col in header:
        oi = header.index(args.out_col)
    else:
        header.append(args.out_col)
        oi = len(header) - 1
    out = [header]
    for row in rows[1:]:
        if not row or (row[0].startswith("#")):
            out.append(row)
            continue
        row = row + [""] * (len(header) - len(row))
        row[oi] = pseudo(row[si], args)
        out.append(row)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(out)
    return buf.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Pseudo-localize a CSV or JSON string table (accents, ~35%% "
                    "expansion, brackets) while keeping placeholders intact.",
        epilog="examples:\n"
               "  pseudo_loc.py strings.csv -o strings_pseudo.csv\n"
               "  pseudo_loc.py en.json -o qps.json --expand 0.4\n"
               "  pseudo_loc.py --text 'You have {count, plural, one {# life} other {# lives}}'",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="input .csv or .json file ('-' for stdin)")
    ap.add_argument("-o", "--out", help="output file (default: stdout)")
    ap.add_argument("--format", choices=["csv", "json"], help="force input format")
    ap.add_argument("--text", help="pseudo-localize one string and print it")
    ap.add_argument("--source-col", help="CSV column to read (default: second column)")
    ap.add_argument("--out-col", default="pseudo",
                    help="CSV column to write; created if missing (default: pseudo)")
    ap.add_argument("--skip-key", help="JSON: regex of keys whose values are left alone")
    ap.add_argument("--expand", type=float, default=0.35,
                    help="padding as a fraction of visible length (default: 0.35)")
    ap.add_argument("--pad-char", default="~", help="padding character (default: ~)")
    ap.add_argument("--open", default="[", help="start marker (default: [)")
    ap.add_argument("--close", default="]", help="end marker (default: ])")
    ap.add_argument("--keep", help="extra regex of tokens to copy verbatim, e.g. ':[a-z_]+:'")
    args = ap.parse_args(argv)

    try:
        if args.text is not None:
            print(pseudo(args.text, args))
            return 0
        if not args.input:
            ap.error("give an input file or --text")
        if args.input == "-":
            raw = sys.stdin.read()
        else:
            with open(args.input, encoding="utf-8-sig") as f:
                raw = f.read()
        fmt = args.format or ("json" if args.input.lower().endswith(".json") else
                              "csv" if args.input.lower().endswith(".csv") else None)
        if fmt is None:
            ap.error("cannot tell the format from the file name; pass --format")
        if fmt == "json":
            result = json.dumps(walk_json(json.loads(raw), args), ensure_ascii=False, indent=2) + "\n"
        else:
            result = do_csv(raw, args)
        if args.out:
            with open(args.out, "w", encoding="utf-8", newline="") as f:
                f.write(result)
        else:
            sys.stdout.write(result)
    except (OSError, ValueError) as e:
        print("pseudo_loc: error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
