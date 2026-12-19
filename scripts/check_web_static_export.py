#!/usr/bin/env python3
"""Verify the /static Next.js export before installing it under the web root.

Writes SHA-256 checks for the entry document and its actual JS and CSS loads.
Run on the unpacked release archive to check the bytes that will be published.
"""

import argparse
import hashlib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class EntryAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if (tag, name) not in {("script", "src"), ("link", "href")} or not value:
                continue
            path = urlsplit(value).path
            if path.startswith("/static/"):
                self.paths.add(unquote(path.removeprefix("/static/")))


# Next.js 14's production runtime emits named chunks, hashed IDs, and a
# few direct filename cases. Parse the whole resolver so format changes fail
# validation instead of silently skipping part of the chunk graph.
CHUNK_RESOLVER = re.compile(
    r'\.u=function\((?P<id>\w+)\)\{return '
    r'(?P<direct>(?:\d+===(?P=id)\?"static/chunks/[^"/]+\.js":)*)'
    r'"static/chunks/"\+\(\(\{(?P<names>[^}]*)\}\)\[(?P=id)\]\|\|(?P=id)\)'
    r'\+"\."\+\(\{(?P<hashes>[^}]+)\}\)\[(?P=id)\]\+"\.js"\}'
)


CSS_RESOLVER = re.compile(
    r'\.miniCssF=function\((?P<id>\w+)\)\{return"static/css/"\+'
    r'\(\{(?P<hashes>[^}]+)\}\)\[(?P=id)\]\+"\.css"\}'
)
JS_LOADER = re.compile(
    r'\.f\.j=function\((?P<id>\w+),\w+\)\{.*?else if\((?P<skip>.*?)\)'
    r'\w+\[(?P=id)\]=0;else\{'
)


def parse_map(source):
    pairs = re.findall(r'(\d+):"([a-f0-9]+)"', source)
    if ",".join(f'{chunk}:"{name}"' for chunk, name in pairs) != source:
        raise ValueError("Unsupported webpack chunk map")
    return dict(pairs)


def chunk_paths(runtime):
    match = CHUNK_RESOLVER.search(runtime)
    loader = JS_LOADER.search(runtime)
    if not match or not loader:
        raise ValueError("Unsupported webpack JavaScript chunk runtime")
    # Webpack puts CSS-only IDs in the filename table, but its JS loader
    # marks these IDs loaded without requesting a script.
    skip = re.fullmatch(r'/\^([0-9()|\[\]-]+)\$/\.test\(\w+\)', loader["skip"])
    if not skip:
        raise ValueError("Unsupported webpack JavaScript chunk skip rule")
    skip_id = re.compile(skip[1]).fullmatch
    names = parse_map(match["names"])
    hashes = parse_map(match["hashes"])
    direct = re.findall(r'(\d+)===\w+\?"(static/chunks/[^"/]+\.js)":', match["direct"])
    paths = {f"_next/{path}" for chunk, path in direct if not skip_id(chunk)}
    paths.update(
        f"_next/static/chunks/{names.get(chunk, chunk)}.{digest}.js"
        for chunk, digest in hashes.items() if not skip_id(chunk)
    )
    css = CSS_RESOLVER.search(runtime)
    if not css:
        raise ValueError("Unsupported webpack CSS chunk resolver")
    css_map = parse_map(css["hashes"])
    if any(skip_id(chunk) and chunk not in css_map for chunk in hashes):
        raise ValueError("A mapped non-JavaScript chunk has no CSS asset")
    paths.update(f"_next/static/css/{digest}.css" for digest in css_map.values())
    return paths


def checked_file(root, name):
    path = root / name
    if not path.resolve().is_relative_to(root) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or empty static file: {name}")
    return path


def verify(root):
    assets = EntryAssets()
    assets.feed(checked_file(root, "index.html").read_text(encoding="utf-8"))
    runtimes = [name for name in assets.paths if re.fullmatch(r"_next/static/chunks/webpack-[a-f0-9]+\.js", name)]
    if len(runtimes) != 1:
        raise ValueError("Expected one webpack runtime referenced by the static homepage")
    runtime = checked_file(root, runtimes[0]).read_text(encoding="utf-8")
    assets.paths.update(chunk_paths(runtime))
    checksums = []
    errors = []
    for name in sorted(assets.paths | {"index.html"}):
        try:
            data = checked_file(root, name).read_bytes()
            if name.endswith(".js") and data.lstrip().startswith(b"<"):
                raise ValueError(f"Expected JavaScript, found markup: {name}")
            checksums.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        raise ValueError("\n".join(errors))
    return checksums


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="unpacked Next.js static export directory")
    args = parser.parse_args()
    try:
        checksums = verify(args.directory.resolve())
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("\n".join(checksums))
    return 0


if __name__ == "__main__":
    sys.exit(main())
