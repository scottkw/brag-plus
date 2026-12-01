"""A stdlib mock of the three ElevenLabs endpoints eleven.py uses (no network, no key).

Tests load it by path. `start()` returns the base URL, `stop()` shuts the server down.
Scripted responses (`script`) are consumed first, one per request of any endpoint;
after that the defaults answer: the chosen subscription fixture, the two voice pages
and the mp3 given at construction (each text-to-speech response waits about 0.2 s so
`max_in_flight` is meaningful).
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "eleven"
TTS_DELAY = 0.2


class MockEleven:
    def __init__(
        self, mp3: bytes, subscription: str = "subscription_free.json"
    ) -> None:
        self.mp3 = mp3
        self.subscription = subscription
        self.script: list[tuple[int, dict[str, str], str]] = []
        self.script_tts: list[tuple[int, dict[str, str], str]] = []  # TTS only
        self.requests: list[tuple[str, str]] = []  # (method, path with query)
        self.keys: list[str | None] = []
        self.bodies: list[dict[str, Any]] = []  # text-to-speech request bodies
        self.tts_count = 0
        self.max_in_flight = 0
        self._in_flight = 0
        self._lock = threading.Lock()
        mock = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def _send(self, status: int, headers: dict[str, str], body: bytes) -> None:
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method: str) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                parts = urlsplit(self.path)
                with mock._lock:
                    mock.requests.append((method, self.path))
                    mock.keys.append(self.headers.get("xi-api-key"))
                    is_tts = method == "POST" and "/v1/text-to-speech/" in parts.path
                    queue = (
                        mock.script_tts if is_tts and mock.script_tts else mock.script
                    )
                    scripted = queue.pop(0) if queue else None
                    if is_tts:
                        mock.tts_count += 1
                        mock.bodies.append(json.loads(raw))
                if scripted:
                    status, headers, fixture = scripted
                    body = (FIXTURES / fixture).read_bytes()
                    self._send(
                        status, {"Content-Type": "application/json", **headers}, body
                    )
                elif is_tts:
                    with mock._lock:
                        mock._in_flight += 1
                        mock.max_in_flight = max(mock.max_in_flight, mock._in_flight)
                    time.sleep(TTS_DELAY)
                    with mock._lock:
                        mock._in_flight -= 1
                    self._send(200, {"Content-Type": "audio/mpeg"}, mock.mp3)
                elif parts.path == "/v1/user/subscription":
                    body = (FIXTURES / mock.subscription).read_bytes()
                    self._send(200, {"Content-Type": "application/json"}, body)
                elif parts.path == "/v2/voices":
                    token = parse_qs(parts.query).get("next_page_token", [None])[0]
                    page = (
                        "voices_page2.json" if token == "tok2" else "voices_page1.json"
                    )
                    body = (FIXTURES / page).read_bytes()
                    self._send(200, {"Content-Type": "application/json"}, body)
                else:
                    self._send(404, {}, b"{}")

            def do_GET(self) -> None:  # noqa: N802
                self._handle("GET")

            def do_POST(self) -> None:  # noqa: N802
                self._handle("POST")

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def start(self) -> str:
        self._thread.start()
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
