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
# 1. GH PR VIEW REDIRECT (deny): fires before `gh pr view --comments`,
#    in any spelling gh accepts (`-c`, `-wc`, `--comments=true`), but
#    not on quoted text that only mentions it. DENIES the call — it misses
#    review-body comments and suppressed co-pilot reviews. Redirects to
#    the `gh api` method.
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
# The command string is tokenised the way the shell would word-split it,
# without evaluating any of it: quotes and backslash escapes are tracked,
# words keep their literal value after quote removal, and commands are
# split at `;`, `&`, `|`, newlines and parentheses only outside quotes.
# So a `gh pr comment --body '...'` that only quotes the phrase
# "gh pr view --comments" is one body argument, not a view (PLZG-226),
# while `--comments="false"` is the value `false` and `"--comments"` is
# the flag. `$(...)` and backticks are read as commands, also inside
# double quotes, where the shell runs them. Here-document bodies are
# skipped as text. Nothing is expanded: no variables, globs or tildes.
# Each `gh pr view` found is then read flag by flag, the way gh's flag
# parser reads it.

# 0 when a pflag boolean value is false; gh rejects anything else.
pv_false() {
  case "$1" in
    0 | f | F | false | FALSE | False) return 0 ;;
  esac
  return 1
}

# Sets pv_deny when the words after `gh pr view` leave --comments on. The
# last assignment before `--` wins, as in gh: `-c --comments=false` is a
# plain view. -R, -q and -t take a value, so a `c` after one of them in a
# bundle such as `-Rc` is that value, not the flag; -w and -c are
# booleans and bundle (`-wc`).
pv_view_flags() {
  local tok rest ch skip=0 want=0
  for tok in "$@"; do
    if [ "$skip" -eq 1 ]; then
      skip=0
      continue
    fi
    case "$tok" in
      --) break ;;
      --comments) want=1 ;;
      --comments=*)
        want=1
        ! pv_false "${tok#--comments=}" || want=0
        ;;
      --repo | --jq | --template | --json) skip=1 ;;
      --*) ;;
      -?*)
        rest="${tok#-}"
        while [ -n "$rest" ]; do
          ch="${rest:0:1}"
          rest="${rest:1}"
          case "$ch" in
            c)
              want=1
              if [ "${rest:0:1}" = "=" ]; then
                ! pv_false "${rest:1}" || want=0
                break
              fi
              ;;
            w)
              [ "${rest:0:1}" != "=" ] || break
              ;;
            R | q | t)
              [ -n "$rest" ] || skip=1
              break
              ;;
          esac
        done
        ;;
    esac
  done
  [ "$want" -eq 0 ] || pv_deny=1
  return 0
}

# One simple command, as words. Looks for `gh pr view`, and for the
# script handed to `bash -c` / `sh -c` or the words handed to `eval`,
# which are tokenised in turn.
pv_command() {
  local -a w=("$@")
  local k j
  for ((k = 0; k < ${#w[@]}; k++)); do
    case "${w[k]}" in
      gh | */gh)
        if [ "${w[k + 1]:-}" = "pr" ] && [ "${w[k + 2]:-}" = "view" ]; then
          pv_view_flags "${w[@]:k+3}"
          return 0
        fi
        ;;
      eval)
        pv_text "${w[*]:k+1}"
        return 0
        ;;
      bash | sh | zsh | dash | */bash | */sh | */zsh | */dash)
        for ((j = k + 1; j < ${#w[@]}; j++)); do
          case "${w[j]}" in
            --*) ;;
            -*c*)
              pv_text "${w[j + 1]:-}"
              return 0
              ;;
          esac
        done
        ;;
    esac
  done
  return 0
}

PV_HEREDOC_RE='^(-?)[[:blank:]]*([^[:space:];&|()<>]+)'
PV_WORD_STOP=$'[ \t\n;|&()`#\\\\\'"$<]*'
PV_DQ_STOP='["\\$`]*'
PV_SQ_STOP="[']*"
PV_ANSI_STOP="['\\\\]*"
PV_LINE_STOP=$'[\n]*'

# The unread text is pv_b, then pv_s from pv_o on. Reading through a
# window keeps each step independent of the length of the whole command.
pv_fill() {
  if [ "${#pv_b}" -lt 512 ] && [ "$pv_o" -lt "$pv_n" ]; then
    pv_b+="${pv_s:pv_o:4096}"
    pv_o=$((pv_o + 4096))
  fi
  return 0
}

# Moves the unread text before the first match of the pattern $1 to pv_r.
pv_run() {
  local run
  pv_r=""
  while :; do
    pv_fill
    # shellcheck disable=SC2295
    run="${pv_b%%$1}"
    pv_r+="$run"
    pv_b="${pv_b:${#run}}"
    [ -z "$pv_b" ] && [ "$pv_o" -lt "$pv_n" ] || break
  done
  pv_fill
  return 0
}

# Tokenises the unread text up to the terminator in $1 — `)` or a
# backtick for a substitution, empty for the whole text — and hands each
# simple command to pv_command. A substitution inside a word is scanned
# as its own command and contributes nothing to the word.
pv_scan() {
  [ "$pv_depth" -lt 32 ] || return 0
  local pv_depth=$((pv_depth + 1))
  local end="$1" ch nx hd word="" has=0 act
  local -a words=()
  while [ "$pv_deny" -eq 0 ]; do
    # act — 1: end of word · 2: end of command · 3: end of this scan
    act=0
    pv_fill
    ch="${pv_b:0:1}"
    pv_b="${pv_b:1}"
    case "$ch" in
      '') act=3 ;;
      ' ' | $'\t') act=1 ;;
      $'\n' | ';' | '|' | '(') act=2 ;;
      '&')
        # `2>&1` and `&>file` are redirections, not the end of a command.
        act=2
        case "$word" in
          *'>' | *'<') act=0 ;;
        esac
        [ "${pv_b:0:1}" != ">" ] || act=0
        if [ "$act" -eq 0 ]; then
          word+="&"
          has=1
        fi
        ;;
      ')')
        act=2
        [ "$end" != ")" ] || act=3
        ;;
      '`')
        if [ "$end" = '`' ]; then
          act=3
        else
          has=1
          pv_scan '`'
        fi
        ;;
      '#')
        if [ "$has" -eq 1 ]; then
          word+="#"
        else
          pv_run "$PV_LINE_STOP"
        fi
        ;;
      \\)
        nx="${pv_b:0:1}"
        pv_b="${pv_b:1}"
        if [ "$nx" != $'\n' ]; then
          word+="$nx"
          has=1
        fi
        ;;
      "'")
        has=1
        pv_run "$PV_SQ_STOP"
        word+="$pv_r"
        pv_b="${pv_b:1}"
        ;;
      '"')
        has=1
        while :; do
          pv_run "$PV_DQ_STOP"
          word+="$pv_r"
          nx="${pv_b:0:2}"
          # shellcheck disable=SC1003,SC2016
          case "$nx" in
            '' | '"'*)
              pv_b="${pv_b:1}"
              break
              ;;
            '\$' | '\`' | '\"' | '\\')
              word+="${nx:1}"
              pv_b="${pv_b:2}"
              ;;
            \\$'\n') pv_b="${pv_b:2}" ;;
            \\*)
              word+="$nx"
              pv_b="${pv_b:2}"
              ;;
            '`'*)
              pv_b="${pv_b:1}"
              pv_scan '`'
              ;;
            '$(')
              pv_b="${pv_b:2}"
              pv_scan ')'
              ;;
            *)
              word+="\$"
              pv_b="${pv_b:1}"
              ;;
          esac
        done
        ;;
      '$')
        has=1
        case "${pv_b:0:1}" in
          '(')
            pv_b="${pv_b:1}"
            pv_scan ')'
            ;;
          "'")
            pv_b="${pv_b:1}"
            while :; do
              pv_run "$PV_ANSI_STOP"
              word+="$pv_r"
              nx="${pv_b:0:2}"
              case "$nx" in
                \\*)
                  word+="${nx:1}"
                  pv_b="${pv_b:2}"
                  ;;
                *)
                  pv_b="${pv_b:1}"
                  break
                  ;;
              esac
            done
            ;;
          '"') ;;
          *) word+="\$" ;;
        esac
        ;;
      '<')
        if [ "${pv_b:0:2}" = "<<" ]; then
          word+="<<<"
          has=1
          pv_b="${pv_b:2}"
        elif [ "${pv_b:0:1}" = "<" ] && [[ "${pv_b:1}" =~ $PV_HEREDOC_RE ]]; then
          pv_b="${pv_b:1+${#BASH_REMATCH[0]}}"
          hd="${BASH_REMATCH[2]//[\"\'\\]/}"
          pv_heredocs+=("${BASH_REMATCH[1]:-+}$hd")
        else
          word+="<"
          has=1
        fi
        ;;
      *)
        has=1
        pv_run "$PV_WORD_STOP"
        word+="$ch$pv_r"
        ;;
    esac
    if [ "$act" -ge 1 ] && [ "$has" -eq 1 ]; then
      words+=("$word")
      word=""
      has=0
    fi
    if [ "$act" -ge 2 ] && [ "${#words[@]}" -gt 0 ]; then
      pv_command "${words[@]}"
      words=()
    fi
    [ "$act" -lt 3 ] || return 0
    if [ "$act" -eq 2 ] && [ "$ch" = "(" ]; then
      pv_scan ')'
    elif [ "$act" -eq 2 ] && [ "$ch" = $'\n' ] && [ "${#pv_heredocs[@]}" -gt 0 ]; then
      # Here-document bodies start on the next line; drop them unread.
      for hd in "${pv_heredocs[@]}"; do
        while :; do
          pv_run "$PV_LINE_STOP"
          nx="${pv_b:0:1}"
          pv_b="${pv_b:1}"
          [ "${hd:0:1}" != "-" ] || pv_r="${pv_r#"${pv_r%%[!$'\t']*}"}"
          [ -n "$nx" ] && [ "$pv_r" != "${hd:1}" ] || break
        done
      done
      pv_heredocs=()
    fi
  done
  return 0
}

# Tokenises one command text. Byte-wise, so a long reply body stays cheap;
# every character the tokeniser acts on is ASCII.
pv_text() {
  local LC_ALL=C
  local pv_s="$1" pv_b="" pv_o=0 pv_n pv_r=""
  local -a pv_heredocs=()
  pv_n="${#pv_s}"
  pv_scan ''
  return 0
}

pv_deny=0
pv_depth=0
pv_text "$cmd"
if [ "$pv_deny" -eq 1 ]; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Use gh api instead -- gh pr view --comments misses review-body comments and suppressed co-pilot reviews","additionalContext":"WRONG TOOL: `gh pr view --comments` only shows issue-style comments, NOT inline review comments or suppressed co-pilot reviews. Use ALL THREE gh api endpoints (add `--paginate` to each so nothing past page 1 is missed): `gh api --paginate repos/{owner}/{repo}/pulls/{number}/comments` (inline diff comments), `gh api --paginate repos/{owner}/{repo}/issues/{number}/comments` (top-level conversation comments), and `gh api --paginate repos/{owner}/{repo}/pulls/{number}/reviews` (submitted review summaries -- prose feedback in a review `.body` with no inline comments appears in NONE of the others; check both `.body` and `.state`)."}}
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
if printf '%s' "$cmd" | grep -Eq 'gh[[:space:]]+pr[[:space:]]+(comment|review)([[:space:]]|$)'; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are about to post a reply to PR review feedback. Per the PR workflow rules: if you have not already this turn, invoke the superpowers:receiving-code-review skill and evaluate this feedback with technical rigor -- verify each claim against the code, then either push a fix commit or give a concrete technical rebuttal (never performative agreement, never silently ignore). End the reply with the attribution line: _Replied by Claude on Adam's behalf_"}}
JSON
  exit 0
fi

# --- Reply nudge (gh api ...pulls/*/comments POST) ---
if printf '%s' "$cmd" | grep -Eq 'gh[[:space:]]+api[[:space:]]' \
  && printf '%s' "$cmd" | grep -Eq 'pulls/[0-9]+/comments' \
  && printf '%s' "$cmd" | grep -Eq '(-X[[:space:]]*POST|--method[[:space:]]*POST|-f[[:space:]]|-F[[:space:]]|--field[[:space:]]|--input[[:space:]])'; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are about to post a reply to PR review feedback via gh api. Per the PR workflow rules: if you have not already this turn, invoke the superpowers:receiving-code-review skill and evaluate this feedback with technical rigor -- verify each claim against the code, then either push a fix commit or give a concrete technical rebuttal (never performative agreement, never silently ignore). End the reply with the attribution line: _Replied by Claude on Adam's behalf_"}}
JSON
  exit 0
fi

# --- Reading PR comments (load receiving-code-review skill) ---
if printf '%s' "$cmd" | grep -Eq 'gh[[:space:]]+api[[:space:]]' \
  && printf '%s' "$cmd" | grep -Eq 'pulls/[0-9]+/comments' \
  && ! printf '%s' "$cmd" | grep -Eq '(-X[[:space:]]*POST|--method[[:space:]]*POST|-f[[:space:]]|-F[[:space:]]|--field[[:space:]]|--input[[:space:]])'; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"You are reading PR review comments via the correct API method (gh api). If you have not already this turn, invoke the superpowers:receiving-code-review skill before responding to any feedback. This endpoint only returns inline diff comments -- also check `gh api --paginate repos/{owner}/{repo}/issues/{number}/comments` for top-level PR comments AND `gh api --paginate repos/{owner}/{repo}/pulls/{number}/reviews` for submitted review summaries (a COMMENTED/CHANGES_REQUESTED review can carry prose feedback in its `.body` with no inline comments; check both `.body` and `.state`). Add `--paginate` so feedback past page 1 is not missed. This is where suppressed co-pilot reviews hide -- they are real reviews that should be evaluated with the same rigor."}}
JSON
  exit 0
fi

exit 0
