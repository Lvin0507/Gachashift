# FAQ

Not here? Press **Pack a problem report** on the History page and attach the zip from your Desktop to a new [issue](https://github.com/Lvin0507/Gachashift/issues).

## Setting up and running

### "Windows protected your PC", and it won't open

Gachashift.exe isn't code-signed, so SmartScreen stops it. Choose **More info → Run anyway**. If you'd rather not, [run it from source](guide.md#run-from-source).

### I pressed Run and nothing happened

Windows asks once for admin rights; choose **Yes**. If you chose No, the app says "Windows didn't give admin rights, so nothing ran".

### Home shows a warning with a "Fix it" button

Gachashift read the tool's own settings file and found a setting that would make the morning run fail, such as a tool that doesn't exit when done, or has its updates off. Before pressing **Fix it**, **close that tool**: a tool writes its settings back when it closes, which would undo the fix. The old file is kept as `.gachashift-backup`.

### How do I stop a run?

**Hold Ctrl+Alt+Shift+S for about a second**, whatever is on the screen. It is the easiest way in the middle of the night, with the screen dimmed and the tray icon hard to find. Or press **Stop** at the bottom of the app, or right-click the tray icon and choose **Stop the run**. The game being run is closed, the brightness and sound come back, the PC stays on, and the report lists what finished before the stop.

### What is the see-through window on the right? Does it get in the tools' way?

It's the progress window: the game being run, how long it has taken and the last lines of the log. Clicks go through it and screenshots can't see it, so the tools see the game as if it weren't there. Turn it off under Settings → While running. On Windows older than Windows 10 (2004) it isn't shown.

### "Gachashift is about to start" popped up, or the run started late

Someone seemed to be using the PC at the scheduled time (keyboard or mouse, a full-screen program, or sound playing), so Gachashift asked first, or waited. The report then starts with "⏰ … the run waited … and started at …". How it decides, how long it waits and the latest time it starts are all under Settings → Someone at the PC. If music or a video is left playing overnight, turn off "Another program is playing sound" there, or the run waits until the latest time.

### Can I control it from my phone?

Yes, from Telegram: turn on Settings → Telegram → "Control from Telegram", then type `/` in the chat with your bot to see the commands (`/help` lists them too). `/status` says what is running, when the next run is and how the last one went; `/shot` sends a screenshot; `/stop` stops the run; `/skip` skips today's run (or stops it if it has started); `/later 07:30` starts today's run later; `/run` starts a full run now, without asking whoever is at the PC; `/cancel` undoes `/skip` or `/later`. Only the chat ID under Settings → Telegram is answered. A small listener starts whenever Windows logs in; the PC has to be on and logged in for it to answer. `/run` starts Gachashift's scheduled task, so the Schedule page has to be set, and the PC shuts down afterwards if Settings → While running says so.

From Discord it works the same with a bot of your own (the report's webhook can only post): turn on Settings → Discord (the switch at the top, then "Control from Discord"), paste the bot's token and the channel's ID, and type the commands in that channel starting with `!` (`!status`, `!later 07:30`; `/` works too). The bot needs Message Content Intent turned on in the Developer Portal, or every message reaches it empty; it says so in the channel if that's the case. The steps are under the switch.

## The morning report

### A quiet message that keeps changing during the run

That's the run's progress: it shows each game waiting, running (since when) and done (how long it took), and ends with "Done at …, the report follows". It is sent without a sound and only edited after that, so it doesn't wake you; the report itself arrives as a new message. Turn it off under Settings → While running → "Show the run's progress on the phone".

### "The other 14 done": which ones?

To keep the morning message short, a game that went well takes one line and a game with a problem lists only the tasks that need a look. Every task is in the run log under History. To have the phone report list every task too, turn on Settings → While running → "List every task in the report on the phone".

### No message at all this morning

When Gachashift itself fails, it still sends "Gachashift stopped with an error". So no message at all usually means the PC didn't run:

- Was it asleep, off, or without power?
- Does the Schedule page say "Scheduled every day at …"?
- Does **Send a test message** under Settings → Telegram (or Discord) arrive?

When a run is cut off by a power cut or the PC turning off, the next report starts with "The run that started … never finished".

### "Windows was on the lock screen"

The PC locked itself, and on the lock screen no tool can see or click anything. Turn off the screen saver's "On resume, display logon screen", or stop the PC from locking by itself. Home's warning has a button to the right setting.

### A game ❌ "did not start", or "the client probably needs an update"

Usually the game has just been updated: the launcher is downloading and the game can't start. Open the launcher and let it update. A game where nothing got done is tried once more after the other games. To have Gachashift handle updates itself, try **Update games before running them** under Settings → While running (experimental).

A launcher that was already open when the run began (HoYoPlay downloading another game, say) is yours: Gachashift doesn't close it, doesn't click an update in it, and only clicks its start button when it shows the game's own. If it was on another game's page, the report says the launcher was already open; run that game by hand later. One exception: before a full run, a HoYoPlay left open that is doing nothing (no download, no check of the files, no install) is closed, because one left open keeps Zenless Zone Zero on Steam from starting and keeps Genshin's and Star Rail's updates from being started; one that is at work is never closed. Two screens are only recognised and never answered: a game asking to accept its updated terms (Star Rail, Blue Archive), which is your own decision, and Blue Archive's maintenance notice. The game is ended early and the report says which it was.

### What does 🔁 in the report mean?

- **"Second attempt"**: nothing got done the first time (usually a game that took too long to open), so the game ran again after the others. A tool that updated itself during the run and then had a task fail gets a second attempt too.
- **"Redo"** (Endfield): only the tasks that didn't finish ran again on their own after the other games, and each is listed with its first and second result. The x/3 of delivery jobs counts both runs together.

### "🆕 … updated itself today"

Nothing to do: the tool updated itself when it started, Gachashift waited for it to come back, and the report notes the version change.

### I turned on another task in the tool. Will the report show it?

Yes. Each game's list comes from the tool itself: MaaEnd's config and log for Endfield, MAA's log for Arknights, BAAS's record of its dailies, OneDragon's log, and for Genshin the steps of your BetterGI one-dragon config, including each script in a script group. Tasks Gachashift knows get a readable name; others show under the tool's own name, and a task is marked "(new task)" on the first day it shows up (only that day). A BetterGI step it doesn't read in detail shows ✅ when it ended normally, ❌ with its first error, or "not run" when the run never got there. Wuthering Waves is the exception: it runs the one task chosen in Gachashift.

### One task fails every day

Most likely that task's settings in the tool don't match what the game shows, or the tool doesn't support it yet. Open the tool and run that task by hand. The screenshot with the report usually shows where it got stuck.

## Games

### Blue Archive stuck on an event notice or 報酬獲得！

BAAS stays put on a pop-up it doesn't know. Once the screen has been still for a minute, Gachashift looks for the pop-up's × and taps it, and it also taps a × that has stayed in the same place for a minute while other things on the screen keep moving; when BAAS stays on 報酬獲得！ for 10 seconds, it taps TOUCH; when the game asks before the login whether to download what it needs (キャンセル / OK, with a box giving the size) for 10 seconds, it taps OK, the only pop-up whose OK it taps. The report says so ("🧹 …").

If the report says "BAAS got stuck at … twice", that daily's settings in BAAS probably don't match what the game shows; open BAAS and check them. The dailies after it were still done: the stuck one was turned off for the run and turned back on afterwards. Also make sure BAAS's update at launch is on (`no_update` false in `setup.toml`).

### Zenless Zone Zero didn't spend stamina; OneDragon says "已完成一轮计划"

Every plan in OneDragon's stamina plan has used up its run count, and neither "循环执行" (loop) nor "每日重置" (reset daily) is on, so there was nothing left to do. In OneDragon's stamina plan, set the counts back to 0 and turn on **每日重置**, so they start over every day.

### Endfield: a task failed, such as delivery jobs

Look at the redo lines and the screenshot in the report first. Some failures, like a delivery that heads back to the Dijiang instead of delivering, are on MaaEnd's side and are worth reporting to MaaEnd.

### Genshin: the daily commission reward wasn't claimed

Some commissions have no BetterGI script yet, or a fight was lost. The reward can still be claimed with Adventurer Rank points (the `使用历练点完成每日委托` script), or from Katheryne yourself. Turn on both updating subscribed scripts automatically and updating them before a command-line run in BetterGI's script settings, so the commission scripts are current every morning.

### Genshin or Wuthering Waves doesn't get in after an update

With "Update games before running them" on, Gachashift updates Genshin and Star Rail in HoYoPlay before playing them. When that is off or didn't work, it still compares the installed version with the one HoYoPlay has out; when yours is older, Genshin is ended after two minutes, and the report says which version to update to, with a picture (global client only). Wuthering Waves downloads more inside the game after its launcher's update: when ok-ww gives up waiting and the game is still downloading, Gachashift waits for it to finish (90 minutes at most) and runs ok-ww again.

### A game is down for maintenance (or has a pre-download)

Send `/skip <game>` from Telegram or Discord (`/skip zzz`, `/skip 星铁`, `/skip ba`): the run going on, or else the next one, leaves that game out and the report says so; `/cancel` undoes it. For Genshin, Star Rail and ZZZ, Gachashift also tells you ahead of time: before the morning run it checks HoYoPlay's own launcher API and sends one message when a pre-download opens or a maintenance is announced (Settings → While running → "Tell me about pre-downloads and maintenance"). Pre-downloading itself is left to you in HoYoPlay; Gachashift doesn't start downloads. The other games' launchers have no public source for this, so for them you hear of a maintenance from the game.

### Star Rail: Divergent Universe or Memory of Chaos failed

March7th Assistant fights with the team you set, and a difficulty or floor it can't clear fails every morning. Lower the Divergent Universe difficulty in March7th Assistant until it clears. For Memory of Chaos, Pure Fiction and Apocalyptic Shadow, set a team for each in March7th Assistant ("配置队伍失败" in the report means none was set), or, if you'd rather play them yourself after each update, turn them off there. A fight it loses can leave it standing still; Gachashift ends it after 15 minutes without movement, so the rest of the morning isn't held up.

### BAAS asks to move to its new window (BAAS Tauri)

Not yet: keep the legacy BAAS. Gachashift opens it and relies on it starting the dailies by itself ("run on launch"), and BAAS Tauri's own docs say it doesn't do that, so it would sit at its home page until someone presses Start. The legacy window is still offered and still gets the script's updates. Gachashift watches both every day: when the legacy window goes, or BAAS Tauri learns to run on launch, an issue opens on GitHub and Gachashift will follow.

## Other

### Is my account safe?

Gachashift itself never touches a game's memory: it starts and closes programs, clicks launchers, reads logs, and in Blue Archive taps pop-ups. The playing is done by the tools underneath, and any third-party automation may break a game's terms of service and risks a ban. Decide for yourself.

### Is my token uploaded anywhere?

No. The Telegram token and Discord webhook stay in `config.json` on your PC and are only used to send the report. **Pack a problem report** takes them out too.
