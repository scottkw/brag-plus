"""Static proof of what SKILL.md routes and what it pre-approves.

A pre-approved command runs without asking the user, so every command that
creates, boots, records, builds, signs, downloads, installs, sends input to a
guest or raises the take budget must not match any allowed-tools rule. Rules
are matched like Claude Code does: the text between `Bash(` and `)`, with `*`
standing for any characters.
"""

import re
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent / "skills" / "brag-plus"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFERENCES = SKILL_DIR / "references"

SD = "${CLAUDE_SKILL_DIR}"
PY = "${CLAUDE_PLUGIN_DATA}/venv/bin/python -I"
PD = "${CLAUDE_PLUGIN_DATA}"
GOLDEN = f'bash {SD}/scripts/vm/golden.sh --data "/d" --skill "/s"'
HOLD = f'bash {SD}/scripts/vm/hold.sh --data "/d" --run "/r"'


# Pre-approved forms: sub-command first, literal values, one trailing *.
def golden_pre(sub: str) -> str:
    return f"bash {SD}/scripts/vm/golden.sh {sub} --data {PD} --skill {SD}"


def hold_pre(sub: str) -> str:
    return f"bash {SD}/scripts/vm/hold.sh {sub} --data {PD}"


SESSION = f'bash {SD}/scripts/vm/session.sh --data "/d" --skill "/s" --run "/r"'
BUILD = f'bash {SD}/scripts/vm/build-helpers.sh --data "/d" --skill "/s"'
TARTW = f'bash {SD}/scripts/vm/tartw.sh --data "/d"'

# Pre-approved: read-only, or writing only inside the run folder.
APPROVED = [
    f'bash {SD}/scripts/vm/doctor.sh --data "/d" --skill "/s"',
    f'bash {SD}/scripts/vm/doctor.sh --data "/d" --skill "/s" --json',
    f'{golden_pre("plan")} --spec "/r/vm/spec.json"',
    f"{golden_pre('status')} --name brag-plus-golden-textedit-27",
    f'{hold_pre("windows")} --run "/r"',
    f'{PY} {SD}/scripts/vm_grants.py status --data "/d"',
    f'{PY} {SD}/scripts/vm_grants.py status --data "/d" --golden g --json',
    f'{PY} {SD}/scripts/vm_takes.py frames --run "/r" --take 1',
    f'{PY} {SD}/scripts/vm_takes.py verdict --run "/r" --take 1',
    f'{PY} {SD}/scripts/vm_takes.py report --run "/r"',
    f'{PY} {SD}/scripts/vm_takes.py accepted --run "/r"',
    f'{PY} {SD}/scripts/vm_footage.py normalize --run "/r" --trim-in 0 --trim-out 9',
    f'{PY} {SD}/scripts/vm_footage.py probe --run "/r"',
    f'{PY} {SD}/scripts/vm_compose.py align --run "/r" --intro 2.5',
    f'{PY} {SD}/scripts/vm_compose.py compose --run "/r" --skill "/s"'
    ' --data "/d" --shape 16:9',
    f'bash {SD}/scripts/preflight.sh --data "/d" --skill "/s" --mode vm --voice kokoro',
]

# Never pre-approved: each must ask the user (with the earlier captures and decisions).
FORBIDDEN = [
    SESSION,
    f"{SESSION} --hold",
    f"{SESSION} --hold --idle 5",
    f'{GOLDEN} run --spec "/r/vm/spec.json"',
    f'{GOLDEN} run --spec "/r/vm/spec.json" --confirm-sha256 abc',
    f"{GOLDEN} up --name g",
    f"{GOLDEN} down --name g",
    f'{GOLDEN} snapshot --name g --out "/r/vm/snap.png"',
    f"{GOLDEN} di --name g click 1 2",
    f"{GOLDEN} finish --name g",
    f"{GOLDEN} remove --name g",
    f"{BUILD} identity",
    f"{BUILD} recorder",
    f"{BUILD} driver",
    f"{BUILD} teardown",
    f"{BUILD} status",
    f"{TARTW} pull ghcr.io/cirruslabs/macos-golden-gate-vanilla:27.2",
    f"{TARTW} clone a b",
    f"{TARTW} run b",
    f"{TARTW} delete b",
    f"{TARTW} list",
    f'{PY} {SD}/scripts/vm_grants.py request --data "/d"',
    f'{PY} {SD}/scripts/vm_grants.py record-guest --data "/d" --golden g',
    f'{PY} {SD}/scripts/vm_takes.py new --run "/r"',
    f'{PY} {SD}/scripts/vm_takes.py extend --run "/r" --budget 4'
    " --reason-file /r/why.txt",
    f"{HOLD} di click 1 2",
    f'{HOLD} snapshot "/r/vm/shot.png"',
    f"{HOLD} stop",
    # CR-01: the sub-command must not be smuggled into a value or a later argument.
    # the old option-first order is not pre-approved
    f'{GOLDEN} plan --spec "/r/vm/spec.json"',
    f"{GOLDEN} status --name brag-plus-golden-textedit-27",
    f"{HOLD} windows",
    f'{GOLDEN} run --spec "/r/a plan --spec b.json"',
    f'{GOLDEN} run --spec "/r/a status --name b"',
    f'{GOLDEN} di --name brag-plus-golden-x-27 type "plan --spec x"',
    f'{GOLDEN} di --name brag-plus-golden-x-27 type "status --name x"',
    f"{HOLD} di type windows",
    f"{HOLD} di type --enter windows",
    f'{golden_pre("run")} --spec "/r/a plan --spec b.json"',
    f'{golden_pre("di")} --name g type "plan --spec x"',
    f'{hold_pre("di")} --run "/r" type windows',
    f'bash {SD}/scripts/install.sh --data "/d" --skill "/s" tart',
    f"{PY} {SD}/scripts/vm_release.py fetch --url u",
    f'{PY} {SD}/scripts/frame_scan.py decide --run "/r"',
    f'{PY} {SD}/scripts/shots.py web --run "/r"',
    f'{PY} {SD}/scripts/capture_mac.py shot --run "/r"',
    f'{PY} {SD}/scripts/capture_mac.py apps --run "/r"',
    f'{PY} {SD}/scripts/wire_hero.py apply --run "/r"',
    f'{PY} {SD}/scripts/eleven.py synth --run "/r"',
    f'{PY} {SD}/scripts/audition.py make --run "/r"',
]

# Words that must not appear in any rule at all.
NEVER_IN_A_RULE = (
    "session.sh",
    "install.sh",
    "build-helpers.sh",
    "tartw.sh",
    "vm_release.py",
    "capture_mac.py",
)


def frontmatter() -> str:
    text = SKILL_MD.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, "SKILL.md has no frontmatter"
    return match.group(1)


def allowed_rules() -> list[str]:
    """The inner text of every `Bash(...)` entry in the allowed-tools list."""
    lines = frontmatter().splitlines()
    start = lines.index("allowed-tools:")
    rules: list[str] = []
    for line in lines[start + 1 :]:
        match = re.fullmatch(r"  - Bash\((.*)\)", line)
        if match is None:
            break
        rules.append(match.group(1))
    return rules


def rule_matches(rule: str, command: str) -> bool:
    pattern = ".*".join(re.escape(part) for part in rule.split("*"))
    return re.fullmatch(pattern, command) is not None


def matching_rules(command: str) -> list[str]:
    return [rule for rule in allowed_rules() if rule_matches(rule, command)]


class RuleParsing(unittest.TestCase):
    def test_the_allowed_tools_list_is_read(self) -> None:
        rules = allowed_rules()
        self.assertGreater(len(rules), 30)
        self.assertEqual(len(rules), len(set(rules)), "a rule is listed twice")

    def test_the_matcher_treats_star_as_any_text_only_where_written(self) -> None:
        self.assertTrue(rule_matches("a b *", "a b c d"))
        self.assertFalse(rule_matches("a b *", "a bc d"))
        self.assertTrue(rule_matches("x * y", "x 1 2 y"))
        self.assertFalse(rule_matches("x * y", "x 1 2 y z"))
        self.assertFalse(rule_matches("x windows", "x windows --extra"))


class Routing(unittest.TestCase):
    def test_every_named_reference_exists(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        named = set(re.findall(r"references/([A-Za-z0-9_-]+\.md)", text))
        self.assertTrue(named)
        for name in sorted(named):
            self.assertTrue((REFERENCES / name).is_file(), f"missing reference {name}")

    def test_every_vm_reference_is_named(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        for path in sorted(REFERENCES.glob("vm-*.md")):
            self.assertIn(f"references/{path.name}", text, f"{path.name} is not routed")

    def test_the_vm_stages_are_routed(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        for needle in (
            "--mode vm",
            "vm-golden.md",
            "vm-grants.md",
            "vm-scenes.md",
            "vm-post.md",
            "vm_compose.py align",
            "vm_compose.py compose",
            "partly manual",
            "take N of M",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("Not yet: VM", text)
        self.assertNotIn("Not yet available: VM", text)

    def test_every_rule_names_a_script_that_exists(self) -> None:
        for rule in allowed_rules():
            match = re.search(r"\$\{CLAUDE_SKILL_DIR\}/(scripts/[\w/.-]+)", rule)
            self.assertIsNotNone(match, rule)
            assert match is not None
            self.assertTrue((SKILL_DIR / match.group(1)).is_file(), rule)

    def test_python_rules_use_a_known_interpreter(self) -> None:
        for rule in allowed_rules():
            if ".py" in rule:
                self.assertRegex(
                    rule,
                    r"^(python3|\$\{CLAUDE_PLUGIN_DATA\}/venv/bin/python)"
                    r" -I \$\{CLAUDE_SKILL_DIR\}/scripts/",
                )
            else:
                self.assertTrue(
                    rule.startswith("bash ${CLAUDE_SKILL_DIR}/scripts/"), rule
                )


class Approvals(unittest.TestCase):
    def test_every_pre_approved_vm_command_has_a_rule(self) -> None:
        for command in APPROVED:
            self.assertTrue(matching_rules(command), f"not pre-approved: {command}")

    def test_nothing_that_must_ask_is_pre_approved(self) -> None:
        for command in FORBIDDEN:
            self.assertEqual(
                matching_rules(command), [], f"pre-approved but must ask: {command}"
            )

    def test_no_rule_names_a_command_that_must_ask(self) -> None:
        for rule in allowed_rules():
            for word in NEVER_IN_A_RULE:
                self.assertNotIn(word, rule)

    def test_golden_and_hold_rules_name_their_sub_command_first(self) -> None:
        for rule in allowed_rules():
            if "golden.sh" in rule:
                self.assertRegex(
                    rule,
                    r"golden\.sh (plan|status) --data \$\{CLAUDE_PLUGIN_DATA\}"
                    r" --skill \$\{CLAUDE_SKILL_DIR\} --(spec|name) \*$",
                )
            if "hold.sh" in rule:
                self.assertRegex(
                    rule, r"hold\.sh windows --data \$\{CLAUDE_PLUGIN_DATA\} --run \*$"
                )

    def test_no_rule_has_a_star_followed_by_more_text(self) -> None:
        for rule in allowed_rules():
            self.assertNotIn("*", rule[:-1], rule)  # a single trailing * at most

    def test_the_frontmatter_has_no_quoted_or_variable_forms(self) -> None:
        for rule in allowed_rules():
            self.assertNotIn('"', rule)
            self.assertNotIn("$(", rule)
            self.assertNotRegex(rule, r"\$[A-Za-z_]")  # only the two ${...} values


if __name__ == "__main__":
    unittest.main()
