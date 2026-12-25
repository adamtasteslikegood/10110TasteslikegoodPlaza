"""Execute workflow scripts against Git graphs and safe reporting fixtures."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/claude-review.yml"


def workflow_script(step_id):
    lines = WORKFLOW.read_text().splitlines()
    for start, line in enumerate(lines):
        if line.strip() != f"id: {step_id}":
            continue
        for index in range(start + 1, len(lines)):
            if lines[index].strip() == "run: |":
                body = []
                for item in lines[index + 1 :]:
                    if item and not item.startswith("          "):
                        break
                    body.append(item[10:] if item else "")
                return "\n".join(body)
    return ""


def workflow_prompt():
    lines = WORKFLOW.read_text().splitlines()
    start = lines.index("          prompt: |")
    body = []
    for item in lines[start + 1 :]:
        if item and not item.startswith("            "):
            break
        body.append(item[12:])
    return "\n".join(body)


class ReviewScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Scope Test")
        self.git("config", "user.email", "scope@example.invalid")
        self.base = self.commit("base")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text("#!/bin/sh\necho unexpected-history-lookup >&2\nexit 99\n")
        gh.chmod(0o755)

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, text=True, stderr=subprocess.PIPE
        ).strip()

    def commit(self, name, content=None):
        (self.repo / name).write_text(name if content is None else content)
        self.git("add", name)
        self.git("commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def has_commit(self, sha, repo=None):
        return (
            subprocess.run(
                ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
                cwd=repo or self.repo,
                capture_output=True,
            ).returncode
            == 0
        )

    def run_scope(self, action="synchronize", before=None, base_sha="", base_ref=""):
        script = workflow_script("scope")
        self.assertTrue(script, "workflow has no scope-selection step")
        output = self.root / "outputs"
        env = dict(os.environ)
        env.update(
            PATH=str(self.bin) + os.pathsep + env["PATH"],
            ACTION=action,
            HEAD_SHA=self.git("rev-parse", "HEAD"),
            BEFORE=self.base if before is None else before,
            BASE_SHA=base_sha,
            BASE_REF=base_ref,
            GITHUB_OUTPUT=str(output),
        )
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("unexpected-history-lookup", result.stderr)
        lines = output.read_text().split("\n")
        return dict(line.split("=", 1) for line in lines if line)

    def test_multi_commit_push_includes_all_new_commits(self):
        self.commit("first-in-push")
        head = self.commit("second-in-push")
        result = self.run_scope()
        self.assertEqual(result["mode"], "delta")
        self.assertEqual(result["range"], f"{self.base}..{head}")

    def test_failed_prior_review_does_not_replay_earlier_push(self):
        previous = self.commit("earlier-failed-review")
        head = self.commit("new-push")
        self.assertEqual(
            self.run_scope(before=previous)["range"], f"{previous}..{head}"
        )

    def test_rewritten_history_uses_net_diff_when_both_objects_exist(self):
        self.git("checkout", "--orphan", "replacement")
        self.git("rm", "-rf", ".")
        head = self.commit("replacement")
        self.assertEqual(self.run_scope()["range"], f"{self.base}..{head}")

    def test_merge_push_uses_delta(self):
        self.git("checkout", "-qb", "side", self.base)
        self.commit("side")
        self.git("checkout", "main")
        self.commit("main-change")
        self.git("merge", "--no-ff", "side", "-m", "merge side")
        self.assertEqual(self.run_scope()["mode"], "delta")

    def test_invalid_missing_zero_and_unavailable_before_fall_back_with_reason(self):
        self.commit("new-push")
        for before in ("", "0" * 40, "f" * 40, "bad; touch injected"):
            with self.subTest(before=before):
                result = self.run_scope(before=before)
                self.assertEqual(result["mode"], "full")
                self.assertEqual(result["range"], "")
                self.assertTrue(result["reason"])
        self.assertFalse((self.repo / "injected").exists())

    def test_non_push_events_review_whole_pr(self):
        self.commit("new-push")
        for action in ("opened", "ready_for_review", "labeled", ""):
            with self.subTest(action=action):
                result = self.run_scope(action=action)
                self.assertEqual(result["mode"], "full")

    def test_identical_before_and_head_skips_model_call(self):
        self.assertEqual(self.run_scope()["mode"], "skip")

    def start_pr(self, *names):
        """Branch `pr` off main with one commit per name; return the PR head."""
        self.git("checkout", "-qb", "pr", self.base)
        for name in names:
            head = self.commit(name)
        return head

    def advance_base(self, *files):
        self.git("checkout", "-q", "main")
        for name, content in files:
            self.commit(name, content)
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "pr")
        return base

    def test_ordinary_push_with_known_base_keeps_latest_push_scope(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        head = self.commit("pr-second")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))

    def test_base_merge_touching_no_pr_path_skips_model_call(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        head = self.git("rev-parse", "HEAD")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("skip", f"{before}..{head}", "base_sync_only"),
        )
        self.assertEqual(result["path_count"], "0")

    def test_base_merge_conflict_resolution_keeps_only_pr_paths(self):
        before = self.start_pr("pr-file")
        self.commit("CHANGELOG.md", "pr entry\n")
        before = self.git("rev-parse", "HEAD")
        base = self.advance_base(
            ("base-only", "base"), ("CHANGELOG.md", "base entry\n")
        )
        merge = subprocess.run(
            ["git", "merge", "-q", "main", "-m", "merge base"],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(merge.returncode, 0, "fixture expects a conflict")
        (self.repo / "CHANGELOG.md").write_text("base entry\npr entry\n")
        self.git("add", "CHANGELOG.md")
        self.git("commit", "-qm", "merge base")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["reason"]), ("delta", "base_sync_pr_paths")
        )
        self.assertEqual(json.loads(result["paths"]), ["CHANGELOG.md"])
        self.assertEqual(result["path_count"], "1")
        self.assertEqual(result["fork"], base)
        self.assertEqual(result["prior_fork"], self.base)

    def test_mixed_push_keeps_new_pr_commits_with_merge(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.commit("pr new file")
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_sync_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["pr new file"])

    def test_pr_deletion_completing_a_rename_is_kept_with_a_merge(self):
        body = "".join(f"line {number}\n" for number in range(40))
        fork = self.commit("a.py", body)
        self.git("checkout", "-qb", "pr", fork)
        before = self.commit("b.py", body)
        base = self.advance_base(("base-only", "base"))
        self.git("rm", "-q", "a.py")
        self.git("commit", "-qm", "delete a.py")
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_sync_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["a.py"])

    def test_base_merge_resolution_dropping_pr_change_keeps_that_path(self):
        self.start_pr("pr-file")
        before = self.commit("CHANGELOG.md", "pr entry\n")
        base = self.advance_base(("CHANGELOG.md", "base entry\n"))
        merge = subprocess.run(
            ["git", "merge", "-q", "main", "-m", "merge base"],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(merge.returncode, 0, "fixture expects a conflict")
        (self.repo / "CHANGELOG.md").write_text("base entry\n")
        self.git("add", "CHANGELOG.md")
        self.git("commit", "-qm", "merge base")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["reason"]), ("delta", "base_sync_pr_paths")
        )
        self.assertEqual(json.loads(result["paths"]), ["CHANGELOG.md"])
        self.assertEqual((result["fork"], result["prior_fork"]), (base, self.base))

    def test_rebase_dropping_a_pr_edit_keeps_that_path(self):
        fork = self.commit("shared", "original\n")
        self.git("checkout", "-qb", "pr", fork)
        kept = self.commit("pr-file")
        before = self.commit("shared", "pr edit\n")
        base = self.advance_base(("base-only", "base"), ("shared", "base edit\n"))
        self.git("reset", "-q", "--hard", base)
        self.git("cherry-pick", kept)
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("diff", "--name-only", base, head), "pr-file")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "base_sync_pr_paths"),
        )
        self.assertEqual(json.loads(result["paths"]), ["shared"])
        self.assertEqual((result["fork"], result["prior_fork"]), (base, fork))

    def test_selected_path_with_pathspec_magic_stays_one_literal_filename(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        name = ":(exclude)pr-file"
        (self.repo / name).write_text("pr")
        self.git("--literal-pathspecs", "add", name)
        self.git("commit", "-qm", "magic name")
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_sync_pr_paths")
        self.assertEqual(json.loads(result["paths"]), [name])
        scoped = ("diff", "--name-only", result["range"], "--", name)
        self.assertEqual(self.git("--literal-pathspecs", *scoped), name)
        self.assertIn("base-only", self.git(*scoped).splitlines())

    def test_failed_path_comparison_never_reports_a_verified_empty_scope(self):
        self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        before = self.commit("pr-after-merge")
        self.git("reset", "-q", "--hard", "HEAD~2")
        head = self.git("rev-parse", "HEAD")
        tree = self.git("rev-parse", f"{base}^{{tree}}")
        (self.repo / ".git/objects" / tree[:2] / tree[2:]).unlink()
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))
        self.assertEqual((result["fork"], result["prior_fork"]), ("", ""))

    def test_failed_path_sort_never_reports_a_verified_empty_scope(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        head = self.git("rev-parse", "HEAD")
        sort = self.bin / "sort"
        sort.write_text("#!/bin/sh\nexit 1\n")
        sort.chmod(0o755)
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))

    def rewind_dropping_a_byte_named_pr_file(self, raw):
        self.start_pr("pr-file")
        base = self.advance_base(("bad-\ufffd", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        blob = self.git("rev-parse", "HEAD:pr-file")
        name = os.fsdecode(b"bad-" + raw)
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
        self.git("commit", "-qm", "byte name")
        before = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~2")
        head = self.git("rev-parse", "HEAD")
        return before, head, self.run_scope(before=before, base_sha=base)

    def test_selected_path_that_is_not_utf8_keeps_the_unscoped_delta(self):
        before, head, result = self.rewind_dropping_a_byte_named_pr_file(b"\xff")
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))
        self.assertEqual((result["fork"], result["prior_fork"]), ("", ""))

    def test_selected_path_past_the_last_code_point_keeps_the_unscoped_delta(self):
        before, head, result = self.rewind_dropping_a_byte_named_pr_file(
            b"\xf4\x90\x80\x80"
        )
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))
        self.assertEqual((result["fork"], result["prior_fork"]), ("", ""))

    def test_selected_path_at_the_last_code_point_stays_in_scope(self):
        _, _, result = self.rewind_dropping_a_byte_named_pr_file("\U0010ffff".encode())
        self.assertEqual(result["reason"], "base_rewind_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["bad-\U0010ffff"])

    def rewind_dropping_pr_files(self, names):
        self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        for name in names:
            (self.repo / name).write_text("pr")
        self.git("add", "-A")
        self.git("commit", "-qm", "many names")
        before = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~2")
        head = self.git("rev-parse", "HEAD")
        return before, head, self.run_scope(before=before, base_sha=base)

    def test_non_ascii_name_past_a_4k_read_boundary_is_passed_on_unchanged(self):
        names = [f"{index:02d}" + "a" * 253 for index in range(15)]
        names += ["15" + "a" * 198, "16" + "z" * 51 + "\u00e9"]
        joined = "\0".join(names).encode()
        self.assertEqual(joined.index("\u00e9".encode()), 4094)
        _, _, result = self.rewind_dropping_pr_files(names)
        self.assertEqual(result["reason"], "base_rewind_pr_paths")
        self.assertEqual(json.loads(result["paths"]), names)

    def test_selected_paths_too_long_for_one_prompt_keep_the_unscoped_delta(self):
        names = [f"{index:04d}-" + "n" * 105 for index in range(600)]
        self.assertGreater(len(json.dumps(names, separators=(",", ":"))), 65536)
        prompt = len(workflow_prompt().encode())
        self.assertLess(prompt + 65536, 131072)
        before, head, result = self.rewind_dropping_pr_files(names)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))
        self.assertEqual((result["fork"], result["prior_fork"]), ("", ""))

    def test_selected_paths_are_bounded_as_the_escaped_string_the_action_gets(self):
        names = ["\\" * 200 + f"{index:03d}" for index in range(100)]
        listed = json.dumps(names, separators=(",", ":"))
        self.assertLess(len(listed), 65536)
        self.assertGreater(len(json.dumps(listed)), 65536)
        before, head, result = self.rewind_dropping_pr_files(names)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))

    def test_selected_paths_are_bounded_as_ascii_escaped_json(self):
        names = ["\u0085" * 120 + f"{index:03d}" for index in range(200)]
        listed = json.dumps(names, ensure_ascii=False, separators=(",", ":"))
        self.assertLess(len(json.dumps(listed, ensure_ascii=False).encode()), 65536)
        self.assertGreater(len(json.dumps(listed)), 131072)
        before, head, result = self.rewind_dropping_pr_files(names)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "latest_push_only"),
        )
        self.assertEqual((result["paths"], result["path_count"]), ("[]", "0"))

    def test_rewind_dropping_a_submodule_pin_the_pr_says_to_ignore_keeps_it(self):
        self.git("checkout", "-qb", "pr", self.base)
        (self.repo / ".gitmodules").write_text(
            '[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n'
        )
        self.git("add", ".gitmodules")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},sub")
        self.git("commit", "-qm", "pin")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        self.git("update-index", "--cacheinfo", f"160000,{base},sub")
        self.git("commit", "-qm", "bump pin")
        before = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~2")
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("diff", "--name-only", before, head), "base-only")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "base_rewind_pr_paths"),
        )
        self.assertEqual(json.loads(result["paths"]), ["sub"])

    def test_rewind_dropping_a_bump_of_a_base_submodule_pin_keeps_it(self):
        (self.repo / ".gitmodules").write_text(
            '[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n'
        )
        self.git("add", ".gitmodules")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},sub")
        self.git("commit", "-qm", "pin on the base")
        fork = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "pr")
        head = self.commit("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        self.git("update-index", "--cacheinfo", f"160000,{base},sub")
        self.git("commit", "-qm", "bump pin")
        before = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", head)
        self.assertEqual(self.git("diff", "--name-only", fork, head), "pr-file")
        self.assertEqual(self.git("diff", "--name-only", base, before), "pr-file")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "base_rewind_pr_paths"),
        )
        self.assertEqual(json.loads(result["paths"]), ["sub"])
        self.assertEqual((result["fork"], result["prior_fork"]), (fork, base))

    def test_scope_step_imports_nothing_from_the_pr_checkout(self):
        self.start_pr("pr-file")
        planted = 'raise SystemExit("PR code ran in the scope step")\n'
        for module in ("json.py", "re.py"):
            self.commit(module, planted)
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        before = self.commit("pr-after-merge")
        self.git("reset", "-q", "--hard", "HEAD~2")
        self.assertTrue((self.repo / "json.py").exists())
        self.assertTrue((self.repo / "re.py").exists())
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_rewind_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["pr-after-merge"])

    def test_selected_paths_just_under_the_prompt_bound_stay_in_scope(self):
        names = [f"{index:04d}-" + "n" * 105 for index in range(560)]
        self.assertLess(
            len(json.dumps(json.dumps(names, separators=(",", ":")))), 65536
        )
        _, _, result = self.rewind_dropping_pr_files(names)
        self.assertEqual(result["reason"], "base_rewind_pr_paths")
        self.assertEqual(json.loads(result["paths"]), names)
        self.assertEqual(result["path_count"], "560")

    def test_selected_file_replaced_by_a_base_directory_stays_one_name(self):
        before = self.start_pr("pkg")
        self.git("checkout", "-q", "main")
        (self.repo / "pkg").mkdir()
        base = self.commit("pkg/base-only", "base")
        self.git("checkout", "-q", "pr")
        tree = self.git("rev-parse", f"{base}^{{tree}}")
        head = self.git(
            "commit-tree", tree, "-p", before, "-p", base, "-m", "take the base side"
        )
        self.git("reset", "-q", "--hard", head)
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_sync_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["pkg"])
        listed = self.git(
            "--literal-pathspecs", "diff", "--name-only", result["range"], "--", "pkg"
        )
        self.assertEqual(listed.splitlines(), ["pkg", "pkg/base-only"])

    def test_rewind_past_an_earlier_base_merge_keeps_only_pr_paths(self):
        self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        before = self.commit("pr-after-merge")
        self.git("reset", "-q", "--hard", "HEAD~2")
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(
            sorted(self.git("diff", "--name-only", before, head).splitlines()),
            ["base-only", "pr-after-merge"],
        )
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("delta", f"{before}..{head}", "base_rewind_pr_paths"),
        )
        self.assertEqual(json.loads(result["paths"]), ["pr-after-merge"])
        self.assertEqual((result["fork"], result["prior_fork"]), (self.base, base))

    def test_rewind_removing_only_base_files_skips_model_call(self):
        self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        before = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~1")
        head = self.git("rev-parse", "HEAD")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("skip", f"{before}..{head}", "base_rewind_only"),
        )
        self.assertEqual(result["path_count"], "0")

    def push_rewind(self):
        """Publish a PR branch with a base merge, then force-push it back."""
        self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        merged = self.git("rev-parse", "HEAD")
        before = self.commit("pr-after-merge")
        remote = self.root / "remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "main", "pr")
        self.git("reset", "-q", "--hard", "HEAD~2")
        self.git("push", "-q", "--force", "origin", "pr")
        return base, merged, before

    def fresh_clone(self, name, previous, *options):
        """Work in a new clone of the remote that lacks the previous head."""
        clone = self.root / name
        subprocess.run(
            [
                "git",
                "-c",
                "protocol.file.allow=always",
                "clone",
                "-q",
                "--no-local",
                *options,
                "--branch",
                "pr",
                str(self.root / "remote.git"),
                str(clone),
            ],
            check=True,
        )
        self.repo = clone
        self.assertFalse(self.has_commit(previous), "fixture expects a fresh clone")

    def test_fresh_checkout_fetches_discarded_head_for_rewind(self):
        base, merged, before = self.push_rewind()
        self.fresh_clone("clone", before)
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_rewind_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["pr-after-merge"])
        self.assertTrue(self.has_commit(before))
        self.fresh_clone("second-clone", merged)
        result = self.run_scope(before=merged, base_sha=base)
        self.assertEqual(
            (result["mode"], result["reason"]), ("skip", "base_rewind_only")
        )
        self.assertTrue(self.has_commit(merged))

    def test_fresh_checkout_reviews_whole_pr_when_server_lacks_discarded_head(self):
        base, _, _ = self.push_rewind()
        self.git("checkout", "-q", "--detach")
        unpushed = self.commit("never-pushed")
        self.fresh_clone("clone", unpushed)
        result = self.run_scope(before=unpushed, base_sha=base)
        self.assertEqual(
            (result["mode"], result["range"], result["reason"]),
            ("full", "", "previous_head_object_unavailable"),
        )
        self.assertFalse(self.has_commit(unpushed))

    def test_previous_head_fetch_leaves_submodule_remote_alone(self):
        allow = ("-c", "protocol.file.allow=always")
        sub_remote = self.root / "sub.git"
        subprocess.run(
            ["git", "init", "--bare", "-q", "-b", "main", str(sub_remote)], check=True
        )
        self.git("push", "-q", str(sub_remote), "main")
        self.git(*allow, "submodule", "--quiet", "add", sub_remote.as_uri(), "sub")
        self.git("commit", "-qm", "add submodule")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "pr")
        pinned = self.git("commit-tree", "-m", "pinned", f"{self.base}^{{tree}}")
        self.git("push", "-q", str(sub_remote), f"{pinned}:refs/discarded/pinned")
        self.git("update-index", "--cacheinfo", f"160000,{pinned},sub")
        self.git("commit", "-qm", "bump submodule")
        before = self.git("rev-parse", "HEAD")
        remote = self.root / "remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "main", "pr")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.git("push", "-q", "--force", "origin", "pr")
        head = self.git("rev-parse", "HEAD")
        self.fresh_clone("clone", before, "--recurse-submodules")
        submodule = self.repo / "sub"
        self.assertTrue(self.has_commit(self.base, submodule))
        self.assertFalse(self.has_commit(pinned, submodule))
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(
            (result["range"], result["reason"]),
            (f"{before}..{head}", "latest_push_only"),
        )
        self.assertFalse(self.has_commit(pinned, submodule))

    def test_rebase_onto_base_is_scoped_like_a_merge(self):
        before = self.start_pr("pr-file")
        base = self.advance_base(("base-only", "base"))
        self.git("rebase", "-q", "main")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual((result["mode"], result["reason"]), ("skip", "base_sync_only"))
        self.commit("pr-file", "changed while rebased")
        result = self.run_scope(before=before, base_sha=base)
        self.assertEqual(result["reason"], "base_sync_pr_paths")
        self.assertEqual(json.loads(result["paths"]), ["pr-file"])

    def test_remote_base_ref_is_preferred_over_stale_base_sha(self):
        before = self.start_pr("pr-file")
        stale = self.base
        base = self.advance_base(("base-only", "base"))
        self.git("update-ref", "refs/remotes/origin/main", base)
        self.git("merge", "-q", "--no-ff", "main", "-m", "merge base")
        result = self.run_scope(before=before, base_sha=stale, base_ref="main")
        self.assertEqual(result["reason"], "base_sync_only")
        result = self.run_scope(before=before, base_sha=stale)
        self.assertEqual(result["reason"], "latest_push_only")


class ReviewPromptTests(unittest.TestCase):
    def branch(self, reason):
        for paragraph in workflow_prompt().split("\n\n"):
            if paragraph.startswith(f"When the scope reason is {reason},"):
                return " ".join(paragraph.split())
        self.fail(f"prompt has no {reason} branch")

    def selected_paths(self):
        opening = "When the scope reason is base_sync_pr_paths or base_rewind_pr_paths,"
        for paragraph in workflow_prompt().split("\n\n"):
            if paragraph.startswith(opening):
                return " ".join(paragraph.split())
        self.fail("prompt has no selected-paths paragraph")

    def test_selected_paths_are_written_into_the_prompt_once(self):
        paths = "${{ steps.scope.outputs.paths }}"
        self.assertEqual(workflow_prompt().count(paths), 1)
        text = self.selected_paths()
        self.assertIn(paths, text)
        self.assertIn("untrusted filenames", text)
        self.assertIn("Each name is one exact file", text)
        self.assertIn("selected only if the array lists them too", text)
        self.assertIn("--ignore-submodules=none keeps a submodule pin", text)

    def test_path_scoped_branches_compare_selected_paths_before_and_after(self):
        scope = "${{ steps.scope.outputs.%s }}"
        for reason in ("base_sync_pr_paths", "base_rewind_pr_paths"):
            with self.subTest(reason=reason):
                text = self.branch(reason)
                self.assertIn("for the selected paths above", text)
                for revisions in (
                    scope % "range",
                    scope % "fork" + "..HEAD",
                    scope % "prior_fork" + "..${{ github.event.before }}",
                ):
                    self.assertIn(
                        f"diff --ignore-submodules=none {revisions} -- <path>", text
                    )

    def test_path_scoped_branches_treat_filenames_as_literal_untrusted_data(self):
        for reason in ("base_sync_pr_paths", "base_rewind_pr_paths"):
            with self.subTest(reason=reason):
                text = self.branch(reason)
                scoped = list(re.finditer("-- <path>", text))
                self.assertGreaterEqual(len(scoped), 3)
                for match in scoped:
                    command = text[text.rindex("git ", 0, match.start()) : match.end()]
                    self.assertTrue(
                        command.startswith("git --literal-pathspecs "), command
                    )


class ReviewModelTests(unittest.TestCase):
    def test_only_owner_approved_reviewer_models_are_selected(self):
        script = workflow_script("pick")
        with tempfile.TemporaryDirectory() as root:
            for configured, expected in (
                ("", "claude-sonnet-5-5"),
                ("claude-sonnet-5-5", "claude-sonnet-5-5"),
                ("claude-opus-4-6", "claude-opus-4-6"),
                ("claude-opus-4-7", "claude-sonnet-5-5"),
                ("bad\nmodel", "claude-sonnet-5-5"),
            ):
                with self.subTest(configured=configured):
                    output = Path(root) / "output"
                    output.write_text("")
                    result = subprocess.run(
                        ["bash", "-e", "-o", "pipefail", "-c", script],
                        env=dict(
                            os.environ,
                            CLAUDE_REVIEW_MODEL=configured,
                            GITHUB_OUTPUT=str(output),
                        ),
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(output.read_text(), f"model={expected}\n")


class ReviewPolicyTests(unittest.TestCase):
    def test_policy_uses_separate_limits_and_fresh_private_config(self):
        script = workflow_script("policy")
        self.assertTrue(script)
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "outputs"
            stale = Path(root) / "claude-execution-output.json"
            directories = []
            for mode, expected in (
                ("full", ("high", "20", "8", "3")),
                ("delta", ("low", "8", "4", "1")),
            ):
                output.write_text("")
                stale.write_text("old SDK execution must not certify this run")
                result = subprocess.run(
                    ["bash", "-e", "-o", "pipefail", "-c", script],
                    env=dict(
                        os.environ,
                        RUNNER_TEMP=root,
                        GITHUB_OUTPUT=str(output),
                        MODE=mode,
                        FULL_EFFORT="high",
                        FULL_TURNS="20",
                        FULL_MINUTES="8",
                        FULL_BUDGET_USD="3",
                        DELTA_EFFORT="low",
                        DELTA_TURNS="8",
                        DELTA_MINUTES="4",
                        DELTA_BUDGET_USD="1",
                    ),
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                values = dict(
                    line.split("=", 1) for line in output.read_text().splitlines()
                )
                self.assertEqual(
                    tuple(
                        values[key] for key in ("effort", "turns", "minutes", "budget")
                    ),
                    expected,
                )
                config = Path(values["config_dir"])
                self.assertEqual(config.stat().st_mode & 0o777, 0o700)
                self.assertEqual(list(config.iterdir()), [])
                self.assertFalse(stale.exists())
                directories.append(config)
            self.assertNotEqual(*directories)


class ReviewReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(
            "#!/usr/bin/env python3\n"
            "import json,os,pathlib,sys\n"
            "with open(os.environ['REPORT_CALLS'],'a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
            "if os.environ.get('REPORT_GH_FAIL'): sys.exit(1)\n"
            "if '--input' in sys.argv:\n"
            " p=pathlib.Path(sys.argv[sys.argv.index('--input')+1])\n"
            " pathlib.Path(os.environ['REPORT_PAYLOAD']).write_text(p.read_text())\n"
            " print('{}')\n"
            "elif any('/pulls/' in arg for arg in sys.argv):\n"
            " print(json.dumps({'state':'open','head':{'sha':os.environ.get('REPORT_CURRENT_HEAD',os.environ['HEAD_SHA']),'repo':{'full_name':os.environ['GITHUB_REPOSITORY']}}}))\n"
            "else: print(os.environ.get('REPORT_COMMENTS','[]'))\n"
        )
        gh.chmod(0o755)

    def run_report(self, messages=None, malformed=False, **overrides):
        script = workflow_script("report")
        self.assertTrue(script, "workflow lacks deterministic report step")
        (self.root / "step-summary").write_text("")
        (self.root / "outputs").write_text("")
        (self.root / "payload").unlink(missing_ok=True)
        execution = self.root / "claude-execution-output.json"
        execution.unlink(missing_ok=True)
        if messages is not None:
            execution.write_text(json.dumps(messages))
        if malformed:
            execution.write_text("malformed SECRET_RAW_TASK")
        env = dict(os.environ)
        env.update(
            PATH=str(self.bin) + os.pathsep + env["PATH"],
            RUNNER_TEMP=str(self.root),
            GITHUB_OUTPUT=str(self.root / "outputs"),
            GITHUB_STEP_SUMMARY=str(self.root / "step-summary"),
            GITHUB_REPOSITORY="owner/project",
            GITHUB_RUN_ID="123",
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_SERVER_URL="https://github.com",
            PR_NUMBER="42",
            HEAD_SHA="1" * 40,
            BASE_SHA="2" * 40,
            MODE="delta",
            RANGE="3" * 40 + ".." + "1" * 40,
            SCOPE_REASON="push delta",
            MODEL="claude-sonnet-5-5",
            AUTH_PRESENT="true",
            REVIEW_OUTCOME="failure",
            REVIEW_CONCLUSION="failure",
            EXECUTION_FILE="",
            REPORT_CALLS=str(self.root / "calls"),
            REPORT_PAYLOAD=str(self.root / "payload"),
        )
        env.update(overrides)
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = dict(
            line.split("=", 1)
            for line in (self.root / "outputs").read_text().splitlines()
        )
        artifact = Path(output["artifact_dir"])
        summary = (artifact / "summary.md").read_text()
        diagnostics = json.loads((artifact / "diagnostics.json").read_text())
        all_output = summary + json.dumps(diagnostics) + result.stdout + result.stderr
        self.assertNotIn("SECRET_RAW_TASK", all_output)
        self.assertNotIn("secret-tool-input", all_output)
        self.assertTrue((self.root / "step-summary").read_text().startswith(summary))
        if (self.root / "payload").exists():
            payload = json.loads((self.root / "payload").read_text())
            self.assertEqual(payload["body"], summary)
        return diagnostics, summary, result

    def terminal(self, subtype="success", **extra):
        return dict(
            type="result",
            subtype=subtype,
            is_error=subtype != "success",
            num_turns=9,
            duration_ms=1200,
            total_cost_usd=1.2,
            result="SECRET_RAW_TASK",
            errors=["SECRET_RAW_TASK"],
            **extra,
        )

    def test_turn_and_budget_exhaustion_preserve_safe_stats_and_tool_names(self):
        for subtype in ("error_max_turns", "error_max_budget_usd"):
            with self.subTest(subtype=subtype):
                messages = [
                    {
                        "type": "assistant",
                        "message": {
                            "model": "claude-sonnet-5-5",
                            "content": [
                                {"type": "text", "text": "SECRET_RAW_TASK"},
                                {
                                    "type": "tool_use",
                                    "name": "Bash",
                                    "input": {"command": "secret-tool-input"},
                                },
                            ],
                        },
                    },
                    self.terminal(subtype),
                ]
                data, summary, _ = self.run_report(messages)
                self.assertEqual(data["status"], "incomplete")
                self.assertEqual(data["terminal"]["subtype"], subtype)
                self.assertEqual(data["terminal"]["num_turns"], 9)
                self.assertEqual(data["trace"][0]["tools"], ["Bash"])
                self.assertIn("only this range", summary)

    def test_success_requires_action_and_terminal_success(self):
        data, summary, _ = self.run_report(
            [self.terminal()], REVIEW_OUTCOME="success", REVIEW_CONCLUSION="success"
        )
        self.assertEqual(data["status"], "completed")
        self.assertIn("does not certify earlier PR changes", summary)

    def test_green_validation_skip_is_not_a_completed_review(self):
        data, _, _ = self.run_report(REVIEW_OUTCOME="success", REVIEW_CONCLUSION="")
        self.assertEqual(data["status"], "incomplete")
        self.assertEqual(data["execution"], "missing")

    def test_timeout_missing_file_reports_unknown_measurements(self):
        data, summary, _ = self.run_report()
        self.assertEqual(data["status"], "incomplete")
        self.assertEqual(data["execution"], "missing")
        self.assertIn("unknown", summary)

    def test_malformed_execution_does_not_leak_parse_exception(self):
        data, _, _ = self.run_report(malformed=True)
        self.assertEqual(data["execution"], "malformed")
        self.assertEqual(data["status"], "incomplete")

    def test_missing_credentials_and_identical_head_are_explicit_skips(self):
        data, _, _ = self.run_report(AUTH_PRESENT="false", REVIEW_OUTCOME="skipped")
        self.assertEqual(data["status"], "skipped_missing_credentials")
        data, _, _ = self.run_report(MODE="skip", REVIEW_OUTCOME="skipped")
        self.assertEqual(data["status"], "skipped_identical_head")

    def test_base_sync_only_push_is_a_named_skip_with_its_range(self):
        data, summary, _ = self.run_report(
            MODE="skip",
            SCOPE_REASON="base_sync_only",
            PATH_COUNT="0",
            REVIEW_OUTCOME="skipped",
        )
        self.assertEqual(data["status"], "skipped_base_sync_only")
        self.assertEqual(data["range"], "3" * 40 + ".." + "1" * 40)
        self.assertIn("no model review ran", summary)

    def test_base_rewind_only_push_is_a_named_skip_with_its_range(self):
        data, summary, _ = self.run_report(
            MODE="skip",
            SCOPE_REASON="base_rewind_only",
            PATH_COUNT="0",
            REVIEW_OUTCOME="skipped",
        )
        self.assertEqual(data["status"], "skipped_base_rewind_only")
        self.assertEqual(data["range"], "3" * 40 + ".." + "1" * 40)
        self.assertIn("rewound the branch", summary)
        self.assertIn("no model review ran", summary)

    def test_base_rewind_review_says_it_was_limited_to_pr_paths(self):
        data, summary, _ = self.run_report(
            [self.terminal()],
            SCOPE_REASON="base_rewind_pr_paths",
            PATH_COUNT="1",
            REVIEW_OUTCOME="success",
            REVIEW_CONCLUSION="success",
        )
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["scope_reason"], "base_rewind_pr_paths")
        self.assertIn("rewound the branch", summary)
        self.assertIn("limited to the 1 path(s)", summary)

    def test_base_sync_review_says_it_was_limited_to_pr_paths(self):
        data, summary, _ = self.run_report(
            [self.terminal()],
            SCOPE_REASON="base_sync_pr_paths",
            PATH_COUNT="2",
            REVIEW_OUTCOME="success",
            REVIEW_CONCLUSION="success",
        )
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["pr_path_count"], 2)
        self.assertIn("limited to the 2 path(s)", summary)
        self.assertIn("no verdict on the base branch", summary)
        data, summary, _ = self.run_report(
            SCOPE_REASON="base_sync_pr_paths", PATH_COUNT="2; rm"
        )
        self.assertIsNone(data["pr_path_count"])
        self.assertIn("unknown number of", summary)

    def test_path_scope_note_claims_neither_a_review_nor_what_moved_the_base(self):
        for reason, claim in (
            ("base_sync_pr_paths", "may be mostly other PRs' work"),
            ("base_rewind_pr_paths", "may remove other PRs' work"),
        ):
            with self.subTest(reason=reason):
                data, summary, _ = self.run_report(
                    SCOPE_REASON=reason,
                    PATH_COUNT="1",
                    AUTH_PRESENT="false",
                    REVIEW_OUTCOME="skipped",
                )
                self.assertEqual(data["status"], "skipped_missing_credentials")
                self.assertIn(claim, summary)
                self.assertNotIn("review was limited", summary)
                self.assertIn("paths selected for review were limited", summary)
                self.assertIn(
                    "completed, was explicitly skipped or is incomplete", summary
                )
        for reason in ("base_rewind_pr_paths", "base_rewind_only"):
            with self.subTest(reason=reason):
                _, summary, _ = self.run_report(
                    MODE="skip" if reason.endswith("_only") else "delta",
                    SCOPE_REASON=reason,
                    PATH_COUNT="0",
                    REVIEW_OUTCOME="skipped",
                )
                self.assertIn("moved the PR's merge base", summary)
                self.assertIn("or a rebase onto an older base", summary)

    def test_incomplete_path_scoped_run_does_not_claim_the_model_ran(self):
        for reason in ("base_sync_pr_paths", "base_rewind_pr_paths"):
            for messages, overrides in (
                (None, dict(REVIEW_OUTCOME="success", REVIEW_CONCLUSION="")),
                ([self.terminal("error_max_turns")], {}),
            ):
                with self.subTest(reason=reason, execution=messages is not None):
                    data, summary, _ = self.run_report(
                        messages, SCOPE_REASON=reason, PATH_COUNT="1", **overrides
                    )
                    self.assertEqual(data["status"], "incomplete")
                    self.assertIn("selected for review were limited", summary)
                    self.assertIn(
                        "incomplete does not confirm whether the model ran", summary
                    )
                    self.assertNotIn("says whether a model review ran", summary)
                    self.assertNotIn("reports a completed review", summary)
                    self.assertNotIn("review was limited", summary)

    def test_invalid_context_never_posts_comment_but_still_writes_artifacts(self):
        data, _, _ = self.run_report(PR_NUMBER="", HEAD_SHA="")
        self.assertEqual(data["status"], "skipped_invalid_context")
        self.assertFalse((self.root / "calls").exists())

    def test_existing_workflow_comment_is_updated(self):
        comments = [
            [
                {
                    "id": 77,
                    "body": "<!-- claude-review-workflow-status -->\nold",
                    "user": {"login": "github-actions[bot]"},
                }
            ]
        ]
        self.run_report(REPORT_COMMENTS=json.dumps(comments))
        calls = (self.root / "calls").read_text()
        self.assertIn("PATCH", calls)
        self.assertIn("issues/comments/77", calls)

    def test_comment_failure_is_visible_and_does_not_change_review_status(self):
        data, _, result = self.run_report(REPORT_GH_FAIL="1")
        self.assertEqual(data["status"], "incomplete")
        self.assertIn("::warning::", result.stdout)

    def test_non_array_execution_is_malformed(self):
        data, _, _ = self.run_report({"result": "SECRET_RAW_TASK"})
        self.assertEqual(data["execution"], "malformed")

    def test_explicit_execution_output_path_is_used(self):
        execution = self.root / "custom-execution.json"
        execution.write_text(json.dumps([self.terminal()]))
        data, _, _ = self.run_report(
            EXECUTION_FILE=str(execution),
            REVIEW_OUTCOME="success",
            REVIEW_CONCLUSION="success",
        )
        self.assertEqual(data["status"], "completed")

    def test_extremely_large_usage_value_is_omitted_without_losing_report(self):
        terminal = self.terminal()
        terminal["num_turns"] = 10**400
        data, _, _ = self.run_report([terminal])
        self.assertNotIn("num_turns", data["terminal"])

    def test_newer_pr_head_prevents_stale_status_overwrite(self):
        _, _, result = self.run_report(REPORT_CURRENT_HEAD="9" * 40)
        self.assertFalse((self.root / "payload").exists())
        self.assertIn("head moved", (self.root / "step-summary").read_text())

    def test_bad_field_types_and_terminal_error_cannot_claim_success(self):
        terminal = self.terminal()
        terminal.update(
            is_error=True, num_turns="SECRET_RAW_TASK", total_cost_usd=float("nan")
        )
        data, _, _ = self.run_report(
            [terminal], REVIEW_OUTCOME="success", REVIEW_CONCLUSION="success"
        )
        self.assertEqual(data["status"], "incomplete")
        self.assertNotIn("num_turns", data["terminal"])
        self.assertNotIn("total_cost_usd", data["terminal"])


class ReviewConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Config Test")
        self.git("config", "user.email", "config@example.invalid")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/settings.json").write_text('{"trusted":true}')
        (self.repo / "CLAUDE.md").write_text("trusted instructions")
        (self.repo / "source.txt").write_text("base source")
        self.git("add", ".")
        self.git("commit", "-qm", "trusted base")
        self.base = self.git("rev-parse", "HEAD")
        (self.repo / ".claude/settings.json").write_text('{"trusted":false}')
        (self.repo / ".mcp.json").write_text('{"untrusted":true}')
        (self.repo / "CLAUDE.md").unlink()
        (self.repo / "source.txt").write_text("PR source")
        self.outside = self.root / "outside"
        self.outside.write_text("leave this file alone")
        (self.repo / ".claude.json").symlink_to(self.outside)
        self.git("add", ".")
        self.git("commit", "-qm", "PR config changes")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, text=True, stderr=subprocess.PIPE
        ).strip()

    def restore(self):
        script = workflow_script("trusted")
        self.assertTrue(
            script, "dispatch lacks trusted startup configuration restoration"
        )
        env = dict(os.environ, BASE_SHA=self.base)
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_restores_base_settings_and_deleted_instructions(self):
        self.restore()
        self.assertEqual(
            (self.repo / ".claude/settings.json").read_text(), '{"trusted":true}'
        )
        self.assertEqual((self.repo / "CLAUDE.md").read_text(), "trusted instructions")

    def test_removes_pr_only_startup_config(self):
        self.restore()
        self.assertFalse((self.repo / ".mcp.json").exists())

    def test_does_not_follow_pr_controlled_symlinks(self):
        self.restore()
        self.assertFalse((self.repo / ".claude.json").is_symlink())
        self.assertEqual(self.outside.read_text(), "leave this file alone")

    def test_keeps_pr_commit_index_and_source_available_for_review(self):
        self.restore()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)
        self.assertEqual(self.git("diff", "--cached"), "")
        self.assertEqual((self.repo / "source.txt").read_text(), "PR source")
        self.assertEqual(
            self.git("show", "HEAD:.claude/settings.json"), '{"trusted":false}'
        )


class ReviewContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            "print(os.environ['PR_GUARD_METADATA'])\n"
        )
        gh.chmod(0o755)
        self.metadata = {
            "state": "open",
            "draft": False,
            "user": {"login": "author"},
            "head": {
                "repo": {"full_name": "owner/project"},
                "ref": "feature/review",
                "sha": "1" * 40,
            },
            "base": {"ref": "dev", "sha": "2" * 40},
        }

    def run_context(self, number="42", event_head=""):
        script = workflow_script("pr")
        self.assertTrue(script, "workflow has no PR context validation")
        output = self.root / "outputs"
        env = dict(os.environ)
        env.update(
            PATH=str(self.bin) + os.pathsep + env["PATH"],
            PR_NUMBER=number,
            EVENT_HEAD=event_head,
            GITHUB_REPOSITORY="owner/project",
            GITHUB_OUTPUT=str(output),
            PR_GUARD_METADATA=json.dumps(self.metadata),
        )
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        values = (
            dict(line.split("=", 1) for line in output.read_text().splitlines())
            if output.exists()
            else {}
        )
        return result, values

    def assert_rejected(self, **kwargs):
        result, values = self.run_context(**kwargs)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(values, {})

    def test_manual_dispatch_resolves_actual_pr_head_and_base(self):
        result, values = self.run_context()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(values["number"], "42")
        self.assertEqual(values["head_sha"], "1" * 40)
        self.assertEqual(values["base_sha"], "2" * 40)
        self.assertEqual(values["head_ref"], "feature/review")

    def test_fork_dispatch_is_rejected_before_checkout(self):
        self.metadata["head"]["repo"]["full_name"] = "fork/project"
        self.assert_rejected()

    def test_closed_pr_is_rejected_before_checkout(self):
        self.metadata["state"] = "closed"
        self.assert_rejected()

    def test_draft_pr_is_rejected_before_checkout(self):
        self.metadata["draft"] = True
        self.assert_rejected()

    def test_dependabot_dispatch_is_rejected_before_checkout(self):
        self.metadata["user"]["login"] = "dependabot[bot]"
        self.assert_rejected()

    def test_unexpected_base_is_rejected_before_checkout(self):
        self.metadata["base"]["ref"] = "release"
        self.assert_rejected()

    def test_stale_pull_request_event_is_rejected(self):
        self.assert_rejected(event_head="3" * 40)

    def test_invalid_dispatch_number_is_not_interpreted_as_shell_source(self):
        self.assert_rejected(number="42; touch injected")
        self.assertFalse((self.root / "injected").exists())


if __name__ == "__main__":
    unittest.main()
