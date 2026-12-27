#!/usr/bin/env bash
# PreToolUse nudge — PR review feedback and merge guard.
#
# Four triggers, one script. A hook invocation can return only ONE
# decision, and `grep -Eq` matches its pattern ANYWHERE in the command
# string, so a compound command (`gh pr comment ... && gh pr merge ...`)
# can match several triggers at once. They are therefore evaluated
# STRONGEST-FIRST — blocking branches before informational ones — so a
# blocking decision always wins regardless of where its subcommand sits
# in the chain. File order == priority order:
#
# 1. GH PR VIEW REDIRECT (deny): fires before `gh pr view --comments`.
#    DENIES the call — it misses review-body comments and suppressed
#    co-pilot reviews. Redirects to the `gh api` method. A text match,
#    so a reply that only quotes the command is denied too, unless the
#    whole command is one of three reply forms (PLZG-226, see below).
#
# 2. MERGE GUARD (deny / pass / ask): fires before `gh pr merge` and
#    checks the PR's review threads itself (`D-031`, `PLZG-278`).
#    - DENY: any unresolved thread, on any merge in the command.
#    - PASS (no decision): every merge targets `dev` and has no
#      unresolved thread. Comes with a reminder about the two review
#      surfaces thread state cannot see.
#    - ASK: anything it cannot be sure of — a PR it cannot resolve, a
#      failed query, quoting or expansion it does not parse, an option
#      before `pr merge` other than -R/--repo, or a base branch other
#      than `dev`, which `D-031` does not cover.
#
# 3. REPLY NUDGE (informational): fires before `gh pr comment`,
#    `gh pr review`, or `gh api ...pulls/*/comments -X POST`. Reminds the
#    agent to invoke superpowers:receiving-code-review, verify claims
#    against the code, and sign the reply on Adam's behalf.
#
# 4. READ COMMENTS NUDGE (informational): fires before
#    `gh api ...pulls/*/comments` (GET). Reminds the agent to invoke
#    receiving-code-review and check for suppressed co-pilot reviews.
#
# Registered on PreToolUse > Bash with `if: "Bash(gh *)"` so it only
# fires for gh commands.
#
# Adapted from tasteslikegoodtheangularsvegancookbook/.claude/hooks/
# pretooluse-pr-review-nudge.sh, extended with merge guard.
#
# Fail-open: any error exits 0 so a transient failure never blocks. The
# merge guard is the exception — a failed lookup there asks, see above.
set -uo pipefail
trap 'exit 0' ERR

payload="$(cat)"
tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty' 2>/dev/null || true)"

[ "$tool_name" = "Bash" ] || exit 0

cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // empty' 2>/dev/null || true)"

# ===================================================================
# BLOCKING branches first — a match here must win over the informational
# nudges below even when the triggering subcommand is chained after one.
# ===================================================================

# --- gh pr view --comments redirect (wrong tool) — DENY ---
# Single regex so the flag is scoped to THIS `gh pr view` invocation:
# `[^&|;]*` cannot cross a command separator, so a later `bash -c` /
# `grep -c` in a compound command no longer false-positives.
# The flag is `--comments`, or a short bundle of `w` (--web) and `c`
# holding a `c`: `-c`, `-wc`, `-cw`. The bundle may end in `R`, `q` or
# `t`, which take what follows as their value (`-cR"$repo"`). Either
# form may end at `;`, `&`, `|` or `)` as well as a space (PLZG-403).
# It matches text, not a parsed command. That is deliberate (PLZG-226):
# a pass that read the shell's grammar was tried and kept missing real
# views, so quoting, `--comments=true` and wrappers are not interpreted.
# Like MG_RE below, `gh` must start a word, so `thigh` is not the CLI
# (PLZG-407).
PV_RE='(^|[^[:alnum:]_])gh[[:space:]]+pr[[:space:]]+view[[:space:]]([^&|;]*[[:space:]])?(--comments([;&|)[:space:]]|$)|-w*c[wc]*([Rqt;&|)[:space:]]|$))'

# A reply that only QUOTES the command matches the regex as well. It is
# let through only when the WHOLE command is one of three forms in which
# the shell reads the body as plain text and runs nothing but the reply:
#   gh pr comment 5 --body '...'              no `'` in the body
#   gh pr comment 5 --body-file - <<'EOF'     the body, then a last line `EOF`
#   gh pr comment 5 --body "$(cat <<'EOF'     the body, then `EOF`, then `)"`
# `comment` may be `review`, `--body` may be `-b`, `--body-file` may be
# `-F`. Before the body option come only plain words of letters, digits
# and `_ . / : @ = -`, separated by spaces or tabs on the one line. The
# delimiter is a name in single quotes; the first line that equals it
# must be the end of the command (form 2) or be followed by exactly
# `)"` (form 3). Bash 3.2 interprets shell punctuation in the third
# form before reading the heredoc. Use stdin for anything but plain text.
# Anything else, however close, keeps the regex's verdict.
pv_reply_form() {
  local LC_ALL=C
  local first form line name
  local head='^gh[[:blank:]]+pr[[:blank:]]+(comment|review)([[:blank:]]+[A-Za-z0-9_./:@=-]+)*[[:blank:]]+'
  local delim="<<'([A-Za-z_][A-Za-z0-9_]*)'[[:blank:]]*\$"
  local re_quoted="${head}(--body|-b)[[:blank:]]+'[^']*'[[:blank:]]*\$"
  local re_stdin="${head}(--body-file|-F)[[:blank:]]+-[[:blank:]]+${delim}"
  local re_cat="${head}(--body|-b)[[:blank:]]+\"[$][(]cat[[:blank:]]+${delim}"
  local cat_text='^[[:alnum:][:blank:]_.:,/@=+!?-]*$'
  if [[ $1 =~ $re_quoted ]]; then
    return 0
  fi
  IFS= read -r first || return 1
  if [[ $first =~ $re_stdin ]]; then
    form=stdin
  elif [[ $first =~ $re_cat ]]; then
    form=cat
  else
    return 1
  fi
  name="${BASH_REMATCH[4]}"
  while IFS= read -r line; do
    if [ "$line" = "$name" ]; then
      if [ "$form" = cat ]; then
        IFS= read -r line && [ "$line" = ')"' ] || return 1
      fi
      ! IFS= read -r line
      return
    fi
    if [ "$form" = cat ] && ! [[ $line =~ $cat_text ]]; then
      return 1
    fi
  done
  return 1
} <<<"$1"

if grep -Eq "$PV_RE" <<<"$cmd" && ! pv_reply_form "$cmd"; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Use gh api instead -- gh pr view --comments misses review-body comments and suppressed co-pilot reviews","additionalContext":"WRONG TOOL: `gh pr view --comments` only shows issue-style comments, NOT inline review comments or suppressed co-pilot reviews. Use ALL THREE gh api endpoints (add `--paginate` to each so nothing past page 1 is missed): `gh api --paginate repos/{owner}/{repo}/pulls/{number}/comments` (inline diff comments), `gh api --paginate repos/{owner}/{repo}/issues/{number}/comments` (top-level conversation comments), and `gh api --paginate repos/{owner}/{repo}/pulls/{number}/reviews` (submitted review summaries -- prose feedback in a review `.body` with no inline comments appears in NONE of the others; check both `.body` and `.state`). If this command only QUOTES that text in a reply, send the reply as the whole command in one of these forms, with nothing before or after it: `gh pr comment <n> --body-file - <<'EOF'` then the body, then a last line `EOF`; or `gh pr comment <n> --body '...'` with no single quote in the body."}}
JSON
  exit 0
fi

# --- Merge guard — checks review threads itself (D-031) ---
# A candidate is `gh`, anything short of a command separator, then
# `pr merge`. Deliberately loose: what sits between `gh` and `pr` is
# judged token by token below, so an option this guard does not know
# makes it ask instead of slipping past a tighter pattern.
# Require a word boundary so a suffix such as `thigh` is not the CLI.
# Spell it in POSIX ERE syntax rather than a GNU-only grep extension.
MG_RE='(^|[^[:alnum:]_])gh([[:space:]]+[^&|;]*)?[[:space:]]+pr[[:space:]]+merge'
MG_BASE='dev'

merge_guard_ask() {
  jq -n --arg why "$1" '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"ask",permissionDecisionReason:("Merge guard is not deciding this merge: " + $why),additionalContext:("The merge guard is asking instead of deciding (" + $why + "). Before merging, check yourself: `gh api graphql` on the `reviewThreads` of the PR must return no `isResolved: false`, and all three review surfaces must have been re-read since the last push (`gh api --paginate repos/{owner}/{repo}/pulls/{number}/comments`, `.../issues/{number}/comments`, `.../pulls/{number}/reviews`). D-031 covers PRs into `dev` only. The guard decides only a plain command such as `gh pr merge <number> --merge`.")}}'
  exit 0
}

# Sets mg_skip / mg_pr / mg_open / mg_err for ONE candidate segment.
# mg_skip=1 means the segment is not a merge after all.
merge_guard_inspect() {
  local seg="$1" bare target="" repo="" skip=0 want_repo=0 stage=0 tok view pr_url pr_base pr_rest pr_name pr_owner
  local -a view_args=()
  mg_skip=0
  mg_pr=""
  mg_open=""
  mg_err=""
  # The segment is re-split on whitespace, which is only sound when it has
  # no quoting or expansion: a word from inside a quoted value could pose
  # as the PR target and the guard would clear a different PR from the one
  # being merged. So it does not decide those. First, though, drop the
  # quoted spans and look again — if `pr merge` is gone, the words were
  # only quoted text (a reply that mentions merging) and this is no merge.
  case "$seg" in
    *[\"\'\\\$\`\(\)\{\}\<\>]*)
      bare="$(printf '%s' "$seg" | sed -E "s/\"[^\"]*\"//g; s/'[^']*'//g")"
      if printf '%s' "$bare" | grep -Eq "${MG_RE}([[:space:]]|\$)"; then
        mg_err="the merge command uses quoting or expansion the guard does not parse"
      else
        mg_skip=1
      fi
      return 0
      ;;
  esac
  set -f
  # shellcheck disable=SC2086
  set -- ${seg#*gh}
  set +f
  # stage 0: before `pr` · 1: `pr` seen, `merge` expected · 2: merge args
  for tok in "$@"; do
    if [ "$want_repo" -eq 1 ]; then
      repo="$tok"
      want_repo=0
      continue
    fi
    if [ "$skip" -eq 1 ]; then
      skip=0
      continue
    fi
    case "$stage:$tok" in
      *:-R | *:--repo) want_repo=1 ;;
      *:--repo=*) repo="${tok#--repo=}" ;;
      *:-R=*) repo="${tok#-R=}" ;;
      # gh also accepts -Rowner/repo; keep this after the -R= arm.
      *:-R*) repo="${tok#-R}" ;;
      0:pr) stage=1 ;;
      0:-*)
        mg_err="\`$tok\` before \`pr merge\` is an option the guard does not handle"
        return 0
        ;;
      0:*)
        mg_skip=1
        return 0
        ;;
      1:merge) stage=2 ;;
      1:*)
        mg_skip=1
        return 0
        ;;
      2:-b | 2:--body | 2:-F | 2:--body-file | 2:-t | 2:--subject | 2:-A | 2:--author-email | 2:--match-head-commit) skip=1 ;;
      2:-*) ;;
      2:*) [ -n "$target" ] || target="$tok" ;;
    esac
  done
  if [ "$stage" -ne 2 ]; then
    mg_skip=1
    return 0
  fi

  [ -z "$target" ] || view_args+=("$target")
  [ -z "$repo" ] || view_args+=(-R "$repo")
  if ! view="$(gh pr view "${view_args[@]}" --json url,baseRefName --jq '.url + " " + .baseRefName' 2>/dev/null)" || [ -z "$view" ]; then
    mg_err="gh pr view did not resolve the PR for: $seg"
    return 0
  fi
  pr_url="${view%% *}"
  pr_base="${view#* }"
  # https://<host>/<owner>/<name>/pull/<number>
  mg_pr="${pr_url##*/}"
  pr_rest="${pr_url%/pull/*}"
  pr_name="${pr_rest##*/}"
  pr_rest="${pr_rest%/*}"
  pr_owner="${pr_rest##*/}"
  case "$mg_pr" in
    '' | *[!0-9]*)
      mg_err="unexpected PR url $pr_url"
      return 0
      ;;
  esac

  # shellcheck disable=SC2016
  if ! mg_open="$(gh api graphql --paginate \
    -F owner="$pr_owner" -F name="$pr_name" -F number="$mg_pr" \
    -f query='query($owner:String!,$name:String!,$number:Int!,$endCursor:String){repository(owner:$owner,name:$name){pullRequest(number:$number){reviewThreads(first:100,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{isResolved path line comments(first:1){nodes{author{login}}}}}}}}' \
    --jq '.data.repository.pullRequest.reviewThreads.nodes[] | select(.isResolved == false) | "\(.path):\(.line // "outdated") (\(.comments.nodes[0].author.login // "unknown"))"' 2>/dev/null)"; then
    mg_open=""
    mg_err="the GraphQL reviewThreads query failed for PR #$mg_pr"
    return 0
  fi
  # Unresolved threads deny whatever the base; only a clean PR needs the
  # base checked, because passing it is what D-031 has to authorise.
  if [ -z "$mg_open" ] && [ "$pr_base" != "$MG_BASE" ]; then
    mg_err="PR #$mg_pr targets \`$pr_base\`, and D-031 covers merges into \`$MG_BASE\` only"
  fi
  return 0
}

# One hook call covers the whole command string, so EVERY merge in it is
# checked: `[^&|;]*` ends a segment at a command separator, and a chain of
# two merges yields two segments. One blocked merge blocks the call; one
# merge the guard cannot vouch for makes the call ask.
mg_segments="$(printf '%s' "$cmd" | grep -Eo "${MG_RE}[^&|;]*" || true)"
if [ -n "$mg_segments" ]; then
  # From here an unexpected failure must not fall through to the
  # fail-open trap: that would let a merge past with no decision at all.
  trap 'merge_guard_ask "the guard hit an internal error"' ERR
  mg_denied=""
  mg_asked=""
  mg_clean=""
  while IFS= read -r mg_seg; do
    [ -n "$mg_seg" ] || continue
    merge_guard_inspect "$mg_seg"
    if [ "$mg_skip" -eq 1 ]; then
      continue
    elif [ -n "$mg_open" ]; then
      # awk reads its whole input, so no SIGPIPE under `pipefail`.
      mg_total="$(printf '%s\n' "$mg_open" | awk 'NF{n++} END{print n+0}')"
      mg_list="$(printf '%s\n' "$mg_open" | awk 'NF && ++n<=20{printf "%s%s", (n>1?"; ":""), $0}')"
      if [ "$mg_total" -gt 20 ]; then
        mg_list="$mg_list; ... first 20 of $mg_total shown, query reviewThreads for the rest"
      fi
      mg_denied="${mg_denied:+$mg_denied | }PR #$mg_pr has $mg_total unresolved review thread(s): $mg_list"
    elif [ -n "$mg_err" ]; then
      mg_asked="${mg_asked:+$mg_asked; }$mg_err"
    else
      mg_clean="${mg_clean:+$mg_clean, }#$mg_pr"
    fi
  done <<<"$mg_segments"

  if [ -n "$mg_denied" ]; then
    jq -n --arg d "$mg_denied" --arg a "$mg_asked" '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"deny",permissionDecisionReason:("Merge guard: " + $d),additionalContext:("MERGE DENIED (D-031): " + $d + (if $a == "" then "" else " | Also not vouched for: " + $a end) + ". Answer each thread — a fix commit, a rebuttal verified against the file, or a deliberate not-now with the reason and a PLZG ticket for anything owed — then resolve it. Do not resolve a thread you have not answered. A thread that needs the call of the owner stays open and the PR stays unmerged.")}}'
    exit 0
  fi
  if [ -n "$mg_asked" ]; then
    merge_guard_ask "$mg_asked"
  fi
  if [ -n "$mg_clean" ]; then
    jq -n --arg pr "$mg_clean" --arg base "$MG_BASE" '{hookSpecificOutput:{hookEventName:"PreToolUse",additionalContext:("Merge guard: PR " + $pr + " into `" + $base + "`: 0 unresolved review threads, so the merge is not blocked. Thread state does not cover conversation comments or review bodies: if you have not re-read `gh api --paginate repos/{owner}/{repo}/issues/{number}/comments` and `.../pulls/{number}/reviews` since your last push, and confirmed required checks are green on the head commit, do that before relying on this merge (D-031).")}}'
    exit 0
  fi
  # Every candidate turned out not to be a merge: back to fail-open, and
  # on to the informational nudges.
  trap 'exit 0' ERR
fi

# ===================================================================
# INFORMATIONAL nudges — only reached when no blocking branch matched.
# ===================================================================

# --- Reply nudge (gh pr comment/review) ---
if grep -Eq '(^|[^[:alnum:]_])gh[[:space:]]+pr[[:space:]]+(comment|review)([[:space:]]|$)' <<<"$cmd"; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are about to post a reply to PR review feedback. Per the PR workflow rules: if you have not already this turn, invoke the superpowers:receiving-code-review skill and evaluate this feedback with technical rigor -- verify each claim against the code, then either push a fix commit or give a concrete technical rebuttal (never performative agreement, never silently ignore). End the reply with the attribution line: _Replied by Claude on Adam's behalf_"}}
JSON
  exit 0
fi

# --- Reply nudge (gh api ...pulls/*/comments POST) ---
if printf '%s' "$cmd" | grep -Eq '(^|[^[:alnum:]_])gh[[:space:]]+api[[:space:]]' \
  && printf '%s' "$cmd" | grep -Eq 'pulls/[0-9]+/comments' \
  && printf '%s' "$cmd" | grep -Eq '(-X[[:space:]]*POST|--method[[:space:]]*POST|-f[[:space:]]|-F[[:space:]]|--field[[:space:]]|--input[[:space:]])'; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are about to post a reply to PR review feedback via gh api. Per the PR workflow rules: if you have not already this turn, invoke the superpowers:receiving-code-review skill and evaluate this feedback with technical rigor -- verify each claim against the code, then either push a fix commit or give a concrete technical rebuttal (never performative agreement, never silently ignore). End the reply with the attribution line: _Replied by Claude on Adam's behalf_"}}
JSON
  exit 0
fi

# --- Reading PR comments (load receiving-code-review skill) ---
if printf '%s' "$cmd" | grep -Eq '(^|[^[:alnum:]_])gh[[:space:]]+api[[:space:]]' \
  && printf '%s' "$cmd" | grep -Eq 'pulls/[0-9]+/comments' \
  && ! printf '%s' "$cmd" | grep -Eq '(-X[[:space:]]*POST|--method[[:space:]]*POST|-f[[:space:]]|-F[[:space:]]|--field[[:space:]]|--input[[:space:]])'; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are reading PR review comments via the correct API method (gh api). If you have not already this turn, invoke the superpowers:receiving-code-review skill before responding to any feedback. This endpoint only returns inline diff comments -- also check `gh api --paginate repos/{owner}/{repo}/issues/{number}/comments` for top-level PR comments AND `gh api --paginate repos/{owner}/{repo}/pulls/{number}/reviews` for submitted review summaries (a COMMENTED/CHANGES_REQUESTED review can carry prose feedback in its `.body` with no inline comments; check both `.body` and `.state`). Add `--paginate` so feedback past page 1 is not missed. This is where suppressed co-pilot reviews hide -- they are real reviews that should be evaluated with the same rigor."}}
JSON
  exit 0
fi

exit 0
