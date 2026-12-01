"""Regression tests for scripts/leak-scan.sh (standard library only)."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Built at run time so this file does not trip the scan it tests.
LEAK = "/" + "Users/bob/x"
HOME = "/" + "home"
# Made-up identity values; none is a real user, host or VM name.
TERM = "zorb" + "lax"
HOST = "Qvx-" + "Test-" + "Box"
PRIVATE_MAIL = "erin" + "@" + "private-mail.test"
NOREPLY = "12345+" + "octo-cat" + "@users.noreply." + "github.com"

STUBS = {
    "hostname": 'echo "${STUB_HOSTNAME:-Mac}"\n',
    "scutil": 'case "$2" in\n'
    '  LocalHostName) echo "${STUB_LOCALHOST:-Mac}" ;;\n'
    '  ComputerName) echo "${STUB_COMPUTER:-Mac}" ;;\n'
    "  *) exit 1 ;;\n"
    "esac\n",
    "tart": 'printf "%s" "${STUB_TART_LIST:-}"\n',
}


class LeakScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        shutil.copytree(REPO / "scripts", self.repo / "scripts")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        self.bin = root / "bin"
        self.bin.mkdir()
        for name, body in STUBS.items():
            stub = self.bin / name
            stub.write_text("#!/bin/sh\n" + body, encoding="utf-8")
            stub.chmod(0o755)

    def git(self, *args: str, stdin: str = "", email: str = NOREPLY) -> str:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for role in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{role}_NAME"] = "Test"
            env[f"GIT_{role}_EMAIL"] = email
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=env,
            input=stdin,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def orphan(self, content: str, message: str = "m", email: str = NOREPLY) -> str:
        """Create a parentless commit holding doc.txt; return its full id."""
        blob = self.git("hash-object", "-w", "--stdin", stdin=content)
        tree = self.git("mktree", stdin=f"100644 blob {blob}\tdoc.txt\n")
        return self.git("commit-tree", tree, "-m", message, email=email)

    def scan(
        self,
        content: str | None,
        extra_regex: str | None = None,
        *,
        local: bool = False,
        args: tuple[str, ...] = (),
        **env_extra: str,
    ) -> subprocess.CompletedProcess[str]:
        if content is not None:
            (self.repo / "doc.txt").write_text(content, encoding="utf-8")
        strip = ("LEAK_EXTRA_REGEX", "LEAK_TERMS_FILE", "CI")
        env = {k: v for k, v in os.environ.items() if k not in strip}
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        if local:
            # Stubs first on PATH: the real hostname, scutil and tart never run.
            env["PATH"] = f"{self.bin}{os.pathsep}{env['PATH']}"
        else:
            env["CI"] = "1"
        if extra_regex is not None:
            env["LEAK_EXTRA_REGEX"] = extra_regex
        env.update(env_extra)
        return subprocess.run(
            ["bash", "scripts/leak-scan.sh", *args],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def terms_file(self, *lines: str) -> str:
        path = Path(self._tmp.name) / "terms"
        path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        return str(path)

    def test_clean_tree_passes(self) -> None:
        result = self.scan("nothing to see here\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("clean", result.stdout)

    def test_missing_extra_regex_is_announced(self) -> None:
        result = self.scan("nothing to see here\n")
        self.assertIn("LEAK_EXTRA_REGEX not set", result.stderr)
        self.assertNotIn(
            "LEAK_EXTRA_REGEX not set", self.scan("x\n", extra_regex="zzz").stderr
        )

    def test_machine_path_fails(self) -> None:
        result = self.scan(f"see {LEAK}\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("/" + "Users/bob", result.stdout)

    def test_allowed_token_alone_passes(self) -> None:
        for ok in (f"{HOME}/runner/work", "me@example.com", "noreply@github.com"):
            with self.subTest(text=ok):
                self.assertEqual(self.scan(f"see {ok}\n").returncode, 0)

    def test_allowed_token_does_not_mask_real_leak_on_same_line(self) -> None:
        # Regression for WR-01: the allow-list used to drop whole lines.
        cases = (
            f"path {LEAK} and bob@example.com",
            f"{HOME}/runner and {HOME}/alice",
            f"{HOME}/runner-x",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(self.scan(text + "\n").returncode, 1)

    def test_invalid_extra_regex_fails_closed(self) -> None:
        # Regression for CR-01: a bad pattern used to print "clean" with exit 0.
        for bad in ("(unclosed", "[", "c++"):
            with self.subTest(pattern=bad):
                result = self.scan("nothing to see here\n", extra_regex=bad)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertNotIn("clean", result.stdout)
                self.assertIn("invalid pattern", result.stderr)

    def test_invalid_extra_regex_does_not_hide_base_leak(self) -> None:
        result = self.scan(f"see {LEAK}\n", extra_regex="(unclosed")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("clean", result.stdout)

    def test_terms_file_term_fails_in_any_case(self) -> None:
        tf = self.terms_file("# a comment", "", TERM)
        for text in (TERM, TERM.upper(), f"x-{TERM.capitalize()}-y"):
            with self.subTest(text=text):
                result = self.scan(f"see {text}.\n", LEAK_TERMS_FILE=tf)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("doc.txt", result.stdout)

    def test_terms_file_term_inside_longer_word_passes(self) -> None:
        # A blank line must not become a match-everything term; "#" lines are comments.
        tf = self.terms_file("# a comment", "", "   ", TERM)
        for text in (f"{TERM}es", f"x{TERM}", f"{TERM}2", "# a comment"):
            with self.subTest(text=text):
                result = self.scan(f"see {text}\n", LEAK_TERMS_FILE=tf)
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_terms_are_never_allowlisted(self) -> None:
        addr = "carol" + "@" + "example.com"
        self.assertEqual(self.scan(f"mail {addr}\n").returncode, 0)
        result = self.scan(f"mail {addr}\n", LEAK_TERMS_FILE=self.terms_file(addr))
        self.assertEqual(result.returncode, 1, result.stdout)

    @unittest.skipIf(os.geteuid() == 0, "root can read a mode-000 file")
    def test_unreadable_terms_file_fails_closed(self) -> None:
        tf = self.terms_file(TERM)
        os.chmod(tf, 0)
        result = self.scan("nothing to see here\n", LEAK_TERMS_FILE=tf)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertNotIn("clean", result.stdout)

    def test_generic_short_host_name_is_skipped_with_note(self) -> None:
        result = self.scan("a Mac app\n", local=True, STUB_LOCALHOST=HOST)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skipped generic host name Mac", result.stderr)
        for text in (HOST, HOST.lower()):
            with self.subTest(text=text):
                result = self.scan(f"on {text}\n", local=True, STUB_LOCALHOST=HOST)
                self.assertEqual(result.returncode, 1, result.stdout)

    def test_username_is_case_sensitive(self) -> None:
        user = "quil" + "lon"
        result = self.scan(f"by {user}\n", local=True, USER=user)
        self.assertEqual(result.returncode, 1, result.stdout)
        result = self.scan(f"by {user.capitalize()}\n", local=True, USER=user)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_unknown_argument_prints_usage(self) -> None:
        result = self.scan("x\n", args=("--bogus",))
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)

    def test_git_email_is_an_identity_term(self) -> None:
        self.git("config", "user.email", PRIVATE_MAIL)
        sha = self.orphan("clean\n", email=PRIVATE_MAIL)
        result = self.scan(None, local=True, args=("--history", sha))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(self.git("rev-parse", "--short", sha), result.stdout)

    def test_allowlisted_git_email_is_not_a_term(self) -> None:
        self.git("config", "user.email", NOREPLY)
        result = self.scan(f"by {NOREPLY}\n", local=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_foreign_tart_vm_names_are_terms(self) -> None:
        listing = "brag-plus-golden-sequoia\n" + "qux-" + "lab-vm\n"
        result = self.scan("on qux-lab-vm\n", local=True, STUB_TART_LIST=listing)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        result = self.scan(
            "on brag-plus-golden-sequoia\n", local=True, STUB_TART_LIST=listing
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_history_finds_a_leak_deleted_later(self) -> None:
        (self.repo / "doc.txt").write_text(f"see {LEAK}\n", encoding="utf-8")
        self.git("add", "doc.txt")
        self.git("commit", "-q", "-m", "add")
        a = self.git("rev-parse", "--short", "HEAD")
        self.git("rm", "-q", "doc.txt")
        self.git("commit", "-q", "-m", "remove")
        self.assertEqual(self.scan(None).returncode, 0)
        result = self.scan(None, args=("--history",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"{a}:doc.txt:", result.stdout)

    def test_history_of_clean_orphan_commit_passes(self) -> None:
        sha = self.orphan("clean\n")
        result = self.scan(None, args=("--history", sha))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("leak-scan: clean (history, 1 commits)", result.stdout)

    def test_history_checks_commit_metadata(self) -> None:
        sha = self.orphan("clean\n", email=PRIVATE_MAIL)
        result = self.scan(None, args=("--history", sha))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(":commit-metadata:", result.stdout)
        trailer = "m\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n"
        sha = self.orphan("clean\n", message=trailer)
        result = self.scan(None, args=("--history", sha))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dev_path_placeholder_passes_real_folder_fails(self) -> None:
        self.assertEqual(self.scan("see ~/dev/<project>/x\n").returncode, 0)
        self.assertEqual(self.scan("see ~/dev/" + "myproj/x\n").returncode, 1)


if __name__ == "__main__":
    unittest.main()
