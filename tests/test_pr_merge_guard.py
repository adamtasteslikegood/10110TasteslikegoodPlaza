"""Exercise the real hook with a hermetic gh boundary (no merges or network)."""

import json
import os
from pathlib import Path
import re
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

# The deny test the hook had before PLZG-226, as grep applies it: per line.
DEV_DENY = re.compile(
    r"gh[ \t\r\f\v]+pr[ \t\r\f\v]+view[ \t\r\f\v]"
    r"([^&|;]*[ \t\r\f\v])?(--comments|-c)([ \t\r\f\v]|$)"
)


def dev_denies(command):
    return any(DEV_DENY.search(line) for line in command.split("\n"))


NOT_SIMPLE = (
    "echo $(date)",
    "echo `date`",
    "echo ${HOME}",
    "echo $HOME",
    "cat <(echo a)",
    "echo a > >(cat)",
    "cat <<EOF\nbody\nEOF",
    "cat <<'ONE' <<'TWO'\nbody\nONE\nbody\nTWO",
    "cat <<'EOF'\nbody without its terminator",
    "cat <<<a",
    "case a in a) echo b ;; esac",
    "coproc cat",
    "function note { echo a; }",
    "note() { echo a; }",
    "time echo a",
    "(echo a)",
    "list=(a b)",
    "{ echo a; }",
    "if true; then echo a; fi",
    "while false; do echo a; done",
    "until true; do echo a; done",
    "for i in 1 2; do echo a; done",
    "select i in a; do break; done",
    "! true",
    "[[ -n a ]]",
    "echo $'a\\tb'",
    "echo {a,b}",
    "echo a {log}>out",
    "echo a |& cat",
    "echo a &",
    "echo a # note",
    "echo 'unterminated",
    "cat <<'EOF' | bash\nbody\nEOF",
    "echo a\rb",
    "echo a\x0bb",
    "echo caf\u00e9",
    "echo a\u2003b",
    "echo " + "x" * 70000,
)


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
            "gh pr view 227 --json title --jq '.title' -c",
            'gh pr view 227 --json title -t "{{.title}}" -wc',
            "gh pr view 227 -c=true",
            "gh pr view 227 --comments=1",
            "gh pr view 227 -c=T",
            "gh pr view 227 --comments=TRUE",
            "gh pr view --comments=True 227",
            "gh pr view -c=t 227",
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
            "gh pr view 227 --json comments --jq '.comments'",
            "gh pr view 227 -c=F",
            "gh pr view 227 --comments=0",
            "gh pr view 227 --comments=f",
            "gh pr view 227 -c=FALSE",
            "gh pr view 227 --comments=False",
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

    def assert_no_output(self, command):
        output, calls = self.run_hook(command)
        self.assertEqual(output, {})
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
            "gh pr comment 226 --body-file - <<'EOF'\n"
            "Don't use gh pr view --comments here\nEOF",
            'gh pr comment 226 --body-file - <<"EOF"\ngh pr view 5 -c\nEOF',
            "gh pr comment 536 --body \"$(printf '%s ' 'gh' 'pr' 'view' '--comments')\"",
            "gh pr comment eval --body 'Avoid gh pr view -wc'",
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
            'gh pr view "$(git branch --show-current)" --comments',
            "gh pr view `cat number` -c",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_view_inside_bash_c_sh_c_or_eval_is_not_read_and_not_denied(self):
        for command in (
            'bash -c "gh pr view 5 --comments"',
            "sh -c 'gh pr view 5 -c'",
            "bash -lc 'git status && gh pr view 5 -wc'",
            'eval "gh pr view 5 --comments"',
            "eval gh pr view 5 --comments",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_arguments_of_another_command_are_not_read_and_not_denied(self):
        for command in (
            "echo gh pr view 5 -c",
            "ssh host gh pr view 536 -c",
            "xargs gh pr view -c",
            "sudo gh pr view 5 -c",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_view_comments_after_assignment_prefix_or_shell_keyword_is_denied(self):
        for command in (
            "GH_PAGER= GH_TOKEN=x gh pr view 5 -c",
            "for n in 1 2; do gh pr view $n --comments; done",
            "if gh pr view 5 -c; then echo ok; fi",
            "git status && ! gh pr view 5 -c",
            "(gh pr view 5 -c)",
            "/usr/bin/gh pr view 5 -c",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_view_comments_after_reserved_word_with_its_own_words_is_denied(self):
        for command in (
            "gh pr checks 536 && time -p gh pr view 536 --comments",
            "time -- gh pr view 536 -c",
            "time -p -- gh pr view 536 -c",
            "if ! time -p gh pr view 536 -c; then echo failed; fi",
            "function view { gh pr view 536 -c; }; view",
            "function view() { gh pr view 536 -c; }; view",
            "coproc gh pr view 536 -c",
            "coproc REVIEW { gh pr view 536 -c; }",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        for command in (
            "time -p gh pr view 536",
            "nice -p gh pr view 536 -c",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_parenthesis_after_text_in_its_word_does_not_end_the_command(self):
        for command in (
            'gh pr checks 536 && example=("gh" "pr" "view" "--comments")',
            "example=(gh pr view --comments)",
            "example+=(\n  gh pr view -c)",
            "declare -a example=(gh pr view -c)",
            'example=(gh pr view --comments); "${example[@]}"',
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)
        for command in (
            "example=($(gh pr view 536 -c))",
            "example=(a b) gh pr view 536 -c",
            "example=(a b); gh pr view 536 -c",
            "gh pr view ${ref%(*} --comments",
            "gh pr view ${ref%% (*} --comments",
            "gh pr view ${ref%)*} -c",
            "shopt -s extglob\ngh pr view +(5) -c",
            "[[ $tool =~ ^(gh|git)$ ]] && gh pr view 536 -c",
            "if (gh pr view 536 -c); then echo ok; fi",
            "!(gh pr view 536 -c)",
            "if !(gh pr view 536 -c); then echo ok; fi",
            "while(gh pr view 536 -c)do break;done",
            "shopt -s extglob\ngh pr view !(5) -c",
            "view() { gh pr view 536 -c; }; view",
            "view () { gh pr view 536 -c; }; view",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_parameter_expansion_follows_only_parentheses_and_hash(self):
        self.assert_view_comments_denied("gh pr view ${ref/ #/} --comments")
        for command in (
            "gh pr view ${ref//;/ } --comments",
            "gh pr view ${ref/&/and} -c",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_function_body_is_read_where_it_is_defined(self):
        self.assert_view_comments_denied("view() { gh pr view 536 -c; }")

    def test_redirection_is_not_an_argument(self):
        for command in (
            "gh pr view 536 --comments=false>out",
            "gh pr view 536 > -c",
            "gh pr view 536 >-c",
            "gh pr view 536 --json title 2>/dev/null",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)
        for command in (
            "gh pr view 536 --comments>out",
            "gh pr view 536 -c 2>&1 | cat",
            "gh pr view 536 >out --comments",
            "gh pr view 536 '>' -c",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_flag_after_a_redirection_operator_is_still_read(self):
        for command in (
            "gh pr view 536 &>log --comments",
            "gh pr view 536 &>>log -c",
            "gh pr view 536 2>&- --comments",
            "gh pr view 536 <&- -c",
            "gh pr view 536 >&2 -c",
            "gh pr view 536 >|out -c",
            "gh pr view 536 >&--c",
            "gh pr view 536 > >(cat) --comments",
            "gh pr view 536 --jq <(echo .title) -c",
            'gh pr view 536 --jq "1">out -c',
            "{log}>out gh pr view 536 -c",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        for command in (
            "gh pr view 536 -c &>log --comments=false",
            "gh pr view 536 -c 2>&- --comments=false",
            "gh pr view 536 &>-c",
            "gh pr view 536 >&-c",
            "gh pr view 536 <<<-c",
            "gh pr view 536 --jq 1>out -c",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_view_comments_in_process_substitution_is_denied(self):
        for command in (
            "gh pr checks 536 > >(gh pr view 536 -c)",
            "diff <(gh pr view 5 --comments) <(gh pr view 6)",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_view_comments_after_here_document_is_denied(self):
        for command in (
            "gh pr comment 536 -F - <<'END BODY'\nsafe\nEND BODY\n"
            "gh pr view 536 --comments",
            "gh pr comment 536 -F - <<-EOF\n\tit's \"safe\n\tEOF\ngh pr view 536 -c",
            'gh pr comment 536 -F - <<"EOF" && gh pr view 536 -c\nsafe\nEOF',
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_here_document_without_terminator_line_is_read_as_commands(self):
        self.assert_view_comments_denied(
            "gh pr comment 536 -F - <<EOF\ngh pr view 536 --comments"
        )

    def test_view_comments_after_shell_comment_with_apostrophe_is_denied(self):
        self.assert_view_comments_denied(
            "gh pr checks 5 # don't wait\ngh pr view 5 --comments"
        )

    def test_repo_option_before_pr_or_view_is_stepped_over(self):
        for command in (
            "gh -R owner/repo pr view 536 -wc",
            "gh pr -R owner/repo view 536 -c",
            "gh --repo=owner/repo pr view 536 --comments",
            "gh -Rowner/repo pr view -c",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        for command in (
            "gh -R owner/repo pr view 536",
            "gh -R owner/repo pr list -c",
            "gh issue view 536 --comments",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_invalid_or_unreadable_comments_value_counts_as_off(self):
        for command in (
            "gh pr view 536 --comments=maybe",
            "gh pr view 536 -c=yes",
            "gh pr view 536 --comments=$FLAG",
            "gh pr view 536 --comments=$(echo true)",
            "gh pr view 536 --comments=$'\\x66alse'",
            "gh pr view 536 --comments=$'true'",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

    def test_ansi_c_quoted_word_is_skipped_whole_and_never_a_flag(self):
        for command in (
            "gh pr view 536 $'\\x2dc'",
            "gh pr view 536 $'-c'",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)
        self.assert_view_comments_denied(
            "gh pr comment 5 --body $'it\\'s' ; gh pr view 5 -c"
        )

    def test_short_bundle_with_a_character_gh_does_not_define_is_not_read(self):
        for command in (
            'gh pr checks 536; choice=w; gh pr view 536 -"$choice"',
            "gh pr view 536 -`printf R`c",
            "gh pr view 536 -$(printf R)c",
            "gh pr view 536 -w$more",
            "gh pr view 536 -c$suffix",
            "gh pr view 536 -hc",
            "gh pr view 536 -xc",
            "gh pr view 536 -{c,w}",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)
        for command in (
            'gh pr view 536 --comments -"$choice"',
            'gh pr view 536 -"$choice" -c',
            'gh pr view 536 -q"$filter" -c',
            'gh pr view 536 -cR"$repo"',
            "gh pr view 536 -q`cat filter` -wc",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_parser_only_forms_gh_would_reject_follow_the_flag_rules(self):
        for command in (
            "gh pr view 227 --jq '.title' -c",
            'gh pr view 227 -t "{{.title}}" -wc',
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        for command in (
            "gh pr view 227 --json --comments",
            "gh pr view 227 -R -c",
            "gh pr view 227 -q -c",
        ):
            with self.subTest(command=command):
                self.assert_no_output(command)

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

    def test_outside_the_simple_grammar_the_previous_verdict_stands(self):
        quoting = "gh pr comment 5 --body 'Avoid gh pr view 5 --comments here'"
        plain = "gh pr comment 5 --body 'Use the three gh api calls'"
        self.assertTrue(dev_denies(quoting))
        self.assertFalse(dev_denies(plain))
        self.assert_reply_nudge_without_decision(quoting)
        self.assert_reply_nudge_without_decision(plain)
        for extra in NOT_SIMPLE:
            for reply in (quoting, plain):
                command = f"{reply} ; {extra}"
                with self.subTest(extra=extra[:40], quoting=reply is quoting):
                    output, calls = self.run_hook(command)
                    denied = output.get("permissionDecision") == "deny"
                    self.assertEqual(denied, dev_denies(command), output)
                    self.assertEqual(calls, [])

    def test_form_the_scanner_allowed_alone_is_denied_as_before(self):
        for command in (
            "gh pr comment 226 --body-file - <<EOF\ngh pr view 5 -c\nEOF",
            "gh pr view 536 -c > >(cat) --comments=false",
            "example+=(\n  gh pr view -c\n)",
            "gh pr view 5 # not --comments",
            "time -v gh pr view 536 -c",
        ):
            with self.subTest(command=command):
                self.assertTrue(dev_denies(command))
                self.assert_view_comments_denied(command)

    def test_reply_body_from_cat_here_document_is_simple(self):
        body = "Avoid gh pr view 5 --comments here\n"
        for opener in ("<<'EOF'", '<<"EOF"', "<<\\EOF"):
            for option in ("--body ", "--body="):
                command = f'gh pr comment 5 {option}"$(cat {opener}\n{body}EOF\n)"'
                with self.subTest(command=command):
                    self.assertTrue(dev_denies(command))
                    self.assert_reply_nudge_without_decision(command)
        reply = f"gh pr comment 5 --body \"$(cat <<'EOF'\n{body}EOF\n)\""
        for command in (
            f"{reply} && gh pr view 227 --comments",
            f"{reply} && gh pr view 227 -wc",
            f"{reply} ; git status | gh pr view 227 -cw",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)

    def test_near_miss_of_the_cat_here_document_shape_gets_the_previous_verdict(self):
        body = "Avoid gh pr view 5 --comments here\n"
        usual = f"\"$(cat <<'EOF'\n{body}EOF\n)\""
        for word in (
            f'"$(cat <<EOF\n{body}EOF\n)"',
            f"\"$(cat <<-'EOF'\n{body}EOF\n)\"",
            f"\"$(cat << 'EOF'\n{body}EOF\n)\"",
            f"\"$( cat <<'EOF'\n{body}EOF\n)\"",
            f"\"$(cat -n <<'EOF'\n{body}EOF\n)\"",
            f"\"$(cat notes <<'EOF'\n{body}EOF\n)\"",
            f"\"$(cat <<'EOF' | tr a b\n{body}EOF\n)\"",
            f"\"$(cat <<'EOF' 2>/dev/null\n{body}EOF\n)\"",
            f"\"$(cat <<'END BODY'\n{body}END BODY\n)\"",
            f"\"$(cat <<'EOF'\n{body})\"",
            f"\"$(cat <<'EOF'\n{body}EOF)\"",
            f"\"$(cat <<'EOF'\n{body}EOF\n) and more\"",
            f"\"$(cat <<'EOF'\n{body}EOF\n; date)\"",
            f"\"Note: $(cat <<'EOF'\n{body}EOF\n)\"",
            f"$(cat <<'EOF'\n{body}EOF\n)",
            f"\"`cat <<'EOF'\n{body}EOF\n`\"",
            f"{usual}{usual}",
            f"{usual} --repo $REPO",
            f'{usual} --repo "$(git remote)"',
            f"{usual} &",
        ):
            command = f"gh pr comment 5 --body {word}"
            with self.subTest(command=command):
                output, calls = self.run_hook(command)
                denied = output.get("permissionDecision") == "deny"
                self.assertTrue(dev_denies(command))
                self.assertEqual(denied, dev_denies(command), output)
                self.assertEqual(calls, [])
        command = f"echo {usual}"
        self.assertTrue(dev_denies(command))
        self.assert_view_comments_denied(command)

    def test_quoted_parameter_default_before_a_view_is_denied(self):
        for command in (
            'gh pr comment 226 --body "${BODY:-"See #536"}"'
            " && gh pr view 227 --comments",
            'gh pr comment 226 --body "${BODY:-"x ; gh pr view 227 --comments ; y"}"',
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        self.assert_reply_nudge_without_decision(
            'gh pr comment 226 --body "${BODY:-"See #536"}"'
        )

    def test_case_arm_in_a_substitution_is_denied(self):
        self.assert_view_comments_denied(
            'gh pr comment 536 --body "$(case view in view)'
            ' gh pr view 227 --comments ;; esac)"'
        )
        self.assert_reply_nudge_without_decision(
            'gh pr comment 536 --body "$(case view in view) echo none ;; esac)"'
        )

    def test_named_coproc_with_a_compound_command_is_denied(self):
        for command in (
            "gh pr checks 536 && coproc REVIEW if gh pr view 536 --comments ;"
            " then :; fi",
            "coproc REVIEW while gh pr view 536 -wc; do break; done",
        ):
            with self.subTest(command=command):
                self.assert_view_comments_denied(command)
        self.assert_no_output(
            "gh pr checks 536 && coproc REVIEW if gh pr view 536 ; then :; fi"
        )

    def test_substitution_in_unquoted_here_document_body_is_denied(self):
        self.assert_view_comments_denied(
            "gh pr comment 536 -F - <<EOF\n$(gh pr view 536 --comments | cat)\nEOF"
        )
        self.assert_reply_nudge_without_decision(
            "gh pr comment 536 -F - <<EOF\nplain text\nEOF"
        )

    def test_many_short_lines_words_or_flags_are_read_within_the_time_limit(self):
        for command in (
            "gh pr comment 226 --body-file - <<'EOF'\n"
            + "x\n" * 20000
            + "EOF\ngh pr view 227 -wc",
            "gh pr comment 226 --body \"$(cat <<'EOF'\n"
            + "x\n" * 20000
            + 'EOF\n)" && gh pr view 227 -wc',
            "echo " + "a " * 30000 + "; gh pr view 227 -wc",
            "gh pr view 227 -" + "w" * 50000 + "c",
        ):
            with self.subTest(size=len(command)):
                self.assertFalse(dev_denies(command))
                self.assert_view_comments_denied(command)

    def test_command_over_the_size_cap_gets_the_previous_verdict(self):
        padding = "echo " + "x" * 70000
        for command in (
            f"{padding} ; gh pr view 227 --comments",
            f"{padding} ; gh pr comment 5 --body 'Avoid gh pr view 5 --comments here'",
        ):
            with self.subTest(size=len(command)):
                self.assert_view_comments_denied(command)
        self.assert_no_output(f"{padding} ; gh pr view 227 -wc")

    def test_reply_nudge_survives_command_longer_than_a_pipe_buffer(self):
        self.assert_reply_nudge_without_decision(
            "gh pr comment 226 --body-file - <<'EOF'\n" + "x" * 200000 + "\nEOF"
        )


if __name__ == "__main__":
    unittest.main()
