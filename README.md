<div align="center">

# oldphone-deck

**Turn any old phone into a desk panel for your computer: PC stats, live Claude Code sessions and touch buttons. One Python file, nothing to install on the phone.**

[PhoneBox](https://github.com/ersinkoc/phonebox) (13k stars) showed how many of us have an old phone in a drawer. It needs a 47 to 71 MB desktop agent plus an Android app. oldphone-deck does the core of it from a 14 KB script and the phone's browser, so iPhones work too.

Works with **Claude Code** and **Codex**.

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg) ![Status: prototype](https://img.shields.io/badge/status-prototype-orange.svg) ![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg) [![CI](https://github.com/Dodai0419/oldphone-deck/actions/workflows/ci.yml/badge.svg)](https://github.com/Dodai0419/oldphone-deck/actions/workflows/ci.yml)

<img src="assets/phone.png" alt="The panel on a phone-sized screen: clock, CPU, RAM, disk, uptime, two Claude Code sessions and nine touch buttons" width="360">

*A real screenshot of the page at phone width, with two demo sessions.*

</div>

## Quick start

```bash
git clone https://github.com/Dodai0419/oldphone-deck && cd oldphone-deck
python oldphone_deck.py
```

```
On your phone (same Wi-Fi), open:
  http://192.168.1.20:8787/?t=Xk2b9QeLr0aP
Then "Add to Home screen" for a full-screen panel. Buttons: deck.json. Ctrl+C to stop.
```

Open the link on the phone. That is the whole setup.

Check it without a phone:

```bash
python oldphone_deck.py --demo
```

```
Server up in 34 ms at http://127.0.0.1:61242/?t=demo-token
Page: 3046 bytes of HTML, no app needed on the phone
Stats: CPU 50.0%  RAM 68.0%  Disk 96.4%  up 143.5 h  on my-pc
Agent sessions in the last 2 h: 1
  Claude Code / C--code-my-app: 0 min idle
Press "Hello": {'ok': True}
Button ran on the PC: True
Wrong token refused: 403
```

## Install in Claude Code

```bash
/plugin marketplace add Dodai0419/oldphone-deck
/plugin install oldphone-deck@oldphone-deck
```

Then ask: *"Set up my old phone as a panel with buttons for VS Code, Spotify play/pause and my repo on GitHub."* The skill edits `deck.json` and starts the server.


## Use with Codex
```bash
codex plugin marketplace add Dodai0419/oldphone-deck
```
Or copy the skill: `git clone https://github.com/Dodai0419/oldphone-deck && cp -r oldphone-deck/skills/* ~/.codex/skills/`, or copy `AGENTS.md` into your project root.

## The problem

- A drawer phone is a perfect second screen, but most panel apps need an app on the phone, an agent on the PC, an account, or all three.
- Stream-deck hardware costs money for what is a grid of buttons.
- When Claude Code or Codex runs in another window, you cannot see at a glance whether it is still working or waiting for you.

## The solution

| Idea | Fixes |
|------|-------|
| **The browser is the app** | One HTML page served by the PC. Android, iPhone, an old tablet, an e-reader with a browser: anything on your Wi-Fi works. "Add to Home screen" makes it full screen, and it asks the phone to keep the screen on. |
| **Stats from the OS, not a library** | CPU, RAM and uptime through Windows API calls (`ctypes`) or `/proc` on Linux; disk through `shutil`. No psutil. |
| **Agent sessions at a glance** | Claude Code and Codex session files touched in the last 2 hours, shown as *working* (under 3 minutes idle) or *N min idle*. Only file names and times are read. |
| **Buttons the PC defines** | `deck.json` on the computer lists every button. The phone sends a button id, never a command. |
| **One file** | 281 lines, standard library only. |

## Buttons

`deck.json` is written on the first run. Edit it and restart:

```json
{
 "token": "Xk2b9QeLr0aP",
 "name": "Studio PC",
 "buttons": [
  {"id": "play", "label": "Play / Pause", "keys": "play_pause"},
  {"id": "vup", "label": "Vol +", "keys": "vol_up"},
  {"id": "repo", "label": "My repo", "open": "https://github.com/you/your-repo"},
  {"id": "code", "label": "VS Code", "run": ["code", "C:/projects/app"]},
  {"id": "obs", "label": "OBS", "run": ["C:/Program Files/obs-studio/bin/64bit/obs64.exe"]},
  {"id": "lock", "label": "Lock PC", "run": ["rundll32.exe", "user32.dll,LockWorkStation"]}
 ]
}
```

| Action | Value | Works on |
|---|---|---|
| `keys` | `play_pause`, `next`, `prev`, `vol_up`, `vol_down`, `mute` | Windows (native media keys); Linux with `playerctl` and `pactl` |
| `open` | any URL or file path | Windows, macOS, Linux (default browser or app) |
| `run` | a command as a list of strings | Windows, macOS, Linux |

`name` (optional) is what the panel shows instead of the computer's host name.

## Options

| Flag | Default | Meaning |
|---|---|---|
| `--config` | `deck.json` | buttons and token |
| `--port` | `8787` | port to serve on |
| `--host` | `0.0.0.0` | `127.0.0.1` keeps it to this computer only |
| `--demo` | | self-test on localhost and exit |

Examples:

```bash
python oldphone_deck.py --port 9000
python oldphone_deck.py --config work-deck.json
python oldphone_deck.py --host 127.0.0.1   # try it in your own browser first
```

## What the panel shows

| Tile | Source |
|---|---|
| Clock | the computer's time |
| CPU % | `GetSystemTimes` (Windows) or `/proc/stat`, sampled between refreshes |
| RAM % | `GlobalMemoryStatusEx` or `/proc/meminfo` |
| Disk % | the drive your home folder is on |
| Up | hours since boot |
| Agent sessions | `~/.claude/projects/*/*.jsonl` and `~/.codex/sessions/YYYY/MM/DD/*.jsonl`, by modification time |

It refreshes every 2 seconds. On macOS, CPU, RAM and uptime show `-` for now; disk, sessions and buttons work.

## Security

- The link carries a random token (from `secrets`). Every route, the page included, answers 403 without it. Tokens are compared in constant time.
- The phone can only trigger a button by its id. An id not in `deck.json` gets 404. There is no route that takes a command or a path.
- Session files are never opened, only listed.
- Anyone on your Wi-Fi who has the link can press your buttons. Do not put a destructive command on a button, and change the token in `deck.json` if the link leaks.

## Benchmarks

| | PhoneBox 0.10.13 | oldphone-deck |
|-|-|-|
| download for the computer | 47.2 to 71.0 MB (Windows setup 49.9 MB, Windows x64 agent zip 71.0 MB) | 14.6 KB (one `.py`) |
| app on the phone | 3.5 MB APK, Android 5+ | none (any browser, iPhone included) |
| source lines | about 158,000 (C#, Kotlin, JS, TS, non-test files) | 281 |
| runtime dependencies | .NET (bundled), ADB for USB | Python 3.8+ standard library |
| server start | not measured | 24-27 ms (3 runs of `--demo`, Windows laptop; an earlier set gave 34-40 ms) |
| page size | not measured | 3,046 bytes |

Download sizes are the asset sizes on PhoneBox's latest GitHub release (`gh api repos/ersinkoc/phonebox/releases/latest`). Source lines: `git ls-files '*.cs' '*.kt' '*.java' '*.ts' '*.js' | grep -vi test | xargs cat | wc -l` on a fresh clone. PhoneBox was not run here: it needs its installer and a paired phone. Our numbers: Windows 11, Python 3.11.1.

PhoneBox does far more: 155 widgets, 31 templates, a visual editor, USB connection, permission prompts answered from the phone, Home Assistant and more. oldphone-deck keeps three things: stats, sessions and buttons.

## Why this instead of PhoneBox

| You want | Use |
|---|---|
| A panel in one minute, on any phone including an iPhone, from a script you can read | **oldphone-deck** |
| 155 widgets, a drag-and-drop editor, USB, answering agent permission prompts from the phone | [PhoneBox](https://github.com/ersinkoc/phonebox) |

## Tests

```bash
python -m unittest discover -s tests
```

- every route, the page included, refuses a missing or wrong token
- the page sets button labels as text, never as HTML
- stats are percentages; a recent session shows, a 5-hour-old one does not
- only buttons in the config run; unknown ids get 404; a button with no action returns `ok: false`
- first run writes a token and default buttons; duplicate ids are refused

The suite was run 20 times in a row with 0 failures (it opens real sockets).

## FAQ

**Does the phone need the internet?** No. Only the same Wi-Fi as the computer.

**Can two phones use it at once?** Yes. Each one opens the same link.

**Why is my CPU tile empty for a second?** CPU needs two samples; the second refresh fills it.

**Windows Firewall asked me something.** Allow Python on private networks so the phone can reach port 8787.

## Inspired by

- [ersinkoc/phonebox](https://github.com/ersinkoc/phonebox) — the idea of an old phone as a desk panel with PC stats, AI session status and touch controls (MIT). No code was copied; oldphone-deck is written from scratch.

## Roadmap

- [ ] macOS CPU and RAM without dependencies
- [ ] QR code in the terminal for the link
- [ ] Per-session token usage from Claude Code logs

## License

MIT
