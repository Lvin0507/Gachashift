"""tools/demo.py shows the app with made-up settings and must never write the real ones
(4 Dec: it did. The settings file's path is fixed when config is imported, so pointing
app_dir somewhere else afterwards didn't move it, and the demo's autosave landed on the real
config.json)."""

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from gachashift import config

ROOT = Path(__file__).resolve().parent.parent

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


class BackupTest(unittest.TestCase):
    def test_the_first_save_of_a_day_keeps_a_copy(self):
        import datetime
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            config.save_config({"language": "zh"}, path)             # nothing to copy yet
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["config.json"])
            config.save_config({"language": "en"}, path)
            config.save_config({"language": "ja"}, path)             # same day: the copy stays the first
            today = Path(tmp) / f"config.backup-{datetime.date.today():%Y-%m-%d}.json"
            self.assertIn('"zh"', today.read_text(encoding="utf-8"))
            # only the newest few are kept
            for day in range(1, 9):
                today.unlink(missing_ok=True)
                config.backup_config(path, datetime.date(2026, 11, day))
            kept = sorted(p.name for p in Path(tmp).glob("config.backup-*.json"))
            self.assertEqual(kept, [f"config.backup-2026-11-0{d}.json" for d in range(4, 9)])


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class DemoTest(unittest.TestCase):
    def test_the_demo_cannot_write_the_real_settings(self):
        # the whole demo, off screen, on a copy of the project that has a "real" config.json:
        # change a setting, save, close; the file must be the same bytes afterwards
        script = textwrap.dedent("""
            import os, runpy, shutil, sys
            from pathlib import Path
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            root, work = Path(sys.argv[1]), Path(sys.argv[2])
            for name in ("gachashift", "tools", "assets"):
                shutil.copytree(root / name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
            real = work / "config.json"
            real.write_text('{"language": "en", "telegram": {"bot_token": "REAL"}}', encoding="utf-8")
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication
            run = QApplication.exec

            def use_it(*args):
                app = QApplication.instance()
                window = next(w for w in app.topLevelWidgets() if w.isVisible())

                def change():
                    window.set_game_value("arknights", "enabled", False)   # autosaves
                    window.save()
                    window.show_page("games")
                    window.close()                                         # saves again
                QTimer.singleShot(300, change)
                QTimer.singleShot(1500, app.quit)
                return run()
            QApplication.exec = staticmethod(use_it)
            sys.argv = [str(work / "tools" / "demo.py")]
            try:
                runpy.run_path(sys.argv[0], run_name="__main__")
            except SystemExit:
                pass
            print("REAL:" + real.read_text(encoding="utf-8"))
            print("FILES:" + ",".join(sorted(p.name for p in work.iterdir())))
        """)
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PUBLIC="", PYTHONDONTWRITEBYTECODE="1")
            env.pop("PYTHONPATH", None)
            done = subprocess.run([sys.executable, "-c", script, str(ROOT), tmp], capture_output=True, text=True,
                                  encoding="utf-8", timeout=120, cwd=tmp, env=env)
        self.assertIn('REAL:{"language": "en", "telegram": {"bot_token": "REAL"}}', done.stdout, done.stderr[-2000:])
        self.assertIn("FILES:assets,config.json,gachashift,tools", done.stdout)   # and nothing new beside it
        self.assertNotIn("WARNING", done.stdout)

    def test_running_shows_the_run_in_any_windows_language(self):
        # 4 Dec: with Chinese task names in running.json the Run page showed no run at all on
        # Windows, which read the file in its own encoding. The file is plain ASCII now.
        script = textwrap.dedent("""
            import os, runpy, sys
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication
            run = QApplication.exec

            def look(*args):
                app = QApplication.instance()
                window = next(w for w in app.topLevelWidgets() if w.isVisible())

                def report():
                    from gachashift.runner import running_file
                    raw = running_file().read_bytes()
                    print("ASCII:" + str(raw.isascii()))
                    print("VIEW:" + str(getattr(window.scroll.widget(), "running_view", False)))
                    print("TASKS:" + str(len((window.running_info() or {}).get("tasks", {}).get("rows", []))))
                QTimer.singleShot(400, report)
                QTimer.singleShot(700, app.quit)
                return run()
            QApplication.exec = staticmethod(look)
            sys.argv = [sys.argv[1], "--running", "--lang", "zh"]
            try:
                runpy.run_path(sys.argv[0], run_name="__main__")
            except SystemExit:
                pass
        """)
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PUBLIC="", PYTHONDONTWRITEBYTECODE="1", TMP=tmp, TEMP=tmp, TMPDIR=tmp)
            done = subprocess.run([sys.executable, "-c", script, str(ROOT / "tools" / "demo.py")], capture_output=True,
                                  text=True, encoding="utf-8", timeout=120, cwd=tmp, env=env)
        for line in ("ASCII:True", "VIEW:True", "TASKS:6"):
            self.assertIn(line, done.stdout, done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
