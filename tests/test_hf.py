"""hf.sh: the pre-approved wrapper refuses installs in code (WR-01)."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HF_SH = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "hf.sh"
)


class HfShTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.log = self.data / "argv.log"
        bin_dir = self.data / "hf" / "node_modules" / ".bin"
        bin_dir.mkdir(parents=True)
        stub = bin_dir / "hyperframes"
        stub.write_text(f'#!/bin/sh\necho "$*" >>"{self.log}"\n')
        stub.chmod(0o755)

    def hf(
        self, *args: str, installing: bool = False
    ) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k != "BRAG_PLUS_INSTALLING"}
        if installing:
            env["BRAG_PLUS_INSTALLING"] = "1"
        return subprocess.run(
            ["bash", str(HF_SH), "--data", str(self.data), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_installing_subcommands_are_refused_without_running_anything(self) -> None:
        for args in (
            ["browser", "ensure"],
            ["browser"],
            ["browser", "install"],
            ["tts", "hello", "-o", "x.wav"],
            ["tts"],
        ):
            with self.subTest(args):
                result = self.hf(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("only install.sh", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_install_sh_path_may_run_them(self) -> None:
        self.assertEqual(self.hf("browser", "ensure", installing=True).returncode, 0)
        self.assertEqual(self.hf("tts", "hi", installing=True).returncode, 0)
        self.assertEqual(self.calls(), ["browser ensure", "tts hi"])

    def test_browser_path_stays_available_for_preflight(self) -> None:
        self.assertEqual(self.hf("browser", "path").returncode, 0)
        self.assertEqual(self.calls(), ["browser path"])

    def test_transcribe_always_gets_no_runtime_install(self) -> None:
        self.assertEqual(self.hf("transcribe", "a.wav", "--json").returncode, 0)
        self.assertEqual(
            self.hf("transcribe", "b.wav", "--no-runtime-install").returncode, 0
        )
        self.assertEqual(
            self.calls(),
            [
                "transcribe a.wav --json --no-runtime-install",
                "transcribe b.wav --no-runtime-install",
            ],
        )

    def test_ordinary_subcommands_pass_through_and_others_are_refused(self) -> None:
        for sub in ("check", "snapshot", "render", "doctor", "--version"):
            self.assertEqual(self.hf(sub, "x").returncode, 0, sub)
        for sub in ("login", "publish", "telemetry", ""):
            self.assertEqual(self.hf(sub).returncode, 2, sub)
        self.assertEqual(len(self.calls()), 5)

    def test_install_sh_is_the_only_caller_that_sets_the_install_flag(self) -> None:
        scripts = HF_SH.parent
        setters = [
            p.name
            for p in scripts.iterdir()
            if p.is_file() and p != HF_SH and "BRAG_PLUS_INSTALLING=1" in p.read_text()
        ]
        self.assertEqual(setters, ["install.sh"])


if __name__ == "__main__":
    unittest.main()
