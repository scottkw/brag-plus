#!/usr/bin/env python3
"""ElevenLabs as an optional second voice: plan check, voices, cost and narration.

Raw HTTPS with the standard library, one fixed host. The key comes from the process
environment once, travels only in the xi-api-key header and is never printed, logged
or written to a file. Every cue is synthesized on its own (no neighbour text) and
cached by a hash of everything that shapes the request, so a re-run with unchanged
text, voice, model and settings makes no request and bills nothing.

Subcommands: status, voices, estimate, synth, ack. `synth` refuses, with no request,
unless --approved-chars equals the number of characters it would bill.

Unverified without a live key (the owner has none; everything here is tested against a
local mock): per-character billing of cue text, real 402 and 429 bodies, the plan
strings of paid tiers, the premade voice label keys, the key shape, whether the
newer model counts as a beta service, and the accepted speed range.

Exit codes: 0 ok, 1 refusal or API failure explained, 2 usage, 3 missing input,
4 ElevenLabs not configured (no key). Standard library only, so it runs under plain
python3 as well as the venv.
"""

import argparse
import concurrent.futures
import email.message
import hashlib
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import IO, Any, NamedTuple

API = "https://api.elevenlabs.io"
SCHEMA_VERSION = 1
SAMPLE_RATE = 48000
OUTPUT_FORMAT = "mp3_44100_128"
DEFAULT_MODEL = "eleven_v4"
SEED = 1234
SPEED_RANGE = (0.7, 1.2)  # [ASSUMED] the documented speed range, unverified live
TIMEOUT = 120
VOICE_ID = re.compile(r"[A-Za-z0-9]{1,64}")
CUE_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
ERROR_CODE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
KEY_SHAPE = re.compile(r"[\x21-\x7e]{8,256}")  # [ASSUMED] printable ASCII, no spaces
# micro-dollars per character at the list price dated PRICE_DATE
PRICE_MICRO = {"eleven_v4": 80, "eleven_multilingual_v2": 80}
PRICE_DATE = "2026-11-29"
PRICE_NOTE = f"list price on {PRICE_DATE}; your plan may bill differently"
NOT_COMMERCIAL_TIERS = {
    "free",
    "trial",
    "grant",
    "grant_tier_1_2025_07_23",
    "grant_tier_2_2025_07_23",
}
NOT_COMMERCIAL_STATUSES = {"free", "free_disabled", "trialing"}
# Only the leading and trailing silence is cut, keeping 50 ms; -50 dB is an assumed
# threshold calibrated on the generated test mp3.
SILENCE = "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-50dB"
TRIM_FILTER = f"{SILENCE},areverse,{SILENCE},areverse"
MAX_VOICE_PAGES = 50
# The licence wording verbatim (ElevenLabs help center, read 2026-11-29).
FREE_SENTENCE = "The free plan does not include a commercial license and cannot be used for any commercial purpose."  # noqa: E501
PAID_SENTENCE = "All paid plans include a commercial license, provided you're not using Beta Services."  # noqa: E501
HELP_PAGE = "Can I publish the content I generate on the platform?"
NOT_CONFIGURED = "ElevenLabs is not configured."


class ElevenError(Exception):
    """An API failure; the message uses only the HTTP status and detail code."""

    def __init__(self, status: int, code: str) -> None:
        self.status = status
        self.code = code
        super().__init__(error_message(status, code))


PLAIN = {
    401: "the API key was rejected",
    402: "this voice or model needs a paid plan",
    422: "the request was rejected as invalid",
    429: "too many requests, try again later",
}


def error_message(status: int, code: str) -> str:
    if status == 0:
        return f"ElevenLabs could not be used ({code})"
    default = "a server problem" if status >= 500 else "the request was refused"
    message = f"ElevenLabs: {PLAIN.get(status, default)} (HTTP {status}, {code})"
    if 400 <= status < 500 and "model" in code:
        message += (
            "; the model may be unavailable to your account: eleven_multilingual_v2"
            " is the alternative, but only if you choose it"
        )
    return message


def error_code(raw: bytes) -> str:
    """detail.code or detail.status from an error body, or "unknown"."""
    try:
        detail = json.loads(raw).get("detail")
    except (ValueError, AttributeError):
        return "unknown"
    if isinstance(detail, dict):
        for field in ("code", "status"):
            value = detail.get(field)
            if isinstance(value, str) and ERROR_CODE.fullmatch(value):
                return value
    return "unknown"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key header to another host; refuse it instead."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: email.message.Message,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


def api_key() -> str | None:
    """The key from the process environment, or None when unset or blank.

    A key with a control character or space would make the transport raise an error
    that quotes the whole value, so the shape is checked here and the message names
    no part of it.
    """
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return None
    if not KEY_SHAPE.fullmatch(key):
        raise ValueError("ELEVENLABS_API_KEY holds characters that cannot be sent")
    return key


def retry_after(headers: email.message.Message) -> float:
    try:
        return min(max(float(headers.get("Retry-After", "")), 0.0), 60.0)
    except ValueError:
        return 0.0


class Client:
    """Talks to base_url (a code constant; only tests pass another) with the key."""

    def __init__(
        self,
        key: str,
        base_url: str = API,
        opener: urllib.request.OpenerDirector | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._key = key
        self.base_url = base_url.rstrip("/")
        self._opener = opener or urllib.request.build_opener(_NoRedirect)
        self._sleep = sleep

    def __repr__(self) -> str:
        return f"Client(base_url={self.base_url!r}, key=<redacted>)"

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        accept: str = "application/json",
    ) -> bytes:
        data = None if body is None else json.dumps(body).encode("utf-8")
        tries = {"429": 0, "5xx": 0}
        while True:
            req = urllib.request.Request(
                self.base_url + path,
                data=data,
                method=method,
                headers={
                    "xi-api-key": self._key,
                    "Content-Type": "application/json",
                    "Accept": accept,
                },
            )
            try:
                with self._opener.open(req, timeout=TIMEOUT) as resp:
                    return bytes(resp.read())
            except urllib.error.HTTPError as exc:
                status = exc.code
                code = error_code(exc.read())
                exc.close()
                kind, limit = ("429", 3) if status == 429 else ("5xx", 2)
                # A 429 was refused before any audio was made. A 5xx on a POST may have
                # come after audio was generated, and billing of that is unverified, so
                # a paid request is never repeated: only reads retry a server error.
                retriable = status == 429 or (status >= 500 and method == "GET")
                if retriable and tries[kind] < limit:
                    delay = retry_after(exc.headers) or 2.0 * 2 ** tries[kind]
                    tries[kind] += 1
                    self._sleep(delay + random.random())
                    continue
                raise ElevenError(status, code) from None
            except urllib.error.URLError:
                raise ElevenError(0, "network") from None
            except ValueError:
                # http.client quotes an illegal header value (the key) in its message
                raise ElevenError(0, "bad_request") from None

    def get_json(self, path: str) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads(self.request("GET", path))
        if not isinstance(doc, dict):
            raise ElevenError(0, "bad_response")
        return doc

    def speak(
        self,
        voice_id: str,
        text: str,
        model_id: str,
        settings: dict[str, Any],
        seed: int,
    ) -> bytes:
        check_voice_id(voice_id)
        path = f"/v1/text-to-speech/{urllib.parse.quote(voice_id)}"
        path += f"?output_format={OUTPUT_FORMAT}"
        body = {
            "text": text,
            "model_id": model_id,
            "voice_settings": settings,
            "seed": seed,
            "apply_text_normalization": "auto",
        }
        return self.request("POST", path, body, accept="audio/mpeg")


def check_voice_id(voice_id: str) -> None:
    if not VOICE_ID.fullmatch(voice_id):
        raise ValueError(f"not a valid voice id: {voice_id!r}")


def voice_settings(speed: float) -> dict[str, Any]:
    """Fixed constants plus the speed ([ASSUMED] defaults), recorded per run."""
    return {
        "stability": 0.5,
        "similarity_boost": 0.75,
        "style": 0.0,
        "use_speaker_boost": True,
        "speed": speed,
    }


def cache_key(
    model_id: str, voice_id: str, text: str, settings: dict[str, Any], seed: int
) -> str:
    doc = {
        "schema": SCHEMA_VERSION,
        "model_id": model_id,
        "voice_id": voice_id,
        "text": text,
        "voice_settings": settings,
        "seed": seed,
        "output_format": OUTPUT_FORMAT,
        "apply_text_normalization": "auto",
    }
    canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def count_chars(texts: Iterable[str]) -> int:
    """Unicode code points of each text exactly as sent, no normalization."""
    return sum(len(text) for text in texts)


def abs_dir(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise argparse.ArgumentTypeError(f"not an absolute existing directory: {value}")
    return path


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o644)  # mkstemp makes 0600; deliverables must be readable
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest() -> ModuleType:
    path = Path(__file__).resolve().parent / "manifest.py"
    spec = importlib.util.spec_from_file_location("manifest_for_eleven", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def convert_args(mp3: Path, out: Path) -> list[str]:
    return [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        str(mp3),
        "-af",
        TRIM_FILTER,
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        "-map_metadata",
        "-1",
        "-fflags",
        "+bitexact",
        "-flags:a",
        "+bitexact",
        str(out),
    ]


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return round(handle.getnframes() / handle.getframerate(), 6)


class Item(NamedTuple):
    cue: dict[str, Any]
    key: str
    state: str  # fresh (wav already made from this key), cached (mp3 held), miss


def plan_cues(
    cache_dir: Path,
    out_dir: Path,
    cues: list[dict[str, Any]],
    voice_id: str,
    model: str,
    speed: float,
    old_records: dict[str, dict[str, Any]],
) -> list[Item]:
    settings = voice_settings(speed)
    items: list[Item] = []
    for cue in cues:
        if not CUE_ID.fullmatch(str(cue["id"])):
            raise ValueError(f"not a valid cue id: {cue['id']!r}")
        key = cache_key(model, voice_id, cue["text"], settings, SEED)
        old = old_records.get(cue["id"])
        wav = out_dir / f"{cue['id']}.wav"
        if (
            old is not None
            and old.get("cache_key") == key
            and wav.is_file()
            and sha256_file(wav) == old.get("sha256")
        ):
            state = "fresh"
        elif (cache_dir / f"{key}.mp3").is_file():
            state = "cached"
        else:
            state = "miss"
        items.append(Item(cue, key, state))
    return items


def billable(items: list[Item]) -> int:
    """Characters that would be sent: each missing key once."""
    texts = {it.key: it.cue["text"] for it in items if it.state == "miss"}
    return count_chars(texts.values())


def synthesize_cues(
    client: Client,
    cache_dir: Path,
    cues: list[dict[str, Any]],
    voice_id: str,
    model: str,
    speed: float,
    out_dir: Path,
    old_records: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """One wav per cue in out_dir and a record for each, in cue order."""
    check_voice_id(voice_id)
    items = plan_cues(
        cache_dir, out_dir, cues, voice_id, model, speed, old_records or {}
    )
    settings = voice_settings(speed)
    texts = {it.key: it.cue["text"] for it in items if it.state == "miss"}
    cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch(key: str) -> None:
        audio = client.speak(voice_id, texts[key], model, settings, SEED)
        if not audio:
            raise ElevenError(0, "empty_audio")
        part = cache_dir / f"{key}.mp3.part"
        part.write_bytes(audio)
        os.replace(part, cache_dir / f"{key}.mp3")

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch, texts))
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for item in items:
        cue_id = item.cue["id"]
        if item.state == "fresh":
            records.append((old_records or {})[cue_id])
            continue
        out = out_dir / f"{cue_id}.wav"
        subprocess.run(convert_args(cache_dir / f"{item.key}.mp3", out), check=True)
        records.append(
            {
                "id": cue_id,
                "file": f"voice/{cue_id}.wav",
                "duration": wav_seconds(out),
                "sha256": sha256_file(out),
                "cache_key": item.key,
            }
        )
    return records


def merge_records(
    old: list[dict[str, Any]], new: list[dict[str, Any]], order: list[str]
) -> list[dict[str, Any]]:
    by_id = {r["id"]: r for r in old}
    by_id.update({r["id"]: r for r in new})
    return [by_id[i] for i in order if i in by_id]


def durations_doc(
    voice_id: str, model: str, speed: float, records: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": "elevenlabs",
        "voice": voice_id,
        "model": model,
        "speed": speed,
        "settings": voice_settings(speed),
        "seed": SEED,
        "sample_rate": SAMPLE_RATE,
        "cues": records,
    }


def read_run(run: Path) -> dict[str, Any]:
    """run.json through manifest.read_doc; its errors become ValueError."""
    manifest = load_manifest()
    try:
        return dict(manifest.read_doc(run))
    except manifest.ManifestError as exc:
        raise ValueError(str(exc)) from exc


def commercial_status(sub: dict[str, Any] | None) -> str:
    """commercial, not_commercial or unknown; unknown is never treated as commercial."""
    if not sub:
        return "unknown"
    tier, status = sub.get("tier"), sub.get("status")
    if not (isinstance(tier, str) and tier and isinstance(status, str) and status):
        return "unknown"
    if (
        tier.lower() in NOT_COMMERCIAL_TIERS
        or status.lower() in NOT_COMMERCIAL_STATUSES
    ):
        return "not_commercial"
    return "commercial" if status.lower() == "active" else "unknown"


def warning_text(
    tier: str, status: str, commercial: str, reason: str | None = None
) -> str:
    """The fixed commercial-use warning; empty only for a confirmed commercial plan."""
    if commercial == "commercial":
        return ""
    lines = [
        "A website hero video is commercial use.",
        f'ElevenLabs says: "{FREE_SENTENCE}" and "{PAID_SENTENCE}"',
        f'(Help center page: "{HELP_PAGE}")',
        f"Your plan: tier {tier}, status {status}.",
        "Kokoro, the default voice, has no such restriction.",
    ]
    if commercial == "unknown":
        lines.append(
            "We could not confirm your plan: "
            f"{reason or 'the plan was not recognized'}."
            " Treat the output as not licensed for commercial use until you check"
            " your plan."
        )
    return "\n".join(lines)


def cost_usd(chars: int, model: str = DEFAULT_MODEL) -> str:
    """Dollars for chars at the dated list price, rounded up to 0.001."""
    thousandths = -(-chars * PRICE_MICRO[model] // 1000)
    return f"{thousandths // 1000}.{thousandths % 1000:03d}"


def get_subscription(client: Client) -> dict[str, Any]:
    """The plan, strictly: a missing or mistyped field is an error, not a default."""
    sub = client.get_json("/v1/user/subscription")
    for field in ("tier", "status"):
        if not isinstance(sub.get(field), str) or not sub[field]:
            raise ElevenError(0, "bad_response")
    for field in ("character_count", "character_limit"):
        value = sub.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ElevenError(0, "bad_response")
    return sub


def credits_left(sub: dict[str, Any] | None) -> int | None:
    if sub is None:
        return None
    return max(0, int(sub["character_limit"]) - int(sub["character_count"]))


def try_subscription(client: Client) -> tuple[dict[str, Any] | None, str | None]:
    try:
        return get_subscription(client), None
    except ElevenError as exc:
        return None, str(exc)


def write_run(run: Path, doc: dict[str, Any]) -> None:
    manifest = load_manifest()
    try:
        manifest.write_doc(run, doc)
    except manifest.ManifestError as exc:
        raise ValueError(str(exc)) from exc


def new_block(sub: dict[str, Any] | None, old: dict[str, Any] | None) -> dict[str, Any]:
    """The run.json elevenlabs block; commercial_ack survives from an old block."""
    return {
        "tier": sub["tier"] if sub else "unknown",
        "status": sub["status"] if sub else "unknown",
        "commercial": commercial_status(sub),
        "commercial_ack": old["commercial_ack"] if old else None,
        "chars_before": sub["character_count"] if sub else None,
        "chars_after": None,
    }


def cmd_status(args: argparse.Namespace, make_client: Callable[[str], Client]) -> int:
    key = api_key()
    if key is None:
        print(NOT_CONFIGURED)
        return 4
    sub, reason = try_subscription(make_client(key))
    block = new_block(sub, None)
    left = credits_left(sub)
    print(
        json.dumps(
            {
                "configured": True,
                "tier": block["tier"],
                "status": block["status"],
                "commercial": block["commercial"],
                "credits_left": left,
                "resets_unix": sub.get("next_character_count_reset_unix")
                if sub
                else None,
                "warning": warning_text(
                    block["tier"], block["status"], block["commercial"], reason
                ),
            },
            indent=2,
        )
    )
    if args.run:  # without --run nothing is recorded (the run may not exist yet)
        doc = read_run(args.run)
        block["commercial_ack"] = (doc["elevenlabs"] or {}).get("commercial_ack")
        doc["elevenlabs"] = block
        write_run(args.run, doc)
    return 0


def cmd_ack(args: argparse.Namespace, make_client: Callable[[str], Client]) -> int:
    doc = read_run(args.run)
    if doc["elevenlabs"] is None:
        print("eleven: run `eleven.py status --run` first", file=sys.stderr)
        return 1
    doc["elevenlabs"]["commercial_ack"] = "non-commercial"
    write_run(args.run, doc)
    return 0


def voice_entry(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ElevenError(0, "bad_response")
    for field in ("voice_id", "name", "category"):
        if not isinstance(raw.get(field), str) or not raw[field]:
            raise ElevenError(0, "bad_response")
    if not isinstance(raw.get("labels"), dict):
        raise ElevenError(0, "bad_response")
    check_voice_id(raw["voice_id"])
    return {f: raw[f] for f in ("voice_id", "name", "category", "labels")}


def cmd_voices(args: argparse.Namespace, make_client: Callable[[str], Client]) -> int:
    key = api_key()
    if key is None:
        print(NOT_CONFIGURED, file=sys.stderr)
        return 4
    block = read_run(args.run)["elevenlabs"]
    commercial = block["commercial"] if block else "unknown"
    keep = {"premade"} | (
        {"cloned", "professional"} if commercial == "commercial" else set()
    )
    client = make_client(key)
    found: dict[str, dict[str, Any]] = {}
    token: str | None = None
    for _ in range(MAX_VOICE_PAGES):
        query = {"page_size": "100"}
        if commercial != "commercial":
            query["category"] = "premade"
        if token:
            query["next_page_token"] = token
        page = client.get_json("/v2/voices?" + urllib.parse.urlencode(query))
        if not isinstance(page.get("voices"), list):
            raise ElevenError(0, "bad_response")
        for raw in page["voices"]:
            entry = voice_entry(raw)
            if entry["category"] in keep:
                found.setdefault(entry["voice_id"], entry)
        token = page.get("next_page_token")
        if page.get("has_more") is not True:
            break
        if not isinstance(token, str) or not token:
            raise ElevenError(0, "bad_response")
    voices = sorted(found.values(), key=lambda v: (v["name"].casefold(), v["voice_id"]))
    if not voices:
        print("eleven: no usable voices; Kokoro stays the default", file=sys.stderr)
        return 1
    (args.run / "voice").mkdir(exist_ok=True)
    write_json(
        args.run / "voice" / "elevenlabs-voices.json",
        {"schema_version": SCHEMA_VERSION, "voices": voices},
    )
    print(f"eleven: {len(voices)} voices listed")
    return 0


def load_old(
    run: Path, voice_id: str, model: str, speed: float
) -> tuple[bool, dict[str, dict[str, Any]]]:
    """(durations.json is from this voice, model and speed, its records by cue id)."""
    path = run / "voice" / "durations.json"
    if not path.is_file():
        return False, {}
    old = json.loads(path.read_text(encoding="utf-8"))
    same = (old.get("provider"), old.get("voice")) == ("elevenlabs", voice_id) and (
        old.get("model"),
        old.get("speed"),
    ) == (model, speed)
    return same, ({r["id"]: r for r in old["cues"]} if same else {})


def check_speed(speed: float) -> float:
    if not SPEED_RANGE[0] <= speed <= SPEED_RANGE[1]:
        raise ValueError(f"speed {speed} is outside {SPEED_RANGE} for ElevenLabs")
    return speed


def eleven_voice(doc: dict[str, Any]) -> tuple[str, str, float]:
    """(voice id, model, speed) from interview.voice; it must be an ElevenLabs voice."""
    interview = doc["interview"]
    if interview is None or interview["voice"]["provider"] != "elevenlabs":
        raise ValueError("interview.voice is not an ElevenLabs voice")
    voice = interview["voice"]
    return str(voice["voice"]), str(voice["model"]), check_speed(float(voice["speed"]))


def select_cues(
    run: Path, wanted: list[str] | None
) -> tuple[list[dict[str, Any]], list[str]]:
    path = run / "cues.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    everything = json.loads(path.read_text(encoding="utf-8"))["cues"]
    order = [c["id"] for c in everything]
    unknown = sorted(set(wanted or []) - set(order))
    if unknown:
        raise ValueError(f"no cue {unknown} in {path}")
    return [c for c in everything if not wanted or c["id"] in wanted], order


def cmd_estimate(args: argparse.Namespace, make_client: Callable[[str], Client]) -> int:
    key = api_key()
    if key is None:
        print(NOT_CONFIGURED, file=sys.stderr)
        return 4
    doc = read_run(args.run)
    voice = (doc["interview"] or {}).get("voice")
    chosen = voice if voice and voice["provider"] == "elevenlabs" else None
    voice_id = args.voice or (chosen["voice"] if chosen else None)
    if voice_id is None:
        raise ValueError("no ElevenLabs voice chosen; pass --voice")
    model = args.model or (chosen["model"] if chosen else DEFAULT_MODEL)
    speed = check_speed(args.speed or (chosen["speed"] if chosen else 1.0))
    cues, _ = select_cues(args.run, args.cue)
    _, old_records = load_old(args.run, voice_id, model, speed)
    items = plan_cues(
        args.data / "cache" / "elevenlabs",
        args.run / "voice",
        cues,
        voice_id,
        model,
        speed,
        old_records,
    )
    needed = billable(items)
    sub, _ = try_subscription(make_client(key))
    left = credits_left(sub)
    print(
        json.dumps(
            {
                "characters": needed,
                "cached_cues": sum(1 for it in items if it.state != "miss"),
                "cost_usd": cost_usd(needed, model),
                "price_note": PRICE_NOTE,
                "credits_left": left,
                "exceeds": needed > 0 and (left is None or needed > left),
                "commercial": commercial_status(sub),
            },
            indent=2,
        )
    )
    return 0


def cmd_synth(args: argparse.Namespace, make_client: Callable[[str], Client]) -> int:
    run: Path = args.run
    voice_id, model, speed = eleven_voice(read_run(run))
    cues, order = select_cues(run, args.only)
    voice_dir = run / "voice"
    same_voice, old_records = load_old(run, voice_id, model, speed)
    if args.only and not same_voice:
        print("eleven: --only needs a full run with this voice first", file=sys.stderr)
        return 1
    cache_dir = args.data / "cache" / "elevenlabs"
    items = plan_cues(cache_dir, voice_dir, cues, voice_id, model, speed, old_records)
    needed = billable(items)
    if needed != args.approved_chars:
        print(
            f"eleven: refused, {needed} characters would be billed but "
            f"--approved-chars is {args.approved_chars}; nothing was sent",
            file=sys.stderr,
        )
        return 1
    key = api_key()
    if key is None and needed:
        print(NOT_CONFIGURED, file=sys.stderr)
        return 4
    client = make_client(key or "")
    if needed:
        sub, _ = try_subscription(client)
        left = credits_left(sub)
        if (left is None or needed > left) and not args.over_quota_ok:
            have = (
                "the credits left are unknown"
                if left is None
                else f"only {left} are left"
            )
            print(
                f"eleven: refused, {needed} characters needed but {have}"
                "; ask the user, then pass --over-quota-ok",
                file=sys.stderr,
            )
            return 1
        doc = read_run(run)
        if doc["elevenlabs"] is None and sub is not None:
            doc["elevenlabs"] = new_block(sub, None)
            write_run(run, doc)
    voice_dir.mkdir(exist_ok=True)
    records = synthesize_cues(
        client, cache_dir, cues, voice_id, model, speed, voice_dir, old_records
    )
    merged = merge_records(list(old_records.values()), records, order)
    write_json(
        voice_dir / "durations.json", durations_doc(voice_id, model, speed, merged)
    )
    for rec in records:
        print(f"eleven: {rec['id']} {rec['duration']:.3f}s")
    if needed:
        after, _ = try_subscription(client)
        doc = read_run(run)
        if after is not None and doc["elevenlabs"] is not None:
            doc["elevenlabs"]["chars_after"] = after["character_count"]
            write_run(run, doc)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="read the plan and print the warning")
    status.add_argument("--run", type=abs_dir)
    voices = sub.add_parser("voices", help="list usable voices into the run")
    voices.add_argument("--run", type=abs_dir, required=True)
    estimate = sub.add_parser("estimate", help="characters and cost of a synth")
    estimate.add_argument("--data", type=abs_dir, required=True)
    estimate.add_argument("--run", type=abs_dir, required=True)
    estimate.add_argument("--voice")
    estimate.add_argument("--model", choices=sorted(PRICE_MICRO))
    estimate.add_argument("--speed", type=float)
    estimate.add_argument("--cue", nargs="+")
    synth = sub.add_parser("synth", help="narrate the cues")
    synth.add_argument("--data", type=abs_dir, required=True)
    synth.add_argument("--run", type=abs_dir, required=True)
    synth.add_argument("--approved-chars", type=int, required=True)
    synth.add_argument("--over-quota-ok", action="store_true")
    synth.add_argument("--only", nargs="+", help="re-synthesize these cue ids only")
    ack = sub.add_parser("ack", help="record the non-commercial acknowledgement")
    ack.add_argument("--run", type=abs_dir, required=True)
    ack.add_argument("--non-commercial", action="store_true", required=True)
    return parser


COMMANDS: dict[str, Callable[[argparse.Namespace, Callable[[str], Client]], int]] = {
    "status": cmd_status,
    "voices": cmd_voices,
    "estimate": cmd_estimate,
    "synth": cmd_synth,
    "ack": cmd_ack,
}


def main(
    argv: list[str] | None = None,
    client_factory: Callable[[str], Client] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args, client_factory or Client)
    except FileNotFoundError as exc:
        print(f"eleven: {exc}", file=sys.stderr)
        return 3
    except (ElevenError, ValueError, subprocess.CalledProcessError, OSError) as exc:
        print(f"eleven: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
