# Fire Dashboard

Turns an old Fire HD 7 into a second screen for Claude Code and Google Antigravity.

It shows your live coding sessions, tells you when one finishes, hits an error or needs you, and keeps a clock and your PC's stats on screen in between. If you choose to, you can also approve or deny Claude Code's permission requests from the tablet.

![The home screen, with a large clock, four sessions and PC stats](docs/home.png)

| Finished | Needs permission |
|---|---|
| ![A dark screen saying a session has finished, with the reply and a green strip running down along the bottom](docs/finished.png) | ![An amber screen showing a command, with Deny and Hold to approve once](docs/permission.png) |

| A question | A plan |
|---|---|
| ![An amber screen with a question and its three options](docs/question.png) | ![An amber screen with a plan's title, summary and section names](docs/plan.png) |

## Read this first

- **It only works with one tablet:** the Fire HD 7 from 2014, codename `ariel`, running LineageOS 14.1. The scripts refuse anything else.
- **The tablet needs its bootloader unlocked first.** This project doesn't do that for you, and a mistake there can break the tablet for good.
- **The tablet is not a secure device.** Any computer it's plugged into gets full control of it without asking. Keep Wi-Fi off, and don't leave it lying around with approving turned on.
- **It adds hooks to Claude Code** in `~/.claude/settings.json`, and to Antigravity in `~/.gemini/config/hooks.json` if you use it. You'll see each change before it's made, and it can be taken out again.

This is a personal project. It isn't made or endorsed by Anthropic, Google or Amazon, and it comes with no warranty.

## What you need

- A Fire HD 7 with LineageOS 14.1, and a USB cable that carries data.
- A Linux desktop with systemd. I've only tested it on Fedora 45 with KDE Plasma.
- Claude Code, Docker, `adb`, and the Python modules `psutil` and `dbus-fast`.

Some things depend on your PC. GPU stats need an NVIDIA card. Approving needs a desktop that reports whether the screen is locked, and KDE Plasma does.

## Preparing the tablet

Both guides are by Rortiz2 on XDA, who did the hard work of keeping this tablet alive. Read each one fully before you start.

1. [Unlock the bootloader and install TWRP](https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/). Use version 1.1 or newer, because 1.0 has a bug that makes the tablet restart in a loop at random.
2. [Install LineageOS 14.1](https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-hd6-7-ariel.4702111/). Leave out the Google apps. They use about a third of the tablet's memory, and nothing here needs them.

Already have LineageOS with Google apps on it? Wipe `system`, `data` and `cache` before you reinstall, or the installer puts the Google apps back. This erases the tablet.

## Set it up with Claude

This is a companion for Claude Code, so Claude Code can set it up for you. Connect the tablet, then:

```
git clone https://github.com/retro-specced/fire-dashboard.git
cd fire-dashboard
claude
```

Then type `/setup`.

Claude checks your PC and tablet, tells you what's missing, and asks before each change. It runs the scripts in this repo and doesn't unlock or flash anything. Keep the folder where it is afterwards, because the bridge runs from it.

To take it all out again, type `/undo`.

## Or set it up by hand

Run these from the project folder, in this order.

| Command | What it does |
|---|---|
| `scripts/check` | Checks the PC and tablet. Changes nothing |
| `scripts/build` | Builds the app. This downloads Google's Android build tools and accepts their licence |
| `scripts/install-tablet` | Installs the app. Add `--upside-down` if the tablet stands the other way up |
| `scripts/hooks.py show` | Shows what will change in your Claude Code settings |
| `scripts/install-pc` | Starts the bridge at login and adds the hooks |
| `scripts/antigravity.py add` | Optional. Connects Google Antigravity. Use `show` first to see the change |
| `scripts/demo` | Shows sample alerts, so you can see it working |
| `scripts/setup-tablet` | Optional. Makes the tablet start straight into the dashboard |

To remove it, run `scripts/setup-tablet undo` and then `scripts/undo`, which disconnects both apps.

I run my own tablet in dashboard-only mode, but `scripts/setup-tablet undo` has only had a dry run so far. If it goes wrong, reinstalling LineageOS gives you a clean tablet again.

## Using it

- **Teal** is calm and **amber** needs you.
- **Dark** is an alert. A green strip means finished and a red strip means an error.
- **The picture** tells you which app it is: a terminal window for Claude Code, a planet for Antigravity.
- **Questions and plans** show on the tablet, but the panels aren't buttons. You answer on your PC.
- **Tap** an alert to dismiss it, or let it close by itself. The strip along the bottom shows how long is left.
- **Hold the clock** to turn on quiet mode, so alerts don't wake the screen.
- **Hold the bottom of the home screen** for three seconds to open Android's settings.
- **Swipe down** from the top for brightness. The calm screen dims from 22:00 to 07:00.

The tablet sleeps when your PC locks and wakes when you unlock it. Its power button works as usual. "Finished" only shows for turns that took at least 20 seconds.

Charging stops at 80% and starts again at 65%, because these batteries are old and constant charging wears them. Check the case for bulging now and then, and stop using the tablet if you see any.

## Approving from the tablet

This is off until you turn it on yourself:

```
scripts/approvals on
```

To approve, hold the button for about a second. Each approval covers one request, and there is no "always allow". You'll still see the normal prompt on your PC and can answer there instead.

The tablet sends you back to the PC when:

- the command is too long to show in full
- your PC is locked
- Claude asks a question or shows a plan
- the command could press the tablet's own button
- it can't tell which prompt is on your screen

You'll rarely see requests in auto mode, because Claude Code usually decides without asking.

**A limit to know about:** a program with free use of `adb` could press the button itself. The setup makes Claude Code ask before it runs commands like that, but the check only reads the command's text, so a script could get around it. Don't add `adb` to your always-allow rules.

If the tablet was out of your hands, run `scripts/install-tablet --new-secret`.

## Antigravity

Sessions, finished and error alerts work the same way as for Claude Code. Permission requests show on the tablet too, but you answer them in Antigravity.

That's because Antigravity's hooks run before it decides whether to ask you, and it waits for them. Answering from the tablet would mean pausing your work or skipping Antigravity's own checks, so the dashboard does neither. The hook always replies that it has no opinion.

I've tested this with the Antigravity app 2.43 on Linux. The IDE and the command-line tool share the same hooks file, so they should show up as well, but I haven't tried them. A session leaves the home screen after 30 quiet minutes.

To know when Antigravity is waiting for you, the bridge reads step numbers and titles from its files in `~/.gemini`. Those files aren't documented and could change. For the "Finished" text, the hook reads the last reply from the conversation's log.

## How it works

A small Python service on your PC, the bridge, listens to hooks from Claude Code and Antigravity and sends what matters to an app on the tablet. They talk through the USB cable and private sockets, so no network port is opened. The app asks for no Android permissions. Commands are held in memory only and never written to a log.

The bridge also reads Claude Code's session files in `~/.claude/sessions` to know when a real prompt is on your screen. Those files aren't documented and could change. If they do, approving stops working and you answer on the PC until it's fixed.

To see what the bridge is doing, run `journalctl --user -u fire-dashboard`.

## Change it

Ask Claude. `CLAUDE.md` explains how the project fits together and which safety rules have to stay.

For your own alert pictures, copy `tablet/src/local/firedash/Art.java` to `tablet/private/`, edit the copy and build again. Git ignores that folder.

Run the tests with `python3 -m unittest discover -s bridge`. They don't need a tablet.

## Licence

GPL-3.0. The bundled fonts, Red Hat Display and JetBrains Mono, use the SIL Open Font License. Their licences are in `tablet/assets`.
