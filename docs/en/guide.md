# Gachashift guide

Everything about how Gachashift works and how to set it up. New here? Start with the [Quick start](quickstart.md); the [FAQ](faq.md) has the common problems.

## How it works

Gachashift doesn't play the games itself. For each game it opens the right tool, waits for it to finish, closes everything it started and then reads the tool's own log. The report comes from fixed rules about each tool's start, success and failure lines, so the same log always gives the same report, and a task the rules don't know yet is shown as a new task instead of being silently ignored.

Around that, it handles the parts the tools leave to you: clicking launcher start buttons, waiting for a server's daily reset, restarting Steam with the right permissions, muting the PC (and optionally dimming the screen) while it runs, keeping Windows from sleeping or starting the screen saver in the middle of a game, and putting everything back afterwards.

If nothing in a game got done (the game didn't start, or the tool left no records), it tries that game once more after all the others. That usually happens the first morning after a client update, when the game takes too long to open. A game where some tasks worked and some failed isn't repeated, and neither is one whose first attempt ran past 40 minutes. Each game has its own switch for this; it is off for Endfield, whose tasks carry over between days. Endfield instead redoes only what didn't finish: when a task failed, stopped halfway or never ran, Gachashift copies the config MaaEnd runs on launch into one called "Gachashift 补做" with only those tasks turned on (plus launching the game, the daily rewards and closing), and after the other games has MaaEnd run just that one (`MaaEnd.exe --autostart -i "Gachashift 补做" --quit-after-run`). Trades that already went through aren't done twice, a delivery that was taken but not delivered is picked up again (MaaEnd checks for an ongoing job first), your own config and what MaaEnd runs on launch stay as they are, and the report marks the redone tasks with 🔁 and lists each one's first and second result ("Delivery jobs: ❌ Failed (1/3) → ❌ Failed (2/3)"; deliveries count across both runs). It has its own switch on the Endfield page. A game whose tool updated itself during the run and then had a task fail also gets a second try, even if other tasks worked, since the update (a restart, a new first screen) may be what got in the way. A game whose log and screen haven't changed for 15 minutes is taken as stuck and ended early, instead of holding up the morning until its timeout; a screen that can't be seen (switched off or locked) never counts as stuck.

If Gachashift itself fails, it still sends a short message with the error and where the log is, so a silent morning means the PC didn't run at all. Screenshots follow the report, so you can often see the cause (a launcher asking for an update, a game stuck on a pop-up) without going back to the PC. For MaaEnd, MAA, OneDragon and BetterGI, which write their log as they go, Gachashift reads it every few seconds and takes a picture the moment a task gets stuck or fails, before the tool moves on (at most three per game). For Genshin that is a commission that fails its last attempt, domains that end with resin left, or a commission reward left unclaimed; the picture is taken at the first sign of trouble (a fallen party, an error) and deleted if BetterGI gets past it. The screen just before Gachashift closes a game is sent only when the end itself went wrong: nothing got done, the run timed out or crashed, or the last task failed. If a run was cut off before it could send anything (a power cut, the PC switched off), the next report starts with a line saying so. When a game didn't start but its launcher was still open, the report says the client probably needs an update. While a run is going, a tray icon shows which game is running; right-click it to stop. Since the tools take over the mouse and the game covers everything else, a small see-through window on the right of the screen also shows the game being run, how long it has taken and the last lines of the log. Clicks go through it and screenshots can't see it, so the tools aren't bothered by it (Windows 10 2004 or newer; switch it off in General).

**The tools keep themselves up to date**, and a run goes along with that instead of fighting it: tools are best run on their newest version, since a new game event usually needs one. MaaEnd installs an update it downloaded the time before as it opens and then starts again, MAA downloads a new version while it plays and installs it the next time it opens, ok-ww's launcher and OneDragon pull the new version before they start, and BetterGI updates the scripts you subscribed to before its tasks. A tool that closes before its log shows any work gets 90 seconds to come back before Gachashift takes it as finished, and an updater still copying files is left to finish before the tool is closed. Gachashift reads each tool's version before and after its game, and the report says when one updated itself ("🆕 MaaEnd updated itself today (v3.2.0 → v3.3.0)"). Home warns when a tool's own update is turned off (MaaEnd can't turn it off).

**Update games first** (General, off by default, experimental) handles client updates instead of only reporting them. Before the games, Gachashift checks Steam's own record of each Steam game and opens the launchers it can open by itself (Blue Archive's, and the ones Steam opens for Wuthering Waves and ZZZ) to see whether the start button has turned into an update button. A game whose launcher turns out to show an update during the run (GRYPHLINK for Endfield and Arknights too) gets its update started right there. Gachashift clicks the update button once (a second click would pause the download), answers a confirm window by clicking its main button or pressing Enter, minimizes the launcher, keeps the other games' cleanup from closing it, and runs that game after all the others, once its launcher shows the start button again. There is no fixed time limit, so a big update simply takes longer; it gives up only when nothing on the launcher has moved for 20 minutes, or after 8 hours. What the start button looks like is learned from the click that last started the game, so a launcher is checked before the run only after that has happened once. A download that stops moving (paused, or waiting for an install click) gets its button clicked again, at most three times. With the switch on, Gachashift also stops clicking a launcher button that steadily doesn't look like the start button, since clicking that spot during a download pauses it.

If someone is using the PC when the scheduled time comes, it asks first, or waits when a program is full screen, as set under General → "When someone is using the PC" (see [Things to know](notes.md#during-a-run)). A run can be stopped from the app at any time: the game in progress closes its tool and game, sound and brightness are restored, the PC stays on, and the report lists what was finished before the stop.

## Requirements

- Windows
- The tool for each game you play, set up and working on its own first (see [Tool settings](#tool-settings))
- A Telegram bot or a Discord webhook, if you want the report on your phone (optional)
- For Steam games: Steam must sign in automatically to the account that owns the game
- The PC must stay on and signed in overnight. Turning the screen off is fine; sleep and the lock screen are not, because no tool can see or click anything on the lock screen
- Leave the PC alone during a run. BAAS and the launcher clicks use the real mouse, and moving it makes BAAS stop

## Tool settings

Follow each tool's own documentation first, then check these settings Gachashift relies on. Home checks most of them for you and offers **Fix it** where it can.

- **MaaEnd**: "Launch Game (PC)" as the first task and "kill process" as the last. If it opens the Steam version, tick "MaaEnd opens the game through Steam" in Gachashift so Steam is restarted with admin rights first
- **MAA**: connection set to PC client, "start game" path set, "run on startup" enabled, and "check for updates on startup" and "download the update package automatically" left on. Gachashift opens the game itself before MAA and waits while it downloads an update (MAA on its own waits a fixed 60 seconds), and if the game's window isn't 16:9 it is set to 1280x720, which MAA needs
- **ok-ww**: game path set; GardenTask configured; its launcher's update method left on automatic
- **BAAS**: "run on startup" enabled, "start emulator on startup" **disabled** (Gachashift opens the JP launcher and clicks スタート itself), "exit BAAS when done" selected, and its update at launch left on (`no_update` and `launch` false in `setup.toml`): a new event's pop-up is something only a newer BAAS knows how to close
- **OneDragon**: game path and account instance set; the apps you want enabled in the one-dragon list; automatic code updates left on
- **March7th Assistant**: game path set and the full run set up the way you want it (pick `March7th Assistant.exe` in Gachashift: March7th Launcher is the window you set it up in, while `March7th Assistant.exe` is its command line for scheduled runs, with an exit code and a record of each run). Gachashift starts it with `--non-interactive --after-finish Exit`, so it never waits for Enter and closes the game when done for that run only; your own "after finishing" setting is left as it is. Keep its update check on: the run only checks, and the report says when a new version is out, to install by opening March7th Launcher. Each run's record (`logs/runs/`) is where the report comes from
- **BetterGI**: set the game path, enable the tasks you want in a one-dragon config, and set its finishing action to close the game and BetterGI (not shut down). Each config has its own finishing action, and a new one starts empty; pick the config on Gachashift's Genshin page, which warns when its finishing action is wrong or it runs domains with none chosen. The one-dragon's domains follow the resin setting next to them on the one-dragon page (use it all up, or a number of rewards, say 6 for 120 resin); the round count on BetterGI's standalone domain page doesn't apply to it. BetterGI only works while the game is the window in front: if something else takes the focus while nobody is using the PC, Gachashift brings the game back, and the report says when a pause cost a task. In its script settings, turn on both updating subscribed scripts automatically and updating them before a command-line run, so the commission script is current every morning

## Other programs

**＋ Add another program** at the bottom of Home adds a game Gachashift has no module for: the tool for another game, or a script of your own. It runs in its place in the order on its weekdays like the others, and the report gives it one line, done or failed. On its Games page:

- **Program** and **Arguments**: what to start (.exe, .bat, .cmd, .ps1 or .py). Set the tool up so that it plays on its own once started, and exits when done if it can; its docs usually have a command-line option for that.
- **When is it done?** "It closes" waits for the program and everything it started to exit. "A line in its log" waits for the line you give (the tool is closed a minute later if it stays open). "After a set time" closes it after the longest time.
- **Log**: a file, or a folder whose newest lines are read; a date in the name can be written as `%Y-%m-%d`. The lines to look for are plain text (any case), or a regular expression between slashes, such as `/error|exception/`. A fail line makes the run failed and is quoted in the report; a success line, when given, has to show up for the run to count as done. With "It closes", a non-zero exit code also counts as failed, unless the success line showed up.
- **Longest time**: the program is closed after this long, so it can't hold up the morning.
- **Also close afterwards**: programs it leaves open, such as the game. What the program itself started is closed anyway; nothing that was already running is touched.

## Run from source

1. Install Python 3.10 or newer (**64-bit**; the app's interface library has no 32-bit version), then the dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Double-click `Gachashift App.bat`.

The app takes it from there. Home shows a short setup checklist with a button for each step: turn on your games, tell Gachashift where each tool is, do one test run, connect Telegram or Discord (optional), and choose when to run. **Find tools** on the Games page looks for each tool and each game's exe on your PC (running ones first, then the tools' own settings, your usual folders and your Steam libraries) and fills in what it finds, without touching settings you already made. Every setting has a one-line hint under it, and each game's page links to its tool's own documentation. When all five steps are done, the checklist goes away. Home also warns about Windows settings that would stop the morning run (sleep with a password on wake, a locking screen saver, closing the lid), each with a button to the right settings page, and about tool settings that differ from the list above (it reads each tool's own config file), since a tool that never starts, never exits or puts the PC to sleep takes the next games down with it. Most of them have a **Fix it** button that changes the setting in the tool's own file (with the tool closed; the old file is kept as `.gachashift-backup`). When a game goes badly, the report adds any of these that would explain it. **Check tomorrow's run** on the Run page does every check at once without starting a game (each game's settings and paths, the schedule, Windows and tool settings) and sends a test message to Telegram / Discord. Under each game, Home shows how its last run went. Games run from top to bottom; the ▲ ▼ next to each one change the order.

Other pages:

- **Run**: run everything now, or test one game; the output appears as it happens. For a run started before bed, two switches: darken the screens, and shut the PC down when it's done (that one counts for the next run only)
- **Schedule**: the daily Task Scheduler task (highest privileges, never starts late after a missed time)
- **History**: past runs, with the report at the end. **Pack a problem report** puts the recent logs, screenshots, the end of each tool's log and your settings into one zip on the Desktop, with the Telegram token, Discord webhook, game UIDs and your Windows user name removed, ready to send to whoever helps you
- **General**: languages; mute / darken the screen / shut down while running, the progress window and the progress message on the phone; what to do when someone is using the PC at the scheduled time; Telegram and Discord, each with a test message and remote control, whether the phone report lists every task, and pre-download and maintenance news (Genshin, Star Rail, ZZZ); the update check
- **Appearance**: a background image, panel opacity, accent colour, and an image for each game. Images are files on your PC; they stay there and are never uploaded or bundled

While a run is going on, a **Stop** button appears on every page.

### Command line

The app runs the same commands, so they also work on their own:

```
python -m gachashift                   # the scheduled run (asks first if someone is at the PC)
python -m gachashift --no-shutdown     # run everything now and keep the PC on
python -m gachashift --shutdown-after  # run everything now, then shut down
python -m gachashift --only zzz        # one game: endfield, arknights, wuthering, bluearchive, zzz, genshin, or a custom game's id (custom1 ...)
python -m gachashift --listen          # answer Telegram commands (started at login when that is on)
python -m gachashift --dry-run-endfield logs\go-service_<date>.log
```

Add `--lang zh` for a Chinese report.

## Logs

- `logs/gachashift_<date>.log`: everything Gachashift printed during a run, kept for 14 days. Scheduled runs have no visible console, so this is the first place to look when a report looks wrong. The app's **History** page shows the same files.
- `logs/remote_<date>.log`: what the listener received from Telegram and Discord and did, when remote control is on.
- `logs/go-service_<date>.log`: archived MaaEnd logs, kept for 14 days (MaaEnd overwrites its own log on every launch).
- `logs/screens/`: screenshots of games that didn't go well, kept for 14 days. Turn them off under General.

## Known limitations

- **Blue Archive's results come from BAAS's schedule, not a log.** BAAS doesn't write its task log to a file. It does keep `config/<name>/event.json`, where each daily's next due time moves past the next reset once the daily is finished, so Gachashift compares that file before and after the run. That shows which dailies got done and where BAAS stopped. It reflects BAAS's own idea of done: a daily BAAS thinks it finished but didn't fully do still shows ✅. If the file can't be found, the result falls back to how long BAAS ran.
- **When BAAS gets stuck, Gachashift does what you would.** When the screen has been still for a minute, Gachashift looks for a pop-up's × in the upper right of the game and taps it: BAAS stops for good on a notice it has no picture for (the 同行実習 notice and another notice in November 2026). It looks for the shape of a ×, white on a dark background or dark on a light one, wherever the pop-up puts it, so a new event's notice is caught too without a new picture; OK is never tapped, since it would go to the event, and the game's own buttons along the top are left alone. The same goes for the 報酬獲得！ reward screen when BAAS stays on it: recognised by the yellow 報酬獲得！ at the top and TOUCH at the bottom (not by the rewards, which differ every time), and tapped on TOUCH once it has stayed for 10 seconds; BAAS normally taps these away itself. Otherwise, if the screen stays still for 3 minutes, it taps once where BAAS itself taps to close a reward pop-up, then waits 2 more minutes. If the screen still doesn't move, or no daily gets finished for 20 minutes while BAAS keeps going round in circles, it closes BAAS and starts it again (the game stays open, and BAAS skips the dailies it already did). If BAAS gets stuck at the same daily twice, that daily is left for today: Gachashift turns it off in BAAS, starts BAAS again so the dailies after it (collecting the rewards, say) still get done, and turns it back on when the run ends, even if the run was cut off. The report names that daily: usually its settings in BAAS don't match what the game shows. With a second daily stuck twice on the same morning, or BAAS started again three times, it gives up. The tap uses the real mouse, like the launcher clicks.
- **OneDragon updates itself on every start**, and an update that needs a driver installed waits for a click. Open OneDragon by hand once after each game update, so the morning run doesn't stop at that window.
- **Wuthering Waves only runs the weekly garden task** for now.
- **Star Rail runs what March7th Assistant can win.** A Divergent Universe difficulty or a Memory of Chaos floor it can't clear stays undone, and a fight it loses can leave it waiting: Gachashift ends it after 15 minutes with nothing moving on screen or in its log, or at the Star Rail page's time limit (4 hours by default). March7th Assistant's own universe timeout is in hours. Pick a difficulty it clears (see the FAQ), and to play the challenges yourself, turn them off in March7th Assistant.
- **Genshin's commissions depend on BetterGI's community scripts.** Some commissions have no route yet, and a misread name or a lost fight can leave one undone; the commission reward can still be claimed with Adventurer Rank points (the 使用历练点完成每日委托 script). With updating before a command-line run on, BetterGI finishes updating the scripts before it starts any task, so an update never replaces a script while it runs.
- **Windows only**, because every tool is Windows-only.
