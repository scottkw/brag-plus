"""Tests for timing.py: transcribe argv, word check, placement, WebVTT and lanes."""

import contextlib
import importlib.util
import io
import json
import os
import random
import re
import stat
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "timing.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("timing", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


timing = _load()


def run_main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        code = int(timing.main(argv))
    return code, err.getvalue()


def make_cue(
    cue_id: str, target_start: float, text: str = "Hello there."
) -> dict[str, Any]:
    return {
        "id": cue_id,
        "scene": f"S{cue_id[1:]}",
        "target_start": target_start,
        "target_end": target_start + 4.0,
        "text": text,
    }


def make_words(cue: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"text": w, "start": 0.1 * i, "end": 0.1 * i + 0.08}
        for i, w in enumerate(cue["text"].split())
    ]


def random_timing(seed: int, bed: float = 0.30, duck: float = 0.10) -> dict[str, Any]:
    rng = random.Random(seed)
    cues, durations, words = [], {}, {}
    target = 2.5
    for n in range(1, rng.randint(1, 8) + 1):
        cue = make_cue(f"C{n}", round(target, 3))
        cues.append(cue)
        durations[cue["id"]] = round(rng.uniform(1.5, 6.0), 3)
        words[cue["id"]] = make_words(cue)
        target += rng.uniform(1.0, 9.0)
    doc: dict[str, Any] = timing.place_cues(cues, durations, words, 2.5, 20.0)
    return doc


def lane_at(points: list[dict[str, float]], t: float) -> float:
    for a, b in zip(points, points[1:], strict=False):
        if a["t"] <= t <= b["t"]:
            return a["v"] + (b["v"] - a["v"]) * (t - a["t"]) / (b["t"] - a["t"])
    raise AssertionError(f"t={t} outside the lane")


class Transcribe(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.run_dir, self.skill, self.data = root / "run", root / "skill", root / "d"
        for d in (self.run_dir / "voice", self.skill / "scripts", self.data):
            d.mkdir(parents=True)
        self.log = root / "argv.log"
        stub = self.skill / "scripts" / "hf.sh"
        stub.write_text(
            "#!/usr/bin/env bash\n"
            'printf "%s\\n" "$@" >> "$STUB_LOG"; echo "--" >> "$STUB_LOG"\n'
            'while [ $# -gt 0 ]; do [ "$1" = -d ] && out="$2"; shift; done\n'
            'if [ -n "${STUB_WORDS:-}" ]; then\n'
            '  printf "%s" "$STUB_WORDS" > "$out/transcript.json"\n'
            "fi\n",
            encoding="utf-8",
        )
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        cues = {"cues": [make_cue("C1", 2.5), make_cue("C2", 7.0)]}
        (self.run_dir / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
        for cue_id in ("C1", "C2"):
            (self.run_dir / "voice" / f"{cue_id}.wav").write_bytes(b"RIFF")
        os.environ["STUB_LOG"] = str(self.log)
        self.addCleanup(os.environ.pop, "STUB_LOG", None)
        self.addCleanup(os.environ.pop, "STUB_WORDS", None)

    def argv(self, *extra: str) -> list[str]:
        return [
            *("transcribe", "--data", str(self.data)),
            *("--skill", str(self.skill), "--run", str(self.run_dir), *extra),
        ]

    def calls(self) -> list[list[str]]:
        text = self.log.read_text(encoding="utf-8")
        return [c.split("\n")[:-1] for c in text.split("--\n") if c]

    def test_one_call_per_cue_with_its_own_folder_and_no_install(self) -> None:
        os.environ["STUB_WORDS"] = '[{"text":"Hi","start":0,"end":0.2,"id":"w0"}]'
        code, _ = run_main(self.argv())
        self.assertEqual(code, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        for cue_id, call in zip(("C1", "C2"), calls, strict=True):
            self.assertIn("transcribe", call)
            self.assertIn(str(self.run_dir / "voice" / f"{cue_id}.wav"), call)
            self.assertEqual(call[call.index("--model") + 1], "small.en")
            self.assertIn("--no-runtime-install", call)
            self.assertIn("--json", call)
            words_dir = str(self.run_dir / "voice" / "words" / cue_id)
            self.assertEqual(call[call.index("-d") + 1], words_dir)

    def test_only_transcribes_that_cue(self) -> None:
        os.environ["STUB_WORDS"] = '[{"text":"Hi","start":0,"end":0.2,"id":"w0"}]'
        self.assertEqual(run_main(self.argv("--only", "C2"))[0], 0)
        self.assertEqual(len(self.calls()), 1)

    def test_empty_transcript_exits_1(self) -> None:
        os.environ["STUB_WORDS"] = "[]"
        self.assertEqual(run_main(self.argv())[0], 1)

    def test_stale_transcript_is_not_accepted(self) -> None:
        stale = self.run_dir / "voice" / "words" / "C1"
        stale.mkdir(parents=True)
        (stale / "transcript.json").write_text('[{"text":"old"}]', encoding="utf-8")
        os.environ.pop("STUB_WORDS", None)  # the stub writes nothing
        self.assertEqual(run_main(self.argv("--only", "C1"))[0], 1)


class CheckWords(unittest.TestCase):
    def check(self, script: str, heard: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "voice" / "words" / "C1").mkdir(parents=True)
            cues = {"cues": [make_cue("C1", 2.5, script)]}
            (run / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
            words = [{"text": w, "start": 0, "end": 0.1} for w in heard.split()]
            path = run / "voice" / "words" / "C1" / "transcript.json"
            path.write_text(json.dumps(words), encoding="utf-8")
            self.assertEqual(run_main(["check-words", "--run", str(run)])[0], 0)
            out: dict[str, Any] = json.loads(
                (run / "voice" / "word-check.json").read_text(encoding="utf-8")
            )
            return out

    def test_exact_transcript_is_clean(self) -> None:
        doc = self.check("Tidy shows it, today.", "tidy shows it today")
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["threshold"], 0.3)
        cue = doc["cues"][0]
        self.assertEqual(set(cue), {"id", "wer", "flagged", "heard"})
        self.assertEqual((cue["wer"], cue["flagged"]), (0, False))

    def test_two_of_five_wrong_is_flagged(self) -> None:
        cue = self.check("one two three four five", "one too three for five")["cues"][0]
        self.assertAlmostEqual(cue["wer"], 0.4)
        self.assertTrue(cue["flagged"])
        self.assertEqual(cue["heard"], "one too three for five")

    def test_one_of_five_wrong_is_not_flagged(self) -> None:
        cue = self.check("one two three four five", "one two tree four five")["cues"][0]
        self.assertFalse(cue["flagged"])

    def test_wer_counts_dropped_and_inserted_words(self) -> None:
        self.assertEqual(timing.word_error_rate(["a", "b", "c"], ["a", "c"]), 1 / 3)
        self.assertEqual(timing.word_error_rate(["a"], ["a", "b"]), 1.0)

    def test_normalize_drops_punctuation_and_case(self) -> None:
        self.assertEqual(
            timing.normalize_words("Don't STOP, drag-and-drop!"),
            ["dont", "stop", "drag", "and", "drop"],
        )


class Place(unittest.TestCase):
    def place(self, targets: list[float], durations: list[float]) -> dict[str, Any]:
        cues = [make_cue(f"C{i + 1}", t) for i, t in enumerate(targets)]
        dur = {c["id"]: d for c, d in zip(cues, durations, strict=True)}
        words = {c["id"]: make_words(c) for c in cues}
        out: dict[str, Any] = timing.place_cues(cues, dur, words, 2.5, 12.0)
        return out

    def test_scene_id_that_is_not_a_safe_name_is_refused(self) -> None:
        cue = make_cue("C1", 2.5)
        cue["scene"] = '../../x/S 1" onload="'
        with self.assertRaisesRegex(ValueError, "scene id"):
            timing.place_cues([cue], {"C1": 3.0}, {"C1": make_words(cue)}, 2.5, 12.0)

    def test_first_cue_starts_after_intro_lead(self) -> None:
        self.assertEqual(self.place([2.5], [3.0])["cues"][0]["start"], 2.65)

    def test_crowded_cue_starts_after_previous_end_plus_gap(self) -> None:
        cues = self.place([2.5, 4.0], [3.0, 2.0])["cues"]
        self.assertAlmostEqual(cues[1]["start"], cues[0]["end"] + 0.25)

    def test_relaxed_cue_starts_at_target_plus_lead(self) -> None:
        self.assertEqual(self.place([2.5, 9.0], [3.0, 2.0])["cues"][1]["start"], 9.3)

    def test_scene_windows_and_video_end(self) -> None:
        doc = self.place([2.5, 9.0], [3.0, 2.0])
        c1, c2 = doc["cues"]
        s1, s2 = doc["scenes"]
        self.assertEqual(s1["start"], round(c1["start"] - 0.3, 3))
        self.assertEqual(s1["end"], s2["start"])
        self.assertEqual(s2["start"], round(c2["start"] - 0.3, 3))
        self.assertEqual(s2["end"], doc["video_end"])
        self.assertEqual(doc["video_end"], round(c2["end"] + 2.0, 3))
        self.assertEqual(s1["composition"], "scene-s1")

    def test_word_times_are_absolute(self) -> None:
        cue = self.place([2.5], [3.0])["cues"][0]
        self.assertEqual(cue["words"][1]["start"], round(cue["start"] + 0.1, 3))

    def test_overrun_is_reported_and_not_moved(self) -> None:
        doc = self.place([2.5, 4.0], [5.0, 2.0])
        first = doc["drift"]["per_scene"][0]
        self.assertGreater(first["overrun"], 0)
        self.assertEqual(doc["cues"][0]["start"], 2.65)  # never retimed
        self.assertEqual(
            doc["drift"]["video_end_minus_requested"], round(doc["video_end"] - 12.0, 3)
        )
        self.assertEqual(first["target_start"], 2.5)

    def test_mismatched_ids_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "voice").mkdir()
            cues = {"cues": [make_cue("C1", 2.5), make_cue("C2", 7.0)]}
            (run / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
            dur = {
                "cues": [{"id": "C1", "duration": 3.0}, {"id": "C9", "duration": 3.0}]
            }
            (run / "voice" / "durations.json").write_text(
                json.dumps(dur), encoding="utf-8"
            )
            code, err = run_main(
                ["place", "--run", str(run), "--intro", "2.5", "--length", "12"]
            )
            self.assertEqual(code, 1)
            self.assertIn("C2", err)


class Vtt(unittest.TestCase):
    def render(self, texts: list[str], starts: list[float], durs: list[float]) -> str:
        cues = [
            {"id": f"C{i + 1}", "start": s, "duration": d}
            for i, (s, d) in enumerate(zip(starts, durs, strict=True))
        ]
        by_id = {f"C{i + 1}": t for i, t in enumerate(texts)}
        out: str = timing.vtt_text(by_id, cues)
        return out

    def test_header_stamps_and_end_rule(self) -> None:
        text = self.render(["One.", "Two."], [2.65, 5.9], [3.0, 2.0])
        self.assertTrue(text.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:02.650 --> 00:00:05.850\nOne.", text)  # +0.2 stops at 5.85
        self.assertIn("00:00:05.900 --> 00:00:08.100\nTwo.", text)

    def test_end_is_capped_by_next_start(self) -> None:
        text = self.render(["One.", "Two."], [2.0, 5.1], [3.0, 1.0])
        self.assertIn("00:00:02.000 --> 00:00:05.100\nOne.", text)

    def test_stamp_past_an_hour(self) -> None:
        self.assertEqual(timing.vtt_time(3725.5), "01:02:05.500")

    def test_text_is_escaped(self) -> None:
        text = self.render(["A & B <i> C"], [1.0], [1.0])
        self.assertIn("A &amp; B &lt;i&gt; C", text)

    def test_long_cue_wraps_to_two_lines_of_42(self) -> None:
        line = (
            "Tidy keeps tasks in one list for today, "
            "and it syncs them to every device you own."
        )
        lines = self.render([line], [1.0], [1.0]).split("\n")[3:5]
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(len(x) <= 42 for x in lines))
        self.assertEqual(" ".join(lines), line)

    def test_split_prefers_the_clause_boundary(self) -> None:
        text = "Tidy shows today, and every task you add syncs everywhere."
        first, second = timing.wrap(text)
        self.assertTrue(first.endswith(","))
        self.assertTrue(len(first) <= 42 and len(second) <= 42)

    def test_cue_that_cannot_wrap_names_the_cue(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            self.render(["word " * 20], [1.0], [1.0])
        self.assertIn("C1", str(ctx.exception))

    def test_cli_exit_1_when_a_cue_cannot_wrap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            long = {"cues": [make_cue("C1", 2.5, "word " * 20)]}
            (run / "cues.json").write_text(json.dumps(long), encoding="utf-8")
            placed = {"cues": [{"id": "C1", "start": 2.65, "duration": 3.0}]}
            (run / "timing.json").write_text(json.dumps(placed), encoding="utf-8")
            self.assertEqual(run_main(["vtt", "--run", str(run)])[0], 1)

    def test_text_comes_from_the_script_not_the_transcript(self) -> None:
        self.assertNotIn(
            "transcript",
            SCRIPT.read_text(encoding="utf-8")
            .split("def vtt_text")[1]
            .split("def ")[0],
        )


class Lanes(unittest.TestCase):
    SEEDS = range(25)

    def lane(
        self, seed: int, bed: float = 0.30, duck: float = 0.10
    ) -> tuple[dict[str, Any], list[dict[str, float]]]:
        doc = random_timing(seed)
        return doc, timing.lane_points(doc, bed, duck)

    def test_shape_limits_and_ends(self) -> None:
        for seed in self.SEEDS:
            doc, pts = self.lane(seed)
            times = [p["t"] for p in pts]
            self.assertTrue(
                all(b > a for a, b in zip(times, times[1:], strict=False)), seed
            )
            self.assertLessEqual(len(pts), 512)
            self.assertEqual(pts[0], {"t": 0.0, "v": 0.0})
            self.assertEqual(pts[-1], {"t": doc["video_end"], "v": 0.0})

    def test_bed_is_reached_by_the_end_of_the_intro(self) -> None:
        for seed in self.SEEDS:
            doc, pts = self.lane(seed, 0.45)
            self.assertIn(0.45, [p["v"] for p in pts if p["t"] <= doc["intro"]], seed)

    def test_value_is_bed_at_intro_end_when_cue_one_has_room(self) -> None:
        pts = timing.lane_points(
            {"intro": 2.5, "video_end": 9.0, "cues": [{"start": 3.0, "end": 7.0}]},
            0.3,
            0.1,
        )
        self.assertEqual(lane_at(pts, 2.5), 0.3)

    def test_duck_holds_across_every_cue(self) -> None:
        for seed in self.SEEDS:
            doc, pts = self.lane(seed)
            for cue in doc["cues"]:
                for t in (cue["start"], (cue["start"] + cue["end"]) / 2, cue["end"]):
                    self.assertAlmostEqual(lane_at(pts, t), 0.10, msg=f"{seed} {t}")

    def test_no_recovery_across_gaps_of_a_second_or_less(self) -> None:
        checked = 0
        for seed in self.SEEDS:
            doc, pts = self.lane(seed)
            for a, b in zip(doc["cues"], doc["cues"][1:], strict=False):
                if b["start"] - a["end"] <= 1.0:
                    checked += 1
                    for k in range(11):
                        t = a["end"] + (b["start"] - a["end"]) * k / 10
                        self.assertAlmostEqual(lane_at(pts, t), 0.10, msg=f"{seed} {t}")
        self.assertGreater(checked, 0)

    def test_recovery_happens_across_longer_gaps(self) -> None:
        recovered = 0
        for seed in self.SEEDS:
            doc, pts = self.lane(seed)
            for a, b in zip(doc["cues"], doc["cues"][1:], strict=False):
                if b["start"] - a["end"] > 1.0:
                    recovered += 1
                    self.assertAlmostEqual(
                        lane_at(pts, (a["end"] + b["start"]) / 2), 0.30
                    )
        self.assertGreater(recovered, 0)

    def test_no_recovery_after_the_last_cue_and_fade_starts_1_5_before_end(
        self,
    ) -> None:
        for seed in self.SEEDS:
            doc, pts = self.lane(seed)
            last, end = doc["cues"][-1], doc["video_end"]
            for k in range(11):
                t = last["end"] + (end - 1.5 - last["end"]) * k / 10
                self.assertAlmostEqual(lane_at(pts, t), 0.10, msg=f"{seed} {t}")
            self.assertIn({"t": round(end - 1.5, 3), "v": 0.10}, pts)

    def test_levels_come_from_the_arguments(self) -> None:
        for seed in self.SEEDS:
            _, pts = self.lane(seed, 0.55, 0.05)
            self.assertEqual({p["v"] for p in pts}, {0.0, 0.55, 0.05})

    def test_too_many_points_is_an_error(self) -> None:
        cues = [{"start": 3.0 + 3.0 * i, "end": 4.0 + 3.0 * i} for i in range(200)]
        doc = {"intro": 2.5, "video_end": 700.0, "cues": cues}
        with self.assertRaises(ValueError):
            timing.lane_points(doc, 0.3, 0.1)

    def test_duck_above_bed_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "timing.json").write_text(
                json.dumps(random_timing(1)), encoding="utf-8"
            )
            code, _ = run_main(
                ["lanes", "--run", str(run), "--bed", "0.1", "--duck", "0.3"]
            )
            self.assertEqual(code, 1)


class Hygiene(unittest.TestCase):
    def test_no_shell_strings_and_install_flag_present(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"shell\s*=\s*True|os\.system", text))
        self.assertIn("--no-runtime-install", text)


if __name__ == "__main__":
    unittest.main()
