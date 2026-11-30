"""Tools that update themselves: a restart isn't the end of a run, which version ran, the report
line about it, the second try after a failed run on a freshly updated tool, and the setup
checks that keep each tool's own update turned on."""

import copy
import json
import os
import struct
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner, toolcheck, toolfix, toolupdate
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import genshin
from gachashift.games.base import Game
from gachashift.toolupdate import ToolAlive, Version


def write(path, text, binary=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8", "newline": ""})) as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def version_resource(key, value, pad=0):
    """The bytes of one String entry of a Windows version resource: key, padding, value."""
    body = (key + "\0").encode("utf-16-le")
    head = struct.pack("<HHH", 0, len(value) + 1, 1)
    entry = head + body
    entry += b"\0" * ((-(pad + len(entry))) % 4)
    return entry + (value + "\0").encode("utf-16-le")


def fake_exe(path, **strings):
    data = b"MZ" + b"\0" * 62  # aligned like a real file
    for key, value in strings.items():
        data += version_resource(key, value, pad=len(data))
        data += b"\0" * ((-len(data)) % 4)
    write(path, data, binary=True)


class ToolAliveTest(unittest.TestCase):
    def make(self, states, settled=False, grace=90):
        self.clock = [0.0]
        it = iter(states)
        return ToolAlive(lambda: next(it), settled=lambda: settled, grace=grace,
                         clock=lambda: self.clock[0])

    def test_running(self):
        alive = self.make([True, True])
        self.assertFalse(alive.gone())
        self.assertFalse(alive.gone())

    def test_gone_after_its_work_is_the_end(self):
        self.assertTrue(self.make([False], settled=True).gone())

    def test_gone_before_any_work_waits_for_a_restart(self):
        alive = self.make([False, False, True, False, False])
        self.assertFalse(alive.gone())        # gone at 0 s: may be updating
        self.clock[0] = 60
        self.assertFalse(alive.gone())
        self.clock[0] = 70
        self.assertFalse(alive.gone())        # back: it restarted
        self.assertEqual(alive.restarts, 1)
        self.clock[0] = 100
        self.assertFalse(alive.gone())        # gone again; the wait starts over
        self.clock[0] = 190
        self.assertTrue(alive.gone())

    def test_wait_for_updaters(self):
        runs = [["MAA.Updater.exe"], ["MAA.Updater.exe"], []]
        waits = []
        with mock.patch.object(toolupdate, "updaters_in", lambda folder: runs.pop(0) if runs else []):
            toolupdate.wait_for_updaters("C:/MAA", sleep=waits.append, clock=lambda: 0)
        self.assertEqual(len(waits), 1)

    def test_wait_for_updaters_never_raises(self):
        def boom(folder):
            raise OSError("no access")
        with mock.patch.object(toolupdate, "updaters_in", boom):
            toolupdate.wait_for_updaters("C:/MAA", sleep=lambda s: None)

    def test_updaters_by_name(self):
        class P:
            def __init__(self, name):
                self.info = {"name": name}
        procs = [P("MAA.exe"), P("MAA.Updater.exe"), P("BetterGI.update.exe")]
        with mock.patch.object(toolupdate, "processes_in", lambda folder: procs):
            self.assertEqual([p.info["name"] for p in toolupdate.updaters_in("C:/x")],
                             ["MAA.Updater.exe", "BetterGI.update.exe"])
        self.assertEqual(toolupdate.updaters_in(""), [])


class VersionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, *parts):
        return os.path.join(self.tmp.name, *parts)

    def test_pe_version(self):
        fake_exe(self.path("MAA.exe"), FileVersion="6.23.1.0", ProductVersion="v6.23.1+3f2a1c")
        self.assertEqual(toolupdate.pe_version(self.path("MAA.exe")), "v6.23.1")

    def test_pe_placeholder_falls_back_to_file_version(self):
        fake_exe(self.path("a.exe"), FileVersion="0.67.0", ProductVersion="0.0.1")
        self.assertEqual(toolupdate.pe_version(self.path("a.exe")), "0.67.0")
        fake_exe(self.path("b.exe"), ProductVersion="1.0.0.0")
        self.assertIsNone(toolupdate.pe_version(self.path("b.exe")))
        self.assertIsNone(toolupdate.pe_version(self.path("missing.exe")))

    def git(self, folder, head, refs=None, packed=None):
        write(os.path.join(folder, ".git", "HEAD"), head)
        for ref, sha in (refs or {}).items():
            write(os.path.join(folder, ".git", *ref.split("/")), sha + "\n")
        if packed:
            write(os.path.join(folder, ".git", "packed-refs"),
                  "# pack-refs with: peeled fully-peeled sorted\n" + "".join(f"{s} {r}\n" for r, s in packed.items()))

    def test_git_head(self):
        sha = "4be6b32" + "0" * 33
        self.git(self.path("a"), "ref: refs/heads/master\n", refs={"refs/heads/master": sha})
        self.assertEqual(toolupdate.git_head(self.path("a")), "4be6b32")
        self.git(self.path("b"), "ref: refs/heads/main\n", packed={"refs/heads/main": "abcdef1" + "0" * 33})
        self.assertEqual(toolupdate.git_head(self.path("b")), "abcdef1")
        self.git(self.path("c"), "1234567" + "0" * 33 + "\n")  # detached
        self.assertEqual(toolupdate.git_head(self.path("c")), "1234567")
        self.assertIsNone(toolupdate.git_head(self.path("none")))
        self.assertIsNone(toolupdate.git_head(None))

    def test_git_worktree(self):
        sha = "7654321" + "0" * 33
        self.git(self.path("repo"), "ref: refs/heads/x\n", refs={"refs/heads/x": sha})
        write(self.path("wt", ".git"), "gitdir: ../repo/.git\n")
        self.assertEqual(toolupdate.git_head(self.path("wt")), "7654321")

    def test_maaend(self):
        write(self.path("MaaEnd", "interface.json"), '{\n  // comment\n  "version": "v3.2.0",\n}')
        v = toolupdate.read_version("endfield", {"maaend_path": self.path("MaaEnd", "MaaEnd.exe")})
        self.assertEqual(v.label, "v3.2.0")

    def test_maa_without_a_version_tells_files_apart(self):
        write(self.path("MAA", "MAA.exe"), "old")
        cfg = {"maa_path": self.path("MAA", "MAA.exe")}
        before = toolupdate.read_version("arknights", cfg)
        self.assertIsNone(before.label)
        write(self.path("MAA", "MAA.exe"), "newer build")
        after = toolupdate.read_version("arknights", cfg)
        self.assertEqual(toolupdate.update_note("arknights", before, after), ("note.tool_updated", {"tool": "MAA"}))

    def test_okww(self):
        app = self.path("ok-ww", "data", "apps", "ok-ww")
        write(os.path.join(app, "app.json"), json.dumps({"name": "ok-ww", "current_version": "v3.5.30"}))
        cfg = {"log_path": os.path.join(app, "working", "logs", "ok-script.log")}
        self.assertEqual(toolupdate.read_version("wuthering", cfg).label, "v3.5.30")
        # found from the exe's folder too
        cfg = {"okww_path": self.path("ok-ww", "ok-ww.exe")}
        self.assertEqual(toolupdate.read_version("wuthering", cfg).label, "v3.5.30")

    def test_git_tools(self):
        self.git(self.path("zzz"), "ref: refs/heads/main\n", refs={"refs/heads/main": "a" * 40})
        self.assertEqual(toolupdate.read_version("zzz", {"od_dir": self.path("zzz")}).label, "aaaaaaa")
        self.assertIsNone(toolupdate.read_version("bluearchive", {"baas_dir": self.path("baas")}))

    def test_bettergi(self):
        exe = self.path("BGI", "BetterGI.exe")
        fake_exe(exe, ProductVersion="0.67.0")
        self.assertEqual(toolupdate.read_version("genshin", {"bgi_path": exe}).label, "0.67.0")
        # an exe without one: the version BetterGI wrote in its config when it last started
        write(exe, "x")
        write(self.path("BGI", "User", "config.json"), json.dumps({"commonConfig": {"runForVersion": "0.66.0"}}))
        self.assertEqual(toolupdate.read_version("genshin", {"bgi_path": exe}).label, "0.66.0")

    def test_nothing_set_up(self):
        for gid in toolupdate.TOOL_NAMES:
            self.assertIsNone(toolupdate.read_version(gid, {}), gid)

    def test_notes(self):
        a, b = Version("v3.2.0", "v3.2.0"), Version("v3.3.0", "v3.3.0")
        self.assertEqual(toolupdate.update_note("endfield", a, b),
                         ("note.tool_updated_to", {"tool": "MaaEnd", "old": "v3.2.0", "new": "v3.3.0"}))
        self.assertIsNone(toolupdate.update_note("endfield", a, a))
        self.assertIsNone(toolupdate.update_note("endfield", None, b))
        self.assertIsNone(toolupdate.update_note("endfield", a, None))


def report(*statuses, notes=()):
    rep = R.GameReport("arknights")
    for i, status in enumerate(statuses):
        rep.add(f"task{i}", status)
    for key, params in notes:
        rep.note(key, **params)
    return rep


UPDATED = ("note.tool_updated_to", {"tool": "MAA", "old": "v6.23.1", "new": "v6.24.0"})


class RunnerTest(unittest.TestCase):
    def test_run_game_notes_the_update(self):
        class Fake(Game):
            id = "arknights"

            def run(self):
                rep = self.new_report()
                rep.add("task", R.OK)
                return rep
        versions = iter([Version("v6.23.1", "v6.23.1"), Version("v6.24.0", "v6.24.0")])
        with mock.patch.object(runner.toolupdate, "read_version", lambda gid, cfg: next(versions)):
            rep = runner.run_game(Fake, {}, "en", wait_reset=False)
        self.assertIn(UPDATED, rep.notes)
        self.assertEqual(R.outcome(rep), "ok")  # news, not a problem

    def test_retry_reasons(self):
        self.assertEqual(runner.retry_reason(report(R.FAIL)), "note.retried")
        self.assertIsNone(runner.retry_reason(report(R.OK, R.FAIL)))
        # a failure on a tool that updated itself during the game gets a second try
        self.assertEqual(runner.retry_reason(report(R.OK, R.FAIL, notes=[UPDATED])),
                         "note.retried_after_update")
        self.assertIsNone(runner.retry_reason(report(R.OK, R.OK, notes=[UPDATED])))
        long = report(R.FAIL)
        long.seconds = 3 * 3600
        self.assertIsNone(runner.retry_reason(long))
        long.note(*UPDATED[:1], **UPDATED[1])
        self.assertEqual(runner.retry_reason(long), "note.retried_after_update")

    def run_with(self, attempts, retry=True):
        calls = []

        class Fake(Game):
            id = "arknights"

            def run(self):
                calls.append(1)
                return copy.deepcopy(attempts[len(calls) - 1])
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["games"]["arknights"] = {"enabled": True, "days": list(range(7)), "retry": retry}
        logs = []
        with mock.patch.object(runner, "ordered", lambda cfg: [Fake]):
            reports, _ = runner.run_games(cfg, None, "en", {"mute": False}, logs.append)
        return reports, calls, logs

    def test_second_try_after_an_update(self):
        reports, calls, logs = self.run_with([report(R.OK, R.FAIL, notes=[UPDATED]), report(R.OK, R.OK)])
        self.assertEqual(len(calls), 2)
        notes = [key for key, _ in reports[0].notes]
        self.assertIn("note.retried_after_update", notes)
        self.assertIn(UPDATED, reports[0].notes)  # the update happened in the first attempt
        self.assertTrue(any("new version" in line for line in logs))

    def test_switch_off_is_kept(self):
        _, calls, _ = self.run_with([report(R.OK, R.FAIL, notes=[UPDATED])], retry=False)
        self.assertEqual(len(calls), 1)


class ReportTest(unittest.TestCase):
    def test_compact_line(self):
        rep = report(R.OK, notes=[UPDATED, ("note.finished", {"minutes": 12})])
        line = R.render_compact(rep, "en")
        self.assertIn("MAA updated v6.23.1 → v6.24.0", line)
        self.assertIn("更新了 v6.23.1 → v6.24.0", R.render_compact(rep, "zh"))
        rep = report(R.OK, notes=[("note.tool_updated", {"tool": "MAA"})])
        self.assertIn("MAA updated itself", R.render_compact(rep, "en"))

    def test_full_report(self):
        rep = report(R.OK, notes=[UPDATED])
        self.assertIn("MAA updated itself today (v6.23.1 → v6.24.0)", R.render_game(rep, "en"))

    def test_bettergi_scripts(self):
        head = "[06:42:32.353] [INF] [Primary:S1:P1:T1] BetterGenshinImpact.Core.Script.ScriptRepoUpdater\n"
        text = "".join(head + line + "\n\n" for line in [
            '更新脚本成功: "combat/全配队通用（日常向）.txt"',
            '更新脚本成功: "js/AutoCommissionNova"',
            '更新脚本成功: "js/使用历练点完成每日委托"',
            '更新脚本成功: "pathing/地方特产"',
            "自动更新订阅脚本完成: 成功 4 个, 失败 0 个",
            genshin.DONE,
        ])
        rep = genshin.parse_bgi_log(text, R.GameReport("genshin"), 10, "exited")
        names = "全配队通用（日常向）, AutoCommissionNova, 使用历练点完成每日委托, 地方特产"
        self.assertIn(("note.bgi_scripts", {"count": 4, "scripts": names}), rep.notes)
        rep.add("commission", R.OK)
        line = R.render_compact(rep, "zh")  # an all-done game is one line on the phone
        self.assertEqual(line.count("\n"), 0, line)
        self.assertIn(f"BetterGI 更新了 4 个脚本：{names}", line)
        self.assertIn(f"updated 4 subscribed script(s) before the run: {names}", R.render_game(rep, "en"))

    def test_script_names(self):
        paths = ["js/A", "js/B", "pathing/C", "combat/D.txt", "js/E", "js/A"]
        self.assertEqual(genshin.script_names(paths), "A, B, C, D, E")  # all of them, once each
        self.assertEqual(genshin.script_names(["js\\Win"]), "Win")
        self.assertEqual(genshin.script_names([]), "")

    def test_older_reports_still_show(self):
        rep = report(R.OK, notes=[("note.bgi_scripts_updated", {"count": 3})])
        self.assertIn("3", R.render_game(rep, "en"))  # saved before the names were kept


# --- setup checks: each tool's own update stays on ------------------------------------------

class SetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, *parts):
        return os.path.join(self.tmp.name, *parts)

    def fix(self, gid, key, cfg):
        return toolfix.fix(gid, key, cfg, running=lambda gid, cfg: False)

    def test_maa(self):
        data = {"Configurations": {"Default": {"Gui": {"ConnectSettings": {"Config": "PC"}, "StartUpSettings": {
                    "RunDirectly": True, "SkipStartupAutoRunAfterUpdate": True}}}},
                "Current": "Default",
                "Update": {"CheckOnStartup": True, "AutoDownloadUpdatePackage": False,
                           "AutoInstallUpdatePackage": False}}
        file = self.path("MAA", "config", "gui.new.json")
        write(file, "\ufeff" + json.dumps(data, indent=2).replace("\n", "\r\n"))
        cfg = {"maa_path": self.path("MAA", "MAA.exe")}
        keys = toolcheck.check_game("arknights", cfg)
        # installing right after the tasks, and skipping the tasks after that restart, are
        # MAA's defaults and fine: the download installs the next time MAA opens
        self.assertEqual(keys, ["tool.maa_no_update"])
        for key in keys:
            self.assertIsNone(self.fix("arknights", key, cfg), key)
        self.assertEqual(toolcheck.check_game("arknights", cfg), [])
        text = read(file)
        self.assertTrue(text.startswith("\ufeff") and "\r\n" in text)
        self.assertTrue(json.loads(text[1:])["Update"]["AutoDownloadUpdatePackage"])

    def test_maa_older_files_without_these_settings(self):
        data = {"Configurations": {"Default": {"Gui": {"StartUpSettings": {}}}}, "Current": "Default"}
        self.assertEqual(toolcheck.check_maa(data), [])

    def test_okww(self):
        app = self.path("ok-ww", "data", "apps", "ok-ww")
        write(os.path.join(app, "working", "configs", "Basic Options.json"),
              json.dumps({"Auto Start Game When App Starts": True}))
        write(os.path.join(app, "app.json"), json.dumps({"name": "ok-ww", "update_method": "MANUAL_UPDATE",
                                                         "auto_start": False}, indent=2))
        cfg = {"log_path": os.path.join(app, "working", "logs", "ok-script.log"), "steam_client": True}
        self.assertEqual(toolcheck.check_game("wuthering", cfg), ["tool.okww_no_update"])
        self.assertIsNone(self.fix("wuthering", "tool.okww_no_update", cfg))
        self.assertEqual(json.loads(read(os.path.join(app, "app.json")))["update_method"], "AUTO_UPDATE")
        self.assertEqual(toolcheck.check_game("wuthering", cfg), [])

    def test_onedragon(self):
        env = ("repository_url: https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon.git\r\n"
               "auto_update_code: false\r\nis_first_run: false\r\n")
        write(self.path("OD", "config", "env.yml"), env)
        cfg = {"od_dir": self.path("OD")}
        self.assertEqual(toolcheck.check_game("zzz", cfg), ["tool.od_no_update"])
        self.assertIsNone(self.fix("zzz", "tool.od_no_update", cfg))
        self.assertEqual(read(self.path("OD", "config", "env.yml")),
                         env.replace("auto_update_code: false", "auto_update_code: true"))
        self.assertEqual(toolcheck.check_game("zzz", cfg), [])

    def test_onedragon_default_is_on(self):
        write(self.path("OD", "config", "env.yml"), "is_first_run: false\n")
        self.assertTrue(toolcheck.onedragon_updates_itself({"od_dir": self.path("OD")}))
        self.assertTrue(toolcheck.onedragon_updates_itself({"od_dir": self.path("none")}))

    def test_bettergi(self):
        config = {"scriptConfig": {"autoUpdateSubscribedScripts": True, "autoUpdateBeforeCommandLineRun": False},
                  "genshinStartConfig": {}}
        exe = self.path("BGI", "BetterGI.exe")
        write(self.path("BGI", "User", "config.json"), json.dumps(config, indent=2))
        cfg = {"bgi_path": exe}
        self.assertIn("tool.bgi_script_update", toolcheck.check_game("genshin", cfg))
        self.assertIsNone(self.fix("genshin", "tool.bgi_script_update", cfg))
        scripts = json.loads(read(self.path("BGI", "User", "config.json")))["scriptConfig"]
        self.assertEqual(scripts, {"autoUpdateSubscribedScripts": True, "autoUpdateBeforeCommandLineRun": True})
        self.assertNotIn("tool.bgi_script_update", toolcheck.check_game("genshin", cfg))

    def test_bettergi_older_versions_say_nothing(self):
        files = {"config": {"scriptConfig": {"autoUpdateSubscribedScripts": False}}, "flows": False, "flow": None}
        self.assertNotIn("tool.bgi_script_update", toolcheck.check_bgi(files))

    def test_messages_exist(self):
        from gachashift.i18n import STRINGS
        keys = ["tool.maa_no_update", "tool.okww_no_update",
                "tool.od_no_update", "tool.bgi_script_update", "note.tool_updated", "note.tool_updated_to",
                "note.retried_after_update", "note.bgi_scripts_updated", "log.retry_update",
                "compact.tool_updated", "compact.tool_updated_to"]
        for lang in ("en", "zh"):
            for key in keys:
                self.assertIn(key, STRINGS[lang], f"{lang} {key}")
        for key in keys[:4]:
            self.assertTrue(toolfix.can_fix({"tool.maa_no_update": "arknights",
                                             "tool.okww_no_update": "wuthering", "tool.od_no_update": "zzz",
                                             "tool.bgi_script_update": "genshin"}[key], key), key)


if __name__ == "__main__":
    unittest.main()
