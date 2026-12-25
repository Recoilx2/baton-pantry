import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "agents"))

from ticketlib import tidy  # noqa: E402
from ticketlib.github import Runner  # noqa: E402


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    if r.returncode:
        raise AssertionError(f"git {' '.join(args)} failed in {cwd}: {r.stderr or r.stdout}")
    return r.stdout.strip()


class FakeCtx:
    def __init__(self, root, issues=None):
        self.root = Path(root)
        self.r = Runner(self.root)
        self.project = {}
        self.labels = {}
        self.main = "main"
        self._issues = issues or {}

    def issue(self, n):
        return self._issues.get(n, {"state": "OPEN", "stateReason": "", "body": "", "comments": []})


class TidyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.main = self.base / "repo"
        self.main.mkdir()
        git(self.main, "init", "-q")
        git(self.main, "checkout", "-q", "-b", "main")
        git(self.main, "config", "user.email", "test@example.com")
        git(self.main, "config", "user.name", "Test")
        (self.main / ".gitignore").write_text(".work/\n__pycache__/\n")
        (self.main / "README.md").write_text("repo\n")
        git(self.main, "add", ".")
        git(self.main, "commit", "-q", "-m", "initial")

    def add_worktree(self, path, branch=None, base="main"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if branch:
            git(self.main, "worktree", "add", "-q", "-b", branch, str(path), base)
        else:
            git(self.main, "worktree", "add", "-q", "--detach", str(path), base)
        return path

    def tidy(self, ctx, merged, dry):
        with mock.patch.object(tidy, "merged_pr_heads", return_value=merged), \
                mock.patch.object(tidy, "pr_states", return_value={}):
            return tidy.tidy_worktrees(ctx, dry)

    def test_merged_worktree_moves_work_scratch_and_removes(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "paid-runs").mkdir(parents=True)
        (wt / ".work" / "tickets" / "5").mkdir(parents=True)
        (wt / ".work" / "jobs").mkdir(parents=True)
        (wt / ".work" / "handoff-5.md").write_text("handoff notes")
        (wt / ".work" / "probe.py").write_text("print('probe')")
        (wt / ".work" / "paid-runs" / "5.log").write_text("paid log")
        (wt / ".work" / "jobs" / "verify.log").write_text("job log")
        (wt / ".work" / "tickets" / "5" / "note.md").write_text("ticket scratch")
        ctx = FakeCtx(self.main, {5: {"state": "CLOSED", "stateReason": "COMPLETED"}})
        merged = {"ticket/5-notes": {head}}

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=True)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertTrue(any("would remove" in line and wt.name in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertFalse((self.main / ".work" / "handoff-5.md").exists())

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=False)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertFalse(wt.exists())
        self.assertEqual((self.main / ".work" / "handoff-5.md").read_text(), "handoff notes")
        self.assertEqual((self.main / ".work" / "probe.py").read_text(), "print('probe')")
        self.assertEqual((self.main / ".work" / "paid-runs" / "5.log").read_text(), "paid log")
        self.assertFalse((self.main / ".work" / "jobs" / "verify.log").exists())
        self.assertFalse((self.main / ".work" / "tickets" / "5" / "note.md").exists())
        self.assertTrue(git(self.main, "branch", "--list", "ticket/5-notes"))

    def test_merged_worktree_skips_when_work_scratch_clashes_in_main(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work").mkdir()
        (wt / ".work" / "handoff-5.md").write_text("new notes")
        (self.main / ".work").mkdir()
        (self.main / ".work" / "handoff-5.md").write_text("old notes")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {"ticket/5-notes": {head}}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("handoff-5.md" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertEqual((wt / ".work" / "handoff-5.md").read_text(), "new notes")
        self.assertEqual((self.main / ".work" / "handoff-5.md").read_text(), "old notes")

    def test_merged_worktree_with_untracked_file_outside_work_is_skipped(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work").mkdir()
        (wt / ".work" / "handoff-5.md").write_text("notes")
        (wt / "stray.txt").write_text("keep me")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {"ticket/5-notes": {head}}, dry=True)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("stray.txt" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertFalse((self.main / ".work" / "handoff-5.md").exists())

    def test_merged_worktree_with_tracked_edit_is_skipped(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / "README.md").write_text("changed\n")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {"ticket/5-notes": {head}}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("uncommitted changes" in line for line in lines))
        self.assertTrue(wt.exists())

    def test_clean_detached_work_worktree_is_pruned(self):
        wt = self.add_worktree(self.main / ".work" / "review-12")
        (wt / ".work" / "jobs").mkdir(parents=True)
        (wt / ".work" / "jobs" / "verify.log").write_text("job log")
        (wt / "__pycache__").mkdir()
        (wt / "__pycache__" / "x.pyc").write_bytes(b"pyc")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=True)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertTrue(any("would remove" in line and wt.name in line for line in lines))
        self.assertTrue(wt.exists())

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=False)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertFalse(wt.exists())

    def test_dirty_detached_work_worktree_is_skipped(self):
        wt = self.add_worktree(self.main / ".work" / "ship-3")
        (wt / "tests").mkdir()
        (wt / "tests" / "test_demo_tmp.py").write_text("x = 1\n")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("test_demo_tmp.py" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertEqual((wt / "tests" / "test_demo_tmp.py").read_text(), "x = 1\n")

    def test_detached_worktree_outside_work_dir_is_still_skipped(self):
        wt = self.add_worktree(self.base / "worktrees" / "review-1")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("detached HEAD" in line for line in lines))
        self.assertTrue(wt.exists())


if __name__ == "__main__":
    unittest.main()
