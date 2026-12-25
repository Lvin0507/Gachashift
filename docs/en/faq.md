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

### After a restart of the PC, commands from Telegram / Discord aren't answered

The listener starts by itself whenever Windows logs in, so the PC has to be on and logged in (it doesn't answer from the sign-in screen). Earlier versions failed to start it after a restart; this one puts the start at login right by itself. If commands still aren't answered after a restart: open the Gachashift app once. It starts the listener when it finds it isn't running, and restarts are fine from then on. If that doesn't help, check that the remote control switch under Settings → Telegram / Discord is on, and look at `logs/remote_<date>.log`.

## The morning report

### Can I update it from my phone?

If you run Gachashift from source (a git clone, started with `Gachashift App.bat`): yes, send `/update` from Telegram. The PC fetches the newest code from GitHub, and only moves forward to it: if Gachashift's own files were changed on the PC, or the PC has commits GitHub doesn't have, nothing is touched and the answer says why. The new code is checked before it is used (it must compile and load); then the listener starts again with it, and the App too if it was open. You get one message with the changes and a second one once it is running again. If the new code can't start and reach Telegram within a minute and a half, the PC goes back to the code it had by itself. `/rollback` goes back to the code from before the last `/update`. Sent during a run, both wait until the run has ended (`/cancel` calls them off); the next run uses the new code. `/status` shows the version in use. Both are taken only from your own private chat with the bot, not from a group and not from Discord. The packaged Gachashift.exe updates from the App's update button instead.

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

### The report says "⏳ Not tried again", or names games it didn't get to

Windows ends a scheduled run 6 hours after it started, and then not even the report is sent. So Gachashift wraps up before that: a second attempt that wouldn't finish in time is left out, games not reached by then aren't started, a game still running when time is up is closed ("⏳ Ended before it was done"), and the report says so. Usually one game was stuck for a long time, or was waiting for a big update. To run the games that were left out, use **Test one game** on the Run page. If it happens often, move the schedule earlier, or see which game takes so long every day.

### The report says "📜 The game is asking to accept its updated terms" or "🛠️ The game is closed for maintenance"

- **Terms** (Star Rail's updated user agreement, Blue Archive's terms of use): Gachashift knows the screen but never accepts for you; that is your own decision. The game is ended early with no second try, and "Needs you" says so. Open the game, read and decide, then run it with **Test one game**.
- **Maintenance** (Blue Archive's メンテナンス中 notice): the game is ended early and the report says it was maintenance. Run it by hand once the maintenance is over.

Other games' terms or maintenance screens aren't recognised yet; they come out as "nothing got done", and the screenshot with the report shows why.

### The report says "⬇️ Not played today"

That game's client was still updating when the run had to end. The update isn't interrupted and goes on downloading; run the game yourself with **Test one game** once it is done, or leave it to the next morning.

### Why did the 04:00 run start before the "latest time" I set?

With someone at the PC, the run waits until the latest time under Settings → Someone at the PC. But a scheduled run has 6 hours in all and keeps 4 of them for the games, so in practice it starts about 1 hour 50 minutes after the scheduled time at the latest, even when the setting says 3 hours. The same goes for `/later`: when the time is too late it tells you the latest it can be; for a later start, send `/skip` now and `/run` when you want it.

### What is the "Last run" card on a game's page?

Under its task list, each game's page shows how its last run went: what failed or needs a look, and what to do about it. The seven dots under it are the last seven days; click one for that day's run, and "Full log" opens History. When Home shows a game in yellow or red, clicking that line brings you here. It shows once the game has run.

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

### What is "📢 Known issues" in the report or the App?

Sometimes a tool's update breaks one step for a week or two, and only the tool's author can fix it (ok-ww 4.0, for one, reports the Pioneer Podcast reward as "not claimed" after claiming it). Until then the ⚠️ in the report stays whatever you do. Gachashift keeps a list of these (`known_issues.json` in the repository), and while there are any:

- **The App** shows a small window once when it opens, saying what you will see and whether anything needs doing; after that Home keeps a line, with "Details" to read it again, and the game's "Last run" card says it too.
- **The report** gets a "📢 Known issues" block under "Needs you" on a day that ⚠️ really shows up, explaining it. On a day it doesn't, nothing is added.

The list is read from Gachashift's page on GitHub when the App opens and when a run ends, so a new entry arrives without updating the program, and once the problem is fixed and taken off the list the notice goes away by itself (also when the tool reaches the version with the fix, or the game is turned off). Without a connection the last list read is used. To not see any of this, turn off Settings → General → "Tell me about known issues".

### One task fails every day

Most likely that task's settings in the tool don't match what the game shows, or the tool doesn't support it yet. Open the tool and run that task by hand. The screenshot with the report usually shows where it got stuck.

## Games

### Blue Archive stuck on an event notice or 報酬獲得！

BAAS stays put on a pop-up it doesn't know. Once the screen has been still for a minute, Gachashift looks for the pop-up's × and taps it, and it also taps a × that has stayed in the same place for a minute while other things on the screen keep moving; when BAAS stays on 報酬獲得！ for 10 seconds, it taps TOUCH; when the game asks before the login whether to download what it needs (キャンセル / OK, with a box giving the size) for 10 seconds, it taps OK, the only pop-up whose OK it taps. The report says so ("🧹 …").

If the report says "BAAS got stuck at … twice", that daily's settings in BAAS probably don't match what the game shows; open BAAS and check them. The dailies after it were still done: the stuck one was turned off for the run and turned back on afterwards. Also make sure BAAS's update at launch is on (`no_update` false in `setup.toml`).

### Zenless Zone Zero didn't spend stamina; OneDragon says "已完成一轮计划"

Every plan in OneDragon's stamina plan has used up its run count, and neither "循环执行" (loop) nor "每日重置" (reset daily) is on, so there was nothing left to do. In OneDragon's stamina plan, set the counts back to 0 and turn on **每日重置**, so they start over every day.

### Endfield: a task failed, such as delivery jobs

Look at the redo lines and the screenshot in the report first. When the report says "🚡 A delivery is stuck", MaaEnd took a delivery for a recipient only ziplines lead to: the cargo is picked up and such a job can't be handed on, so the two delivery tasks fail until it is delivered or runs out, and they are left out of the redo meanwhile. Do what "Needs you" says: deliver the cargo by hand in the game, or wait for the job to run out; to keep MaaEnd from taking such a job again, untick that drop-off point in its delivery task. Some failures, like a delivery that heads back to the Dijiang instead of delivering, are on MaaEnd's side and are worth reporting to MaaEnd.

### Genshin: the daily commission reward wasn't claimed

Some commissions have no BetterGI script yet, or a fight was lost. The report names the commission that wasn't done and its place, and says whether the script has no route for it or gave up after its tries. The reward can still be claimed with Adventurer Rank points (the `使用历练点完成每日委托` script), or from Katheryne yourself.

To get all four commissions done more often, the commission script's own notes suggest this (written from the script's notes; not yet checked on my own account):

- In the game, set the daily commission region to **Nod-Krai**: its commissions are all fights, which the script can do; ones like Mondstadt's gliding challenge aren't supported.
- Use a party that wins reliably: a lost fight is a failed commission.
- Unlock the teleport waypoints near the commission spots; the script gets there by teleporting.
 Turn on both updating subscribed scripts automatically and updating them before a command-line run in BetterGI's script settings, so the commission scripts are current every morning.

### Genshin or Wuthering Waves doesn't get in after an update

With "Update games before running them" on, Gachashift updates Genshin and Star Rail in HoYoPlay before playing them. When that is off or didn't work, it still compares the installed version with the one HoYoPlay has out; when yours is older, Genshin is ended after two minutes, and the report says which version to update to, with a picture (global client only). Wuthering Waves downloads more inside the game after its launcher's update: when ok-ww gives up waiting and the game is still downloading, Gachashift waits for it to finish (90 minutes at most) and runs ok-ww again.

### Which games does "Update games before running them" update?

The switch is under Settings → While running, off by default, and experimental. With it on:

| Game | Updated by Gachashift? |
|---|---|
| Wuthering Waves, Zenless Zone Zero (Steam versions) | Yes, Steam downloads it |
| Endfield (installed in Steam's library) | Yes, Steam downloads it |
| Blue Archive | Yes, with the update button in its launcher |
| Genshin Impact, Star Rail (global clients) | Yes, in HoYoPlay; this part is the newest and hasn't yet gone through by itself with nobody at the PC |
| Wuthering Waves, Zenless Zone Zero (official launchers) | No, update them yourself |
| Arknights (PC client installed by GRYPHLINK) | Yes, in GRYPHLINK; new, and it hasn't carried a real update through yet. A window GRYPHLINK puts up itself (its own update, an agreement) is left for you |

A game being updated runs after the others. When Steam doesn't start the download, the report reminds you to set the game's updates to "always keep updated" in its Steam properties.

### The top of the report mentions HoYoPlay (closed, at work, left alone)

Before a full run, Gachashift looks whether you left HoYoPlay open, and the top of the report says what it did:

- "🧹 HoYoPlay was left open and doing nothing, so it was closed before the run": an idle one is closed, because one left open keeps Zenless Zone Zero on Steam from starting and Genshin's and Star Rail's updates from being started in it. This is only for your information.
- "⬇️ HoYoPlay was left open and at work": one that is downloading, checking files or installing is never closed; its games wait for it.
- "⚠️ HoYoPlay was left open and couldn't be closed", or "HoYoPlay was already open before the run, so it was left alone": it stayed open, so Genshin or Star Rail wasn't updated that day. Close HoYoPlay completely before bed (quit its tray icon too).

A test of one game never closes HoYoPlay, since you may be using it.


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
