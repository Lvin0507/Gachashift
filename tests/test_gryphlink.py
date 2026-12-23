"""GRYPHLINK read from its own log: which page is open, what its button says, and the update
it is clicked through. The log lines are the launcher's own, from this PC's games.log of
2 Nov 2026 (Arknights updated by hand, 72.0.0 to 74.0.1) and 23 Dec 2026."""

import os
import tempfile
import unittest
from unittest import mock

from gachashift import gryphlink as G
from gachashift import report as R
from gachashift import runner, system, updater
from gachashift.games.arknights import Arknights
from gachashift.games.base import Game
from tests.test_updater import FakeScreen, dialog_window, picture

ARK, END = "a40605d004730a80ce81ab01e59c0e94", "cd2d0f009b9c3997c1e4d319ed1a0eae"
FLAGS = ("bQueryLatestGameInfoResult:1, bForGameCompleteCheck: 0, bForPatchUpdate: 0, bGameServiceStopped:0, "
         "bNeedLogin:0, bNeedPurchase:0, bPreparingStartGame:0")
NUMBER = {"start_game": 1, "download_game": 2, "update_game": 3, "continue_download": 4, "downloading": 5,
          "checking_download_zip": 6, "installing": 7, "checking_game_complete": 8, "download_paused": 30,
          "in_game": 31}


def line(text, at="12-23 20:57:01.093"):
    return f"[{at}] [info] [thread 10072] {text}\n"


def started():
    return (line("enter main")
            + line("csc PrintConfig item:strProjectName: arknights, strAppCode: uiCaUeGDB2htwXSv, strChannel: 6, "
                   "strSubChannel: 6, strRegion: sg, strIcon: arknights, strTheme: arknights, strGameDirName: "
                   f"Arknights_TC, strGameUUID: {ARK}, strShopUrl: , strEventLogAppId: x")
            + line("csc PrintConfig item:strProjectName: endfield, strAppCode: YDUTE5gscDZ229CW, strChannel: 6, "
                   "strSubChannel: 6, strRegion: sg, strIcon: endfield, strTheme: endfield, strGameDirName: "
                   f"Arknights Endfield, strGameUUID: {END}, strShopUrl: , strEventLogAppId: x"))


def page(uuid, old=""):
    return (line(f"cwgp enter _SwitchGame m_strCurUUID:{old}, strUUID:{uuid}")
            + line(f"cmwb OnWndGameChanged strOldGameUUId:{old}, strNewGameUUId:{uuid}") + line("cwgp leave _SwitchGame"))


def state(name, uuid=ARK):
    return line(f"cwdmb OnMainBtnStateInfoChanged info:strUUID:{uuid}, eDownloadBtnState:{NUMBER[name]}, "
                f"strState:{name}, {FLAGS}")


def version(number, uuid=ARK):
    return line(f"cgmb OnGameVerChanged strGameUUId:{uuid}, strGameVer:{number}")


def latest(action, number, uuid=ARK):
    return line(f'cgv OnLastestGameInfoChanged m_strUUID:{uuid}, m_lastestGameInfo:{{"action":{action},'
                '"client_version":"37.7.41","launcher_action":0,"local_version_tip":0,"other_pkgs":[],'
                '"package_splitting":-1,"patch":null,"pkg":{"file_id":"0","package_size":"0","packs":[],'
                f'"sub_channel":"6","total_size":"0","url":""}},"pre_patch":null,"request_version":"{number}",'
                f'"state":0,"version":"{number}"}}')


def answer(uuid=ARK, ok="true", code=200):
    return line(f"cgm OnQuery_ProtocolVer_LauncherVer_GameVer_Result strGameUUId:{uuid}, "
                f"m_bProtocolVer_LauncherVer_GameVerInfoProcessing:false, result:bRet={ok}, nCode={code}, "
                "bProtocolInfoChanged=false, bLauncherInfoChanged=false, bGameInfoChanged=true, pUserData=0x5")


def modal(show, title, count=0):
    return line(f"cmwb OnNotifyShowModalDlg bShow:{'true' if show else 'false'}, m_nShowModalDlgCount:{count}, "
                f"strTitle:{title}")


def message(text, title="系統提示"):
    return line(f"show msg box wnd, title:{title}, strContent:{text}")


OPENED = started() + page(ARK) + version("74.0.1") + state("start_game")
UP_TO_DATE = OPENED + latest(0, "74.0.1") + answer()
OUTDATED = (started() + page(ARK) + version("72.0.0") + state("start_game") + latest(1, "74.0.1")
            + answer() + state("update_game"))
QUESTION = modal(True, "update_game_msg_box")
CONFIRMED = modal(False, "update_game_msg_box", 1) + state("downloading")
SELF_UPDATE = "偵測到啟動器版本更新，請您前往更新"


def verdict(text, uuid=ARK):
    return G.verdict(G.read(text, uuid), uuid)


class ReadTest(unittest.TestCase):
    def test_start_button_once_its_server_answered_is_no_update(self):
        status = G.read(UP_TO_DATE, ARK)
        self.assertEqual(G.verdict(status, ARK), "no_update")
        self.assertEqual((status.page, status.state, status.version, status.target, status.action),
                         (ARK, "start_game", "74.0.1", "74.0.1", 0))

    def test_start_button_before_its_server_answers_says_nothing(self):
        # 2 Nov: start_game at 20:36:29.572, update_game at .843
        self.assertEqual(verdict(OPENED), "unknown")
        # the answer is logged a line before the button changes
        self.assertEqual(verdict(started() + page(ARK) + state("start_game") + latest(1, "74.0.1") + answer()),
                         "unknown")

    def test_a_failed_answer_is_no_answer(self):
        self.assertEqual(verdict(OPENED + answer(ok="false", code=0)), "unknown")

    def test_update_button(self):
        status = G.read(OUTDATED, ARK)
        self.assertEqual(G.verdict(status, ARK), "update")
        self.assertEqual((status.version, status.target, status.action), ("72.0.0", "74.0.1", 1))

    def test_the_whole_update_of_2_november(self):
        seen, status = [], G.Status()
        for part in (OUTDATED, QUESTION, CONFIRMED, state("checking_download_zip"), state("installing"),
                     version("74.0.1") + state("checking_game_complete"), state("update_game"),
                     state("start_game") + latest(0, "74.0.1"), state("in_game")):
            G.read(part, ARK, status)
            seen.append(G.verdict(status, ARK))
        self.assertEqual(seen, ["update", "question", "working", "working", "working", "working", "update",
                                "no_update", "started"])

    def test_another_games_page(self):
        # 23 Dec: it opened on Endfield's page; nothing is said about Arknights until its page is
        text = started() + page(END) + state("start_game", END) + latest(0, "1.6.4", END) + answer(END)
        self.assertEqual(verdict(text), "wrong_page")
        self.assertEqual(verdict(text, END), "no_update")
        self.assertEqual(verdict(text + page(ARK, END) + version("74.0.1") + state("start_game")
                                 + latest(0, "74.0.1") + answer()), "no_update")

    def test_a_window_of_its_own_is_left_alone(self):
        # 23 Dec 20:47: the launcher wanted to update itself before anything else
        status = G.read(started() + page(ARK) + message(SELF_UPDATE) + modal(True, "msg_box"), ARK)
        self.assertEqual((G.verdict(status, ARK), status.asking, status.message), ("asking", "msg_box", SELF_UPDATE))
        status = G.read(modal(False, "msg_box", 1) + UP_TO_DATE, ARK, status)
        self.assertEqual(G.verdict(status, ARK), "no_update")

    def test_only_the_update_question_is_ours(self):
        self.assertEqual(verdict(OUTDATED + QUESTION), "question")
        self.assertEqual(verdict(OUTDATED + QUESTION + modal(True, "msg_box")), "asking")
        self.assertEqual(verdict(OUTDATED + modal(True, "")), "asking")
        self.assertEqual(verdict(OUTDATED + modal(True, "launcher_setting_dlg")), "asking")

    def test_starting_again_forgets_what_was_read(self):
        # it starts again after updating itself: 20:48:07 to 20:50:50 on 23 Dec
        self.assertEqual(verdict(OUTDATED + line("enter main")), "unknown")

    def test_paused_and_unknown_states(self):
        self.assertEqual(verdict(OUTDATED + state("download_paused")), "paused")
        self.assertEqual(verdict(OUTDATED + state("continue_download")), "paused")
        self.assertEqual(verdict(started() + page(ARK) + state("download_game") + answer()), "unknown")

    def test_a_cut_line_still_gives_action_and_version(self):
        cut = line(f'cgv OnLastestGameInfoChanged m_strUUID:{ARK}, m_lastestGameInfo:{{"action":1,'
                   '"client_version":"37.7.41","patch":{"md5":"b4b4"},"request_version":"72.0.0","version":"74.0.1"}')
        status = G.read(cut.replace('"74.0.1"}', '"74.0.1","pkg":{"file_'), ARK)
        self.assertEqual((status.action, status.target), (1, "74.0.1"))

    def test_games_and_their_ids(self):
        self.assertEqual(G.games(started()), {ARK: ("arknights", "Arknights_TC"), END: ("endfield", "Arknights Endfield")})
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "Arknights_TC", "Arknights.exe")
            self.assertEqual(G.game_uuid(exe), "")                               # nothing to go by
            self.assertEqual(G.game_uuid(exe, started(), "arknights"), ARK)      # its log lists it
            os.makedirs(os.path.join(tmp, "Arknights_TC", "launcher_tmp", END))
            self.assertEqual(G.game_uuid(exe, started(), "arknights"), END)      # the folder knows best
            self.assertEqual(G.game_uuid(exe), END)


class FollowerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "games.log")

    def write(self, text, mode="ab"):
        with open(self.log, mode) as f:
            f.write(text.encode("utf-8"))

    def test_only_what_is_added_and_only_whole_lines(self):
        self.write(line("old"))
        follower = G.Follower(self.log)
        self.assertEqual(follower.new(), "")
        self.write(state("update_game") + "[12-23 20:57:02.000] [info] half a li")
        self.assertEqual(follower.new(), state("update_game").replace("\n", "\n"))
        self.write("ne\n")
        self.assertEqual(follower.new(), "[12-23 20:57:02.000] [info] half a line\n")
        self.assertEqual(follower.new(), "")

    def test_the_log_replaced_while_it_is_followed(self):
        # games.log becomes games.1.log at 20 MB; installing writes 4 MB a minute
        self.write(line("old " * 30))
        follower = G.Follower(self.log)
        self.write(state("installing"))
        os.rename(self.log, os.path.join(self.tmp.name, "games.1.log"))
        self.write(line("new file " * 30) + state("start_game"), "wb")
        self.assertEqual(follower.new(), state("installing") + line("new file " * 30) + state("start_game"))
        self.write(state("in_game"))
        self.assertEqual(follower.new(), state("in_game"))

    def test_where_the_open_launcher_started(self):
        self.write(line("a") + started() + line("b") + OUTDATED)
        follower = G.Follower(self.log, G.session_start(self.log))
        self.assertEqual(follower.new(), OUTDATED)
        self.write(line("no start in here"), "wb")
        self.assertEqual(G.session_start(self.log), 0)

    def test_the_newest_log_is_found(self):
        home = self.tmp.name
        for vendor, name in (("Gryphline", "d9f7"), ("Hypergryph", "aaaa")):
            folder = os.path.join(home, "AppData", "LocalLow", vendor, name, "logs")
            os.makedirs(folder)
            with open(os.path.join(folder, "games.log"), "w") as f:
                f.write("x")
        newest = os.path.join(home, "AppData", "LocalLow", "Gryphline", "d9f7", "logs", "games.log")
        os.utime(newest, (2_000_000_000, 2_000_000_000))
        self.assertEqual(G.log_file(home), newest)
        self.assertIsNone(G.log_file(os.path.join(home, "nobody")))


class FakeLog:
    """The launcher's log and the clock: lines are added now, or when their time has come."""

    def __init__(self):
        self.now, self.fresh, self.later = 0.0, "", []

    def add(self, text, after=None):
        if after is None:
            self.fresh += text
        else:
            self.later.append((self.now + after, text))

    def feed(self):
        for item in [i for i in self.later if i[0] <= self.now]:
            self.later.remove(item)
            self.fresh += item[1]
        text, self.fresh = self.fresh, ""
        return text

    def sleep(self, seconds):
        self.now += seconds


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(system._PROTECTED.clear)
        self.log = FakeLog()
        self.screen = FakeScreen([picture("update")])
        self.ran, self.closed = [], []
        self.written = [0]
        self.update = G.GryphlinkUpdate(
            "arknights", r"D:\GRYPHLINK\games\Arknights_TC\Arknights.exe", r"D:\GRYPHLINK\Launcher.exe", None,
            self.screen, clock=lambda: self.log.now, sleep=self.log.sleep,
            run=lambda args, cwd=None: self.ran.append((args, cwd)), feed=self.log.feed,
            close=lambda: self.closed.append(1), written=lambda: self.written[0], folder=lambda: (0, 0, 0))
        self.update.uuid = ARK

    def launcher(self, confirm=True, question=True):
        """The launcher as it answered on 2 Nov: the button brings a question, its button the
        download."""
        def clicked(screen, hwnd, spot):
            if hwnd == 1 and question:
                self.log.add(QUESTION, after=0.3)
                screen.open_dialogs, screen.dialog_picture = [2], dialog_window()
            elif hwnd == 1:
                self.log.add(state("downloading"), after=0.3)
            else:
                self.answered(confirm)
        self.screen.on_click = clicked

    def answered(self, confirm):
        self.screen.open_dialogs = []
        self.log.add(modal(False, "update_game_msg_box", 1) + (state("downloading") if confirm else ""), after=0.3)

    def test_opened_on_the_games_page(self):
        self.assertTrue(self.update.open())
        self.assertEqual(self.ran, [([r"D:\GRYPHLINK\Launcher.exe", "--game=arknights", "--reason=4"], "D:\\GRYPHLINK")])

    def test_cannot_be_opened(self):
        def refuse(args, cwd=None):
            raise OSError(740, "The requested operation requires elevation")
        self.update.run = refuse
        self.assertFalse(self.update.open())

    def test_no_update(self):
        self.log.add(UP_TO_DATE)
        self.assertEqual(self.update.check(), "no_update")
        self.assertEqual((self.update.was, self.update.target, self.screen.clicks), ("74.0.1", "74.0.1", []))

    def test_the_first_start_button_is_not_believed(self):
        self.log.add(OPENED)                                              # what is installed
        self.log.add(latest(1, "74.0.1") + answer() + state("update_game"), after=7)   # a slow connection
        self.assertEqual(self.update.check(), "update")
        self.assertEqual((self.update.was, self.update.target), ("74.0.1", "74.0.1"))

    def test_no_answer_from_its_server(self):
        self.log.add(OPENED)
        self.assertEqual(self.update.check(), "unknown")
        self.assertGreaterEqual(self.log.now, G.PAGE_WAIT)

    def test_no_window(self):
        self.screen.window = lambda restore=False: None
        self.assertEqual(self.update.check(), "no_window")

    def test_its_own_window_is_read_before_the_main_one_shows(self):
        # 23 Dec 20:47: the main window stayed hidden behind "please update the launcher"
        self.screen.window = lambda restore=False: None
        self.log.add(started() + page(END) + message(SELF_UPDATE) + modal(True, "msg_box"))
        self.assertEqual(self.update.check(), "asking")
        self.assertLess(self.log.now, 30)
        self.assertEqual(self.update.asked, SELF_UPDATE)

    def test_update_started_through_its_question(self):
        self.log.add(OUTDATED)
        self.launcher()
        self.assertEqual(self.update.check(), "update")
        self.assertEqual(self.update.begin(), "downloading")
        self.assertEqual([hwnd for hwnd, _, _ in self.screen.clicks], [1, 2])   # the button, then the question's
        self.assertEqual((self.screen.clicks[0][1:], self.screen.enters), ((0.8, 0.85), []))
        self.assertEqual((self.update.was, self.update.target, self.screen.minimized), ("72.0.0", "74.0.1", 1))
        self.assertEqual(self.closed, [])                                       # left open to download

    def test_question_answered_with_enter_when_the_click_cancelled_it(self):
        self.log.add(OUTDATED)
        self.launcher(confirm=False)
        self.screen.enter = lambda hwnd: (self.screen.enters.append(hwnd), self.answered(True))
        self.assertEqual(self.update.begin(), "downloading")
        self.assertEqual(([hwnd for hwnd, _, _ in self.screen.clicks], self.screen.enters), ([1, 2, 1], [2]))

    def test_no_question_at_all(self):
        self.log.add(OUTDATED)
        self.launcher(question=False)
        self.assertEqual(self.update.begin(), "downloading")
        self.assertEqual(len(self.screen.clicks), 1)

    def test_update_that_never_starts(self):
        self.log.add(OUTDATED)
        self.assertEqual(self.update.begin(), "hint.update_no_progress")
        self.assertEqual((len(self.screen.clicks), self.closed), (2, [1]))

    def test_another_window_is_not_answered(self):
        # an agreement is the player's to accept
        self.log.add(OUTDATED)
        self.screen.on_click = lambda screen, hwnd, spot: (
            self.log.add(message("用戶協議已更新") + modal(True, "msg_box"), after=0.3),
            setattr(screen, "open_dialogs", [2]))
        self.assertEqual(self.update.begin(), "hint.update_asks")
        self.assertEqual(([hwnd for hwnd, _, _ in self.screen.clicks], self.screen.enters), ([1], []))
        self.assertEqual((self.update.asked, self.closed), ("用戶協議已更新", [1]))

    def test_a_window_already_up_means_no_click(self):
        self.log.add(started() + page(ARK) + message(SELF_UPDATE) + modal(True, "msg_box"))
        self.assertEqual(self.update.check(), "asking")
        self.assertEqual(self.update.begin(), "hint.update_asks")
        self.assertEqual((self.screen.clicks, self.screen.enters, self.update.asked), ([], [], SELF_UPDATE))

    def test_already_downloading_is_not_clicked(self):
        self.log.add(OUTDATED + state("downloading"))
        self.assertEqual(self.update.begin(), "downloading")
        self.assertEqual(self.screen.clicks, [])

    def test_start_button_is_never_clicked(self):
        self.log.add(UP_TO_DATE)
        self.assertEqual(self.update.begin(), "hint.update_no_button")
        self.assertEqual(self.screen.clicks, [])

    def begun(self):
        self.log.add(OUTDATED)
        self.launcher()
        self.assertEqual(self.update.begin(), "downloading")
        self.screen.clicks.clear()

    def test_waits_until_the_button_says_start_again(self):
        self.begun()
        self.log.add(state("checking_download_zip"), after=240)
        self.log.add(state("installing"), after=245)
        self.log.add(version("74.0.1") + state("checking_game_complete"), after=320)
        self.log.add(state("update_game") + state("start_game") + latest(0, "74.0.1"), after=330)
        self.assertEqual(self.update.wait(), "done")
        self.assertEqual((self.update.was, self.update.target), ("72.0.0", "74.0.1"))
        self.assertEqual((self.closed, self.screen.clicks), ([1], []))
        self.assertLess(self.log.now, 600)

    def test_a_long_quiet_download_is_not_stuck(self):
        # 2 Nov: nothing in the log from 20:38:36 to 20:42:30; a bigger one says nothing for longer
        self.begun()
        self.update.sleep = lambda seconds: (self.log.sleep(seconds),
                                             self.written.__setitem__(0, self.written[0] + 5_000_000))
        self.log.add(state("start_game"), after=3 * 3600)
        self.assertEqual(self.update.wait(), "done")

    def test_download_that_stops_moving(self):
        # the launcher still writes a few lines to its log every five minutes: that isn't progress
        self.begun()
        self.update.sleep = lambda seconds: (self.log.sleep(seconds), self.log.add(answer()),
                                             self.written.__setitem__(0, self.written[0] + 2000))
        self.assertEqual(self.update.wait(), "hint.update_stuck")
        self.assertGreaterEqual(self.log.now, updater.STUCK_AFTER)
        self.assertEqual(self.closed, [1])

    def test_paused_download_is_clicked_on(self):
        self.begun()
        self.log.add(state("download_paused"), after=60)
        self.screen.on_click = lambda screen, hwnd, spot: self.log.add(state("downloading"), after=1)
        self.log.add(state("start_game"), after=900)
        self.assertEqual(self.update.wait(), "done")
        self.assertEqual(self.screen.clicks, [(1, 0.8, 0.85)])

    def test_window_put_up_during_the_update(self):
        self.begun()
        self.log.add(message("更新遊戲失敗，遊戲下載錯誤") + modal(True, "msg_box"), after=100)
        self.assertEqual(self.update.wait(), "hint.update_asks")
        self.assertEqual((self.update.asked, self.screen.clicks, self.screen.enters),
                         ("更新遊戲失敗，遊戲下載錯誤", [], []))

    def test_left_downloading_when_the_run_must_end(self):
        self.begun()
        self.assertEqual(self.update.wait(until=600), updater.RUN_ENDING)
        self.assertEqual(self.closed, [])

    def test_installing_counts_as_moving(self):
        # 2 Nov 20:42:57: 4909 files patched, a line each, and nothing else for a minute
        self.begun()
        self.log.add(state("installing"), after=30)
        self.update.sleep = lambda seconds: (self.log.sleep(seconds), self.log.add(
            line('Execute patch msg:{"cmd":10002,"msg":{"finished_count":1,"total_count":4909}}')
            if self.log.now < 3600 else state("start_game")))
        self.assertEqual(self.update.wait(), "done")
        self.assertGreater(self.log.now, 3600)

    def test_without_the_disk_figures_the_download_folder_tells(self):
        # not elevated: Windows won't say what the launcher wrote
        self.begun()
        self.update._written = lambda: None
        files = [0]
        self.update._folder = lambda: (1, files[0], 0)
        self.update.sleep = lambda seconds: (self.log.sleep(seconds), files.__setitem__(0, files[0] + 1))
        self.log.add(state("start_game"), after=2 * 3600)
        self.assertEqual(self.update.wait(), "done")

    def test_launcher_closed_under_it(self):
        self.begun()
        self.screen.pids = lambda: set()
        self.assertEqual(self.update.wait(), "hint.update_no_window")


class FakeUpdate:
    def __init__(self, found, result="downloading", asked=""):
        self.found, self.result_, self.asked = found, result, asked
        self.was, self.target = "72.0.0", "74.0.1"
        self.calls = []

    def open(self):
        self.calls.append("open")
        return self.found != "cannot open"

    def attach(self):
        self.calls.append("attach")

    def check(self, **waits):
        self.calls.append("check")
        return self.found

    def begin(self):
        self.calls.append("begin")
        return self.result_

    def close(self):
        self.calls.append("close")


class RunTest(unittest.TestCase):
    def setUp(self):
        self.open, self.admin = [], [True]
        patcher = mock.patch.multiple(system, gryphlink_processes=lambda: list(self.open), elevated=lambda: self.admin[0])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.updates = updater.Updates(log=lambda message: None)

    def game(self, path=r"D:\GRYPHLINK\games\Arknights_TC\Arknights.exe", exes=()):
        class Fake(Game):
            id = "arknights"

            def gryphlink_game(self):
                return path

            def game_exes(self):
                return exes
        return Fake({})

    def check(self, update, game=None):
        return self.updates.gryphlink_check(game or self.game(), make=lambda game, path: update)

    def test_other_launchers_games_are_not_its_business(self):
        update = FakeUpdate("update")
        self.assertFalse(self.check(update, self.game(path=None)))
        self.assertEqual(update.calls, [])

    def test_update_is_started_and_waited_for(self):
        update = FakeUpdate("update")
        self.assertTrue(self.check(update))
        self.assertEqual(update.calls, ["open", "check", "begin"])   # not closed: it is downloading
        self.assertIs(self.updates.pending["arknights"], update)

    def test_no_update_closes_the_launcher(self):
        update = FakeUpdate("no_update")
        self.assertTrue(self.check(update))
        self.assertEqual(update.calls, ["open", "check", "close"])
        self.assertEqual((self.updates.pending, self.updates.failed, self.updates.notes), ({}, {}, {}))

    def test_launcher_that_starts_the_game_itself_means_no_update(self):
        # opened with its shortcut's own arguments it may go on to start the game
        killed = []
        with mock.patch.object(system, "kill", killed.extend), \
                mock.patch.object(system, "process_running", lambda name: False):
            update = FakeUpdate("started")
            self.check(update, self.game(exes=("Arknights.exe",)))
        self.assertEqual((update.calls, killed, self.updates.notes), (["open", "check", "close"], ["Arknights.exe"], {}))
        # the player's own game, running before the check, is not closed
        with mock.patch.object(system, "kill", killed.extend), \
                mock.patch.object(system, "process_running", lambda name: True):
            self.check(FakeUpdate("started"), self.game(exes=("Arknights.exe",)))
        self.assertEqual(killed, ["Arknights.exe"])

    def test_its_own_window_goes_into_the_report(self):
        update = FakeUpdate("asking", asked=SELF_UPDATE)
        self.check(update)
        self.assertEqual(update.calls, ["open", "check", "close"])
        self.assertEqual(self.updates.notes, {"arknights": [("note.launcher_asks", {"text": SELF_UPDATE})]})

    def test_update_that_wont_start(self):
        update = FakeUpdate("update", result="hint.update_asks", asked="用戶協議已更新")
        self.check(update)
        self.assertEqual(self.updates.failed, {"arknights": "hint.update_asks"})
        self.assertEqual(self.updates.notes, {"arknights": [("note.launcher_asks", {"text": "用戶協議已更新"})]})

    def test_unreadable_is_said(self):
        for found in ("unknown", "wrong_page", "no_window", "cannot open"):
            self.updates.notes.clear()
            self.check(FakeUpdate(found))
            self.assertEqual(self.updates.notes, {"arknights": [("note.launcher_unread", {})]}, found)

    def test_the_players_open_launcher_is_left_alone(self):
        self.open.append(mock.Mock(pid=77))
        update = FakeUpdate("update")
        self.assertTrue(self.check(update))
        self.assertEqual(update.calls, [])
        # nor when the game's cleanup finds it open afterwards
        with mock.patch.object(self.updates, "_gryphlink", lambda game, path: update):
            self.assertIsNone(self.updates.start_in_run(self.game()))
        self.assertEqual(update.calls, [])

    def test_not_opened_without_administrator_rights(self):
        # starting it then brings up Windows' "allow this app?" question, and it can't be clicked
        self.admin[0] = False
        update = FakeUpdate("update")
        self.assertTrue(self.check(update))
        self.assertEqual(update.calls, [])

    def test_left_open_by_the_game_is_read_not_reopened(self):
        # Arknights' client brings GRYPHLINK up itself when it needs an update
        self.open.append(mock.Mock(pid=88))
        update = FakeUpdate("update")
        with mock.patch.object(self.updates, "_gryphlink", lambda game, path: update):
            self.assertIs(self.updates.start_in_run(self.game()), update)
        self.assertEqual(update.calls, ["attach", "check", "begin"])
        quiet = FakeUpdate("no_update")
        self.updates.pending.clear()
        with mock.patch.object(self.updates, "_gryphlink", lambda game, path: quiet):
            self.assertIsNone(self.updates.start_in_run(self.game()))
        self.assertEqual(quiet.calls, ["attach", "check"])   # the game's own cleanup closes it

    def test_arknights_knows_when_gryphlink_installed_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "GRYPHLINK")
            exe = os.path.join(root, "games", "Arknights_TC", "Arknights.exe")
            os.makedirs(os.path.dirname(exe))
            for path in (exe, os.path.join(root, "Launcher.exe")):
                open(path, "w").close()
            other = os.path.join(tmp, "elsewhere", "Arknights.exe")
            os.makedirs(os.path.dirname(other))
            open(other, "w").close()
            self.assertEqual(system.gryphlink_launcher(exe), os.path.join(root, "Launcher.exe"))
            self.assertEqual(Arknights({"game_path": exe}).gryphlink_game(), exe)
            self.assertIsNone(Arknights({"game_path": other}).gryphlink_game())
            self.assertFalse(Game({}).gryphlink_game())


class ReportTest(unittest.TestCase):
    def report(self, *notes, done=True):
        rep = R.GameReport("arknights")
        rep.add("Recruit", R.OK if done else R.FAIL)
        for key, params in notes:
            rep.note(key, **params)
        return rep

    def test_its_window_is_told_and_asked_for(self):
        rep = self.report(("note.launcher_asks", {"text": SELF_UPDATE}))
        for lang, words in (("zh", "鹰角启动器"), ("en", "GRYPHLINK")):
            text = R.render_game(rep, lang)
            self.assertIn(SELF_UPDATE, text)
            self.assertIn(words, text)
            self.assertEqual(len(R.actions(rep, lang)), 1)
            self.assertIn(words, R.actions(rep, lang)[0])
        self.assertEqual(R.outcome(rep), "warn")

    def test_it_replaces_the_general_update_sentence(self):
        rep = self.report(("note.update_failed", {"reason": "hint.update_asks"}),
                          ("note.launcher_asks", {"text": "用戶協議已更新"}), done=False)
        self.assertEqual(R.actions(rep, "en"), [R.t("en", "action.launcher_asks", game="Arknights")])
        self.assertIn(R.t("zh", "hint.update_asks"), R.render_game(rep, "zh"))

    def test_unread_and_updated_are_only_told(self):
        rep = self.report(("note.launcher_unread", {}),
                          ("note.updated_to_in", {"where": "hint.update_gryphlink", "old": "72.0.0",
                                                  "new": "74.0.1", "minutes": 7}))
        self.assertEqual((R.outcome(rep), R.actions(rep, "zh")), ("ok", []))
        text = R.render_game(rep, "en")
        self.assertIn("Updated first in GRYPHLINK (72.0.0 → 74.0.1, 7 min)", text)

    def test_notes_reach_the_games_report_once(self):
        updates = updater.Updates(log=lambda message: None)
        updates.notes["arknights"] = [("note.launcher_asks", {"text": SELF_UPDATE})]
        rep = self.report()
        runner.launcher_notes(rep, updates, "arknights")
        runner.launcher_notes(rep, updates, "arknights")
        runner.launcher_notes(rep, None, "arknights")
        self.assertEqual(rep.notes, [("note.launcher_asks", {"text": SELF_UPDATE})])


if __name__ == "__main__":
    unittest.main()
