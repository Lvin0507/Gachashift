# Quick start

Using Gachashift for the first time? Follow this page; it takes about 20 minutes. If something goes wrong, check the [FAQ](faq.md), and read [Things to know](notes.md) before leaving it to run overnight.

Gachashift doesn't play the games itself. Each morning it opens the automation tools you already use (MaaEnd, MAA, ok-ww, BAAS, OneDragon, March7th Assistant, BetterGI) one after another, waits for them, cleans up after them and sends the report to your phone. So **Gachashift can only run what the tool can run on its own**.

## 1. Get each tool working on its own

For each game you play, install its tool, set it up with the tool's own guide, and **run it once by hand from start to finish**.

| Game | Tool | Its guide |
|---|---|---|
| Arknights: Endfield | MaaEnd | [MaaEnd](https://github.com/MaaEnd/MaaEnd) |
| Arknights (PC client) | MAA | [Getting started](https://docs.maa.plus/en-us/manual/newbie.html) |
| Wuthering Waves | ok-ww | [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) |
| Blue Archive (JP PC) | BAAS | [BAAS](https://github.com/pur1fying/blue_archive_auto_script) |
| Zenless Zone Zero | OneDragon | [OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) |
| Honkai: Star Rail | March7th Assistant | [March7th Assistant](https://github.com/moesnow/March7thAssistant) |
| Genshin Impact | BetterGI | [Quick start](https://www.bettergi.com/quickstart.html) |

Gachashift also relies on a few of each tool's settings, such as "exit when done" and keeping its own updates on. No need to learn them now: Home checks them later, and most come with a **Fix it** button. The full list is in [Guide → Tool settings](guide.md#tool-settings).

## 2. Download and open Gachashift

1. Download `Gachashift-x.y.z.zip` from [Releases](https://github.com/Lvin0507/Gachashift/releases/latest).
2. Unzip it to a normal folder, say `D:\Gachashift`. **Not** under `C:\Program Files`, which you can't write to.
3. Open `Gachashift.exe`. If Windows says it "protected your PC", choose **More info → Run anyway** (the exe isn't code-signed).

To run from source instead, see [Guide → Run from source](guide.md#run-from-source).

## 3. Follow "Get set up" on Home

The top of Home has a setup guide that shows one step at a time, five in all, with what each step needs right in the card:

1. **Turn on the games you play**: click their names in the card, then **Next**.
2. **Tell Gachashift where each tool is**: press **Find tools** in the card. It looks for the tools and the games on your PC and fills in the empty settings; the card shows each game as ready or still needing something. Changes are saved by themselves, there is no Save button. For anything it didn't find, **Open its page** and use Browse under **Paths and other settings**.
3. **Do one test run**: see step 4 below.
4. **Connect Telegram or Discord (optional)**: press **Telegram** or **Discord** in the card and follow the guide at the top of that page: paste a bot token (or a webhook URL) and it does the rest, test message included. [Your phone](notes.md#your-phone-telegram-or-discord) walks through getting each of them. You can skip this; the report is also on the History page.
5. **Choose when to run**: on the Schedule page, pick a time and press **Save schedule**.

<p align="center"><img src="../images/games.png" width="640" alt="A game's page once its tool is found"></p>

When all five are done the guide goes away, and Home sums up each morning:

<p align="center"><img src="../images/home.png" width="640" alt="Home once everything is set up"></p>

## 4. The first test: one game at a time

On the Run page, use **Test one game** with the game you're most sure of:

- Windows asks once for admin rights; choose **Yes** (the games and tools need them).
- **Leave the mouse and keyboard alone** while it runs; most tools use your mouse. The see-through window on the right of the screen shows what is running and the last lines of the log.
- When it's done, the report is at the end of the output. Check that the tasks are ✅.

When that game works, test the next. Once all of them work, use **Run everything now** for one full run, to see the games follow each other properly.

<p align="center"><img src="../images/run.png" width="640" alt="The Run page while a run is going on"></p>

## 5. Before bed

- On the Run page, press **Check tomorrow's run**: without starting a game, it checks every setting, path, the schedule and Windows' settings, and sends a test message to Telegram / Discord. "✅ Everything looks fine" means you're set.
- If Home shows a warning (the PC would sleep, or lock), use its button to fix it. [Things to know](notes.md) says why.
- Leave the PC on and signed in. The screen can be off: [Before bed](notes.md#before-bed) says how to keep it dark without getting in the way of the run.

## 6. The first week

- Look at the report each morning. Things you need to do by hand come first.
- Get one or two games running reliably before adding the rest.
- Leave **Update games before running them** off for now: it's experimental. Try it after a few steady days.
- When a game goes badly, the report usually comes with a screenshot and the reason. If it doesn't make sense, press **Pack a problem report** on the History page and send the zip on your Desktop to whoever helps you (the Telegram token, Discord webhook, game UIDs and your Windows user name are taken out first).
