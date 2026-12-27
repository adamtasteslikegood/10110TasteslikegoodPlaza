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

    def test_cli_name_suffix_does_not_trigger_view_deny_or_nudges(self):
        for word in ("thigh", "high", "weigh", "my_gh"):
            for rest in (
                "pr view 227 --comments",
                "pr view 227 -c",
                "pr comment 226",
                "pr review 226",
                "api repos/o/r/pulls/5/comments",
                "api repos/o/r/pulls/5/comments -X POST",
            ):
                command = f"gh issue list && echo {word} {rest}"
                with self.subTest(command=command):
                    self.assertEqual(self.run_hook(command), ({}, []))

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

    def assert_view_comments_denied(self, command):
        output, calls = self.run_hook(command)
        self.assertEqual(output.get("permissionDecision"), "deny", output)
        self.assertIn("Use gh api instead", output["permissionDecisionReason"])
        self.assertEqual(calls, [])

    def assert_reply_only(self, command):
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

    def test_long_flag_ends_where_the_short_bundle_does(self):
        for command in (
            "gh pr view 227 --comments; echo x",
            "gh pr view 227 --comments;echo x",
            "gh pr view 227 --comments|cat",
            "gh pr view 227 --comments| cat",
            "(gh pr view 227 --comments)",
            "gh pr view 227 --comments&& echo x",
            "gh pr view 227 --comments&",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_short_bundles_stop_at_a_value_taking_flag(self):
        for flags in ("-wc", "-cw", "-wwcc", '-cR"$repo"', "-wcq .", "-ct fmt"):
            with self.subTest(flags=flags):
                self.assert_view_comments_denied(f"gh pr view 227 {flags}")
        for flags in ("-w", "-Rc", "-wRc", "-tc", "-qc", "| grep -c text"):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_hook(f"gh pr view 227 {flags}"), ({}, []))

    def test_single_quoted_reply(self):
        self.assert_reply_only(
            "gh pr comment 226 --body 'Avoid gh pr view --comments because it is incomplete'"
        )
        self.assert_reply_only(
            "gh pr review 226 --comment -b 'Avoid gh pr view 5 -cw here'"
        )

    def test_reply_from_quoted_heredoc(self):
        self.assert_reply_only(
            "gh pr comment 226 --body-file - <<'EOF'\nDon't use gh pr view --comments here\nEOF"
        )
        self.assert_reply_only(
            "gh pr review 226 --comment -F - <<'END_1'\ngh pr view -c\nEND_1"
        )

    def test_reply_from_cat_heredoc(self):
        command = "gh pr comment 226 --body \"$(cat <<'EOF'\nAvoid gh pr view --comments here.\nEOF\n)\""
        subprocess.run(["bash", "-n"], input=command, text=True, check=True)
        self.assert_reply_only(command)

    def test_cat_reply_falls_back_to_text_match_for_shell_metacharacters(self):
        for body in (
            "Don't use gh pr view --comments here",
            "( gh pr view -c",
            '" gh pr view -c',
            "` gh pr view -c",
        ):
            with self.subTest(body=body):
                self.assert_view_comments_denied(
                    f"gh pr comment 226 --body \"$(cat <<'EOF'\n{body}\nEOF\n)\""
                )

    def test_no_exemption_for_a_second_command(self):
        for reply in (
            "gh pr comment 226 --body 'Avoid gh pr view --comments here'",
            "gh pr comment 226 --body-file - <<'EOF'\ngh pr view -c\nEOF",
            "gh pr comment 226 --body \"$(cat <<'EOF'\ngh pr view -c\nEOF\n)\"",
        ):
            with self.subTest(reply=reply):
                self.assert_view_comments_denied(f"{reply}\ngh pr view 227 --comments")
                self.assert_view_comments_denied(f"gh pr checks 226 && {reply}")
        self.assert_view_comments_denied(
            "gh pr comment 226 --body \"$(cat <<'EOF'\ntext\nEOF\n)\" && gh pr view 227 -wc"
        )

    def test_near_misses_keep_the_view_deny(self):
        for command in (
            "gh pr comment $(gh pr view 227 -c) --body 'x'",
            "gh pr comment 226 --body 'note' && gh pr view 227 -c -R 'o/r'",
            "gh pr comment 226\ngh pr view 227 -c\ngh pr review 226 -b 'x'",
            'gh pr comment 226 --body "${BODY:-"See #536"}" && gh pr view 227 --comments',
            'gh pr comment 536 --body "$(case view in view) gh pr view 227 --comments ;; esac)"',
            "gh pr checks 536 && coproc REVIEW if gh pr view 536 --comments ; then :; fi",
            "gh pr comment 536 -F - <<EOF\n$(gh pr view 536 --comments | cat)\nEOF",
            "gh pr comment 536 --body-file - <\\\n<'EOF'\ndon't\nEOF\ngh pr view 227 --comments\n# '",
            "gh pr view 536 --comments --comments=\"$(cat <<'EOF'\ntrue\nEOF\n)\"",
            "gh pr checks 536; shopt -s nullglob; gh pr view 536 --comments --comments=*",
            "gh pr checks 536; eval gh pr view 5 --comments",
            "gh pr checks 536 && time -p gh pr view 536 --comments",
            "function view { gh pr view 536 -c; }; view",
            "coproc gh pr view 536 -c",
            "coproc REVIEW { gh pr view 536 -c; }",
            "example+=(\n  gh pr view -c\n)",
            "gh pr view 536 -c > >(cat) --comments=false",
            "gh pr checks 536 > >(gh pr view 536 -c)",
            "gh pr view ${ref%(*} --comments",
            "gh pr comment 226 --body 'note' && gh pr view 227 --comments",
            "gh pr comment 226 --body-file - <<'EOF'\nEOF\ngh pr view 227 --comments\nEOF",
            "gh pr comment 226 --body-file - <<'EOF'\ngh pr view 227 --comments",
            "gh pr comment 226 --body \"$(cat <<'EOF'\nEOF\ngh pr view 227 --comments\nEOF\n)\"",
            "gh pr comment 226 --body \"$(cat <<'EOF'\nEO\\\nF\ngh pr view 227 --comments\nEOF\n)\"",
            "gh pr comment 226 --body \"$(cat <<'EOF'\n) && gh pr view 227 --comments\nEOF\n)\"",
            'gh pr comment 226 --body "$(cat <<EOF\ngh pr view 227 --comments\nEOF\n)"',
            "gh pr comment 226 --body \"$(cat <<'EOF' | cat\ngh pr view 227 --comments\nEOF\n)\"",
            "gh pr comment 226 --body \"$(cat <<'EOF'\ngh pr view 227 --comments\nEOF\n) more\"",
            "gh pr comment 226 --body \"$(cat <<'EOF'\ngh pr view 227 --comments\nEOF\n)\" --repo $REPO",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_long_reply_and_flag_boundaries(self):
        self.assert_reply_only(
            "gh pr comment 226 "
            + " " * 248000
            + "--body-file - <<'EOF'\ngh pr view -c\nEOF"
        )
        reply = (
            "gh pr comment 226 --body-file - <<'EOF'\ngh pr view -c\n"
            + "x\n" * 20000
            + "EOF"
        )
        self.assert_reply_only(reply)
        self.assert_view_comments_denied(f"{reply}\ngh pr view 227 -wc")
        self.assert_view_comments_denied("gh pr view 536 " + " " * 62000 + "1 -wc")
        self.assert_view_comments_denied(
            "gh pr view 536 2>&" + " " * 62000 + "1 -wc\ngh pr view 227 --comments"
        )
        self.assert_view_comments_denied("gh pr view 227 -c\n" + "x\n" * 200000)


if __name__ == "__main__":
    unittest.main()
