"""Game news before the morning run (pre-downloads and maintenance from HoYoPlay), and
leaving one game out with /skip <game>."""

import copy
import datetime
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from gachashift import news, remote, runner
from gachashift import report as R
from gachashift.config import DEFAULT_CONFIG
from gachashift.games.base import Game

TODAY = datetime.date(2026, 12, 3)


class Answer:
    def __init__(self, body, ok=True):
        self.body, self.ok = body, ok

    def json(self):
        return self.body


def branches(*coming):
    """getGameBranches with Star Rail's pre-download open at the versions given."""
    games = [{"game": {"id": hyp, "biz": f"{gid}_global"}, "main": {"tag": "3.7.0"},
              "pre_download": None} for gid, hyp in news.HOYO_GAMES.items()]
    for gid, version in coming:
        for g in games:
            if g["game"]["id"] == news.HOYO_GAMES[gid]:
                g["pre_download"] = {"tag": version, "branch": "predownload"}
    return {"retcode": 0, "message": "OK", "data": {"game_branches": games}}


class ClientVersionTest(unittest.TestCase):
    def check(self, config, body=None):
        with tempfile.TemporaryDirectory() as folder:
            if config is not None:
                (pathlib.Path(folder) / "config.ini").write_text(config, encoding="utf-8")
            return news.client_outdated("genshin", str(pathlib.Path(folder) / "GenshinImpact.exe"),
                                        lambda *a, **k: Answer(body or branches()))

    def test_older_than_what_is_out(self):   # what is out is 3.7.0 here
        self.assertEqual(self.check("[General]\ngame_version=3.6.0\nwpf_version=3.6.0.1\n"), ("3.6.0", "3.7.0"))
        self.assertEqual(self.check("[General]\ngame_version=3.10.0\n"), None)
        self.assertIsNone(self.check("[General]\ngame_version=3.7.0\n"))

    def test_a_pre_download_is_not_out_yet(self):
        self.assertIsNone(self.check("game_version=3.7.0\n", branches(("genshin", "3.8.0"))))

    def test_what_cannot_be_read_says_nothing(self):
        self.assertIsNone(self.check(None))
        self.assertIsNone(self.check("[General]\n"))
        self.assertIsNone(self.check("game_version=3.6.0\n", {"retcode": -1}))


def content(*items):
    return {"retcode": 0, "data": {"content": {"posts": [
        {"id": str(i), "type": "POST_TYPE_ANNOUNCE", "title": title, "link": f"https://example.org/{i}",
         "date": date} for i, title, date in items]}}}


class Fake:
    """HoYoPlay's API, answering from what the test sets."""

    def __init__(self, coming=(), posts=None, fail=False):
        self.coming, self.posts, self.fail, self.asked = list(coming), posts or {}, fail, []

    def __call__(self, url, params=None, timeout=None):
        self.asked.append((url.rsplit("/", 1)[-1], params))
        if self.fail:
            raise news.requests.exceptions.ConnectionError("offline")
        if url.endswith("getGameBranches"):
            return Answer(branches(*self.coming))
        game = {hyp: gid for gid, hyp in news.HOYO_GAMES.items()}[params["game_id"]]
        return Answer(content(*self.posts.get(game, [])))


def config(*gids):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    for gid in gids:
        cfg["games"][gid]["enabled"] = True
    return cfg


class NewsTest(unittest.TestCase):
    def test_predownload_told_once_per_version(self):
        get = Fake(coming=[("starrail", "3.8.0")])
        lines, state = news.news(config("starrail", "zzz"), "zh", get, TODAY, state={})
        self.assertEqual(len(lines), 1)
        self.assertIn("3.8.0", lines[0])
        self.assertIn("崩坏：星穹铁道", lines[0])
        self.assertEqual(get.asked[0][1][2:], [("game_ids[]", "4ziysqXOQ8"), ("game_ids[]", "U5hbdsT9W7")])
        again, state = news.news(config("starrail", "zzz"), "zh", get, TODAY, state=state)
        self.assertEqual(again, [])
        get.coming = [("starrail", "3.8.0"), ("zzz", "2.5.0")]
        lines, _ = news.news(config("starrail", "zzz"), "en", get, TODAY, state=state)
        self.assertEqual(len(lines), 1)
        self.assertIn("Zenless Zone Zero", lines[0])

    def test_maintenance_posts(self):
        posts = {"genshin": [(1, "Version 6.2 Update Maintenance Preview", "12/01"),
                             (2, "Event Wishes Now Available", "12/02"),
                             (3, "Server Maintenance Notice", "10/01")]}
        get = Fake(posts=posts)
        lines, state = news.news(config("genshin"), "en", get, TODAY, state={})
        # the first look: only a recent maintenance post, not the old one or the event
        self.assertEqual(lines, ["🛠️ Genshin Impact: Version 6.2 Update Maintenance Preview (12/01) "
                                 "https://example.org/1"])
        self.assertEqual(get.asked[-1][1]["language"], "en-us")
        posts["genshin"].append((4, "Maintenance Compensation Details", "11/20"))
        lines, state = news.news(config("genshin"), "en", get, TODAY, state=state)
        self.assertEqual(len(lines), 1)   # later on, every new one, whatever its date
        self.assertIn("Compensation", lines[0])
        self.assertEqual(news.news(config("genshin"), "en", get, TODAY, state=state)[0], [])

    def test_only_hoyoverse_games_and_only_enabled_ones(self):
        get = Fake(coming=[("genshin", "6.3.0")])
        self.assertEqual(news.news(config("endfield", "bluearchive"), "en", get, TODAY, state={}),
                         ([], {}))
        self.assertEqual(get.asked, [])
        lines, _ = news.news(config("zzz"), "en", get, TODAY, state={})
        self.assertEqual(lines, [])   # Genshin's pre-download, but Genshin isn't played

    def test_offline_is_no_news(self):
        lines, state = news.news(config("genshin"), "en", Fake(fail=True), TODAY, state={})
        self.assertEqual(lines, [])

    def test_odd_answers(self):
        def get(url, params=None, timeout=None):
            return Answer({"retcode": -1, "message": "bad"} if "Branches" in url else ["not", "a", "dict"])
        self.assertEqual(news.news(config("zzz"), "en", get, TODAY, state={})[0], [])

    def test_dates(self):
        self.assertEqual(news.post_age_days("12/01", TODAY), 2)
        self.assertEqual(news.post_age_days("2026-11-26", TODAY), 7)
        self.assertEqual(news.post_age_days("12/30", datetime.date(2027, 1, 2)), 3)
        self.assertIsNone(news.post_age_days("soon", TODAY))
        self.assertIsNone(news.post_age_days("13/45", TODAY))

    def test_sent_once_and_remembered(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(news, "app_dir", lambda: pathlib.Path(folder)), \
                mock.patch("gachashift.report.send_text") as send:
            get = Fake(coming=[("starrail", "3.8.0")])
            cfg = config("starrail")
            self.assertEqual(len(news.send_news(cfg, "en", log=lambda m: None, get=get)), 1)
            self.assertIn("/skip", send.call_args.args[1])
            self.assertTrue(send.call_args.args[1].startswith("📢 Game news"))
            self.assertEqual(news.send_news(cfg, "en", log=lambda m: None, get=get), [])
            self.assertEqual(send.call_count, 1)
            state = json.loads((pathlib.Path(folder) / "news.json").read_text())
            self.assertEqual(state["predownload"], {"starrail": "3.8.0"})

    def test_nothing_played_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(news, "app_dir", lambda: pathlib.Path(folder)):
            news.send_news(copy.deepcopy(DEFAULT_CONFIG), "en", log=lambda m: None, get=Fake())
            self.assertFalse((pathlib.Path(folder) / "news.json").exists())

    def test_texts(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("news.head", "news.predownload", "news.post", "news.skip_hint",
                        "general.game_news", "general.game_news_hint", "note.skipped_game",
                        "log.skipped_game", "remote.skip_which", "remote.skip_game_now",
                        "remote.skip_game_next", "remote.status_skip_games"):
                self.assertIn(key, STRINGS[lang])


class SkipGameTest(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        for target in ("gachashift.remote.app_dir", "gachashift.system.app_dir"):
            patcher = mock.patch(target, lambda: self.dir)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ask(self, text):
        bot = mock.Mock()
        return remote.Remote(copy.deepcopy(DEFAULT_CONFIG), "zh", bot, scheduled=lambda: "04:00").handle(text)

    def test_names(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for word, gid in (("zzz", "zzz"), ("星铁", "starrail"), ("HSR", "starrail"), ("ba", "bluearchive"),
                          ("原神", "genshin"), ("Wuwa", "wuthering"), ("方舟", "arknights"), ("终末地", "endfield")):
            self.assertEqual(remote.game_from_word(cfg, word), gid, word)
        self.assertIsNone(remote.game_from_word(cfg, "pubg"))

    def test_skip_one_game(self):
        answer = self.ask("/skip 绝区零")
        self.assertIn("下次运行会跳过", answer)
        self.assertEqual(remote.skipped_games(), ["zzz"])
        self.assertIn("pubg", self.ask("/skip pubg"))
        self.assertIn("⏭️ 会跳过：⚡ 绝区零", self.ask("/status"))
        self.assertIsNone(remote.read_plan(datetime.date.today()))   # the run itself still goes
        self.ask("/cancel")
        self.assertEqual(remote.skipped_games(), [])

    def test_stale_note(self):
        remote.skip_game("zzz", clock=lambda: 1000.0)
        self.assertEqual(remote.skipped_games(clock=lambda: 1000.0 + 3600), ["zzz"])
        self.assertEqual(remote.skipped_games(clock=lambda: 1000.0 + 31 * 3600), [])

    def test_run_leaves_it_out(self):
        ran = []

        def make(gid):
            class Fake(Game):
                id = gid

                def run(self):
                    ran.append(gid)
                    if gid == "endfield":
                        remote.skip_game("genshin")   # sent while the run is going
                    rep = R.GameReport(gid)
                    rep.add("x", R.OK)
                    return rep
            return Fake

        from gachashift.games import GAMES
        fakes = {g.id: make(g.id) for g in GAMES}
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in fakes:
            cfg["games"][gid] = {"enabled": True, "days": list(range(7))}
        remote.skip_game("zzz")
        logged = []
        with mock.patch.dict("gachashift.games.GAMES_BY_ID", fakes), \
                mock.patch("gachashift.games.GAMES", list(fakes.values())), \
                mock.patch.object(runner, "running_file", lambda: self.dir / "running.json"), \
                mock.patch.object(runner, "unfinished_run", lambda: None), \
                mock.patch.object(runner, "wait_for_unlock", lambda: True), \
                mock.patch.object(runner, "save_last_results", lambda reports: None), \
                mock.patch.object(runner, "mark_new_tasks", lambda reports: None):
            reports = runner.run_all(cfg, allow_shutdown=False, send=False, log=logged.append)
        self.assertNotIn("zzz", ran)
        self.assertNotIn("genshin", ran)
        self.assertIn("starrail", ran)
        notes = [n for r in reports for n in r.notes if n[0] == "note.skipped_game"]
        self.assertEqual(len(notes), 2)
        self.assertEqual(remote.skipped_games(), [])   # used up by this run


if __name__ == "__main__":
    unittest.main()
