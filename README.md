<div align="center">

<img src="assets/gachashift.png" alt="Gachashift" width="160">

# Gachashift

**Clears your game dailies while you sleep.**

[![Release](https://img.shields.io/github/v/release/Lvin0507/Gachashift)](https://github.com/Lvin0507/Gachashift/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6)

[English](README.md) · [中文](README.zh.md) · [Download](https://github.com/Lvin0507/Gachashift/releases/latest)

</div>

Gachashift doesn't play the games itself. Each morning it opens the automation tools you already use (MaaEnd, MAA, ok-ww, BAAS, OneDragon, March7th Assistant, BetterGI, or any other program you add) one after another, waits for them, cleans up after them, steps in where they get stuck, and sends one short report to your phone.

<p align="center"><img src="docs/images/home.png" width="720" alt="Gachashift's Home page"></p>

## New here? Start here

| | |
|---|---|
| 🚀 [**Quick start**](docs/en/quickstart.md) | From download to the first morning run, step by step (about 20 minutes) |
| ⚠️ [**Things to know**](docs/en/notes.md) | What the PC needs overnight, what not to do during a run, privacy and account risk |
| ❓ [**FAQ**](docs/en/faq.md) | No message this morning, a game that didn't start, Blue Archive pop-ups, and more |
| 📖 [**Full guide**](docs/en/guide.md) | How it works, each tool's settings, the app's pages, command line, logs, known limitations |
| 🛠️ [**For developers**](docs/en/development.md) | Project layout, lessons learned, releasing |

## Download

Get `Gachashift-x.y.z.zip` from [Releases](https://github.com/Lvin0507/Gachashift/releases/latest), unzip it to a folder you can write to (not Program Files), and open `Gachashift.exe`; a guide on Home takes you through the setup one step at a time, and connecting Telegram or Discord is a matter of pasting one token or link. When a newer version is out, Home offers it: **Update** downloads it, checks it against the checksum published with the release and installs it in place, keeping your settings and logs. Windows may say it "protected your PC", because the exe isn't code-signed: choose **More info → Run anyway**. To run from source instead, see the [guide](docs/en/guide.md#run-from-source).

You also need the automation tool for each game you play, set up and working on its own first.

## What it does

| Game | Tool | What runs |
|---|---|---|
| Arknights: Endfield | [MaaEnd](https://github.com/MaaEnd/MaaEnd) | Launches the game and runs all daily tasks |
| Arknights (PC client) | [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) | Recruitment, base shifts, credit store, rewards |
| Wuthering Waves (official or Steam) | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) | Daily task (Waveplates, daily rewards, mail, Pioneer Podcast, weekly garden), or the weekly garden only |
| Blue Archive (JP PC client) | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) | Cafe, lessons, arena, sweeps, crafting, rewards |
| Zenless Zone Zero (official or Steam) | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | Redeem codes, check-in, mail, video store, coffee, rewards |
| Honkai: Star Rail | [March7th Assistant](https://github.com/moesnow/March7thAssistant) | The full run you set up in it: Trailblaze Power, Divergent Universe, Memory of Chaos and the rest, daily training, rewards |
| Genshin Impact | [BetterGI](https://github.com/babalae/better-genshin-impact) | Mail, daily commissions, commission reward, expeditions, domains (resin) |
| Anything else | Any program or script | **＋ Add another program** on Home: Gachashift starts it, waits until it closes, a line shows up in its log, or a set time passes, and reports done or failed |

Each game can be turned on or off and given its own weekdays, and its page lists the tasks its tool is set to run, each with a switch:

<p align="center"><img src="docs/images/games.png" width="720" alt="A game's page: its switch, weekdays and the tool's tasks"></p>

When everything is done, Gachashift sends a short report to Telegram or Discord (English by default, Chinese optional). Anything you need to do by hand comes first; a game where everything worked takes one line, and only the tasks that need a look are listed:

```
🌅 Gachashift report (12-02)

⏱️ 5 game(s) · 54 min · done at 06:04

📋 Needs you
• Genshin Impact: the commission reward wasn't claimed. Finish the commission that's left (the report says which), then claim it from Katheryne.

『🪐 Arknights: Endfield』✅ All 16 done · 14 min

『🎯 Arknights』✅ All 6 done · 9 min

『📘 Blue Archive』✅ All 8 done · 13 min

『⚡ Zenless Zone Zero』✅ All 8 done · 6 min

『✨ Genshin Impact』
Daily commissions: ⚠️ Partly done (3/4)
Commission reward: ❌ Failed (未领取)
✅ The other 3 done
⏱️ Took 12 min
```

The run log under History keeps the full list of every task.

### During the run

Going to bed with it set up? [Before bed](docs/en/notes.md#before-bed) has the few settings that keep the screen dark all night.

<p align="center"><img src="docs/images/run.png" width="720" alt="The Run page while a run is going on"></p>

- **Watch it work**: the Run page shows the games as a timeline and, for the game that is running, each task as its tool gets through it.

- **Someone still at the PC?** At the scheduled time Gachashift looks for keyboard and mouse use, a full-screen program and sound. If someone is there, a small corner window asks to start now, later or skip today; a full-screen game is never interrupted, and the run waits instead. Your phone is told either way, and there is a latest time it starts by. All of it is adjustable under Settings → Someone at the PC.
- **Stop at any time** by holding **Ctrl+Alt+Shift+S** for a second, from the tray icon, or with Stop in the app. The game is closed and the report lists what finished.
- **Follow it from your phone**: one quiet Telegram / Discord message is updated as each game starts and ends; only the report at the end makes a sound.
- **Control it from Telegram or Discord** (optional, Settings → Telegram / Discord → "Control from Telegram" / "Control from Discord"). Only your own chat or channel is answered; in Telegram type `/` for the list, in Discord start the commands with `!` (`!status`):

  | Command | What it does |
  |---|---|
  | `/status` | What's running, when the next run is, and how the last one went |
  | `/shot` | A screenshot of the PC right now |
  | `/stop` | Stops the run (or its wait for the PC); the report follows |
  | `/skip` | Skips today's run; one already going is stopped |
  | `/skip zzz` | Leaves one game out of the run going on, or the next one (its servers down for maintenance, say) |
  | `/later 07:30` | Starts today's run later, at the time given |
  | `/run` | Starts a full run now, without asking whoever is at the PC |
  | `/cancel` | Undoes `/skip` or `/later` |
  | `/help` | This list |
- **Pre-download and maintenance news** for Genshin, Star Rail and ZZZ: before the morning run, the phone gets one message when HoYoPlay opens a pre-download or announces a maintenance, so you can `/skip` that game on the day.
- **A see-through progress window** shows the game being run, how many of its tasks are done and which one it is on, the time and the last log lines. Clicks go through it and screenshots can't see it, so the tools aren't bothered.
- **The report keeps up with your tools**: each task you turn on in a tool shows up (in Genshin, every step of your BetterGI one-dragon config, down to each script in a script group), marked "(new task)" on its first day. Each game's time and the whole run's are given, and a task that fails comes with a screenshot.
- **Gets past the usual hiccups**: a game where nothing got done is tried again after the others, Endfield redoes only the unfinished tasks, Blue Archive pop-ups BAAS doesn't know are tapped away, and client updates can be handled first (experimental).

## Built on

Gachashift only orchestrates these tools and reads their logs — all the actual game automation is their work:

- [MaaEnd](https://github.com/MaaEnd/MaaEnd) — Arknights: Endfield
- [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights) — Arknights
- [ok-wuthering-waves](https://github.com/ok-oldking/ok-wuthering-waves) — Wuthering Waves
- [BAAS](https://github.com/pur1fying/blue_archive_auto_script) — Blue Archive
- [ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) — Zenless Zone Zero
- [March7th Assistant](https://github.com/moesnow/March7thAssistant) — Honkai: Star Rail
- [BetterGI](https://github.com/babalae/better-genshin-impact) — Genshin Impact

This repo doesn't include or redistribute any of their code. Each project has its own license; please check them before use.

## Disclaimer

For learning purposes only. Game automation may violate the games' terms of service and can get accounts banned — use at your own risk.

## License

[MIT](LICENSE)
