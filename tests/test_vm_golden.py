# ruff: noqa: E501  (the stub tart, ssh and doctor scripts are embedded as text; wrapping them would hide what they do)
"""Tests of golden.sh against a stub guest: no real tart, VM, SSH, keychain, grant or display.

A stub `tart`, `ssh`, `scp`, `ssh-keygen`, `ssh-keyscan`, `open` and `ffmpeg` come first on PATH;
HOME, DATA and TMPDIR are temp dirs. The stub ssh answers each guest command from a state file
(`state.json`) and keeps a tiny guest file system, so the step order, idempotency, refusals,
the human stop and the app checks are all exercised without a VM. The release server is a local
mock reached through a copy of the skill whose vm_release.py is a shim around the real module.
"""

import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "brag-plus"
VM = SKILL / "scripts" / "vm"
GOLDEN = "brag-plus-golden-coteditor-27"
ASSET = "CotEditor_7.2.0.dmg"
PAYLOAD = b"pretend this is a signed disk image" * 50
SHA = hashlib.sha256(PAYLOAD).hexdigest()
TEAM = "TEAMID1234"
IDENT = "com.example.CotEditor"

TART_STUB = r"""#!/usr/bin/env bash
echo "tart $* # NO_PRUNE=${TART_NO_AUTO_PRUNE+set}" >>"$STUB_DIR/tart.log"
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
  pull) echo "$2 stopped" >>"$LIST" ;;
  clone)
    setstate "$3" stopped
    mkdir -p "$HOME/.tart/vms/$3"
    printf '{"display":{"width":1024,"height":768,"unit":"pt"},"macAddress":"aa:bb:cc"}\n' >"$HOME/.tart/vms/$3/config.json" ;;
  set)
    cfg="$HOME/.tart/vms/$2/config.json"
    geo="${4%pt}"
    jq --argjson w "${geo%x*}" --argjson h "${geo#*x}" '.display.width = $w | .display.height = $h | .displayRefit = false' "$cfg" >"$cfg.new"
    mv "$cfg.new" "$cfg" ;;
  run)
    setstate "$2" running
    echo $$ >"$STUB_DIR/tart-run.pid"
    i=0
    while grep -qx "$2 running" "$LIST" && [ "$i" -lt 600 ]; do sleep 0.2; i=$((i + 1)); done ;;
  stop) setstate "$2" stopped ;;
  ip)
    tries=1
    [ "${3:-}" != --wait ] || tries=100
    for _ in $(seq "$tries"); do
      if [ "$(alive)" = yes ] && grep -qx "$2 running" "$LIST"; then echo 192.0.2.10; exit 0; fi
      sleep 0.1
    done
    exit 1 ;;
  delete)
    { grep -v "^$2 " "$LIST" || true; } >"$LIST.new"
    mv "$LIST.new" "$LIST"
    rm -rf "$HOME/.tart/vms/$2" ;;
esac
exit 0
"""

DOCTOR_STUB = r"""#!/usr/bin/env bash
if [ -f "$STUB_DIR/doctor-block" ]; then
  printf 'macos-vms\tblock\ttwo macOS VMs are already running (dev-vm, ci-runner)\nsummary\tblocking=1\n'
  exit 4
fi
printf 'host\tok\tstub\nsummary\tblocking=0\n'
"""

RELEASE_SHIM = r"""import importlib.util
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("real_vm_release", here / "vm_release_real.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
base = (here / "mock_base.txt").read_text().strip()
net = mod.Net(api_base=base, allow=lambda url: url.startswith("http://127.0.0.1:"))
sys.exit(mod.main(sys.argv[1:], net))
"""

# One file serves as ssh, scp, ssh-keygen, ssh-keyscan, open and ffmpeg (by its own name).
STUB = r"""#!PYTHON -S
import base64, hashlib, json, os, re, signal, subprocess, sys, time
from pathlib import Path

D = Path(os.environ["STUB_DIR"])
FS = D / "fs"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
GUEST_PW = "adm" + "in"


def load():
    return json.loads((D / "state.json").read_text())


def save(st):
    tmp = D / "state.json.new"
    tmp.write_text(json.dumps(st))
    os.replace(tmp, D / "state.json")


def log(line):
    with (D / "stub.log").open("a") as f:
        f.write(line + "\n")


def parse(argv):
    opts, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "-o":
            k, _, v = argv[i + 1].partition("=")
            opts[k.lower()] = v
            i += 2
        elif a == "-i":
            opts["identity"] = argv[i + 1]
            i += 2
        elif a in ("-p", "-l", "-F", "-J", "-c", "-m", "-b", "-t") and not pos:
            i += 2
        elif a.startswith("-") and len(a) > 1 and not pos:
            i += 1
        else:
            pos.append(a)
            i += 1
    return opts, pos


def connect(opts, st):
    if opts.get("stricthostkeychecking") == "yes":
        known = None
        kh = opts.get("userknownhostsfile")
        if kh and Path(kh).exists():
            for line in Path(kh).read_text().splitlines():
                p = line.split()
                if len(p) >= 3 and p[0] == opts.get("hostkeyalias"):
                    known = p[2]
        if known != st["host_key"]:
            return 255, "Host key verification failed."
    pubkey = opts.get("pubkeyauthentication", "yes") != "no"
    if pubkey and "identity" in opts:
        pub = Path(opts["identity"] + ".pub").read_text().split()[1]
        if any(k.split()[1] == pub for k in st["authorized_keys"]):
            return 0, ""
    if os.environ.get("SSH_ASKPASS_REQUIRE") == "force" and os.environ.get("SSH_ASKPASS"):
        out = subprocess.run([os.environ["SSH_ASKPASS"], "Password:"], capture_output=True, text=True).stdout
        if st["password_auth_on"] and out.strip() == GUEST_PW:
            return 0, ""
        return 255, "Permission denied, please try again."
    if st.get("nokey_login_succeeds") and not pubkey:
        return 0, ""
    methods = "publickey,password,keyboard-interactive" if st["password_auth_on"] else "publickey"
    return 255, "guest: Permission denied (" + methods + ")."


def var(text, name):
    m = re.search(name + r"='([^']*)'", text)
    return m.group(1) if m else ""


def fs_path(p):
    return FS / p.lstrip("/")


def gs_ready(t, st):
    return 0 if st["console"] else 1


def gs_osver(t, st):
    print(st["os"])
    return 0


def gs_bootstrap(t, st):
    pub = re.search(r"PUB='(ssh-ed25519 [^' ]+)", t).group(1)
    st["bootstrap_count"] += 1
    st["host_key"] = "NEWHOSTKEY%d" % st["bootstrap_count"]
    st["authorized_keys"].append(pub)
    save(st)
    print("ssh-ed25519 " + st["host_key"] + " stub-host")
    return 0


def gs_lockdown(t, st):
    pub = re.search(r"PUB='(ssh-ed25519 [^' ]+)", t).group(1)
    st["authorized_keys"] = [pub]
    st["sshd_conf"] = True
    if not st.get("sshd_ignores_conf"):
        st["password_auth_on"] = False
    save(st)
    print("lockdown=ok")
    return 0


def gs_identity(t, st):
    st["computername"] = "Demo"
    st["marker"] = var(t, "GOLDEN")
    save(st)
    return 0


def gs_identity_check(t, st):
    print("ComputerName=" + st["computername"])
    print("HostName=demo")
    print("LocalHostName=demo")
    print("RealName=Demo")
    print("marker=" + (st["marker"] or ""))
    print("prompt=1")
    return 0


def gs_desktop(t, st):
    st["desktop"] = True
    save(st)
    return 0


def gs_desktop_check(t, st):
    on = st["desktop"]
    for k, v in [("widgets_standard", "1"), ("widgets_stage", "1"), ("dock_recents", "0")]:
        print(k + "=" + (v if on else "unset"))
    for k in ["su_check", "su_download", "su_critical", "su_config", "su_macos", "store_update"]:
        print(k + "=" + (st.get("su_value", "0") if on else "unset"))
    return 0


def gs_wallpaper(t, st):
    ok = st["desktop"] and fs_path("Pictures/brag-plus-wallpaper-E6E6E2.png").exists()
    print("wallpaper=ok" if ok and not st.get("wallpaper_fails") else "wallpaper=not-set")
    return 0


def gs_app_install(t, st):
    ext = var(t, "EXT")
    if not fs_path("brag-plus-setup/app." + ext).exists():
        print("no such file", file=sys.stderr)
        return 1
    st["installed"][st["app"]["name"]] = True
    save(st)
    print("app=" + st["app"]["name"])
    return 0


def gs_app_verify(t, st):
    app = var(t, "APP")
    if app not in st["installed"]:
        return 1
    a = st["app"]
    print("codesign=" + ("ok" if a["codesign"] else "fail"))
    print("team=" + a["team"])
    print("identifier=" + a["identifier"])
    print("version=" + a["version"])
    print("minos=" + a["minos"])
    print("guestos=" + st["os"])
    return 0


def gs_app_remove(t, st):
    st["installed"].pop(var(t, "APP"), None)
    save(st)
    return 0


def gs_tcc_reset(t, st):
    st["tcc"].append(var(t, "ID"))
    save(st)
    return 0


def gs_app_quit(t, st):
    print("quit=timeout" if st.get("quit_timeout") else "quit=ok")
    return 0


def gs_status(t, st):
    print("guest ComputerName: " + st["computername"])
    print("guest macOS: " + st["os"])
    print("guest apps: " + ",".join(st["installed"]))
    return 0


GS = {k[3:].replace("_", "-"): v for k, v in globals().items() if k.startswith("gs_")}


def argv_command(t, st):
    t = re.sub(r"^exec ", "", t.strip())
    w = t.split()
    if t in ("true", "sync"):
        return 0
    if w[:2] == ["mkdir", "-p"]:
        for p in w[2:]:
            fs_path(p).mkdir(parents=True, exist_ok=True)
        return 0
    if w[:1] == ["chmod"]:
        return 0
    if w[:2] == ["rm", "-f"]:
        fs_path(w[2]).unlink(missing_ok=True)
        return 0
    if w[:3] == ["shasum", "-a", "256"]:
        p = fs_path(w[3])
        if not p.exists():
            return 1
        print(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + w[3])
        return 0
    if w[:1] == ["./demo/demo-input"]:
        if w[1:] == ["check"]:
            return 0 if st["accessibility"] else 3
        return 0
    print("stub: unhandled guest command: " + t, file=sys.stderr)
    return 127


def do_ssh(argv):
    opts, pos = parse(argv)
    words = pos[1:]
    st = load()
    mode = "pw" if os.environ.get("SSH_ASKPASS_REQUIRE") else ("key" if "identity" in opts else "none")
    rc, msg = connect(opts, st)
    if rc:
        log("ssh %s DENIED" % mode)
        print(msg, file=sys.stderr)
        return rc
    text = " ".join(words)
    if text == "bash -s":
        text = sys.stdin.read()
    first, _, rest = text.partition("\n")
    if "scutil --get ComputerName" in first:
        if st["computername"] != "Demo" or not st["marker"]:
            print("vm: the guest identity check failed", file=sys.stderr)
            return 97
        text = rest
    m = re.search(r"# gs:([a-z-]+)", text)
    label = m.group(1) if m else re.sub(r"^exec ", "", text.strip())
    log("ssh %s %s" % (mode, label))
    if label in st["fail"]:
        print("stub: injected failure for " + label, file=sys.stderr)
        return 1
    if m:
        return GS[m.group(1)](text, st)
    return argv_command(text, st)


def do_scp(argv):
    opts, pos = parse(argv)
    src, dst = pos[-2], pos[-1]
    st = load()
    rc, msg = connect(opts, st)
    if rc:
        log("scp DENIED")
        print(msg, file=sys.stderr)
        return rc
    if re.match(r"^[^/]+@[^:]+:", dst):
        remote = dst.split(":", 1)[1]
        data = Path(src).read_bytes()
        if st.get("corrupt_put") and st["corrupt_put"] in remote:
            data += b"x"
        target = fs_path(remote)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        log("scp put " + remote)
    else:
        remote = src.split(":", 1)[1]
        Path(dst).write_bytes(fs_path(remote).read_bytes())
        log("scp get " + remote)
    return 0


def do_keygen(argv):
    path = Path(argv[argv.index("-f") + 1])
    st = load()
    st["keygen_count"] += 1
    save(st)
    path.write_text("STUBPRIVATE\n")
    path.chmod(0o600)
    Path(str(path) + ".pub").write_text("ssh-ed25519 STUBPUBKEY%d brag-plus stub\n" % st["keygen_count"])
    log("ssh-keygen " + str(path.name))
    return 0


def do_keyscan(argv):
    st = load()
    log("ssh-keyscan")
    # Real ssh-keyscan on macOS 27 prints a comment line before the key.
    print("# " + argv[-1] + ":22 SSH-2.0-OpenSSH_10.2")
    print(argv[-1] + " ssh-ed25519 " + st["host_key"])
    return 0


def do_ffmpeg(argv):
    log("ffmpeg")
    Path(argv[-1]).write_bytes(PNG)
    return 0


def report(a, body):
    Path(a[a.index("--report") + 1]).write_text(json.dumps(body))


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
        log("open recorder snapshot")
        Path(a[a.index("--out") + 1]).write_bytes(PNG)
        report(a, {"status": "ok", "scale": 2, "titlebar_px": 56, "content_px": [2560, 1440],
                   "output_px": [2560, 1496], "display_pt": [1280, 720]})
    else:
        log("open recorder record")
        out = Path(a[a.index("--out") + 1])
        Path(a[a.index("--pidfile") + 1]).write_text(str(os.getpid()))
        report(a, {"status": "recording"})
        stop = []
        signal.signal(signal.SIGINT, lambda *_: stop.append(1))
        for _ in range(600):
            if stop:
                break
            time.sleep(0.05)
        out.write_bytes(b"movie")
        report(a, {"status": "ok"})
    return 0


name = os.path.basename(sys.argv[0])
handler = {"ssh": do_ssh, "scp": do_scp, "ssh-keygen": do_keygen, "ssh-keyscan": do_keyscan,
           "ffmpeg": do_ffmpeg, "open": do_open}[name]
sys.exit(handler(sys.argv[1:]))
"""

DEFAULT_STATE: dict[str, Any] = {
    "console": True,
    "host_key": "OLDHOSTKEY",
    "authorized_keys": [],
    "password_auth_on": True,
    "sshd_conf": False,
    "computername": "vanilla",
    "marker": None,
    "os": "27.2",
    "desktop": False,
    "installed": {},
    "app": {
        "name": "CotEditor.app",
        "identifier": IDENT,
        "team": TEAM,
        "version": "7.2.0",
        "minos": "14.0",
        "codesign": True,
    },
    "accessibility": False,
    "host_grant": "denied",
    "keygen_count": 0,
    "bootstrap_count": 0,
    "tcc": [],
    "fail": [],
}
IMAGE = "ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2"
SPEC: dict[str, Any] = {
    "schema_version": 1,
    "app": {
        "name": "CotEditor",
        "slug": "coteditor",
        "source": {
            "kind": "github",
            "repo": "coteditor/CotEditor",
            "tag": "7.2.0",
            "asset": ASSET,
        },
    },
}
MUTATING = re.compile(r"^tart (clone|run|set|stop|ip|delete|pull)( |$)", re.M)


class Release:
    """A local mock of the GitHub release API serving one fake disk image."""

    def __init__(self) -> None:
        self.publish_hash = True
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/repos/coteditor/CotEditor/releases/tags/7.2.0":
                    body = outer.release_json()
                elif self.path == f"/dl/{ASSET}":
                    body = PAYLOAD
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def release_json(self) -> bytes:
        asset: dict[str, Any] = {
            "name": ASSET,
            "size": len(PAYLOAD),
            "browser_download_url": f"{self.base}/dl/{ASSET}",
        }
        if self.publish_hash:
            asset["digest"] = f"sha256:{SHA}"
        return json.dumps({"assets": [asset]}).encode()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class GoldenCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.data = self.tmp / "data"
        self.bin = self.tmp / "bin"
        self.stub = self.tmp / "stub"
        self.skill = self.tmp / "skill"
        for d in (
            self.home,
            self.bin,
            self.stub / "fs",
            self.tmp / "tmp",
            self.skill / "scripts" / "vm",
        ):
            d.mkdir(parents=True)
        self.release = Release()
        self.addCleanup(self.release.close)
        self.addCleanup(self.kill_runner)
        scripts = self.skill / "scripts"
        for name in ("golden.sh", "lib.sh", "tartw.sh"):
            shutil.copy(VM / name, scripts / "vm" / name)
        self.write_exec(scripts / "vm" / "doctor.sh", DOCTOR_STUB)
        shutil.copy(SKILL / "scripts" / "vm_grants.py", scripts / "vm_grants.py")
        shutil.copy(SKILL / "scripts" / "vm_release.py", scripts / "vm_release_real.py")
        (scripts / "vm_release.py").write_text(RELEASE_SHIM)
        (scripts / "mock_base.txt").write_text(self.release.base)
        self.write_exec(self.bin / "tart", TART_STUB)
        for name in ("ssh", "scp", "ssh-keygen", "ssh-keyscan", "open", "ffmpeg"):
            self.write_exec(
                self.bin / name, STUB.replace("#!PYTHON", f"#!{sys.executable}", 1)
            )
        (self.stub / "state.json").write_text(json.dumps(DEFAULT_STATE))
        (self.stub / "list").write_text(f"dev-vm stopped\n{IMAGE} stopped\n")
        helpers = self.data / "vm" / "helpers"
        (helpers / "RecordWindow.app").mkdir(parents=True)
        self.write_exec(helpers / "demo-input", "driver binary stand-in\n")
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "STUB_DIR": str(self.stub),
            "BRAG_PLUS_POLL_SECS": "0",
            "TMPDIR": str(self.tmp / "tmp"),
            "LANG": "C",
        }
        self.spec = self.tmp / "spec.json"
        self.write_spec(SPEC)

    @staticmethod
    def write_exec(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def kill_runner(self) -> None:
        pid_file = self.stub / "tart-run.pid"
        if pid_file.exists():
            try:
                os.kill(int(pid_file.read_text()), signal.SIGKILL)
            except (ProcessLookupError, ValueError):
                pass

    def write_spec(self, body: dict[str, Any]) -> None:
        self.spec.write_text(json.dumps(body))

    def set_state(self, **kw: Any) -> None:  # noqa: ANN401
        path = self.stub / "state.json"
        st = json.loads(path.read_text())
        st.update(kw)
        path.write_text(json.dumps(st))

    def guest_state(self) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads((self.stub / "state.json").read_text())
        return loaded

    def golden(self, *args: str) -> subprocess.CompletedProcess[str]:
        script = self.skill / "scripts" / "vm" / "golden.sh"
        return subprocess.run(
            ["bash", str(script), "--data", str(self.data), "--skill", str(self.skill),
             "--python", sys.executable, *args],
            env=self.env, capture_output=True, text=True, timeout=180, check=False,
        )  # fmt: skip

    def run_spec(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return self.golden("run", "--spec", str(self.spec), *extra)

    def gdir(self) -> Path:
        return self.data / "vm" / "goldens" / GOLDEN

    def golden_json(self) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads((self.gdir() / "golden.json").read_text())
        return loaded

    def steps(self) -> dict[str, str]:
        return {s["id"]: s["status"] for s in self.golden_json()["steps"]}

    def tart_log(self) -> str:
        path = self.stub / "tart.log"
        return path.read_text() if path.exists() else ""

    def stub_log(self) -> str:
        path = self.stub / "stub.log"
        return path.read_text() if path.exists() else ""

    def to_human_stop(self) -> None:
        r = self.run_spec()
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)

    def finish_all(self) -> None:
        self.to_human_stop()
        self.set_state(accessibility=True, host_grant="ok")
        r = self.run_spec()
        self.assertEqual(r.returncode, 12, r.stdout + r.stderr)
        for step in ("desktop-clicks", "app-first-run"):
            r = self.run_spec("--mark", step)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_spec()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class TracerTest(GoldenCase):
    def test_end_to_end_to_the_human_stop_then_finished(self) -> None:
        r = self.run_spec()
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)
        for text in ("sshd-keygen-wrapper", "RecordWindow", "3. Say done."):
            self.assertIn(text, r.stdout)
        steps = self.steps()
        for done in (
            "preflight",
            "clone",
            "display",
            "up",
            "ssh-identity",
            "identity",
            "driver",
            "grants-request",
            "desktop-scripted",
            "app-install",
        ):
            self.assertEqual(steps[done], "done", done)
        self.assertEqual(steps["human-grants"], "human")
        self.assertEqual(self.golden_json()["human_stops"], 1)
        # The guest ends up locked down, neutral and with the verified app.
        st = self.guest_state()
        self.assertFalse(st["password_auth_on"])
        self.assertEqual(st["computername"], "Demo")
        self.assertEqual(st["marker"], GOLDEN)
        self.assertIn("CotEditor.app", st["installed"])
        self.assertEqual(st["tcc"], [IDENT])

        self.set_state(accessibility=True, host_grant="ok")
        r = self.run_spec()
        self.assertEqual(r.returncode, 12, r.stdout + r.stderr)
        self.assertIn("desktop-clicks", r.stdout)
        self.assertEqual(self.run_spec("--mark", "desktop-clicks").returncode, 0)
        self.assertEqual(self.run_spec("--mark", "app-first-run").returncode, 0)
        r = self.run_spec()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        gj = self.golden_json()
        self.assertTrue(all(s["status"] == "done" for s in gj["steps"]))
        self.assertEqual(gj["app"]["team_id"], TEAM)
        self.assertEqual(gj["app"]["identifier"], IDENT)
        self.assertEqual(gj["app"]["sha256"], SHA)
        self.assertEqual(gj["macos"], "27.2")
        self.assertEqual(gj["human_stops"], 1)
        self.assertRegex(gj["config_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(
            {g["what"] for g in gj["grants"]},
            {"host-screen-recording", "guest-accessibility"},
        )
        status = self.golden("status", "--name", GOLDEN)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertNotIn("pending", status.stdout)
        # The VM is stopped and the lock is released.
        self.assertFalse((self.data / "vm" / "locks" / "vm.lock").exists())
        self.assertIn(f"{GOLDEN} stopped", (self.stub / "list").read_text())

        # Every tart call went through tartw.sh (which sets the no-prune variable); none deleted anything.
        log = self.tart_log()
        for verb in ("clone", "set", "run", "stop"):
            self.assertRegex(log, rf"(?m)^tart {verb} ", verb)
        self.assertNotIn("tart delete", log)
        self.assertNotIn("tart pull", log)  # the image was already cached
        self.assertTrue(
            all(
                "NO_PRUNE=set" in line
                for line in log.splitlines()
                if line.startswith("tart ")
            )
        )
        # One key, one host-key bootstrap, one install.
        st = self.guest_state()
        self.assertEqual((st["keygen_count"], st["bootstrap_count"]), (1, 1))

    def test_default_password_is_never_logged_or_stored(self) -> None:
        self.finish_all()
        token = re.compile(r"(?<![\w@/])adm" + r"in(?![\w@])")
        for root, _dirs, files in os.walk(self.data):
            for name in files:
                text = (Path(root) / name).read_text(errors="ignore")
                self.assertIsNone(
                    token.search(text), f"{name} holds the default password"
                )
        self.assertIsNone(token.search(self.stub_log()))
        self.assertIsNone(token.search(self.tart_log()))
        self.assertEqual(
            os.listdir(self.tmp / "tmp"), [], "an askpass folder was left behind"
        )
        self.assertEqual(
            stat.S_IMODE((self.gdir() / "ssh" / "id_ed25519").stat().st_mode), 0o600
        )
        self.assertEqual(stat.S_IMODE((self.gdir() / "ssh").stat().st_mode), 0o700)

    def test_second_run_after_finish_does_nothing(self) -> None:
        self.finish_all()
        before = self.tart_log().count("tart clone"), self.stub_log().count("\n")
        r = self.run_spec()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already complete", r.stdout)
        self.assertEqual(self.tart_log().count("tart clone"), before[0])
        self.assertEqual(self.stub_log().count("\n"), before[1])

    def test_plan_is_read_only(self) -> None:
        r = self.golden("plan", "--spec", str(self.spec))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(GOLDEN, r.stdout)
        self.assertIn("cached on this Mac: yes", r.stdout)
        self.assertFalse((self.data / "vm" / "registry.json").exists())
        self.assertFalse((self.data / "vm" / "goldens").exists())
        self.assertIsNone(MUTATING.search(self.tart_log()))

    def test_sub_command_first_form_is_accepted_and_plan_takes_only_a_spec(
        self,
    ) -> None:
        script = str(self.skill / "scripts" / "vm" / "golden.sh")
        base = [
            "bash", script, "plan", "--data", str(self.data), "--skill", str(self.skill),
            "--spec", str(self.spec),
        ]  # fmt: skip

        def go(*extra: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [*base, *extra],
                env=self.env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )

        self.assertEqual(go().returncode, 0)
        # CR-01: nothing after the spec may select another sub-command or option.
        for extra in (
            ("--mark", "app-first-run"),
            ("run", "--spec", str(self.spec)),
            ("--confirm-sha256", "0" * 64),
        ):
            r = go(*extra)
            self.assertEqual(r.returncode, 2, (extra, r.stdout))
        self.assertIsNone(MUTATING.search(self.tart_log()))


class ResumeAndRefusalTest(GoldenCase):
    def test_interrupted_run_resumes_at_identity_without_repeating(self) -> None:
        self.set_state(fail=["identity"])
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        steps = self.steps()
        self.assertEqual(
            (steps["ssh-identity"], steps["identity"]), ("done", "pending")
        )
        # The runner dies with the interruption: the VM reads as stopped, the lock is left behind.
        self.kill_runner()
        self.set_state(fail=[])
        r = self.run_spec()
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)
        self.assertEqual(self.steps()["identity"], "done")
        st = self.guest_state()
        self.assertEqual((st["keygen_count"], st["bootstrap_count"]), (1, 1))
        log = self.tart_log()
        self.assertEqual(log.count("tart clone"), 1)
        self.assertEqual(log.count("tart run"), 2)
        self.assertEqual(self.stub_log().count("ssh pw bootstrap"), 1)

    def test_an_unfinished_clone_is_reported_and_never_deleted(self) -> None:
        # WR-05: a pending entry may be another golden.sh's clone in progress; nothing proves otherwise.
        reg = self.data / "vm" / "registry.json"
        reg.parent.mkdir(parents=True, exist_ok=True)
        entry = {"name": GOLDEN, "kind": "golden", "status": "pending", "source": IMAGE}
        reg.write_text(json.dumps({"schema_version": 1, "vms": [entry]}))
        for listed in (f"{GOLDEN} stopped\n", ""):  # the VM is there, then it is not
            (self.stub / "list").write_text(
                f"dev-vm stopped\n{IMAGE} stopped\n{listed}"
            )
            r = self.run_spec()
            self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
            self.assertIn("RULE 0", r.stderr)
            self.assertIn(f"delete {GOLDEN}", r.stderr)
            self.assertIsNone(MUTATING.search(self.tart_log()), self.tart_log())
            self.assertEqual(json.loads(reg.read_text())["vms"], [entry])

    def test_name_in_tart_but_not_registered_is_refused_before_any_change(self) -> None:
        (self.stub / "list").write_text(
            f"dev-vm stopped\n{IMAGE} stopped\n{GOLDEN} stopped\n"
        )
        r = self.run_spec()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("did not create", r.stderr)
        self.assertIsNone(MUTATING.search(self.tart_log()))
        self.assertFalse((self.data / "vm" / "goldens").exists())

    def test_bad_specs_exit_2_before_any_change(self) -> None:
        def with_app(**kw: Any) -> dict[str, Any]:  # noqa: ANN401
            app = dict(SPEC["app"])
            app.update(kw)
            return {**SPEC, "app": app}

        source = dict(SPEC["app"]["source"])
        cases: dict[str, tuple[dict[str, Any], str]] = {
            "uppercase slug": (with_app(slug="CotEditor"), "app.slug"),
            "slash in slug": (with_app(slug="a/b"), "app.slug"),
            "long slug": (with_app(slug="a" * 25), "app.slug"),
            "foreign image": ({**SPEC, "image": "ghcr.io/cirruslabs/ubuntu:latest"}, "image must be"),
            "bad display": ({**SPEC, "display": "1280-720"}, "display must"),
            "unit in display": ({**SPEC, "display": "1280x720pt"}, "display must"),
            "unknown key": ({**SPEC, "extra": 1}, "unknown key"),
            "tag with a space": (with_app(source={**source, "tag": "7 .2"}), "source.tag"),
            "http url": (with_app(source={"kind": "url", "url": "http://x.example/a.dmg", "sha256": SHA}), "https"),
            "no source key": ({**SPEC, "app": {"name": "x", "slug": "x"}}, "app.source"),
        }  # fmt: skip
        for label, (body, message) in cases.items():
            with self.subTest(label):
                self.write_spec(body)
                r = self.run_spec()
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(message, r.stderr)
        self.assertIsNone(MUTATING.search(self.tart_log()))
        self.assertFalse((self.data / "vm" / "goldens").exists())

    def test_changed_spec_for_an_existing_golden_is_refused(self) -> None:
        self.to_human_stop()
        self.write_spec({**SPEC, "display": "1600x900"})
        r = self.run_spec()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("different spec", r.stderr)

    def test_doctor_block_stops_before_anything_is_cloned(self) -> None:
        (self.stub / "doctor-block").write_text("")
        r = self.run_spec()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("two macOS VMs", r.stderr)
        self.assertIsNone(MUTATING.search(self.tart_log()))

    def test_mark_only_the_waiting_claude_step(self) -> None:
        self.to_human_stop()
        r = self.run_spec("--mark", "desktop-clicks")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("human-grants", r.stderr)
        self.assertEqual(self.run_spec("--mark", "finish").returncode, 2)

    def test_missing_helpers_are_exit_3(self) -> None:
        shutil.rmtree(self.data / "vm" / "helpers" / "RecordWindow.app")
        r = self.run_spec()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("RecordWindow is not built", r.stderr)


class SshHardeningTest(GoldenCase):
    def test_a_no_key_login_that_succeeds_fails_the_step(self) -> None:
        self.set_state(nokey_login_succeeds=True)
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("password login is still on", r.stderr)
        self.assertEqual(self.steps()["ssh-identity"], "pending")

    def test_sshd_that_ignores_the_drop_in_fails_the_step(self) -> None:
        self.set_state(sshd_ignores_conf=True)
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("still offers more than a key", r.stderr)
        self.assertEqual(self.steps()["ssh-identity"], "pending")

    def test_sshd_config_check_failure_fails_the_step(self) -> None:
        self.set_state(fail=["lockdown"])
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.steps()["ssh-identity"], "pending")


class AppInstallTest(GoldenCase):
    def test_guest_hash_that_differs_installs_nothing(self) -> None:
        self.set_state(corrupt_put="brag-plus-setup/app")
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("hashes to", r.stderr)
        self.assertEqual(self.guest_state()["installed"], {})
        self.assertEqual(self.steps()["app-install"], "pending")

    def test_codesign_failure_removes_the_copy(self) -> None:
        self.set_state(app={**DEFAULT_STATE["app"], "codesign": False})
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("codesign", r.stderr)
        self.assertEqual(self.guest_state()["installed"], {})
        self.assertIsNone(self.golden_json()["app"]["team_id"])

    def test_app_without_a_team_id_is_refused(self) -> None:
        self.set_state(app={**DEFAULT_STATE["app"], "team": "not set"})
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no Team ID", r.stderr)

    def test_minimum_macos_newer_than_the_guest_names_both(self) -> None:
        self.set_state(app={**DEFAULT_STATE["app"], "minos": "28.0"})
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("28.0", r.stderr)
        self.assertIn("27.2", r.stderr)
        self.assertEqual(self.guest_state()["installed"], {})

    def test_a_different_team_id_than_the_pin_stops_the_step(self) -> None:
        self.to_human_stop()
        gj = self.golden_json()
        gj["app"]["team_id"] = "OTHERTEAM1"
        for s in gj["steps"]:
            if s["id"] == "app-install":
                s["status"] = "pending"
        (self.gdir() / "golden.json").write_text(json.dumps(gj))
        r = self.run_spec()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("differs from the one pinned", r.stderr)
        self.assertEqual(self.guest_state()["installed"], {})

    def test_release_without_a_hash_needs_confirmation_then_continues(self) -> None:
        self.release.publish_hash = False
        r = self.run_spec()
        self.assertEqual(r.returncode, 11, r.stdout + r.stderr)
        self.assertIn(SHA, r.stdout)
        self.assertEqual(self.guest_state()["installed"], {})
        wrong = self.run_spec("--confirm-sha256", "0" * 64)
        self.assertEqual(wrong.returncode, 1, wrong.stdout + wrong.stderr)
        r = self.run_spec("--confirm-sha256", SHA)
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)
        self.assertEqual(self.golden_json()["app"]["sha256"], SHA)
        self.assertEqual(
            os.listdir(self.data / "vm" / "downloads"),
            [],
            "download folders were left behind",
        )

    def test_base_golden_has_no_app(self) -> None:
        self.write_spec(
            {
                "schema_version": 1,
                "app": {"name": "Built-in apps", "slug": "base", "source": None},
            }
        )
        r = self.run_spec()
        self.assertEqual(r.returncode, 10, r.stdout + r.stderr)
        gj = json.loads(
            (
                self.data
                / "vm"
                / "goldens"
                / "brag-plus-golden-base-27"
                / "golden.json"
            ).read_text()
        )
        self.assertIsNone(gj["app"])
        self.assertEqual(self.guest_state()["installed"], {})


class LockAndSubcommandTest(GoldenCase):
    def test_vm_lock_held_for_another_purpose_is_exit_4_naming_it(self) -> None:
        lock = self.data / "vm" / "locks" / "vm.lock"
        lock.mkdir(parents=True)
        (lock / "owner").write_text("999 session-take 2026-01-01T00:00:00Z\n")
        r = self.run_spec()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("session-take", r.stderr)
        self.assertNotIn("tart run", self.tart_log())
        self.assertTrue(lock.is_dir(), "the other purpose's lock was removed")

    def test_up_never_takes_the_lock_of_a_live_golden_sh(self) -> None:
        # WR-04: a golden.sh that is still starting the VM owns the lock, even though the VM is not running yet.
        self.to_human_stop()
        self.assertEqual(self.golden("down", "--name", GOLDEN).returncode, 0)
        runs = self.tart_log().count("tart run")
        lock = self.data / "vm" / "locks" / "vm.lock"
        lock.mkdir(parents=True)
        owner = subprocess.Popen(["sleep", "60"])
        self.addCleanup(owner.wait)
        self.addCleanup(owner.kill)
        (lock / "owner").write_text(
            f"{owner.pid} golden-{GOLDEN} 2026-01-01T00:00:00Z\n"
        )
        r = self.golden("up", "--name", GOLDEN)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn(f"pid {owner.pid}", r.stderr)
        self.assertEqual((lock / "owner").read_text().split()[0], str(owner.pid))
        self.assertEqual(self.tart_log().count("tart run"), runs)

    def test_up_with_the_lock_held_by_another_purpose_is_exit_4(self) -> None:
        self.to_human_stop()
        self.assertEqual(self.golden("down", "--name", GOLDEN).returncode, 0)
        runs = self.tart_log().count("tart run")
        lock = self.data / "vm" / "locks" / "vm.lock"
        lock.mkdir(parents=True)
        (lock / "owner").write_text("999 session-take 2026-01-01T00:00:00Z\n")
        r = self.golden("up", "--name", GOLDEN)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("session-take", r.stderr)
        self.assertEqual(self.tart_log().count("tart run"), runs)

    def test_di_snapshot_and_down_follow_the_lock(self) -> None:
        self.to_human_stop()
        r = self.golden("di", "--name", GOLDEN, "click", "10", "20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ssh key ./demo/demo-input click 10 20", self.stub_log())
        snap = self.tmp / "snap.png"
        r = self.golden("snapshot", "--name", GOLDEN, "--out", str(snap))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(snap.stat().st_size > 0)
        self.assertIn("titlebar_px", r.stdout)
        r = self.golden("down", "--name", GOLDEN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.data / "vm" / "locks" / "vm.lock").exists())
        for sub in (
            ["di", "--name", GOLDEN, "click", "1", "1"],
            ["snapshot", "--name", GOLDEN, "--out", str(snap)],
        ):
            r = self.golden(*sub)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("not up under golden.sh", r.stderr)

    def test_status_with_steps_pending_exits_0_and_asks_nothing_of_the_guest_beyond_reading(
        self,
    ) -> None:
        self.to_human_stop()
        r = self.golden("status", "--name", GOLDEN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("human-grants", r.stdout)
        self.assertIn("next: human-grants", r.stdout)
        self.assertIn("guest ComputerName: Demo", r.stdout)
        source = (VM / "golden.sh").read_text()
        self.assertNotIn("System Events", source)
        self.assertNotIn("osascript -e", source)

    def test_remove_deletes_only_the_registered_golden(self) -> None:
        (self.stub / "list").write_text(
            f"dev-vm stopped\n{IMAGE} stopped\nbrag-plus-golden-mine-27 stopped\n"
        )
        for foreign in ("brag-plus-golden-mine-27", "brag-plus-golden-nothing-27"):
            r = self.golden("remove", "--name", foreign)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(
            "brag-plus-golden-mine-27 stopped", (self.stub / "list").read_text()
        )
        self.assertIsNone(MUTATING.search(self.tart_log()))
        self.to_human_stop()
        r = self.golden("remove", "--name", GOLDEN)
        self.assertEqual(r.returncode, 4, "a running golden is not removed")
        self.assertEqual(self.golden("down", "--name", GOLDEN).returncode, 0)
        r = self.golden("remove", "--name", GOLDEN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("image cache", r.stdout)
        listing = (self.stub / "list").read_text()
        self.assertNotIn(GOLDEN, listing)
        self.assertIn(IMAGE, listing)
        self.assertIn("brag-plus-golden-mine-27", listing)
        self.assertFalse(self.gdir().exists())
        deletes = [
            line
            for line in self.tart_log().splitlines()
            if line.startswith("tart delete")
        ]
        self.assertEqual(len(deletes), 1)
        self.assertIn(GOLDEN, deletes[0])
        self.assertNotIn("ghcr.io", deletes[0])
        self.assertIn("NO_PRUNE=set", deletes[0])

    def test_recorder_start_and_stop_read_the_report(self) -> None:
        take = self.tmp / "take"
        take.mkdir()
        script = (
            f'. "{VM}/lib.sh"; vm_paths "{self.data}"; TAKE_DIR="{take}"; REC_TITLE=brag-plus-run-x; '
            'DISPLAY_W=1280; DISPLAY_H=720; rec_start; rec_stop'
        )  # fmt: skip
        r = subprocess.run(
            ["bash", "-c", script],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads((take / "take.json").read_text())["status"], "ok")
        self.assertEqual((take / "take.mov").read_bytes(), b"movie")
        self.assertIn("open recorder record", self.stub_log())


if __name__ == "__main__":
    unittest.main()
