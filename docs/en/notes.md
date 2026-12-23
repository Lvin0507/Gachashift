# Things to know

Read this before leaving Gachashift to run overnight. Most mornings that go wrong come down to one of these.

## The PC

- **On and signed in all night.** The screen can be off; **sleep, hibernation and the lock screen can't**. On the lock screen no tool can see or click anything, and the report says "Windows was on the lock screen".
- **No screen saver that asks for a password on resume**, and no sleeping when a laptop's lid closes. Home checks these and has a button to each Windows setting.
- **One UAC prompt.** The games and tools need admin rights, so a run you start yourself asks once; choose **Yes**. The morning schedule runs with the highest privileges and doesn't ask.
- **Steam signs in by itself.** For Steam games, Steam must sign in to the account that owns the game without stopping at its login window.

## Before bed

The PC stays on all night, but its screen doesn't have to light up the room:

- **Turn on "Darken the screen during the morning run"** under Settings → While running (for a run you start yourself, "Darken the screen for this run" on the Run page). The screens go dark before the games start, so even a screen a tool's mouse wakes stays dark. When the run ends (unless you stopped it), the screens are turned off first and the brightness comes back behind them, as it was, at your next touch of the mouse or keyboard.
- **Laptop**: set the power button to turn off the display (Control Panel → Power Options → Choose what the power buttons do → "When I press the power button: Turn off the display"), and press it before bed. Closing the lid works too if "When I close the lid" is "Do nothing" (Home checks this).
- **Desktop**: the same power button setting usually works on a desktop. If it isn't offered, lower the monitor's brightness all the way before bed. Turning the monitor itself off can make Windows think it was unplugged (with DisplayPort especially) and move windows or change the resolution, which tools that read the screen don't like; if you want to, try it once with a one-game test run first.
- **Screen facing the bed?** Turn the brightness all the way down as well, so a screen that wakes doesn't wake you.
- **After the run: off, or on and dark?** "Shut the PC down when finished" under Settings → While running (on by default) turns the PC off once the report is sent. With it off, the PC stays on until you come back: with the screen darkened it is turned off at the end, otherwise it stays lit until Windows' own "Turn off my screen after" time, unless "Not shutting down: turn the screen off when finished" (just under it) is on, which turns the screen off as soon as the report is sent. That is the setting for days away with the PC left running: the next morning's run still happens. Turn shutting down off for a night when something has to keep going, such as a game downloading in its launcher.
- **Don't lock the PC or sign out** (no Win+L on the way to bed). On the lock screen no tool can see or click anything.
- **Close the games and their tools.** A game left open, full screen or playing its music, counts as someone using the PC, so the run waits for it (2 Dec: Star Rail left open held the run back for hours). A tool left open can also get in the way of its own morning run. Launchers can stay open: Gachashift leaves a launcher that was already open alone. HoYoPlay is better closed (quit its tray icon too): before a full run an idle HoYoPlay is closed, but one that is downloading or can't be closed stays, and then Genshin and Star Rail aren't updated that day and Zenless Zone Zero on Steam may not start.
- **Stop music and videos.** Sound playing counts as someone using the PC, so the run waits for it, up to the latest start time under Settings → Someone at the PC. Or turn off "Another program is playing sound" there.
- **Close windows with anything private.** When a game goes badly, the screenshot sent to your phone shows the whole screen.

## Your phone: Telegram or Discord

The report can go to Telegram, to Discord, or both (Settings → Telegram / Discord). Either can also take commands such as `/status`, `/skip` and `/run`.

Each page has a guide at the top that shows one step at a time and does what it can itself. The plain fields stay below it, for filling in by hand.

**Telegram: the report and the commands**

1. Press **Open BotFather**, send it `/newbot`, and give the bot a name and a username ending in `bot` (with a bot you already have: `/mybots` → your bot → **API Token**). Paste the token it answers with and press **Next**.
2. Press **Open @your_bot** and press Start in that chat. Gachashift sees the message, fills in the chat ID and sends a test message by itself.
3. For commands, turn on **Control from Telegram**.

**Discord: the report**

1. In your server: Server Settings → Integrations → Webhooks → New Webhook, pick the channel, then **Copy Webhook URL**.
2. Paste it into the guide and press **Next**: a test card arrives in that channel.

**Discord: the commands** (optional; needs a bot of your own, since a webhook can only post)

Press **Set it up** under *Commands in Discord*:

1. Open the [Discord Developer Portal](https://discord.com/developers/applications), press **New Application**, then on its **Bot** page press **Reset Token** and copy the token (it is shown once). Paste it into the guide.
2. If the guide says the bot can't read messages yet: on the same Bot page, turn on **Message Content Intent** and press **Save Changes**, then **Done, check it**.
3. Press **Add the bot to my server** (the guide makes the link, with just the rights the commands need), choose your server, then **Done, check it**. The channel is taken from your webhook; the bot says hello there, and `!status` works from then on.

Keep the tokens and the webhook URL to yourself: anyone with them can post as your bot. Gachashift leaves them out of bug reports.

## During a run

- **Leave the mouse and keyboard alone.** Most tools use the real mouse, and touching it gets in their way: BAAS, for one, stops when the mouse moves. Wuthering Waves' ok-ww can run in the background and is less affected.
- **To see how far it got**, look at the see-through window on the right of the screen: the game being run, for how long, and the last lines of the log. Clicks go through it and screenshots can't see it, so it doesn't bother the tools. Turn it off under Settings → While running → "Show a small progress window while running".
- **To stop partway**, **hold Ctrl+Alt+Shift+S for about a second**, whatever is on the screen: no window to find, even with the screen dimmed. Or press **Stop** at the bottom of the app, or right-click the tray icon and choose **Stop the run**. The game being run is closed, the sound and brightness come back, the PC stays on, and the report lists what finished before the stop.
- **If you're using the PC when the schedule fires.** Someone counts as there when the keyboard or mouse was used in the last 2 minutes, a program is full screen (a game, a video), or another program is playing sound (watching something). Then:
  - Nothing full screen: "Gachashift is about to start" opens in the bottom-right corner without taking the focus, with **Skip this time**, **Later** and **Start now**. With no answer it waits.
  - A program full screen: nobody is asked, so you aren't pulled out of your game or video. It waits, and tells you on the tray icon (which then has **Start now** and **Skip today**), in a short note in the corner and on Telegram / Discord. Once you leave full screen, the next look asks you.
  - While waiting it looks again every 15 minutes, and never waits past 3 hours after the scheduled time: then it asks once more and starts without an answer. A scheduled run has 6 hours in all (Windows' limit) and keeps 4 of them for the games, so in practice the latest is about 1 hour 50 minutes after the scheduled time. Ctrl+Alt+Shift+S while waiting skips today.
  - Every one of these is a setting under Settings → Someone at the PC, because everyone uses their PC differently at that hour.

<p align="center"><img src="../images/progress-window.png" width="440" alt="The progress window"></p>

## The tools

- **Keep each tool's own updates on.** New events and new pop-ups usually need a newer tool, and an old one is the likeliest to get stuck. When a tool updates itself, Gachashift waits for it to come back and the report says so ("🆕 … updated itself today"). Home warns when a tool's updates are off.
- **The first morning after a game update is the likeliest to fail.** The client has an update to download and the game won't start, or OneDragon has a new driver to install and waits on a window for you to click. After a game update, open the game and OneDragon by hand once.
- **After changing a tool's settings**, run that game once with **Test one game** on the Run page.

## Privacy

- When a game goes badly, Gachashift takes a screenshot and sends it after the report to Telegram or Discord. Use a bot or channel only you can see, and close windows with anything private before leaving it to run. To send none, turn off "Send a screenshot when a game doesn't go well" under Settings → While running.
- The Telegram token and Discord webhook are kept in `config.json`. Don't give that file to anyone or upload it to GitHub. To show someone a problem, use **Pack a problem report** on the History page: it takes out the token, webhook, game UIDs and your Windows user name first. The zip still holds screenshots, so have a look before sending it.
- Before the first save of each day, Gachashift copies your settings to `config.backup-<date>.json` beside `config.json` and keeps the newest five. If your settings are ever lost or wrong, close the app, delete `config.json` and rename the copy you want to `config.json`. The copies hold the same token and webhook, so keep them private too.

## Account risk

Gachashift itself never touches a game's memory: it starts and closes programs, clicks launchers, reads logs, and in Blue Archive taps a pop-up's ×. The playing is done by the automation tools underneath, and any third-party automation may break a game's terms of service and risks a ban. Decide for yourself whether that's worth it.
