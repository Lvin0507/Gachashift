"""Two failures that came back every morning in December 2026, and what the report says
about them now.

Endfield: MaaEnd took a delivery job for a recipient only ziplines lead to (裴令容), picked up
the cargo and found no way there. A job taken that way can't be handed on, so the hand-in task
failed too, on every run until the job ran out, and each day's redo failed the same way.

Genshin: BetterGI's commission script has no route for one commission (冒险家测验·起飞方式), so
the day ended at 3/4 and the reward wasn't claimed, without the report saying which one."""

import json
import os
import pathlib
import tempfile
import unittest

from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import endfield, maaend_tasks
from gachashift.games.endfield import Endfield, parse_endfield_log
from gachashift.games.genshin import commissions_left, parse_bgi_log

LOGS = pathlib.Path(__file__).parent / "logs"
START = "Checking aspect ratio before task execution"
ZIPLINE = "note.endfield_zipline"
PEI = "deliver_target_map02_lv005_02"


def log(name):
    return (LOGS / name).read_text(encoding="utf-8")


def tasks(rep):
    return {t.key: (t.status, t.detail) for t in rep.tasks}


def note(rep, key):
    return next((params for k, params in rep.notes if k == key), None)


def lines(*records):
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in records)


def resolved(name, destination, zipline):
    return {"component": "AutoDeliveryResolveDestinationAction", "destination": destination,
            "matchedDestination": name, "zip": zipline, "message": "resolved delivery job destination"}


class EndfieldLogTest(unittest.TestCase):
    def parse(self, name):
        return parse_endfield_log(log(name), R.GameReport("endfield"))

    def test_both_tasks_blocked(self):
        # 23 Dec: the job was taken a day earlier; the hand-in task (twice in the config) gave
        # up on it, then the job-taking task went for it and found no way
        rep = self.parse("maaend_2026-12-23.log")
        self.assertEqual(tasks(rep)["DeliveryJobsMain"], (R.FAIL, "2/2 runs"))
        self.assertEqual(tasks(rep)["SeizeDeliveryJobs"], (R.FAIL, "0/3"))
        self.assertEqual(note(rep, ZIPLINE), {"dest": PEI, "who_zh": "裴令容", "who_en": "裴令容"})

    def test_the_day_the_job_is_taken(self):
        # 22 Dec: nothing in the way of the hand-in, then the job for her was taken
        rep = self.parse("maaend_2026-12-22.log")
        self.assertEqual(tasks(rep)["DeliveryJobsMain"][0], R.OK)
        self.assertEqual(tasks(rep)["SeizeDeliveryJobs"], (R.FAIL, "0/3"))
        self.assertEqual(note(rep, ZIPLINE)["who_zh"], "裴令容")

    def test_named_after_the_one_that_failed(self):
        # 13 Dec: two deliveries on foot arrived, the third was hers
        rep = self.parse("maaend_2026-12-13.log")
        self.assertEqual(tasks(rep)["SeizeDeliveryJobs"], (R.FAIL, "2/3"))
        self.assertEqual(note(rep, ZIPLINE)["who_zh"], "裴令容")

    def test_another_failure_is_not_blamed_on_ziplines(self):
        seize = "SeizeDeliveryJobsCheckOngoingJob"
        credit = {"message": "item quantity added from recognition", "item_id": "item_spaceship_credit"}
        on_foot = parse_endfield_log(lines(
            {"task": "LaunchGamePC", "message": "Pretask succeeded"},
            {"entry": seize, "message": START},
            resolved("赵昭", "deliver_target_map02_lv005_01", False),
            {"entry": seize, "message": "Task failed"},
        ), R.GameReport("endfield"))
        self.assertEqual(tasks(on_foot)["SeizeDeliveryJobs"][0], R.FAIL)
        self.assertIsNone(note(on_foot, ZIPLINE))
        # a delivery by zipline that arrived, then the task failed taking the next job
        arrived = parse_endfield_log(lines(
            {"task": "LaunchGamePC", "message": "Pretask succeeded"},
            {"entry": seize, "message": START},
            resolved("裴令容", PEI, True), credit,
            {"entry": seize, "message": "Task failed"},
        ), R.GameReport("endfield"))
        self.assertEqual(tasks(arrived)["SeizeDeliveryJobs"], (R.FAIL, "1/3"))
        self.assertIsNone(note(arrived, ZIPLINE))
        # and one a later task has nothing to do with
        later = parse_endfield_log(lines(
            {"task": "LaunchGamePC", "message": "Pretask succeeded"},
            {"entry": seize, "message": START},
            resolved("裴令容", PEI, True), credit, credit, credit,
            {"entry": "VisitFriendsMain", "message": START},
            {"entry": "VisitFriendsMain", "message": "Task failed"},
        ), R.GameReport("endfield"))
        self.assertEqual(tasks(later)["SeizeDeliveryJobs"], (R.OK, "3/3"))
        self.assertIsNone(note(later, ZIPLINE))

    def test_only_the_hand_in_task(self):
        # the job-taking task turned off: the log has the destination but no name
        rep = parse_endfield_log(lines(
            {"task": "LaunchGamePC", "message": "Pretask succeeded"},
            {"entry": "DeliveryJobsMain", "message": START},
            {"level": "error", "component": "AutoDeliveryResolveDestinationAction", "destination": PEI,
             "message": "delivery destination is zipline-only but navigation is configured to walk"},
            {"entry": "DeliveryJobsMain", "message": "Task failed, showing feedback hint"},
        ), R.GameReport("endfield"))
        self.assertEqual(note(rep, ZIPLINE), {"dest": PEI, "who_zh": PEI, "who_en": PEI})


class RecipientNameTest(unittest.TestCase):
    def test_names_from_maaends_own_list(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "data", "AutoDelivery"))
            with open(os.path.join(folder, "data", "AutoDelivery", "catalog.json"), "w", encoding="utf-8") as f:
                json.dump({"destinations": [
                    {"id": "deliver_target_map02_lv005_01", "name": {"zh_cn": "赵昭", "en_us": "Zhao Zhao"}},
                    {"id": PEI, "name": {"zh_cn": "裴令容", "en_us": "Pei Lingrong"}, "zipline_only": True},
                ]}, f, ensure_ascii=False)
            self.assertEqual(maaend_tasks.recipient_names(folder, PEI), {"zh": "裴令容", "en": "Pei Lingrong"})
            self.assertEqual(maaend_tasks.recipient_names(folder, "somewhere_new"), {})
            rep = R.GameReport("endfield")
            rep.note(ZIPLINE, dest=PEI, who_zh=PEI, who_en=PEI)
            endfield.name_recipient(rep, folder)
            self.assertEqual(note(rep, ZIPLINE), {"dest": PEI, "who_zh": "裴令容", "who_en": "Pei Lingrong"})

    def test_no_list_keeps_what_the_log_had(self):
        with tempfile.TemporaryDirectory() as folder:
            rep = R.GameReport("endfield")
            rep.note(ZIPLINE, dest=PEI, who_zh="裴令容", who_en="裴令容")
            endfield.name_recipient(rep, folder)
            self.assertEqual(note(rep, ZIPLINE)["who_en"], "裴令容")


class EndfieldReportTest(unittest.TestCase):
    def stuck(self):
        rep = parse_endfield_log(log("maaend_2026-12-23.log"), R.GameReport("endfield"))
        note(rep, ZIPLINE)["who_en"] = "Pei Lingrong"
        return rep

    def test_needs_you_says_it_once_with_what_to_do(self):
        zh = R.actions(self.stuck(), "zh")
        self.assertEqual(len(zh), 1)
        self.assertTrue(zh[0].startswith("终末地：给 裴令容 的那单送货卡住了，那里只有滑索到得了。请进游戏手动把货送到"))
        self.assertIn("取消勾选这个收货点", zh[0])
        en = R.actions(self.stuck(), "en")
        self.assertEqual(len(en), 1)
        self.assertTrue(en[0].startswith("Arknights: Endfield: the delivery for Pei Lingrong is stuck"))

    def test_other_failures_keep_their_own_line(self):
        rep = self.stuck()
        rep.add("GiftOperatorMain", R.FAIL)
        self.assertEqual(R.actions(rep, "zh")[1], "终末地：赠送礼物失败")

    def test_the_game_section_explains_it(self):
        self.assertIn("🚡 有一单送货卡住了：收货人 裴令容 站的地方只有滑索到得了", R.render_game(self.stuck(), "zh"))
        self.assertIn("only ziplines lead to where Pei Lingrong stands", R.render_game(self.stuck(), "en"))
        # the short report sent to the phone has it too
        self.assertIn("🚡", R.render_compact(self.stuck(), "zh"))

    def test_every_language_has_the_texts(self):
        from gachashift.i18n import STRINGS
        for key in (ZIPLINE, "action.endfield_zipline", "note.bgi_commission_unsupported",
                    "note.bgi_commission_gave_up"):
            for lang in ("en", "zh"):
                self.assertIn(key, STRINGS[lang], (key, lang))


class EndfieldRedoTest(unittest.TestCase):
    def stuck(self):
        return parse_endfield_log(log("maaend_2026-12-23.log"), R.GameReport("endfield"))

    def test_the_delivery_tasks_are_not_run_again(self):
        rep = self.stuck()
        self.assertEqual([k for k in maaend_tasks.unfinished(rep) if k in endfield.DELIVERY_TASKS],
                         ["DeliveryJobsMain", "SeizeDeliveryJobs"])
        self.assertEqual([k for k in Endfield.redo_unfinished(rep) if k in endfield.DELIVERY_TASKS], [])

    def test_nothing_else_left_means_no_second_run(self):
        rep = R.GameReport("endfield")
        rep.add("LaunchGamePC", R.OK)
        rep.add("DeliveryJobsMain", R.FAIL)
        rep.add("SeizeDeliveryJobs", R.FAIL, "0/3")
        rep.add("DailyRewardStart", R.OK)
        cfg = dict(DEFAULT_CONFIG["games"]["endfield"])
        self.assertEqual(runner.second_try(Endfield, cfg, rep), "note.redid")   # an ordinary failure
        rep.note(ZIPLINE, dest=PEI, who_zh="裴令容", who_en="Pei Lingrong")
        self.assertIsNone(runner.second_try(Endfield, cfg, rep))

    def test_other_tasks_are_still_redone_and_the_note_stays(self):
        first = self.stuck()
        first.add("GiftOperatorMain", R.FAIL)
        entries = Endfield.redo_unfinished(first)
        self.assertIn("GiftOperatorMain", entries)
        redo = R.GameReport("endfield")
        redo.add("LaunchGamePC", R.OK)
        redo.add("GiftOperatorMain", R.OK)
        merged = maaend_tasks.merge_redo(first, redo, entries)
        self.assertEqual(tasks(merged)["GiftOperatorMain"][0], R.OK)
        self.assertEqual(tasks(merged)["SeizeDeliveryJobs"], (R.FAIL, "0/3"))
        self.assertEqual(note(merged, ZIPLINE)["who_zh"], "裴令容")
        self.assertEqual([k for k, _ in merged.notes].count(ZIPLINE), 1)

    def test_a_redo_that_says_it_again_says_it_once(self):
        first = self.stuck()
        merged = maaend_tasks.merge_redo(first, self.stuck(), ["DeliveryJobsMain", "SeizeDeliveryJobs"])
        self.assertEqual([k for k, _ in merged.notes].count(ZIPLINE), 1)


class GenshinTest(unittest.TestCase):
    def parse(self, name):
        return parse_bgi_log(log(name), R.GameReport("genshin"), 10, "exited")

    def test_unsupported_commission_is_named(self):
        # 23 Dec: 冒险家测验·起飞方式, read as "冒险家测验·" and listed as 未支持; never started
        rep = self.parse("bettergi_2026-12-23_unsupported.log")
        self.assertEqual(tasks(rep)["commissions"], (R.PARTIAL, "3/4"))
        self.assertEqual(tasks(rep)["daily_reward"][0], R.FAIL)
        self.assertEqual(note(rep, "note.bgi_commission_unsupported"),
                         {"name": "冒险家测验·（摘星崖）", "only": True})
        self.assertIsNone(note(rep, "note.bgi_commission_gave_up"))
        zh = R.render_compact(rep, "zh")
        self.assertIn("ℹ️ 没做的委托：冒险家测验·（摘星崖）。BetterGI 的委托脚本不支持这个委托", zh)
        self.assertIn("Commission not done: 冒险家测验·（摘星崖）", R.render_compact(rep, "en"))
        self.assertIn("今天的每日委托奖励自动领不到。想领的话，手动做完这一条再去凯瑟琳那里领", zh)

    def test_what_the_script_cant_do_is_not_asked_of_the_player(self):
        # the same commission most mornings: explained in the game's notes, not under "Needs you"
        rep = self.parse("bettergi_2026-12-23_unsupported.log")
        self.assertEqual(R.actions(rep, "zh"), [])
        self.assertEqual(R.outcome(rep), "warn")   # the game's section still shows, with the note
        text = R.render_all([rep], "zh", compact=True)
        self.assertTrue(text.startswith("✅ 今天没有需要你处理的事"), text[:80])
        self.assertIn("每日委托奖励：❌失败 (未领取)", text)

    def test_a_commission_that_failed_is_still_asked(self):
        # 2/4: the script gave up on two it does have a route for
        rep = self.parse("bettergi_2026-11-28_no_domain.log")
        self.assertTrue(any("每日委托奖励没领到" in line for line in R.actions(rep, "zh")))
        # one it can't do next to one it gave up on: the reward is still worth a look
        text = "\n".join([
            "委托 1 | 邪恶的扩张 | 已完成 | Basic | - | - | 坐标: -",
            "委托 2 | 圆滚滚的易爆品 | 已完成 | Basic | - | - | 坐标: -",
            "委托 3 | 攀高危险 | 未完成 | Basic | 蒙德 | 奔狼领 | 坐标: (-1, 2)",
            "委托 4 | 冒险家测验· | 未完成 | 未支持 | 蒙德 | 摘星崖 | 坐标: (-1516, 2325)",
            '委托 "攀高危险" 共 2 次尝试后仍未完成，跳过该委托',
            '检查每日奖励结果："未领取"，请手动检查！',
            "一条龙和配置组任务结束",
        ])
        mixed = parse_bgi_log(text, R.GameReport("genshin"), 10, "exited")
        self.assertEqual(tasks(mixed)["commissions"], (R.PARTIAL, "2/4"))
        self.assertEqual(note(mixed, "note.bgi_commission_unsupported")["only"], False)
        self.assertIn("每日委托奖励没领到", R.actions(mixed, "zh")[0])

    def test_an_unread_commission_is_not_taken_for_one_it_cant_do(self):
        # 3 listed as done or unsupported, but only 2 of 4 counted: something else is missing
        text = "\n".join([
            "委托 1 | 邪恶的扩张 | 已完成 | Basic | - | - | 坐标: -",
            "委托 2 | 圆滚滚的易爆品 | 已完成 | Basic | - | - | 坐标: -",
            "委托 3 | 攀高危险 | 未完成 | Basic | 蒙德 | 奔狼领 | 坐标: (-1, 2)",
            "委托 4 | 冒险家测验· | 未完成 | 未支持 | 蒙德 | 摘星崖 | 坐标: (-1516, 2325)",
            '检查每日奖励结果："未领取"，请手动检查！',
        ])
        rep = parse_bgi_log(text, R.GameReport("genshin"), 10, "exited")
        self.assertEqual(note(rep, "note.bgi_commission_unsupported")["only"], False)
        self.assertIn("每日委托奖励没领到", R.actions(rep, "zh")[0])

    def test_an_older_misread_one(self):
        self.assertEqual(commissions_left(log("bettergi_2026-11-27_mondstadt.log")),
                         [("鸿子习惯：（清泉镇）", "unsupported")])

    def test_commissions_it_gave_up_on(self):
        rep = self.parse("bettergi_2026-11-28_no_domain.log")
        self.assertEqual(tasks(rep)["commissions"], (R.PARTIAL, "2/4"))
        gave_up = [params for key, params in rep.notes if key == "note.bgi_commission_gave_up"]
        self.assertEqual(gave_up, [{"name": "攀高危险（苍风高地）", "tries": "2"},
                                   {"name": "冒险家测验作战方式（摘星崖）", "tries": "2"}])
        self.assertIn("没做的委托：攀高危险（苍风高地）。BetterGI 的委托脚本试了 2 次都没完成",
                      R.render_game(rep, "zh"))

    def test_nothing_said_when_all_four_are_done(self):
        for name in ("bettergi_2026-11-13.log", "bettergi_2026-11-27.log", "bettergi_2026-12-01_letter.log"):
            with self.subTest(name):
                rep = self.parse(name)
                self.assertEqual(tasks(rep)["commissions"][0], R.OK)
                self.assertIsNone(note(rep, "note.bgi_commission_unsupported"))
                self.assertIsNone(note(rep, "note.bgi_commission_gave_up"))

    def test_old_logs_without_the_list(self):
        # 14 Nov: an older script that logged neither the list nor a give-up line
        self.assertEqual(commissions_left(log("bettergi_2026-11-14.log")), [])


if __name__ == "__main__":
    unittest.main()
