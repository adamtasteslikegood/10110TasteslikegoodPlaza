"""Exercise the real hook with a hermetic gh boundary (no merges or network)."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HOOK = (
    Path(__file__).resolve().parents[1] / ".claude/hooks/pretooluse-pr-review-nudge.sh"
)

# Both repositories have PR 334. The checkout's PR is clean; the requested
# repository's PR has an open thread. Dropping -R must therefore fail the test.
GH_STUB = r"""#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
with Path(os.environ["GH_CALLS"]).open("a") as calls:
    calls.write(json.dumps(args) + "\n")
if args[:2] == ["pr", "view"]:
    if os.environ.get("FAIL_VIEW"):
        sys.exit(1)
    repo = args[args.index("-R") + 1] if "-R" in args else "checkout/clean"
    base = os.environ.get("PR_BASE", "dev")
    print(f"https://github.com/{repo}/pull/334 {base}")
elif args[:2] == ["api", "graphql"]:
    if os.environ.get("FAIL_QUERY"):
        sys.exit(1)
    if "owner=target" in args and "name=blocked" in args:
        print("src/target.gd:17 (reviewer)")
else:
    sys.exit(2)
"""


class MergeGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        stub = self.work / "gh"
        stub.write_text(GH_STUB)
        stub.chmod(0o755)
        self.calls_path = self.work / "calls.jsonl"

    def run_hook(self, command, **extra_env):
        self.calls_path.write_text("")
        env = dict(os.environ, **extra_env)
        env.update(
            PATH=f"{self.work}{os.pathsep}{os.environ['PATH']}",
            GH_CALLS=str(self.calls_path),
        )
        result = subprocess.run(
            ["bash", str(HOOK)],
            input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
            text=True,
            capture_output=True,
            cwd=self.work,
            env=env,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        output = json.loads(result.stdout) if result.stdout.strip() else {}
        calls = [json.loads(line) for line in self.calls_path.read_text().splitlines()]
        return output.get("hookSpecificOutput", {}), calls

    def test_repo_forms_check_requested_repository_not_clean_checkout(self):
        for flag in (
            "-R target/blocked",
            "-R=target/blocked",
            "-Rtarget/blocked",
            "--repo target/blocked",
            "--repo=target/blocked",
        ):
            for command in (
                f"gh {flag} pr merge 334 --merge",
                f"gh pr merge {flag} 334 --merge",
                f"gh pr merge 334 --merge {flag}",
            ):
                with self.subTest(command=command):
                    output, calls = self.run_hook(command)
                    self.assertEqual(output.get("permissionDecision"), "deny", output)
                    self.assertIn(
                        "src/target.gd:17", output["permissionDecisionReason"]
                    )
                    self.assertEqual(
                        calls[0][:5], ["pr", "view", "334", "-R", "target/blocked"]
                    )
                    self.assertIn("owner=target", calls[1])
                    self.assertIn("name=blocked", calls[1])
                    self.assertIn("--paginate", calls[1])

    def test_clean_checkout_control_passes(self):
        output, calls = self.run_hook("gh pr merge 334 --merge")
        self.assertNotIn("permissionDecision", output)
        self.assertIn("0 unresolved review threads", output["additionalContext"])
        self.assertIn("owner=checkout", calls[1])
        self.assertIn("name=clean", calls[1])

    def test_attached_repo_without_target_still_checks_requested_repository(self):
        output, calls = self.run_hook("gh pr merge -Rtarget/blocked --merge")
        self.assertEqual(output.get("permissionDecision"), "deny")
        self.assertEqual(calls[0][:4], ["pr", "view", "-R", "target/blocked"])

    def test_chains_deny_in_both_orders_without_separator_spaces(self):
        clean = "gh pr merge 334 --merge"
        blocked = "gh pr merge 334 -Rtarget/blocked --merge"
        for command in (f"{clean}&&{blocked}", f"{blocked};{clean}"):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output.get("permissionDecision"), "deny")
                self.assertEqual(len(calls), 4)

    def test_ambiguous_commands_ask_without_lookup(self):
        for command in (
            'gh pr merge --body "see 334" --merge',
            "gh pr merge $PR --merge",
            "gh --hostname other.example pr merge 334",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output.get("permissionDecision"), "ask")
                self.assertEqual(calls, [])

    def test_lookup_failures_and_non_dev_base_ask(self):
        for env in ({"FAIL_VIEW": "1"}, {"FAIL_QUERY": "1"}, {"PR_BASE": "main"}):
            with self.subTest(env=env):
                output, _ = self.run_hook("gh pr merge 334 --merge", **env)
                self.assertEqual(output.get("permissionDecision"), "ask")

    def test_cli_name_suffix_in_unrelated_word_does_not_trigger_guard(self):
        for word in ("thigh", "high", "weigh", "my_gh"):
            with self.subTest(word=word):
                output, calls = self.run_hook(f"echo {word} pr merge 334")
                self.assertEqual(output, {})
                self.assertEqual(calls, [])

    def test_merge_after_another_command_is_still_checked(self):
        output, calls = self.run_hook(
            "git status&&gh pr merge 334 -Rtarget/blocked --merge"
        )
        self.assertEqual(output.get("permissionDecision"), "deny")
        self.assertEqual(len(calls), 2)

    def test_view_comments_deny_takes_priority(self):
        output, calls = self.run_hook("gh pr merge 334 && gh pr view 334 --comments")
        self.assertEqual(output.get("permissionDecision"), "deny")
        self.assertIn("Use gh api instead", output["permissionDecisionReason"])
        self.assertEqual(calls, [])

    def test_view_comments_denied_in_every_spelling_gh_accepts(self):
        for command in (
            "gh pr view 227 --comments",
            "gh pr view 227 -c",
            "gh pr view 227 -wc",
            "gh pr view 227 -cw",
            "gh pr view --comments=true 227",
            "git status&&gh pr view 227 -wc",
            "gh pr view 227 --jq '.title' -c",
            'gh pr view 227 -t "{{.title}}" -wc',
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output.get("permissionDecision"), "deny", output)
                self.assertIn("Use gh api instead", output["permissionDecisionReason"])
                self.assertEqual(calls, [])

    def test_view_without_comments_flag_is_not_denied(self):
        for command in (
            "gh pr view 227 --comments=false",
            "gh pr view 227 -c=false",
            "gh pr view 227 -Rc",
            "gh pr view 227 -R c",
            "gh pr view 227 --json comments",
            "gh pr view 227 -- -c",
            "gh pr view 227 | grep -c open",
            "gh pr view 227 --web",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertNotEqual(output.get("permissionDecision"), "deny", output)
                self.assertEqual(calls, [])

    def test_reply_quoting_view_comments_gets_reply_nudge_not_deny(self):
        for command in (
            "gh pr comment 226 --body 'Avoid gh pr view --comments because it is incomplete'",
            'gh pr comment 226 --body "gh pr view 5 -c; misses review bodies"',
            'gh pr comment 226 --body "first line\ngh pr view 5 -c"',
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertNotIn("permissionDecision", output)
                self.assertIn("receiving-code-review", output["additionalContext"])
                self.assertEqual(calls, [])

    def assert_view_comments_denied(self, command):
        output, calls = self.run_hook(command)
        self.assertEqual(output.get("permissionDecision"), "deny", output)
        self.assertIn("Use gh api instead", output["permissionDecisionReason"])
        self.assertEqual(calls, [])

    def assert_reply_nudge_without_decision(self, command):
        output, calls = self.run_hook(command)
        self.assertNotIn("permissionDecision", output)
        self.assertIn("receiving-code-review", output["additionalContext"])
        self.assertEqual(calls, [])

    def test_view_comments_after_reply_whose_body_holds_a_quote_character(self):
        for command in (
            "gh pr comment 226 --body 'The \" character'"
            ' && gh pr view 227 --comments | grep "foo"',
            "gh pr comment 226 --body \"it's\"; gh pr view 227 -c; echo 'done'",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_quoted_false_value_for_comments_is_not_denied(self):
        for command in (
            'gh pr view 536 --comments="false"',
            "gh pr view 536 --comments='false'",
            'gh pr view 536 -c="false"',
            'gh pr view 536 --comments="0"',
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output, {})
                self.assertEqual(calls, [])

    def test_reply_with_escaped_quotes_or_heredoc_gets_reply_nudge_not_deny(self):
        for command in (
            r'gh pr comment 226 --body "See \"Avoid gh pr view --comments here\" for details."',
            r"gh pr comment 226 --body Avoid\ gh\ pr\ view\ --comments",
            "gh pr comment 226 --body $'Don\\'t use gh pr view --comments'",
            r'gh pr comment 226 --body "never \$(gh pr view 5 --comments)"',
            "gh pr comment 226 --body \"$(cat <<'EOF'\n"
            "Don't use gh pr view --comments here\nEOF\n)\"",
            "gh pr comment 226 --body-file - <<EOF\ngh pr view 5 -c\nEOF",
        ):
            with self.subTest(command=command):
                self.assert_reply_nudge_without_decision(command)

    def test_last_comments_assignment_before_double_dash_decides(self):
        for command in (
            "gh pr view 536 -c --comments=false",
            "gh pr view 536 --comments --comments=false",
            "gh pr view 536 -cc=false",
            "gh pr view 536 -c -c=false -- --comments",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output, {})
                self.assertEqual(calls, [])
        for command in (
            "gh pr view 536 --comments=false -c",
            "gh pr view 536 --comments=false --comments",
            "gh pr view 536 -c=false -wc",
            "gh pr view 536 -w=t --comments",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_quoted_or_escaped_comments_flag_is_denied(self):
        for command in (
            'gh pr view 5 "--comments"',
            "gh pr view 5 '-c'",
            'gh pr view 5 --"comments"',
            "gh pr view 5 \\\n  --comments",
            "gh pr view 5 2>&1 --comments",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_quoted_value_that_looks_like_the_flag_is_not_denied(self):
        for command in (
            'gh pr view 5 --jq "-c"',
            "gh pr view 5 -q '--comments'",
            'gh pr view 5 "-- comments"',
            "gh pr view 5 # not --comments",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output, {})
                self.assertEqual(calls, [])

    def test_view_comments_in_command_substitution_is_denied(self):
        for command in (
            "body=$(gh pr view 5 -c)",
            "body=`gh pr view 5 --comments`",
            'echo "$(gh pr view 5 -c)"',
            'gh pr comment 226 --body "$(gh pr view 5 --comments)"',
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_view_comments_in_bash_c_sh_c_or_eval_string_is_denied(self):
        for command in (
            'bash -c "gh pr view 5 --comments"',
            "sh -c 'gh pr view 5 -c'",
            "bash -lc 'git status && gh pr view 5 -wc'",
            "bash -o pipefail -c 'gh pr view 5 -c'",
            'eval "gh pr view 5 --comments"',
            "eval gh pr view 5 '--comments'",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        for command in (
            "bash -c 'gh pr view 5 --comments=false'",
            "eval \"gh pr view 5 --jq '.title'\"",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output, {})
                self.assertEqual(calls, [])

    def test_view_comments_reached_through_variable_or_pipe_to_shell_is_not_read(self):
        for command in (
            "view='gh pr view 5 --comments'; $view",
            "echo 'gh pr view 5 --comments' | bash",
            "gh pr view 5 $FLAGS",
        ):
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                self.assertEqual(output, {})
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
