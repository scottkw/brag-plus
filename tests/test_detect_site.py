"""Tests for detect_site.py: fixture sites are copied or built in temp folders."""

import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
SITES = HERE / "fixtures" / "sites"
SCRIPT = HERE.parent / "skills" / "brag-plus" / "scripts" / "detect_site.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("detect_site_under_test", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ds = load()


def tree(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


class DetectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "site"

    def site(self, name: str) -> dict[str, object]:
        shutil.copytree(SITES / name, self.root)
        found: dict[str, object] = ds.detect(self.root)
        return found

    def top(self, found: dict[str, object]) -> dict[str, object]:
        candidates = found["candidates"]
        assert isinstance(candidates, list)
        first: dict[str, object] = candidates[0]
        return first

    def test_astro_reads_the_base_path_and_the_page(self) -> None:
        found = self.site("astro")
        self.assertEqual(
            (found["framework"], found["static_dir"], found["base_path"]),
            ("astro", "public", "/docs/"),
        )
        top = self.top(found)
        self.assertEqual((top["file"], top["kind"]), ("src/pages/index.astro", "astro"))

    def test_vite_finds_the_react_entry(self) -> None:
        found = self.site("vite")
        self.assertEqual((found["framework"], found["base_path"]), ("vite", None))
        top = self.top(found)
        self.assertEqual((top["file"], top["kind"]), ("src/App.tsx", "jsx"))

    def test_next_is_found_from_package_json_alone(self) -> None:
        shutil.copytree(SITES / "next", self.root)
        (self.root / "next.config.mjs").unlink()
        found = ds.detect(self.root)
        self.assertEqual((found["framework"], found["static_dir"]), ("next", "public"))
        self.assertEqual(self.top(found)["file"], "app/page.tsx")

    def test_next_base_path_comes_from_its_config(self) -> None:
        shutil.copytree(SITES / "next", self.root)
        config = self.root / "next.config.mjs"
        config.write_text('export default { basePath: "/app" };\n')
        self.assertEqual(ds.detect(self.root)["base_path"], "/app/")

    def test_a_base_path_with_markup_characters_is_not_accepted(self) -> None:
        shutil.copytree(SITES / "next", self.root)
        config = self.root / "next.config.mjs"
        for bad in (
            "/</script><img src=x onerror=alert(1)>/",
            "/a\\b",
            "/a b",
            "/a\n/b",
        ):
            config.write_text(f"export default {{ basePath: '{bad}' }};\n")
            with self.subTest(bad=bad):
                self.assertIsNone(ds.detect(self.root)["base_path"])

    def test_static_site_and_candidate_fields(self) -> None:
        found = self.site("static")
        self.assertEqual(found["framework"], "static")
        top = self.top(found)
        self.assertEqual((top["line"], top["kind"], top["score"]), (12, "html", 7))
        self.assertIn('<section class="hero">', str(top["excerpt"]))

    def test_an_empty_folder_is_unknown_with_no_candidates(self) -> None:
        self.root.mkdir()
        found = ds.detect(self.root)
        self.assertEqual(found["framework"], "unknown")
        self.assertEqual((found["static_dir"], found["candidates"]), (None, []))

    def test_skipped_folders_and_large_files_are_never_read(self) -> None:
        self.root.mkdir()
        page = '<section class="hero"><h1>x</h1></section>\n'
        for folder in ("node_modules/pkg", "dist", "tests"):
            (self.root / folder).mkdir(parents=True)
            (self.root / folder / "index.html").write_text(page)
        (self.root / "big.html").write_text(page + "x" * (1 << 20))
        (self.root / "binary.html").write_bytes(b"\xff\xfe" + page.encode())
        self.assertEqual(ds.detect(self.root)["candidates"], [])

    def test_at_most_three_candidates_best_first(self) -> None:
        self.root.mkdir()
        for name in ("a", "b", "c", "d"):
            (self.root / f"{name}.html").write_text("<h1>x</h1>\n")
        (self.root / "index.html").write_text('<div id="hero"><h1>x</h1></div>\n')
        files = [c["file"] for c in ds.detect(self.root)["candidates"]]
        self.assertEqual(files, ["index.html", "a.html", "b.html"])

    def test_the_command_is_read_only_and_prints_json(self) -> None:
        self.site("static")
        before = tree(self.root)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ds.main(["--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["schema_version"], 1)
        self.assertEqual(tree(self.root), before)

    def test_a_relative_root_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ds.main(["--root", "site"]), 2)


if __name__ == "__main__":
    unittest.main()
