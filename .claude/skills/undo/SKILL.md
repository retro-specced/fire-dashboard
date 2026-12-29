---
name: undo
description: Remove Fire Dashboard from this PC and, if wanted, from the tablet.
disable-model-invocation: true
---

# Remove Fire Dashboard

1. Ask whether to remove it from the PC only, or from the tablet as well. The tablet part needs the tablet connected, and it has to happen first.
2. **Tablet, if wanted:** run `scripts/setup-tablet undo`. It removes the app and brings back the ordinary apps, home screen and lock screen. The tablet needs a restart afterwards. Ask before restarting it.
3. **PC:** run `scripts/undo`. It takes the hooks and ask rules out of the Claude Code settings, disconnects Antigravity, and removes the background service. It backs up each settings file it changes.
4. Check it: `scripts/hooks.py show` should list the hooks as something it would add, and `systemctl --user is-active fire-dashboard` should not say `active`.
5. Tell them what's left, and that they can delete it themselves:
   - `~/.config/fire-dashboard`, with the tablet's secret and settings
   - the Docker image `fire-dashboard-build`, about 1.5 GB
   - this folder, including `secrets/`, which holds the key that signs the app
   - the settings backups next to `~/.claude/settings.json`

Don't delete any of those unless they ask. LineageOS stays on the tablet.
