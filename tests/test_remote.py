"""Remote control from Telegram and Discord: the commands, the notes they leave for the run,
and the listener."""

import copy
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import psutil

from gachashift import remote as RM
from gachashift.config import DEFAULT_CONFIG

DAY = datetime.date(2026, 12, 2)


def at(hour, minute, day=DAY):
    return datetime.datetime.combine(day, datetime.time(hour, minute))


class FakeBot:
    def __init__(self):
        self.photos, self.replies = [], []

    def photo(self, path, caption):
        self.photos.append((path, caption))
        return True

    def reply(self, text):
        self.replies.append(text)
        return True

    def set_commands(self, lang):
        self.menu = lang
        return True


class Folder(unittest.TestCase):
    """Each test gets its own Gachashift folder for the notes."""

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        for target in ("gachashift.remote.app_dir", "gachashift.system.app_dir"):
            patcher = mock.patch(target, lambda: self.dir)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.now = at(23, 0, DAY - datetime.timedelta(days=1))   # the evening before
        self.started = []
        self.bot = FakeBot()

    def remote(self, scheduled="05:00", started=True, shot="shot.jpg"):
        return RM.Remote(copy.deepcopy(DEFAULT_CONFIG), "en", self.bot, now=lambda: self.now,
                         scheduled=lambda: scheduled,
                         start_task=lambda: self.started.append(True) or started,
                         shot=lambda: shot)

    def ask(self, text, **kw):
        return self.remote(**kw).handle(text)

    def note(self, name):
        path = self.dir / name
        return json.loads(path.read_text()) if path.exists() else None

    def running(self, kind=None, **info):
        name = "running.json" if kind is None else "waiting.json"
        data = dict(info, pid=os.getpid())
        if kind:
            data["kind"] = kind
        (self.dir / name).write_text(json.dumps(data))


class CommandsTest(Folder):
    def test_help(self):
        for text in ("/help", "/start", "/whatever", "/status@GachashiftBot"):
            answer = self.ask(text)
            if text.startswith("/status"):
                self.assertTrue(answer.startswith("💤"))
            else:
                self.assertTrue(answer.startswith("Gachashift commands"))

    def test_status_when_idle(self):
        self.assertEqual(self.ask("/status"), "💤 Not running. Next run: tomorrow 05:00.")
        self.assertEqual(self.ask("/status", scheduled=None), RM.t("en", "remote.status_no_schedule"))
        (self.dir / "last_run.json").write_text(json.dumps(
            {"zzz": {"time": "2026-12-01T05:20", "outcome": "ok"},
             "genshin": {"time": "2026-12-01T05:40", "outcome": "warn"}}))
        self.assertTrue(self.ask("/status").endswith(
            "Last results:\n✅ Zenless Zone Zero · 12-01 05:20\n⚠️ Genshin Impact · 12-01 05:40"))

    def test_status_while_running_or_waiting(self):
        self.running(started="05:00:03", now="Running Genshin Impact (6/6)")
        self.assertEqual(self.ask("/status"), "▶️ Running: Running Genshin Impact (6/6) (started 05:00)")
        (self.dir / "running.json").unlink()
        self.running("busy", latest="08:00")
        self.assertIn("starts by 08:00", self.ask("/status"))

    def test_skip(self):
        self.assertEqual(self.ask("/skip"), "⏭️ The next run (tomorrow 05:00) will be skipped. /cancel to undo.")
        self.assertEqual(self.note("plan.json"), {"skip": True, "date": "2026-12-02"})
        self.assertIn("will be skipped", self.ask("/status"))
        self.assertEqual(self.ask("/cancel"), RM.t("en", "remote.cancelled"))
        self.assertIsNone(self.note("plan.json"))
        self.assertEqual(self.ask("/cancel"), RM.t("en", "remote.nothing_planned"))

    def test_skip_or_stop_while_running(self):
        self.assertEqual(self.ask("/stop"), RM.t("en", "remote.nothing_running"))
        self.running(started="05:00:00")
        self.assertEqual(self.ask("/skip"), RM.t("en", "remote.stopping"))
        self.assertTrue((self.dir / "stop.request").exists())

    def test_while_waiting_for_the_pc(self):
        self.running("busy", latest="08:00")
        self.assertEqual(self.ask("/skip"), RM.t("en", "remote.skipped"))
        self.assertEqual(RM.take_choice(), "skip")
        self.assertEqual(self.ask("/run"), RM.t("en", "remote.starting"))
        self.assertEqual(RM.take_choice(), "start")
        self.assertIsNone(RM.take_choice())   # taken once
        self.assertEqual(self.ask("/later 7:30"), RM.t("en", "remote.later_busy"))
        self.assertEqual(self.started, [])

    def test_later(self):
        self.assertEqual(self.ask("/later"), RM.t("en", "remote.later_usage"))
        self.assertEqual(self.ask("/later 25:00"), RM.t("en", "remote.later_usage"))
        self.assertEqual(self.ask("/later 04:30"), RM.t("en", "remote.later_earlier", at="05:00"))
        self.assertEqual(self.ask("/later 730"),
                         "⏰ The run tomorrow starts at 07:30. /run starts it sooner, /cancel undoes it.")
        self.assertEqual(self.note("plan.json"), {"at": "07:30", "date": "2026-12-02"})
        self.assertIn("starts at 07:30 instead of 05:00", self.ask("/status"))
        self.running(started="05:00:00")
        self.assertEqual(self.ask("/later 08:00"), RM.t("en", "remote.already_running"))

    def test_later_than_windows_lets_the_run_live(self):
        # the run waits inside the 05:00 task, which Windows ends at 11:00
        self.assertIn("10:00 at the latest", self.ask("/later 10:30"))
        self.assertIsNone(self.note("plan.json"))
        self.assertIn("10:00", self.ask("/later 10:00"))
        self.assertEqual(self.note("plan.json")["at"], "10:00")
        self.running("later", day=DAY.isoformat())
        self.assertIn("!skip", self.remote().__class__(copy.deepcopy(DEFAULT_CONFIG), "zh", self.bot,
                                                       now=lambda: self.now, scheduled=lambda: "05:00",
                                                       prefix="!").handle("!later 11:30"))
        self.assertEqual(self.note("plan.json")["at"], "10:00")

    def test_run(self):
        RM.set_plan(DAY, skip=True)
        self.assertEqual(self.ask("/run"), RM.t("en", "remote.starting"))
        self.assertEqual(self.started, [True])
        # /run outweighs an earlier /skip, and the run it starts won't ask who's at the PC
        self.assertEqual(self.note("plan.json"), {"now": True, "date": "2026-12-01"})
        self.assertEqual(self.ask("/run", started=False), RM.t("en", "remote.start_failed"))
        self.assertIsNone(self.note("plan.json"))
        self.assertEqual(self.ask("/run", scheduled=None), RM.t("en", "remote.status_no_schedule"))
        self.running(started="05:00:00")
        self.assertEqual(self.ask("/run"), RM.t("en", "remote.already_running"))

    def test_shot(self):
        self.assertIsNone(self.ask("/shot"))
        self.assertEqual(self.bot.photos, [("shot.jpg", "🖥️ The PC at 23:00")])
        self.assertEqual(self.ask("/shot", shot=None), RM.t("en", "remote.shot_failed"))

    def test_old_notes_are_dropped(self):
        RM.set_plan(DAY - datetime.timedelta(days=3), skip=True)
        self.assertIsNone(RM.read_plan(DAY))
        self.assertIsNone(self.note("plan.json"))

    def test_a_dead_run_is_not_running(self):
        (self.dir / "running.json").write_text(json.dumps({"pid": 99999999}))
        self.assertTrue(self.ask("/status").startswith("💤"))

    def test_another_program_with_a_cut_off_runs_number_is_not_the_run(self):
        # the file a cut-off run leaves names a process number Windows gives out again
        (self.dir / "running.json").write_text(json.dumps({"pid": os.getppid(), "created": 1.0}))
        self.assertTrue(self.ask("/status").startswith("💤"))
        self.assertIn("Starting", self.ask("/run"))

    def test_a_note_says_when_its_process_began(self):
        info = RM.own_process()
        self.assertEqual(info["pid"], os.getpid())
        self.assertTrue(RM.pid_alive(info))
        self.assertFalse(RM.pid_alive(dict(info, created=info["created"] - 3600)))


class WaitTest(Folder):
    def wait_for(self, plan_changes=None):
        clock = {"now": at(5, 0)}
        waits = []

        def wait(seconds):
            waits.append(seconds)
            clock["now"] += datetime.timedelta(seconds=seconds)
            if plan_changes:
                plan_changes(clock["now"])
        result = RM.wait_for_plan(log=lambda m: None, now=lambda: clock["now"], wait=wait)
        return result, clock["now"], waits

    def test_nothing_planned(self):
        self.assertEqual(self.wait_for()[0], "go")

    def test_skip(self):
        RM.set_plan(DAY, skip=True)
        self.assertEqual(self.wait_for()[0], "skip")
        self.assertIsNone(RM.read_plan(DAY))

    def test_run_sent_before(self):
        RM.set_plan(DAY, now=True)
        self.assertEqual(self.wait_for()[:2], ("now", at(5, 0)))
        self.assertIsNone(RM.read_plan(DAY))

    def test_later(self):
        RM.set_plan(DAY, at="05:30")
        result, end, _ = self.wait_for()
        self.assertEqual((result, end), ("go", at(5, 30)))
        self.assertFalse((self.dir / "waiting.json").exists())

    def test_a_game_left_out_stays_out_when_the_run_is_asked_for(self):
        # /skip ba and then /run used to play Blue Archive all the same
        self.ask("/skip ba")
        self.ask("/run")
        self.assertEqual(RM.wait_for_plan(log=lambda m: None, now=lambda: self.now), "now")
        self.assertEqual(RM.skipped_games(), ["bluearchive"])
        self.assertIsNone(self.note("plan.json"))

    def test_a_game_left_out_stays_out_of_a_postponed_run(self):
        self.ask("/later 07:30")
        self.ask("/skip zzz")
        self.now = at(7, 30)
        self.assertEqual(RM.wait_for_plan(log=lambda m: None, now=lambda: self.now), "go")
        self.assertEqual(RM.skipped_games(), ["zzz"])

    def test_run_or_skip_sent_while_waiting(self):
        RM.set_plan(DAY, at="07:00")
        result, end, _ = self.wait_for(lambda now: now >= at(5, 10) and RM.clear_plan())
        self.assertEqual((result, end), ("go", at(5, 10)))          # /cancel
        RM.set_plan(DAY, at="07:00")
        result, end, _ = self.wait_for(lambda now: now >= at(5, 10) and RM.set_plan(DAY, now=True))
        self.assertEqual((result, end), ("now", at(5, 10)))         # /run
        RM.set_plan(DAY, at="07:00")
        result, end, _ = self.wait_for(lambda now: now >= at(5, 5) and RM.set_plan(DAY, skip=True))
        self.assertEqual((result, end), ("skip", at(5, 5)))

    def test_status_while_postponed(self):
        RM.set_plan(DAY, at="07:00")
        seen = []

        def look(now):
            r = RM.Remote({}, "en", None, now=lambda: now, scheduled=lambda: "05:00")
            seen.append(r.state()[0])
            RM.clear_plan()
        self.wait_for(look)
        self.assertEqual(seen, ["later"])


class BusyTest(Folder):
    def test_run_and_skip_reach_the_wait_for_a_free_pc(self):
        from gachashift import busy
        from tests.test_busy import Morning
        for choice in (busy.START, busy.SKIP):
            m = Morning(lambda now: ["fullscreen"])
            real_wait = m.wait

            def wait(seconds, m=m, real_wait=real_wait, choice=choice):
                real_wait(seconds)
                if m.now >= 60:
                    RM.write_json(RM.choice_file(), {"choice": choice})
                    self.assertTrue(RM.Remote({}, "en", None).state()[0] == "busy")
            m.wait = wait
            self.assertEqual(m.run()[0], choice)
        self.assertFalse((self.dir / "waiting.json").exists())


class RunAllTest(Folder):
    def test_skip_from_telegram(self):
        from gachashift import runner
        RM.set_plan(datetime.date.today(), skip=True)
        ran = []
        with mock.patch.object(runner, "run_games", lambda *a, **kw: ran.append(1) or ([], False)), \
                mock.patch("gachashift.busy.wait_for_free_pc", lambda *a: ran.append("busy")):
            result = runner.run_all(copy.deepcopy(DEFAULT_CONFIG), ask_first=True, send=False,
                                    allow_shutdown=False, log=lambda m: None)
        self.assertEqual((result, ran), ([], []))

    def test_run_from_telegram_asks_nobody(self):
        from gachashift import runner
        RM.set_plan(datetime.date.today(), now=True)
        ran = []
        with mock.patch.object(runner, "run_games", lambda *a, **kw: ran.append("games") or ([], False)), \
                mock.patch("gachashift.busy.wait_for_free_pc", lambda *a: ran.append("busy")), \
                mock.patch.multiple(runner, wait_for_unlock=lambda: True, save_last_results=lambda r: None,
                                    mark_new_tasks=lambda r: None, prune_screenshots=lambda: None):
            runner.run_all(copy.deepcopy(DEFAULT_CONFIG), ask_first=True, send=False,
                           allow_shutdown=False, log=lambda m: None)
        self.assertEqual(ran, ["games"])


class Update:
    def __init__(self, uid, chat, text):
        self.data = {"update_id": uid, "message": {"chat": {"id": chat}, "text": text}}


class ListenTest(Folder):
    def test_only_the_chat_in_general(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["telegram"].update(enabled=True, remote=True, bot_token="T", chat_id="111")
        bot = FakeBot()
        bot.skip_old = lambda: 7
        asked = []

        def updates(offset):
            asked.append(offset)
            return [Update(7, 222, "/stop").data, Update(8, 111, "hello").data, Update(9, 111, "/help").data]
        bot.updates = updates
        RM.listen(load=lambda: cfg, make_bot=lambda token, chat: bot, sleep=lambda s: None, rounds=2,
                  scheduled=lambda: "05:00")
        self.assertEqual(asked, [7, 10])
        self.assertEqual(len(bot.replies), 2)   # /help, once per round; the other chat ignored
        self.assertTrue(bot.replies[0].startswith("Gachashift commands"))
        self.assertIn("/later 07:30 · start today's run later", bot.replies[0])
        self.assertEqual(bot.menu, "en")   # Telegram's / menu, set once

    def test_a_refused_token_is_not_asked_about_without_a_pause(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["telegram"].update(enabled=True, remote=True, bot_token="T", chat_id="111")
        asked = []

        class Refused:
            ok, status_code = False, 401

            def json(self):
                return {"ok": False}

        def get(url, **kw):
            asked.append(url)
            return Refused()
        clock = {"now": 0.0}
        RM.listen(load=lambda: cfg, make_bot=lambda token, chat: RM.Bot(token, chat, get, lambda *a, **k: Refused()),
                  sleep=lambda s: None, rounds=50, clock=lambda: clock["now"])
        self.assertLessEqual(len(asked), 2)   # the look for old messages, one for new ones

    def test_a_lost_connection_keeps_the_token_out_of_the_log(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["telegram"].update(enabled=True, remote=True, bot_token="123456:SECRET", chat_id="111")

        def get(url, **kw):
            raise RM.requests.exceptions.ConnectionError(f"Max retries exceeded with url: {url}")
        lines = []
        with mock.patch("builtins.print", lambda *a, **k: lines.append(" ".join(map(str, a)))):
            RM.listen(load=lambda: cfg, make_bot=lambda token, chat: RM.Bot(token, chat, get),
                      sleep=lambda s: None, rounds=1)
        self.assertIn("Telegram unreachable (ConnectionError)", "\n".join(lines))
        self.assertNotIn("SECRET", "\n".join(lines))

    def test_settings_caught_half_saved_dont_end_it(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        loads = []

        def load():
            loads.append(1)
            if len(loads) == 1:
                raise json.JSONDecodeError("Expecting value", "", 0)
            return cfg
        RM.listen(load=load, sleep=lambda s: None, rounds=3)
        self.assertEqual(len(loads), 2)   # read again, and then ended by the switch being off

    def test_turned_off_ends_it(self):
        made = []
        RM.listen(load=lambda: copy.deepcopy(DEFAULT_CONFIG), make_bot=lambda *a: made.append(a),
                  sleep=lambda s: None, rounds=3)
        self.assertEqual(made, [])

    def test_one_listener(self):
        self.assertTrue(RM.claim(self.dir / "remote.pid"))
        (self.dir / "remote.pid").write_text(json.dumps({"pid": os.getppid()}))
        self.assertFalse(RM.claim(self.dir / "remote.pid"))


class DiscordTest(Folder):
    def message(self, mid, text, bot=False, attachments=()):
        return {"id": str(mid), "content": text, "author": {"bot": bot}, "attachments": list(attachments)}

    def discord(self, messages, telegram=False):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["discord"].update(enabled=True, remote=True, bot_token="D", channel_id="555")
        if telegram:
            cfg["telegram"].update(enabled=True, remote=True, bot_token="T", chat_id="111")
        bot = FakeBot()
        bot.skip_old = lambda: "100"
        asked = []

        def look(after):
            asked.append(after)
            return messages.pop(0) if messages else []
        bot.messages = look
        tg = FakeBot()
        tg.skip_old = lambda: 1
        tg_waits = []
        tg.updates = lambda offset, timeout=None: tg_waits.append(timeout) or []
        waits = []
        RM.listen(load=lambda: cfg, make_bot=lambda *a: tg, make_discord=lambda token, channel: bot,
                  sleep=waits.append, rounds=3, scheduled=lambda: "05:00")
        return bot, asked, waits, tg_waits

    def test_commands_in_the_channel(self):
        bot, asked, waits, _ = self.discord([
            [self.message(101, "!help"), self.message(102, "hello"), self.message(103, "/later 07:30"),
             self.message(104, "Gachashift commands", bot=True)],
            [self.message(105, "!status")],
        ])
        self.assertEqual(asked, ["100", "104", "105"])
        self.assertEqual(len(bot.replies), 3)
        self.assertTrue(bot.replies[0].startswith("Gachashift commands (start them with ! or /)"))
        self.assertIn("!later 07:30 · start today's run later", bot.replies[0])
        self.assertIn("07:30", bot.replies[1])
        self.assertEqual(waits, [RM.DISCORD_SECONDS] * 3)   # no Telegram request to wait on

    def test_empty_messages_mean_no_message_content_intent(self):
        bot, _, _, _ = self.discord([[self.message(101, ""), self.message(102, "")],
                                     [self.message(103, "")]])
        self.assertEqual(len(bot.replies), 1)   # said once, not for every message
        self.assertIn("Message Content Intent", bot.replies[0])
        bot, _, _, _ = self.discord([[self.message(101, "", attachments=[{"id": "1"}])]])
        self.assertEqual(bot.replies, [])       # a picture on its own isn't a sign

    def test_with_telegram_too(self):
        bot, asked, waits, tg_waits = self.discord([[self.message(101, "!help")]], telegram=True)
        self.assertEqual(len(bot.replies), 1)
        self.assertEqual(tg_waits, [RM.DISCORD_SECONDS] * 3)   # Telegram's wait is the pause
        self.assertEqual(waits, [])

    def test_unreachable_is_tried_again_later(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["discord"].update(enabled=True, remote=True, bot_token="D", channel_id="555")
        made, now = [], [0]

        def make(token, channel):
            made.append(now[0])
            raise RM.requests.exceptions.ConnectionError("offline")

        def sleep(seconds):
            now[0] += seconds
        RM.listen(load=lambda: cfg, make_discord=make, sleep=sleep, clock=lambda: now[0], rounds=20)
        self.assertEqual(made, [0, 60])   # once a minute, not every 5 seconds

    def test_bot_over_rest(self):
        got, posted = [], []

        class Answer:
            ok, status_code = True, 200

            def json(self):
                return [{"id": "9"}, {"id": "8"}]

        def get(url, **kw):
            got.append((url, kw["params"], kw["headers"]["Authorization"]))
            return Answer()
        bot = RM.DiscordBot("TOKEN", "555", get=get, post=lambda url, **kw: posted.append((url, kw)) or Answer())
        self.assertEqual([m["id"] for m in bot.messages("7")], ["8", "9"])   # oldest first
        self.assertEqual(got[0], ("https://discord.com/api/v10/channels/555/messages",
                                  {"limit": 50, "after": "7"}, "Bot TOKEN"))
        self.assertEqual(bot.skip_old(), "9")
        self.assertTrue(bot.reply("x" * 3000))
        self.assertEqual(len(posted[0][1]["json"]["content"]), 2000)
        Answer.status_code, Answer.ok = 403, False
        with self.assertRaises(ValueError):
            bot.messages()

    def test_discord_switch_covers_its_remote(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["discord"].update(remote=True, bot_token="D", channel_id="555")
        self.assertFalse(RM.discord_remote(cfg))
        cfg["discord"]["enabled"] = True
        self.assertTrue(RM.discord_remote(cfg))
        self.assertTrue(RM.remote_on(cfg))

    def test_secrets_left_out_of_a_bug_report(self):
        from gachashift import bugreport
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["discord"].update(bot_token="MTIzNDU2.abc.def", channel_id="555")
        self.assertEqual(bugreport.safe_settings(cfg)["discord"]["bot_token"], bugreport.REMOVED)
        self.assertNotIn("MTIzNDU2.abc.def", bugreport.redactor(cfg)("token MTIzNDU2.abc.def here"))


class FindChatTest(unittest.TestCase):
    def answer(self, body):
        return lambda url, params=None, timeout=None: mock.Mock(json=lambda: body)

    def test_newest_message(self):
        body = {"ok": True, "result": [
            {"update_id": 1, "message": {"chat": {"id": 111, "first_name": "Old"}, "text": "a"}},
            {"update_id": 2, "message": {"chat": {"id": 222, "first_name": "Lvin"}, "text": "hi"}}]}
        self.assertEqual(RM.find_chat_id("T", get=self.answer(body)), ("222", "Lvin"))

    def test_nothing_sent_yet(self):
        self.assertEqual(RM.find_chat_id("T", get=self.answer({"ok": True, "result": []})), (None, ""))

    def test_wrong_token(self):
        with self.assertRaises(ValueError):
            RM.find_chat_id("T", get=self.answer({"ok": False, "description": "Unauthorized"}))


class TextsTest(unittest.TestCase):
    def test_both_languages(self):
        from gachashift.i18n import REMOTE_STRINGS
        self.assertEqual(set(REMOTE_STRINGS["en"]), set(REMOTE_STRINGS["zh"]))
        for name, _ in RM.COMMANDS:
            self.assertIn(f"remote.cmd.{name}", REMOTE_STRINGS["en"])

    def test_menu(self):
        post = mock.Mock()
        RM.Bot("T", "1", post=post).set_commands("zh")
        commands = post.call_args.kwargs["json"]["commands"]
        self.assertEqual([c["command"] for c in commands], [n for n, _ in RM.COMMANDS])
        self.assertEqual(commands[0]["description"], "正在跑什么、下次几点跑、上次结果")

    def test_times(self):
        self.assertEqual(RM.parse_time("7:30"), (7, 30))
        self.assertEqual(RM.parse_time("0730"), (7, 30))
        self.assertIsNone(RM.parse_time("7.30"))
        self.assertEqual(RM.next_run("05:00", at(4, 0)), at(5, 0))
        self.assertEqual(RM.next_run("05:00", at(6, 0)), at(5, 0, DAY + datetime.timedelta(days=1)))
        self.assertIsNone(RM.next_run(None, at(6, 0)))


class StartAtLoginTest(unittest.TestCase):
    def test_the_command_works_from_any_folder(self):
        # 23 Dec: Windows starts it at login outside Gachashift's folder
        program, arguments = RM.listener_command()
        script = arguments.split('"')[1]
        self.assertTrue(os.path.isabs(script) and os.path.isfile(script))
        with tempfile.TemporaryDirectory() as elsewhere:
            done = subprocess.run([sys.executable, script, "run", "--help"], cwd=elsewhere,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("--listen", done.stdout)
        self.assertTrue(arguments.endswith("run --listen"))

    def refresh(self, value):
        winreg = mock.MagicMock()
        winreg.QueryValueEx.return_value = (value, 1)
        with mock.patch.dict(sys.modules, winreg=winreg), \
                mock.patch.object(RM, "set_autostart", return_value=True) as wrote:
            return RM.refresh_autostart(), wrote.call_count

    def test_an_old_start_is_put_right(self):
        self.assertEqual(self.refresh('"C:/py/pythonw.exe" -m gachashift --listen'), (True, 1))
        program, arguments = RM.listener_command()
        self.assertEqual(self.refresh(f'"{program}" {arguments}'), (False, 0))

    def test_a_reused_process_number_is_not_the_listener(self):
        now = psutil.Process().create_time()
        self.assertTrue(RM.pid_alive({"pid": os.getpid(), "created": now}))
        self.assertFalse(RM.pid_alive({"pid": os.getpid(), "created": now - 3600}))
        self.assertTrue(RM.pid_alive({"pid": os.getpid(), "started": "04:00:00"}))   # running.json
        self.assertFalse(RM.pid_alive(None))


if __name__ == "__main__":
    unittest.main()
