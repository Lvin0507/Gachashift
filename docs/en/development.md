# For developers

How the code is laid out, what building it taught me, and how a release is made. For using Gachashift, see the [Guide](guide.md).

## Project layout

```
gachashift/           The program
  __main__.py         Command line (python -m gachashift)
  ui/                 The desktop app (PySide6; python -m gachashift.ui)
  winutil.py          Elevated runs, the Task Scheduler task, calibration, per-game settings
  runner.py           Picks today's games, waits for resets, stop requests, report, shutdown
  busy.py             Someone at the PC when the schedule fires: ask, wait, or skip
  prompt.py           The "about to start" window for scheduled runs
  overlay.py          The see-through progress window and the corner banner
  live.py             The progress message on Telegram / Discord, edited as games run
  remote.py           Telegram and Discord commands (/status, /stop, /run ...) and their listener
  config.py           config.json, defaults, and migration from the old .env
  system.py           Processes, logs, launcher clicks, Steam, lock screen, mute and brightness
  report.py           Structured results, the Telegram and Discord messages
  updates.py          Asks GitHub whether a newer release is out
  knownissues.py      Known issues: reads known_issues.json (main's copy on GitHub) and decides what the App and the report tell
  updater.py          "Update games first": Steam and launcher updates, before and during a run
  gryphlink.py        GRYPHLINK read from its own log: the open page, the button's state, Arknights' update
  finder.py           Finds each game's tool on the PC
  selfupdate.py       One-click update of the packaged exe
  health.py           Windows settings that would stop the morning run
  toolcheck.py        the tools' own settings Gachashift relies on, read from their config files
  preflight.py        "Check tomorrow's run": every check plus a test message
  tray.py             the tray icon while a run is going
  toolfix.py          "Fix it": changes a tool's setting to what Gachashift relies on
  toolupdate.py       tools that update themselves: a restart vs. the end of a run, which version ran
  buttonfind.py       finds a launcher's start button in a picture of its window
  bugreport.py        The problem report zip, with private details removed
  i18n.py             All English and Chinese text
  games/              One module per game; custom.py runs any program the player adds
tests/                Log-parser tests, run on every push
tools/check_upstream.py  The log text Gachashift reads, checked against each tool's latest source
tools/demo.py            The app with made-up data, for screenshots (py -3 tools\demo.py --help)
  logs/               Real log excerpts the tests read
Gachashift.py         Entry point of Gachashift.exe (opens the app, or "run" does a run)
Gachashift App.bat    Opens the app from source
build.py              Builds dist/Gachashift and its zip with PyInstaller
assets/               The app icon
.github/workflows/    Tests, the Release build, and the daily upstream watch
config.example.json   Template for config.json
known_issues.json     The known issues: add or remove an entry, push to main, and every PC follows the next time its App opens or a run ends
logs/                 Run logs and archived MaaEnd logs (git-ignored)
```

## Lessons learned

Problems I hit while building this, and what fixed them:

- **The report said "timed out" when the real error was 503.** A bare `except:` labelled every failure as a timeout. Logging the actual HTTP status showed Gemini was overloaded at peak hours, so I added increasing backoff and a fallback model.
- **The API key could leak through error messages.** The key was in the URL query string, which `requests` includes in exception text that was then sent to Telegram. Moved it to the `x-goog-api-key` header.
- **One noisy log line made the prompt 300k characters.** A delivery task dumped ~2KB of JSON per scan; filtering those lines (and capping line length) cut it to ~13k.
- **A real failure was reported as success.** Some failures are only logged at `debug` level, and my own filter was dropping all debug lines. The fix exposed a bigger issue: asking an LLM to judge success from logs is fragile.
- **So the parsing became deterministic.** Each task has a clear start line and a clear failure line. Gachashift checks those directly, and flags any task it hasn't seen before instead of silently ignoring it. The first version used Gemini to read the logs; the current one needs no API key at all.
- **Keyword checks lie, too.** The first Wuthering Waves check looked for a few words like "completed" and reported success on a run that had failed. It now only trusts ok-ww's exact completion and failure lines.
- **Test runs read the wrong data.** MaaEnd overwrites its log on every launch, so opening it again wiped the morning's log. Each run's log is now archived.
- **MAA never exits on its own.** In PC-client mode there is no "exit when done" option, so Gachashift watches MAA's log for its completion message and closes it, reading only the part of the log written during this run.
- **Secrets started out hard-coded.** Everything sensitive now lives in a git-ignored `config.json`, and GitHub push protection blocks accidental key commits.
- **Not every game can be automated safely.** NIKKE's PC client ignores all synthetic input, and running it on a real phone through ADB earned the account a one-hour ban. I dropped it instead of trying to evade the anti-cheat.
- **The script needs a 1280x720 window, but I play full screen.** Blue Archive (Unity) keeps its window size in the registry, so Gachashift writes a 1280x720 window before launching. Restoring full screen afterwards turned out not to be possible from the registry: the game's full-screen toggle isn't stored in Unity's standard settings, and an earlier save-and-restore approach also broke once an interrupted run left the window values behind. So Gachashift only sets the window it needs, and I press Alt+Enter when I play.
- **"Wait for the process to exit" waited for the wrong process.** BAAS's `.exe` is only a launcher that starts the real script and quits. Gachashift tracks the processes running from inside each tool's folder, matching on the path so it never touches its own `python.exe`. Later BAAS started leaving `adb.exe` running after it quit, so for BAAS the run now ends when its main `pythonw.exe` exits, and the leftovers are closed.
- **Redirecting a tool's output crashed it.** BAAS's launcher prints a banner with block characters. Sent to a file, Python fell back to the system's Japanese code page (cp932), which can't encode them, and the launcher died before starting BAAS. Giving it its own console window fixed it.
- **A tool with no log can still say what it did.** BAAS logs only to its window, so for a while Blue Archive was judged by how long BAAS ran, and a run that got stuck partway was reported as "nothing got done". BAAS's scheduler file, which it rewrites after every finished daily, turned out to be a better record than any log line.
- **The JP client can't be started directly.** Running `BlueArchive.exe` by itself crashes at login, and the official launcher has no auto-start option. Gachashift opens the launcher, finds its window by process, and clicks スタート (as a fraction of the window size, so it survives DPI scaling) until the game process appears. The position is calibrated once per launcher, or found for you: launchers keep a big, evenly coloured, wide button in their lower right while the rest is game art, so Gachashift looks for the largest flat, button-shaped patch of colour there. If clicks at the saved position do nothing three times (a new monitor, a redesigned launcher), it looks for the button the same way.
- **A real-mouse click can land on the wrong window.** Windows sometimes refuses to bring a window to the front, and one morning a click meant for Blue Archive's launcher opened Endfield's instead. Gachashift now checks that the launcher really is the foreground window before clicking, and skips the click if it isn't.
- **The Steam build of ZZZ can't be launched directly.** Starting the game exe makes it quit and ask for Steam, and Steam then opens the HoYoverse launcher, which needs a click on its start button. Gachashift starts the game through `steam://rungameid/`, clicks the launcher's button the same way it does for Blue Archive, and only then hands the running game to OneDragon. A Wuthering Waves update later brought the same launcher step to its Steam build, and it is handled the same way.
- **A UAC prompt nobody can click.** ZZZ needs admin rights. Child processes inherit their parent's privileges, so when the elevated script started Steam, the game launched silently; but if Steam was already running as a normal user (it starts at login), launching the game raised a UAC prompt. UAC prompts run on a separate secure desktop that scripts deliberately can't interact with, so the run just stalled. Gachashift now closes an already-running Steam with `steam://exit` and starts it again itself, so the whole chain inherits admin rights. Wuthering Waves on Steam needed the same treatment: without Steam ready, the game closed itself a minute after ok-ww started it.
- **A tool that only exits on success.** ok-ww's `-e` flag exits after a successful run but leaves the app open after a task exception, still moving the mouse in the background, which then interfered with the next game. Gachashift now watches the tool's log for its own completion and failure lines and always closes the tool afterwards, whatever the outcome.
- **A scheduled run leaves no trace.** Task Scheduler runs have no visible console, so the first time ZZZ silently did nothing there was no way to tell why. Everything Gachashift prints now also goes to a dated log file.
- **The lock screen blinds every tool.** Testing wake-from-sleep, Windows woke up on the lock screen, where screen capture fails, so MaaEnd sat there unable to start the game. Waking without a password would have fixed it at the cost of security, so the PC stays on with the screen off instead, and Gachashift checks for the lock screen first: if it is up, the report says so rather than hanging for hours.
- **A run that starts while you're at the PC.** The first time the schedule fired while I was using the computer, games and tools kept opening and had to be closed one by one. Scheduled runs now look whether someone is there (keyboard or mouse used lately, a program full screen, sound playing) and ask, wait or skip as set under General, never past a latest time, so someone who never stops still gets their dailies done; and every wait in a run checks for a stop request, so a stop takes effect within a second and still cleans up after itself.
- **A tool renamed a task, and the report said it hadn't run.** MaaEnd's stash task started logging as `StashBackpackEntry` instead of `StashBackpackMain`, so the report showed it as not run next to a "new task" that was the same thing. Endfield's task list now comes from MaaEnd itself: its `interface.json` (which task logs under which name) and the config it runs on launch. Renames line up by themselves, and a task you turned off in MaaEnd isn't shown as not run. Only when those files can't be read does Gachashift fall back to its own list.
- **Waiting for a wrong report to notice a reworded log line is too late.** Gachashift reads each tool's log, so every line it looks for is a promise the tool's author never made. `tools/check_upstream.py` lists each of those lines and the repo it comes from, and the *Upstream watch* workflow looks for them in every tool's latest source each day. When one is gone, it opens an issue the same day, usually before the change reaches a release. The same research found that MAA and ok-ww write their logs in the language their window is set to, which the parsers now read in all of them.

## Releasing

Run the tests first:

```
python -m unittest discover -s tests
```

When the *Upstream watch* workflow opens an issue, a tool changed a line Gachashift reads: find the new wording in that tool's repo, update the parser and `tools/check_upstream.py`, then run the workflow again from the Actions tab; it closes the issue once everything is found. GitHub pauses scheduled workflows in a repo with no activity for 60 days, so re-enable it there after a quiet spell.

When a report looked wrong, add that day's log to `tests/logs` with a test for what the report should have said, and fix the parser until it passes.

Set the version in `gachashift/__init__.py`, commit and push, then push a matching tag such as `v1.0.1`. GitHub Actions builds `Gachashift.exe` on Windows and publishes the Release with the zip attached; it stops if the tag and the version don't match, or if a test fails. A `.sha256` checksum of the zip is published next to it for the app's one-click update.
