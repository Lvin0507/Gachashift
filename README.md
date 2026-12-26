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

### Only playing Genshin or Zenless Zone Zero?

Most people start with these two. Set the tool up as below and run it once by hand before opening Gachashift; it saves a lot of going back and forth:

| | Genshin Impact ([BetterGI](https://www.bettergi.com/quickstart.html)) | Zenless Zone Zero ([OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon)) |
|---|---|---|
| In the tool | Set the game path; turn on the tasks you want in a one-dragon config, and pick a domain if domains are on; set that config's finishing action to **close the game and BetterGI** (not shut down); in the script settings turn on both "update subscribed scripts automatically" and "update before running from the command line" | Set the game path and account instance; turn on the apps you want in the one-dragon list; keep its code updates on; turn on **每日重置** (reset daily) in the stamina plan |
| On the game's page in Gachashift | Pick the one-dragon config to run in the morning, and the server | Pick the game client (official launcher or Steam), and the server |
| Good to know | BetterGI only acts while Genshin is the window in front, so leave the PC alone during the run. To get all four commissions done more often: in the game, set the commission region to **Nod-Krai** (all fights there; ones like Mondstadt's gliding challenge aren't supported by the script), use a party that wins reliably, and unlock the teleport waypoints near the commission spots. These three come from the commission script's own notes and aren't yet checked on my own account | On Steam, Steam has to sign in by itself; open OneDragon by hand once after each game update |

Then in Gachashift: press **Find tools** → on the Run page use **Test one game** → set the time on the Schedule page → before bed press **Check tomorrow's run**. Home warns about settings that aren't right, most with a **Fix it** button. The scheduled run shuts the PC down when it is done by default; to keep it on, turn off "Shut the PC down when finished" under Settings → While running. The [quick start](docs/en/quickstart.md) has each step in detail.

## Download

Get `Gachashift-x.y.z.zip` from [Releases](https://github.com/Lvin0507/Gachashift/releases/latest), unzip it to a folder you can write to (not Program Files), and open `Gachashift.exe`; a guide on Home takes you through the setup one step at a time, and connecting Telegram or Discord is a matter of pasting one token or link. When a newer version is out, Home offers it: **Update** downloads it, checks it against the checksum published with the release and installs it in place, keeping your settings and logs. What changed in each version is on the [Releases](https://github.com/Lvin0507/Gachashift/releases) page. Windows may say it "protected your PC", because the exe isn't code-signed: choose **More info → Run anyway**. To run from source instead, see the [guide](docs/en/guide.md#run-from-source).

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

Each game can be turned on or off and given its own weekdays, and its page lists the tasks its tool is set to run, each with a switch. After a run, the same page also shows that game's last run: what failed, what to do about it, and a dot for each of the last seven days; click a dot to see that day.

<p align="center"><img src="docs/images/games.png" width="720" alt="A game's page: its switch, weekdays, the tool's tasks and its last run"></p>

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
  | `/update` | Run from source only: gets the newest code from GitHub and starts again with it (from your own private chat only) |
  | `/rollback` | Goes back to the code from before the last `/update` |
  | `/help` | This list |
- **Known-issue notices**: when a tool has a problem only its author can fix (a claimed reward reported as not claimed, say), the App shows a small window once and the report says that ⚠️ needs nothing from you; it goes away by itself once fixed.
- **Pre-download and maintenance news** for Genshin, Star Rail and ZZZ: before the morning run, the phone gets one message when HoYoPlay opens a pre-download or announces a maintenance, so you can `/skip` that game on the day.
- **A see-through progress window** shows the game being run, how many of its tasks are done and which one it is on, the time and the last log lines. Clicks go through it and screenshots can't see it, so the tools aren't bothered.
- **The report keeps up with your tools**: each task you turn on in a tool shows up (in Genshin, every step of your BetterGI one-dragon config, down to each script in a script group), marked "(new task)" on its first day. Each game's time and the whole run's are given, and a task that fails comes with a screenshot.
- **Gets past the usual hiccups**: a game where nothing got done is tried again after the others, Endfield redoes only the unfinished tasks, Blue Archive pop-ups BAAS doesn't know are tapped away, and a download Wuthering Waves starts inside the game is waited for before it is run again.
- **The days a game needs an update**: when Genshin (global client) is too old to get in, it is ended after two minutes and the report says which version to update to, instead of waiting an hour. With Settings → While running → "Update games before running them" on (off by default, experimental), Gachashift updates first and plays after: Steam downloads Wuthering Waves, Zenless Zone Zero and Endfield when they are Steam games, Blue Archive is updated in its launcher, and Genshin and Star Rail (global clients) in HoYoPlay. The HoYoPlay part is the newest and hasn't yet carried a whole update through with nobody at the PC, so keep an eye on the report the first few times. Before a full run, a HoYoPlay left open and doing nothing is closed. When a game asks you to accept new terms after an update (Star Rail, Blue Archive), Gachashift never accepts for you: the game is ended early and it goes under "Needs you". Arknights' PC client is updated in GRYPHLINK: Gachashift opens it on Arknights' page, reads in the launcher's own log whether its button says start or update, and presses update when it does. That part is new and hasn't carried a real update through yet. Any other window GRYPHLINK puts up (its own update, an agreement) is left for you and goes under "Needs you". Wuthering Waves and Zenless Zone Zero from their official launchers are still yours to do.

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
