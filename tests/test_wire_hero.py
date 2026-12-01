"""Tests for wire_hero.py: every case copies a fixture site into a temp folder."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import string
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills" / "brag-plus"
SITES = HERE / "fixtures" / "sites"


def load(name: str) -> ModuleType:
    path = SKILL / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_for_wire_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wire = load("wire_hero")
manifest = load("manifest")
detect_site = load("detect_site")

MEDIA = {
    "tidy.mp4": b"mp4 bytes",
    "tidy.poster.webp": b"webp bytes",
    "tidy.poster.jpg": b"jpg bytes",
    "tidy.vtt": b"WEBVTT\n",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree(folder: Path) -> dict[str, str]:
    """Every file under folder (and every folder) with its hash."""
    return {
        str(p.relative_to(folder)): sha(p.read_bytes()) if p.is_file() else "dir"
        for p in sorted(folder.rglob("*"))
    }


def cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = wire.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def base_doc() -> dict[str, object]:
    return {
        "schema_version": 3,
        "slug": "tidy",
        "created": "2026-01-01",
        "interview": None,
        "resolved": None,
        "elevenlabs": None,
        "series_clip": None,
        "wiring": None,
        "leaks": [],
        "stages": [],
    }


def deliver_single(
    run: Path, base: str = "tidy", media: dict[str, bytes] = MEDIA
) -> None:
    """A delivered single video: deliver json, embed snippet, media, stage record."""
    deliver = run / "deliver"
    deliver.mkdir(exist_ok=True)
    names = {
        f"{base}{suffix}": data
        for suffix, data in zip(
            (".mp4", ".poster.webp", ".poster.jpg", ".vtt"), media.values(), strict=True
        )
    }
    template = string.Template(
        (SKILL / "assets" / "embed.template.html").read_text(encoding="utf-8")
    )
    embed = template.substitute(
        poster=f"{base}.poster.webp",
        poster_jpg=f"{base}.poster.jpg",
        video=f"{base}.mp4",
        captions=f"{base}.vtt",
        credit="Music: Example Artist (CC BY 4.0) &amp; friends",
        width=1920,
        height=1080,
    )
    names[f"{base}.embed.html"] = embed.encode()
    files = {}
    for name, data in names.items():
        (deliver / name).write_bytes(data)
        files[name] = {"name": name, "sha256": sha(data), "bytes": len(data)}
    (deliver / f"{base}.json").write_text(
        json.dumps({"schema_version": 2, "base": base, "shape": "16:9", "files": files})
    )
    code = manifest.main(
        [
            "stage",
            *("--run", str(run)),
            *("--name", "deliver"),
            *("--status", "done"),
            *("--shape", "16:9"),
            *("--artifact", f"deliver/{base}.json"),
            *("--artifact", f"deliver/{base}.mp4"),
        ]
    )
    if code != 0:
        raise RuntimeError(f"manifest.py stage exited {code}")


class WireCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "site"
        self.run_dir = base / "run"
        self.run_dir.mkdir()
        manifest.write_doc(self.run_dir, base_doc())

    def use_site(self, name: str) -> None:
        shutil.copytree(SITES / name, self.root)

    def plan_args(self, target: str = "index.html", line: int = 14) -> list[str]:
        return [
            "plan",
            *("--run", str(self.run_dir)),
            *("--root", str(self.root)),
            *("--target", target),
            *("--shape", "16:9"),
            *("--source", "single"),
            *("--insert-after", str(line)),
        ]

    def apply_args(self, plan_id: str) -> list[str]:
        return [
            "apply",
            *("--run", str(self.run_dir)),
            *("--root", str(self.root)),
            *("--plan-id", plan_id),
        ]

    def plan(self, target: str = "index.html", line: int = 14) -> str:
        code, out, err = cli(*self.plan_args(target, line))
        self.assertEqual((code, err), (0, ""), out)
        return out.rsplit("plan_id: ", 1)[1].strip()

    def wiring(self) -> dict[str, object] | None:
        found: dict[str, object] | None = manifest.read_doc(self.run_dir)["wiring"]
        return found


class StaticSiteTracer(WireCase):
    def setUp(self) -> None:
        super().setUp()
        self.use_site("static")
        deliver_single(self.run_dir)

    def test_detect_points_at_the_hero(self) -> None:
        found = detect_site.detect(self.root)
        top = found["candidates"][0]
        self.assertEqual((top["file"], top["line"]), ("index.html", 12))
        self.assertEqual(found["static_dir"], ".")

    def test_plan_leaves_the_repo_untouched_and_shows_the_markup(self) -> None:
        before = tree(self.root)
        plan_id = self.plan()
        self.assertEqual(tree(self.root), before)
        diff = (self.run_dir / "wire" / "plan.diff").read_text()
        self.assertIn("<!-- brag-plus:start run=tidy -->", diff)
        self.assertIn("<!-- brag-plus:end run=tidy -->", diff)
        self.assertIn("/brag/tidy/tidy.mp4", diff)
        self.assertEqual(len(plan_id), 64)

    def test_apply_wires_the_page_and_copies_the_media(self) -> None:
        plan_id = self.plan()
        code, out, err = cli(*self.apply_args(plan_id))
        self.assertEqual((code, err), (0, ""), out)
        page = (self.root / "index.html").read_text()
        self.assertEqual(page.count("brag-plus:start run=tidy"), 1)
        self.assertIn('<source src="/brag/tidy/tidy.mp4" type="video/mp4">', page)
        for name, data in MEDIA.items():
            copy = self.root / "brag" / "tidy" / name
            self.assertEqual(sha(copy.read_bytes()), sha(data))
        wiring = self.wiring()
        assert wiring is not None
        self.assertEqual(wiring["target"], "index.html")
        self.assertEqual(wiring["plan_id"], plan_id)
        self.assertEqual(
            wiring["applied_sha256"], sha((self.root / "index.html").read_bytes())
        )

    def test_a_wrong_plan_id_changes_nothing(self) -> None:
        self.plan()
        before = tree(self.root)
        code, _, err = cli(*self.apply_args("0" * 64))
        self.assertEqual(code, 1)
        self.assertIn("plan id", err)
        self.assertEqual(tree(self.root), before)
        self.assertIsNone(self.wiring())

    def test_a_file_edited_after_planning_changes_nothing(self) -> None:
        plan_id = self.plan()
        page = self.root / "index.html"
        page.write_text(page.read_text() + "<!-- edited -->\n")
        before = tree(self.root)
        code, _, err = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 1)
        self.assertIn("changed since the plan", err)
        self.assertEqual(tree(self.root), before)

    def test_a_tampered_plan_changes_nothing(self) -> None:
        plan_id = self.plan()
        (self.run_dir / "wire" / "new-1.txt").write_text("<html>tampered</html>\n")
        before = tree(self.root)
        code, _, _ = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 1)
        self.assertEqual(tree(self.root), before)


SERIES_SKIP = ("series.html", "preview.html", "README.txt")


def deliver_series(run: Path) -> dict[str, object]:
    """The hand-written series folder fixture, with a byte file for every entry."""
    fixture = HERE / "fixtures" / "series-deliver" / "series.json"
    folder = run / "deliver" / "series-16x9"
    folder.mkdir(parents=True)
    shutil.copy(fixture, folder / "series.json")
    doc: dict[str, object] = json.loads(fixture.read_text())
    files = doc["files"]
    assert isinstance(files, dict)
    for name in files:
        (folder / name).write_bytes(f"{name} bytes".encode())
    code = manifest.main(
        [
            "stage",
            *("--run", str(run)),
            *("--name", "player"),
            *("--status", "done"),
            *("--shape", "16:9"),
            *("--artifact", "deliver/series-16x9/series.json"),
        ]
    )
    if code != 0:
        raise RuntimeError(f"manifest.py stage exited {code}")
    return doc


class FrameworkWiring(WireCase):
    def series_plan(self, target: str, line: int) -> list[str]:
        args = self.plan_args(target, line)
        args[args.index("single")] = "series"
        return args

    def test_single_video_in_jsx_gets_the_jsx_form(self) -> None:
        self.use_site("vite")
        deliver_single(self.run_dir)
        self.plan("src/App.tsx", 8)
        diff = (self.run_dir / "wire" / "plan.diff").read_text()
        block = diff.split("brag-plus:start", 1)[1].split("brag-plus:end", 1)[0]
        for wanted in ("className=", "playsInline", "srcLang=", "{/*"):
            self.assertIn(wanted, block)
        self.assertIn('<source src="/brag/tidy/tidy.mp4" type="video/mp4" />', block)
        for unwanted in ("class=", "playsinline", "srclang", "<!--"):
            self.assertNotIn(unwanted, block)
        self.assertIn("{/* brag-plus:start run=tidy */}", diff)

    def test_series_into_next_uses_next_script_and_one_import(self) -> None:
        self.use_site("next")
        deliver_series(self.run_dir)
        code, out, err = cli(*self.series_plan("app/page.tsx", 8))
        self.assertEqual((code, err), (0, ""), out)
        plan_id = out.rsplit("plan_id: ", 1)[1].strip()
        self.assertEqual(cli(*self.apply_args(plan_id))[0], 0)
        page = (self.root / "app" / "page.tsx").read_text()
        self.assertIn(
            '<Script src="/brag/tidy/player.js" strategy="afterInteractive" />', page
        )
        self.assertIn("dangerouslySetInnerHTML={{ __html:", page)
        self.assertIn('<link rel="stylesheet" href="/brag/tidy/player.css" />', page)
        self.assertIn("tabIndex={0}", page)
        self.assertIn("tabIndex={-1}", page)
        self.assertNotIn('tabIndex="', page)
        self.assertEqual(page.count("brag-plus:import run=tidy"), 1)
        lines = page.split("\n")
        imports = [i for i, ln in enumerate(lines) if ln.startswith("import ")]
        self.assertEqual(
            lines[imports[-1]],
            'import Script from "next/script"; // brag-plus:import run=tidy',
        )
        self.assertEqual(lines[imports[-2]], 'import styles from "./page.module.css";')
        self.assertNotIn("__BRAG_BASE__", page)
        self.assertNotIn("class=", page)

    def test_the_clip_list_survives_the_jsx_string_literal(self) -> None:
        self.use_site("next")
        deliver_series(self.run_dir)
        cli(*self.series_plan("app/page.tsx", 8))
        page = (self.run_dir / "wire" / "new-1.txt").read_text()
        line = next(ln for ln in page.split("\n") if "dangerouslySetInnerHTML" in ln)
        literal = line.split("__html: ", 1)[1].rsplit(" }}", 1)[0]
        clips = json.loads(json.loads(literal))
        self.assertEqual(clips["one"]["title"], "Drag & drop")
        self.assertEqual(clips["one"]["src"], "/brag/tidy/tidy-one.mp4")

    def test_series_into_vite_wires_the_component_and_the_html_shell(self) -> None:
        self.use_site("vite")
        deliver_series(self.run_dir)
        self.assertEqual(cli(*self.series_plan("src/App.tsx", 8))[0], 0)
        plan = json.loads((self.run_dir / "wire" / "plan.json").read_text())
        self.assertEqual(
            [f["path"] for f in plan["files"]], ["src/App.tsx", "index.html"]
        )
        diff = (self.run_dir / "wire" / "plan.diff").read_text()
        self.assertIn("+++ b/index.html", diff)
        self.assertIn('<script src="/brag/tidy/player.js" defer></script>', diff)
        self.assertIn('<link rel="stylesheet" href="/brag/tidy/player.css">', diff)
        app = (self.run_dir / "wire" / "new-1.txt").read_text()
        self.assertNotIn("player.js", app)
        self.assertNotIn("<Script", app)
        self.assertIn("data-bp-series", app)

    def test_series_into_astro_marks_both_scripts_inline_under_the_base_path(
        self,
    ) -> None:
        self.use_site("astro")
        deliver_series(self.run_dir)
        self.assertEqual(cli(*self.series_plan("src/pages/index.astro", 9))[0], 0)
        page = (self.run_dir / "wire" / "new-1.txt").read_text()
        self.assertEqual(page.count("<script is:inline "), 2)
        self.assertNotIn("<script src", page)
        self.assertIn('href="/docs/brag/tidy/player.css"', page)
        self.assertIn('<script is:inline src="/docs/brag/tidy/player.js" defer>', page)
        plan = json.loads((self.run_dir / "wire" / "plan.json").read_text())
        self.assertTrue(
            all(c["dest"].startswith("public/brag/tidy/") for c in plan["copies"])
        )

    def test_series_into_a_plain_page_is_the_fragment_as_is(self) -> None:
        self.use_site("static")
        deliver_series(self.run_dir)
        self.assertEqual(cli(*self.series_plan("index.html", 14))[0], 0)
        page = (self.run_dir / "wire" / "new-1.txt").read_text()
        self.assertIn('<script src="/brag/tidy/player.js" defer></script>', page)
        self.assertIn("data-bp-series", page)
        self.assertNotIn("is:inline", page)

    def test_series_copies_leave_out_the_page_files_and_check_every_hash(self) -> None:
        self.use_site("static")
        doc = deliver_series(self.run_dir)
        self.assertEqual(cli(*self.series_plan("index.html", 14))[0], 0)
        plan = json.loads((self.run_dir / "wire" / "plan.json").read_text())
        names = {Path(c["dest"]).name for c in plan["copies"]}
        files = doc["files"]
        assert isinstance(files, dict)
        self.assertEqual(names, set(files) - set(SERIES_SKIP))
        (self.run_dir / "deliver" / "series-16x9" / "tidy-one.vtt").write_text(
            "changed"
        )
        code, _, err = cli(*self.series_plan("index.html", 14))
        self.assertEqual(code, 1)
        self.assertIn("tidy-one.vtt", err)

    def test_fixture_matches_the_series_folder_series_py_really_makes(self) -> None:
        for tool in ("ffmpeg", "cwebp"):
            if shutil.which(tool) is None:
                self.skipTest(f"{tool} not installed")
        spec = importlib.util.spec_from_file_location(
            "series_fixture", HERE / "series_fixture.py"
        )
        assert spec is not None and spec.loader is not None
        fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture)
        with tempfile.TemporaryDirectory() as tmp:
            parent = fixture.build(Path(tmp))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    fixture.series.main(
                        [
                            "player",
                            "--skill",
                            str(SKILL),
                            "--run",
                            str(parent),
                            "--shape",
                            "16:9",
                        ]
                    ),
                    0,
                )
            real = json.loads(
                (parent / "deliver" / "series-16x9" / "series.json").read_text()
            )
            code = manifest.main(
                [
                    "stage",
                    *("--run", str(parent)),
                    *("--name", "player"),
                    *("--status", "done"),
                    *("--shape", "16:9"),
                    *("--artifact", "deliver/series-16x9/series.json"),
                ]
            )
            self.assertEqual(code, 0)
            hand = json.loads(
                (HERE / "fixtures" / "series-deliver" / "series.json").read_text()
            )
            self.assertEqual(set(real), set(hand))
            self.assertEqual(set(real["clips"][0]), set(hand["clips"][0]))
            self.assertEqual(
                set(real["clips"][0]["files"]), set(hand["clips"][0]["files"])
            )
            self.assertEqual(
                set(real["files"]) - set(hand["files"]),
                {
                    "demo-one.mp4",
                    "demo-one.poster.jpg",
                    "demo-one.poster.webp",
                    "demo-one.vtt",
                    "demo-two.mp4",
                    "demo-two.poster.jpg",
                    "demo-two.poster.webp",
                    "demo-two.vtt",
                },
            )
            site = Path(tmp) / "site"
            shutil.copytree(SITES / "static", site)
            args = [
                "plan",
                *("--run", str(parent)),
                *("--root", str(site)),
                *("--target", "index.html"),
                *("--shape", "16:9"),
                *("--source", "series"),
                *("--insert-after", "14"),
            ]
            code, out, err = cli(*args)
            self.assertEqual((code, err), (0, ""), out)
            self.assertIn("/brag/demo/demo-one.mp4", out)


class Refusals(WireCase):
    def setUp(self) -> None:
        super().setUp()
        self.use_site("static")
        deliver_single(self.run_dir)

    def refused(self, target: str, text: str, code: int = 1) -> None:
        before = tree(self.root)
        got, _, err = cli(*self.plan_args(target, 14))
        self.assertEqual(got, code, err)
        self.assertIn(text, err)
        self.assertIn(target, err)
        self.assertEqual(tree(self.root), before)
        self.assertFalse((self.run_dir / "wire").exists())

    def test_a_symlink_target(self) -> None:
        (self.root / "link.html").symlink_to(self.root / "index.html")
        self.refused("link.html", "symlink")

    def test_a_symlink_folder_that_points_outside_the_project(self) -> None:
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "page.html").write_text("<h1>x</h1>\n" * 20)
        (self.root / "sub").symlink_to(outside)
        self.refused("sub/page.html", "outside")

    def test_a_static_folder_linked_outside_the_project_gets_no_media(self) -> None:
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (self.root / "public").symlink_to(outside)
        plan_id = self.plan()
        before = tree(self.root)
        code, _, err = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 1)
        self.assertIn("outside the project", err)
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertEqual(tree(self.root), before)

    def test_a_base_path_that_is_not_a_plain_path_is_refused_at_plan(self) -> None:
        hostile = dict(wire.detect_site.detect(self.root))
        hostile["base_path"] = "/</script><img src=x>/"
        with mock.patch.object(wire.detect_site, "detect", return_value=hostile):
            code, _, err = cli(*self.plan_args("index.html", 14))
        self.assertEqual(code, 1)
        self.assertIn("not a plain path", err)
        self.assertFalse((self.run_dir / "wire").exists())

    def test_a_binary_file(self) -> None:
        (self.root / "bin.html").write_bytes(b"<h1>\x00</h1>\n" * 20)
        self.refused("bin.html", "binary")

    def test_a_file_over_one_megabyte(self) -> None:
        (self.root / "big.html").write_text("<p>x</p>\n" * 120000)
        self.refused("big.html", "1 MB")

    def test_a_target_that_leaves_the_project_through_dot_dot(self) -> None:
        (Path(self.tmp.name) / "page.html").write_text("<h1>x</h1>\n" * 20)
        self.refused("../page.html", "inside the project")

    def test_markdown_is_not_wired_and_the_snippet_path_is_printed(self) -> None:
        (self.root / "page.md").write_text("# x\n" * 20)
        self.refused("page.md", "tidy.embed.html")

    def test_a_missing_deliver_record(self) -> None:
        manifest.write_doc(self.run_dir, base_doc())
        self.refused("index.html", "deliver", 3)

    def test_a_missing_player_record(self) -> None:
        args = self.plan_args("index.html", 14)
        args[args.index("single")] = "series"
        before = tree(self.root)
        code, _, err = cli(*args)
        self.assertEqual((code, tree(self.root)), (3, before))
        self.assertIn("player", err)

    def test_a_target_swapped_for_a_symlink_after_planning_is_refused_at_apply(
        self,
    ) -> None:
        plan_id = self.plan()
        page = self.root / "index.html"
        elsewhere = Path(self.tmp.name) / "elsewhere.html"
        shutil.copy(page, elsewhere)
        page.unlink()
        page.symlink_to(elsewhere)
        code, _, err = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 1)
        self.assertIn("symlink", err)
        self.assertFalse((self.root / "brag").exists())

    def test_apply_never_runs_git_so_a_hostile_repo_config_stays_inert(self) -> None:
        git = shutil.which("git")
        if git is None:
            self.skipTest("git not installed")
        marker = Path(self.tmp.name) / "ran"
        hook = Path(self.tmp.name) / "hook.sh"
        hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        hook.chmod(0o755)
        subprocess.run([git, "-C", str(self.root), "init", "-q"], check=True)
        subprocess.run(
            [git, "-C", str(self.root), "config", "core.fsmonitor", str(hook)],
            check=True,
        )
        plan_id = self.plan()
        code, _, _ = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 0)
        self.assertFalse(marker.exists())
        self.assertIn("brag-plus:start", (self.root / "index.html").read_text())

    def test_the_jsx_converter_refuses_markup_it_did_not_generate(self) -> None:
        for bad in (
            '<div onclick="x()">a</div>',
            "<video autoplay></video>",
            "<p>{value}</p>",
            "<iframe></iframe>",
            "<style>p{}</style>",
            '<script src="x.js"></script>',
            "<p>a</p><!-- a */ b -->",
        ):
            with self.subTest(bad=bad), self.assertRaises(wire.Refusal):
                wire.to_jsx(bad)


class Reversible(WireCase):
    def unwire_args(self) -> list[str]:
        return [
            "plan",
            *("--run", str(self.run_dir)),
            *("--root", str(self.root)),
            "--unwire",
        ]

    def apply_plan(self, args: list[str]) -> str:
        code, out, err = cli(*args)
        self.assertEqual(code, 0, err)
        plan_id = out.rsplit("plan_id: ", 1)[1].strip()
        code, _, err = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 0, err)
        return out

    def series_args(self, target: str, line: int) -> list[str]:
        args = self.plan_args(target, line)
        args[args.index("single")] = "series"
        return args

    def test_wiring_again_replaces_the_block_and_shows_only_what_changed(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        self.apply_plan(self.plan_args())
        revised = {name: data + b" r2" for name, data in MEDIA.items()}
        deliver_single(self.run_dir, "tidy.r2", revised)
        args = self.plan_args()
        del args[args.index("--insert-after") :]
        out = self.apply_plan(args)
        changed = [
            ln[1:]
            for ln in out.split("\n")
            if ln[:1] in "+-" and not ln.startswith(("+++", "---"))
        ]
        self.assertTrue(changed)
        self.assertFalse([ln for ln in changed if "<figure" in ln or "brag-plus" in ln])
        page = (self.root / "index.html").read_text()
        self.assertEqual(page.count("brag-plus:start run=tidy"), 1)
        self.assertIn("/brag/tidy/tidy.r2.mp4", page)
        self.assertNotIn(
            "tidy.mp4", page.split("brag-plus:start", 1)[1].split("-->", 1)[1]
        )
        wiring = self.wiring()
        assert wiring is not None
        copied = wiring["copied"]
        assert isinstance(copied, list)
        self.assertIn("brag/tidy/tidy.mp4", copied)
        self.assertIn("brag/tidy/tidy.r2.mp4", copied)

    def test_rewiring_into_a_different_file_asks_for_an_unwire_first(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        self.apply_plan(self.plan_args())
        (self.root / "about.html").write_text("<h1>About</h1>\n" * 20)
        code, _, err = cli(*self.plan_args("about.html", 3))
        self.assertEqual(code, 1)
        self.assertIn("--unwire", err)

    def test_unwire_restores_the_page_and_removes_the_media(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        before = tree(self.root)
        self.apply_plan(self.plan_args())
        self.assertNotEqual(tree(self.root), before)
        self.apply_plan(self.unwire_args())
        self.assertEqual(tree(self.root), before)
        self.assertIsNone(self.wiring())

    def test_unwire_after_a_replace_puts_the_old_lines_back(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        before = tree(self.root)
        args = self.plan_args()
        args[args.index("--insert-after")] = "--replace"
        args[-1] = "13:15"
        self.apply_plan(args)
        page = (self.root / "index.html").read_text()
        self.assertNotIn("<h1>Your day, tidied</h1>", page)
        self.apply_plan(self.unwire_args())
        self.assertEqual(tree(self.root), before)

    def test_crlf_line_endings_are_kept_and_restored(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        page = self.root / "index.html"
        page.write_bytes(page.read_bytes().replace(b"\n", b"\r\n"))
        before = tree(self.root)
        self.apply_plan(self.plan_args())
        data = page.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.apply_plan(self.unwire_args())
        self.assertEqual(tree(self.root), before)

    def test_unwire_removes_the_next_import_and_every_block(self) -> None:
        self.use_site("next")
        deliver_series(self.run_dir)
        before = tree(self.root)
        self.apply_plan(self.series_args("app/page.tsx", 8))
        self.apply_plan(self.unwire_args())
        self.assertEqual(tree(self.root), before)

    def test_unwire_removes_the_vite_head_block(self) -> None:
        self.use_site("vite")
        deliver_series(self.run_dir)
        before = tree(self.root)
        self.apply_plan(self.series_args("src/App.tsx", 8))
        self.assertIn("player.js", (self.root / "index.html").read_text())
        self.apply_plan(self.unwire_args())
        self.assertEqual(tree(self.root), before)

    def test_a_copy_the_user_changed_is_kept_and_reported(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        self.apply_plan(self.plan_args())
        mine = self.root / "brag" / "tidy" / "tidy.vtt"
        mine.write_text("my own captions\n")
        out = self.apply_plan(self.unwire_args())
        self.assertIn("kept", out)
        self.assertIn("brag/tidy/tidy.vtt", out)
        self.assertEqual(mine.read_text(), "my own captions\n")
        self.assertEqual([p.name for p in mine.parent.iterdir()], ["tidy.vtt"])
        self.assertIsNone(self.wiring())

    def test_unwire_with_no_wiring_says_so(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        before = tree(self.root)
        code, _, err = cli(*self.unwire_args())
        self.assertEqual(code, 1)
        self.assertIn("no wiring", err)
        self.assertEqual(tree(self.root), before)

    def test_apply_with_no_plan_on_disk_writes_nothing(self) -> None:
        self.use_site("static")
        deliver_single(self.run_dir)
        before = tree(self.root)
        code, _, _ = cli(*self.apply_args("0" * 64))
        self.assertEqual((code, tree(self.root)), (3, before))

    def test_a_failure_after_the_first_write_undoes_everything(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root can write to a read-only folder")
        self.use_site("vite")
        (self.root / "public").mkdir()
        deliver_series(self.run_dir)
        code, out, err = cli(*self.series_args("src/App.tsx", 8))
        self.assertEqual((code, err), (0, ""), out)
        plan_id = out.rsplit("plan_id: ", 1)[1].strip()
        before = tree(self.root)
        run_json = (self.run_dir / "run.json").read_bytes()
        self.root.chmod(0o555)  # index.html, the second target, cannot be replaced
        self.addCleanup(self.root.chmod, 0o755)
        code, _, err = cli(*self.apply_args(plan_id))
        self.assertEqual(code, 1)
        self.assertIn("undone", err)
        self.assertEqual(tree(self.root), before)
        self.assertEqual((self.run_dir / "run.json").read_bytes(), run_json)

    def wired_site_fails_last(
        self, error: BaseException
    ) -> tuple[int | None, dict[str, str]]:
        self.use_site("static")
        deliver_single(self.run_dir)
        plan_id = self.plan()
        before = tree(self.root)
        run_json = (self.run_dir / "run.json").read_bytes()
        failing = mock.patch.object(wire.manifest, "write_doc", side_effect=error)
        code: int | None = None
        with failing:
            try:
                code = cli(*self.apply_args(plan_id))[0]
            except BaseException as raised:
                self.assertIs(raised, error)
        self.assertEqual((self.run_dir / "run.json").read_bytes(), run_json)
        self.assertFalse((self.run_dir / wire.APPLIED).exists())
        return code, {k: v for k, v in tree(self.root).items() if before.get(k) != v}

    def test_an_unexpected_error_after_the_writes_undoes_everything(self) -> None:
        code, changed = self.wired_site_fails_last(KeyError("plan field"))
        self.assertEqual((code, changed), (1, {}))

    def test_a_cancel_after_the_writes_undoes_everything_and_propagates(self) -> None:
        code, changed = self.wired_site_fails_last(KeyboardInterrupt())
        self.assertEqual((code, changed), (None, {}))


if __name__ == "__main__":
    unittest.main()
