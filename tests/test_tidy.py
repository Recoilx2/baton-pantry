import json
import os
import shlex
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

    def run_cli_tidy(self, prs, issues, *extra):
        fakebin = self.base / "bin"
        fakebin.mkdir(exist_ok=True)
        prs_file = self.base / "prs.json"
        prs_file.write_text(json.dumps(prs))
        issues_file = self.base / "issues.json"
        issues_file.write_text(json.dumps(issues))
        (fakebin / "gh").write_text(
            "#!/bin/sh\n"
            f'case "$*" in *"issue view"*) cat {shlex.quote(str(issues_file))} ;; '
            f"*) cat {shlex.quote(str(prs_file))} ;; esac\n")
        (fakebin / "gh").chmod(0o755)
        docs = self.main / "docs" / "agents"
        docs.mkdir(parents=True, exist_ok=True)
        (docs / "labels.json").write_text("{}")
        (docs / "project.json").write_text(json.dumps({"main_branch": "main", "verify_command": "true"}))
        env = {**os.environ, "PATH": f"{fakebin}{os.pathsep}{os.environ.get('PATH', '')}", "BATON_MIRROR": "0"}
        return subprocess.run([sys.executable, str(ROOT / "tools" / "agents" / "ticket.py"), "tidy", *extra],
                              cwd=self.main, text=True, capture_output=True, env=env)

    def test_merged_worktree_moves_work_scratch_and_removes(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "paid-runs").mkdir(parents=True)
        (wt / ".work" / "jobs").mkdir(parents=True)
        (wt / ".work" / "handoff-5.md").write_text("handoff notes")
        (wt / ".work" / "probe.py").write_text("print('probe')")
        (wt / ".work" / "paid-runs" / "5.log").write_text("paid log")
        (wt / ".work" / "jobs" / "verify.log").write_text("job log")
        ctx = FakeCtx(self.main, {5: {"state": "OPEN", "stateReason": ""}})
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
        self.assertTrue(git(self.main, "branch", "--list", "ticket/5-notes"))

    def test_open_ticket_merged_worktree_moves_ticket_scratch(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "tickets" / "5").mkdir(parents=True)
        (wt / ".work" / "tickets" / "5" / "draft.md").write_text("draft")
        ctx = FakeCtx(self.main, {5: {"state": "OPEN", "stateReason": ""}})
        merged = {"ticket/5-notes": {head}}

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=True)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=False)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertFalse(wt.exists())
        self.assertEqual((self.main / ".work" / "tickets" / "5" / "draft.md").read_text(), "draft")

    def test_closed_ticket_worktree_deletes_work_scratch(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "tickets" / "5").mkdir(parents=True)
        (wt / ".work" / "paid-runs").mkdir(parents=True)
        (wt / ".work" / "handoff-5.md").write_text("handoff notes")
        (wt / ".work" / "pr-body-5.md").write_text("new notes")
        (wt / ".work" / "tickets" / "5" / "note.md").write_text("ticket scratch")
        (wt / ".work" / "paid-runs" / "5.log").write_text("paid log")
        (self.main / ".work").mkdir()
        (self.main / ".work" / "pr-body-5.md").write_text("old notes")
        ctx = FakeCtx(self.main, {5: {"state": "CLOSED", "stateReason": "COMPLETED"}})
        merged = {"ticket/5-notes": {head}}

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=True)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=False)
        self.assertEqual([Path(p).resolve() for p in removed], [wt.resolve()])
        self.assertEqual(skipped, [])
        self.assertFalse(wt.exists())
        self.assertFalse((self.main / ".work" / "handoff-5.md").exists())
        self.assertEqual((self.main / ".work" / "pr-body-5.md").read_text(), "old notes")
        self.assertEqual((self.main / ".work" / "paid-runs" / "5.log").read_text(), "paid log")
        self.assertFalse((self.main / ".work" / "tickets" / "5" / "note.md").exists())

    def test_merged_worktree_skips_when_work_scratch_clashes_in_main(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work").mkdir()
        (wt / ".work" / "handoff-5.md").write_text("new notes")
        (self.main / ".work").mkdir()
        (self.main / ".work" / "handoff-5.md").write_text("old notes")
        ctx = FakeCtx(self.main)
        merged = {"ticket/5-notes": {head}}

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=True)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("already in the main worktree: .work/handoff-5.md" in line for line in lines))

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("already in the main worktree: .work/handoff-5.md" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertEqual((wt / ".work" / "handoff-5.md").read_text(), "new notes")
        self.assertEqual((self.main / ".work" / "handoff-5.md").read_text(), "old notes")

    def test_merged_worktree_clash_reports_the_full_relative_path(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "tickets" / "5").mkdir(parents=True)
        (wt / ".work" / "tickets" / "5" / "notes.md").write_text("new notes")
        (self.main / ".work" / "tickets" / "5").mkdir(parents=True)
        (self.main / ".work" / "tickets" / "5" / "notes.md").write_text("old notes")
        ctx = FakeCtx(self.main)
        merged = {"ticket/5-notes": {head}}

        removed, skipped, lines, _ = self.tidy(ctx, merged, dry=True)
        self.assertEqual(removed, [])
        self.assertTrue(any("already in the main worktree: .work/tickets/5/notes.md" in line for line in lines))

    def test_partial_move_failure_reports_full_relative_paths(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work" / "x").mkdir(parents=True)
        (wt / ".work" / "y").mkdir(parents=True)
        (wt / ".work" / "x" / "note.md").write_text("x")
        (wt / ".work" / "y" / "note.md").write_text("y")
        ctx = FakeCtx(self.main)
        merged = {"ticket/5-notes": {head}}
        real_move = tidy.shutil.move

        def fail_second(src, dst):
            if Path(src).parent.name == "y":
                raise OSError("disk full")
            return real_move(src, dst)

        with mock.patch.object(tidy, "merged_pr_heads", return_value=merged), \
                mock.patch.object(tidy, "pr_states", return_value={}), \
                mock.patch.object(tidy.shutil, "move", side_effect=fail_second):
            removed, skipped, lines, _ = tidy.tidy_worktrees(ctx, dry=False)
        self.assertEqual(removed, [])
        self.assertTrue(any("already moved to the main worktree: .work/x/note.md" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertEqual((self.main / ".work" / "x" / "note.md").read_text(), "x")
        self.assertEqual((wt / ".work" / "y" / "note.md").read_text(), "y")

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

    def test_detached_work_worktree_with_unique_commit_is_skipped(self):
        wt = self.add_worktree(self.main / ".work" / "review-13")
        (wt / "unique.txt").write_text("unique\n")
        git(wt, "add", "unique.txt")
        git(wt, "commit", "-q", "-m", "unique commit")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("not reachable" in line for line in lines))
        self.assertTrue(wt.exists())
        self.assertEqual((wt / "unique.txt").read_text(), "unique\n")

    def test_detached_work_worktree_with_commit_only_in_reflog_is_skipped(self):
        wt = self.add_worktree(self.main / ".work" / "review-14")
        (wt / "precious.txt").write_text("precious\n")
        git(wt, "add", "precious.txt")
        git(wt, "commit", "-q", "-m", "precious commit")
        unique = git(wt, "rev-parse", "HEAD")
        git(wt, "reset", "--hard", "main")
        ctx = FakeCtx(self.main)

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=True)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(any("reflog" in line for line in lines))

        removed, skipped, lines, _ = self.tidy(ctx, {}, dry=False)
        self.assertEqual(removed, [])
        self.assertEqual([Path(p).resolve() for p in skipped], [wt.resolve()])
        self.assertTrue(wt.exists())
        self.assertEqual(git(self.main, "cat-file", "-t", unique), "commit")

    def test_cli_tidy_dry_run_reports_merged_worktree_removable(self):
        wt = self.add_worktree(self.base / "worktrees" / "ticket-5-notes", branch="ticket/5-notes")
        head = git(wt, "rev-parse", "HEAD")
        (wt / ".work").mkdir()
        (wt / ".work" / "handoff-5.md").write_text("notes")
        prs = [{"headRefName": "ticket/5-notes", "headRefOid": head, "state": "MERGED"}]
        issues = {"number": 5, "state": "OPEN", "stateReason": "", "body": "", "comments": [], "labels": []}

        res = self.run_cli_tidy(prs, issues, "--dry-run")
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)
        self.assertIn(f"would remove {wt}", res.stdout)
        self.assertNotIn(f"skipped {wt}", res.stdout)
        self.assertTrue(wt.exists())
        self.assertFalse((self.main / ".work" / "handoff-5.md").exists())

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
