"""Endfield's second try: only the tasks the first run left unfinished, in a copy of the
player's MaaEnd config that MaaEnd runs by name (--autostart -i ... --quit-after-run)."""

import copy
import json
import os
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import endfield, maaend_tasks
from gachashift.games.base import Game
from gachashift.games.endfield import ALIASES, Endfield

INTERFACE = {"version": "v3.2.0", "task": [
    {"name": "StashBackpack", "entry": "StashBackpackEntry"},
    {"name": "SellProduct", "entry": "SellProductSchedule"},
    {"name": "SeizeDeliveryJobs", "entry": "SeizeDeliveryJobsCheckOngoingJob"},
    {"name": "DailyRewards", "entry": "DailyRewardStart"},
]}


def task(name, enabled=True):
    return {"enabled": enabled, "enabledByController": {"Win32-Front": enabled}, "id": name.lower(),
            "optionValues": {"x": {"type": "switch", "value": True}}, "taskName": name}


def mxu_config():
    tasks = [task("__MXU_PRETASK__LaunchGamePC"), task("StashBackpack"), task("SellProduct"),
             task("SeizeDeliveryJobs"), task("__MXU_SLEEP__", enabled=False), task("DailyRewards"),
             task("__MXU_KILLPROC__")]
    main = {"controllerName": "Win32-Front", "id": "main", "name": "Full daily", "resourceName": "官服",
            "schedulePolicies": [{"enabled": True, "id": "p", "times": [], "weekdays": [1]}],
            "tasks": tasks}
    other = {"id": "t2", "name": "test", "tasks": [task("SellProduct")]}
    return {"instances": [main, other], "settings": {"autoStartInstanceId": "main", "autoRunOnLaunch": True}}


def log_line(entry, message):
    return json.dumps({"entry": entry, "message": message, "task_id": 1})


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = os.path.join(self.tmp.name, "MaaEnd")
        os.makedirs(os.path.join(folder, "config"))
        with open(os.path.join(folder, "interface.json"), "w", encoding="utf-8") as f:
            json.dump(INTERFACE, f)
        self.config = os.path.join(folder, "config", "mxu-MaaEnd.json")
        text = "\ufeff" + json.dumps(mxu_config(), ensure_ascii=False, indent=2).replace("\n", "\r\n")
        with open(self.config, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        self.cfg = {"maaend_path": os.path.join(folder, "MaaEnd.exe"),
                    "log_dir": os.path.join(folder, "debug")}

    def read(self):
        with open(self.config, encoding="utf-8", newline="") as f:
            text = f.read()
        return text, json.loads(text.lstrip("\ufeff"))


def first_report():
    rep = R.GameReport("endfield")
    rep.add("LaunchGamePC", R.OK)
    rep.add("StashBackpackMain", R.OK)
    rep.add("AutoSellMain", R.OK)
    rep.add("SeizeDeliveryJobs", R.FAIL, "1/3")
    rep.add("DailyRewardStart", R.SKIPPED)
    rep.add("MXU_KILLPROC", R.SKIPPED)
    rep.note("note.stalled", minutes=15)
    rep.note("note.tool_updated_to", tool="MaaEnd", old="v3.1.0", new="v3.2.0")
    rep.failure_shots = [("SeizeDeliveryJobs", "C:/shots/delivery.png")]
    return rep


class UnfinishedTest(unittest.TestCase):
    def test_what_gets_redone(self):
        self.assertEqual(maaend_tasks.unfinished(first_report()), ["SeizeDeliveryJobs", "DailyRewardStart"])

    def test_nothing_left(self):
        rep = R.GameReport("endfield")
        rep.add("AutoSellMain", R.OK)
        rep.add("SeizeDeliveryJobs", R.NOTHING)  # MaaEnd found nothing to do
        self.assertEqual(maaend_tasks.unfinished(rep), [])


class WriteRedoTest(Files):
    def test_copy_with_only_the_unfinished_tasks(self):
        name = maaend_tasks.write_redo(self.cfg, ["SeizeDeliveryJobs"], ALIASES)
        self.assertEqual(name, "Gachashift 补做")
        text, data = self.read()
        self.assertTrue(text.startswith("\ufeff") and "\r\n" in text)       # MaaEnd's layout kept
        self.assertFalse(os.path.exists(self.config + ".gachashift-backup"))  # not a "Fix it"
        self.assertEqual(data["settings"], mxu_config()["settings"])          # what runs on launch
        self.assertEqual(data["instances"][:2], mxu_config()["instances"])    # the player's configs
        redo = data["instances"][2]
        self.assertEqual((redo["id"], redo["name"]), ("gachashift-redo", "Gachashift 补做"))
        on = [t["taskName"] for t in redo["tasks"] if t["enabled"]]
        self.assertEqual(on, ["__MXU_PRETASK__LaunchGamePC", "SeizeDeliveryJobs", "DailyRewards",
                              "__MXU_KILLPROC__"])
        for t in redo["tasks"]:
            self.assertEqual(t["enabledByController"]["Win32-Front"], t["enabled"])
            self.assertEqual(t["optionValues"], {"x": {"type": "switch", "value": True}})
        self.assertFalse(redo["schedulePolicies"][0]["enabled"])
        # and what the report then expects from the redo's log
        entries, _ = maaend_tasks.plan(self.cfg, ALIASES, maaend_tasks.REDO_NAME)
        self.assertEqual(entries, ["LaunchGamePC", "SeizeDeliveryJobs", "DailyRewardStart", "MXU_KILLPROC"])
        self.assertEqual(maaend_tasks.plan(self.cfg, ALIASES)[0][1:3], ["StashBackpackMain", "AutoSellMain"])

    def test_replaced_each_time(self):
        maaend_tasks.write_redo(self.cfg, ["SeizeDeliveryJobs"], ALIASES)
        maaend_tasks.write_redo(self.cfg, ["AutoSellMain"], ALIASES)
        _, data = self.read()
        redos = [i for i in data["instances"] if i["name"] == "Gachashift 补做"]
        self.assertEqual(len(redos), 1)
        on = [t["taskName"] for t in redos[0]["tasks"] if t["enabled"]]
        self.assertIn("SellProduct", on)
        self.assertNotIn("SeizeDeliveryJobs", on)

    def test_nothing_to_run(self):
        self.assertIsNone(maaend_tasks.write_redo(self.cfg, ["NotATask"], ALIASES))
        self.assertIsNone(maaend_tasks.write_redo({"maaend_path": ""}, ["SeizeDeliveryJobs"], ALIASES))
        _, data = self.read()
        self.assertEqual(len(data["instances"]), 2)


class MergeTest(unittest.TestCase):
    def redo_report(self, delivery=(R.OK, "2/3"), daily=R.OK):
        rep = R.GameReport("endfield")
        rep.add("LaunchGamePC", R.OK)
        rep.add("SeizeDeliveryJobs", *delivery)
        rep.add("DailyRewardStart", daily)
        rep.add("MXU_KILLPROC", R.OK)
        return rep

    def test_merge(self):
        first = first_report()
        merged = maaend_tasks.merge_redo(first, self.redo_report(), ["SeizeDeliveryJobs", "DailyRewardStart"])
        tasks = {t.key: t for t in merged.tasks}
        self.assertEqual((tasks["SeizeDeliveryJobs"].status, tasks["SeizeDeliveryJobs"].detail), (R.OK, "3/3"))
        self.assertTrue(tasks["SeizeDeliveryJobs"].redone)
        self.assertEqual(tasks["DailyRewardStart"].status, R.OK)
        self.assertFalse(tasks["AutoSellMain"].redone)
        self.assertEqual(tasks["MXU_KILLPROC"].status, R.SKIPPED)  # not one of the redone tasks
        notes = [k for k, _ in merged.notes]
        self.assertNotIn("note.stalled", notes)            # about the first run, which the redo fixed
        self.assertIn("note.tool_updated_to", notes)       # news stays
        self.assertIn(("note.redid", {"count": 2}), merged.notes)
        self.assertEqual(first.tasks[3].status, R.FAIL)    # the first report itself is untouched
        text = R.render_game(merged, "zh")
        self.assertIn("🔁", text)

    def test_report_lists_first_and_second_result(self):
        merged = maaend_tasks.merge_redo(first_report(), self.redo_report(delivery=(R.FAIL, "1/3")),
                                         ["SeizeDeliveryJobs", "DailyRewardStart"])
        en = R.render_game(merged, "en").split("\n")
        at = next(i for i, line in enumerate(en) if line.startswith("🔁 Redo"))
        self.assertEqual(en[at + 1:at + 3], [
            "  · Delivery jobs: ❌ Failed (1/3) → ❌ Failed (2/3)",
            "  · Daily rewards: ⚠️ Not run → ✅ Done",
        ])
        zh = R.render_game(merged, "zh")
        self.assertIn("：❌失败 (1/3) → ❌失败 (2/3)", zh)

    def test_old_report_without_first_results(self):
        # a report saved before the first result was kept: just the sentence
        merged = maaend_tasks.merge_redo(first_report(), self.redo_report(), ["SeizeDeliveryJobs"])
        for task in merged.tasks:
            task.first = ""
        self.assertNotIn("  · ", R.render_game(merged, "en"))

    def test_deliveries_add_up_but_a_failure_stays(self):
        merged = maaend_tasks.merge_redo(first_report(), self.redo_report(delivery=(R.FAIL, "0/3")),
                                         ["SeizeDeliveryJobs"])
        task = next(t for t in merged.tasks if t.key == "SeizeDeliveryJobs")
        self.assertEqual((task.status, task.detail), (R.FAIL, "1/3"))

    def test_redo_never_got_there(self):
        redo = R.GameReport("endfield")
        redo.add("LaunchGamePC", R.FAIL)
        redo.add("SeizeDeliveryJobs", R.SKIPPED)
        merged = maaend_tasks.merge_redo(first_report(), redo, ["SeizeDeliveryJobs"])
        task = next(t for t in merged.tasks if t.key == "SeizeDeliveryJobs")
        self.assertEqual((task.status, task.redone), (R.FAIL, False))
        self.assertIn(("note.redo_none", {}), merged.notes)

    def test_kept_pictures(self):
        first = first_report()
        fixed = maaend_tasks.merge_redo(first, self.redo_report(), ["SeizeDeliveryJobs", "DailyRewardStart"])
        self.assertEqual(endfield.kept_shots(first, fixed, []), [])
        still = maaend_tasks.merge_redo(first, self.redo_report(delivery=(R.FAIL, "")), ["SeizeDeliveryJobs"])
        self.assertEqual(endfield.kept_shots(first, still, []), first.failure_shots)
        self.assertEqual(endfield.kept_shots(first, still, [("SeizeDeliveryJobs", "new.png")]),
                         [("SeizeDeliveryJobs", "new.png")])


class RunTest(Files):
    def run_redo(self, first, log=""):
        calls = []
        game = Endfield(self.cfg)
        game.redo_from = first
        with mock.patch.multiple(endfield, pause=lambda s: None, process_running=lambda n: False,
                                 kill=lambda names: None, kill_processes=lambda p: None,
                                 gryphlink_processes=lambda: [], read_since=lambda *a: log,
                                 archive_log=lambda d: None, written_since=lambda *a: True,
                                 updaters_in=lambda folder: [], wait_for_updaters=lambda folder: None), \
                mock.patch.object(endfield.subprocess, "Popen", lambda args, **k: calls.append(args)), \
                mock.patch.object(endfield.time, "sleep", lambda s: None), \
                mock.patch.object(Game, "capture", lambda self, *a: None):
            rep = game.run()
        return rep, calls, game

    def test_runs_maaend_on_the_copy(self):
        log = "\n".join([
            json.dumps({"task": "LaunchGamePC", "message": "Pretask succeeded"}),
            log_line("SeizeDeliveryJobsCheckOngoingJob", "Checking aspect ratio before task execution"),
            *[json.dumps({"message": "item quantity added from recognition", "item_id": "item_spaceship_credit"})] * 2,
            log_line("DailyRewardStart", "Checking aspect ratio before task execution"),
        ])
        rep, calls, game = self.run_redo(first_report(), log)
        self.assertEqual(calls, [[self.cfg["maaend_path"], "--autostart", "-i", "Gachashift 补做",
                                  "--quit-after-run"]])
        tasks = {t.key: t for t in rep.tasks}
        self.assertEqual((tasks["SeizeDeliveryJobs"].status, tasks["SeizeDeliveryJobs"].detail), (R.OK, "3/3"))
        self.assertEqual(tasks["DailyRewardStart"].status, R.OK)
        self.assertEqual(game.failure_shots, [])

    def test_maaend_opens_on_the_players_config_again(self):
        with open(self.config, encoding="utf-8-sig") as f:
            data = json.load(f)
        data["lastActiveInstanceId"] = "main"
        with open(self.config, "w", encoding="utf-8") as f:
            json.dump(data, f)
        real_popen = []

        def maaend_runs(args):
            # MaaEnd makes the config it ran the last used one as it exits
            real_popen.append(args)
            with open(self.config, encoding="utf-8") as f:
                d = json.load(f)
            d["lastActiveInstanceId"] = "gachashift-redo"
            with open(self.config, "w", encoding="utf-8") as f:
                json.dump(d, f)
        game = Endfield(self.cfg)
        game.redo_from = first_report()
        with mock.patch.multiple(endfield, pause=lambda s: None, process_running=lambda n: False,
                                 kill=lambda names: None, kill_processes=lambda p: None,
                                 gryphlink_processes=lambda: [], read_since=lambda *a: "",
                                 archive_log=lambda d: None, written_since=lambda *a: True,
                                 updaters_in=lambda folder: [], wait_for_updaters=lambda folder: None), \
                mock.patch.object(endfield.subprocess, "Popen", lambda args, **k: maaend_runs(args)), \
                mock.patch.object(endfield.time, "sleep", lambda s: None), \
                mock.patch.object(Game, "capture", lambda self, *a: None):
            game.run()
        self.assertEqual(len(real_popen), 1)
        self.assertEqual(self.read()[1]["lastActiveInstanceId"], "main")

    def test_no_copy_no_run(self):
        os.remove(self.config)
        rep, calls, game = self.run_redo(first_report())
        self.assertEqual(calls, [])
        self.assertIn(("note.redo_none", {}), rep.notes)
        self.assertEqual(game.failure_shots, first_report().failure_shots)


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(DEFAULT_CONFIG)
        self.cfg["games"]["endfield"].update({"enabled": True, "days": list(range(7))})

    def test_second_try_choice(self):
        endfield_cfg = self.cfg["games"]["endfield"]
        self.assertEqual(runner.second_try(Endfield, endfield_cfg, first_report()), "note.redid")
        ok = R.GameReport("endfield")
        ok.add("AutoSellMain", R.OK)
        self.assertIsNone(runner.second_try(Endfield, endfield_cfg, ok))
        # redo off: back to the retry switch, off for Endfield
        self.assertIsNone(runner.second_try(Endfield, dict(endfield_cfg, redo_failed=False), first_report()))
        nothing = R.GameReport("endfield")
        nothing.add("AutoSellMain", R.FAIL)
        self.assertEqual(runner.second_try(Endfield, dict(endfield_cfg, redo_failed=False, retry=True), nothing),
                         "note.retried")

    def test_run_games(self):
        seen, removed = [], []

        class Fake(Endfield):
            def missing_settings(self):
                return []

            def run(self):
                seen.append(self.redo_from)
                if self.redo_from is None:
                    rep = first_report()
                    self.shot = "C:/shots/end.png"  # run_game copies these onto the report
                    self.failure_shots = list(rep.failure_shots)
                    return rep
                merged = maaend_tasks.merge_redo(self.redo_from, R.GameReport("endfield"), ["SeizeDeliveryJobs"])
                self.failure_shots = list(self.redo_from.failure_shots)
                return merged
        logs = []
        with mock.patch.object(runner, "ordered", lambda cfg: [Fake]), \
                mock.patch.object(runner, "remove_file", removed.append), \
                mock.patch.object(Game, "missing_settings", lambda self: []):
            reports, stopped = runner.run_games(self.cfg, None, "en", {"mute": False}, logs.append)
        self.assertFalse(stopped)
        self.assertEqual(len(seen), 2)
        self.assertIsNone(seen[0])
        self.assertEqual([t.key for t in seen[1].tasks][3], "SeizeDeliveryJobs")
        self.assertEqual(len(reports), 1)
        self.assertIn(("note.redo_none", {}), reports[0].notes)
        self.assertNotIn("note.retried", [k for k, _ in reports[0].notes])
        self.assertIn("C:/shots/end.png", removed)                 # the first run's end screen
        self.assertNotIn("C:/shots/delivery.png", removed)         # still needed
        self.assertTrue(any("running just those again" in line for line in logs))


if __name__ == "__main__":
    unittest.main()
