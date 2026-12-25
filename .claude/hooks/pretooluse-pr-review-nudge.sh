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
# 1. GH PR VIEW REDIRECT (deny): fires before a `gh pr view --comments`
#    in the spellings gh accepts (`-c`, `-wc`, `--comments=true`). DENIES
#    the call — it misses review-body comments and suppressed co-pilot
#    reviews. Redirects to the `gh api` method. Two tests decide. A pass
#    that reads the command's words denies every such view it finds. The
#    regex this hook used before PLZG-226 still denies whatever it
#    matched, except in a command made only of words, quotes, `;`, `&&`,
#    `||`, `|`, plain redirections, quoted here-documents and a body
#    given as `"$(cat <<'EOF' ... EOF)"`: there the pass reads everything,
#    so text that only mentions the call passes.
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
# Two verdicts. The pass below reads the command's words, evaluating
# nothing, and denies a `gh pr view` it finds with --comments on.
# PV_DEV_RE is the test this hook had before PLZG-226; it matches the
# phrase anywhere on a line, quoted text included. The rule:
#   - the pass denies                        -> deny
#   - PV_DEV_RE matches, the pass allows     -> deny, unless the whole
#                                               command is simple
#   - neither                                -> no decision here
# Simple is a positive list, and the pass clears pv_simple at anything
# else: plain words, single and double quotes, backslash escapes, `;`,
# `&&`, `||`, `|`, newlines, redirections to a file or descriptor (`<`,
# `>`, `>>`, `>|`, `<>`, `<&`, `>&`, `&>`, `&>>`, with a descriptor
# number), and on a `gh` command a here-document with a quoted delimiter,
# one to a line, closed by its terminator, or one double-quoted word that
# is `"$(cat <<'DELIM'`, a body, `DELIM` and `)"` — the usual multi-line
# `--body`. A plain word is ASCII letters, digits and
# `_.,/:=+@%^~*?![]-`. Not simple: any other `$`, a backtick,
# `<(...)`, a parenthesis, a brace, a lone `&`, a comment, a here-string,
# an unquoted here-document delimiter, a here-document on another
# command, a `{name}` descriptor, an unclosed quote, a control or
# non-ASCII byte outside quotes, a keyword first in a command (`if`,
# `for`, `case`, `time`, `coproc`, `function`, `!`, `[[` and their kin),
# and a command over PV_MAX characters, which the pass does not read.
#
# So in a simple command a `gh pr comment --body '...'` that only quotes
# the phrase is one argument, not a view (PLZG-226), `--comments="false"`
# is the value `false`, and a flag that is another flag's value is no
# flag. Everything else PV_DEV_RE denied is still denied, and outside the
# simple grammar the pass can only add a deny (`-wc`, `"--comments"`,
# `$(gh pr view 5 -c)`). It follows quotes and escapes, so a word keeps
# its literal value after quote removal, and ends a command at `;`, `&`,
# `|`, a newline, a subshell's parenthesis, or the start or end of
# `$(...)`, backticks and `<(...)`. Redirections and here-document bodies
# are left out, and a flag after one is still read.
#
# Bounded on purpose — this is a nudge, not a parser. Only a command whose
# own first word is `gh` is read, after VAR=value prefixes and shell
# keywords; the arguments of any other command are never commands, so in
# a simple command a view run through `echo`, `xargs`, `ssh`, `eval` or
# `bash -c` is not denied. Nothing is expanded.

# 0 for a pflag true spelling. A false spelling, a value gh rejects
# (`maybe`) and a value this hook cannot read (`$FLAG`, `$'...'`) all
# count as off: the deny fires only when --comments is known to be on.
pv_true() {
  case "$1" in
    1 | t | T | true | TRUE | True) return 0 ;;
  esac
  return 1
}

# Reads the words after `gh` the way gh's flag parser does and sets
# pv_deny when they are `pr view` with --comments on. The last assignment
# before `--` wins: `-c --comments=false` is a plain view. -R, -q and -t
# take a value, so a `c` after one of them in a bundle such as `-Rc` is
# that value; -w and -c are booleans and bundle (`-wc`). A bundle is read
# only when every letter before a value is one of those five. gh rejects
# any other letter, and an expansion among the letters (`-"$x"`, `-c$x`)
# cannot be read, so such a bundle turns nothing on; an expansion in a
# value (`-cR"$repo"`) is only a value. Flags may stand before `pr` or
# `view`, as in `gh -R owner/repo pr view`.
pv_view() {
  local tok rest run on skip=0 want=0 n=0
  for tok in "$@"; do
    if [ "$skip" -eq 1 ]; then
      skip=0
      continue
    fi
    case "$tok" in
      --) break ;;
      --comments) want=1 ;;
      --comments=*)
        want=0
        ! pv_true "${tok#--comments=}" || want=1
        ;;
      --repo | --jq | --template | --json) skip=1 ;;
      --*) ;;
      -?*)
        rest="${tok#-}"
        run="${rest%%[!cw]*}"
        rest="${rest:${#run}}"
        on="$want"
        [[ "$run" != *c* ]] || on=1
        case "$rest" in
          '') ;;
          =*)
            if [ "${run: -1}" = "c" ]; then
              on=0
              ! pv_true "${rest:1}" || on=1
            fi
            ;;
          [Rqt]) skip=1 ;;
          [Rqt]*) ;;
          *) continue ;;
        esac
        want="$on"
        ;;
      *)
        n=$((n + 1))
        case "$n:$tok" in
          1:pr | 2:view) ;;
          1:* | 2:*) return 0 ;;
        esac
        ;;
    esac
  done
  if [ "$n" -ge 2 ] && [ "$want" -eq 1 ]; then
    pv_deny=1
  fi
  return 0
}

# A plain word character, and the rest of the text from the first one
# that is not: a blank, an operator, a quote, a control or non-ASCII byte.
PV_PLAIN='[]A-Za-z0-9_.,/:=+@%^~*?![-]'
PV_WORD_END='[!]A-Za-z0-9_.,/:=+@%^~*?![-]*'
PV_FD='^([0-9]+|\{[A-Za-z_][A-Za-z0-9_]*\})$'
PV_CHUNK=1024
PV_MAX=65536
# The deny test this hook had before PLZG-226, kept as the second verdict.
PV_DEV_RE='gh[[:space:]]+pr[[:space:]]+view[[:space:]]([^&|;]*[[:space:]])?(--comments|-c)([[:space:]]|$)'

# Moves the next piece of the command into pv_s, the window the pass reads
# from, so that no step copies more than the window. 1 at the end.
pv_more() {
  local piece="${pv_buf:pv_off:PV_CHUNK}"
  [ -n "$piece" ] || return 1
  pv_s+="$piece"
  pv_off=$((pv_off + ${#piece}))
}

# Grows the window until it holds a character of the bracket pattern $1,
# or the command ends.
pv_need() {
  # shellcheck disable=SC2295
  while [[ "$pv_s" != *$1* ]]; do
    pv_more || return 0
  done
}

# The one substitution in the simple grammar, `"$(cat <<'DELIM'`: the
# rest of that line empty, a body up to a line that is DELIM alone, then
# `)"`. Steps over it up to the closing quote and returns 0; otherwise it
# moves nothing and returns 1.
PV_CAT=$'^\\(cat <<(\'([A-Za-z0-9_]+)\'|"([A-Za-z0-9_]+)"|\\\\([A-Za-z0-9_]+))\n'
pv_cat() {
  local at=$((pv_off - ${#pv_s})) run delim
  pv_need $'[\n]'
  if [[ "$pv_s" =~ $PV_CAT ]]; then
    delim="${BASH_REMATCH[2]}${BASH_REMATCH[3]}${BASH_REMATCH[4]}"
    pv_s="${pv_s:${#BASH_REMATCH[0]}}"
    while :; do
      pv_need $'[\n]'
      [[ "$pv_s" == *$'\n'* ]] || break
      run="${pv_s%%$'\n'*}"
      pv_s="${pv_s:${#run}+1}"
      [ "$run" = "$delim" ] || continue
      [ "${#pv_s}" -ge 2 ] || pv_more || :
      [ "${pv_s:0:2}" = ')"' ] || break
      pv_s="${pv_s:1}"
      return 0
    done
  fi
  pv_s=""
  pv_off="$at"
  pv_more || :
  return 1
}

# Command position: VAR=value prefixes and shell keywords, then gh. Three
# keywords bring words of their own: `time` its `-p` and `--`, `function`
# a name, and `coproc` a name before `{`, `if`, `while` or `until`.
# Nothing else is stepped over. A keyword first is not simple.
pv_command() {
  case "$1" in
    if | then | elif | else | fi | for | select | while | until | do | done | \
      case | esac | coproc | function | time | '!' | '[[') pv_simple=0 ;;
  esac
  while [ "$#" -gt 0 ]; do
    case "$1" in
      [A-Za-z_]*=* | if | then | elif | else | do | while | until | '!' | '{') shift ;;
      time)
        shift
        [ "${1:-}" != "-p" ] || shift
        [ "${1:-}" != "--" ] || shift
        ;;
      function)
        shift
        [ "$#" -eq 0 ] || shift
        ;;
      coproc)
        shift
        case "${2:-}" in
          '{' | if | while | until) shift ;;
        esac
        ;;
      gh | */gh)
        shift
        pv_view "$@"
        return 0
        ;;
      *) return 0 ;;
    esac
  done
  return 0
}

# Reads the command up to the terminator $1 — `)` or a backtick for a
# substitution, empty for the whole text. A substitution is read as
# commands of its own; the word it stands in keeps a `$` for it and goes
# on after it. With $2 set the words are text and form no command, but a
# substitution among them still does. Whatever is outside the simple
# grammar clears pv_simple.
pv_scan() {
  if [ "$pv_depth" -ge 32 ]; then
    pv_simple=0
    return 0
  fi
  local pv_depth=$((pv_depth + 1))
  local end="$1" ch run rest k word="" has=0 dq=0 act redir=0 next doc=""
  local text="${2:-}" brace=0 fed=0 fresh=0 was sub=0
  local -a words=()
  while [ "$pv_deny" -eq 0 ]; do
    # act — 1: end of word · 2: end of command · 3: end of this scan
    # has — 0: no word · 1: unquoted text only · 2: quoted or expanded
    # was — 1: the opening double quote came just before this character
    act=0
    next=""
    was="$fresh"
    fresh=0
    # Inside double quotes only `"`, `\`, `$` and a backtick are special.
    if [ "$dq" -eq 1 ]; then
      pv_need '["\\$`]'
      run="${pv_s%%[\"\\\$\`]*}"
      word+="$run"
      pv_s="${pv_s:${#run}}"
      [ -z "$run" ] || was=0
    fi
    [ "${#pv_s}" -ge 8 ] || pv_more || :
    ch="${pv_s:0:1}"
    pv_s="${pv_s:1}"
    # Inside an unquoted `${...}` a parenthesis or `#` is text.
    if [ "$brace" -gt 0 ] && [[ "$ch" == [\(\)#] ]]; then
      has=2
      word+="$ch"
      continue
    fi
    case "$ch" in
      '')
        act=3
        [ "$dq" -eq 0 ] || pv_simple=0
        ;;
      ' ' | $'\t') act=1 ;;
      $'\n' | ';') act=2 ;;
      '|')
        act=2
        [ "${pv_s:0:1}" != "|" ] || pv_s="${pv_s:1}"
        ;;
      '&')
        act=2
        case "${pv_s:0:1}" in
          '&') pv_s="${pv_s:1}" ;;
          '>')
            act=1
            pv_s="${pv_s#>}"
            pv_s="${pv_s#>}"
            next=1
            ;;
          *) pv_simple=0 ;;
        esac
        ;;
      '(')
        # After text in its word `(` does not end the command, unless it
        # is the `()` of a function. `name=(...)` is an array literal, so
        # text; `!(...)` may be a pattern or a subshell, so it is read.
        pv_simple=0
        pv_need $'[! \t]'
        run="${pv_s%%[! $'\t']*}"
        if [ "$has" -eq 0 ] || [ "${pv_s:${#run}:1}" = ")" ]; then
          act=2
          pv_scan ')'
        else
          rest=""
          [[ "$word" != *= ]] || rest=text
          word+="\$"
          pv_scan ')' "$rest"
        fi
        ;;
      '}')
        pv_simple=0
        [ "$has" -ne 0 ] || has=1
        word+="}"
        [ "$brace" -eq 0 ] || brace=$((brace - 1))
        ;;
      ')')
        pv_simple=0
        act=2
        [ "$end" != ")" ] || act=3
        ;;
      '`')
        pv_simple=0
        if [ "$end" = '`' ]; then
          act=3
        else
          has=2
          word+="\$"
          pv_scan '`'
        fi
        ;;
      '#')
        if [ "$has" -ne 0 ]; then
          word+="#"
        else
          pv_simple=0
          pv_need $'[\n]'
          pv_s="${pv_s#"${pv_s%%$'\n'*}"}"
        fi
        ;;
      '"')
        has=2
        dq=$((1 - dq))
        fresh="$dq"
        ;;
      "'")
        has=2
        pv_need "[']"
        [[ "$pv_s" == *\'* ]] || pv_simple=0
        run="${pv_s%%\'*}"
        word+="$run"
        pv_s="${pv_s:${#run}+1}"
        ;;
      \\)
        ch="${pv_s:0:1}"
        if [ "$dq" -eq 1 ] && [[ "$ch" != [\"\\\$\`$'\n'] ]]; then
          word+="\\"
        else
          pv_s="${pv_s:1}"
          if [ "$ch" != $'\n' ]; then
            word+="$ch"
            has=2
          fi
        fi
        ;;
      '$')
        # The word keeps the `$`, so what the shell would put there is
        # never read as a flag or as a boolean. `$'...'` is skipped whole.
        # Only pv_cat's shape, once in a word of a gh command, is simple.
        has=2
        word+="\$"
        if [ "$dq$was$sub$pv_simple" = "1101" ] && pv_cat; then
          sub=1
          fed=1
        elif [ "${pv_s:0:1}" = "(" ]; then
          pv_simple=0
          pv_s="${pv_s:1}"
          pv_scan ')'
        elif [ "$dq${pv_s:0:1}" = "0{" ]; then
          pv_simple=0
          brace=$((brace + 1))
        elif [ "$dq${pv_s:0:1}" = "0'" ]; then
          pv_simple=0
          pv_s="${pv_s:1}"
          while :; do
            pv_need "['\\\\]"
            pv_s="${pv_s#"${pv_s%%[\'\\]*}"}"
            [ "${pv_s:0:1}" = "\\" ] || break
            [ "${#pv_s}" -ge 2 ] || pv_more || :
            pv_s="${pv_s:2}"
          done
          pv_s="${pv_s:1}"
        else
          pv_simple=0
        fi
        ;;
      '<' | '>')
        if [ "${pv_s:0:1}" = "(" ]; then
          # A process substitution is part of its word, as `$(...)` is.
          pv_simple=0
          has=2
          word+="\$"
          pv_s="${pv_s:1}"
          pv_scan ')'
        else
          # A redirection ends the word, or takes it when it is the
          # descriptor: unquoted digits or `{name}`. The operand that
          # follows is no argument; for `<<` and `<<-` it is the
          # here-document delimiter, and `<&-` and `>&-` have none.
          act=1
          if [ "$has" -eq 1 ] && [[ "$word" =~ $PV_FD ]]; then
            has=0
          fi
          next=1
          case "$ch${pv_s:0:2}" in
            '<<<')
              pv_simple=0
              pv_s="${pv_s:2}"
              ;;
            '<<-')
              pv_s="${pv_s:2}"
              next="-"
              ;;
            '<<'*)
              pv_s="${pv_s:1}"
              next="+"
              ;;
            '<&'* | '>&'*)
              pv_s="${pv_s:1}"
              pv_need $'[! \t]'
              run="${pv_s%%[! $'\t']*}"
              if [ "${pv_s:${#run}:1}" = "-" ]; then
                pv_s="${pv_s:${#run}+1}"
                next=""
              fi
              ;;
            '<>'* | '>>'* | '>|'*) pv_s="${pv_s:1}" ;;
          esac
        fi
        ;;
      *)
        [ "$has" -ne 0 ] || has=1
        # shellcheck disable=SC2053,SC2295
        [[ "$ch" == $PV_PLAIN ]] || pv_simple=0
        run="${pv_s%%$PV_WORD_END}"
        word+="$ch$run"
        pv_s="${pv_s:${#run}}"
        ;;
    esac
    if [ "$act" -ge 1 ]; then
      if [ "$has" -ne 0 ]; then
        case "$redir" in
          0) words+=("$word") ;;
          1) ;;
          *)
            # Simple only with a quoted delimiter, one to a line, on gh.
            [ "$has" -eq 2 ] && [ -z "$doc" ] || pv_simple=0
            [ "$pv_nodoc" -eq 1 ] || doc="$redir$word"
            fed=1
            ;;
        esac
        redir=0
      fi
      word=""
      has=0
      sub=0
    fi
    [ -z "$next" ] || redir="$next"
    [ "$act" -ge 2 ] || continue
    [ -n "$text" ] || [ "${#words[@]}" -eq 0 ] || pv_command "${words[@]}"
    case "$fed:${words[0]:-}" in
      1:gh | 1:*/gh | 0:*) ;;
      *) pv_simple=0 ;;
    esac
    fed=0
    words=()
    redir=0
    [ "$act" -lt 3 ] || return 0
    # A here-document body starts on the next line and is text. Without
    # its terminator line nothing is skipped, so no later command hides:
    # the pass goes back to the body's start and follows no further
    # here-document.
    if [ "$ch" = $'\n' ] && [ -n "$doc" ]; then
      k=$((pv_off - ${#pv_s}))
      while :; do
        pv_need $'[\n]'
        if [ -z "$pv_s" ]; then
          pv_s=""
          pv_off="$k"
          pv_nodoc=1
          pv_simple=0
          break
        fi
        run="${pv_s%%$'\n'*}"
        pv_s="${pv_s:${#run}+1}"
        [ "${doc:0:1}" != "-" ] || run="${run#"${run%%[!$'\t']*}"}"
        [ "$run" != "${doc:1}" ] || break
      done
      doc=""
    fi
  done
  return 0
}

# Byte-wise: every character the pass acts on is ASCII. Past PV_MAX the
# pass is skipped, so the old test alone decides.
pv_deny=0
pv_simple=0
if [ "${#cmd}" -le "$PV_MAX" ]; then
  pv_simple=1
  pv_depth=0
  pv_nodoc=0
  pv_buf="$cmd"
  pv_off=0
  pv_s=""
  LC_ALL=C pv_scan ''
fi
if [ "$pv_deny" -eq 0 ] && [ "$pv_simple" -eq 0 ] && grep -Eq "$PV_DEV_RE" <<<"$cmd"; then
  pv_deny=1
fi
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
# A here-string, not a pipe: under `pipefail` a `grep -q` that matches the
# first line and leaves fails the pipeline, and a multi-line reply then
# got no nudge.
if grep -Eq 'gh[[:space:]]+pr[[:space:]]+(comment|review)([[:space:]]|$)' <<<"$cmd"; then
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
