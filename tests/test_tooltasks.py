"""What each tool will run, read from its own settings file (tooltasks): files shaped like
the real ones, and shapes it doesn't know."""

import json
import os
import pathlib
import tempfile
import unittest

from gachashift import tooltasks


def write(path, data):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8",
                    newline="")   # as given: on Windows "\r\n" would be written as "\r\r\n"
    return str(path)


class ToolTasksTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        tooltasks._backed_up.clear()
        tooltasks._read.clear()

    def at(self, *parts):
        return os.path.join(self.root, *parts)

    def test_maaend(self):
        write(self.at("MaaEnd", "interface.json"), {"task": [
            {"name": "DailyRewards", "entry": "DailyRewardStart"},
            {"name": "VisitFriends", "entry": "VisitFriendsMain"},
            # a task shown under another task's label, like MaaEnd's SellProduct
            {"name": "SellProduct", "entry": "OutpostTradingSchedule", "label": "$task.OutpostTrading.label"}]})
        write(self.at("MaaEnd", "locales", "interface", "zh_cn.json"),
              {"task.DailyRewards.label": "🎁 日常奖励领取", "task.VisitFriends.label": "拜访好友",
               "task.OutpostTrading.label": "🛒据点交易"})
        write(self.at("MaaEnd", "locales", "interface", "en_us.json"), {"task.DailyRewards.label": "Daily rewards"})
        write(self.at("MaaEnd", "config", "mxu-MaaEnd.json"), {
            "settings": {"autoStartInstanceId": "a"}, "instances": [{"id": "a", "name": "日常", "tasks": [
                {"taskName": "VisitFriends", "enabled": False}, {"taskName": "DailyRewards", "enabled": True},
                {"taskName": "SellProduct", "enabled": True}, {"taskName": "__MXU_KILLPROC__", "enabled": True}]}]})
        cfg = {"maaend_path": self.at("MaaEnd", "MaaEnd.exe")}
        self.assertEqual(tooltasks.tasks("endfield", cfg, "zh")["tasks"], [("拜访好友", False), ("日常奖励领取", True), ("据点交易", True)])
        self.assertEqual(tooltasks.tasks("endfield", cfg, "en")["tasks"][1], ("Daily rewards", True))

    def test_maa(self):
        write(self.at("MAA", "config", "gui.new.json"), {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": [{"$type": "StartUpTask", "Name": "开始唤醒", "IsEnable": True, "TaskType": "StartUp"},
                          {"$type": "RecruitTask", "Name": "自动公招", "IsEnable": False, "TaskType": "Recruit"},
                          # MAA leaves the name empty until the user renames the task
                          {"$type": "FightTask", "Name": "", "IsEnable": True, "TaskType": "Fight"}]}}})
        found = tooltasks.tasks("arknights", {"maa_path": self.at("MAA", "MAA.exe")}, "zh")
        self.assertEqual(found["tasks"], [("开始唤醒", True), ("自动公招", False), ("理智作战", True)])
        self.assertTrue(found["file"].endswith("gui.new.json"))

    def test_okww(self):
        log = self.at("ok-ww", "data", "apps", "ok-ww", "working", "logs", "ok-ww.log")
        write(log, "")
        write(self.at("ok-ww", "data", "apps", "ok-ww", "working", "configs", "DailyTask.json"), {
            "Which to Farm": "Tacet Suppression", "Which Tacet Suppression to Farm": 1,
            "Farm Nightmare Nest for Daily Echo": True, "Use Echo Box for Daily Echo": False,
            "Additional Tasks to Run After Daily Task": ["Check Weekly Garden"]})
        cfg = {"log_path": log, "task": "DailyTask"}
        self.assertEqual(tooltasks.tasks("wuthering", cfg, "zh")["tasks"], [
            ("清体力: 无音区", True), ("刷梦魇巢穴拿每日声骸", True), ("用声骸箱补每日", False),
            ("检查每周乐园", True), ("刷完所有梦魇巢穴", False), ("弃置声骸超过 1000 就融合", False),
            ("传送刷 4C 声骸", False)])
        self.assertEqual(tooltasks.tasks("wuthering", dict(cfg, task="GardenTask"), "en")["tasks"],
                         [("Weekly garden", True)])

    def test_baas(self):
        write(self.at("BAAS", "config", "1", "config.json"), {"autostart": True, "name": "JP"})
        write(self.at("BAAS", "config", "1", "event.json"), [
            {"event_name": "咖啡厅", "func_name": "cafe_reward", "enabled": True, "next_tick": 1},
            {"event_name": "无限制决战", "func_name": "joint_firing_drill", "enabled": False, "next_tick": 2}])
        found = tooltasks.tasks("bluearchive", {"baas_dir": self.at("BAAS")}, "zh")
        self.assertEqual(found["tasks"], [("咖啡厅", True), ("无限制决战", False)])

    def test_onedragon(self):
        write(self.at("OD", "config", "one_dragon.yml"),
              "instance_list:\r\n- idx: 1\r\n  name: '01'\r\n  active: true\r\n  active_in_od: false\r\n"
              "- idx: 2\r\n  name: '02'\r\n  active: false\r\n  active_in_od: true\r\n")
        write(self.at("OD", "config", "02", "one_dragon", "_group.yml"),
              "app_list:\r\n- app_id: redemption_code\r\n  enabled: true\r\n- app_id: city_fund\r\n  enabled: false\r\n"
              "- app_id: lost_void\r\n  enabled: true\r\n")
        # some apps sit one folder deeper
        write(self.at("OD", "src", "zzz_od", "application", "hollow_zero", "lost_void", "lost_void_const.py"),
              'APP_ID = "lost_void"\nAPP_NAME = "迷失之地"\n')
        write(self.at("OD", "src", "zzz_od", "application", "city_fund", "city_fund_const.py"),
              "APP_ID = 'city_fund'\nAPP_NAME = '丽都城募'\n")
        found = tooltasks.tasks("zzz", {"od_dir": self.at("OD")}, "zh")
        self.assertEqual(found["tasks"], [("redemption_code", True), ("丽都城募", False), ("迷失之地", True)])
        self.assertIn(os.path.join("02", "one_dragon"), found["file"])

    def test_march7th(self):
        write(self.at("M7", "userdata", "config.yaml"),
              "check_update: true\npower_enable: true # 清体力\ndaily_enable: true\ndaily_memory_one_enable: true\n"
              "fight_enable: false # 锄大地\nweekly_divergent_enable: True\n")
        found = tooltasks.tasks("starrail", {"m7_path": self.at("M7", "March7th Assistant.exe")}, "zh")
        self.assertEqual(found["tasks"], [("清体力", True), ("每日实训", True), ("锄大地", False), ("差分宇宙", True)])

    def test_bettergi(self):
        write(self.at("BGI", "User", "config.json"), {})
        write(self.at("BGI", "User", "OneDragon", "默认配置.json"), {
            "TaskDefinitions": {"a": "领取邮件", "b": "自动秘境"}, "TaskEnabledList": {"a": True, "b": False}})
        found = tooltasks.tasks("genshin", {"bgi_path": self.at("BGI", "BetterGI.exe")}, "zh")
        self.assertEqual(found["tasks"], [("领取邮件", True), ("自动秘境", False)])

    def test_a_list_is_read_again_only_when_its_file_changed(self):
        path = write(self.at("M7", "userdata", "config.yaml"), "power_enable: true\n")
        cfg = {"m7_path": self.at("M7", "March7th Assistant.exe")}
        reads = []
        real = tooltasks.READERS["starrail"]
        tooltasks.READERS["starrail"] = lambda c, lang: reads.append(1) or real(c, lang)
        try:
            for _ in range(3):
                self.assertEqual(tooltasks.tasks("starrail", cfg, "zh")["tasks"], [("清体力", True)])
            self.assertEqual(len(reads), 1)
            write(path, "power_enable: false\n")   # changed in the tool
            self.assertEqual(tooltasks.tasks("starrail", cfg, "zh")["tasks"], [("清体力", False)])
            tooltasks.tasks("starrail", cfg, "en")                     # another language is its own list
            tooltasks.tasks("starrail", dict(cfg, m7_path="x"), "zh")  # and so is another path
            self.assertEqual(len(reads), 4)
            tooltasks.warm({"starrail": cfg, "custom_1": {}}, "zh")
            self.assertEqual(len(reads), 4)
        finally:
            tooltasks.READERS["starrail"] = real

    # --- switching a task ---

    def closed(self, gid, cfg):
        return False

    def switch(self, gid, cfg, name, on, lang="zh"):
        found = tooltasks.tasks(gid, cfg, lang)
        key = found["keys"][[n for n, _ in found["tasks"]].index(name)]
        return tooltasks.set_task(gid, cfg, key, on, running=self.closed)

    def state(self, gid, cfg, lang="zh"):
        return dict(tooltasks.tasks(gid, cfg, lang)["tasks"])

    def test_switch_maaend_and_backup(self):
        path = write(self.at("MaaEnd", "config", "mxu-MaaEnd.json"), json.dumps({
            "settings": {"autoStartInstanceId": "a"}, "instances": [
                {"id": "b", "name": "other", "tasks": [{"taskName": "DailyRewards", "enabled": True}]},
                {"id": "a", "name": "日常", "tasks": [{"taskName": "VisitFriends", "enabled": False},
                                                     {"taskName": "DailyRewards", "enabled": True}]}]},
            ensure_ascii=False, indent=4).replace("\n", "\r\n"))
        write(self.at("MaaEnd", "interface.json"), {"task": [
            {"name": "DailyRewards", "entry": "DailyRewardStart"}, {"name": "VisitFriends", "entry": "V"}]})
        cfg = {"maaend_path": self.at("MaaEnd", "MaaEnd.exe")}
        before = pathlib.Path(path).read_bytes()
        self.assertIsNone(self.switch("endfield", cfg, "DailyRewards", False))
        self.assertEqual(self.state("endfield", cfg), {"VisitFriends": False, "DailyRewards": False})
        after = pathlib.Path(path).read_bytes()
        self.assertIn(b"\r\n    ", after)                                   # same line ends and indent
        data = json.loads(after)
        self.assertTrue(data["instances"][0]["tasks"][0]["enabled"])       # the other config is untouched
        # the copy is the file before the first change, also after a second change
        self.assertIsNone(self.switch("endfield", cfg, "VisitFriends", True))
        self.assertEqual(pathlib.Path(path + ".gachashift-backup").read_bytes(), before)

    def test_switch_needs_the_tool_closed(self):
        path = write(self.at("MAA", "config", "gui.new.json"), {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": [{"Name": "", "IsEnable": True, "TaskType": "Fight"}]}}})
        cfg = {"maa_path": self.at("MAA", "MAA.exe")}
        before = pathlib.Path(path).read_bytes()
        key = tooltasks.tasks("arknights", cfg, "zh")["keys"][0]
        self.assertEqual(tooltasks.set_task("arknights", cfg, key, False, running=lambda gid, c: True),
                         "fix.tool_running")
        self.assertEqual(pathlib.Path(path).read_bytes(), before)
        self.assertFalse(os.path.exists(path + ".gachashift-backup"))
        self.assertIsNone(tooltasks.set_task("arknights", cfg, key, False, running=self.closed))
        self.assertEqual(self.state("arknights", cfg), {"理智作战": False})

    def test_switch_refuses_a_list_that_moved(self):
        # the tool's list was reordered (or changed shape) after ours was read: nothing is written
        path = write(self.at("MAA", "config", "gui.new.json"), {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": [{"Name": "", "IsEnable": True, "TaskType": "Fight"},
                          {"Name": "", "IsEnable": True, "TaskType": "Award"}]}}})
        cfg = {"maa_path": self.at("MAA", "MAA.exe")}
        keys = tooltasks.tasks("arknights", cfg, "zh")["keys"]
        write(path, {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": [{"Name": "", "IsEnable": True, "TaskType": "Award"}]}}})
        before = pathlib.Path(path).read_bytes()
        for key in keys:
            self.assertEqual(tooltasks.set_task("arknights", cfg, key, False, running=self.closed), "tasks.changed")
        self.assertEqual(pathlib.Path(path).read_bytes(), before)
        write(path, {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": [{"Name": "", "IsEnable": "yes", "TaskType": "Fight"}]}}})
        self.assertEqual(tooltasks.set_task("arknights", cfg, keys[0], False, running=self.closed), "tasks.changed")
        write(path, "not json")
        self.assertEqual(tooltasks.set_task("arknights", cfg, keys[0], False, running=self.closed), "fix.failed")
        self.assertEqual(tooltasks.set_task("arknights", {}, keys[0], False, running=self.closed), "fix.no_file")
        self.assertEqual(tooltasks.set_task("arknights", cfg, None, False, running=self.closed), "fix.choose_in_tool")

    def test_switch_okww(self):
        log = self.at("ok-ww", "data", "apps", "ok-ww", "working", "logs", "ok-ww.log")
        write(log, "")
        path = write(self.at("ok-ww", "data", "apps", "ok-ww", "working", "configs", "DailyTask.json"), {
            "Which to Farm": "Tacet Suppression", "Farm Nightmare Nest for Daily Echo": True,
            "Use Echo Box for Daily Echo": False, "Additional Tasks to Run After Daily Task": ["Check Weekly Garden"]})
        cfg = {"log_path": log, "task": "DailyTask"}
        found = tooltasks.tasks("wuthering", cfg, "en")
        self.assertIsNone(found["keys"][0])   # which to farm is a choice
        self.assertIsNone(self.switch("wuthering", cfg, "Use Echo Box for Daily Echo", True, "en"))
        self.assertIsNone(self.switch("wuthering", cfg, "Teleport and Farm 4C Echo", True, "en"))
        self.assertIsNone(self.switch("wuthering", cfg, "Check Weekly Garden", False, "en"))
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        self.assertEqual(data, {"Which to Farm": "Tacet Suppression", "Farm Nightmare Nest for Daily Echo": True,
                                "Use Echo Box for Daily Echo": True,
                                "Additional Tasks to Run After Daily Task": ["Teleport and Farm 4C Echo"]})

    def test_switch_baas_and_bettergi(self):
        write(self.at("BAAS", "config", "1", "config.json"), {"autostart": True, "name": "JP"})
        path = write(self.at("BAAS", "config", "1", "event.json"), [
            {"event_name": "咖啡厅", "func_name": "cafe_reward", "enabled": True, "next_tick": 1},
            {"event_name": "无限制决战", "func_name": "joint_firing_drill", "enabled": False, "next_tick": 2}])
        cfg = {"baas_dir": self.at("BAAS")}
        self.assertIsNone(self.switch("bluearchive", cfg, "无限制决战", True))
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        self.assertEqual([(e["enabled"], e["next_tick"]) for e in data], [(True, 1), (True, 2)])

        write(self.at("BGI", "User", "config.json"), {})
        flow = write(self.at("BGI", "User", "OneDragon", "默认配置.json"), {
            "TaskDefinitions": {"a": "领取邮件", "b": "自动秘境"}, "TaskEnabledList": {"a": True, "b": False},
            "Other": 1.0})
        cfg = {"bgi_path": self.at("BGI", "BetterGI.exe")}
        self.assertIsNone(self.switch("genshin", cfg, "领取邮件", False))
        data = json.loads(pathlib.Path(flow).read_text(encoding="utf-8"))
        self.assertEqual(data["TaskEnabledList"], {"a": False, "b": False})
        self.assertEqual(data["Other"], 1.0)

    def test_switch_yaml_files_keep_everything_else(self):
        m7 = write(self.at("M7", "userdata", "config.yaml"),
                   "check_update: true\r\npower_enable: true # 清体力\r\ndaily_enable: True\r\n"
                   "daily_memory_one_enable: true\r\nfight_enable: false # 锄大地\r\n")
        cfg = {"m7_path": self.at("M7", "March7th Assistant.exe")}
        self.assertIsNone(self.switch("starrail", cfg, "清体力", False))
        self.assertIsNone(self.switch("starrail", cfg, "每日实训", False))
        self.assertEqual(pathlib.Path(m7).read_bytes().decode("utf-8"),
                         "check_update: true\r\npower_enable: false # 清体力\r\ndaily_enable: False\r\n"
                         "daily_memory_one_enable: true\r\nfight_enable: false # 锄大地\r\n")

        write(self.at("OD", "config", "one_dragon.yml"), "instance_list:\n- idx: 1\n  active_in_od: true\n")
        group = write(self.at("OD", "config", "01", "one_dragon", "_group.yml"),
                      "app_list:\n- app_id: city_fund\n  enabled: true\n- app_id: city_fund_extra\n  enabled: true\n")
        cfg = {"od_dir": self.at("OD")}
        self.assertIsNone(self.switch("zzz", cfg, "city_fund", False))
        self.assertEqual(pathlib.Path(group).read_text(encoding="utf-8"),
                         "app_list:\n- app_id: city_fund\n  enabled: false\n- app_id: city_fund_extra\n  enabled: true\n")
        self.assertEqual(tooltasks.set_task("zzz", cfg, "not_there", False, running=self.closed), "tasks.changed")

    def test_unknown_shapes_are_not_shown(self):
        # nothing set, files missing, or a shape from some later version: no list, no error
        for gid in tooltasks.READERS:
            self.assertIsNone(tooltasks.tasks(gid, {}, "en") if gid != "wuthering" else None)
        write(self.at("MAA", "config", "gui.new.json"), {"Current": "Default", "Configurations": {"Default": {
            "TaskQueue": {"not": "a list"}}}})
        self.assertIsNone(tooltasks.tasks("arknights", {"maa_path": self.at("MAA", "MAA.exe")}, "zh"))
        write(self.at("BGI", "User", "OneDragon", "默认配置.json"), {"TaskDefinitions": ["a"], "TaskEnabledList": 3})
        self.assertIsNone(tooltasks.tasks("genshin", {"bgi_path": self.at("BGI", "BetterGI.exe")}, "zh"))
        log = self.at("ok", "working", "logs", "ok-ww.log")
        write(log, "")
        write(self.at("ok", "working", "configs", "DailyTask.json"), {"Which to Farm": "x", "Additional Tasks to Run After Daily Task": "y"})
        self.assertIsNone(tooltasks.tasks("wuthering", {"log_path": log, "task": "DailyTask"}, "zh"))
        self.assertIsNone(tooltasks.tasks("custom-1", {}, "zh"))

    def test_texts(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("tasks.title", "tasks.open", "tasks.reload", "tasks.count", "tasks.note", "tasks.unknown"):
                self.assertIn(key, STRINGS[lang])
        self.assertEqual(set(tooltasks.TOOL_PATHS), set(tooltasks.READERS))


if __name__ == "__main__":
    unittest.main()
