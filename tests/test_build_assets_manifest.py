"""Tests for build_assets_manifest.py (standard library only)."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import cast

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "build_assets_manifest.py"
)


def _load_main() -> Callable[[list[str] | None], int]:
    spec = importlib.util.spec_from_file_location("build_assets_manifest", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(Callable[[list[str] | None], int], module.main)


main = _load_main()


def record(match: str, kind: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "match": match,
        "kind": kind,
        "title": "T",
        "author": "A",
        "license": "CC0-1.0",
        "license_url": "https://example.test/license",
        "source_url": "https://example.test/source",
        "attribution": "Credit.",
        "modified": False,
        "downloaded": "2026-01-01",
        "tags": ["x"],
    }
    base.update(overrides)
    return base


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.assets = Path(self._tmp.name) / "assets"
        (self.assets / "music").mkdir(parents=True)
        (self.assets / "sfx" / "pack").mkdir(parents=True)
        (self.assets / "music" / "a.mp3").write_bytes(b"music-bytes")
        (self.assets / "sfx" / "pack" / "b.ogg").write_bytes(b"sfx-bytes")
        (self.assets / "sfx" / "pack" / "License.txt").write_text(
            "cc0", encoding="utf-8"
        )
        self.write_sources(
            [
                record("music/a.mp3", "music", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx"),
            ]
        )

    def write_sources(self, sources: list[dict[str, object]]) -> None:
        text = json.dumps({"schemaVersion": 1, "sources": sources})
        (self.assets / "sources.json").write_text(text, encoding="utf-8")

    def run_main(self, *flags: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["--assets-dir", str(self.assets), *flags])
        return code, out.getvalue()

    def build(self) -> None:
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_build_writes_sorted_records_with_hash_and_merged_metadata(self) -> None:
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertIn("manifest: wrote 2 assets", out)
        text = (self.assets / "manifest.json").read_text(encoding="utf-8")
        self.assertTrue(text.endswith("}\n"))
        manifest = json.loads(text)
        self.assertEqual(manifest["schemaVersion"], 1)
        assets = manifest["assets"]
        self.assertEqual([a["path"] for a in assets], ["music/a.mp3", "sfx/pack/b.ogg"])
        self.assertEqual(assets[0]["bytes"], len(b"music-bytes"))
        self.assertEqual(len(assets[0]["sha256"]), 64)
        self.assertEqual(assets[0]["license"], "CC-BY-4.0")
        self.assertEqual(assets[1]["kind"], "sfx")
        self.assertNotIn("match", assets[0])

    def test_check_passes_on_unchanged_tree(self) -> None:
        self.build()
        code, out = self.run_main("--check")
        self.assertEqual(code, 0, out)
        self.assertIn("manifest: OK (2 assets)", out)

    def test_check_names_a_modified_asset(self) -> None:
        self.build()
        with (self.assets / "sfx" / "pack" / "b.ogg").open("ab") as f:
            f.write(b"x")
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("sfx/pack/b.ogg", out)

    def test_check_flags_missing_and_stale_paths(self) -> None:
        self.build()
        (self.assets / "sfx" / "pack" / "c.ogg").write_bytes(b"new")
        (self.assets / "music" / "a.mp3").unlink()
        self.write_sources([record("sfx/pack/", "sfx")])
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("STALE", out)
        self.assertIn("music/a.mp3", out)
        self.assertIn("MISSING", out)
        self.assertIn("sfx/pack/c.ogg", out)

    def _rewrite_manifest(self, edit: Callable[[dict[str, object]], None]) -> None:
        self.build()
        path = self.assets / "manifest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        edit(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_check_flags_duplicate_entries(self) -> None:
        def duplicate(data: dict[str, object]) -> None:
            assets = cast(list[object], data["assets"])
            assets.append(assets[0])

        self._rewrite_manifest(duplicate)
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("DUPLICATE music/a.mp3", out)

    def test_check_rejects_unhashable_or_malformed_entries_cleanly(self) -> None:
        cases: tuple[object, ...] = ({"path": []}, {"nopath": 1}, "text")
        for bad in cases:
            with self.subTest(entry=bad):

                def inject(data: dict[str, object], bad: object = bad) -> None:
                    cast(list[object], data["assets"]).append(bad)

                self._rewrite_manifest(inject)
                code, out = self.run_main("--check")
                self.assertEqual(code, 1)
                self.assertIn("ERROR: manifest.json: assets[2]", out)
                self.assertNotIn("Traceback", out)

    def test_check_flags_unexpected_top_level_keys(self) -> None:
        self._rewrite_manifest(lambda data: data.update(extra=1))
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("UNEXPECTED top-level key extra", out)

    def test_check_without_manifest_is_an_error(self) -> None:
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("manifest.json", out)

    def test_check_with_unparsable_manifest_is_an_error(self) -> None:
        (self.assets / "manifest.json").write_text("{not json", encoding="utf-8")
        code, out = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("manifest.json", out)

    def test_asset_without_source_record_fails_build_and_check(self) -> None:
        (self.assets / "music" / "extra.mp3").write_bytes(b"?")
        for flags in ((), ("--check",)):
            code, out = self.run_main(*flags)
            self.assertEqual(code, 1, out)
            self.assertIn("music/extra.mp3", out)

    def test_source_record_matching_nothing_fails_build(self) -> None:
        self.write_sources(
            [
                record("music/a.mp3", "music", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx"),
                record("sfx/ghost/", "sfx"),
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("sfx/ghost/", out)

    def test_unknown_extension_fails_but_license_and_ds_store_are_skipped(self) -> None:
        (self.assets / "sfx" / "pack" / "License.txt").write_text(
            "cc0", encoding="utf-8"
        )
        (self.assets / "sfx" / "pack" / ".DS_Store").write_bytes(b"junk")
        self.build()
        (self.assets / "sfx" / "pack" / "notes.txt").write_text("hi", encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("notes.txt", out)

    def test_kind_must_match_top_level_folder(self) -> None:
        self.write_sources(
            [
                record("music/a.mp3", "sfx", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx"),
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("music/a.mp3", out)

    def test_license_must_be_allowlisted(self) -> None:
        self.write_sources(
            [
                record("music/a.mp3", "music", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx", license="All-Rights-Reserved"),
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("license", out)

    def test_missing_record_key_fails(self) -> None:
        broken = record("sfx/pack/", "sfx")
        del broken["attribution"]
        self.write_sources(
            [record("music/a.mp3", "music", license="CC-BY-4.0"), broken]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("attribution", out)

    def test_exact_match_beats_prefix_and_equal_prefixes_are_ambiguous(self) -> None:
        # c.ogg keeps the prefix record in use once b.ogg is claimed by the exact one
        (self.assets / "sfx" / "pack" / "c.ogg").write_bytes(b"other")
        self.write_sources(
            [
                record("music/a.mp3", "music", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx", title="Prefix"),
                record("sfx/pack/b.ogg", "sfx", title="Exact"),
            ]
        )
        self.build()
        manifest = json.loads(
            (self.assets / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["assets"][1]["title"], "Exact")
        self.write_sources(
            [
                record("music/a.mp3", "music", license="CC-BY-4.0"),
                record("sfx/pack/", "sfx"),
                record("sfx/pack/", "sfx", title="Twin"),
            ]
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("sfx/pack/b.ogg", out)

    def test_other_hidden_files_and_directories_fail(self) -> None:
        hidden_file = self.assets / "music" / ".hidden.mp3"
        hidden_file.write_bytes(b"x")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("music/.hidden.mp3", out)
        hidden_file.unlink()
        (self.assets / "sfx" / ".cache").mkdir()
        (self.assets / "sfx" / ".cache" / "x.mp3").write_bytes(b"x")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("sfx/.cache", out)

    def test_symlinked_license_file_fails(self) -> None:
        license_file = self.assets / "sfx" / "pack" / "License.txt"
        license_file.unlink()
        license_file.symlink_to(self.assets / "music" / "a.mp3")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("sfx/pack/License.txt", out)

    def test_sfx_pack_without_license_file_fails(self) -> None:
        (self.assets / "sfx" / "pack" / "License.txt").unlink()
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("sfx/pack/: missing License.txt", out)

    def test_symlink_under_assets_fails(self) -> None:
        (self.assets / "sfx" / "pack" / "link.ogg").symlink_to(
            self.assets / "music" / "a.mp3"
        )
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("link.ogg", out)


if __name__ == "__main__":
    unittest.main()
