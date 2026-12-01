<div align="center">

<img src="assets/gachashift.png" alt="Gachashift" width="160">

# Gachashift

**Clears your game dailies while you sleep.**

[![Release](https://img.shields.io/github/v/release/Lvin0507/Gachashift)](https://github.com/Lvin0507/Gachashift/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6)

[English](README.md) · [中文](README.zh.md) · [Download](https://github.com/Lvin0507/Gachashift/releases/latest)

</div>

Gachashift doesn't play the games itself. Each morning it opens the automation tools you already use (MaaEnd, MAA, ok-ww, BAAS, OneDragon, BetterGI) one after another, waits for them, cleans up after them, steps in where they get stuck, and sends one short report to your phone.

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

Get `Gachashift-x.y.z.zip` from [Releases](https://github.com/Lvin0507/Gachashift/releases/latest), unzip it to a folder you can write to (not Program Files), and open `Gachashift.exe`; the app walks you through the setup. When a newer version is out, Home offers it: **Update** downloads it, checks it against the checksum published with the release and installs it in place, keeping your settings and logs. Windows may say it "protected your PC", because the exe isn't code-signed: choose **More info → Run anyway**. To run from source instead, see the [guide](docs/en/guide.md#run-from-source).

You also need the automation tool for each game you play, set up and working on its own first.

## What it does

| Game | Tool | What runs |
|---|---|---|
| Arknights: Endfield | [MaaEnd](https://github.com/MaaEnd/MaaEnd) | Launches the game and runs all daily tasks |
| Arknights (PC client) | [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) | Recruitment, base shifts, credit store, rewards |
| Wuthering Waves (official or Steam) | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) | Weekly garden task, Mondays by default |
| Blue Archive (JP PC client) | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) | Cafe, lessons, arena, sweeps, crafting, rewards |
| Zenless Zone Zero (official or Steam) | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | Redeem codes, check-in, mail, video store, coffee, rewards |
| Genshin Impact | [BetterGI](https://github.com/babalae/better-genshin-impact) | Mail, daily commissions, commission reward, expeditions, domains (resin) |
| Anything else | Any program or script | **＋ Add another program** on Home: Gachashift starts it, waits until it closes, a line shows up in its log, or a set time passes, and reports done or failed |

Each game can be turned on or off and given its own weekdays. When everything is done, Gachashift sends a short report to Telegram or Discord (English by default, Chinese optional). Anything you need to do by hand comes first; a game where everything worked takes one line, and only the tasks that need a look are listed:

```
🌅 Gachashift report (11-15)

📋 Needs you
• Genshin Impact: the commission reward wasn't claimed. Claim it from Katheryne with Adventurer Rank points.

『🪐 Arknights: Endfield』✅ All 16 done

『🎯 Arknights』✅ All 6 done

『📘 Blue Archive』✅ All 8 done · 13 min

『⚡ Zenless Zone Zero』✅ All 8 done · 6 min

『✨ Genshin Impact』
Daily commissions: ⚠️ Partly done (3/4)
Commission reward: ❌ Failed (未领取)
✅ The other 2 done
✅ Finished in 12 min
```

The run log under History keeps the full list of every task.

## Built on

Gachashift only orchestrates these tools and reads their logs — all the actual game automation is their work:

- [MaaEnd](https://github.com/MaaEnd/MaaEnd) — Arknights: Endfield
- [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights) — Arknights
- [ok-wuthering-waves](https://github.com/ok-oldking/ok-wuthering-waves) — Wuthering Waves
- [BAAS](https://github.com/pur1fying/blue_archive_auto_script) — Blue Archive
- [ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) — Zenless Zone Zero
- [BetterGI](https://github.com/babalae/better-genshin-impact) — Genshin Impact

This repo doesn't include or redistribute any of their code. Each project has its own license; please check them before use.

## Disclaimer

For learning purposes only. Game automation may violate the games' terms of service and can get accounts banned — use at your own risk.

## License

[MIT](LICENSE)
