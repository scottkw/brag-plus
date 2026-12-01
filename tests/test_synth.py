"""Tests for synth.py helpers (no Kokoro or soundfile, they need the data dir venv)."""

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "synth.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("synth", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


synth = _load()


def entry(cue_id: str, duration: float = 3.0) -> dict[str, object]:
    return {
        "id": cue_id,
        "file": f"voice/{cue_id}.wav",
        "duration": duration,
        "sha256": hashlib.sha256(cue_id.encode()).hexdigest(),
    }


class ModelCheck(unittest.TestCase):
    def test_pins_are_the_02_01_values(self) -> None:
        pins = {str(p): h for p, h in synth.PINS.items()}
        self.assertEqual(
            pins,
            {
                "hf-cache/tts/models/kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",  # noqa: E501
                "hf-cache/tts/voices/voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",  # noqa: E501
            },
        )

    def test_matching_file_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "m.bin").write_bytes(b"model")
            pins = {Path("m.bin"): hashlib.sha256(b"model").hexdigest()}
            self.assertIsNone(synth.check_models(Path(tmp), pins))

    def test_changed_byte_fails_naming_setup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "m.bin").write_bytes(b"modeL")
            pins = {Path("m.bin"): hashlib.sha256(b"model").hexdigest()}
            message = synth.check_models(Path(tmp), pins)
            self.assertIsNotNone(message)
            self.assertIn("setup", message)
            self.assertIn("m.bin", message)

    def test_missing_file_fails_naming_setup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            message = synth.check_models(Path(tmp), {Path("m.bin"): "0" * 64})
            self.assertIsNotNone(message)
            self.assertIn("setup", message)


class FfmpegArgs(unittest.TestCase):
    def test_atempo_list_is_argv_not_shell(self) -> None:
        args = synth.atempo_args(Path("/a/raw.wav"), Path("/b/out.wav"))
        self.assertIsInstance(args, list)
        self.assertTrue(all(isinstance(a, str) for a in args))
        self.assertEqual(args[0], "ffmpeg")
        self.assertIn("atempo=1.07,aresample=48000", args)
        self.assertEqual(args[args.index("-ac") + 1], "1")
        self.assertEqual(args[args.index("-ar") + 1], "48000")
        self.assertEqual(args[args.index("-i") + 1], "/a/raw.wav")
        self.assertEqual(args[-1], "/b/out.wav")

    def test_cue_path_with_shell_characters_stays_one_argument(self) -> None:
        args = synth.atempo_args(Path("/a/x; rm -rf y.wav"), Path("/b/o.wav"))
        self.assertIn("/a/x; rm -rf y.wav", args)


class Merge(unittest.TestCase):
    def test_only_replaces_that_entry_and_keeps_others_textually(self) -> None:
        old = [entry("C1", 3.0), entry("C2", 4.0), entry("C3", 5.0)]
        new = entry("C2", 4.5)
        merged = synth.merge_records(old, [new], ["C1", "C2", "C3"])
        self.assertEqual(merged[1], new)
        for i in (0, 2):
            self.assertEqual(
                json.dumps(merged[i], sort_keys=True),
                json.dumps(old[i], sort_keys=True),
            )

    def test_order_follows_cues_json(self) -> None:
        merged = synth.merge_records(
            [entry("C2"), entry("C1")], [entry("C3")], ["C1", "C2", "C3"]
        )
        self.assertEqual([r["id"] for r in merged], ["C1", "C2", "C3"])

    def test_phonemes_merge_keeps_other_lines_byte_for_byte(self) -> None:
        old = "C1\tab c\nC2\tde f\n"
        merged = synth.merge_phonemes(old, {"C1": "new"}, ["C1", "C2"])
        self.assertEqual(merged, "C1\tnew\nC2\tde f\n")


class Writer(unittest.TestCase):
    def test_document_matches_02_01_schema(self) -> None:
        doc = synth.durations_doc("am_puck", 0.95, [entry("C1"), entry("C2")])
        self.assertEqual(
            set(doc),
            {"schema_version", "voice", "speed", "atempo", "sample_rate", "cues"},
        )
        self.assertEqual(doc["schema_version"], 1)
        self.assertEqual(doc["atempo"], 1.07)
        self.assertEqual(doc["sample_rate"], 48000)
        for rec in doc["cues"]:
            self.assertEqual(set(rec), {"id", "file", "duration", "sha256"})
            self.assertIsInstance(rec["duration"], float)
            self.assertRegex(rec["sha256"], r"^[0-9a-f]{64}$")

    def test_write_json_is_stable_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.json"
            doc = synth.durations_doc("am_puck", 0.95, [entry("C1")])
            synth.write_json(path, doc)
            first = path.read_bytes()
            synth.write_json(path, json.loads(first))
            self.assertEqual(path.read_bytes(), first)


def run_main(argv: list[str]) -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = synth.main(argv)
    return code, err.getvalue()


class Cli(unittest.TestCase):
    def make_run(self, tmp: str) -> tuple[Path, Path]:
        data, run = Path(tmp) / "data", Path(tmp) / "run"
        data.mkdir()
        run.mkdir()
        cues = {"cues": [{"id": "C1", "text": "Hello there."}]}
        (run / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
        return data, run

    def test_unknown_only_id_exits_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data, run = self.make_run(tmp)
            code, err = run_main(
                [
                    *("--data", str(data), "--run", str(run)),
                    *("--voice", "am_puck", "--speed", "0.95", "--only", "C9"),
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("C9", err)

    def test_missing_models_exit_3_before_anything_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data, run = self.make_run(tmp)
            code, err = run_main(
                [
                    *("--data", str(data), "--run", str(run)),
                    *("--voice", "am_puck", "--speed", "0.95"),
                ]
            )
            self.assertEqual(code, 3)
            self.assertIn("setup", err)
            self.assertFalse((run / "voice").exists())

    def test_script_text_has_no_shell_string_calls(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"shell\s*=\s*True|os\.system", text))


if __name__ == "__main__":
    unittest.main()
