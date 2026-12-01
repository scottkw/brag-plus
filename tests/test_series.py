"""Tests for series.py and the series player files (needs ffmpeg and cwebp)."""

import contextlib
import hashlib
import html.parser
import importlib.util
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills" / "brag-plus"
PLAYER = SKILL / "assets" / "player"
FORBIDDEN = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
    ".style",
    "setAttribute('style'",
    "autoplay",
    "http://",
    "https://",
)


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixture = load(HERE / "series_fixture.py", "series_fixture_under_test")
series = fixture.series
manifest = fixture.manifest


def run_series(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = series.main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Page(html.parser.HTMLParser):
    """Every start tag with its attributes, and the text of each script element."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.scripts: list[tuple[dict[str, str | None], str]] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        if tag == "script":
            self._in_script = True
            self.scripts.append((dict(attrs), ""))

    def handle_endtag(self, tag: str) -> None:
        self._in_script = self._in_script and tag != "script"

    def handle_data(self, data: str) -> None:
        if self._in_script:
            attrs, text = self.scripts[-1]
            self.scripts[-1] = (attrs, text + data)

    def of(self, tag: str) -> list[dict[str, str | None]]:
        return [a for t, a in self.tags if t == tag]


def parse(text: str) -> Page:
    page = Page()
    page.feed(text)
    return page


class SeriesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def player(self, run: Path, *extra: str) -> tuple[int, str, str]:
        return run_series(
            "player",
            *("--skill", str(SKILL)),
            *("--run", str(run)),
            *("--shape", "16:9"),
            *extra,
        )

    def built(self) -> tuple[Path, Path]:
        run = fixture.build(self.root)
        code, out, err = self.player(run)
        self.assertEqual((code, err), (0, ""))
        return run, Path(out.strip())

    # init

    def test_init_makes_a_valid_schema_3_run_per_clip(self) -> None:
        run = fixture.parent_run(self.root)
        clips_file = run / "clips.json"
        clips_file.write_text(json.dumps({"clips": fixture.CLIPS}))
        code, out, err = run_series(
            "init", "--run", str(run), "--clips-file", str(clips_file)
        )
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(clips_file.exists())
        folders = [Path(line) for line in out.split()[:2]]
        self.assertEqual([f.name for f in folders], ["01-one", "02-two"])
        for index, folder in enumerate(folders, 1):
            doc = manifest.read_doc(folder)
            self.assertEqual(doc["series_clip"]["index"], index)
            self.assertFalse(doc["interview"]["series"])
            self.assertEqual(doc["interview"]["length_s"], 3)
            self.assertEqual(
                doc["interview"]["voice"],
                {
                    "provider": "kokoro",
                    "voice": "am_puck",
                    "speed": 0.95,
                    "model": None,
                },
            )
            self.assertEqual(doc["stages"], [])
            self.assertEqual((doc["schema_version"], doc["leaks"]), (3, []))
            self.assertEqual(
                (folder / "facts.md").read_bytes(), (run / "facts.md").read_bytes()
            )
        listing = json.loads((run / "series.json").read_text())
        self.assertEqual([c["id"] for c in listing["clips"]], ["one", "two"])
        self.assertEqual(listing["clips"][0]["dir"], "clips/01-one")

    def test_init_gives_every_clip_an_empty_leaks_list_whatever_the_parent_holds(
        self,
    ) -> None:
        run = fixture.parent_run(self.root)
        parent = manifest.read_doc(run)
        parent["leaks"] = [
            {
                "shape": "16:9",
                "encode_sha256": "a" * 64,
                "hit": "L01",
                "kind": "email",
                "excerpt": "op\u2026om (15 chars)",
                "text_sha256": "b" * 64,
                "choice": "accept",
                "decided": "2026-11-29",
            }
        ]
        manifest.write_doc(run, parent)
        clips_file = run / "clips.json"
        clips_file.write_text(json.dumps({"clips": fixture.CLIPS}))
        code, out, err = run_series(
            "init", "--run", str(run), "--clips-file", str(clips_file)
        )
        self.assertEqual((code, err), (0, ""))
        for folder in [Path(line) for line in out.split()[:2]]:
            self.assertEqual(manifest.read_doc(folder)["leaks"], [])
        self.assertEqual(len(manifest.read_doc(run)["leaks"]), 1)

    def test_init_leaves_a_clips_file_outside_the_run_folder(self) -> None:
        run = fixture.parent_run(self.root)
        clips_file = self.root / "elsewhere.json"
        clips_file.write_text(json.dumps({"clips": fixture.CLIPS}))
        code, _, err = run_series(
            "init", "--run", str(run), "--clips-file", str(clips_file)
        )
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(clips_file.exists())

    def test_init_child_slugs_stay_distinct_for_a_long_parent_slug(self) -> None:
        run = fixture.parent_run(self.root)
        doc = manifest.read_doc(run)
        doc["slug"] = "a" * manifest.MAX_SLUG
        manifest.write_doc(run, doc)
        clips = [
            {**fixture.CLIPS[0], "id": "one"},
            {**fixture.CLIPS[1], "id": "b" * 24},
        ]
        folders = fixture.init_clips(run, clips)
        slugs = [manifest.read_doc(f)["slug"] for f in folders]
        self.assertEqual(len(set(slugs)), 2)
        for slug, clip in zip(slugs, clips, strict=True):
            self.assertTrue(slug.endswith(f"-{clip['id']}"), slug)
            self.assertLessEqual(len(slug), manifest.MAX_SLUG)

    def test_init_refusals_write_nothing(self) -> None:
        run = fixture.parent_run(self.root)
        base = fixture.CLIPS
        bad: dict[str, list[dict[str, Any]]] = {
            "one clip": base[:1],
            "nine clips": [{**base[0], "id": f"c{i}"} for i in range(9)],
            "repeated id": [base[0], {**base[1], "id": "one"}],
            "id with a capital": [base[0], {**base[1], "id": "Two"}],
            "id too long": [base[0], {**base[1], "id": "a" * 25}],
            "angle bracket in title": [base[0], {**base[1], "title": "<b>x</b>"}],
            "brace in label": [base[0], {**base[1], "tab_label": "a{b"}],
            "domain in title": [base[0], {**base[1], "title": "Visit tidy.app"}],
            "email in title": [
                base[0],
                {**base[1], "title": "mail me" + "@x" + ".org"},
            ],
            "label too long": [base[0], {**base[1], "tab_label": "x" * 25}],
            "zero length": [base[0], {**base[1], "length_s": 0}],
            "infinite length": [base[0], {**base[1], "length_s": float("inf")}],
        }
        for name, clips in bad.items():
            clips_file = self.root / "clips.json"
            clips_file.write_text(json.dumps({"clips": clips}))
            code, _, err = run_series(
                "init", "--run", str(run), "--clips-file", str(clips_file)
            )
            self.assertEqual(code, 1, name)
            self.assertTrue(err, name)
            self.assertFalse((run / "clips").exists(), name)
            self.assertFalse((run / "series.json").exists(), name)
            self.assertTrue(clips_file.exists(), name)

    def test_init_needs_a_series_parent_facts_and_no_earlier_clips(self) -> None:
        clips_file = self.root / "clips.json"
        clips_file.write_text(json.dumps({"clips": fixture.CLIPS}))
        args = ("--clips-file", str(clips_file))
        run = fixture.parent_run(self.root)
        (run / "facts.md").unlink()
        self.assertEqual(run_series("init", "--run", str(run), *args)[0], 3)
        (run / "facts.md").write_text("F1. x\n")
        doc = manifest.read_doc(run)
        doc["interview"]["series"] = False
        manifest.write_doc(run, doc)
        self.assertEqual(run_series("init", "--run", str(run), *args)[0], 1)
        doc["interview"]["series"] = True
        manifest.write_doc(run, doc)
        self.assertEqual(run_series("init", "--run", str(run), *args)[0], 0)
        clips_file.write_text(json.dumps({"clips": fixture.CLIPS}))
        self.assertEqual(run_series("init", "--run", str(run), *args)[0], 1)

    # the series folder

    def test_player_folder_holds_byte_copies_and_the_contract_json(self) -> None:
        run, folder = self.built()
        self.assertEqual(folder, run / "deliver" / "series-16x9")
        for name in ("player.js", "player.css"):
            self.assertEqual((folder / name).read_bytes(), (PLAYER / name).read_bytes())
        for cid in ("one", "two"):
            clip = next((run / "clips").glob(f"*-{cid}")) / "deliver"
            for suffix in (".mp4", ".poster.webp", ".poster.jpg", ".vtt"):
                name = f"demo-{cid}{suffix}"
                self.assertEqual(
                    (folder / name).read_bytes(), (clip / name).read_bytes()
                )
        meta = json.loads((folder / "series.json").read_text())
        self.assertEqual(meta["shape"], "16:9")
        self.assertEqual((meta["tag"], meta["slug"]), ("16x9", "demo"))
        self.assertEqual(meta["base"], "/brag/demo/")
        self.assertEqual(
            [(c["id"], c["duration"]) for c in meta["clips"]],
            [("one", "0:03"), ("two", "0:03")],
        )
        self.assertEqual(meta["clips"][0]["transcript"], "First line. Second line.")
        self.assertEqual(meta["clips"][0]["files"]["mp4"], "demo-one.mp4")
        self.assertEqual(meta["player_js_sha256"], sha(folder / "player.js"))
        self.assertEqual(meta["player_css_sha256"], sha(folder / "player.css"))
        listed = {p.name for p in folder.iterdir()} - {"series.json"}
        self.assertEqual(set(meta["files"]), listed)
        for name, digest in meta["files"].items():
            self.assertEqual(digest, sha(folder / name), name)
        self.assertIn("__BRAG_BASE__/player.js", meta["fragment"])
        self.assertNotIn("/brag/demo/", meta["fragment"])
        self.assertEqual(
            (folder / "series.html").read_text(),
            meta["fragment"].replace("__BRAG_BASE__/", "/brag/demo/"),
        )

    def test_player_never_overwrites_an_earlier_folder(self) -> None:
        run, first = self.built()
        before = sha(first / "series.json")
        code, out, _ = self.player(run)
        self.assertEqual(code, 0)
        self.assertEqual(Path(out.strip()).name, "series-16x9.r2")
        self.assertEqual(sha(first / "series.json"), before)

    def test_player_base_and_credits(self) -> None:
        run = fixture.build(self.root, credits=["Music: A & B <x>"])
        code, out, err = self.player(run, "--base", "/media/clips/")
        self.assertEqual((code, err), (0, ""))
        text = (Path(out.strip()) / "series.html").read_text()
        self.assertIn('href="/media/clips/player.css"', text)
        self.assertIn("Music: A &amp; B &lt;x&gt;", text)
        self.assertEqual(self.player(run, "--base", "x y")[0], 1)
        self.assertEqual(self.player(run, "--base", "/a/<b>/")[0], 1)

    def test_player_without_a_delivery_writes_nothing(self) -> None:
        run = fixture.parent_run(self.root)
        fixture.init_clips(run)
        code, _, err = self.player(run)
        self.assertEqual(code, 1)
        self.assertIn("no done deliver stage", err)
        self.assertFalse((run / "deliver").exists())

    def test_player_removes_a_half_written_folder(self) -> None:
        run = fixture.build(self.root)
        original = series.shutil.copyfile
        calls = {"n": 0}

        def failing(src: Path, dst: Path) -> Path:
            calls["n"] += 1
            if calls["n"] == 4:
                raise OSError("disk full")
            return Path(original(src, dst))

        series.shutil.copyfile = failing
        try:
            with self.assertRaises(OSError):
                self.player(run)
        finally:
            series.shutil.copyfile = original
        self.assertEqual(list((run / "deliver").iterdir()), [])

    # check: one set of loudness

    def check(self, run: Path) -> tuple[int, str, str]:
        return run_series("check", "--run", str(run), "--shape", "16:9")

    def test_check_passes_a_spread_of_exactly_one_lu(self) -> None:
        run = fixture.build(self.root, loudness=(-16.0, -17.0))
        code, out, err = self.check(run)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("-17.0 LUFS", out)

    def test_check_refuses_a_spread_above_one_lu(self) -> None:
        run = fixture.build(self.root, loudness=(-16.0, -17.01))
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("1.01 LU", err)

    def test_check_names_the_clip_furthest_from_the_median(self) -> None:
        run = fixture.build(self.root, loudness=(-16.0, -16.1, -17.5))
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("clip c3 is -17.5 LUFS", err)
        self.assertNotIn("clip one is", err)
        self.assertNotIn("clip two is", err)
        self.assertIn("--target-lufs -16.1", err)
        self.assertIn("--shape 16:9", err)
        self.assertIn("deliver again", err)

    def test_check_true_peak_limit(self) -> None:
        passing = fixture.build(self.root, loudness=(-16.0, -16.2), peaks=(-1.5, -2.0))
        self.assertEqual(self.check(passing)[0], 0)
        shutil.rmtree(self.root / "parent")
        run = fixture.build(self.root, loudness=(-16.0, -16.2), peaks=(-2.0, -1.49))
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("clip two: true peak -1.49", err)

    def test_check_refuses_a_clip_without_a_delivery_for_the_shape(self) -> None:
        run = fixture.build(self.root)
        clip = next((run / "clips").glob("02-*"))
        doc = manifest.read_doc(clip)
        doc["stages"] = []
        manifest.write_doc(clip, doc)
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("clip two: no done deliver stage for 16:9", err)

    def test_check_refuses_changed_delivered_files(self) -> None:
        run = fixture.build(self.root)
        clip = next((run / "clips").glob("01-*")) / "deliver"
        (clip / "demo-one.mp4").write_bytes(b"swapped")
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("demo-one.mp4 differs from its deliver json", err)
        (clip / "demo-one.json").write_text("{}")
        self.assertIn("changed since it was recorded", self.check(run)[2])

    def test_player_refuses_and_writes_nothing_when_check_fails(self) -> None:
        run = fixture.build(self.root, loudness=(-16.0, -18.0))
        code, _, err = self.player(run)
        self.assertEqual(code, 1)
        self.assertIn("loudness differs", err)
        self.assertEqual(list((run / "deliver").glob("series-*")), [])

    # malformed records: a plain explanation, never a traceback

    def edit_series(self, run: Path, **changes: object) -> None:
        path = run / "series.json"
        doc = json.loads(path.read_text())
        doc.update(changes)
        path.write_text(json.dumps(doc))

    def test_a_series_json_that_breaks_a_rule_is_refused_with_a_reason(self) -> None:
        cases = {
            "slug": ('x" onload="y', "slug"),
            "formats": (["4:3"], "formats"),
            "clips": ([], "clips"),
        }
        for key, (value, word) in cases.items():
            (self.root / key).mkdir()
            run = fixture.build(self.root / key)
            self.edit_series(run, **{key: value})
            for code, _, err in (self.check(run), self.player(run)):
                self.assertEqual(code, 1, (key, err))
                self.assertIn(word, err)
                self.assertNotIn("Traceback", err)
        (self.root / "notlist").mkdir()
        run = fixture.build(self.root / "notlist")
        self.edit_series(run, clips="x")
        self.assertEqual(self.check(run)[0], 1)

    def test_a_deliver_json_base_that_leaves_the_folder_is_refused(self) -> None:
        run = fixture.build(self.root)
        clip = next((run / "clips").glob("01-*"))
        json_path = clip / "deliver" / "demo-one.json"
        meta = json.loads(json_path.read_text())
        meta["base"] = "../../escape"
        json_path.write_text(json.dumps(meta))
        doc = manifest.read_doc(clip)
        for stage in doc["stages"]:
            for art in stage["artifacts"]:
                if art["path"] == "deliver/demo-one.json":
                    art["sha256"] = sha(json_path)
        manifest.write_doc(clip, doc)
        code, _, err = self.check(run)
        self.assertEqual(code, 1)
        self.assertIn("unsafe base name", err)

    def test_a_timing_file_without_video_end_is_explained_not_a_traceback(self) -> None:
        run = fixture.build(self.root)
        clip = next((run / "clips").glob("01-*"))
        (clip / "timing.json").write_text("{}")
        code, _, err = self.player(run)
        self.assertEqual(code, 1)
        self.assertIn("cannot read a recorded file", err)
        self.assertEqual(list((run / "deliver").glob("series-*")), [])

    # the markup

    def test_markup_is_static_and_csp_safe(self) -> None:
        _, folder = self.built()
        for name in ("series.html", "preview.html"):
            page = parse((folder / name).read_text())
            kinds = [a.get("type") for a, _ in page.scripts]
            self.assertEqual(
                sorted(k or "src" for k in kinds), ["application/json", "src"]
            )
            self.assertEqual(sum("src" in a for a, _ in page.scripts), 1, name)
            for tag, attrs in page.tags:
                self.assertNotIn("style", attrs, f"{name} <{tag}>")
                self.assertFalse(
                    [k for k in attrs if k.startswith("on")], f"{name} <{tag}>"
                )
            self.assertEqual(len(page.of("style")), 0)
            text = (folder / name).read_text()
            for token in FORBIDDEN:
                self.assertNotIn(token, text, f"{name}: {token}")

    def test_tabs_and_panels_pair_up_with_one_selected(self) -> None:
        _, folder = self.built()
        page = parse((folder / "series.html").read_text())
        tabs = [a for a in page.of("button") if a.get("role") == "tab"]
        panels = {a["id"]: a for a in page.of("div") if a.get("role") == "tabpanel"}
        self.assertEqual(len(tabs), 2)
        for tab in tabs:
            panel = panels[str(tab["aria-controls"])]
            self.assertEqual(panel["aria-labelledby"], tab["id"])
        self.assertEqual([t["aria-selected"] for t in tabs], ["true", "false"])
        self.assertEqual([t["tabindex"] for t in tabs], ["0", "-1"])
        self.assertEqual(["hidden" in p for p in panels.values()], [False, True])

    def test_clip_list_has_exactly_the_keys_the_player_reads(self) -> None:
        _, folder = self.built()
        page = parse((folder / "series.html").read_text())
        listing = json.loads(next(t for a, t in page.scripts if "src" not in a))
        self.assertEqual(list(listing), ["one", "two"])
        for entry in listing.values():
            self.assertEqual(
                set(entry), {"captions", "duration", "poster", "src", "title"}
            )
        self.assertEqual(listing["one"]["src"], "/brag/demo/demo-one.mp4")

    def test_a_hostile_title_cannot_close_the_script_element(self) -> None:
        _, folder = self.built()
        meta = json.loads((folder / "series.json").read_text())
        evil = '</script><img src=x onerror=alert(1)> & "q"'
        meta["clips"][0]["title"] = evil
        meta["clips"][0]["tab_label"] = evil
        meta["clips"][0]["transcript"] = evil
        meta["credits"] = [evil]
        text = series.fragment(meta, "")
        page = parse(text)
        self.assertEqual(len(page.scripts), 2)
        self.assertEqual(page.of("img")[0].get("onerror"), None)
        self.assertEqual(len(page.of("img")), 2)
        self.assertNotIn("</script><img", text)
        listing = json.loads(next(t for a, t in page.scripts if "src" not in a))
        self.assertEqual(listing["one"]["title"], evil)
        block = text[text.index("data-bp-clips>") : text.index("</script>")]
        self.assertFalse(re.search(r"[<>&]", block.split(">", 1)[1]))

    # player.js

    def test_player_js_holds_no_forbidden_construct(self) -> None:
        text = (PLAYER / "player.js").read_text()
        for token in FORBIDDEN:
            self.assertNotIn(token, text, token)

    def test_player_css_is_scoped_and_self_contained(self) -> None:
        text = (PLAYER / "player.css").read_text()
        for selector in re.findall(r"^([^{}@/][^{}]*)\{", text, re.MULTILINE):
            for part in selector.split(","):
                self.assertTrue(part.strip().startswith(".bp-series"), part)
        self.assertNotIn("url(", text)
        self.assertNotIn("@import", text)


if __name__ == "__main__":
    unittest.main()
