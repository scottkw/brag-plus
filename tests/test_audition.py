"""Tests for audition.py: lineup, make, play, pick (no Kokoro, network or audio)."""

import contextlib
import io
import json
import os
import stat
import wave
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from test_eleven import ELEVEN_VOICE, FAKE_KEY, SCRIPTS, ElevenCase, eleven, load, sha

audition = load("audition_under_test", SCRIPTS / "audition.py")
KOKORO_VOICE = {"provider": "kokoro", "voice": "am_puck", "speed": 0.9, "model": None}
LINE = "Drag a task. Done."
VOICES: dict[str, Any] = {
    "schema_version": 1,
    "voices": [
        {"voice_id": "VoiceAaa111", "name": "Adam", "category": "premade",
         "labels": {"gender": "male", "use_case": "narration"}},
        {"voice_id": "VoiceBbb222", "name": "Bella", "category": "premade",
         "labels": {"gender": "female", "use_case": "conversational"}},
        {"voice_id": "VoiceCcc333", "name": "Sam", "category": "premade",
         "labels": {"gender": "male", "use_case": "social media"}},
    ],
}  # fmt: skip


def write_wav(path: Path, seconds: float = 0.4) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(48000)
        handle.writeframes(b"\x00\x00" * int(48000 * seconds))


class FakeSynth(ModuleType):
    """Stands in for synth.py: writes a known wav and records how it was called."""

    def __init__(self) -> None:
        super().__init__("fake_synth")
        self.PINS: dict[Path, str] = {}
        self.problem: str | None = None
        self.calls: list[tuple[str, float, str]] = []

    def check_models(self, data: Path, pins: dict[Path, str]) -> str | None:
        return self.problem

    def synthesize(
        self,
        cues: list[dict[str, Any]],
        data: Path,
        out: Path,
        voice: str,
        speed: float,
    ) -> tuple[list[object], dict[str, str]]:
        self.calls.append((voice, speed, cues[0]["text"]))
        write_wav(out / f"{cues[0]['id']}.wav")
        return [], {}


class AuditionCase(ElevenCase):
    def setUp(self) -> None:
        super().setUp()
        self.fake = FakeSynth()
        patcher = mock.patch.object(audition, "synth", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def prepare(
        self, voices: dict[str, Any] | None = None, voice: dict[str, Any] | None = None
    ) -> None:
        self.write_run([LINE, "Second line."], voice=voice or KOKORO_VOICE)
        if voices is not None:
            (self.run_dir / "voice").mkdir(exist_ok=True)
            (self.run_dir / "voice" / "elevenlabs-voices.json").write_text(
                json.dumps(voices)
            )

    def audition(self, *argv: str, key: bool = True) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        env = dict(os.environ)
        if not key:
            env.pop("ELEVENLABS_API_KEY", None)
        with mock.patch.dict(os.environ, env, clear=True):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = int(audition.main(list(argv), client_factory=self.client))
        return code, out.getvalue(), err.getvalue()

    def common(self) -> list[str]:
        return ["--data", str(self.data), "--run", str(self.run_dir)]

    def lineup(self, key: bool = True) -> dict[str, Any]:
        code, _, err = self.audition("lineup", *self.common(), key=key)
        self.assertEqual((code, err), (0, ""))
        doc: dict[str, Any] = json.loads(
            (self.run_dir / "audition" / "lineup.json").read_text()
        )
        return doc


class Lineup(AuditionCase):
    def test_without_a_key_it_is_four_kokoro_voices_and_never_names_elevenlabs(
        self,
    ) -> None:
        self.prepare(voices=VOICES)  # a voices file alone does not add anything
        code, out, _ = self.audition("lineup", *self.common(), key=False)
        self.assertEqual(code, 0)
        doc = json.loads((self.run_dir / "audition" / "lineup.json").read_text())
        self.assertEqual(doc["line"], LINE)
        self.assertEqual(
            [(e["n"], e["provider"], e["voice"]) for e in doc["entries"]],
            [(1, "kokoro", "am_puck"), (2, "kokoro", "am_michael"),
             (3, "kokoro", "bm_george"), (4, "kokoro", "af_heart")],
        )  # fmt: skip
        self.assertNotIn("elevenlabs", out.lower())

    def test_with_a_key_two_premade_voices_are_added_deterministically(self) -> None:
        self.prepare(voices=VOICES)
        doc = self.lineup()
        eleven_entries = doc["entries"][4:]
        self.assertEqual(len(doc["entries"]), 6)
        # Adam is the male narration voice; the next in listing order is second.
        self.assertEqual(
            [e["voice"] for e in eleven_entries], ["VoiceAaa111", "VoiceBbb222"]
        )
        self.assertEqual({e["provider"] for e in eleven_entries}, {"elevenlabs"})
        self.assertEqual(self.lineup(), doc)
        code, out, _ = self.audition("lineup", *self.common())
        self.assertIn(f"{2 * len(LINE)} characters", out)
        self.assertIn("USD", out)

    def test_a_listing_of_one_voice_gives_five_entries(self) -> None:
        self.prepare(voices={"schema_version": 1, "voices": VOICES["voices"][:1]})
        self.assertEqual(len(self.lineup()["entries"]), 5)

    def test_a_key_without_a_voices_file_adds_a_note(self) -> None:
        self.prepare()
        code, out, _ = self.audition("lineup", *self.common())
        self.assertEqual(code, 0)
        self.assertEqual(
            len(
                json.loads((self.run_dir / "audition" / "lineup.json").read_text())[
                    "entries"
                ]
            ),
            4,
        )
        self.assertIn("eleven.py voices", out)


class Make(AuditionCase):
    def test_kokoro_samples_use_the_interview_speed_and_leave_no_temp_folder(
        self,
    ) -> None:
        self.prepare()
        self.lineup()
        code, out, _ = self.audition("make", *self.common())
        self.assertEqual(code, 0)
        self.assertEqual(
            self.fake.calls,
            [
                (v, 0.9, LINE)
                for v in ("am_puck", "am_michael", "bm_george", "af_heart")
            ],
        )
        names = sorted(p.name for p in (self.run_dir / "audition").iterdir())
        self.assertEqual(
            names,
            ["01-kokoro-am_puck.wav", "02-kokoro-am_michael.wav",
             "03-kokoro-bm_george.wav", "04-kokoro-af_heart.wav", "lineup.json"],
        )  # fmt: skip
        self.assertIn(str(self.run_dir / "audition" / "01-kokoro-am_puck.wav"), out)

    def test_a_lineup_edited_to_walk_out_of_the_folder_is_refused_before_any_write(
        self,
    ) -> None:
        self.prepare()
        doc = self.lineup()
        victim = Path(self.tmp.name) / "victim"
        victim.mkdir()
        (victim / "keep.txt").write_text("keep")
        bad_entries = [
            {**doc["entries"][0], "voice": "a/../../victim"},
            {**doc["entries"][0], "voice": "am_puck", "n": "1/../../x"},
            {**doc["entries"][0], "provider": "elevenlabs", "voice": "../x"},
            {
                **doc["entries"][0],
                "provider": "elevenlabs",
                "voice": "Voice1",
                "model": "eleven_made_up",
            },
        ]
        for bad in bad_entries:
            (self.run_dir / "audition" / "lineup.json").write_text(
                json.dumps({**doc, "entries": [bad]})
            )
            for argv in (
                ("make", *self.common()),
                ("pick", "--run", str(self.run_dir), "--n", "1"),
            ):
                code, _, err = self.audition(*argv)
                self.assertEqual(code, 1, (bad, err))
                self.assertIn("lineup.json", err)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual((victim / "keep.txt").read_text(), "keep")
        self.assertEqual(self.server.requests, [])

    def test_a_missing_model_exits_3(self) -> None:
        self.prepare()
        self.lineup()
        self.fake.problem = "synth: missing model; run the setup stage"
        code, _, err = self.audition("make", *self.common())
        self.assertEqual((code, self.fake.calls), (3, []))
        self.assertIn("setup stage", err)

    def test_elevenlabs_samples_need_the_exact_count_and_share_the_production_cache(
        self,
    ) -> None:
        self.prepare(voices=VOICES)
        self.lineup()
        code, _, err = self.audition("make", *self.common(), "--approved-chars", "5")
        self.assertEqual(code, 1)
        self.assertIn("nothing was made", err)
        self.assertEqual((self.server.requests, self.fake.calls), ([], []))
        code, out, _ = self.audition(
            "make", *self.common(), "--approved-chars", str(2 * len(LINE))
        )
        self.assertEqual(code, 0)
        self.assertEqual(self.server.tts_count, 2)
        self.assertIn("05-elevenlabs-VoiceAaa111.wav", out)
        self.assertTrue(
            (self.run_dir / "audition" / "06-elevenlabs-VoiceBbb222.wav").is_file()
        )
        # Production uses the same key for cue C1 with the picked voice: a hit.
        cue = {"id": "C1", "text": LINE}
        items = eleven.plan_cues(
            self.data / "cache" / "elevenlabs",
            self.run_dir / "voice",
            [cue],
            "VoiceAaa111",
            "eleven_v4",
            1.0,
            {},
        )
        self.assertEqual([i.state for i in items], ["cached"])

    def test_without_approval_only_kokoro_samples_are_made(self) -> None:
        self.prepare(voices=VOICES)
        self.lineup()
        code, out, _ = self.audition("make", *self.common())
        self.assertEqual((code, self.server.requests), (0, []))
        self.assertIn("Kokoro samples only", out)
        self.assertEqual(len(list((self.run_dir / "audition").glob("*.wav"))), 4)


class Play(AuditionCase):
    def fake_afplay(self, script: str, mkdir: bool = True) -> dict[str, str]:
        bindir = Path(self.tmp.name) / "bin"
        bindir.mkdir(exist_ok=True)
        if script:
            exe = bindir / "afplay"
            exe.write_text(f"#!/bin/sh\n{script}\n")
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        return {"PATH": f"{bindir}:/bin:/usr/bin" if script else str(bindir)}

    def samples(self, seconds: float = 0.4) -> list[Path]:
        folder = self.run_dir / "audition"
        folder.mkdir(exist_ok=True)
        paths = [folder / "01-kokoro-am_puck.wav", folder / "02-kokoro-am_michael.wav"]
        for path in paths:
            write_wav(path, seconds)
        return paths

    def play(self, env: dict[str, str]) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out):
            code = int(
                audition.main(["play", "--run", str(self.run_dir), "--gap", "0"])
            )
        return code, out.getvalue()

    def test_a_player_that_takes_the_sample_time_counts_as_played(self) -> None:
        paths = self.samples()
        code, out = self.play(self.fake_afplay("sleep 0.3"))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("played "), 2)
        self.assertNotIn("could not play", out)
        for path in paths:
            self.assertIn(str(path), out)

    def test_a_failing_player_is_reported_and_every_path_still_listed(self) -> None:
        paths = self.samples()
        code, out = self.play(self.fake_afplay("exit 1"))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("could not play aloud:"), 2)
        self.assertEqual(sum(str(p) in out for p in paths), 2)

    def test_no_player_at_all_is_reported_the_same_way(self) -> None:
        self.samples()
        code, out = self.play(self.fake_afplay(""))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("could not play aloud:"), 2)

    def test_a_player_that_returns_at_once_for_a_long_sample_is_not_played(
        self,
    ) -> None:
        self.samples(seconds=2.0)
        code, out = self.play(self.fake_afplay("exit 0"))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("could not play aloud:"), 2)


class Pick(AuditionCase):
    def test_a_kokoro_pick_keeps_the_interview_speed(self) -> None:
        self.prepare(voices=VOICES)
        self.lineup()
        code, _, _ = self.audition("pick", "--run", str(self.run_dir), "--n", "2")
        self.assertEqual(code, 0)
        voice = json.loads((self.run_dir / "run.json").read_text())["interview"][
            "voice"
        ]
        self.assertEqual(
            voice,
            {"provider": "kokoro", "voice": "am_michael", "speed": 0.9, "model": None},
        )

    def test_an_elevenlabs_pick_records_the_id_speed_and_model(self) -> None:
        self.prepare(voices=VOICES)
        self.lineup()
        code, _, _ = self.audition("pick", "--run", str(self.run_dir), "--n", "6")
        self.assertEqual(code, 0)
        voice = json.loads((self.run_dir / "run.json").read_text())["interview"][
            "voice"
        ]
        self.assertEqual(
            voice,
            {
                "provider": "elevenlabs",
                "voice": "VoiceBbb222",
                "speed": 1.0,
                "model": "eleven_v4",
            },
        )

    def test_picking_back_to_kokoro_from_elevenlabs_uses_the_kokoro_default_speed(
        self,
    ) -> None:
        self.prepare(voices=VOICES, voice=ELEVEN_VOICE)
        self.lineup()
        self.audition("pick", "--run", str(self.run_dir), "--n", "1")
        voice = json.loads((self.run_dir / "run.json").read_text())["interview"][
            "voice"
        ]
        self.assertEqual((voice["provider"], voice["speed"]), ("kokoro", 0.95))

    def test_a_pick_out_of_range_exits_1_and_changes_nothing(self) -> None:
        self.prepare()
        self.lineup()
        before = (self.run_dir / "run.json").read_bytes()
        for n in ("0", "5"):
            code, _, err = self.audition("pick", "--run", str(self.run_dir), "--n", n)
            self.assertEqual(code, 1)
            self.assertIn("pick 1 to 4", err)
        self.assertEqual((self.run_dir / "run.json").read_bytes(), before)
        self.assertEqual(sha(self.run_dir / "run.json"), sha(self.run_dir / "run.json"))
        self.assertNotIn(
            FAKE_KEY, (self.run_dir / "audition" / "lineup.json").read_text()
        )
