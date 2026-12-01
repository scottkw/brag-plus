#!/usr/bin/env python3
"""Plan, then apply, the wiring of a delivered video into the project's site hero.

    wire_hero.py plan  --run RUN --root ROOT --target REL --shape S
                       --source single|series (--insert-after N | --replace N:M)
    wire_hero.py plan  --run RUN --root ROOT --unwire
    wire_hero.py apply --run RUN --root ROOT --plan-id ID

`plan` never touches the repo: it writes only RUN/wire/ (plan.json, plan.diff and one
new-<n>.txt per changed file) and prints the unified diff, the media copy list and a
plan_id. `apply` changes the repo only when given the plan_id of the plan the user saw
and every target file still has the sha256 the plan was made from; otherwise it refuses
and writes nothing. It never runs git (a repo's own config can execute commands when
git runs in it), a formatter or a deploy. Inserted markup sits between brag-plus:start
and brag-plus:end markers for the run's slug; wiring the same run again replaces that
block, and `plan --unwire` then `apply` removes the blocks, puts
back replaced lines and deletes the copied media that is unchanged. A failed apply
undoes every change it made. After a successful apply RUN/run.json holds the wiring
block and RUN/wire-applied.json the hashes unwire needs.

Targets are refused before any write when they are a symlink, outside ROOT, binary,
not UTF-8, over 1 MB, or a type this script does not edit. Media is copied to
<static folder>/brag/<slug>/ and the markup points at <base path>/brag/<slug>/.

Exit codes: 0 ok, 1 refusal or failure, 2 usage, 3 missing input. Standard library only.
"""

import argparse
import difflib
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from html.parser import HTMLParser
from pathlib import Path
from types import ModuleType
from typing import Any

SCHEMA_VERSION = 1
MAX_BYTES = 1 << 20
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
HTML_TARGETS = (".html", ".htm", ".astro", ".njk", ".liquid", ".hbs", ".ejs")
JSX_FILES = (".tsx", ".jsx")
APPLIED = "wire-applied.json"
ATTR = re.compile(r'\b(src|poster)="([^"]*)"')
TOKEN = "__BRAG_BASE__"
PREFIX = re.compile(r"(?:/[A-Za-z0-9._~-]+)+/")  # the same rule as series.BASE_RE
SERIES_PAGE_FILES = ("series.html", "preview.html", "README.txt")
JSX_TAGS = frozenset(
    "figure video source track figcaption link section div button img details"
    " summary p script noscript a".split()
)
VOID_TAGS = frozenset({"source", "track", "img", "link"})
JSX_RENAME = {
    "class": "className",
    "tabindex": "tabIndex",
    "playsinline": "playsInline",
    "srclang": "srcLang",
    "crossorigin": "crossOrigin",
}
PLAIN_ATTRS = frozenset(
    "id role type poster preload controls width height src label kind default href"
    " rel alt hidden".split()
)
CSS_LINE = re.compile(r'<link rel="stylesheet" href="([^"]*)">\n')
JS_LINE = re.compile(r'\n<script src="([^"]*)" defer></script>\n?$')
STATEMENT_END = re.compile(r"""(['"])[^'"]*\1\s*;?\s*(?://.*)?$""")
NEXT_SCRIPT = re.compile(r"""from\s+['"]next/script['"]""")


class Refusal(Exception):
    """A safe stop: the message goes to stderr and nothing has been written."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def load(name: str) -> ModuleType:
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_for_wire", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = load("manifest")
detect_site = load("detect_site")


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def inside(path: Path, base: Path) -> bool:
    """True when path, with every link resolved, lies under base."""
    return Path(os.path.realpath(path)).is_relative_to(os.path.realpath(base))


def lines_of(text: str) -> list[str]:
    """Lines with their terminators; only a line feed ends a line."""
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def marker(kind: str, slug: str) -> re.Pattern[str]:
    """A whole marker line of kind start or end, in HTML or JSX comment form."""
    name = re.escape(slug)
    return re.compile(
        rf"^[ \t]*(?:<!--|\{{/\*) brag-plus:{kind} run={name} "
        r"(?:-->|\*/\})\s*$"
    )


def block_range(lines: list[str], slug: str, where: str) -> tuple[int, int] | None:
    """(first, last + 1) line indexes of the marked block for slug; None if absent."""
    start, end = marker("start", slug), marker("end", slug)
    starts = [i for i, ln in enumerate(lines) if start.match(ln)]
    ends = [i for i, ln in enumerate(lines) if end.match(ln)]
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise Refusal(f"{where}: the brag-plus markers for {slug} are damaged")
    return starts[0], ends[0] + 1


def read_target(root: Path, rel: str) -> tuple[Path, bytes]:
    """The target's bytes after every refusal that applies before a write."""
    parts = Path(rel).parts
    if not rel or rel.startswith("/") or ".." in parts:
        raise Refusal(f"{rel}: the target must be a path inside the project")
    path = root / rel
    if path.is_symlink():
        raise Refusal(f"{rel}: is a symlink; wire the real file")
    if not inside(path, root):
        raise Refusal(f"{rel}: resolves outside the project")
    if not path.is_file():
        raise Refusal(f"{rel}: is not an existing file", 3)
    if path.stat().st_size > MAX_BYTES:
        raise Refusal(f"{rel}: is over 1 MB")
    data = path.read_bytes()
    if b"\x00" in data:
        raise Refusal(f"{rel}: is a binary file")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refusal(f"{rel}: is not UTF-8") from None
    return path, data


def check_target_type(rel: str, snippet: str) -> None:
    suffix = Path(rel).suffix.lower()
    if suffix in (".md", ".mdx"):
        raise Refusal(
            f"{rel}: Markdown targets cannot be wired automatically; "
            f"paste the snippet at {snippet} yourself"
        )
    if suffix not in HTML_TARGETS + JSX_FILES:
        raise Refusal(f"{rel}: unsupported target type {suffix or '(none)'}")


@dataclass
class Source:
    """What a run delivered: markup with URLs on the media prefix, and files to copy."""

    kind: str  # single or series
    markup: str
    copies: list[tuple[str, str]]  # (path relative to RUN, bare file name)
    snippet: str  # the run's own copy of the markup, for messages


@dataclass
class Change:
    """One file the plan edits."""

    rel: str
    data: bytes
    old: list[str]
    new: list[str]
    replaced: str | None = None


def stage_record(doc: dict[str, Any], name: str, shape: str) -> dict[str, Any]:
    for rec in doc["stages"]:
        if (rec["name"], rec["shape"], rec["status"]) == (name, shape, "done"):
            found: dict[str, Any] = rec
            return found
    raise Refusal(f"run.json has no finished {name} stage for {shape}", 3)


def verified_copy(run: Path, rel: str, expected: str) -> None:
    path = run / rel
    if not path.is_file() or sha256_bytes(path.read_bytes()) != expected:
        raise Refusal(f"{rel}: missing or changed since it was delivered")


def recorded_json(run: Path, record: dict[str, Any], tail: str, what: str) -> str:
    """The one artifact path of a stage record that ends with tail."""
    found = [a["path"] for a in record["artifacts"] if a["path"].endswith(tail)]
    if len(found) != 1:
        raise Refusal(f"the {what} record does not name exactly one {tail}", 3)
    return str(found[0])


def single_source(run: Path, doc: dict[str, Any], shape: str, prefix: str) -> Source:
    meta_rel = recorded_json(
        run, stage_record(doc, "deliver", shape), ".json", "deliver"
    )
    meta = json.loads((run / meta_rel).read_text(encoding="utf-8"))
    base, files = meta["base"], meta["files"]
    names = [n for n in files if not n.endswith((".embed.html", ".json"))]
    copies: list[tuple[str, str]] = []
    for name in names:
        if not NAME.fullmatch(name):
            raise Refusal(f"{meta_rel}: unsafe file name {name!r}")
        verified_copy(run, f"deliver/{name}", files[name]["sha256"])
        copies.append((f"deliver/{name}", name))
    snippet = f"deliver/{base}.embed.html"
    verified_copy(run, snippet, files[f"{base}.embed.html"]["sha256"])
    text = (run / snippet).read_text(encoding="utf-8")

    def rewrite(match: re.Match[str]) -> str:
        value = match.group(2)
        return (
            f'{match.group(1)}="{prefix}{value}"' if value in names else match.group(0)
        )

    markup = ATTR.sub(rewrite, text).strip("\n")
    return Source("single", markup, copies, str(run / snippet))


def series_source(run: Path, doc: dict[str, Any], shape: str, prefix: str) -> Source:
    meta_rel = recorded_json(
        run, stage_record(doc, "player", shape), "/series.json", "player"
    )
    meta = json.loads((run / meta_rel).read_text(encoding="utf-8"))
    if meta.get("schema_version") != 1 or meta.get("shape") != shape:
        raise Refusal(f"{meta_rel}: not a series.json for {shape}")
    folder = Path(meta_rel).parent.as_posix()
    copies: list[tuple[str, str]] = []
    for name, digest in meta["files"].items():
        if name in SERIES_PAGE_FILES:
            continue
        if not NAME.fullmatch(name):
            raise Refusal(f"{meta_rel}: unsafe file name {name!r}")
        verified_copy(run, f"{folder}/{name}", digest)
        copies.append((f"{folder}/{name}", name))
    markup = str(meta["fragment"]).replace(f"{TOKEN}/", prefix).strip("\n")
    if TOKEN in markup:
        raise Refusal(f"{meta_rel}: the markup holds an unexpected {TOKEN}")
    return Source("series", markup, copies, str(run / folder / "series.html"))


class ToJsx(HTMLParser):
    """Re-write brag-plus markup as JSX; anything outside the closed set is refused."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.open: list[str] = []
        self.script: dict[str, str | None] | None = None
        self.script_text = ""

    def attrs_of(self, attrs: list[tuple[str, str | None]]) -> str:
        parts = []
        for name, value in attrs:
            if name in JSX_RENAME:
                jsx_name = JSX_RENAME[name]
            elif name in PLAIN_ATTRS or re.fullmatch(r"(?:data|aria)-[a-z0-9-]+", name):
                jsx_name = name
            else:
                raise Refusal(
                    f"markup attribute {name!r} is outside what brag-plus writes"
                )
            if value is None:
                parts.append(jsx_name)
            elif name == "tabindex" and re.fullmatch(r"-?\d+", value):
                parts.append(f"{jsx_name}={{{value}}}")  # React types want a number
            else:
                parts.append(f'{jsx_name}="{html.escape(value)}"')
        return "".join(f" {p}" for p in parts)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in JSX_TAGS:
            raise Refusal(f"markup tag <{tag}> is outside what brag-plus writes")
        if tag == "script":
            self.script, self.script_text = dict(attrs), ""
        elif tag in VOID_TAGS:
            self.out.append(f"<{tag}{self.attrs_of(attrs)} />")
        else:
            self.open.append(tag)
            self.out.append(f"<{tag}{self.attrs_of(attrs)}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        if tag == "script":
            self.end_script()
        elif not self.open or self.open.pop() != tag:
            raise Refusal(f"markup tag </{tag}> does not match an open tag")
        else:
            self.out.append(f"</{tag}>")

    def end_script(self) -> None:
        if self.script != {"type": "application/json", "data-bp-clips": None}:
            raise Refusal("markup holds a script other than the clip list")
        text = self.script_text
        if "<" in text:
            raise Refusal("the clip list holds an unescaped <")
        json.loads(text)  # a ValueError here is a damaged clip list, not a guess
        literal = json.dumps(text)
        self.out.append(
            '<script type="application/json" data-bp-clips '
            f"dangerouslySetInnerHTML={{{{ __html: {literal} }}}} />"
        )
        self.script = None

    def handle_data(self, data: str) -> None:
        if self.script is not None:
            self.script_text += data
        elif any(ch in data for ch in "{}<>"):
            raise Refusal("markup text holds a character JSX reads as code")
        else:
            self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if "*/" in data:
            raise Refusal("a markup comment holds */")
        self.out.append(f"{{/*{data}*/}}")

    def unknown_decl(self, data: str) -> None:
        raise Refusal("markup holds a declaration")

    def handle_decl(self, decl: str) -> None:
        raise Refusal("markup holds a declaration")

    def handle_pi(self, data: str) -> None:
        raise Refusal("markup holds a processing instruction")


def to_jsx(markup: str) -> str:
    parser = ToJsx()
    parser.feed(markup)
    parser.close()
    if parser.open or parser.script is not None:
        raise Refusal("markup has an unclosed tag")
    return "".join(parser.out).strip("\n")


@dataclass
class Rendered:
    body: str  # markup for the target file
    jsx: bool
    head: list[str] | None = None  # lines for the root index.html head (Vite)
    needs_import: bool = False  # next/script import (Next.js)


def render(source: Source, rel: str, framework: str) -> Rendered:
    suffix = Path(rel).suffix.lower()
    jsx = suffix in (".tsx", ".jsx")
    if source.kind == "single":
        return Rendered(to_jsx(source.markup) if jsx else source.markup, jsx)
    if suffix == ".astro":
        return Rendered(source.markup.replace("<script ", "<script is:inline "), False)
    if not jsx:
        return Rendered(source.markup, False)
    css, script = CSS_LINE.match(source.markup), JS_LINE.search(source.markup)
    if css is None or script is None:
        raise Refusal("the series markup is not the shape wire_hero.py knows")
    inner = source.markup[css.end() : script.start()]
    if framework == "next":
        tag = f'<Script src="{script.group(1)}" strategy="afterInteractive" />'
        body = to_jsx(source.markup[css.start() : script.start()]) + "\n" + tag
        return Rendered(body, True, needs_import=True)
    if framework == "vite":
        return Rendered(
            to_jsx(inner), True, head=[css.group(0).strip(), script.group(0).strip()]
        )
    raise Refusal(
        f"a series player cannot be wired into a {framework} JSX file; "
        f"paste {source.snippet} yourself"
    )


def indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def eol_of(line: str) -> str:
    return "\r\n" if line.endswith("\r\n") else "\n"


def marked_block(slug: str, markup: str, indent: str, eol: str, jsx: bool) -> list[str]:
    open_, close = ("{/*", "*/}") if jsx else ("<!--", "-->")
    body = [f"{open_} brag-plus:start run={slug} {close}", *markup.split("\n")]
    body.append(f"{open_} brag-plus:end run={slug} {close}")
    return [(indent + ln.rstrip("\r") if ln.strip() else "") + eol for ln in body]


def last_import_end(lines: list[str]) -> int:
    """Index just after the last top-level import statement (or the directives)."""
    end, i = 0, 0
    if lines and re.match(r"""["']use (?:client|server)["'];?\s*$""", lines[0]):
        end = i = 1
    while i < len(lines):
        if lines[i].startswith("import"):
            while i + 1 < len(lines) and not STATEMENT_END.search(lines[i].rstrip()):
                i += 1
            end = i + 1
        i += 1
    return end


def import_mark(slug: str) -> re.Pattern[str]:
    return re.compile(rf"// brag-plus:import run={re.escape(slug)}(?![A-Za-z0-9-])")


def import_edit(
    lines: list[str], slug: str, rel: str
) -> tuple[int, int, int, list[str]] | None:
    text = "".join(lines)
    if import_mark(slug).search(text):
        return None
    if NEXT_SCRIPT.search(text):
        if re.search(r"""^import\s+Script\s+from\s+['"]next/script['"]""", text, re.M):
            return None
        raise Refusal(f"{rel}: imports next/script under another name")
    at = last_import_end(lines)
    eol = eol_of(lines[at - 1]) if at else "\n"
    line = f'import Script from "next/script"; // brag-plus:import run={slug}{eol}'
    return at, 0, 1, [line]


def apply_edits(
    lines: list[str], edits: list[tuple[int, int, int, list[str]]]
) -> list[str]:
    out = list(lines)
    for index, count, _, new in sorted(edits, key=lambda e: (-e[0], e[2])):
        out[index : index + count] = new
    return out


def parse_replace(spec: str, total: int, rel: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+):(\d+)", spec)
    if match is None:
        raise Refusal("--replace needs N:M, two line numbers", 2)
    first, last = int(match.group(1)), int(match.group(2))
    if not 1 <= first <= last <= total:
        raise Refusal(f"{rel}: lines {spec} are outside the file ({total} lines)")
    return first, last


def target_change(
    root: Path,
    args: argparse.Namespace,
    slug: str,
    shown: Rendered,
    carried: str | None,
) -> Change:
    rel: str = args.target
    _, data = read_target(root, rel)
    old = lines_of(data.decode("utf-8"))
    edits: list[tuple[int, int, int, list[str]]] = []
    replaced: str | None = None
    existing = block_range(old, slug, rel)
    if existing is not None:
        first, last = existing
        block = marked_block(
            slug, shown.body, indent_of(old[first]), eol_of(old[first]), shown.jsx
        )
        edits.append((first, last - first, 0, block))
        replaced = carried
    elif args.replace is not None:
        first, last = parse_replace(args.replace, len(old), rel)
        block = marked_block(
            slug,
            shown.body,
            indent_of(old[first - 1]),
            eol_of(old[first - 1]),
            shown.jsx,
        )
        edits.append((first - 1, last - first + 1, 0, block))
        replaced = "".join(old[first - 1 : last])
    elif args.insert_after is not None:
        n = args.insert_after
        if not 1 <= n <= len(old):
            raise Refusal(f"{rel}: line {n} is outside the file ({len(old)} lines)")
        if not old[n - 1].endswith("\n"):
            raise Refusal(f"{rel}: line {n} has no line ending; choose an earlier line")
        block = marked_block(
            slug, shown.body, indent_of(old[n - 1]), eol_of(old[n - 1]), shown.jsx
        )
        edits.append((n, 0, 0, block))
    else:
        raise Refusal(
            "plan needs --insert-after or --replace for a file with no block yet", 2
        )
    if shown.needs_import and (edit := import_edit(old, slug, rel)) is not None:
        edits.append(edit)
    for a in edits:
        for b in edits:
            if a is not b and a[0] < b[0] < a[0] + a[1]:
                raise Refusal(
                    f"{rel}: the import line would fall inside the replaced lines"
                )
    return Change(rel, data, old, apply_edits(old, edits), replaced)


def head_change(root: Path, slug: str, head: list[str]) -> Change:
    rel = "index.html"
    _, data = read_target(root, rel)
    old = lines_of(data.decode("utf-8"))
    existing = block_range(old, slug, rel)
    if existing is not None:
        first, last = existing
        block = marked_block(
            slug, "\n".join(head), indent_of(old[first]), eol_of(old[first]), False
        )
        return Change(rel, data, old, old[:first] + block + old[last:])
    closing = [i for i, ln in enumerate(old) if ln.strip().lower() == "</head>"]
    if len(closing) != 1:
        raise Refusal(f"{rel}: needs one </head> on a line of its own")
    at = closing[0]
    block = marked_block(
        slug, "\n".join(head), indent_of(old[at]) + "  ", eol_of(old[at]), False
    )
    return Change(rel, data, old, old[:at] + block + old[at:])


def unified(rel: str, old: list[str], new: list[str]) -> str:
    out = difflib.unified_diff(old, new, f"a/{rel}", f"b/{rel}")
    return "".join(
        ln if ln.endswith("\n") else ln + "\n\\ No newline at end of file\n"
        for ln in out
    )


def read_applied(run: Path) -> dict[str, Any]:
    """What the last apply recorded in the run: copy hashes and replaced lines."""
    try:
        data = json.loads((run / APPLIED).read_text(encoding="utf-8"))
        if (
            isinstance(data["copies"], dict)
            and isinstance(data["replaced"], dict)
            and isinstance(data["dirs"], list)
        ):
            found: dict[str, Any] = data
            return found
    except FileNotFoundError:
        return {"copies": {}, "replaced": {}, "dirs": []}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise Refusal(f"{run / APPLIED}: is damaged; unwire by hand", 3)


def marked_files(root: Path, slug: str, first: str) -> list[str]:
    """first, then every other page file under root that carries slug's markers."""
    found = [first]
    needle = re.compile(rf"brag-plus:(?:start run={re.escape(slug)} |import run=)")
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in detect_site.SKIP_DIRS)
        for name in sorted(names):
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            if path.suffix not in HTML_TARGETS + JSX_FILES or rel in found:
                continue
            if path.is_symlink() or path.stat().st_size > MAX_BYTES:
                continue
            if needle.search(path.read_bytes().decode("utf-8", "replace")):
                found.append(rel)
    return found


def unwire_changes(
    root: Path, slug: str, wiring: dict[str, Any], applied: dict[str, Any]
) -> list[Change]:
    changes = []
    for rel in marked_files(root, slug, wiring["target"]):
        if rel == wiring["target"] and not os.path.lexists(root / rel):
            continue  # the page was removed by hand; the media is still cleaned up
        _, data = read_target(root, rel)
        old = lines_of(data.decode("utf-8"))
        edits: list[tuple[int, int, int, list[str]]] = []
        if (existing := block_range(old, slug, rel)) is not None:
            first, last = existing
            back = lines_of(applied["replaced"].get(rel, ""))
            edits.append((first, last - first, 0, back))
        mark = import_mark(slug)
        edits += [(i, 1, 1, []) for i, ln in enumerate(old) if mark.search(ln)]
        if edits:
            changes.append(Change(rel, data, old, apply_edits(old, edits)))
    return changes


def check_delete(root: Path, rel: str, slug: str) -> Path:
    """The media file a plan may delete: root/.../brag/<slug>/<name>, never a link."""
    parts = Path(rel).parts
    if rel.startswith("/") or ".." in parts or parts[-3:-1] != ("brag", slug):
        raise Refusal(f"{rel}: is not a file brag-plus copied for {slug}")
    path = root / rel
    if not NAME.fullmatch(path.name) or not inside(path, root):
        raise Refusal(f"{rel}: is not a file brag-plus copied for {slug}")
    return path


def unwire_deletes(
    root: Path, slug: str, wiring: dict[str, Any], applied: dict[str, Any]
) -> tuple[list[dict[str, str]], list[str]]:
    deletes: list[dict[str, str]] = []
    notes: list[str] = []
    for rel in wiring["copied"]:
        path = check_delete(root, rel, slug)
        if not os.path.lexists(path):
            continue
        digest = sha256_bytes(path.read_bytes()) if path.is_file() else ""
        if not path.is_symlink() and digest == applied["copies"].get(rel):
            deletes.append({"path": rel, "sha256": digest})
        else:
            notes.append(f"kept: {rel} (not the file that was copied)")
    return deletes, notes


def save_plan(
    run: Path, plan: dict[str, Any], changes: list[Change], notes: list[str]
) -> int:
    news = ["".join(c.new).encode("utf-8") for c in changes]
    plan["files"] = [
        {
            "path": c.rel,
            "base_sha256": sha256_bytes(c.data),
            "new": f"new-{n}.txt",
            "replaced": c.replaced,
        }
        for n, c in enumerate(changes, 1)
    ]
    plan["plan_id"] = plan_id(plan, news)
    diff = "".join(unified(c.rel, c.old, c.new) for c in changes)
    wire = run / "wire"
    if wire.is_symlink() or wire.is_file():
        raise Refusal(f"{wire}: is not a folder")
    shutil.rmtree(wire, ignore_errors=True)
    wire.mkdir()
    for n, blob in enumerate(news, 1):
        (wire / f"new-{n}.txt").write_bytes(blob)
    (wire / "plan.diff").write_text(diff, encoding="utf-8")
    (wire / "plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    print(diff, end="")
    for item in plan["copies"]:
        print(f"copy: {item['src']} -> {item['dest']}")
    for item in plan["deletes"]:
        print(f"delete: {item['path']}")
    for rel in plan["rmdirs"]:
        print(f"remove if empty: {rel}")
    for note in notes:
        print(note)
    print(f"plan_id: {plan['plan_id']}")
    return 0


def plan_unwire(run: Path, root: Path, doc: dict[str, Any]) -> int:
    wiring = doc["wiring"]
    if wiring is None:
        raise Refusal("this run has no wiring recorded; there is nothing to unwire")
    slug: str = doc["slug"]
    applied = read_applied(run)
    changes = unwire_changes(root, slug, wiring, applied)
    deletes, notes = unwire_deletes(root, slug, wiring, applied)
    plan: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "slug": slug,
        "source": "unwire",
        "shape": None,
        "unwire": True,
        "copies": [],
        "deletes": deletes,
        "rmdirs": sorted(applied["dirs"], key=lambda d: (-d.count("/"), d)),
    }
    return save_plan(run, plan, changes, notes)


def cmd_plan(args: argparse.Namespace) -> int:
    root, run = args.root, args.run
    try:
        doc = manifest.read_doc(run)
    except (FileNotFoundError, manifest.ManifestError) as exc:
        raise Refusal(f"cannot read run.json: {exc}", 3) from exc
    if args.unwire:
        return plan_unwire(run, root, doc)
    slug: str = doc["slug"]
    wiring = doc["wiring"]
    if wiring is not None and wiring["target"] != args.target:
        raise Refusal(
            f"this run is already wired into {wiring['target']}; "
            "run plan --unwire and apply it before wiring somewhere else"
        )
    found = detect_site.detect(root)
    static_dir = found["static_dir"]
    if static_dir is None:
        raise Refusal(
            "no static folder found in the project; nothing to copy media into"
        )
    prefix = (found["base_path"] or "/").rstrip("/") + f"/brag/{slug}/"
    if not PREFIX.fullmatch(prefix):
        raise Refusal(
            f"the site's base path {found['base_path']!r} is not a plain path"
        )
    applied = read_applied(run)
    try:
        build = single_source if args.source == "single" else series_source
        source = build(run, doc, args.shape, prefix)
        check_target_type(args.target, source.snippet)
        shown = render(source, args.target, found["framework"])
        carried = applied["replaced"].get(args.target)
        changes = [target_change(root, args, slug, shown, carried)]
        if shown.head is not None:
            changes.append(head_change(root, slug, shown.head))
    except Refusal as exc:
        if args.target in str(exc):
            raise
        raise Refusal(f"{args.target}: {exc}", exc.code) from exc

    copies = []
    for rel, name in source.copies:
        dest = (Path(static_dir) / "brag" / slug / name).as_posix()
        copies.append(
            {"src": rel, "dest": dest, "sha256": sha256_bytes((run / rel).read_bytes())}
        )
    plan: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "slug": slug,
        "source": args.source,
        "shape": args.shape,
        "unwire": False,
        "copies": copies,
        "deletes": [],
        "rmdirs": [],
    }
    return save_plan(run, plan, changes, [])


def plan_id(plan: dict[str, Any], news: list[bytes]) -> str:
    digest = hashlib.sha256(
        canonical({k: v for k, v in plan.items() if k != "plan_id"}).encode("utf-8")
    )
    for blob in news:
        digest.update(blob)
    return digest.hexdigest()


def load_plan(run: Path, wanted: str) -> tuple[dict[str, Any], list[bytes]]:
    wire = run / "wire"
    try:
        plan: dict[str, Any] = json.loads(
            (wire / "plan.json").read_text(encoding="utf-8")
        )
        news = [(wire / f["new"]).read_bytes() for f in plan["files"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Refusal(f"no usable plan in {wire}: {exc!r}", 3) from exc
    if plan_id(plan, news) != plan.get("plan_id") or plan["plan_id"] != wanted:
        raise Refusal("the plan id does not match the plan on disk; nothing written")
    return plan, news


def write_atomic(path: Path, data: bytes) -> None:
    mode = path.stat().st_mode & 0o7777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def check_copy(
    root: Path, run: Path, item: dict[str, Any], static_dir: str, slug: str
) -> bool:
    """True when the copy still has to be written; refusals come before any write."""
    dest = root / item["dest"]
    wanted = Path(static_dir) / "brag" / slug / dest.name
    if item["dest"] != wanted.as_posix() or not NAME.fullmatch(dest.name):
        raise Refusal(f"{item['dest']}: not under {static_dir}/brag/{slug}/")
    # inside() resolves links on both sides, so a static folder that is itself a link
    # to somewhere else would pass the second test; the project root is the real bound.
    if not inside(dest, root) or not inside(dest, root / static_dir):
        raise Refusal(f"{item['dest']}: resolves outside the project")
    source = run / item["src"]
    if not inside(source, run) or sha256_bytes(source.read_bytes()) != item["sha256"]:
        raise Refusal(f"{item['src']}: missing or changed since the plan was made")
    if dest.is_symlink():
        raise Refusal(f"{item['dest']}: is a symlink")
    if dest.exists():
        if not dest.is_file() or sha256_bytes(dest.read_bytes()) != item["sha256"]:
            raise Refusal(
                f"{item['dest']}: exists with different content; not overwritten"
            )
        return False
    return True


def write_applied(run: Path, data: bytes | None) -> None:
    if data is None:
        (run / APPLIED).unlink(missing_ok=True)
    else:
        write_atomic(run / APPLIED, data)


def cmd_apply(args: argparse.Namespace) -> int:
    root, run = args.root, args.run
    plan, news = load_plan(run, args.plan_id)
    try:
        doc = manifest.read_doc(run)
    except (FileNotFoundError, manifest.ManifestError) as exc:
        raise Refusal(f"cannot read run.json: {exc}", 3) from exc
    slug: str = doc["slug"]
    if plan["slug"] != slug:
        raise Refusal("the plan belongs to a different run")
    unwire: bool = plan["unwire"]
    static_dir = detect_site.detect(root)["static_dir"]
    if static_dir is None and not unwire:
        raise Refusal("no static folder found in the project")

    for entry in plan["files"]:
        _, data = read_target(root, entry["path"])
        if sha256_bytes(data) != entry["base_sha256"]:
            raise Refusal(
                f"{entry['path']}: changed since the plan was made; plan again"
            )
    pending = [c for c in plan["copies"] if check_copy(root, run, c, static_dir, slug)]
    doomed: list[tuple[Path, bytes]] = []
    for item in plan["deletes"]:
        path = check_delete(root, item["path"], slug)
        blob = path.read_bytes() if path.is_file() and not path.is_symlink() else b""
        if sha256_bytes(blob) != item["sha256"]:
            raise Refusal(
                f"{item['path']}: changed since the plan was made; plan again"
            )
        doomed.append((path, blob))
    allowed = {
        p.as_posix()
        for rel in (doc["wiring"] or {"copied": []})["copied"]
        for p in Path(rel).parents
    }
    for rel in plan["rmdirs"]:
        if rel not in allowed or not inside(root / rel, root):
            raise Refusal(f"{rel}: is not a folder brag-plus created for {slug}")

    applied = read_applied(run)
    applied_before = (run / APPLIED).read_bytes() if (run / APPLIED).exists() else None
    originals: dict[Path, bytes] = {}
    created: list[Path] = []
    new_dirs: list[str] = []
    removed: list[tuple[Path, bytes]] = []
    removed_dirs: list[Path] = []
    try:
        for item in pending:
            dest = root / item["dest"]
            missing = [
                p
                for p in reversed(dest.parents)
                if not p.exists() and root in p.parents
            ]
            for folder in missing:
                folder.mkdir()
                created.append(folder)
                new_dirs.append(folder.relative_to(root).as_posix())
            dest.write_bytes((run / item["src"]).read_bytes())
            created.append(dest)
        for entry, blob in zip(plan["files"], news, strict=True):
            path = root / entry["path"]
            before = path.read_bytes()
            write_atomic(path, blob)
            originals[path] = before
        for path, blob in doomed:
            path.unlink()
            removed.append((path, blob))
        for rel in plan["rmdirs"]:
            try:
                (root / rel).rmdir()
            except OSError:
                continue  # not empty: something else lives there
            removed_dirs.append(root / rel)
        if unwire:
            doc["wiring"] = None
            write_applied(run, None)
        else:
            first = plan["files"][0]
            copies = {
                **applied["copies"],
                **{c["dest"]: c["sha256"] for c in plan["copies"]},
            }
            replaced = dict(applied["replaced"])
            replaced.update(
                {
                    f["path"]: f["replaced"]
                    for f in plan["files"]
                    if f["replaced"] is not None
                }
            )
            dirs = sorted({*applied["dirs"], *new_dirs})
            record = {"copies": copies, "replaced": replaced, "dirs": dirs}
            write_applied(
                run, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
            )
            doc["wiring"] = {
                "target": first["path"],
                "plan_id": plan["plan_id"],
                "base_sha256": first["base_sha256"],
                "applied_sha256": sha256_bytes(news[0]),
                "copied": sorted(copies),
            }
        manifest.write_doc(run, doc)
    except BaseException as exc:  # a cancel or a bug must not leave a half-wired repo
        problems = undo(run, originals, created, removed, removed_dirs, applied_before)
        if not isinstance(exc, Exception):
            print("wire_hero: interrupted; every change was undone", file=sys.stderr)
            raise
        raise Refusal(
            f"apply failed ({exc!r}); every change was undone"
            + "".join(f"; could not restore {p}" for p in problems)
        ) from exc
    for entry in plan["files"]:
        print(f"changed: {entry['path']}")
    for item in plan["copies"]:
        print(f"copied: {item['dest']}")
    for item in plan["deletes"]:
        print(f"deleted: {item['path']}")
    for folder in removed_dirs:
        print(f"removed folder: {folder.relative_to(root).as_posix()}")
    print("nothing was committed; review the change with git diff")
    return 0


def discard(path: Path) -> None:
    if path.is_dir():
        path.rmdir()
    else:
        path.unlink(missing_ok=True)


def undo(
    run: Path,
    originals: dict[Path, bytes],
    created: list[Path],
    removed: list[tuple[Path, bytes]],
    removed_dirs: list[Path],
    applied_before: bytes | None,
) -> list[Path]:
    """Put every file back as it was; returns the paths that could not be restored."""
    failed: list[Path] = []
    steps: list[tuple[Path, Callable[[], object]]] = []
    for path, blob in originals.items():
        steps.append((path, partial(write_atomic, path, blob)))
    for path in reversed(created):
        steps.append((path, partial(discard, path)))
    for folder in reversed(removed_dirs):
        steps.append((folder, partial(folder.mkdir, exist_ok=True)))
    for path, blob in removed:
        steps.append((path, partial(path.write_bytes, blob)))
    steps.append((run / APPLIED, partial(write_applied, run, applied_before)))
    for path, step in steps:
        try:
            step()
        except OSError:
            failed.append(path)
    return failed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser(
        "plan", help="write RUN/wire/ and print the diff; repo untouched"
    )
    p.add_argument("--run", type=abs_dir, required=True)
    p.add_argument("--root", type=abs_dir, required=True)
    p.add_argument("--target", help="file to edit, relative to --root")
    p.add_argument("--shape", choices=("16:9", "9:16", "1:1"))
    p.add_argument("--source", choices=("single", "series"))
    p.add_argument(
        "--unwire", action="store_true", help="plan the removal of an applied wiring"
    )
    where = p.add_mutually_exclusive_group()
    where.add_argument("--insert-after", type=int, metavar="N")
    where.add_argument("--replace", metavar="N:M")
    a = sub.add_parser("apply", help="apply the plan the user saw")
    a.add_argument("--run", type=abs_dir, required=True)
    a.add_argument("--root", type=abs_dir, required=True)
    a.add_argument("--plan-id", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "plan" and not args.unwire:
        if not (args.target and args.shape and args.source):
            parser.error("plan needs --target, --shape and --source (or --unwire)")
    try:
        return cmd_plan(args) if args.command == "plan" else cmd_apply(args)
    except Refusal as exc:
        print(f"wire_hero: {exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
