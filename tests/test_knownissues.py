"""Known issues: the list in known_issues.json, who it applies to, the block it adds to the
report, and the small window in the App that tells each new one once."""

import copy
import datetime
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import requests

from gachashift import knownissues as K
from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG
from gachashift.i18n import LABELS, STRINGS

ROOT = pathlib.Path(__file__).resolve().parent.parent
TODAY = datetime.date(2026, 12, 25)

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def entry(**changes):
    raw = {"id": "okww-podcast", "game": "wuthering", "task": "podcast", "since": "2026-12-24",
           "until": "2027-01-31", "tool_from": "4.0.0",
           "title": {"en": "Podcast shows a mark", "zh": "先约电台显示 ⚠️"},
           "text": {"en": "It is claimed. Nothing to do.", "zh": "其实有领，不用处理。"},
           "link": "https://github.com/ok-oldking/ok-wuthering-waves/issues/1960"}
    raw.update(changes)
    return raw


def issue(**changes):
    return K.parse_issue(entry(**changes))


def config(*on):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    for gid in on:
        cfg["games"][gid]["enabled"] = True
    return cfg


def wuthering(podcast=R.WARN):
    rep = R.GameReport("wuthering", seconds=780)
    rep.add("daily", R.OK, "points 110")
    rep.add("mail", R.OK)
    rep.add("podcast", podcast, "not claimed" if podcast == R.WARN else "")
    return rep


class Answer:
    def __init__(self, body, ok=True):
        self.body, self.ok = body, ok

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def offline(*args, **kwargs):
    raise requests.exceptions.ConnectionError("no network")


class TheListItselfTest(unittest.TestCase):
    """known_issues.json is read by every copy of the program the moment it is pushed."""

    def setUp(self):
        self.data = json.loads((ROOT / "known_issues.json").read_text(encoding="utf-8"))

    def test_every_entry_is_complete(self):
        raw = self.data["issues"]
        self.assertLessEqual(len(raw), K.MAX_ISSUES)
        self.assertEqual([i["id"] for i in K.parse(self.data)], [i["id"] for i in raw],
                         "an entry is missing its id, a language, or names a game that isn't one")
        for item in raw:
            kept = K.parse_issue(item)
            for field in ("task", "link", "since", "until", "tool_from", "fixed_in"):
                self.assertEqual(kept[field], item.get(field, ""), f"{item['id']}: {field} isn't in a form that is kept")
            for lang in K.LANGS:
                self.assertEqual(kept["title"][lang], item["title"][lang], f"{item['id']}: title too long")
                self.assertEqual(kept["text"][lang], item["text"][lang], f"{item['id']}: text too long")

    def test_a_task_named_is_one_the_report_has(self):
        for item in self.data["issues"]:
            if item.get("task"):
                self.assertIn(item["task"], LABELS.get(item["game"], {}), item["id"])

    def test_it_is_tracked_and_shipped(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("!known_issues.json", ignore)
        self.assertIn('"known_issues.json"', (ROOT / "build.py").read_text(encoding="utf-8"))


class ParseTest(unittest.TestCase):
    def test_a_complete_entry_is_kept(self):
        kept = issue()
        self.assertEqual((kept["id"], kept["game"], kept["task"]), ("okww-podcast", "wuthering", "podcast"))
        self.assertEqual(kept["tool_from"], "4.0.0")
        self.assertEqual(kept["fixed_in"], "")

    def test_an_incomplete_one_is_left_out(self):
        self.assertIsNone(issue(id="Has Spaces"))
        self.assertIsNone(issue(game="minecraft"))
        self.assertIsNone(issue(title={"en": "only English"}))
        self.assertIsNone(issue(text={"en": "", "zh": "空的英文"}))
        self.assertIsNone(K.parse_issue("not an entry"))
        self.assertEqual(K.parse({"issues": "nothing"}), [])
        self.assertEqual(K.parse(["a list"]), [])

    def test_only_a_github_page_is_linked(self):
        for link in ("javascript:alert(1)", "http://github.com/a/b/issues/1", "https://example.com/a/b/issues/1",
                     "https://github.com/a/b", "file:///C:/Windows", 5):
            self.assertEqual(issue(link=link)["link"], "", link)
        self.assertTrue(issue(link="https://github.com/a/b/pull/1972")["link"])

    def test_text_is_one_paragraph_of_limited_length(self):
        kept = issue(text={"en": "line one\n\nline   two", "zh": "字" * 5000})
        self.assertEqual(kept["text"]["en"], "line one line two")
        self.assertEqual(len(kept["text"]["zh"]), K.MAX_TEXT)

    def test_a_bad_day_or_version_is_dropped_not_the_entry(self):
        kept = issue(until="next week", since="2026-13-45", tool_from="the new one", fixed_in="4.0.2")
        self.assertEqual((kept["until"], kept["since"], kept["tool_from"], kept["fixed_in"]), ("", "", "", "4.0.2"))

    def test_an_id_is_listed_once_and_the_list_is_short(self):
        many = [entry(id=f"issue-{n}") for n in range(30)] + [entry(id="issue-0")]
        found = K.parse({"issues": many})
        self.assertEqual(len(found), K.MAX_ISSUES)
        self.assertEqual(len({i["id"] for i in found}), K.MAX_ISSUES)


class AppliesTest(unittest.TestCase):
    def applies(self, item, cfg=None, version=()):
        return K.applies(item, cfg or config("wuthering"), TODAY, lambda gid, game_cfg: version)

    def test_only_for_a_game_that_is_on(self):
        self.assertTrue(self.applies(issue()))
        self.assertFalse(self.applies(issue(), config("zzz")))

    def test_one_about_gachashift_itself_is_for_everyone(self):
        self.assertTrue(self.applies(issue(game="", task=""), config()))

    def test_gone_after_its_last_day(self):
        self.assertTrue(self.applies(issue(until="2026-12-25")))
        self.assertFalse(self.applies(issue(until="2026-12-24")))
        self.assertTrue(self.applies(issue(until="")))

    def test_gone_once_the_tool_has_the_fix(self):
        fixed = issue(fixed_in="4.0.2")
        self.assertTrue(self.applies(fixed, version=(4, 0, 1)))
        self.assertFalse(self.applies(fixed, version=(4, 0, 2)))
        self.assertFalse(self.applies(fixed, version=(4, 1, 0)))

    def test_not_for_a_tool_from_before_the_problem(self):
        self.assertFalse(self.applies(issue(), version=(3, 9, 5)))
        self.assertTrue(self.applies(issue(), version=(4, 0, 0)))

    def test_told_when_the_version_cant_be_read(self):
        self.assertTrue(self.applies(issue(fixed_in="4.0.2"), version=()))

    def test_a_tool_without_version_numbers_has_none(self):
        # BAAS and OneDragon are a git commit; "1234567" must not be taken for version 1234567
        with mock.patch("gachashift.toolupdate.read_version") as read:
            self.assertEqual(K.tool_version("zzz", {}), ())
            read.assert_not_called()
        version = mock.Mock(label="v4.0.1")
        with mock.patch("gachashift.toolupdate.read_version", lambda gid, cfg: version):
            self.assertEqual(K.tool_version("wuthering", {}), (4, 0, 1))
        with mock.patch("gachashift.toolupdate.read_version", lambda gid, cfg: None):
            self.assertEqual(K.tool_version("wuthering", {}), ())


class LoadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        patch = mock.patch.object(K, "app_dir", lambda: self.dir)
        patch.start()
        self.addCleanup(patch.stop)

    def test_github_is_asked_and_its_answer_kept(self):
        asked = []

        def get(url, timeout=None):
            asked.append(url)
            return Answer({"issues": [entry()]})
        self.assertEqual([i["id"] for i in K.load(get=get)], ["okww-podcast"])
        self.assertEqual(asked, [K.URL])
        self.assertTrue(K.URL.startswith("https://raw.githubusercontent.com/Lvin0507/Gachashift/main/"))
        self.assertEqual([i["id"] for i in K.load(get=offline)], ["okww-podcast"])   # from what was kept

    def test_an_emptied_list_takes_the_notice_away(self):
        K.load(get=lambda url, timeout=None: Answer({"issues": [entry()]}))
        self.assertEqual(K.load(get=lambda url, timeout=None: Answer({"issues": []})), [])
        self.assertEqual(K.load(get=offline), [])

    def test_offline_and_never_fetched_uses_the_file_beside_the_program(self):
        K.bundled_file().write_text(json.dumps({"issues": [entry(id="from-the-zip")]}), encoding="utf-8")
        self.assertEqual([i["id"] for i in K.load(get=offline)], ["from-the-zip"])
        self.assertEqual([i["id"] for i in K.load(online=False)], ["from-the-zip"])

    def test_nothing_readable_is_an_empty_list(self):
        for answer in (Answer({}, ok=False), Answer(ValueError("not json")), Answer(["a list"]),
                       Answer({"issues": "soon"}), Answer("<html>sign in</html>")):
            self.assertEqual(K.load(get=lambda url, timeout=None: answer), [])
            self.assertFalse(K.cache_file().exists(), "what isn't the list must not be kept as the list")
        K.cache_file().write_text("{not json", encoding="utf-8")
        self.assertEqual(K.load(get=offline), [])

    def test_active_never_raises(self):
        def broken(*args, **kwargs):
            raise RuntimeError("anything at all")
        self.assertEqual(K.active(config("wuthering"), get=broken), [])
        with mock.patch.object(K, "load", broken):
            self.assertEqual(K.active(config("wuthering")), [])

    def test_shown_once(self):
        found = [issue(), issue(id="another-one")]
        self.assertEqual(K.unseen(found), found)
        K.mark_seen(found[:1])
        self.assertEqual([i["id"] for i in K.unseen(found)], ["another-one"])
        K.mark_seen(found)
        self.assertEqual(K.unseen(found), [])
        self.assertEqual(K.unseen([issue(id="okww-podcast-2")]), [issue(id="okww-podcast-2")])   # a new id: told again


class ReportTest(unittest.TestCase):
    def test_told_when_the_run_has_the_mark(self):
        self.assertTrue(K.in_report(issue(), [wuthering()]))
        self.assertFalse(K.in_report(issue(), [wuthering(podcast=R.OK)]))   # fixed, or didn't happen today
        self.assertFalse(K.in_report(issue(), [R.GameReport("zzz")]))

    def test_one_without_a_task_is_told_whenever_its_game_ran(self):
        self.assertTrue(K.in_report(issue(task=""), [wuthering(podcast=R.OK)]))
        self.assertTrue(K.in_report(issue(game="", task=""), [R.GameReport("zzz")]))
        self.assertFalse(K.in_report(issue(game="", task=""), [R.GameReport("system")]))

    def test_the_block_sits_between_what_needs_you_and_the_games(self):
        for lang, heading, line in (("zh", "📢 已知问题（等工具作者修复）", "• 鸣潮：先约电台显示 ⚠️\n  其实有领，不用处理。"),
                                    ("en", "📢 Known issues (waiting for the tool's author)",
                                     "• Wuthering Waves: Podcast shows a mark\n  It is claimed. Nothing to do.")):
            text = R.render_all([wuthering()], lang, compact=True, known=[issue()])
            self.assertIn(heading + "\n" + line, text)
            self.assertLess(text.index(STRINGS[lang]["actions.none"]), text.index(heading))
            self.assertLess(text.index(heading), text.index("『"))
            self.assertIn(heading, R.render_all([wuthering()], lang, known=[issue()]))   # History's too

    def test_a_report_without_any_is_as_before(self):
        reports = [wuthering()]
        for compact in (True, False):
            self.assertEqual(R.render_all(reports, "en", compact=compact, known=[]),
                             R.render_all(reports, "en", compact=compact))
            self.assertNotIn("📢", R.render_all(reports, "en", compact=compact))

    def test_it_reaches_telegram_and_discord(self):
        sent = []
        with mock.patch.object(R.requests, "post", lambda url, **kw: sent.append(kw["json"]) or mock.Mock(ok=True)):
            R.send_telegram("T", "1", [wuthering()], "zh", known=[issue(title={"en": "x", "zh": "<b>粗体</b>"})])
            R.send_discord("https://discord.example/hook", [wuthering()], "zh", known=[issue()])
        self.assertIn("&lt;b&gt;粗体&lt;/b&gt;", sent[0]["text"])   # the list's text is text, not markup
        self.assertIn("已知问题", sent[1]["embeds"][0]["description"])

    def test_nobody_is_asked_when_no_game_ran(self):
        asked = []
        self.assertEqual(K.for_run(config("wuthering"), [R.GameReport("system")], get=asked.append), [])
        self.assertEqual(K.for_run(config("wuthering"), [], get=asked.append), [])
        self.assertEqual(asked, [])

    def test_a_list_that_cant_be_read_never_stops_the_report(self):
        logged = []
        with mock.patch.object(K, "active", mock.Mock(side_effect=RuntimeError("boom"))):
            self.assertEqual(K.for_run(config("wuthering"), [wuthering()], logged.append), [])
        self.assertIn("boom", logged[0])


class RunTest(unittest.TestCase):
    def run_all(self, cfg, **kwargs):
        asked, sent = [], []

        def for_run(cfg, reports, log=print):
            asked.append([r.game for r in reports])
            return [issue()]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("gachashift.knownissues.for_run", for_run), \
                mock.patch.object(R, "send_telegram", lambda *a, **kw: sent.append(kw.get("known"))), \
                mock.patch.multiple(runner, run_games=lambda *a, **kw: ([wuthering()], False),
                                    wait_for_unlock=lambda: True, save_last_results=lambda r: None,
                                    mark_new_tasks=lambda r: None, save_game_runs=lambda r: None,
                                    unfinished_run=lambda: None, prune_screenshots=lambda: None,
                                    close_idle_hoyoplay=lambda cfg, log: None,
                                    running_file=lambda: pathlib.Path(tmp) / "running.json"), \
                mock.patch("gachashift.news.send_news", lambda *a: []), \
                mock.patch("gachashift.live.LiveMessage", lambda *a: mock.MagicMock()):
            logged = []
            runner.run_all(cfg, allow_shutdown=False, log=logged.append, **kwargs)
        return asked, sent, "\n".join(str(line) for line in logged)

    def cfg(self):
        cfg = config("wuthering")
        cfg["telegram"].update(enabled=True, bot_token="T", chat_id="1")
        return cfg

    def test_the_morning_report_explains_the_mark(self):
        asked, sent, log = self.run_all(self.cfg())
        self.assertEqual(asked, [["wuthering"]])
        self.assertEqual([i["id"] for i in sent[0]], ["okww-podcast"])
        self.assertIn("Known issues", log)   # the run's log, as History shows it

    def test_not_with_the_switch_off_and_not_for_a_test_run(self):
        cfg = self.cfg()
        cfg["options"]["known_issues"] = False
        asked, sent, log = self.run_all(cfg)
        self.assertEqual((asked, sent), ([], [[]]))
        self.assertNotIn("Known issues", log)
        asked, sent, _ = self.run_all(self.cfg(), send=False)
        self.assertEqual((asked, sent), ([], []))


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class AppTest(unittest.TestCase):
    def window(self, tmp, lang="zh"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        from gachashift.ui import window as W
        cfg = config("wuthering")
        cfg["options"]["check_updates"] = False
        cfg["language"] = lang
        patches = [mock.patch.object(W, "load_config", lambda: copy.deepcopy(cfg)),
                   mock.patch.object(W, "scheduled_time", lambda: "04:00"),
                   mock.patch.object(W.MainWindow, "check_health", lambda self: None),
                   mock.patch.object(W.MainWindow, "check_known_issues", lambda self: None),   # no network in tests
                   mock.patch.object(W.MainWindow, "restore_place", lambda self: None),
                   mock.patch.object(W.MainWindow, "running_info", staticmethod(lambda: None)),
                   mock.patch.object(W, "gamma_marker", lambda: mock.Mock(exists=lambda: False)),
                   mock.patch.object(W, "save_config", lambda cfg: None),
                   mock.patch.object(K, "app_dir", lambda: pathlib.Path(tmp)),
                   mock.patch("gachashift.remote.keep_running", lambda cfg: None)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        main = W.MainWindow()
        self.addCleanup(main.close)
        return main

    def labels(self, widget):
        from PySide6.QtWidgets import QLabel
        return [w.text() for w in widget.findChildren(QLabel)]

    def test_a_new_issue_is_told_once_in_a_small_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = self.window(tmp)
            with mock.patch.object(type(main), "isActiveWindow", lambda self: True):
                main.on_issues_found([issue()])
                shown = main.known_dialog
                self.assertIsNotNone(shown)
                texts = self.labels(shown)
                self.assertIn("鸣潮 · 先约电台显示 ⚠️", texts)
                self.assertIn("其实有领，不用处理。", texts)
                self.assertIn("ok-ww · 12-24 起", texts)
                shown.accept()
                self.app.processEvents()
                self.assertIsNone(main.known_dialog)
                main.on_issues_found([issue()])            # the next time the App opens
                self.assertIsNone(main.known_dialog)
                main.on_issues_found([issue(), issue(id="a-second-one")])
                self.assertEqual(sum("先约电台" in t for t in self.labels(main.known_dialog)), 1)   # only the new one
                main.known_dialog.accept()

    def test_no_window_opens_by_itself_during_a_run_or_behind_other_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = self.window(tmp)
            with mock.patch.object(type(main), "isActiveWindow", lambda self: False):
                main.on_issues_found([issue()])
                self.assertIsNone(main.known_dialog)
            with mock.patch.object(type(main), "isActiveWindow", lambda self: True), \
                    mock.patch.object(type(main), "running_info", staticmethod(lambda: {"pid": 1})):
                main.tell_known_issues()
                self.assertIsNone(main.known_dialog)
            self.assertEqual(K.read_seen(), [])   # so it is still told later
            with mock.patch.object(type(main), "isActiveWindow", lambda self: True):
                main.tell_known_issues()           # back at the App, nothing running
                self.assertIsNotNone(main.known_dialog)
                main.known_dialog.accept()

    def test_home_keeps_a_line_and_the_games_page_explains(self):
        from PySide6.QtWidgets import QPushButton
        from gachashift.ui import home, lastrun
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(runner, "app_dir", lambda: pathlib.Path(tmp)):
            main = self.window(tmp, lang="en")
            self.assertNotIn("📢 Known issues · waiting for the tool's author", self.labels(home.build(main)))
            main.known = [issue()]
            page = home.build(main)
            self.assertIn("Wuthering Waves · Podcast shows a mark", self.labels(page))
            details = [b for b in page.findChildren(QPushButton) if b.text() == "Details"]
            details[0].click()                      # the whole text again, whenever wanted
            self.assertIn("It is claimed. Nothing to do.", self.labels(main.known_dialog))
            main.known_dialog.accept()
            runner.save_game_runs([wuthering()])
            card = lastrun.card(main, "wuthering")
            self.assertIn("📢 Known issue: Podcast shows a mark", self.labels(card))
            main.known = []
            self.assertFalse(any("Known issue" in t for t in self.labels(lastrun.card(main, "wuthering"))))

    def test_markup_in_the_list_is_shown_as_written(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel
        from gachashift.ui import known
        with tempfile.TemporaryDirectory() as tmp:
            main = self.window(tmp)
            box = known.issue_box(main, issue(text={"en": "x", "zh": "<a href='https://example.com'>点我</a>"}), 400)
            written = [w for w in box.findChildren(QLabel) if "点我" in w.text()]
            self.assertEqual(written[0].textFormat(), Qt.PlainText)

    def test_the_switch_takes_the_line_off_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = self.window(tmp)
            main.known = [issue()]
            main.set_known_issues(False)
            self.assertEqual(main.known, [])
            self.assertFalse(main.cfg["options"]["known_issues"])
            main.on_issues_found([issue()])   # an answer from GitHub that was already on its way
            self.assertEqual(main.known, [])


if __name__ == "__main__":
    unittest.main()
