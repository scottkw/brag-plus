"""Tests for eleven.py against the stdlib mock server (no network, no real key)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "skills" / "brag-plus" / "scripts"
FAKE_KEY = "test-key-not-a-real-key-0001"


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


eleven = load("eleven_under_test", SCRIPTS / "eleven.py")
manifest = load("manifest_for_eleven_tests", SCRIPTS / "manifest.py")
timing = load("timing_for_eleven_tests", SCRIPTS / "timing.py")
mock_server = load("mock_eleven_server", TESTS / "mock_eleven_server.py")


def make_mp3(path: Path) -> None:
    """0.3 s silence, 0.6 s tone, 0.3 s silence."""
    graph = (
        "anullsrc=r=44100:cl=mono:d=0.3[a];sine=f=440:d=0.6:r=44100[b];"
        "anullsrc=r=44100:cl=mono:d=0.3[c];[a][b][c]concat=n=3:v=0:a=1"
    )
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-filter_complex", graph]
        + ["-ac", "1", "-c:a", "libmp3lame", "-b:a", "128k", str(path)],
        check=True,
    )


def probe(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=channels,sample_rate"]
        + ["-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    stream: dict[str, Any] = json.loads(out)["streams"][0]
    return stream


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interview(voice: dict[str, Any]) -> dict[str, Any]:
    return {
        "topic": "Tidy",
        "tone": "default",
        "tone_words": None,
        "visual_mode": "mockup",
        "voice": voice,
        "length_s": 30,
        "formats": ["16:9"],
        "series": False,
        "site_url": None,
    }


ELEVEN_VOICE = {
    "provider": "elevenlabs",
    "voice": "VoiceAaa111",
    "speed": 1.0,
    "model": "eleven_v4",
}


class ElevenCase(unittest.TestCase):
    """A temp data dir, a temp run and a mock server per test."""

    mp3_dir: tempfile.TemporaryDirectory[str]
    mp3: bytes

    @classmethod
    def setUpClass(cls) -> None:
        cls.mp3_dir = tempfile.TemporaryDirectory()
        path = Path(cls.mp3_dir.name) / "tone.mp3"
        make_mp3(path)
        cls.mp3 = path.read_bytes()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.mp3_dir.cleanup()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data = root / "data"
        self.run_dir = root / "run"
        self.data.mkdir()
        self.run_dir.mkdir()
        self.server = mock_server.MockEleven(self.mp3)
        self.base = self.server.start()
        self.sleeps: list[float] = []
        patcher = mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": FAKE_KEY})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.server.stop)

    def client(self, key: str) -> Any:  # noqa: ANN401
        return eleven.Client(key, base_url=self.base, sleep=self.sleeps.append)

    def write_run(
        self,
        texts: list[str],
        voice: dict[str, Any] | None = None,
        block: dict[str, Any] | None = None,
    ) -> None:
        doc = {
            "schema_version": manifest.SCHEMA_VERSION,
            "slug": "tidy",
            "created": "2026-11-29",
            "interview": interview(voice or ELEVEN_VOICE),
            "resolved": None,
            "elevenlabs": block,
            "series_clip": None,
            "wiring": None,
            "leaks": [],
            "stages": [],
        }
        manifest.write_doc(self.run_dir, doc)
        cues = [
            {"id": f"C{i}", "scene": f"S{i}", "text": t, "target_start": float(i)}
            for i, t in enumerate(texts, start=1)
        ]
        (self.run_dir / "cues.json").write_text(json.dumps({"cues": cues}))

    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = int(eleven.main(list(argv), client_factory=self.client))
        return code, out.getvalue(), err.getvalue()

    def synth(self, approved: int, *extra: str) -> tuple[int, str, str]:
        return self.cli(
            *("synth", "--data", str(self.data), "--run", str(self.run_dir)),
            *("--approved-chars", str(approved), *extra),
        )

    def durations(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads(
            (self.run_dir / "voice" / "durations.json").read_text()
        )
        return doc


class Tracer(ElevenCase):
    def test_two_cues_become_wavs_and_a_second_run_is_free(self) -> None:
        texts = ["Drag a task. Done.", "Tidy keeps it simple."]
        self.write_run(texts)
        code, out, err = self.synth(sum(len(t) for t in texts))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.server.tts_count, 2)
        for cue_id in ("C1", "C2"):
            wav = self.run_dir / "voice" / f"{cue_id}.wav"
            self.assertEqual(
                (probe(wav)["channels"], probe(wav)["sample_rate"]), (1, "48000")
            )
        doc = self.durations()
        self.assertEqual(doc["provider"], "elevenlabs")
        self.assertEqual(doc["voice"], "VoiceAaa111")
        cues = json.loads((self.run_dir / "cues.json").read_text())["cues"]
        durations = {c["id"]: c["duration"] for c in doc["cues"]}
        timing.check_ids(cues, durations)  # the timing stage accepts the ids
        # 0.6 s tone with the silences cut to 50 ms each: about 0.7 s.
        self.assertTrue(0.6 < durations["C1"] < 0.85, durations)
        before = {i: sha(self.run_dir / "voice" / f"{i}.wav") for i in ("C1", "C2")}
        record = doc["cues"][0]
        self.assertEqual(
            record["cache_key"],
            eleven.cache_key(
                "eleven_v4",
                "VoiceAaa111",
                texts[0],
                eleven.voice_settings(1.0),
                eleven.SEED,
            ),
        )
        self.assertTrue((self.data / "cache" / "elevenlabs").is_dir())

        code, out, err = self.synth(0)  # nothing left to bill
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.server.tts_count, 2)  # no new request
        after = {i: sha(self.run_dir / "voice" / f"{i}.wav") for i in ("C1", "C2")}
        self.assertEqual(before, after)

    def test_wrong_approved_chars_sends_nothing(self) -> None:
        self.write_run(["Drag a task. Done."])
        code, _, err = self.synth(3)
        self.assertEqual(code, 1)
        self.assertIn("nothing was sent", err)
        self.assertEqual(self.server.requests, [])
        self.assertFalse((self.run_dir / "voice").exists())


def tree_text(root: Path) -> str:
    """Every file name and every readable file's content under root, as one string."""
    parts = []
    for path in sorted(root.rglob("*")):
        parts.append(str(path))
        if path.is_file() and path.suffix in {".json", ".txt", ".vtt"}:
            parts.append(path.read_text(errors="replace"))
    return "\n".join(parts)


class PlanAndCost(unittest.TestCase):
    def test_commercial_status_table(self) -> None:
        def sub(tier: str, status: str) -> dict[str, str]:
            return {"tier": tier, "status": status}

        cs = eleven.commercial_status
        self.assertEqual(cs(sub("free", "free")), "not_commercial")
        self.assertEqual(cs(sub("trial", "active")), "not_commercial")
        self.assertEqual(cs(sub("grant_tier_1_2025_07_23", "active")), "not_commercial")
        self.assertEqual(cs(sub("grant_tier_2_2025_07_23", "active")), "not_commercial")
        self.assertEqual(cs(sub("creator", "trialing")), "not_commercial")
        self.assertEqual(cs(sub("creator", "free_disabled")), "not_commercial")
        self.assertEqual(cs(sub("creator", "active")), "commercial")
        self.assertEqual(cs(sub("creator", "past_due")), "unknown")
        self.assertEqual(cs(sub("creator", "incomplete")), "unknown")
        self.assertEqual(cs({"tier": "creator"}), "unknown")
        self.assertEqual(cs({"status": "active"}), "unknown")
        self.assertEqual(cs(None), "unknown")

    def test_count_chars_is_code_points_as_sent(self) -> None:
        self.assertEqual(eleven.count_chars(["Caf\u00e9"]), 4)
        self.assertEqual(eleven.count_chars(["Cafe\u0301"]), 5)  # no normalization
        self.assertEqual(eleven.count_chars(["a\U0001f600b", "cd"]), 5)

    def test_cost_is_rounded_up_micro_dollars(self) -> None:
        cost = eleven.cost_usd
        self.assertEqual(
            [cost(n) for n in (0, 1, 100, 600, 12500)],
            ["0.000", "0.001", "0.008", "0.048", "1.000"],
        )
        self.assertEqual(cost(600, "eleven_multilingual_v2"), "0.048")

    def test_warning_is_fixed_and_never_empty_unless_commercial(self) -> None:
        free = eleven.warning_text("free", "free", "not_commercial")
        self.assertIn(eleven.FREE_SENTENCE, free)
        self.assertIn(eleven.PAID_SENTENCE, free)
        self.assertIn("tier free, status free", free)
        self.assertIn("Kokoro", free)
        unknown = eleven.warning_text("unknown", "unknown", "unknown", "HTTP 401")
        self.assertIn("We could not confirm your plan: HTTP 401.", unknown)
        self.assertEqual(eleven.warning_text("creator", "active", "commercial"), "")

    def test_error_text_uses_status_and_code_only(self) -> None:
        body = b'{"detail":{"status":"model_not_found","message":"secret words"}}'
        self.assertEqual(eleven.error_code(body), "model_not_found")
        self.assertEqual(eleven.error_code(b"not json"), "unknown")
        self.assertEqual(eleven.error_code(b'{"detail":[{"msg":"x"}]}'), "unknown")
        message = eleven.error_message(404, "model_not_found")
        self.assertIn("eleven_multilingual_v2", message)
        self.assertNotIn("secret", message)
        self.assertNotIn("multilingual", eleven.error_message(429, "slow_down"))


class Status(ElevenCase):
    def test_no_key_exits_4_and_changes_nothing(self) -> None:
        self.write_run(["Hi."])
        before = (self.run_dir / "run.json").read_bytes()
        for value in (None, "", "   "):
            env = {k: v for k, v in os.environ.items() if k != "ELEVENLABS_API_KEY"}
            if value is not None:
                env["ELEVENLABS_API_KEY"] = value
            with mock.patch.dict(os.environ, env, clear=True):
                code, out, _ = self.cli("status", "--run", str(self.run_dir))
            self.assertEqual((code, out.strip()), (4, "ElevenLabs is not configured."))
        self.assertEqual((self.run_dir / "run.json").read_bytes(), before)
        self.assertEqual(self.server.requests, [])

    def test_status_without_run_records_nothing(self) -> None:
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result["commercial"], "not_commercial")
        self.assertIn(eleven.FREE_SENTENCE, result["warning"])
        self.assertEqual(list(Path(self.tmp.name).rglob("*.json")), [])

    def test_free_plan_is_recorded_with_the_warning(self) -> None:
        self.write_run(["Hi."], block={**eleven.new_block(None, None)})
        code, out, _ = self.cli("status", "--run", str(self.run_dir))
        self.assertEqual(code, 0)
        result = json.loads(out)
        for text in (eleven.FREE_SENTENCE, eleven.PAID_SENTENCE, "free", "Kokoro"):
            self.assertIn(text, result["warning"])
        self.assertEqual(result["credits_left"], 600)
        block = json.loads((self.run_dir / "run.json").read_text())["elevenlabs"]
        self.assertEqual(
            block,
            {
                "tier": "free",
                "status": "free",
                "commercial": "not_commercial",
                "commercial_ack": None,
                "chars_before": 9400,
                "chars_after": None,
            },
        )

    def test_creator_plan_is_commercial_without_a_warning(self) -> None:
        self.server.subscription = "subscription_creator.json"
        self.write_run(["Hi."])
        code, out, _ = self.cli("status", "--run", str(self.run_dir))
        result = json.loads(out)
        self.assertEqual(
            (code, result["commercial"], result["warning"]), (0, "commercial", "")
        )
        self.assertEqual(result["credits_left"], 88000)

    def test_failed_lookup_is_unknown_with_the_strong_warning(self) -> None:
        self.write_run(["Hi."])
        self.server.script.append((401, {}, "err_401.json"))
        code, out, _ = self.cli("status", "--run", str(self.run_dir))
        result = json.loads(out)
        self.assertEqual((code, result["commercial"]), (0, "unknown"))
        self.assertIn("We could not confirm your plan", result["warning"])
        block = json.loads((self.run_dir / "run.json").read_text())["elevenlabs"]
        self.assertEqual((block["commercial"], block["tier"]), ("unknown", "unknown"))
        self.server.stop()  # the server being gone is the same outcome
        code, out, _ = self.cli("status", "--run", str(self.run_dir))
        self.assertEqual((code, json.loads(out)["commercial"]), (0, "unknown"))

    def test_status_keeps_an_existing_acknowledgement(self) -> None:
        block = {**eleven.new_block(None, None), "commercial_ack": "non-commercial"}
        self.write_run(["Hi."], block=block)
        self.cli("status", "--run", str(self.run_dir))
        doc = json.loads((self.run_dir / "run.json").read_text())
        self.assertEqual(doc["elevenlabs"]["commercial_ack"], "non-commercial")

    def test_ack_sets_the_acknowledgement_or_refuses(self) -> None:
        self.write_run(["Hi."])
        code, _, _ = self.cli("ack", "--run", str(self.run_dir), "--non-commercial")
        self.assertEqual(code, 1)
        self.cli("status", "--run", str(self.run_dir))
        code, _, _ = self.cli("ack", "--run", str(self.run_dir), "--non-commercial")
        self.assertEqual(code, 0)
        doc = json.loads((self.run_dir / "run.json").read_text())
        self.assertEqual(doc["elevenlabs"]["commercial_ack"], "non-commercial")


class Voices(ElevenCase):
    def listed(self) -> list[tuple[str, str]]:
        doc = json.loads(
            (self.run_dir / "voice" / "elevenlabs-voices.json").read_text()
        )
        return [(v["name"], v["voice_id"]) for v in doc["voices"]]

    def test_free_plan_lists_premade_deduplicated_and_sorted(self) -> None:
        self.write_run(
            ["Hi."],
            block=eleven.new_block(
                {"tier": "free", "status": "free", "character_count": 1}, None
            ),
        )
        code, _, err = self.cli("voices", "--run", str(self.run_dir))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            self.listed(),
            [
                ("Adam", "VoiceAaa111"),
                ("Bella", "VoiceBbb222"),
                ("Sam", "VoiceCcc333"),  # two voices called Sam stay separate
                ("Sam", "VoiceDdd444"),
            ],
        )
        self.assertIn("category=premade", self.server.requests[0][1])
        self.assertIn("next_page_token=tok2", self.server.requests[1][1])

    def test_commercial_plan_also_keeps_cloned_and_professional(self) -> None:
        sub = {"tier": "creator", "status": "active", "character_count": 1}
        self.write_run(["Hi."], block=eleven.new_block(sub, None))
        self.cli("voices", "--run", str(self.run_dir))
        names = [name for name, _ in self.listed()]
        self.assertEqual(
            names, ["Adam", "Bella", "My Clone", "Pro Voice", "Sam", "Sam"]
        )
        self.assertNotIn("category=premade", self.server.requests[0][1])

    def test_no_usable_voices_exits_1(self) -> None:
        class Stub:
            def get_json(self, path: str) -> dict[str, object]:
                voice = {
                    "voice_id": "X1",
                    "name": "Mine",
                    "category": "cloned",
                    "labels": {},
                }
                return {"voices": [voice], "has_more": False}

        self.write_run(["Hi."])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = eleven.main(
                ["voices", "--run", str(self.run_dir)], client_factory=lambda k: Stub()
            )
        self.assertEqual(code, 1)
        self.assertIn("Kokoro stays the default", err.getvalue())
        self.assertFalse((self.run_dir / "voice" / "elevenlabs-voices.json").exists())


class Estimate(ElevenCase):
    def estimate(self) -> dict[str, Any]:
        code, out, err = self.cli(
            "estimate", "--data", str(self.data), "--run", str(self.run_dir)
        )
        self.assertEqual((code, err), (0, ""))
        result: dict[str, Any] = json.loads(out)
        return result

    def test_quota_boundary(self) -> None:
        self.write_run(["a" * 600])  # the free fixture has 600 credits left
        result = self.estimate()
        self.assertEqual((result["characters"], result["cost_usd"]), (600, "0.048"))
        self.assertFalse(result["exceeds"])
        self.assertEqual(result["credits_left"], 600)
        self.assertIn("2026-11-29", result["price_note"])
        self.write_run(["a" * 601])
        self.assertTrue(self.estimate()["exceeds"])

    def test_synth_over_quota_needs_an_explicit_yes(self) -> None:
        self.write_run(["a" * 601])
        code, _, err = self.synth(601)
        self.assertEqual(code, 1)
        self.assertIn("--over-quota-ok", err)
        self.assertEqual(self.server.tts_count, 0)
        code, _, _ = self.synth(601, "--over-quota-ok")
        self.assertEqual((code, self.server.tts_count), (0, 1))

    def test_exactly_the_credits_left_proceeds(self) -> None:
        self.write_run(["a" * 600])
        code, _, _ = self.synth(600)
        self.assertEqual((code, self.server.tts_count), (0, 1))

    def test_everything_cached_costs_nothing(self) -> None:
        self.write_run(["Hello there."])
        self.synth(12)
        result = self.estimate()
        self.assertEqual((result["characters"], result["cost_usd"]), (0, "0.000"))
        self.assertEqual(result["cached_cues"], 1)
        self.assertFalse(result["exceeds"])

    def test_cached_mp3_without_a_wav_is_not_billed_again(self) -> None:
        self.write_run(["Hello there."])
        self.synth(12)
        (self.run_dir / "voice" / "C1.wav").unlink()
        (self.run_dir / "voice" / "durations.json").unlink()
        self.assertEqual(self.estimate()["characters"], 0)
        code, _, _ = self.synth(0)
        self.assertEqual((code, self.server.tts_count), (0, 1))
        self.assertTrue((self.run_dir / "voice" / "C1.wav").is_file())

    def test_one_changed_line_bills_one_cue(self) -> None:
        self.write_run(["First line.", "Second line."])
        self.synth(23)
        first = sha(self.run_dir / "voice" / "C1.wav")
        self.write_run(["First line.", "Second line, changed."])
        code, _, _ = self.synth(21)
        self.assertEqual((code, self.server.tts_count), (0, 3))
        self.assertEqual(sha(self.run_dir / "voice" / "C1.wav"), first)
        self.assertEqual(self.server.bodies[-1]["text"], "Second line, changed.")
        self.assertNotIn("previous_text", self.server.bodies[-1])
        self.assertNotIn("next_text", self.server.bodies[-1])

    def test_chars_are_recorded_around_a_paid_run(self) -> None:
        self.write_run(["Hello there."])
        self.synth(12)
        block = json.loads((self.run_dir / "run.json").read_text())["elevenlabs"]
        self.assertEqual((block["chars_before"], block["chars_after"]), (9400, 9400))

    def test_no_key_refuses_a_paid_run_but_not_a_free_one(self) -> None:
        self.write_run(["Hello there."])
        env = {k: v for k, v in os.environ.items() if k != "ELEVENLABS_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(self.synth(12)[0], 4)
            self.assertEqual(self.server.requests, [])
        self.synth(12)
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(self.synth(0)[0], 0)


class Retries(ElevenCase):
    def speak(self) -> bytes:
        client = self.client(FAKE_KEY)
        settings = eleven.voice_settings(1.0)
        data: bytes = client.speak("VoiceAaa111", "Hi.", "eleven_v4", settings, 1)
        return data

    def test_429_then_success_retries_once_with_backoff(self) -> None:
        self.server.script.append((429, {}, "err_429_concurrent.json"))
        self.assertEqual(self.speak(), self.mp3)
        self.assertEqual(len(self.sleeps), 1)
        self.assertTrue(2.0 <= self.sleeps[0] < 3.0, self.sleeps)

    def test_retry_after_is_honored(self) -> None:
        self.server.script.append(
            (429, {"Retry-After": "7"}, "err_429_concurrent.json")
        )
        self.speak()
        self.assertTrue(7.0 <= self.sleeps[0] < 8.0, self.sleeps)

    def test_429_four_times_stops_after_three_retries(self) -> None:
        self.write_run(["Hi."])
        self.server.script_tts.extend([(429, {}, "err_429_concurrent.json")] * 4)
        code, _, err = self.synth(3)
        self.assertEqual(code, 1)
        self.assertEqual(self.server.tts_count, 4)
        self.assertEqual([int(x) for x in self.sleeps], [2, 4, 8])
        self.assertIn("HTTP 429", err)

    def test_a_server_error_on_a_paid_request_is_never_repeated(self) -> None:
        self.write_run(["Hi."])
        self.server.script_tts.extend([(500, {}, "err_402.json")] * 3)
        code, _, err = self.synth(3)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 500", err)
        self.assertEqual((self.server.tts_count, self.sleeps), (1, []))
        with self.assertRaises(eleven.ElevenError):
            self.speak()
        self.assertEqual((self.server.tts_count, self.sleeps), (2, []))

    def test_a_server_error_on_a_read_stops_after_two_retries(self) -> None:
        self.server.script.extend([(500, {}, "err_402.json")] * 3)
        with self.assertRaises(eleven.ElevenError):
            self.client(FAKE_KEY).request("GET", "/v1/user/subscription")
        self.assertEqual((len(self.server.requests), len(self.sleeps)), (3, 2))

    def test_client_errors_fail_at_once_with_a_plain_message(self) -> None:
        wanted = {
            401: "the API key was rejected",
            402: "this voice or model needs a paid plan",
            422: "the request was rejected as invalid",
        }
        fixtures = {401: "err_401.json", 402: "err_402.json", 422: "err_422.json"}
        for status, text in wanted.items():
            self.server.script.append((status, {}, fixtures[status]))
            with self.assertRaises(eleven.ElevenError) as ctx:
                self.speak()
            self.assertIn(text, str(ctx.exception))
        self.assertEqual((self.server.tts_count, self.sleeps), (3, []))

    def test_a_redirect_is_refused_so_the_key_stays_home(self) -> None:
        self.server.script.append(
            (302, {"Location": "http://127.0.0.1:1/x"}, "err_401.json")
        )
        with self.assertRaises(eleven.ElevenError) as ctx:
            self.speak()
        self.assertEqual(ctx.exception.status, 302)
        self.assertEqual(len(self.server.requests), 1)

    def test_a_bad_voice_id_never_reaches_a_url(self) -> None:
        client = self.client(FAKE_KEY)
        with self.assertRaises(ValueError):
            client.speak("../x", "Hi.", "eleven_v4", eleven.voice_settings(1.0), 1)
        self.assertEqual(self.server.requests, [])

    def test_five_misses_never_exceed_two_in_flight(self) -> None:
        self.write_run([f"Line number {i}." for i in range(5)])
        code, _, _ = self.synth(sum(len(f"Line number {i}.") for i in range(5)))
        self.assertEqual(code, 0)
        self.assertEqual(self.server.tts_count, 5)
        self.assertEqual(self.server.max_in_flight, 2)


class KeyHygiene(ElevenCase):
    def test_the_key_appears_only_in_the_header(self) -> None:
        self.write_run(["Hello there."])
        outputs = []
        outputs.append(self.cli("status", "--run", str(self.run_dir)))
        outputs.append(self.cli("voices", "--run", str(self.run_dir)))
        outputs.append(
            self.cli("estimate", "--data", str(self.data), "--run", str(self.run_dir))
        )
        outputs.append(self.synth(12))
        self.server.script.append((401, {}, "err_401.json"))
        outputs.append(self.cli("status", "--run", str(self.run_dir)))
        self.write_run(["Another line."])
        self.server.script_tts.append((402, {}, "err_402.json"))
        outputs.append(self.synth(13))
        self.server.script_tts.extend([(429, {}, "err_429_concurrent.json")] * 4)
        outputs.append(self.synth(13))
        self.assertEqual([o[0] for o in outputs[-2:]], [1, 1])
        for _code, out, err in outputs:
            self.assertNotIn(FAKE_KEY, out + err)
        self.assertNotIn(FAKE_KEY, tree_text(Path(self.tmp.name)))
        self.assertNotIn(FAKE_KEY, repr(self.client(FAKE_KEY)))
        self.assertTrue(self.server.keys)
        self.assertEqual(set(self.server.keys), {FAKE_KEY})
        self.assertEqual(
            sorted(
                p.name
                for p in (self.data / "cache" / "elevenlabs").iterdir()
                if not p.name.endswith(".mp3")
            ),
            [],
        )

    def test_a_key_with_a_newline_is_refused_without_echoing_any_of_it(self) -> None:
        self.write_run(["Hello there."])
        bad = "sk_abc123\ndef456"
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": bad}):
            outputs = [
                self.cli("status", "--run", str(self.run_dir)),
                self.cli("voices", "--run", str(self.run_dir)),
                self.synth(12),
            ]
        for code, out, err in outputs:
            self.assertEqual(code, 1)
            for piece in ("abc123", "def456"):
                self.assertNotIn(piece, out + err)
        self.assertEqual(self.server.requests, [])

    def test_a_transport_header_error_does_not_quote_the_key(self) -> None:
        client = self.client("sk_abc123\ndef456")
        with self.assertRaises(eleven.ElevenError) as ctx:
            client.request("GET", "/v1/user/subscription")
        self.assertNotIn("abc123", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
