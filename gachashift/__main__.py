"""Command line entry point:

    python -m gachashift                      # scheduled run (asks first if someone is at the PC)
    python -m gachashift --no-shutdown        # run everything now, keep the PC on
    python -m gachashift --shutdown-after     # run everything now, then shut the PC down
    python -m gachashift --only zzz           # one game, no Telegram, no shutdown
    python -m gachashift --listen             # answer Telegram commands (started at login)
    python -m gachashift --dry-run-endfield logs\\go-service_....log
"""

import argparse
import datetime
import sys
import time
import traceback

from .config import app_dir, load_config
from .games import GAMES_BY_ID, game_class
from .i18n import t
from .report import render_game, send_text
from .runner import run_all
from .system import read_since


class _Tee:
    """Send everything printed to both the console and a dated log file, so runs started
    by Task Scheduler (where nobody sees the console) can still be diagnosed."""

    def __init__(self, stream, path):
        self.stream = stream
        self.file = open(path, "a", encoding="utf-8")

    def write(self, text):
        if self.stream:
            self.stream.write(text)
        self.file.write(text)
        self.file.flush()

    def flush(self):
        if self.stream:
            self.stream.flush()
        self.file.flush()


def start_run_log(keep_days=14, name="gachashift"):
    folder = app_dir() / "logs"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}_{datetime.date.today():%Y-%m-%d}.log"
    sys.stdout = _Tee(sys.stdout, path)
    sys.stderr = _Tee(sys.stderr, path)
    cutoff = time.time() - keep_days * 86400
    for old in folder.glob(f"{name}_*.log"):
        if old.stat().st_mtime < cutoff:
            old.unlink()


def main():
    p = argparse.ArgumentParser(prog="gachashift", description="Gachashift - daily game butler")
    p.add_argument("--no-shutdown", action="store_true", help="run now and keep the PC on afterwards")
    p.add_argument("--shutdown-after", action="store_true",
                   help="run now, then shut the PC down (even if General's switch is off)")
    p.add_argument("--dim", action="store_true", help="darken the screen during this run")
    p.add_argument("--only", metavar="GAME",
                   help="run one game (" + ", ".join(sorted(GAMES_BY_ID)) + ", or a custom game's id "
                        "such as custom1); no Telegram, no shutdown")
    p.add_argument("--dry-run-endfield", metavar="LOG", help="parse a MaaEnd log and print the report")
    p.add_argument("--lang", choices=["en", "zh"], help="report language for this run")
    p.add_argument("--listen", action="store_true", help="answer Telegram commands (see remote.py)")
    args = p.parse_args()

    if args.listen:
        start_run_log(name="remote")
        from .remote import listen, refresh_autostart
        refresh_autostart()
        listen()
        return
    start_run_log()
    cfg = load_config()
    if args.only and game_class(cfg, args.only) is None:
        p.error(f"no game called {args.only!r} in config.json")
    if args.lang:
        cfg["report_language"] = args.lang

    if args.dry_run_endfield:
        from .games.endfield import parse_endfield_log
        rep = parse_endfield_log(read_since(args.dry_run_endfield, 0),
                                 GAMES_BY_ID["endfield"](cfg["games"]["endfield"]).new_report())
        print(render_game(rep, cfg["report_language"]))
        return

    try:
        if args.only:
            run_all(cfg, only=args.only, allow_shutdown=False, send=False, tray=True)
        elif args.no_shutdown or args.shutdown_after:
            # started by hand, so no need to ask
            run_all(cfg, allow_shutdown=False, tray=True, dim=args.dim,
                    shutdown_after=args.shutdown_after)
        else:
            run_all(cfg, ask_first=True, tray=True)        # the scheduled morning run
    except Exception as e:
        # Gachashift itself failed: without this the morning would bring no message at all,
        # which looks the same as a PC that never woke up
        traceback.print_exc()
        if not args.only:
            send_text(cfg, t(cfg.get("report_language", "en"), "crash.message",
                             error=f"{type(e).__name__}: {e}",
                             log=f"logs/gachashift_{datetime.date.today():%Y-%m-%d}.log"))
        sys.exit(1)


if __name__ == "__main__":
    main()
