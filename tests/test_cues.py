"""Tests for cues.py (standard library only)."""

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "brag-plus" / "scripts" / "cues.py"
FIXTURE = ROOT / "tests" / "fixtures" / "tidy-run"


def _load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cues", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cues = _load_module()
main = cast(Callable[[list[str] | None], int], cues.main)

HEADER = (
    "| Scene ID | Start - End | Beat | Visual | Narration cue | On-screen text | "
    "Transition in | Music/SFX cue | Camera move |\n"
    "|---|---|---|---|---|---|---|---|---|\n"
)
FACTS = "F1. Tidy lists today's tasks. (README.md)\nF2. Tasks sync. (docs/sync.md)\n"

# The cues.json the 02-01 version wrote for the tidy-run fixture at 13 cps.
FIXTURE_CUES = {
    "cps": 13.0,
    "cues": [
        {
            "facts": ["F1"],
            "id": "C1",
            "on_screen": "Today",
            "scene": "S1",
            "target_end": 7.0,
            "target_start": 2.5,
            "text": "Tidy shows everything left for today in a single list.",
        },
        {
            "facts": ["F2"],
            "id": "C2",
            "on_screen": "Drag. Done.",
            "scene": "S2",
            "target_end": 12.0,
            "target_start": 7.0,
            "text": "Drag a task into Today and it syncs to every device.",
        },
    ],
    "schema_version": 1,
}


def row(
    scene: str,
    times: str,
    cue: str,
    on_screen: str = '"Today"',
) -> str:
    return (
        f"| {scene} | {times} | hook | mock-up | {cue} | {on_screen} "
        "| crossfade | bed | none |\n"
    )


def good(text: str = "Tidy lists everything for today.", fact: str = "F1") -> str:
    return f'"{text}" [{fact}]'


def run_cli(run: Path, cps: str = "13") -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = main(["--run", str(run), "--cps", cps])
    return code, err.getvalue()


class CuesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.run_dir = Path(self._tmp.name)

    def check(self, rows: str, facts: str = FACTS, cps: str = "13") -> tuple[int, str]:
        (self.run_dir / "storyboard.md").write_text(HEADER + rows, encoding="utf-8")
        (self.run_dir / "facts.md").write_text(facts, encoding="utf-8")
        return run_cli(self.run_dir, cps)

    def test_fixture_passes_and_cues_json_is_unchanged(self) -> None:
        for name in ("storyboard.md", "facts.md"):
            shutil.copy(FIXTURE / name, self.run_dir / name)
        code, err = run_cli(self.run_dir)
        self.assertEqual((code, err), (0, ""))
        expected = json.dumps(FIXTURE_CUES, indent=2, sort_keys=True) + "\n"
        self.assertEqual((self.run_dir / "cues.json").read_text(), expected)

    def test_valid_40_second_storyboard_with_eight_cues_passes(self) -> None:
        rows = ""
        for i in range(8):
            start = 2.5 + i * 4.6875
            rows += row(f"S{i + 1}", f"{start} - {start + 4.6875}", good())
        code, err = self.check(rows)
        self.assertEqual((code, err), (0, ""))
        cues = json.loads((self.run_dir / "cues.json").read_text())["cues"]
        self.assertEqual(len(cues), 8)
        self.assertEqual(cues[-1]["target_end"], 40.0)

    def test_any_length_is_accepted(self) -> None:
        code, _ = self.check(row("S1", "2.5 - 590.0", good()))
        self.assertEqual(code, 0)

    def test_each_rule_exits_1_naming_the_scene(self) -> None:
        cases: dict[str, tuple[str, str]] = {
            "no bracket group": (row("S1", "2.5 - 7.0", '"Tidy lists today."'), "S1"),
            "unknown fact": (row("S1", "2.5 - 7.0", good(fact="F9")), "F9"),
            "bracket in text": (
                row("S1", "2.5 - 7.0", good("Tidy [pause] lists")),
                "S1",
            ),
            "fact id in text": (
                row("S1", "2.5 - 7.0", good("See F2 for more")),
                "fact ID",
            ),
            "https url": (row("S1", "2.5 - 7.0", good("Go to https://x")), "URL"),
            "www url": (row("S1", "2.5 - 7.0", good("Visit www.tidy today")), "URL"),
            "domain": (row("S1", "2.5 - 7.0", good("Try tidy.app today")), "domain"),
            "email": (row("S1", "2.5 - 7.0", good("Write a@example.com now")), "email"),
            "on-screen domain": (
                row("S1", "2.5 - 7.0", good(), '"tidy.app"'),
                "on-screen",
            ),
            "on-screen email": (
                row("S1", "2.5 - 7.0", good(), '"me@example.com"'),
                "on-screen",
            ),
            "on-screen url": (
                row("S1", "2.5 - 7.0", good(), '"https://tidy"'),
                "on-screen",
            ),
            "85 characters": (row("S1", "2.5 - 7.0", good("a" * 85)), "85 characters"),
            "inside intro": (row("S1", "2.0 - 7.0", good()), "intro"),
            "empty cue": (row("S1", "2.5 - 7.0", '"" [F1]'), "empty"),
            "blank cue": (row("S1", "2.5 - 7.0", '" " [F1]'), "empty"),
            "overlap": (
                row("S1", "2.5 - 7.0", good()) + row("S2", "6.5 - 9.0", good()),
                "S2",
            ),
            "going backwards": (
                row("S1", "2.5 - 7.0", good()) + row("S2", "7.0 - 7.0", good()),
                "S2",
            ),
            "duplicate id": (
                row("S1", "2.5 - 7.0", good()) + row("S1", "7.0 - 9.0", good()),
                "repeated",
            ),
        }
        for name, (rows, needle) in cases.items():
            with self.subTest(name):
                code, err = self.check(rows)
                self.assertEqual(code, 1, err)
                self.assertIn(needle, err)
                self.assertIn("scene S", err)
                self.assertFalse((self.run_dir / "cues.json").exists())

    def test_scene_id_cannot_carry_a_path_or_an_attribute_break_out(self) -> None:
        for bad in (
            '../../x/S 1" onload="',
            "S 1",
            "a/b",
            "..",
            "S1.html",
            "-S1",
            "x" * 33,
        ):
            with self.subTest(bad):
                code, err = self.check(row(bad, "2.5 - 7.0", good()))
                self.assertEqual(code, 1, err)
                self.assertIn("scene id must match", err)
                self.assertFalse((self.run_dir / "cues.json").exists())

    def test_safe_scene_ids_pass(self) -> None:
        for ok in ("S1", "C2-S1", "intro_2", "x" * 32):
            with self.subTest(ok):
                self.assertEqual(self.check(row(ok, "2.5 - 7.0", good()))[0], 0)

    def test_scene_ids_differing_only_in_case_are_a_repeat(self) -> None:
        rows = row("S1", "2.5 - 7.0", good()) + row("s1", "7.0 - 9.0", good())
        code, err = self.check(rows)
        self.assertEqual(code, 1)
        self.assertIn("repeated", err)

    def test_table_without_a_start_end_column_is_a_message_not_a_traceback(
        self,
    ) -> None:
        (self.run_dir / "storyboard.md").write_text(
            '| Scene ID | Narration cue |\n|---|---|\n| S1 | "Hi." [F1] |\n'
        )
        (self.run_dir / "facts.md").write_text(FACTS)
        code, err = run_cli(self.run_dir)
        self.assertEqual(code, 1)
        self.assertIn("no 'Start - End' column", err)
        self.assertNotIn("Traceback", err)

    def test_ip_host_port_and_lookalike_dots_are_leaks(self) -> None:
        cases = {
            "an IP address": "Our server is at 10.0.0.5 today",
            "a host name or port": "Open localhost:3000 now",
            "a host name or port tidy": "Open tidy:8080 now",
            "fullwidth dot": "Try tidy\uff0eapp today",
            "ideographic dot": "Try tidy\u3002app today",
            "halfwidth ideographic dot": "Try tidy\uff61app today",
            "zero-width space": "Try tidy\u200b.app today",
            "fullwidth letters": "Try \uff54\uff49\uff44\uff59.app today",
        }
        for name, text in cases.items():
            with self.subTest(name):
                code, err = self.check(row("S1", "2.5 - 7.0", good(text)))
                self.assertEqual(code, 1, err)
                self.assertIn("spoken text holds", err)
        code, err = self.check(row("S1", "2.5 - 7.0", good(), '"10.0.0.5"'))
        self.assertEqual(code, 1)
        self.assertIn("on-screen text holds an IP address", err)

    def test_clock_times_and_plain_numbers_are_not_leaks(self) -> None:
        for text in ("Be there at 10:30 sharp", "Version 2.0.1 ships", "Drag. Done."):
            with self.subTest(text):
                self.assertEqual(self.check(row("S1", "2.5 - 7.0", good(text)))[0], 0)

    def test_84_characters_is_allowed(self) -> None:
        code, err = self.check(row("S1", "2.5 - 12.0", good("a" * 84)))
        self.assertEqual((code, err), (0, ""))

    def test_scene_that_is_too_long_for_its_window_only_warns(self) -> None:
        code, err = self.check(row("S1", "2.5 - 4.0", good("a" * 60)))
        self.assertEqual(code, 0)
        self.assertIn("warning", err)
        self.assertIn("scene S1", err)

    def test_total_narration_over_budget_only_warns(self) -> None:
        code, err = self.check(row("S1", "2.5 - 10.0", good("a" * 80)), cps="6")
        self.assertEqual(code, 0)
        self.assertIn("total narration", err)

    def test_non_positive_cps_is_a_usage_error(self) -> None:
        code, _ = self.check(row("S1", "2.5 - 7.0", good()), cps="0")
        self.assertEqual(code, 2)


class LeakMatchTests(unittest.TestCase):
    """leak_matches says where; strings the repo leak scan flags are joined here."""

    def spans(self, text: str) -> list[tuple[str, str]]:
        return [(k, text[s:e]) for k, s, e in cues.leak_matches(text)]

    def test_an_email_is_one_span_with_no_domain_inside_it(self) -> None:
        self.assertEqual(
            self.spans("Contact ops@example.com now"), [("email", "ops@example.com")]
        )

    def test_punctuation_around_an_email_or_url_is_trimmed(self) -> None:
        self.assertEqual(
            self.spans("(ops@example.com)."), [("email", "ops@example.com")]
        )
        self.assertEqual(
            self.spans("see https://x.example.com/a, ok"),
            [("url", "https://x.example.com/a")],
        )

    def test_token_shapes(self) -> None:
        tokens = [
            "ghp_" + "Ab2Cd3Ef4Gh5Jk6Mn7Pq8Rs9TvWx2Yz3KmNp",
            "github_pat_" + "11ABCDEFG0abcdefghij_klmnopqrst",
            "sk-" + "proj1234abcd5678efgh",
            "sk_" + "a1" * 16,
            "AKIA" + "ABCDEFGH23456789",
            "xoxb-" + "1234567890-abcdefghij",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcdefghij",
            "Bearer " + "abcdefgh12345678xyz",
            "A1b2C3d4" * 6,
            "0123456789abcdef" * 2,
        ]
        for token in tokens:
            self.assertEqual(self.spans(f"key {token} end"), [("token", token)], token)

    def test_home_folder_and_tilde_paths(self) -> None:
        paths = [
            "/" + "Users/alex/Desktop/plan.txt",
            "/" + "home/alex/notes",
            "C:" + "\\Users\\alex\\Desktop",
            "~" + "/Documents/plan.txt",
            "$HOME" + "/notes.txt",
        ]
        for path in paths:
            self.assertEqual(self.spans(f"open {path}"), [("path", path)], path)

    def test_url_ip_host_and_domain(self) -> None:
        self.assertEqual(
            self.spans("at https://x.example.com/a ok"),
            [("url", "https://x.example.com/a")],
        )
        self.assertEqual(self.spans("up on 10.0.0.12 now"), [("ip", "10.0.0.12")])
        self.assertEqual(self.spans("localhost:3000"), [("host", "localhost:3000")])
        self.assertEqual(
            self.spans("api.tidy-internal.dev:8443"),
            [("host", "api.tidy-internal.dev:8443")],
        )
        self.assertEqual(
            self.spans("reach studio" + ".local now"), [("host", "studio" + ".local")]
        )
        self.assertEqual(self.spans("Node.js 22 ready"), [("domain", "Node.js")])

    def test_ordinary_text_has_no_matches(self) -> None:
        for text in ("Drag. Done.", "Tuesday, 14 May", "10:30", "Step 3:30"):
            self.assertEqual(cues.leak_matches(text), [], text)

    def test_spans_never_overlap_and_come_in_text_order(self) -> None:
        text = "a ops@example.com b Node.js c 10.0.0.12 d"
        found = cues.leak_matches(text)
        self.assertEqual([k for k, _, _ in found], ["email", "domain", "ip"])
        self.assertTrue(
            all(a[2] <= b[1] for a, b in zip(found, found[1:], strict=False))
        )

    def test_leaks_is_unchanged(self) -> None:
        self.assertEqual(cues.leaks("Node.js"), ["a domain name"])
        self.assertEqual(cues.leaks("Drag. Done."), [])


if __name__ == "__main__":
    unittest.main()
