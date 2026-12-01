# VM mode: helpers, grants and when they are due

VM mode records a real app running in a Tart virtual machine. It needs two small helpers built on this computer, one signing identity, and two macOS permissions that only the user can switch on. VM mode is partly manual, because macOS forces a person to click each permission; the skill shows the steps and checks the result, and never switches a permission on itself. Use the resolved values from SKILL.md for `<DATA>` and `${CLAUDE_SKILL_DIR}`.

## What is granted, and why

| Permission | Granted to | Where | How often | Why |
|---|---|---|---|---|
| Screen Recording | RecordWindow (bundle id `dev.bragplus.RecordWindow`), never the terminal app | this Mac | macOS asks again about once a month | RecordWindow captures the one Tart window of a brag-plus VM; it captures no screen, region or other app |
| Accessibility | `sshd-keygen-wrapper`, inside each golden VM | the golden | once per golden | the input driver posts mouse and key events from an SSH session in the guest |
| Whatever the demoed app needs | the demoed app | the golden | once per golden | for example a camera or screen permission the app itself asks for |

The host needs no Accessibility grant: all input is posted inside the guest. The input driver refuses to post anywhere but a brag-plus guest (it must run inside a virtual machine, the ComputerName must be Demo, and `~/.brag-plus-guest` must exist), so it cannot act on this Mac.

## The confirmations you give first, in the tools stage

Each step below is its own question; none runs without a yes.

1. Signing identity: `bash ${CLAUDE_SKILL_DIR}/scripts/vm/build-helpers.sh --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" identity`. Creates one self-signed code-signing certificate for this user in a dedicated keychain under `<DATA>/vm/signing`. The keychain is never added to the keychain search list, and the build fails if the list changes.
2. Recorder build: the same command with `recorder`. Builds `RecordWindow.app` with the Xcode command line tools and signs it with that identity only. It refuses to finish unless the signature's designated requirement names the bundle id and the certificate, because an ad-hoc signature would make macOS ask for the grant again after every rebuild.
3. Driver build: the same command with `driver`. Builds `demo-input` for the guest.

`status` shows all three at once (identity, recorder, driver as ok, stale or missing). A helper is rebuilt only when its source changed.

The bundle id and the certificate are what macOS ties the Screen Recording grant to. Keep both: if the identity is recreated (teardown, or deleting the keychain), the grant must be given again.

## Host Screen Recording, step by step

1. Run `<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_grants.py request --data "<DATA>"`. The first run reports denied; that is expected, it adds RecordWindow to the list switched off, and it opens the Screen Recording pane.
2. Give the user these steps word for word and wait:
   1. Open System Settings, Privacy and Security, Screen and System Audio Recording.
   2. Turn on RecordWindow (never the terminal app).
   3. If macOS offers Quit and Reopen, choose Later.
3. Run the request again. Exit 0 records the grant with today's date; exit 3 means it is still off, so show the steps again.

Run the request right before every golden step and every take, so a grant that lapsed is found before filming, not in the footage.

## Guest Accessibility, step by step

Golden setup does this once per golden: it asks the user to open System Settings, Privacy and Security, Device Control and Data Access (Accessibility before macOS 27) inside the golden and turn on `sshd-keygen-wrapper`, then runs `demo-input check` in the guest. Exit 0 means the driver may post, and `vm_grants.py record-guest --data "<DATA>" --golden <name>` records it. Exit 3 means the switch is still off.

## When a grant is due

`<DATA>/venv/bin/python -I ${CLAUDE_SKILL_DIR}/scripts/vm_grants.py status --data "<DATA>"` is read-only. It prints each grant with the date it was given and, for the host grant, the re-confirmation due date and the days left. Add `--golden <name>` to include that golden's row, and `--json` for machine-readable rows.

- The due date is the grant date plus 30 days, or an earlier date from macOS's own approvals file (`~/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist`) when it has one for RecordWindow. If that file is absent or unreadable, status says so and uses the 30-day policy. macOS may ask sooner or later than the date; the date is a planning aid, and the request before each take is the real check.
- Exit 0: in order. Exit 4: a grant is missing, past due, or due within 3 days; the steps are printed.
- When macOS asks again, the same RecordWindow switch is confirmed. A request that finds the recorder granted while the grant is due or past due counts as that confirmation and restarts the 30 days.
- The guest Accessibility grant has no due date unless the demoed app captures the screen itself.

## Signing-key security note

The keychain password sits in a file only this user can read, next to the keychain. Any program running as this user can therefore sign as RecordWindow and capture the screen without a prompt. The key signs nothing else and is used for nothing else, but treat it like any credential kept on a personal computer.

## Teardown

To remove everything this stage created:

`bash ${CLAUDE_SKILL_DIR}/scripts/vm/build-helpers.sh --data "<DATA>" --skill "${CLAUDE_SKILL_DIR}" teardown`

It resets the recorder's Screen Recording entry (`tccutil reset ScreenCapture dev.bragplus.RecordWindow`), deletes the keychain and identity, removes the built helpers, and drops the host grant record. Guest records stay, because they belong to the goldens. Building again later creates a new identity, so the Screen Recording grant must be given again.
