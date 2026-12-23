"""/update and /rollback on a copy run from source: real git, in folders made for the test.
"GitHub" is a bare repository next to the "PC"'s clone."""

import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from gachashift import gitupdate as G

GIT = shutil.which("git")


def git(folder, *args):
    return subprocess.run([GIT, "-c", "user.name=T", "-c", "user.email=t@example.com", "-c",
                           "commit.gpgsign=false", *args], cwd=str(folder), check=True,
                          capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(GIT, "git is not installed")
class Repos(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        self.github, self.dev, self.pc = self.top / "github.git", self.top / "dev", self.top / "pc"
        git(self.top, "init", "--quiet", "--bare", "--initial-branch=main", str(self.github))
        git(self.top, "clone", "--quiet", str(self.github), str(self.dev))
        git(self.dev, "checkout", "--quiet", "-B", "main")
        (self.dev / "gachashift").mkdir()
        (self.dev / ".gitignore").write_text("*.json\n__pycache__/\n")
        self.push("First", {"gachashift/__init__.py": "VALUE = 1\n", "requirements.txt": "requests\n"})
        git(self.top, "clone", "--quiet", str(self.github), str(self.pc))
        self.first = G.head(self.pc)

    def push(self, title, files):
        """A fix written elsewhere and pushed to GitHub."""
        for name, text in files.items():
            (self.dev / name).write_text(text)
        git(self.dev, "add", "-A")
        git(self.dev, "commit", "--quiet", "-m", title)
        git(self.dev, "push", "--quiet", "origin", "main")
        return git(self.dev, "rev-parse", "HEAD")

    def check(self, folder):
        return G.check_code(folder, python=sys.executable, modules=("gachashift",))

    def value(self):
        return (self.pc / "gachashift" / "__init__.py").read_text()


class UpdateTest(Repos):
    def test_nothing_new(self):
        result = G.pull(self.pc, check=self.check)
        self.assertEqual(result["commits"], [])
        self.assertEqual(G.head(self.pc), self.first)
        self.assertIsNone(G.load_state(self.pc))

    def test_new_commits_are_taken_and_listed(self):
        self.push("Blue Archive: a fix", {"gachashift/__init__.py": "VALUE = 2\n"})
        newest = self.push("ZZZ: another", {"gachashift/__init__.py": "VALUE = 3\n"})
        result = G.pull(self.pc, check=self.check)
        self.assertEqual((result["before"], result["after"]), (self.first, newest))
        self.assertEqual([line.split(" ", 1)[1] for line in result["commits"]],
                         ["ZZZ: another", "Blue Archive: a fix"])
        self.assertFalse(result["requirements"])
        self.assertEqual(self.value(), "VALUE = 3\n")
        self.assertEqual(G.describe(self.pc).split(" ", 1)[1], "ZZZ: another")

    def test_the_files_a_run_leaves_are_not_changes(self):
        (self.pc / "config.json").write_text("{}")       # ignored by git
        (self.pc / "notes.txt").write_text("mine")       # not Gachashift's own
        self.push("A fix", {"gachashift/__init__.py": "VALUE = 2\n"})
        self.assertEqual(len(G.pull(self.pc, check=self.check)["commits"]), 1)
        self.assertEqual((self.pc / "config.json").read_text(), "{}")
        self.assertEqual((self.pc / "notes.txt").read_text(), "mine")

    def test_a_file_changed_on_the_pc_stops_it(self):
        self.push("A fix", {"gachashift/__init__.py": "VALUE = 2\n"})
        (self.pc / "gachashift" / "__init__.py").write_text("VALUE = 'mine'\n")
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "local_changes")
        self.assertIn("gachashift/__init__.py", caught.exception.detail)
        self.assertEqual(self.value(), "VALUE = 'mine'\n")
        self.assertEqual(G.head(self.pc), self.first)

    def test_commits_only_on_the_pc(self):
        (self.pc / "gachashift" / "__init__.py").write_text("VALUE = 'mine'\n")
        git(self.pc, "commit", "--quiet", "-am", "Made at the PC")
        mine = G.head(self.pc)
        # ahead of GitHub with nothing new there: nothing to do
        self.assertEqual(G.pull(self.pc, check=self.check)["commits"], [])
        # GitHub went another way: stop, and touch nothing
        self.push("A fix", {"requirements.txt": "requests\npsutil\n"})
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "diverged")
        self.assertEqual(G.head(self.pc), mine)

    def test_code_that_does_not_compile_is_put_back(self):
        self.push("Broken", {"gachashift/__init__.py": "VALUE = (\n"})
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "broken")
        self.assertEqual(G.head(self.pc), self.first)
        self.assertEqual(self.value(), "VALUE = 1\n")
        self.assertIsNone(G.load_state(self.pc))

    def test_code_that_does_not_import_is_put_back(self):
        self.push("Broken", {"gachashift/__init__.py": "import no_such_module_anywhere\n"})
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "broken")
        self.assertIn("no_such_module_anywhere", caught.exception.detail)
        self.assertEqual(G.head(self.pc), self.first)

    def test_github_out_of_reach(self):
        git(self.pc, "remote", "set-url", "origin", str(self.top / "nowhere.git"))
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "git_failed")
        self.assertEqual(G.head(self.pc), self.first)

    def test_a_change_to_requirements_is_said(self):
        self.push("Needs a package", {"requirements.txt": "requests\npsutil\n"})
        self.assertTrue(G.pull(self.pc, check=self.check)["requirements"])

    def test_not_a_clone(self):
        with self.assertRaises(G.GitError) as caught:
            G.pull(self.top, check=self.check)
        self.assertEqual(caught.exception.code, "not_git")
        self.assertFalse(G.from_source(self.top))
        self.assertTrue(G.from_source(self.pc))


class RollbackTest(Repos):
    def test_nothing_to_go_back_to(self):
        with self.assertRaises(G.GitError) as caught:
            G.rollback(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "nothing_to_undo")

    def test_back_to_before_the_last_update_and_forward_again(self):
        self.push("One", {"gachashift/__init__.py": "VALUE = 2\n"})
        newest = self.push("Two", {"gachashift/__init__.py": "VALUE = 3\n"})
        G.pull(self.pc, check=self.check)
        result = G.rollback(self.pc, check=self.check)
        self.assertEqual((result["before"], result["after"]), (newest, self.first))
        self.assertEqual(len(result["commits"]), 2)
        self.assertEqual(self.value(), "VALUE = 1\n")
        with self.assertRaises(G.GitError):       # only one step back
            G.rollback(self.pc, check=self.check)
        self.assertEqual(G.pull(self.pc, check=self.check)["after"], newest)   # /update again
        self.assertEqual(self.value(), "VALUE = 3\n")

    def test_a_file_changed_on_the_pc_stops_it(self):
        self.push("One", {"gachashift/__init__.py": "VALUE = 2\n"})
        G.pull(self.pc, check=self.check)
        (self.pc / "requirements.txt").write_text("mine\n")
        with self.assertRaises(G.GitError) as caught:
            G.rollback(self.pc, check=self.check)
        self.assertEqual(caught.exception.code, "local_changes")
        self.assertEqual(self.value(), "VALUE = 2\n")

    def test_put_back_after_a_listener_that_would_not_start(self):
        self.push("One", {"gachashift/__init__.py": "VALUE = 2\n"})
        result = G.pull(self.pc, check=self.check)
        G.put_back(self.pc, result["before"])
        self.assertEqual(self.value(), "VALUE = 1\n")
        with self.assertRaises(G.GitError):       # already back: nothing for /rollback
            G.rollback(self.pc, check=self.check)


class RealCodeTest(unittest.TestCase):
    def test_this_code_passes_the_check_new_code_must_pass(self):
        root = pathlib.Path(__file__).resolve().parent.parent
        self.assertIsNone(G.check_code(root, python=sys.executable))


if __name__ == "__main__":
    unittest.main()
