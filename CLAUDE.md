# Fire Dashboard

A Fire HD 7 (2014, `ariel`) as a USB second screen for Claude Code and Google Antigravity. If the user wants to install or remove it, tell them to type `/setup` or `/undo`.

## Layout

- `bridge/model.py`: all state and approval rules. No input or output, so it's easy to test.
- `bridge/cards.py`: turns questions and plans into a short layout for the tablet.
- `bridge/bridge.py`: the service. Connects hooks, PC stats, `adb` and the tablet.
- `bridge/hook.py`: runs inside Claude Code for every event. It must never fail loudly, print anything unexpected or slow Claude Code down.
- `bridge/antigravity_hook.py` and `bridge/antigravity.py`: the same for Google Antigravity. The hook must always answer `{}`, quickly. The reader only opens files under `~/.gemini`, read only.
- `tablet/`: a Java app for Android API 25, drawn on one canvas at 1280 x 800, with no libraries and no permissions.
- `scripts/`: everything that changes the PC or tablet. Use these instead of writing your own commands.
- Settings and the tablet's secret are in `~/.config/fire-dashboard`. The user service is `fire-dashboard`.

## Working on it

- Test with `python3 -m unittest discover -s bridge`. No tablet needed.
- After changing the bridge, run `systemctl --user restart fire-dashboard`. Changes to `hook.py` affect every Claude Code session straight away.
- After changing the app, run `scripts/build` and `scripts/install-tablet`.
- Show the user a mockup before a visual change, and check the result with `adb exec-out screencap -p`.

## Safety rules that must stay

If the user asks for something that breaks one of these, explain the risk before doing anything.

- A request is shown, and can be approved, only while Claude Code's session file says a real permission prompt is on the PC's screen. Claude Code also sends `PermissionRequest` while auto mode is still reviewing a call. Approving then would skip that review.
- Approving is off by default. Only the user turns it on, by running `scripts/approvals on` in their own terminal. Don't run it for them, edit the setting or work around the check.
- Antigravity requests are display only. Its hook runs before Antigravity decides whether to ask, so answering there would skip its own checks. Never return a decision from that hook.
- Anything uncertain means "answer on the PC". Approving always covers one request, never "always allow".
- Every field of a request and every hidden character is shown. If it doesn't all fit, it can't be approved.
- Commands are never logged, and no network port is opened.
- Don't print the tablet's secret or serial number, or put them in an issue or commit.

## Tablet hazards

- **Never write to the bootloader, `TEE1`, `TEE2`, `UBOOT`, recovery or the partition table.** On this tablet that can't be repaired.
- Don't unlock, flash or wipe the tablet. Point the user to the guides in `README.md`.
- Restart it only if the user agrees. Tablets with version 1.0 of the unlock can get stuck restarting. Holding the power button until it's fully off, then turning it on, usually fixes that.
