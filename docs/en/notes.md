# Things to know

Read this before leaving Gachashift to run overnight. Most mornings that go wrong come down to one of these.

## The PC

- **On and signed in all night.** The screen can be off; **sleep, hibernation and the lock screen can't**. On the lock screen no tool can see or click anything, and the report says "Windows was on the lock screen".
- **No screen saver that asks for a password on resume**, and no sleeping when a laptop's lid closes. Home checks these and has a button to each Windows setting.
- **One UAC prompt.** The games and tools need admin rights, so a run you start yourself asks once; choose **Yes**. The morning schedule runs with the highest privileges and doesn't ask.
- **Steam signs in by itself.** For Steam games, Steam must sign in to the account that owns the game without stopping at its login window.

## Before bed

The PC stays on all night, but its screen doesn't have to light up the room:

- **Turn on "Darken the screen during the morning run"** under General (for a run you start yourself, "Darken the screen for this run" on the Run page). The screens go dark before the games start, so even a screen a tool's mouse wakes stays dark. When the run ends (unless you stopped it), the screens are turned off first and the brightness comes back behind them, as it was, at your next touch of the mouse or keyboard.
- **Laptop**: set the power button to turn off the display (Control Panel → Power Options → Choose what the power buttons do → "When I press the power button: Turn off the display"), and press it before bed. Closing the lid works too if "When I close the lid" is "Do nothing" (Home checks this).
- **Desktop**: the same power button setting usually works on a desktop. If it isn't offered, lower the monitor's brightness all the way before bed. Turning the monitor itself off can make Windows think it was unplugged (with DisplayPort especially) and move windows or change the resolution, which tools that read the screen don't like; if you want to, try it once with a one-game test run first.
- **Screen facing the bed?** Turn the brightness all the way down as well, so a screen that wakes doesn't wake you.
- **After the run: off, or on and dark?** "Shut the PC down when finished" under General (on by default) turns the PC off once the report is sent. With it off, the PC stays on until you come back: with the screen darkened it is turned off at the end, otherwise it stays lit until Windows' own "Turn off my screen after" time, so set that short. Turn shutting down off for a night when something has to keep going, such as a game downloading in its launcher.
- **Don't lock the PC or sign out** (no Win+L on the way to bed). On the lock screen no tool can see or click anything.
- **Stop music and videos.** Sound playing counts as someone using the PC, so the run waits for it, up to the latest start time under General. Or turn off "Another program is playing sound" there.
- **Close windows with anything private.** When a game goes badly, the screenshot sent to your phone shows the whole screen.

## During a run

- **Leave the mouse and keyboard alone.** Most tools use the real mouse, and touching it gets in their way: BAAS, for one, stops when the mouse moves. Wuthering Waves' ok-ww can run in the background and is less affected.
- **To see how far it got**, look at the see-through window on the right of the screen: the game being run, for how long, and the last lines of the log. Clicks go through it and screenshots can't see it, so it doesn't bother the tools. Turn it off under General → "Show a small progress window while running".
- **To stop partway**, **hold Ctrl+Alt+Shift+S for about a second**, whatever is on the screen: no window to find, even with the screen dimmed. Or press **Stop** at the bottom of the app, or right-click the tray icon and choose **Stop the run**. The game being run is closed, the sound and brightness come back, the PC stays on, and the report lists what finished before the stop.
- **If you're using the PC when the schedule fires.** Someone counts as there when the keyboard or mouse was used in the last 2 minutes, a program is full screen (a game, a video), or another program is playing sound (watching something). Then:
  - Nothing full screen: "Gachashift is about to start" opens in the bottom-right corner without taking the focus, with **Skip this time**, **Later** and **Start now**. With no answer it waits.
  - A program full screen: nobody is asked, so you aren't pulled out of your game or video. It waits, and tells you on the tray icon (which then has **Start now** and **Skip today**), in a short note in the corner and on Telegram / Discord. Once you leave full screen, the next look asks you.
  - While waiting it looks again every 15 minutes, and never waits past 3 hours after the scheduled time: then it asks once more and starts without an answer. Ctrl+Alt+Shift+S while waiting skips today.
  - Every one of these is a setting under General → "When someone is using the PC", because everyone uses their PC differently at that hour.

<p align="center"><img src="../images/progress-window.png" width="440" alt="The progress window"></p>

## The tools

- **Keep each tool's own updates on.** New events and new pop-ups usually need a newer tool, and an old one is the likeliest to get stuck. When a tool updates itself, Gachashift waits for it to come back and the report says so ("🆕 … updated itself today"). Home warns when a tool's updates are off.
- **The first morning after a game update is the likeliest to fail.** The client has an update to download and the game won't start, or OneDragon has a new driver to install and waits on a window for you to click. After a game update, open the game and OneDragon by hand once.
- **After changing a tool's settings**, run that game once with **Test one game** on the Run page.

## Privacy

- When a game goes badly, Gachashift takes a screenshot and sends it after the report to Telegram or Discord. Use a bot or channel only you can see, and close windows with anything private before leaving it to run. To send none, turn off "Send a screenshot when a game doesn't go well" under General.
- The Telegram token and Discord webhook are kept in `config.json`. Don't give that file to anyone or upload it to GitHub. To show someone a problem, use **Pack a problem report** on the History page: it takes out the token, webhook, game UIDs and your Windows user name first. The zip still holds screenshots, so have a look before sending it.

## Account risk

Gachashift itself never touches a game's memory: it starts and closes programs, clicks launchers, reads logs, and in Blue Archive taps a pop-up's ×. The playing is done by the automation tools underneath, and any third-party automation may break a game's terms of service and risks a ban. Decide for yourself whether that's worth it.
