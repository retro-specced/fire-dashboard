---
name: setup
description: Set up Fire Dashboard on this PC and the connected Fire HD 7, step by step.
disable-model-invocation: true
---

# Set up Fire Dashboard

Guide the user from a connected tablet to a working dashboard. They may not know Android or Linux well, so explain each step in a sentence or two of plain language, and say what they should see.

## Ground rules

- Use the scripts in `scripts/`. Don't write replacements for them, and don't edit them to get past a failed check.
- Never unlock, flash or wipe the tablet, and never touch its bootloader, recovery or partitions. If it isn't ready, send the user to "Preparing the tablet" in `README.md` and stop.
- You can't type the user's password. When something needs `sudo`, give them the command to run in their own terminal and wait.
- Never run `scripts/approvals on`, and never change that setting yourself. It decides whether the tablet can approve your own commands, so it's the user's to turn on.
- Don't print the tablet's serial number or secret.
- If a step fails, show the actual error and find the cause. Don't move on and don't guess.

## Steps

### 1. Explain and ask

Say what's about to happen: an app goes on the tablet, a small background service runs on the PC, and hooks are added to their Claude Code settings. Mention that `/undo` takes it out again. Ask if they want to go ahead.

### 2. Check

Run `scripts/check`. It changes nothing.

- `MISSING` must be fixed first. For packages, work out their distribution from `/etc/os-release` and give the exact install command. Then run the check again.
- `LIMITED` is optional. Say what they'd lose.
- If the tablet isn't a Fire HD 7 (`ariel`), stop. Other tablets aren't supported, even similar ones.
- If the tablet isn't found, ask them to turn its screen on, enable USB debugging, and try another cable. Many cables only charge.

Also look at where this folder is and what's already installed:

- If the folder is somewhere temporary, such as `/tmp` or Downloads, ask them to move it before you go on. The service and hooks run from here.
- If `scripts/hooks.py show` or `systemctl --user list-unit-files` reveals another copy of this dashboard, stop and ask which one they want. Two copies can't share a tablet.

### 3. Build the app

Tell them this downloads Google's Android build tools into a Docker image that takes about 1.5 GB, and accepts Google's Android SDK licence. Ask first. Then run `scripts/build`, which can take several minutes the first time. Run it in the background if it may pass your time limit.

### 4. Install it on the tablet

Run `scripts/install-tablet`.

### 5. Connect Claude Code

Run `scripts/hooks.py show` and summarise the change for them:

- hooks that tell the dashboard what each session is doing
- ask rules, so Claude Code checks with them before commands that could press the tablet's screen or use its secret

Ask before you apply it. Then run `scripts/install-pc`. It makes a backup of the settings file and prints where it is.

Check that it worked with `systemctl --user is-active fire-dashboard` and `journalctl --user -u fire-dashboard -n 10 -o cat`. You should see "tablet connected" within about ten seconds.

### 6. Optional: connect Antigravity

If `~/.gemini/config` exists, they probably use Google Antigravity. Ask if they want it on the dashboard too. If so:

1. Run `scripts/antigravity.py show` and explain it: one hook that tells the dashboard what a session is doing. It never approves or blocks anything, and requests are answered in Antigravity as usual.
2. Ask before you apply it, then run `scripts/antigravity.py add`.
3. Ask them to restart Antigravity.

### 7. See it working

Run `scripts/demo 5` and ask what they saw. They should get the home screen, then a finished, an error and a "needs you" screen.

If the picture is upside down, run `scripts/install-tablet --upside-down`.

### 8. Optional: dashboard only

Offer `scripts/setup-tablet`. It makes the tablet start straight into the dashboard by turning off its other apps, its lock screen and its old home screen. `scripts/setup-tablet undo` reverses it.

It needs a restart to finish. Before that, ask two things:

- Do the tablet's volume buttons work? They're needed to reach recovery if it ever fails to start.
- Did they use version 1.0 of the bootloader unlock? It can get stuck restarting. Holding the power button until the tablet is fully off, then turning it on, usually fixes that.

If they're unsure or can't reach recovery, suggest skipping this step. The dashboard works without it. Only restart the tablet once they agree.

### 9. Optional: approving from the tablet

Explain that the tablet is display only for now, and what approving means:

- Anyone who can touch the tablet while the PC is unlocked could approve a command.
- The tablet itself has no protection against someone plugging it into another computer.

This is for Claude Code only. Antigravity requests can't be answered from the tablet.

If they want it, ask them to run `scripts/approvals on` themselves, in a normal terminal, from this folder. It asks them to confirm by typing a word.

To try it, have them open another terminal in an empty folder, run `claude --permission-mode default`, and ask it to create a file with `touch test.txt`. The tablet should turn amber. Holding the button for a second approves it.

### 10. Finish

Tell them briefly:

- Keep this folder where it is. If they move it, they should run `scripts/install-pc` again.
- New Claude Code sessions appear by themselves. Sessions that were already open might need a restart.
- Hold the clock for quiet mode.
- The battery is old, so check the case for bulging now and then.
- `/undo` removes everything.

Say plainly which steps you checked and which you skipped.
