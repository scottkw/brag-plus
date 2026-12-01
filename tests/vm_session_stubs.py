# ruff: noqa: E501  (the stub tart, ssh and doctor scripts are embedded as text; wrapping them would hide what they do)
"""A sandbox for session.sh and hold.sh: no real tart, VM, SSH, keychain, grant, recorder or awake display.

`install(root, python)` builds, under one temp folder: HOME, the VM data dir with a registered stub golden, a copy of
the skill scripts whose doctor.sh is a stub, and a bin dir whose `tart`, `ssh`, `scp`, `open` and `caffeinate` are
stubs. The stub guest answers each ssh command from a state file and keeps a tiny file system. The stub `open` plays
RecordWindow: it records until SIGINT, then writes a synthetic take.mov and take.json (tests/vm_fixture.py, ffmpeg
only) timed from the real clock and from the events the stub driver logged, so a scene's beats, its input log and
the video agree. One event log (`stub/events.log`) holds every tart, guest and recorder call in order.

Shared by tests/test_vm_session.py and `scripts/vm-pipeline-test.sh --session`:
  python vm_session_stubs.py install ROOT PYTHON   builds the sandbox and prints the env lines the harness needs
"""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
GOLDEN = "brag-plus-golden-textedit-27"
CLONE = "brag-plus-run-textedit-27"
IMAGE = "ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2"

TART_STUB = r"""#!/usr/bin/env bash
echo "tart $* # NO_PRUNE=${TART_NO_AUTO_PRUNE+set}" >>"$STUB_DIR/events.log"
LIST="$STUB_DIR/list"
alive() {
  local p
  p="$(cat "$STUB_DIR/tart-run.pid" 2>/dev/null || true)"
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo yes; else echo no; fi
}
entries() {
  jq -Rn --arg alive "$(alive)" '[inputs | select(length > 0) | split(" ") | {Name: .[0],
    State: (if .[1] == "running" and $alive != "yes" then "stopped" else .[1] end), OS: "darwin",
    Source: (if (.[0] | startswith("ghcr.io")) then "OCI" else "local" end)}]' <"$LIST"
}
setstate() {
  { grep -v "^$1 " "$LIST" || true; echo "$1 $2"; } >"$LIST.new"
  mv "$LIST.new" "$LIST"
}
case "$1" in
  --version) echo 2.41.1 ;;
  list) entries ;;
  get) entries | jq -e --arg n "$2" '.[] | select(.Name == $n and .Source == "local")' || { echo "VM not found" >&2; exit 1; } ;;
  clone)
    setstate "$3" stopped
    mkdir -p "$HOME/.tart/vms/$3"
    cp "$HOME/.tart/vms/$2/config.json" "$HOME/.tart/vms/$3/config.json" 2>/dev/null || printf '{"display":{"width":1024,"height":768}}\n' >"$HOME/.tart/vms/$3/config.json" ;;
  set)
    cfg="$HOME/.tart/vms/$2/config.json"
    geo="${4%pt}"
    jq --argjson w "${geo%x*}" --argjson h "${geo#*x}" '.display.width = $w | .display.height = $h | .displayRefit = false' "$cfg" >"$cfg.new"
    mv "$cfg.new" "$cfg" ;;
  run)
    setstate "$2" running
    echo $$ >"$STUB_DIR/tart-run.pid"
    # Test hook: a run that changes the golden's config (a session must notice).
    if [ -f "$STUB_DIR/mutate-golden" ]; then echo '{"changed":true}' >>"$HOME/.tart/vms/$(cat "$STUB_DIR/mutate-golden")/config.json"; fi
    i=0
    while grep -qx "$2 running" "$LIST" && [ "$i" -lt 600 ]; do sleep 0.2; i=$((i + 1)); done ;;
  stop)
    # Test hook: a slow stop, so a second interrupt lands during cleanup.
    if [ -f "$STUB_DIR/stop-delay" ]; then sleep "$(cat "$STUB_DIR/stop-delay")"; fi
    setstate "$2" stopped ;;
  ip)
    tries=1
    [ "${3:-}" != --wait ] || tries=100
    for _ in $(seq "$tries"); do
      if [ "$(alive)" = yes ] && grep -qx "$2 running" "$LIST"; then echo 192.0.2.10; exit 0; fi
      sleep 0.1
    done
    exit 1 ;;
  delete)
    if [ -f "$STUB_DIR/fail-delete" ]; then echo "stub: delete failed" >&2; exit 1; fi
    { grep -v "^$2 " "$LIST" || true; } >"$LIST.new"
    mv "$LIST.new" "$LIST"
    rm -rf "$HOME/.tart/vms/$2" ;;
esac
exit 0
"""

DOCTOR_STUB = r"""#!/usr/bin/env bash
if [ -f "$STUB_DIR/doctor-block" ]; then
  printf 'display\tblock\tthe display is not usable for recording: asleep; wake and unlock it\nsummary\tblocking=1\n'
  exit 4
fi
printf 'host\tok\tstub\nsummary\tblocking=0\n'
"""

# One file serves as ssh, scp, open and caffeinate (by its own name).
STUB = r"""#!PYTHON -S
import json, os, shlex, signal, sys, time
from pathlib import Path

D = Path(os.environ["STUB_DIR"])
FS = D / "fs"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0000003010100c9fe92ef0000000049454e44ae426082")
FLAGS = {"ctrl": 0x40000, "alt": 0x80000, "shift": 0x20000, "cmd": 0x100000, "fn": 0x800000}


def load():
    return json.loads((D / "state.json").read_text())


def log(line):
    with (D / "events.log").open("a") as f:
        f.write(line + "\n")


def fs_path(p):
    return FS / p.lstrip("/")


def append_events(events):
    path = fs_path("demo/input.jsonl")
    if path.exists():
        with path.open("a") as f:
            for e in events:
                f.write(json.dumps(e) + "\n")


def driver(args, st):
    sub = args[0]
    log("di " + json.dumps(args))
    if sub == "check":
        return 0 if st["accessibility"] else 3

    def ev(kind, **kw):
        return {"ev": kind, "wall": time.time(), "mono_ns": time.monotonic_ns() % 10**12, **kw}

    events = []
    if sub in ("click", "move"):
        x, y = float(args[1]), float(args[2])
        events = [ev("move", x=x, y=y, flags=0)]
        if sub == "click":
            events += [ev("down", x=x, y=y, flags=0), ev("up", x=x, y=y, flags=0)]
    elif sub == "drag":
        x1, y1, x2, y2 = (float(a) for a in args[1:5])
        events = [ev("move", x=x1, y=y1, flags=0), ev("down", x=x1, y=y1, flags=0), ev("drag", x=x2, y=y2, flags=0), ev("up", x=x2, y=y2, flags=0)]
        for w in st["windows"]:  # a drag that starts inside a window moves that window
            bx, by, bw, bh = w["bounds"]
            if bx <= x1 <= bx + bw and by <= y1 <= by + bh:
                w["bounds"] = [bx + x2 - x1, by + y2 - y1, bw, bh]
                (D / "state.json").write_text(json.dumps(st))
                break
    elif sub == "key":
        parts = args[1].split("+")
        flags = sum(FLAGS[m] for m in parts[:-1])
        events = [ev("key_down", key=0, name=parts[-1], flags=flags), ev("key_up", key=0, name=parts[-1], flags=0)]
    elif sub == "type":
        events = [ev("type", text=args[1], enter="--enter" in args, cps=20)]
    append_events(events)
    return 0


def windows(st):
    print(json.dumps({"self_pid": 1, "windows": st["windows"]}))
    return 0


def argv_command(words, st):
    if words in (["true"], ["sync"]):
        return 0
    if words[:2] == ["mkdir", "-p"]:
        for p in words[2:]:
            fs_path(p).mkdir(parents=True, exist_ok=True)
        return 0
    if words[:1] == ["chmod"]:
        return 0
    if words[:3] == ["shasum", "-a", "256"]:
        import hashlib
        p = fs_path(words[3])
        if not p.exists():
            return 1
        print(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + words[3])
        return 0
    if words[:1] == ["./demo/demo-input"]:
        return driver(words[1:], st)
    if words[:2] == ["open", "-b"]:
        owner = st["apps"].get(words[2])
        if owner is None:
            print("stub: no such app " + words[2], file=sys.stderr)
            return 1
        if not any(w["owner"] == owner for w in st["windows"]):
            st["windows"].append({"id": 100 + len(st["windows"]), "owner": owner, "pid": 200, "name": None, "layer": 0, "bounds": [10, 40, 600, 400]})
            (D / "state.json").write_text(json.dumps(st))
        return 0
    if len(words) == 2 and words[0] == "open":  # open PATH: a Finder window
        if not any(w["owner"] == "Finder" for w in st["windows"]):
            st["windows"].append({"id": 300, "owner": "Finder", "pid": 201, "name": None, "layer": 0, "bounds": [20, 50, 700, 450]})
            (D / "state.json").write_text(json.dumps(st))
        return 0
    if words[:5] == ["lsappinfo", "info", "-only", "name", "-app"]:
        owner = st["apps"].get(words[5])
        if owner:
            # The macOS 27 form, seen live 2026-11-30 (older releases print "LSDisplayName"="NAME").
            print('"%s" ASN:0x0-0x36036: (in front) ' % owner)
            print("    bundleID=[ NULL ] ")
        return 0
    print("stub: unhandled guest command: " + " ".join(words), file=sys.stderr)
    return 127


def do_ssh(argv):
    pos, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("-o", "-i", "-F"):
            i += 2
        elif a.startswith("-") and not pos:
            i += 1
        else:
            pos.append(a)
            i += 1
    text = " ".join(pos[1:])
    if text == "bash -s":
        text = sys.stdin.read()
    st = load()
    first, _, rest = text.partition("\n")
    if "scutil --get ComputerName" in first:
        if not st.get("identity_ok", True):
            print("vm: the guest identity check failed", file=sys.stderr)
            return 97
        text = rest
    text = text.strip("\n")
    if text.startswith("# gs:"):
        tag = text.split()[1][3:]
        log("ssh gs:" + tag)
        if tag in st["fail"]:
            return 1
        if tag == "ready":
            return 0 if st["console"] else 1
        if tag == "windows":
            return windows(st)
        if tag == "session-prep":
            path = fs_path("demo/input.jsonl")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")
            return 0
        print("stub: unhandled guest script " + tag, file=sys.stderr)
        return 127
    words = shlex.split(text.removeprefix("exec "))
    log("ssh " + json.dumps(words))
    return argv_command(words, st)


def do_scp(argv):
    pos, i = [], 0
    while i < len(argv):
        if argv[i] in ("-o", "-i", "-F"):
            i += 2
        elif argv[i].startswith("-") and not pos:
            i += 1
        else:
            pos.append(argv[i])
            i += 1
    src, dst = pos[-2], pos[-1]
    if "@" in dst.split(":")[0]:
        remote = dst.split(":", 1)[1]
        target = fs_path(remote)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(src).read_bytes())
        log("scp put " + remote)
    else:
        remote = src.split(":", 1)[1]
        Path(dst).write_bytes(fs_path(remote).read_bytes())
        log("scp get " + remote)
    return 0


def report(a, body):
    Path(a[a.index("--report") + 1]).write_text(json.dumps(body))


def record(a, st):
    out = Path(a[a.index("--out") + 1])
    start = time.time()
    if st.get("record_status") == "denied":
        report(a, {"status": "denied", "message": "Screen Recording is not granted to RecordWindow"})
        return 0
    Path(a[a.index("--pidfile") + 1]).write_text(str(os.getpid()))
    report(a, {"status": "recording"})
    stop = []
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))
    for _ in range(2400):
        if stop:
            break
        time.sleep(0.05)
    log("recorder SIGINT")
    # A synthetic take timed from the real clock: first frame = recording start, motion 50 ms after the first
    # anchor event the stub driver logged, as in a real take.
    sys.path.insert(0, os.environ["STUB_TESTS_DIR"])
    import tempfile
    import vm_fixture
    vm_fixture.FIRST_WALL = start
    vm_fixture.BLOCK = st["block"]
    anchor_ev = st["anchor_ev"]
    anchor_at = 1.0
    path = fs_path("demo/input.jsonl")
    if path.exists():
        for line in path.read_text().splitlines():
            e = json.loads(line)
            if e["ev"] == anchor_ev and e["wall"] > start:
                anchor_at = e["wall"] - start
                break
    seconds = max(time.time() - start + st["tail"], st["min_seconds"], anchor_at + 2.0)
    with tempfile.TemporaryDirectory() as tmp:
        vm_fixture.make_take(Path(tmp), seconds=seconds, motion_at=anchor_at + 0.05, anchor_at=anchor_at,
                             titlebar_px=28, scale=2.0, size=tuple(st["size"]), anchor_ev=anchor_ev)
        out.write_bytes((Path(tmp) / "take.mov").read_bytes())
        Path(a[a.index("--report") + 1]).write_text((Path(tmp) / "take.json").read_text())
    return 0


def do_open(argv):
    if "--args" not in argv:
        log("open " + " ".join(argv))
        return 0
    a = argv[argv.index("--args") + 1:]
    st = load()
    if "--request-access" in a:
        log("open recorder request-access")
        report(a, {"status": st["host_grant"]})
    elif "--snapshot" in a:
        log("open recorder snapshot " + a[a.index("--title") + 1])
        Path(a[a.index("--out") + 1]).write_bytes(PNG)
        report(a, {"status": "ok", "scale": 2, "titlebar_px": 56, "content_px": [2560, 1440], "output_px": [2560, 1496], "display_pt": [1280, 720]})
    else:
        log("open recorder record " + a[a.index("--title") + 1])
        return record(a, st)
    return 0


def do_caffeinate(argv):
    log("caffeinate " + " ".join(argv))
    time.sleep(600)
    return 0


name = os.path.basename(sys.argv[0])
sys.exit({"ssh": do_ssh, "scp": do_scp, "open": do_open, "caffeinate": do_caffeinate}[name](sys.argv[1:]))
"""

DEFAULT_STATE: dict[str, Any] = {
    "console": True,
    "accessibility": True,
    "host_grant": "ok",
    "identity_ok": True,
    "fail": [],
    "apps": {"com.apple.TextEdit": "TextEdit", "com.apple.finder": "Finder"},
    "windows": [],
    "anchor_ev": "down",
    "tail": 1.0,
    "min_seconds": 3.0,
    "size": [640, 388],
    "block": 80,
}


@dataclass
class Sandbox:
    root: Path
    python: str

    @property
    def home(self) -> Path:
        return self.root / "home"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def stub(self) -> Path:
        return self.root / "stub"

    @property
    def skill(self) -> Path:
        return self.root / "skill"

    @property
    def run(self) -> Path:
        return self.root / "run"

    @property
    def env(self) -> dict[str, str]:
        return {
            "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "STUB_DIR": str(self.stub),
            "STUB_TESTS_DIR": str(REPO / "tests"),
            "BRAG_PLUS_POLL_SECS": "0",
            "BRAG_PLUS_TEST_SETTLE_SCALE": "0",
            "TMPDIR": str(self.root / "tmp"),
            "LANG": "C",
        }

    @property
    def clone_dir(self) -> Path:
        return self.home / ".tart" / "vms" / CLONE

    def state(self) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads((self.stub / "state.json").read_text())
        return loaded

    def set_state(self, **kw: Any) -> None:  # noqa: ANN401
        st = self.state()
        st.update(kw)
        (self.stub / "state.json").write_text(json.dumps(st))

    def events(self) -> list[str]:
        path = self.stub / "events.log"
        return path.read_text().splitlines() if path.exists() else []

    def tart_calls(self) -> list[str]:
        return [e for e in self.events() if e.startswith("tart ")]

    def write_vm(self, **over: Any) -> None:  # noqa: ANN401
        body: dict[str, Any] = {
            "schema_version": 1,
            "golden": GOLDEN,
            "app": {"name": "TextEdit", "bundle_id": "com.apple.TextEdit"},
            "display": "1280x720",
            "anchor": {"event": "down", "n": 1},
        }
        body.update(over)
        (self.run / "vm").mkdir(parents=True, exist_ok=True)
        (self.run / "vm" / "vm.json").write_text(json.dumps(body))

    def write_scene(self, text: str) -> None:
        (self.run / "vm").mkdir(parents=True, exist_ok=True)
        (self.run / "vm" / "scene.sh").write_text(text)

    def session_cmd(self, *args: str) -> list[str]:
        return ["bash", str(self.skill / "scripts" / "vm" / "session.sh"), "--data", str(self.data),
                "--skill", str(self.skill), "--run", str(self.run), "--python", self.python, *args]  # fmt: skip

    def session(
        self, *args: str, timeout: int = 120
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            self.session_cmd(*args),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def hold(
        self, *args: str, run: Path | None = None, timeout: int = 60
    ) -> subprocess.CompletedProcess[str]:
        script = self.skill / "scripts" / "vm" / "hold.sh"
        return subprocess.run(
            ["bash", str(script), "--data", str(self.data), "--run", str(run or self.run), *args],
            env=self.env, capture_output=True, text=True, timeout=timeout, check=False,
        )  # fmt: skip

    def kill_runner(self) -> None:
        pid_file = self.stub / "tart-run.pid"
        if pid_file.exists():
            try:
                os.kill(int(pid_file.read_text()), 9)
            except (ProcessLookupError, ValueError):
                pass


def write_exec(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def install(root: Path, python: str) -> Sandbox:
    """Build the sandbox under `root` (created). `python` runs the skill's Python scripts and the stub recorder."""
    box = Sandbox(root, python)
    for d in (
        box.home / ".tart" / "vms" / GOLDEN,
        box.stub / "fs",
        root / "tmp",
        root / "bin",
        box.run / "vm",
    ):
        d.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        SKILL / "scripts",
        box.skill / "scripts",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    write_exec(box.skill / "scripts" / "vm" / "doctor.sh", DOCTOR_STUB)
    write_exec(root / "bin" / "tart", TART_STUB)
    for name in ("ssh", "scp", "open", "caffeinate"):
        write_exec(root / "bin" / name, STUB.replace("#!PYTHON", f"#!{python}", 1))
    (box.stub / "state.json").write_text(json.dumps(DEFAULT_STATE))
    (box.stub / "list").write_text(
        f"dev-vm stopped\n{IMAGE} stopped\n{GOLDEN} stopped\n"
    )
    (box.home / ".tart" / "vms" / GOLDEN / "config.json").write_text(
        '{"display":{"width":1280,"height":720},"macAddress":"aa:bb:cc"}\n'
    )
    vm = box.data / "vm"
    registry = {
        "schema_version": 1,
        "vms": [
            {
                "name": GOLDEN,
                "kind": "golden",
                "source": IMAGE,
                "status": "ok",
                "created": "2026-11-30T00:00:00Z",
            }
        ],
    }
    vm.mkdir(parents=True, exist_ok=True)
    (vm / "registry.json").write_text(json.dumps(registry))
    ssh = vm / "goldens" / GOLDEN / "ssh"
    ssh.mkdir(parents=True)
    (ssh / "id_ed25519").write_text("STUBPRIVATE\n")
    (ssh / "known_hosts").write_text(f"{GOLDEN} ssh-ed25519 STUBHOSTKEY\n")
    finished = hashlib.sha256(
        (box.home / ".tart" / "vms" / GOLDEN / "config.json").read_bytes()
    )
    (vm / "goldens" / GOLDEN / "golden.json").write_text(
        json.dumps({"display": "1280x720", "config_sha256": finished.hexdigest()})
    )
    (vm / "helpers" / "RecordWindow.app").mkdir(parents=True)
    write_exec(vm / "helpers" / "demo-input", "driver binary stand-in\n")
    box.write_vm()
    return box


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "install":
        sys.exit("usage: vm_session_stubs.py install ROOT PYTHON")
    made = install(Path(sys.argv[2]), sys.argv[3])
    print(f"STUB_ROOT={made.root}")
