"""The progress message on the phone: one quiet message per channel, edited as games run."""

import copy
import datetime
import unittest
from unittest import mock

from gachashift import live as L
from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG
from gachashift.games.base import Game


class Response:
    def __init__(self, ok=True, data=None, text=""):
        self.ok, self.data, self.text = ok, data or {}, text

    def json(self):
        return self.data


class Calls:
    """Fake requests.post / patch that record each call and answer from a list."""

    def __init__(self, *answers):
        self.calls, self.answers = [], list(answers)

    def __call__(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return self.answers.pop(0) if self.answers else Response()


class TelegramTest(unittest.TestCase):
    def test_sent_quietly_then_edited(self):
        post = Calls(Response(data={"result": {"message_id": 42}}))
        tg = L.Telegram("TOKEN", "123", post)
        self.assertTrue(tg.show("first"))
        self.assertTrue(tg.show("second"))
        (url1, body1), (url2, body2) = post.calls
        self.assertTrue(url1.endswith("/sendMessage"))
        self.assertTrue(body1["disable_notification"])
        self.assertTrue(url2.endswith("/editMessageText"))
        self.assertEqual((body2["message_id"], body2["text"]), (42, "second"))

    def test_unchanged_text_is_fine(self):
        post = Calls(Response(data={"result": {"message_id": 1}}),
                     Response(ok=False, text='{"description":"Bad Request: message is not modified"}'))
        tg = L.Telegram("T", "1", post)
        tg.show("same")
        self.assertTrue(tg.show("same"))


class DiscordTest(unittest.TestCase):
    def test_sent_quietly_then_edited(self):
        post, patch = Calls(Response(data={"id": "999"})), Calls()
        url = "https://discord.com/api/webhooks/1/abc?thread_id=7"
        dc = L.Discord(url, post, patch)
        dc.show("first")
        dc.show("second")
        sent_url, body = post.calls[0]
        self.assertIn("wait=true", sent_url)
        self.assertIn("thread_id=7", sent_url)
        self.assertEqual(body["flags"], L.SUPPRESS_NOTIFICATIONS)
        self.assertEqual(patch.calls, [("https://discord.com/api/webhooks/1/abc/messages/999?thread_id=7",
                                        {"content": "second"})])


class FakeLink:
    def __init__(self, fail=False):
        self.shown, self.fail = [], fail

    def show(self, text):
        if self.fail:
            raise OSError("offline")
        self.shown.append(text)
        return True


def rep(game, status, seconds=0):
    r = R.GameReport(game)
    r.add("task", status)
    r.seconds = seconds
    return r


class MessageTest(unittest.TestCase):
    def setUp(self):
        self.clock = [datetime.datetime(2026, 12, 2, 5, 0)]
        self.link = FakeLink()
        self.msg = L.LiveMessage({}, "en", now=lambda: self.clock[0], links=[self.link])

    def at(self, hour, minute):
        self.clock[0] = datetime.datetime(2026, 12, 2, hour, minute)

    def test_a_morning(self):
        self.msg.plan(["endfield", "zzz", "genshin"])
        self.assertEqual(self.link.shown[-1],
                         "🔄 Gachashift is running · started 05:00\n\n⏳ Arknights: Endfield\n"
                         "⏳ Zenless Zone Zero\n⏳ Genshin Impact")
        self.msg.running("endfield")
        self.assertIn("▶️ Arknights: Endfield · since 05:00", self.link.shown[-1])
        self.at(5, 14)
        self.msg.done(rep("endfield", R.OK, 14 * 60))
        self.msg.running("zzz")
        self.at(5, 20)
        self.msg.done(rep("zzz", R.FAIL, 6 * 60))
        self.msg.running("zzz", again=True)
        self.msg.done(rep("system", R.OK))          # notes about the PC have no row
        self.at(5, 31)
        self.msg.finish("stopped")
        self.assertEqual(self.link.shown[-1],
                         "⏹️ Stopped at 05:31.\n\n✅ Arknights: Endfield · 14 min\n"
                         "➖ Zenless Zone Zero · not run\n➖ Genshin Impact · not run")

    def test_done_line(self):
        self.msg.plan(["genshin"])
        self.msg.running("genshin")
        self.at(5, 12)
        self.msg.done(rep("genshin", R.PARTIAL, 12 * 60))
        self.msg.finish("done")
        self.assertTrue(self.link.shown[-1].startswith("🏁 Done at 05:12, 12 min in all. The report follows."))
        self.assertIn("⚠️ Genshin Impact · 12 min", self.link.shown[-1])

    def test_a_channel_that_fails_is_left_alone(self):
        broken = FakeLink(fail=True)
        self.msg.links.append(broken)
        self.msg.plan(["zzz"])
        self.msg.running("zzz")
        self.assertEqual(self.msg.links, [self.link])
        self.assertEqual(len(self.link.shown), 2)

    def test_only_channels_that_are_on(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        self.assertEqual(L.channels(cfg), [])
        cfg["telegram"].update(enabled=True, bot_token="t", chat_id="1")
        cfg["discord"].update(enabled=True, webhook_url="https://discord.com/api/webhooks/1/x")
        self.assertEqual([type(c).__name__ for c in L.channels(cfg)], ["Telegram", "Discord"])

    def test_texts_in_both_languages(self):
        from gachashift.i18n import LIVE_STRINGS
        self.assertEqual(set(LIVE_STRINGS["en"]), set(LIVE_STRINGS["zh"]))


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append((name, args[0].game if args and
                                                          isinstance(args[0], R.GameReport) else args))


class RunGamesTest(unittest.TestCase):
    def test_told_as_each_game_starts_and_ends(self):
        results = {"endfield": [R.OK], "zzz": [R.FAIL, R.OK]}   # ZZZ gets nothing done once

        def make(gid):
            class Fake(Game):
                id = gid

                def run(self):
                    return rep(gid, results[gid].pop(0))
            return Fake
        fakes = {gid: make(gid) for gid in results}
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in fakes:
            cfg["games"][gid].update(enabled=True, retry=True)
        live = Recorder()
        with mock.patch("gachashift.games.GAMES", list(fakes.values())), \
                mock.patch.object(runner.toolcheck, "check_game", lambda gid, c: []):
            runner.run_games(cfg, None, "en", {"mute": False}, lambda m: None, live=live)
        self.assertEqual(live.calls, [
            ("plan", (["endfield", "zzz"],)), ("running", ("endfield",)), ("done", "endfield"),
            ("running", ("zzz",)), ("done", "zzz"), ("running", ("zzz",)), ("done", "zzz")])

    def test_off_and_for_test_runs(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        made = []
        with mock.patch("gachashift.live.LiveMessage", lambda *a: made.append(a) or Recorder()), \
                mock.patch.multiple(runner, run_games=lambda *a, **kw: ([], False), wait_for_unlock=lambda: True,
                                    save_last_results=lambda r: None, mark_new_tasks=lambda r: None,
                                    unfinished_run=lambda: None, prune_screenshots=lambda: None,
                                    running_file=mock.MagicMock()):
            runner.run_all(copy.deepcopy(cfg), only="zzz", allow_shutdown=False, log=lambda m: None)
            self.assertEqual(made, [])
            runner.run_all(copy.deepcopy(cfg), send=False, allow_shutdown=False, log=lambda m: None)
            self.assertEqual(made, [])
            runner.run_all(copy.deepcopy(cfg), allow_shutdown=False, log=lambda m: None)
            self.assertEqual(len(made), 1)
            cfg["options"]["live_message"] = False
            runner.run_all(copy.deepcopy(cfg), allow_shutdown=False, log=lambda m: None)
            self.assertEqual(len(made), 1)


if __name__ == "__main__":
    unittest.main()
