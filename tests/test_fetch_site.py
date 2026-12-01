"""Tests for fetch_site.py: no network; resolver and connection are injected."""

import contextlib
import importlib.util
import io
import json
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "brag-plus"
    / "scripts"
    / "fetch_site.py"
)


def _load() -> Any:  # noqa: ANN401 - a script loaded by path has no static type
    spec = importlib.util.spec_from_file_location("fetch_site", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mod = _load()
address_refused = cast(Callable[[str], bool], mod.address_refused)
classify = cast(Callable[[int, dict[str, str], str], bool], mod.blocked)
extract_text = cast(Callable[[str], str], mod.extract_text)
read_capped = cast(Callable[[io.BytesIO, int, float], bytes], mod.read_capped)
Raw = cast(Callable[[int, dict[str, str], bytes], object], mod.RawResponse)
main = mod.main
BLOCKED_MESSAGE = cast(str, mod.BLOCKED_MESSAGE)

PUBLIC_V4 = "93.184.216.34"
PUBLIC_V6 = "2606:2800:220:1:248:1893:25c8:1946"
PAGE = (
    "<html><head><title>Tidy  App</title>"
    '<meta name="Description" content="Plan  your day">'
    "<style>.x{color:red}</style><script>var secret = 1;</script></head>"
    "<body><h1>Today</h1><noscript>enable js</noscript>"
    "<svg><text>icon</text></svg><template><p>tpl</p></template>"
    "<p>Everything\n   left   for today.</p></body></html>"
)
HTML = {"content-type": "text/html; charset=utf-8"}


class Fake:
    """Scripted opener: returns the queued responses in order and records each call."""

    def __init__(self, *responses: object) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, int, str, str, int]] = []

    def __call__(
        self,
        host: str,
        port: int,
        ip: str,
        target: str,
        deadline: float,
        max_bytes: int,
    ) -> object:
        self.calls.append((host, port, ip, target, max_bytes))
        return self.responses.pop(0)


def resolver(table: dict[str, list[str]]) -> Callable[[str, int], list[str]]:
    return lambda host, port: table.get(host, [PUBLIC_V4])


def page(body: str = PAGE, status: int = 200) -> object:
    return Raw(status, HTML, body.encode())


def redirect(location: str, status: int = 302) -> object:
    return Raw(status, {"location": location}, b"")


class AddressTests(unittest.TestCase):
    def test_internal_addresses_are_refused(self) -> None:
        for text in (
            "127.0.0.1",
            "10.0.0.5",
            "172.16.0.1",
            "192.168.1.1",
            "169.254.169.254",
            "0.0.0.0",
            "100.64.0.1",
            "224.0.0.1",
            "::1",
            "fd00::1",
            "fe80::1",
            "fe80::1%en0",
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.5",
            "::",
        ):
            with self.subTest(text):
                self.assertTrue(address_refused(text))

    def test_public_addresses_are_allowed(self) -> None:
        for text in (PUBLIC_V4, PUBLIC_V6, "::ffff:93.184.216.34"):
            with self.subTest(text):
                self.assertFalse(address_refused(text))


class ClassifyTests(unittest.TestCase):
    def test_blocking_signals(self) -> None:
        for status in (401, 403, 429, 503):
            with self.subTest(status):
                self.assertTrue(classify(status, {}, ""))
        self.assertTrue(classify(200, {"cf-mitigated": "challenge"}, "ok"))
        for marker in ("Just a moment...", "ATTENTION REQUIRED", "Solve this CAPTCHA"):
            with self.subTest(marker):
                self.assertTrue(classify(200, {}, f"<title>{marker}</title>"))

    def test_normal_page_and_late_marker_are_not_blocked(self) -> None:
        self.assertFalse(classify(200, HTML, PAGE))
        self.assertFalse(classify(200, {}, "x" * 4000 + "captcha"))
        self.assertFalse(classify(404, {}, "missing"))


class ExtractTests(unittest.TestCase):
    def test_keeps_title_description_and_visible_text_only(self) -> None:
        self.assertEqual(
            extract_text(PAGE),
            "Title: Tidy App\n"
            "Description: Plan your day\n"
            "Today Everything left for today.",
        )

    def test_read_stops_at_max_bytes(self) -> None:
        stream = io.BytesIO(b"a" * 100)
        data = read_capped(stream, 10, time.monotonic() + 5)
        self.assertEqual(data, b"a" * 10)
        self.assertEqual(stream.tell(), 10)


class FetchTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "site.txt"

    def go(
        self,
        url: str,
        fake: Fake,
        table: dict[str, list[str]] | None = None,
        *extra: str,
    ) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        argv = ["--url", url, "--out", str(self.out), *extra]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv, resolver=resolver(table or {}), opener=fake)
        return code, out.getvalue(), err.getvalue()

    def test_success_writes_text_and_pins_the_vetted_address(self) -> None:
        fake = Fake(page())
        code, _, err = self.go(
            "https://tidy.test/a?b=1#frag", fake, {}, "--max-bytes", "500"
        )
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Everything left for today.", self.out.read_text())
        self.assertEqual(fake.calls, [("tidy.test", 443, PUBLIC_V4, "/a?b=1", 500)])

    def test_unsafe_urls_exit_2_without_connecting(self) -> None:
        for url in (
            "http://tidy.test/",
            "https://user:pw@example.com/",
            "https://:pw@example.com/",
            "https://",
            "ftp://tidy.test/",
            "https://tidy.test:notaport/",
        ):
            with self.subTest(url):
                fake = Fake()
                self.assertEqual(self.go(url, fake)[0], 2)
                self.assertEqual(fake.calls, [])
        self.assertFalse(self.out.exists())

    def test_refused_address_exits_4_before_any_connection(self) -> None:
        for answer in (["127.0.0.1"], [PUBLIC_V4, "10.0.0.5"], ["::ffff:127.0.0.1"]):
            with self.subTest(answer):
                fake = Fake()
                code, _, err = self.go(
                    "https://evil.test/", fake, {"evil.test": answer}
                )
                self.assertEqual(code, 4)
                self.assertIn("refused", err)
                self.assertEqual(fake.calls, [])
        self.assertFalse(self.out.exists())

    def test_blocked_exits_3_prints_the_sentence_and_writes_nothing(self) -> None:
        blocked_answers = (
            Raw(403, HTML, b"nope"),
            Raw(200, {"cf-mitigated": "challenge"}, b"hi"),
            page("<title>Just a moment...</title>"),
        )
        for answer in blocked_answers:
            with self.subTest(answer):
                fake = Fake(answer)
                code, out, _ = self.go("https://tidy.test/", fake)
                self.assertEqual(code, 3)
                self.assertEqual(out, BLOCKED_MESSAGE + "\n")
                self.assertFalse(self.out.exists())
                self.assertEqual(len(fake.calls), 1)

    def test_redirects_are_followed_and_revetted(self) -> None:
        fake = Fake(redirect("/next"), redirect("https://other.test/z", 301), page())
        code, _, err = self.go("https://tidy.test/a", fake)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            [(c[0], c[3]) for c in fake.calls],
            [("tidy.test", "/a"), ("tidy.test", "/next"), ("other.test", "/z")],
        )

    def test_redirect_to_http_exits_2(self) -> None:
        fake = Fake(redirect("http://tidy.test/plain"))
        self.assertEqual(self.go("https://tidy.test/", fake)[0], 2)
        self.assertEqual(len(fake.calls), 1)

    def test_redirect_to_internal_address_exits_4_without_connecting(self) -> None:
        fake = Fake(redirect("https://internal.test/"))
        table = {"internal.test": ["169.254.169.254"]}
        self.assertEqual(self.go("https://tidy.test/", fake, table)[0], 4)
        self.assertEqual(len(fake.calls), 1)

    def test_five_redirects_pass_and_six_fail(self) -> None:
        hops = [redirect(f"/{i}") for i in range(5)]
        self.assertEqual(self.go("https://tidy.test/", Fake(*hops, page()))[0], 0)
        self.out.unlink()
        hops = [redirect(f"/{i}") for i in range(6)]
        fake = Fake(*hops, page())
        code, _, err = self.go("https://tidy.test/", fake)
        self.assertEqual(code, 1)
        self.assertIn("redirects", err)
        self.assertFalse(self.out.exists())

    def test_http_errors_and_non_text_exit_1(self) -> None:
        for answer in (
            Raw(404, HTML, b"missing"),
            Raw(500, HTML, b"oops"),
            Raw(302, {}, b""),
            Raw(200, {"content-type": "application/pdf"}, b"%PDF"),
            page("<script>x</script>"),
        ):
            with self.subTest(answer):
                self.assertEqual(self.go("https://tidy.test/", Fake(answer))[0], 1)
        self.assertFalse(self.out.exists())

    def go_run(self, interview: object, fake: Fake) -> tuple[int, str]:
        run = Path(self._tmp.name)
        (run / "run.json").write_text(json.dumps({"interview": interview}))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(["--run", str(run)], resolver=resolver({}), opener=fake)
        return code, err.getvalue()

    def test_run_mode_reads_the_recorded_site_and_writes_site_txt(self) -> None:
        fake = Fake(page())
        code, err = self.go_run({"site_url": "https://tidy.test/a$(x)"}, fake)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(
            "Everything left", (Path(self._tmp.name) / "site.txt").read_text()
        )
        self.assertEqual(fake.calls[0][3], "/a$(x)")  # the address was never shell text

    def test_run_mode_without_a_recorded_site_exits_2(self) -> None:
        for interview in ({"site_url": None}, None, {}):
            with self.subTest(interview):
                fake = Fake()
                self.assertEqual(self.go_run(interview, fake)[0], 2)
                self.assertEqual(fake.calls, [])

    def test_url_without_out_is_a_usage_error(self) -> None:
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as ctx,
        ):
            main(["--url", "https://tidy.test/"])
        self.assertEqual(ctx.exception.code, 2)

    def test_recaptcha_script_in_the_head_is_not_a_block(self) -> None:
        """WR-05: a readable page must not be reported as bot-blocked."""
        body = (
            "<html><head><title>Tidy App</title>"
            '<script src="https://www.google.com/recaptcha/api.js"></script>'
            "<style>.captcha{display:none}</style></head>"
            '<body><div class="g-recaptcha"></div><p>Plan your day.</p></body></html>'
        )
        code, out, err = self.go(
            "https://tidy.test/", Fake(Raw(200, HTML, body.encode()))
        )
        self.assertEqual((code, out, err), (0, "", ""))
        self.assertIn("Plan your day.", self.out.read_text())

    def test_challenge_page_text_still_exits_3(self) -> None:
        for visible in (
            "<title>Just a moment...</title><p>Checking your browser</p>",
            "<h1>Attention Required! | Cloudflare</h1>",
            "<p>Please complete the CAPTCHA to continue.</p>",
        ):
            with self.subTest(visible):
                fake = Fake(
                    Raw(200, HTML, f"<html><body>{visible}</body></html>".encode())
                )
                code, out, _ = self.go("https://tidy.test/", fake)
                self.assertEqual(code, 3)
                self.assertIn(BLOCKED_MESSAGE, out)
        self.assertFalse(self.out.exists())

    def test_long_page_that_mentions_captcha_is_not_a_block(self) -> None:
        body = (
            "<p>"
            + "Plan your day with Tidy. " * 60
            + "We use a CAPTCHA on sign-up.</p>"
        )
        code, _, _ = self.go("https://tidy.test/", Fake(Raw(200, HTML, body.encode())))
        self.assertEqual(code, 0)

    def test_relative_out_path_is_a_usage_error(self) -> None:
        with (
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as ctx,
        ):
            main(["--url", "https://tidy.test/", "--out", "site.txt"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
