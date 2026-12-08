---
name: oldphone-deck
description: Turn any old phone (Android or iPhone, any browser) into a desk panel for the computer, showing CPU, RAM, disk, live Claude Code and Codex sessions, and touch buttons for media keys, links and apps. One Python file, nothing installed on the phone. Use when the user wants a second screen, stream-deck style buttons, or a PC monitor on an old phone.
---

# oldphone-deck

Serves a full-screen panel over Wi-Fi from one Python file. The phone only needs a browser.

## Steps
1. Start it on the computer:
   ```bash
   python oldphone_deck.py
   ```
   It prints a link like `http://192.168.1.20:8787/?t=<token>`. The first run writes `deck.json` with a random token and default buttons.
2. Open that link on the phone (same Wi-Fi), then "Add to Home screen" for a full-screen app icon.
3. Edit buttons in `deck.json` and restart. Each button has an `id`, a `label` and one action:
   - `"keys"`: `play_pause`, `next`, `prev`, `vol_up`, `vol_down`, `mute` (Windows natively; Linux via playerctl/pactl)
   - `"open"`: a URL or file to open on the computer
   - `"run"`: a command as a list, for example `["code", "C:/projects/app"]`
   Optional `"name"` at the top level replaces the computer name shown on the panel.
4. Check the setup without a phone: `python oldphone_deck.py --demo`.

## Safety
- Every request needs the token from the link. Anyone without it gets 403.
- The phone can only press buttons that exist in `deck.json` on the computer. It can never send a command.
- Sessions are read from file names and times in `~/.claude/projects` and `~/.codex/sessions`, never from their content.
- `--host 127.0.0.1` keeps it to this computer only.
