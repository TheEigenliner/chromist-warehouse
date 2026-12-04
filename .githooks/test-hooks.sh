#!/bin/sh
# Tests the hooks of this folder through real git commands, and the
# real-secret check, check-secret.sh, with strings that are built here. Run it
# from any folder of the repository:
#   .githooks/test-hooks.sh
# It needs git, gitleaks and the default shell tools of macOS. It prints one
# line per case and exits with 1 when any case fails.
#
# Each case gets its own throwaway repository, with core.hooksPath set to a
# copy of the hooks under test. A push case also gets a local bare remote. A
# blocked case has a control: the same commit or the same push must pass with
# --no-verify, so only the hook can be the cause.
#
# Every token-shaped string is built at runtime. No tracked file holds one,
# because the scan has no allow path. The throwaway repositories stay in the
# temporary folder of the system.

hooks=$(CDPATH= cd "$(dirname "$0")" && pwd) || exit 1

for tool in git gitleaks; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "test-hooks: $tool is not installed." >&2
    exit 1
  fi
done

# The owner's git settings and the variables of a running hook stay out of
# the cases.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML

work=$(mktemp -d) || exit 1
real_path=$PATH
total=0
failed=0

# report <pass|fail> <label> <note>
report() {
  total=$((total + 1))
  if [ "$1" = fail ]; then
    failed=$((failed + 1))
  fi
  printf '%s %2d. %s (%s)\n' "$1" "$total" "$2" "$3"
}

# Makes a throwaway repository with the hooks under test and no commit.
# Sets $repo.
empty_repo() {
  repo=$(mktemp -d "$work/repo.XXXXXX") || exit 1
  git -C "$repo" init -q || exit 1
  git -C "$repo" config user.name test
  git -C "$repo" config user.email test@example.invalid
  mkdir "$repo/.githooks" || exit 1
  for file in pre-commit pre-push gitleaks.toml check-config.sh scan-text.sh check-secret.sh; do
    cp "$hooks/$file" "$repo/.githooks/$file" || exit 1
  done
  git -C "$repo" config core.hooksPath .githooks
}

# Makes a throwaway repository with one base commit. The base commit skips
# the hook, so a broken hook fails its own cases and not the setup.
new_repo() {
  empty_repo
  echo base >"$repo/base.txt"
  git -C "$repo" add -A
  git -C "$repo" commit -q --no-verify -m base || exit 1
}

# plant <repository> <path> <text>: writes a file and stages it.
plant() {
  mkdir -p "$(dirname "$1/$2")"
  printf '%s\n' "$3" >"$1/$2"
  git -C "$1" add -- "$2"
}

# expect <blocked|passes> <label> <folder> [git options]: commits the staged
# changes from the folder and compares the result.
expect() {
  want=$1
  label=$2
  where=$3
  shift 3
  if (cd "$where" && git "$@" commit -q -m "test commit") >/dev/null 2>&1 </dev/null; then
    got=passes
  else
    got=blocked
  fi
  if [ "$got" != "$want" ]; then
    report fail "$label" "expected $want, got $got"
  elif [ "$want" = blocked ] &&
    ! (cd "$where" && git "$@" commit -q --no-verify -m "control") >/dev/null 2>&1 </dev/null; then
    report fail "$label" "the commit also fails without the hook"
  else
    report pass "$label" "$got"
  fi
}

# expect_config_block <label> [refused] [reason]: stages a clean change in
# $repo, commits it and expects the config check to block the commit. A config
# that is present must be one that gitleaks accepts, so only the check of the
# hook can be the cause; "refused" marks the one case where gitleaks must
# refuse it. The message must name the config and must not blame the staged
# changes. With a reason, the message must also hold that word.
expect_config_block() {
  label=$1
  reason=$3
  tracked="$repo/.githooks/gitleaks.toml"
  if [ "$2" != refused ] && [ -e "$tracked" ] &&
    ! printf 'clean\n' | gitleaks stdin --config "$tracked" --no-banner >/dev/null 2>&1; then
    report fail "$label" "gitleaks refuses this config, so the case proves nothing"
    return
  fi
  plant "$repo" hello.txt "hello"
  if message=$( (cd "$repo" && git commit -q -m "test commit") 2>&1 </dev/null); then
    report fail "$label" "expected blocked, got passes"
  elif ! printf '%s\n' "$message" | grep -qF '.githooks/gitleaks.toml'; then
    report fail "$label" "the message does not name the config"
  elif [ -n "$reason" ] && ! printf '%s\n' "$message" | grep -qF -- "$reason"; then
    report fail "$label" "the message does not give the reason, '$reason'"
  elif printf '%s\n' "$message" | grep -qF 'hold a secret'; then
    report fail "$label" "the message blames the staged changes"
  elif ! (cd "$repo" && git commit -q --no-verify -m "control") >/dev/null 2>&1 </dev/null; then
    report fail "$label" "the commit also fails without the hook"
  else
    report pass "$label" "blocked"
  fi
}

# Makes a throwaway repository with a local bare remote named origin. The
# base commit is on the branch main, and the remote holds it. The setup push
# skips the hook. Sets $repo and $remote.
push_repo() {
  new_repo
  git -C "$repo" branch -M main
  remote=$(mktemp -d "$work/remote.XXXXXX") || exit 1
  git init -q --bare "$remote" || exit 1
  git -C "$repo" remote add origin "$remote"
  git -C "$repo" push -q --no-verify origin main 2>/dev/null || exit 1
}

# commit_past_hook <repository> <path> <text> [message]: commits one file with
# --no-verify, so the commit-time hook does not see it.
commit_past_hook() {
  plant "$1" "$2" "$3"
  git -C "$1" commit -q --no-verify -m "${4:-test commit}" || exit 1
}

# pushed_text <repository> <revision>: the text that scan 1 of the pre-push
# hook reads for a push of that revision to origin. The options are the
# options of the hook.
pushed_text() {
  git -C "$1" log --format=raw --encoding=none -p --diff-merges=separate --root \
    --text --no-color --no-textconv --no-ext-diff --no-renames -U0 \
    "$2" --not --remotes=origin
}

# expect_push <blocked|passes> <label> <push arguments>: pushes from $repo and
# compares the result. A blocked case has a control: the same push must pass
# with --no-verify, so only the hook can be the cause.
expect_push() {
  want=$1
  label=$2
  shift 2
  if (cd "$repo" && git push -q "$@") >/dev/null 2>&1 </dev/null; then
    got=passes
  else
    got=blocked
  fi
  if [ "$got" != "$want" ]; then
    report fail "$label" "expected $want, got $got"
  elif [ "$want" = blocked ] &&
    ! (cd "$repo" && git push -q --no-verify "$@") >/dev/null 2>&1 </dev/null; then
    report fail "$label" "the push also fails without the hook"
  else
    report pass "$label" "$got"
  fi
}

# change_config <awk program>: rewrites the tracked config of $repo.
change_config() {
  awk "$1" "$hooks/gitleaks.toml" >"$repo/.githooks/gitleaks.toml" || exit 1
}

# add_rule_line <rule id> <line>: adds one line to a rule of the tracked
# config of $repo, directly after the id of the rule.
add_rule_line() {
  awk -v id="id = \"$1\"" -v line="$2" '{ print } $0 == id { print line }' \
    "$hooks/gitleaks.toml" >"$repo/.githooks/gitleaks.toml" || exit 1
}

# fill <count>: that many x characters on one line, with no newline.
fill() {
  if [ "$1" -gt 0 ]; then
    head -c "$1" /dev/zero | tr '\0' x
  fi
}

# clean_lines <count>: that many lines of 100 bytes with no secret.
clean_lines() {
  awk -v n="$1" 'BEGIN { for (i = 1; i <= n; i++) printf "clean line %088d\n", i }'
}

# write_boundary_file <path> <lines|one-line> <cut> <pad> <secret text>:
# writes a large file with the secret text a little before the byte <cut>.
# A larger pad moves the secret text forward by the same count of bytes.
write_boundary_file() {
  case $2 in
    lines)
      {
        clean_lines $((($3 - 5000) / 101))
        fill "$4"
        echo
        printf '%s\n' "$5"
        clean_lines 1400
      } >"$1"
      ;;
    one-line)
      {
        fill $(($3 - 5000))
        fill "$4"
        printf ' %s ' "$5"
        fill 135000
        echo
      } >"$1"
      ;;
  esac
}

# staged_text <repository>: the text that scan 1 of the hook reads. The
# options are the options of the hook.
staged_text() {
  git -C "$1" diff --cached --text --no-color --no-textconv --no-ext-diff -U0
}

# boundary_case <label> <file name> <lines|one-line> <cut> <secret text>
#   <needle> <before> <miss|any>
# Stages a large file, so that <before> bytes of the needle sit before the
# byte <cut> of the staged text. Then it expects a blocked commit.
# With "miss" the case first proves its own offset: gitleaks reads the same
# text with no preparation and must miss the secret. When gitleaks finds it
# there, gitleaks has changed, and the case would prove nothing.
# The commit runs with no scan 2, so the case does not depend on the file
# names that "gitleaks git" skips.
boundary_case() {
  label=$1
  name=$2
  shape=$3
  cut=$4
  secret=$5
  needle=$6
  want_at=$(($4 - $7))
  raw=$8
  new_repo
  pad=0
  for try in 1 2; do
    write_boundary_file "$repo/$name" "$shape" "$cut" "$pad" "$secret"
    git -C "$repo" add -- "$name"
    staged_text "$repo" >"$work/staged-text"
    at=$(LC_ALL=C grep -a -b -o -F -- "$needle" "$work/staged-text" | head -n 1 | cut -d: -f1)
    if [ -z "$at" ]; then
      report fail "$label" "the staged text does not hold the secret"
      return
    fi
    pad=$((pad + want_at - at))
    if [ "$pad" -lt 0 ]; then
      report fail "$label" "the secret cannot move back to byte $want_at"
      return
    fi
  done
  if [ "$at" -ne "$want_at" ]; then
    report fail "$label" "the secret is at byte $at and not at byte $want_at"
  elif [ "$raw" = miss ] &&
    ! gitleaks stdin --config "$hooks/gitleaks.toml" --ignore-gitleaks-allow --redact --no-banner \
      <"$work/staged-text" >/dev/null 2>&1; then
    report fail "$label" "gitleaks finds the secret with no preparation, so the cut or the skip has moved"
  else
    # With no scan 2, only scan 1 can block the commit.
    export SKIPPED_SCAN=git
    with_path "$one_scan_bin:$real_path" expect blocked "$label" "$repo"
    unset SKIPPED_SCAN
  fi
}

# push_boundary_case <label> <file name> <cut> <before>
# Makes one commit with a large file, so that <before> bytes of the token sit
# before the byte <cut> of the text of scan 1. Then it expects a blocked push.
# The case first proves its own offset, as boundary_case does with "miss".
# The push runs with no scan 2, so the case does not depend on the file names
# that "gitleaks git" skips.
push_boundary_case() {
  label=$1
  name=$2
  cut=$3
  want_at=$(($3 - $4))
  push_repo
  pad=0
  amend=
  for try in 1 2; do
    write_boundary_file "$repo/$name" lines "$cut" "$pad" "$token"
    git -C "$repo" add -- "$name"
    git -C "$repo" commit -q --no-verify $amend -m "a large file" || exit 1
    amend=--amend
    pushed_text "$repo" main >"$work/pushed-text"
    at=$(LC_ALL=C grep -a -b -o -F -- "$token" "$work/pushed-text" | head -n 1 | cut -d: -f1)
    if [ -z "$at" ]; then
      report fail "$label" "the text of scan 1 does not hold the token"
      return
    fi
    pad=$((pad + want_at - at))
    if [ "$pad" -lt 0 ]; then
      report fail "$label" "the token cannot move back to byte $want_at"
      return
    fi
  done
  if [ "$at" -ne "$want_at" ]; then
    report fail "$label" "the token is at byte $at and not at byte $want_at"
  elif ! gitleaks stdin --config "$hooks/gitleaks.toml" --ignore-gitleaks-allow --redact --no-banner \
    <"$work/pushed-text" >/dev/null 2>&1; then
    report fail "$label" "gitleaks finds the token with no preparation, so the cut has moved"
  else
    # With no scan 2, only scan 1 can block the push.
    export SKIPPED_SCAN=git
    with_path "$one_scan_bin:$real_path" expect_push blocked "$label" origin main
    unset SKIPPED_SCAN
  fi
}

# with_path <PATH> <command>: runs the command with another PATH.
with_path() {
  PATH=$1
  shift
  "$@"
  PATH=$real_path
}

# A gitleaks with one scan off. First in PATH, it does nothing for the scan
# that $SKIPPED_SCAN names, "stdin" or "git", and it is the real gitleaks for
# the other scan.
# A stdin scan of one line is a canary scan of the config check. It stays
# real, so the config check cannot be the cause of a blocked commit.
REAL_GITLEAKS=$(command -v gitleaks)
export REAL_GITLEAKS
one_scan_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
cat >"$one_scan_bin/gitleaks" <<'FAKE'
#!/bin/sh
if [ "$1" != "$SKIPPED_SCAN" ]; then
  exec "$REAL_GITLEAKS" "$@"
fi
if [ "$1" != stdin ]; then
  exit 0
fi
input=$(cat)
if [ "$(($(printf '%s\n' "$input" | wc -l)))" -gt 1 ]; then
  exit 0
fi
printf '%s\n' "$input" | "$REAL_GITLEAKS" "$@"
FAKE
chmod +x "$one_scan_bin/gitleaks"

# rand <count>: random letters and digits.
rand() {
  LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"
}

# The fixed tails keep a letter and a digit in every string.
password="$(rand 10)x7"
token="ghp_$(rand 34)7Q"
token_line="token = \"$token\""
sep='://'
with_password="app:${password}@db.example.invalid/shop"
no_password="app@db.example.invalid/shop"
turnstile_prefix=0x4AAAAAAA
turnstile_secret="${turnstile_prefix}$(rand 23)x7"
turnstile_site="${turnstile_prefix}$(rand 12)x7"
allow_all="[allowlist]
paths = ['''.*''']"

# --- Clean commits.

empty_repo
plant "$repo" hello.txt "hello"
git -C "$repo" add .githooks
expect passes "a clean first commit" "$repo"

new_repo
plant "$repo" hello.txt "hello"
expect passes "a clean later commit" "$repo"

new_repo
plant "$repo" "sub/new file.txt" "hello"
expect passes "a clean commit from a subfolder" "$repo/sub"

new_repo
git -C "$repo" rm -q base.txt
expect passes "a clean commit that only deletes a file" "$repo"

# --- The two rules of the tracked config.

for scheme in postgres postgresql postgresql+psycopg postgresql+psycopg_async POSTGRES; do
  new_repo
  plant "$repo" settings.txt "DATABASE_URL=${scheme}${sep}${with_password}"
  expect blocked "a Postgres URL with a password, scheme $scheme" "$repo"
done

new_repo
plant "$repo" settings.txt "DATABASE_URL=postgres${sep}:${password}@db.example.invalid/shop"
expect blocked "a Postgres URL with a password and an empty user name" "$repo"

for quote in '"' "'"; do
  new_repo
  plant "$repo" settings.txt "DATABASE_URL=postgres${sep}app:ab${quote}${password}@db.example.invalid/shop"
  expect blocked "a Postgres URL with the quote $quote in the password" "$repo"
done

new_repo
plant "$repo" settings.txt "DATABASE_URL=postgres${sep}${no_password}
DATABASE_URL=postgresql${sep}${no_password}
DATABASE_URL=postgresql+psycopg${sep}${no_password}
DATABASE_URL=postgresql+psycopg_async${sep}${no_password}
DATABASE_URL=POSTGRES${sep}${no_password}
DATABASE_URL=postgres${sep}app@localhost:5432/shop"
expect passes "a Postgres URL with no password, in every scheme form" "$repo"

new_repo
plant "$repo" db.py "url = \"postgres${sep}app:\"+password+\"@db.example.invalid/shop\""
expect passes "a Postgres URL that code joins around a variable" "$repo"

new_repo
plant "$repo" notes.txt "widget ${turnstile_secret}"
expect blocked "the shape of a Turnstile secret key, ${#turnstile_secret} characters" "$repo"

new_repo
plant "$repo" notes.txt "widget_${turnstile_secret}"
expect blocked "the shape of a Turnstile secret key after an underscore" "$repo"

new_repo
plant "$repo" notes.txt "first\\n${turnstile_secret}"
expect blocked "the shape of a Turnstile secret key after an escaped newline" "$repo"

new_repo
plant "$repo" page.html "<div class=\"cf-turnstile\" data-sitekey=\"${turnstile_site}\"></div>
widget_${turnstile_site}"
expect passes "the shape of a Turnstile site key, ${#turnstile_site} characters" "$repo"

# --- The default rules.

new_repo
plant "$repo" s.txt "$token_line"
expect blocked "a token that a default rule covers" "$repo"

empty_repo
plant "$repo" s.txt "$token_line"
expect blocked "a token in a first commit" "$repo"

new_repo
plant "$repo" base.txt "$token_line"
expect blocked "a token added to a tracked file" "$repo"

new_repo
plant "$repo" "sub/my file.txt" "$token_line"
expect blocked "a token in a file with a spaced name, from a subfolder" "$repo/sub"

# --- The bypass cases of M0-1 check 5.

new_repo
plant "$repo" s.txt "$token_line # gitleaks:allow"
expect blocked "a token behind an allow comment" "$repo"

# The next four cases stage a clean change, so only the ban on the root files
# can block the commit.
new_repo
printf '%s\n' "$allow_all" >"$repo/.gitleaks.toml"
plant "$repo" hello.txt "hello"
expect blocked "a root config file is present" "$repo"

new_repo
plant "$repo" .gitleaks.toml "$allow_all"
rm -f "$repo/.gitleaks.toml"
plant "$repo" hello.txt "hello"
expect blocked "a root config file that is only staged" "$repo"

new_repo
echo x >"$repo/.gitleaksignore"
plant "$repo" hello.txt "hello"
expect blocked "a root ignore file is present" "$repo"

new_repo
plant "$repo" .gitleaksignore "x"
rm -f "$repo/.gitleaksignore"
plant "$repo" hello.txt "hello"
expect blocked "a root ignore file that is only staged" "$repo"

new_repo
plant "$repo" s.txt "$token_line"
printf '%s\n' "$allow_all" >"$work/allow-all.toml"
export GITLEAKS_CONFIG="$work/allow-all.toml"
expect blocked "a token with the GITLEAKS_CONFIG variable set" "$repo"
unset GITLEAKS_CONFIG

new_repo
plant "$repo" s.txt "$token_line"
export GITLEAKS_CONFIG_TOML="$allow_all"
expect blocked "a token with the GITLEAKS_CONFIG_TOML variable set" "$repo"
unset GITLEAKS_CONFIG_TOML

new_repo
plant "$repo" .gitattributes "s.txt -diff"
plant "$repo" s.txt "$token_line"
expect blocked "a token behind a tracked git attribute, -diff" "$repo"

new_repo
plant "$repo" .gitattributes "s.txt binary"
plant "$repo" s.txt "$token_line"
expect blocked "a token behind a tracked git attribute, binary" "$repo"

new_repo
mkdir -p "$repo/.git/info"
echo "s.txt -diff" >"$repo/.git/info/attributes"
plant "$repo" s.txt "$token_line"
expect blocked "a token behind a git attribute in .git/info" "$repo"

new_repo
plant "$repo" s.txt "$token_line"
expect blocked "a token with color.diff=always on the command line" "$repo" -c color.diff=always

new_repo
git -C "$repo" config color.ui always
plant "$repo" s.txt "$token_line"
expect blocked "a token with color.ui=always in the repository" "$repo"

new_repo
git -C "$repo" config diff.hide.textconv "sh -c 'echo nothing'"
plant "$repo" .gitattributes "s.txt diff=hide"
plant "$repo" s.txt "$token_line"
expect blocked "a token behind a textconv diff driver" "$repo"

new_repo
git -C "$repo" config diff.external "sh -c 'true'"
plant "$repo" s.txt "$token_line"
expect blocked "a token behind an external diff driver" "$repo"

new_repo
printf 'bin\0 %s\n' "$token_line" >"$repo/b.bin"
git -C "$repo" add b.bin
expect blocked "a token in a file with a NUL byte" "$repo"

# --- A linked worktree.

new_repo
linked=$(mktemp -d "$work/linked.XXXXXX") || exit 1
git -C "$repo" worktree add -q "$linked/wt" -b linked || exit 1
plant "$linked/wt" hello.txt "hello"
expect passes "a clean commit in a linked worktree" "$linked/wt"
plant "$linked/wt" s.txt "$token_line"
expect blocked "a token in a linked worktree" "$linked/wt"

# --- The tracked config.

# Every case of this part stages a clean change, so only the config check
# can block the commit.

new_repo
rm -f "$repo/.githooks/gitleaks.toml"
expect_config_block "the tracked config is missing"

for table in '[allowlist]' '[[allowlists]]' '[[AllowLists]]' '[[rules.allowlists]]'; do
  new_repo
  printf '\n%s\npaths = [%s]\n' "$table" "'''.*'''" >>"$repo/.githooks/gitleaks.toml"
  expect_config_block "the tracked config holds an allowlist, spelling $table"
done

new_repo
printf '[extend]\nuseDefault = true\ndisabledRules = ["github-pat"]\n' >"$repo/.githooks/gitleaks.toml"
expect_config_block "the tracked config holds a disabled rule"

new_repo
printf '[extend]\nuseDefault = false\n' >"$repo/.githooks/gitleaks.toml"
expect_config_block "the tracked config leaves the default rules off"

# --- The canary scan. Each config below passes the text check, and gitleaks
# accepts it. Only a scan of the three canary strings shows the fault.

new_repo
change_config '$0 != "[extend]"'
expect_config_block "the [extend] line is removed and the default rules line stays"

new_repo
change_config '$0 == "useDefault = true" { next } { print } $0 == "id = \"postgres-url-password\"" { print "useDefault = true" }'
expect_config_block "the default rules line sits under a rules table"

for line in 'keywords = ["neon"]' 'skipReport = true'; do
  new_repo
  add_rule_line postgres-url-password "$line"
  expect_config_block "the Postgres rule is made narrower, with ${line%% *}"
done

new_repo
change_config '/^regex = .*postgres/ { sub(/\(\?i\)/, "") } { print }'
expect_config_block "the Postgres rule is made narrower, to a lower-case scheme"

new_repo
add_rule_line turnstile-secret-key 'keywords = ["turnstile"]'
expect_config_block "the Turnstile rule is made narrower, with keywords"

new_repo
change_config '/^regex = .*0x4AAAAAAA/ { sub(/0x4/, "\\b0x4") } { print }'
expect_config_block "the Turnstile rule is made narrower, to a word boundary"

new_repo
printf '\n[[rules]]\nid = "anthropic-api-key"\ndescription = "A narrow copy of a default rule"\nregex = %s\n' \
  "'''sk-ant-api03-never'''" >>"$repo/.githooks/gitleaks.toml"
expect_config_block "a rule replaces the default rule of the canary token, under the same id"

new_repo
printf '[[rules]\nid =\n' >"$repo/.githooks/gitleaks.toml"
expect_config_block "the tracked config is one that gitleaks refuses" refused

# --- A key that the words of the text check do not show. gitleaks accepts
# each config below, and it still finds the three canary strings. So only the
# ban of its case can block the commit.

# add_allow_table <key>: adds a table with that key to the tracked config of
# $repo. The table allows the prefix of the default-rule token.
add_allow_table() {
  printf '\n[%s]\nregexes = [%s]\n' "$1" "'''ghp_'''" >>"$repo/.githooks/gitleaks.toml"
}

# add_extend_line <line>: adds one line to the [extend] table of the tracked
# config of $repo, directly after the default rules line.
add_extend_line() {
  {
    sed '/^useDefault = true$/q' "$hooks/gitleaks.toml"
    printf '%s\n' "$1"
    sed '1,/^useDefault = true$/d' "$hooks/gitleaks.toml"
  } >"$repo/.githooks/gitleaks.toml"
}

# expect_hidden_block <label> <reason>: the tracked config of $repo holds an
# allow path or a disabled rule that the words of the text check do not show.
# The case first proves that: with this config, gitleaks must miss the
# default-rule token. When gitleaks finds the token, gitleaks has changed, and
# the case would prove nothing. The message of the blocked commit must hold
# the reason.
expect_hidden_block() {
  if ! printf '%s\n' "$token" |
    gitleaks stdin --config "$repo/.githooks/gitleaks.toml" --ignore-gitleaks-allow --redact --no-banner >/dev/null 2>&1; then
    report fail "$1" "gitleaks finds the token or refuses the config, so the config hides no allow path"
    return
  fi
  expect_config_block "$1" "" "$2"
}

# An escape in the config. TOML reads an escape inside a quoted key, so a key
# can spell "allowlist" or "disabledRules" with no such word in the file.
# Each escape is built here from pieces: $esc is one backslash. It reaches
# printf as an argument, because a printf can read an escape in its format.
esc='\'

# Of the escapes that can spell any character, gitleaks 8.30.1 reads two in a
# key: a "u" with four digits and a "U" with eight. Each escape below spells
# the first letter of its key.
for form in u00 U000000; do
  new_repo
  add_allow_table "\"${esc}${form}61llowlist\""
  expect_hidden_block "a table key spells an allowlist with the escape $esc${form%%0*}" escape

  new_repo
  add_extend_line "\"${esc}${form}64isabledRules\" = [\"github-pat\"]"
  expect_hidden_block "a key spells the disabled rules with the escape $esc${form%%0*}" escape
done

# gitleaks 8.30.1 refuses the "x" form in a key, but a later reader can accept
# it. In a pattern it is a regex escape, so gitleaks accepts this config: the
# Turnstile rule spells one "A" of its prefix as an escape, and it still finds
# its canary.
new_repo
sed '/^regex = /s/0x4A/0x4\\x41/' "$hooks/gitleaks.toml" >"$repo/.githooks/gitleaks.toml"
expect_config_block "a pattern holds the escape ${esc}x" "" escape

# A letter outside ASCII in the config. gitleaks makes each key lower-case
# and compares it with no regard to letter case. So two letters outside ASCII
# spell an ASCII letter with no escape: U+0130, a capital I with a dot, reads
# as "i", and U+017F, the long s, reads as "s". Each letter is built here
# from its two bytes.
i_dot=$(printf '\304\260')
long_s=$(printf '\305\277')

new_repo
add_allow_table "\"allowl${i_dot}st\""
expect_hidden_block "a table key spells an allowlist with the letter U+0130" ASCII

new_repo
add_allow_table "\"allowli${long_s}t\""
expect_hidden_block "a table key spells an allowlist with the letter U+017F" ASCII

new_repo
add_extend_line "\"d${i_dot}sabledRules\" = [\"github-pat\"]"
expect_hidden_block "a key spells the disabled rules with the letter U+0130" ASCII

new_repo
add_extend_line "\"di${long_s}abledRules\" = [\"github-pat\"]"
expect_hidden_block "a key spells the disabled rules with the letter U+017F" ASCII

# The ban is on every byte outside ASCII, also in a comment.
new_repo
printf '# caf%s\n' "$(printf '\303\251')" >>"$repo/.githooks/gitleaks.toml"
expect_config_block "a comment of the tracked config holds a letter outside ASCII" "" ASCII

# The ban also covers a control byte. This line ends with a carriage return.
new_repo
printf '# a line\r\n' >>"$repo/.githooks/gitleaks.toml"
expect_config_block "a comment of the tracked config holds a carriage return" "" ASCII

# Another config file. The [extend] table can name a file by a path, and
# gitleaks then reads the rules and the allow paths of that file. This file
# holds the tracked config and a table that allows the prefix of the
# default-rule token. So the tracked config of each case holds no word of an
# allow path, and gitleaks still finds the three canary strings.
other_config="$work/other-config.toml"
{
  cat "$hooks/gitleaks.toml"
  printf '\n[allowlist]\nregexes = [%s]\n' "'''ghp_'''"
} >"$other_config"

new_repo
printf '[extend]\npath = "%s"\n' "$other_config" >"$repo/.githooks/gitleaks.toml"
expect_hidden_block "the tracked config extends another config by a path" "another config"

# gitleaks reads a key in any letter case, and TOML has more than one form
# for a table.
new_repo
printf 'extend = { PATH = "%s" }\n' "$other_config" >"$repo/.githooks/gitleaks.toml"
expect_hidden_block "the tracked config extends another config, with an inline table and an upper-case key" "another config"

# The ban is on the word, so it also refuses a rule that names a path. Before
# the ban, the canary scan blocked this config: a stdin scan has no path, so
# the rule did not find its canary.
new_repo
add_rule_line postgres-url-password "path = '''env\$'''"
expect_config_block "the Postgres rule is made narrower, with path" "" "another config"

# The check itself, on the unchanged tracked config.
new_repo
if output=$(cd "$repo" && sh .githooks/check-config.sh pre-commit .githooks/gitleaks.toml 2>&1) &&
  [ -z "$output" ]; then
  report pass "the config check passes the tracked config and prints nothing" "silent"
else
  report fail "the config check passes the tracked config and prints nothing" "it failed or it printed text"
fi

# new_repo has a loop variable of its own, so this one has another name.
for shared in check-config.sh scan-text.sh; do
  new_repo
  rm -f "$repo/.githooks/$shared"
  plant "$repo" hello.txt "hello"
  expect blocked "the shared file $shared is missing" "$repo"
done

# --- The read boundary of scan 1. gitleaks cuts the text of "gitleaks stdin"
# near byte 125,000 when the text has no empty line, and it misses a secret
# on the cut. Each case of boundary_case commits with no scan 2, so only scan
# 1 can block. gitleaks 8.30.1 also makes scan 2 skip each file name below,
# but no case depends on that.
# The token stands alone here. With a word such as "token" before it, a
# general rule of gitleaks also matches the first half of a cut token.

boundary_case "a default-rule token on the read boundary, in package-lock.json" \
  package-lock.json lines 125000 "$token" "$token" 20 miss

boundary_case "a Postgres URL with a password on the read boundary, in poetry.lock" \
  poetry.lock lines 125000 "DATABASE_URL=postgres${sep}${with_password}" "postgres${sep}" 18 miss

boundary_case "a token on the read boundary inside one line of 255 KB, in pnpm-lock.yaml" \
  pnpm-lock.yaml one-line 125000 "$token" "$token" 20 miss

# The preparation makes cuts of its own. A secret on one of them must still
# be found. gitleaks alone finds these, so they prove no offset.
for cut in 64000 80000 128000 144000; do
  boundary_case "a token on a cut of the preparation, at byte $cut" \
    package-lock.json lines "$cut" "$token" "$token" 20 any
done

# gitleaks skips a whole input when it holds the marker of a binary format at
# a fixed place: the first bytes, byte 128, byte 257 or byte 32,769. So a
# marker in the staged text must not hide a token from scan 1.
marked() {
  printf '%s\n%s' "$1" "$token"
}

boundary_case "a token after a marker at byte 128 of the staged text, in go.sum" \
  go.sum lines 128 "$(marked DICM)" DICM 0 miss

boundary_case "a token after a marker at byte 257 of the staged text, in package-lock.json" \
  package-lock.json lines 257 "$(marked ustar)" ustar 0 miss

boundary_case "a token after a marker at byte 32,769 of the staged text, in package-lock.json" \
  package-lock.json lines 32769 "$(marked CD001)" CD001 0 miss

# This marker is at the first byte of a piece of the preparation. The token
# is 36,000 bytes later, so no other piece holds it. gitleaks alone finds it.
boundary_case "a token in a piece of the preparation that starts with a marker" \
  package-lock.json lines 64000 "MZ
$(clean_lines 360)
$token" MZ 0 any

new_repo
clean_lines 3000 >"$repo/big.txt"
git -C "$repo" add big.txt
expect passes "a clean commit of 300 KB" "$repo"

new_repo
{
  fill 300000
  echo
} >"$repo/package-lock.json"
git -C "$repo" add package-lock.json
expect passes "a clean commit with one line of 300 KB" "$repo"

# --- Each scan alone. The gitleaks with one scan off does nothing for one
# scan and is the real gitleaks for the other, so the scan that is left must
# hold the tracked config to block a Postgres URL.
# The canary scans of the config check stay real, so the config check cannot
# be the cause of a blocked commit. The clean commit of each round proves
# that.

for scan in stdin git; do
  export SKIPPED_SCAN=$scan
  new_repo
  plant "$repo" hello.txt "hello"
  with_path "$one_scan_bin:$real_path" expect passes "a clean commit, with no '$scan' scan" "$repo"
  new_repo
  plant "$repo" settings.txt "DATABASE_URL=postgres${sep}${with_password}"
  with_path "$one_scan_bin:$real_path" expect blocked "a Postgres URL with a password, with no '$scan' scan" "$repo"
  unset SKIPPED_SCAN
done

# --- The hook fails closed.

# A PATH with no gitleaks: each folder that holds gitleaks is left out.
bare_path=
old_ifs=$IFS
IFS=:
for dir in $real_path; do
  if [ -n "$dir" ] && [ ! -x "$dir/gitleaks" ]; then
    bare_path="${bare_path:+$bare_path:}$dir"
  fi
done
IFS=$old_ifs

new_repo
plant "$repo" hello.txt "hello"
# A new shell looks the tools up again; this shell remembers where git is.
if PATH=$bare_path /bin/sh -c 'command -v git && ! command -v gitleaks' >/dev/null 2>&1; then
  with_path "$bare_path" expect blocked "gitleaks is missing from PATH" "$repo"
else
  report fail "gitleaks is missing from PATH" "no PATH holds git and no gitleaks"
fi

# A fake mktemp comes first on PATH for the next cases.
fake_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
printf '#!/bin/sh\nexit 1\n' >"$fake_bin/mktemp"
chmod +x "$fake_bin/mktemp"

new_repo
plant "$repo" hello.txt "hello"
with_path "$fake_bin:$real_path" expect blocked "mktemp fails" "$repo"

# This mktemp makes each temporary file in a known folder and leaves a mark.
# The fake gitleaks interrupts the shell that started it while those files
# exist. For scan 1 it also interrupts the shell above that one, because a
# subshell of scan-text.sh starts gitleaks. So the case interrupts the shared
# file in scan 1 and the hook in scan 2. It is the real gitleaks for a stdin
# scan of one line, which is a canary scan of the config check, so the hook
# reaches its own scans.
temp_files=$(mktemp -d "$work/temp.XXXXXX") || exit 1
real_mktemp=$(command -v mktemp)
printf '#!/bin/sh\n: >"%s"\nexec "%s" "%s"\n' \
  "$work/mktemp-ran" "$real_mktemp" "$temp_files/staged.XXXXXX" >"$fake_bin/mktemp"
cat >"$fake_bin/gitleaks" <<'FAKE'
#!/bin/sh
if [ "$1" = stdin ]; then
  input=$(cat)
  if [ "$(($(printf '%s\n' "$input" | wc -l)))" -le 1 ]; then
    printf '%s\n' "$input" | "$REAL_GITLEAKS" "$@"
    exit
  fi
fi
if [ "$1" = stdin ]; then
  above=$(ps -o ppid= -p "$PPID")
  kill -TERM "$PPID" $((above))
else
  kill -TERM "$PPID"
fi
exit 0
FAKE
chmod +x "$fake_bin/gitleaks"

new_repo
plant "$repo" hello.txt "hello"
with_path "$fake_bin:$real_path" expect blocked "the hook is interrupted during a scan" "$repo"
if [ ! -e "$work/mktemp-ran" ]; then
  report fail "no temporary file stays after an interrupt" "the hook made no temporary file"
elif [ -n "$(ls -A "$temp_files")" ]; then
  report fail "no temporary file stays after an interrupt" "a file stays"
else
  report pass "no temporary file stays after an interrupt" "none stays"
fi

# --- The pre-push hook. Each case is a real "git push" to a local bare remote.

# clean_commit <file name>: a clean commit in $repo, through the commit-time
# hook.
clean_commit() {
  plant "$repo" "$1" "hello"
  git -C "$repo" commit -q -m "a clean commit" >/dev/null 2>&1 || exit 1
}

push_repo
clean_commit one.txt
clean_commit two.txt
expect_push passes "push: clean commits on an existing branch" origin main

push_repo
git -C "$repo" checkout -q -b topic
clean_commit one.txt
clean_commit two.txt
expect_push passes "push: clean commits on a new branch" origin topic

push_repo
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token in a commit that was made with --no-verify" origin main

push_repo
commit_past_hook "$repo" settings.txt "DATABASE_URL=postgres${sep}${with_password}"
expect_push blocked "push: a Postgres URL with a password in a commit made with --no-verify" origin main

push_repo
commit_past_hook "$repo" notes.txt "widget_${turnstile_secret}"
expect_push blocked "push: the shape of a Turnstile secret key in a commit made with --no-verify" origin main

# "git am" runs no commit-time hook.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" format-patch -q -1 --stdout >"$work/secret.patch" || exit 1
git -C "$repo" reset -q --hard HEAD~1
git -C "$repo" am -q "$work/secret.patch" >/dev/null 2>&1 || exit 1
expect_push blocked "push: a token in a commit that was applied with git am" origin main

# The commit-time hook does not read the message, so this commit passes it.
push_repo
plant "$repo" hello.txt "hello"
git -C "$repo" commit -q -m "add a greeting, $token_line" >/dev/null 2>&1 || exit 1
expect_push blocked "push: a token in a commit message only" origin main

# Scan 1 of the commit-time hook also reads a removed line, so the second
# commit skips that hook too.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" rm -q s.txt
git -C "$repo" commit -q --no-verify -m "remove the file" || exit 1
expect_push blocked "push: a token that one commit adds and a later commit removes" origin main

# Both parents of this merge commit are clean. The token is in the merge
# commit only.
push_repo
git -C "$repo" checkout -q -b side
clean_commit side.txt
git -C "$repo" checkout -q main
clean_commit main.txt
git -C "$repo" merge -q --no-ff --no-commit side >/dev/null 2>&1 || exit 1
plant "$repo" s.txt "$token_line"
git -C "$repo" commit -q --no-verify -m "merge side" || exit 1
expect_push blocked "push: a token that only a merge commit brings in" origin main

push_repo
commit_past_hook "$repo" package-lock.json "$token_line"
expect_push blocked "push: a token in package-lock.json, which gitleaks git skips by name" origin main

push_repo
git -C "$repo" checkout -q -b topic
commit_past_hook "$repo" s.txt "$token_line"
clean_commit later.txt
expect_push blocked "push: a new branch with a token in a commit that no remote holds" origin topic

# The tagged commit is on no branch.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" tag marked
git -C "$repo" reset -q --hard HEAD~1
expect_push blocked "push: a tag that points to a commit with a token" origin marked

# The tag is an object of its own, and only its message holds the token.
push_repo
git -C "$repo" tag -a -m "release, $token_line" release
expect_push blocked "push: a token in the message of a tag only" origin release

# A push to a path has no remote-tracking ref.
push_repo
clean_commit one.txt
expect_push passes "push: clean commits, to a path and not to a named remote" "$remote" main

push_repo
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token in a commit, to a path and not to a named remote" "$remote" main

# With no remote-tracking ref, only the remote object of the branch limits
# the commits of the push. The remote holds this token already.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" push -q --no-verify "$remote" main 2>/dev/null || exit 1
clean_commit later.txt
expect_push passes "push: clean commits to a path, on a remote branch that holds a token" "$remote" main

# Another clone moves the remote branch, so this repository does not hold
# the remote object. Only a forced push reaches the hook then.
moved_remote() {
  push_repo
  other=$(mktemp -d "$work/other.XXXXXX") || exit 1
  git clone -q -b main "$remote" "$other" 2>/dev/null || exit 1
  git -C "$other" config user.name test
  git -C "$other" config user.email test@example.invalid
  echo other >"$other/other.txt"
  git -C "$other" add other.txt
  git -C "$other" commit -q --no-verify -m "a commit of another clone" || exit 1
  git -C "$other" push -q --no-verify origin main 2>/dev/null || exit 1
}

moved_remote
clean_commit one.txt
expect_push passes "push: clean commits, with a remote object that the repository does not hold" --force origin main

moved_remote
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token in a commit, with a remote object that the repository does not hold" --force origin main

# The first commit of a history has no parent.
push_repo
git -C "$repo" config log.showRoot false
git -C "$repo" checkout -q --orphan fresh
commit_past_hook "$repo" package-lock.json "$token_line"
expect_push blocked "push: a token in a first commit, with log.showRoot=false" origin fresh

# --- Content that a setting hides from "git log". The file of each case is
# in the commit that the push adds.

push_repo
plant "$repo" .gitattributes "s.txt -diff"
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token behind a tracked git attribute, -diff" origin main

push_repo
git -C "$repo" config color.ui always
commit_past_hook "$repo" package-lock.json "$token_line"
expect_push blocked "push: a token with color.ui=always in the repository" origin main

push_repo
git -C "$repo" config diff.hide.textconv "sh -c 'echo nothing'"
plant "$repo" .gitattributes "s.txt diff=hide"
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token behind a textconv diff driver" origin main

push_repo
git -C "$repo" config diff.external "sh -c 'true'"
commit_past_hook "$repo" package-lock.json "$token_line"
expect_push blocked "push: a token behind an external diff driver" origin main

push_repo
printf 'bin\0 %s\n' "$token_line" >"$repo/b.bin"
git -C "$repo" add b.bin
git -C "$repo" commit -q --no-verify -m "a file with a NUL byte" || exit 1
expect_push blocked "push: a token in a file with a NUL byte" origin main

# The merge of the earlier case, with the patches of merge commits off.
push_repo
git -C "$repo" config log.diffMerges off
git -C "$repo" checkout -q -b side
clean_commit side.txt
git -C "$repo" checkout -q main
clean_commit main.txt
git -C "$repo" merge -q --no-ff --no-commit side >/dev/null 2>&1 || exit 1
plant "$repo" package-lock.json "$token_line"
git -C "$repo" commit -q --no-verify -m "merge side" || exit 1
expect_push blocked "push: a token that only a merge commit brings in, with log.diffMerges=off" origin main

# This setting makes "git log" print each message in another encoding.
push_repo
git -C "$repo" config i18n.logOutputEncoding UTF-16
plant "$repo" hello.txt "hello"
git -C "$repo" commit -q -m "add a greeting, $token_line" >/dev/null 2>&1 || exit 1
expect_push blocked "push: a token in a commit message only, with i18n.logOutputEncoding=UTF-16" origin main

# A replace ref makes "git log" read a clean commit in place of the commit
# with the token. The push sends the commit with the token.
push_repo
git -C "$repo" checkout -q -b clean
clean_commit one.txt
git -C "$repo" checkout -q main
commit_past_hook "$repo" package-lock.json "$token_line"
git -C "$repo" replace "$(git -C "$repo" rev-parse main)" "$(git -C "$repo" rev-parse clean)" || exit 1
expect_push blocked "push: a token in a commit behind a replace ref" origin main

# The remote-tracking refs of origin show what its fetch URL holds. This push
# goes to another repository, which does not hold the commit with the token.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" push -q --no-verify origin main 2>/dev/null || exit 1
mirror=$(mktemp -d "$work/remote.XXXXXX") || exit 1
git init -q --bare "$mirror" || exit 1
git -C "$repo" remote set-url --push origin "$mirror"
expect_push blocked "push: a token in a commit that only the fetch URL of the remote holds" origin main

# --- No comment, variable or root file switches a rule off at push time.

push_repo
commit_past_hook "$repo" s.txt "$token_line # gitleaks:allow"
expect_push blocked "push: a token behind an allow comment" origin main

push_repo
commit_past_hook "$repo" s.txt "$token_line"
export GITLEAKS_CONFIG="$work/allow-all.toml"
expect_push blocked "push: a token with the GITLEAKS_CONFIG variable set" origin main
unset GITLEAKS_CONFIG

push_repo
commit_past_hook "$repo" s.txt "$token_line"
export GITLEAKS_CONFIG_TOML="$allow_all"
expect_push blocked "push: a token with the GITLEAKS_CONFIG_TOML variable set" origin main
unset GITLEAKS_CONFIG_TOML

# The next two pushes hold clean commits, so only the ban on the root files
# can block them.
push_repo
clean_commit one.txt
printf '%s\n' "$allow_all" >"$repo/.gitleaks.toml"
expect_push blocked "push: a root config file is present" origin main

push_repo
clean_commit one.txt
echo x >"$repo/.gitleaksignore"
expect_push blocked "push: a root ignore file is present" origin main

# --- A root file in a pushed commit. A later scan from a checkout of such a
# commit would read the file. Each commit below is clean, and the work tree
# holds no root file at the push. So only the check of the pushed commits can
# block the push.

# The file leaves the work tree, and the commit still holds it.
push_repo
commit_past_hook "$repo" .gitleaksignore "x"
rm -f "$repo/.gitleaksignore"
expect_push blocked "push: a commit holds a root ignore file, and the work tree does not" origin main

# A later commit removes the file, so the last commit of the push does not
# hold it. The message must name the file and the commit that holds it.
push_repo
commit_past_hook "$repo" .gitleaksignore "x"
commit=$(git -C "$repo" rev-parse HEAD)
git -C "$repo" rm -q .gitleaksignore
git -C "$repo" commit -q --no-verify -m "remove the file" || exit 1
message=$( (cd "$repo" && git push -q origin main) 2>&1 </dev/null)
if printf '%s\n' "$message" | grep -F "$commit" | grep -qF '.gitleaksignore'; then
  report pass "push: the message names the root file and the commit that holds it" "named"
else
  report fail "push: the message names the root file and the commit that holds it" "not named"
fi
expect_push blocked "push: a commit holds a root ignore file, and a later commit removes it" origin main

# Both parents of this merge commit are clean. Only the merge commit holds
# the file.
push_repo
git -C "$repo" checkout -q -b side
clean_commit side.txt
git -C "$repo" checkout -q main
clean_commit main.txt
git -C "$repo" merge -q --no-ff --no-commit side >/dev/null 2>&1 || exit 1
plant "$repo" .gitleaks.toml "$allow_all"
git -C "$repo" commit -q --no-verify -m "merge side" || exit 1
rm -f "$repo/.gitleaks.toml"
expect_push blocked "push: only a merge commit holds a root config file, and the work tree does not" origin main

# A name in another letter case. A checkout on a disk that ignores letter
# case gives gitleaks such a file under the name that it looks for.
for name in .GitLeaksIgnore .GITLEAKS.TOML; do
  push_repo
  commit_past_hook "$repo" "$name" "x"
  rm -f "$repo/$name"
  expect_push blocked "push: a commit holds the root file $name, in another letter case" origin main
done

# Two letters outside ASCII are a letter case of an ASCII letter: U+017F, the
# long s, of "s", and U+212A, the Kelvin sign, of "k". Such a disk reads them
# so too. $long_s is from the cases of the config; the Kelvin sign is built
# here from its three bytes.
kelvin=$(printf '\342\204\252')

push_repo
commit_past_hook "$repo" ".gitleak${long_s}.toml" "x"
rm -f "$repo/.gitleak${long_s}.toml"
expect_push blocked "push: a commit holds the root config file, with the letter U+017F in its name" origin main

push_repo
commit_past_hook "$repo" ".gitlea${kelvin}signore" "x"
rm -f "$repo/.gitlea${kelvin}signore"
expect_push blocked "push: a commit holds the root ignore file, with the letter U+212A in its name" origin main

# The ban is on the top folder only.
push_repo
plant "$repo" sub/.gitleaks.toml "$allow_all"
commit_past_hook "$repo" sub/.gitleaksignore "x"
expect_push passes "push: a commit holds both file names in a subfolder" origin main

# --- A linked worktree, at push time.

push_repo
linked=$(mktemp -d "$work/linked.XXXXXX") || exit 1
git -C "$repo" worktree add -q "$linked/wt" -b linked || exit 1
main_repo=$repo
repo=$linked/wt
clean_commit one.txt
expect_push passes "push: clean commits from a linked worktree" origin linked
commit_past_hook "$repo" s.txt "$token_line"
expect_push blocked "push: a token in a commit, from a linked worktree" origin linked
repo=$main_repo

# The remote holds this token already, so the push of a new branch adds no
# commit that holds it.
push_repo
commit_past_hook "$repo" s.txt "$token_line"
git -C "$repo" push -q --no-verify origin main 2>/dev/null || exit 1
git -C "$repo" checkout -q -b topic
clean_commit later.txt
expect_push passes "push: a new branch, with a token only in a commit that the remote holds" origin topic

push_repo
git -C "$repo" push -q --no-verify origin main:topic 2>/dev/null || exit 1
expect_push passes "push: the deletion of a remote branch" origin :topic

# --- The pre-push hook fails closed. Each push holds clean commits only.

push_repo
clean_commit one.txt
if PATH=$bare_path /bin/sh -c 'command -v git && ! command -v gitleaks' >/dev/null 2>&1; then
  with_path "$bare_path" expect_push blocked "push: gitleaks is missing from PATH" origin main
else
  report fail "push: gitleaks is missing from PATH" "no PATH holds git and no gitleaks"
fi

push_repo
clean_commit one.txt
rm -f "$repo/.githooks/gitleaks.toml"
expect_push blocked "push: the tracked config is missing" origin main

push_repo
clean_commit one.txt
printf '\n[allowlist]\npaths = [%s]\n' "'''.*'''" >>"$repo/.githooks/gitleaks.toml"
expect_push blocked "push: the tracked config holds an allowlist" origin main

push_repo
clean_commit one.txt
change_config '$0 != "[extend]"'
expect_push blocked "push: the tracked config fails the canary scan" origin main

# A ref can point to an object that is not a commit. The hook cannot list
# commits for it.
push_repo
printf '%s\n' "$token_line" >"$work/blob.txt"
blob=$(git -C "$repo" hash-object -w "$work/blob.txt") || exit 1
git -C "$repo" tag loose "$blob"
expect_push blocked "push: a tag that points to a file and not to a commit" origin loose

# "git log" stops at this setting. "git push" does not read it.
push_repo
clean_commit one.txt
git -C "$repo" config diff.algorithm none-such
if git -C "$repo" log -p -1 >/dev/null 2>&1; then
  report fail "push: git cannot list the commits" "git log still works, so the case proves nothing"
else
  expect_push blocked "push: git cannot list the commits" origin main
fi

for shared in check-config.sh scan-text.sh; do
  push_repo
  clean_commit one.txt
  rm -f "$repo/.githooks/$shared"
  expect_push blocked "push: the shared file $shared is missing" origin main
done

# This folder holds a mktemp that fails, and no other fake tool.
no_mktemp_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
printf '#!/bin/sh\nexit 1\n' >"$no_mktemp_bin/mktemp"
chmod +x "$no_mktemp_bin/mktemp"
push_repo
clean_commit one.txt
with_path "$no_mktemp_bin:$real_path" expect_push blocked "push: mktemp fails" origin main

# The interrupt case of the commit-time hook, at push time. The fake gitleaks
# interrupts the shared file in scan 1 and the hook in scan 2.
rm -f "$work/mktemp-ran"
printf '#!/bin/sh\n: >"%s"\nexec "%s" "%s"\n' \
  "$work/mktemp-ran" "$real_mktemp" "$temp_files/pushed.XXXXXX" >"$fake_bin/mktemp"
push_repo
clean_commit one.txt
with_path "$fake_bin:$real_path" expect_push blocked "push: the hook is interrupted during a scan" origin main
if [ ! -e "$work/mktemp-ran" ]; then
  report fail "push: no temporary file stays after an interrupt" "the hook made no temporary file"
elif [ -n "$(ls -A "$temp_files")" ]; then
  report fail "push: no temporary file stays after an interrupt" "a file stays"
else
  report pass "push: no temporary file stays after an interrupt" "none stays"
fi

# --- Each scan alone, at push time. The fake gitleaks of the commit cases
# does nothing for one scan, so the scan that is left must block the push.

for scan in stdin git; do
  export SKIPPED_SCAN=$scan
  push_repo
  clean_commit one.txt
  with_path "$one_scan_bin:$real_path" expect_push passes "push: clean commits, with no '$scan' scan" origin main
  push_repo
  commit_past_hook "$repo" settings.txt "DATABASE_URL=postgres${sep}${with_password}"
  with_path "$one_scan_bin:$real_path" expect_push blocked "push: a Postgres URL with a password, with no '$scan' scan" origin main
  unset SKIPPED_SCAN
done

# --- The message of a blocked push. Only scan 1 reads a commit message, and
# its finding must name the commit.

push_repo
plant "$repo" hello.txt "hello"
git -C "$repo" commit -q -m "add a greeting, $token_line" >/dev/null 2>&1 || exit 1
commit=$(git -C "$repo" rev-parse HEAD)
clean_commit later.txt
message=$( (cd "$repo" && git push -q origin main) 2>&1 </dev/null)
if printf '%s\n' "$message" | grep -qF "$commit"; then
  report pass "push: the message of a blocked push names the commit" "named"
else
  report fail "push: the message of a blocked push names the commit" "the commit is not named"
fi
if printf '%s\n' "$message" | grep -qF "$token"; then
  report fail "push: the message of a blocked push does not print the token" "the token is printed"
else
  report pass "push: the message of a blocked push does not print the token" "not printed"
fi

# --- The read boundary of scan 1, at push time.

push_boundary_case "push: a token on the read boundary of scan 1, in package-lock.json" \
  package-lock.json 125000 20

# --- The real-secret check. Each case pipes a string that is built here into
# check-secret.sh of a throwaway repository. No case uses a real secret.

# run_check <folder> <input> [command words]: pipes the input into the check,
# started from the folder. With no command words it starts the check of $repo
# by its full path. Sets $input, $check_out, $check_err and $check_status.
run_check() {
  where=$1
  input=$2
  shift 2
  if [ $# -eq 0 ]; then
    set -- sh "$repo/.githooks/check-secret.sh"
  fi
  check_out=$(cd "$where" && printf '%s' "$input" | "$@" 2>"$work/check-err")
  check_status=$?
  check_err=$(cat "$work/check-err")
}

# expect_check <blocked|not blocked|error> <label> <input> [folder]
# [command words]: runs the check and compares the result. A result is one
# line on standard output, with its own exit status and no other text. An
# error is a short message on standard error, with no result. No note of a
# failed case prints the output of the check, because it can hold the input.
expect_check() {
  want=$1
  label=$2
  input=$3
  where=${4:-$repo}
  if [ $# -gt 4 ]; then
    shift 4
  else
    set --
  fi
  run_check "$where" "$input" "$@"
  case $want in
    blocked) want_status=0 ;;
    "not blocked") want_status=1 ;;
    *) want_status=2 ;;
  esac
  if [ "$check_status" -ne "$want_status" ]; then
    report fail "$label" "expected the exit status $want_status, got $check_status"
  elif [ "$want" = error ] && [ -n "$check_out" ]; then
    report fail "$label" "an error run prints a result"
  elif [ "$want" = error ] && [ -z "$check_err" ]; then
    report fail "$label" "an error run gives no message"
  elif [ "$want" = error ] && [ "$(($(printf '%s\n' "$check_err" | wc -l)))" -gt 2 ]; then
    report fail "$label" "the error message is longer than two lines"
  elif [ "$want" != error ] && [ "$check_out" != "$want" ]; then
    report fail "$label" "the output is not '$want'"
  elif [ "$want" != error ] && [ -n "$check_err" ]; then
    report fail "$label" "the check prints more than its result"
  else
    report pass "$label" "$want"
  fi
}

# holds_part <text> <input>: true when the text holds six characters in a row
# of the input, from any place of the input.
holds_part() {
  TEXT=$1 INPUT=$2 awk 'BEGIN {
    text = ENVIRON["TEXT"]
    input = ENVIRON["INPUT"]
    for (i = 1; i + 5 <= length(input); i++) {
      if (index(text, substr(input, i, 6))) {
        exit 0
      }
    }
    exit 1
  }'
}

# expect_no_part <label>: the output of the last run of the check, on both
# streams, must hold no part of its input.
expect_no_part() {
  if holds_part "$check_out
$check_err" "$input"; then
    report fail "$1" "the output holds a part of the input"
  else
    report pass "$1" "no part"
  fi
}

claude_key="sk-ant-api03-$(rand 93)AA"
postgres_url="postgres${sep}${with_password}"

# The four real secrets of the spec, each as a shape, and the empty input.
new_repo
expect_check blocked "check: a Postgres URL with a password" "$postgres_url"
expect_check blocked "check: the shape of a Turnstile secret key" "$turnstile_secret"
expect_check blocked "check: the shape of a Claude API key, which a default rule covers" "$claude_key"
expect_check blocked "check: a token that another default rule covers" "$token"
expect_check "not blocked" "check: the shape of a Turnstile site key" "$turnstile_site"
expect_check "not blocked" "check: a Postgres URL with no password" "postgres${sep}${no_password}"
expect_check error "check: an empty input" ""
expect_check error "check: an input of spaces and newlines only" "

  "
expect_check blocked "check: a token with a newline after it" "$token
"

# A token with a NUL byte after each character is not text that the hooks
# find. A shell drops a NUL byte from a value, so the check must not join the
# characters again and report "blocked". A variable cannot hold this input,
# so the case starts the check itself.
check_out=$(cd "$repo" && printf '%s' "$token" | fold -w 1 | tr '\n' '\0' |
  sh .githooks/check-secret.sh 2>/dev/null)
check_status=$?
if [ "$check_status" -ne 1 ] || [ "$check_out" != "not blocked" ]; then
  report fail "check: a token with a NUL byte after each character" "expected 'not blocked' and the exit status 1"
else
  report pass "check: a token with a NUL byte after each character" "not blocked"
fi

# The scan of the check is as strict as scan 1 of the hooks: no comment,
# variable or marker of a binary format hides the input from it.
expect_check blocked "check: a token behind an allow comment" "$token # gitleaks:allow"
export GITLEAKS_CONFIG="$work/allow-all.toml"
expect_check blocked "check: a token with the GITLEAKS_CONFIG variable set" "$token"
unset GITLEAKS_CONFIG
export GITLEAKS_CONFIG_TOML="$allow_all"
expect_check blocked "check: a token with the GITLEAKS_CONFIG_TOML variable set" "$token"
unset GITLEAKS_CONFIG_TOML
expect_check blocked "check: a Postgres URL directly after the marker of a binary format" "MZ$postgres_url"
expect_check blocked "check: a token on the line after the marker of a binary format" "MZ
$token"

# The check works from any folder.
mkdir "$repo/sub"
expect_check blocked "check: from a subfolder, by a relative path" "$token" "$repo/sub" \
  sh ../.githooks/check-secret.sh
expect_check blocked "check: from the top folder, as a command of its own" "$token" "$repo" \
  .githooks/check-secret.sh
expect_check blocked "check: from a folder outside the repository" "$token" "$work"

# The check never reports on a run that did not scan. Each input is a token,
# so a result of "not blocked" would be wrong, and "blocked" would be a guess.
if PATH=$bare_path /bin/sh -c '! command -v gitleaks' >/dev/null 2>&1; then
  with_path "$bare_path" expect_check error "check: gitleaks is missing from PATH" "$token"
else
  report fail "check: gitleaks is missing from PATH" "every PATH holds gitleaks"
fi

new_repo
rm -f "$repo/.githooks/gitleaks.toml"
expect_check error "check: the tracked config is missing" "$token"

new_repo
printf '\n[allowlist]\npaths = [%s]\n' "'''.*'''" >>"$repo/.githooks/gitleaks.toml"
expect_check error "check: the tracked config holds an allowlist" "$token"

new_repo
change_config '$0 != "[extend]"'
expect_check error "check: the tracked config fails the canary scan" "$token"

new_repo
printf '[[rules]\nid =\n' >"$repo/.githooks/gitleaks.toml"
expect_check error "check: the tracked config is one that gitleaks refuses" "$token"

new_repo
rm -f "$repo/.githooks/check-config.sh"
expect_check error "check: the shared file check-config.sh is missing" "$token"

new_repo
printf '%s\n' "$allow_all" >"$repo/.gitleaks.toml"
expect_check error "check: a root config file is present" "$token"

new_repo
echo x >"$repo/.gitleaksignore"
expect_check error "check: a root ignore file is present" "$token"

# This dd prints nothing, so the lead of newlines is empty. A scan with no
# lead would still find this token, so only the length check gives the error.
dd_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
printf '#!/bin/sh\nexit 0\n' >"$dd_bin/dd"
chmod +x "$dd_bin/dd"
new_repo
with_path "$dd_bin:$real_path" expect_check error "check: the lead of newlines cannot be made" "$token"

# This gitleaks is the real one for every scan but the scan of the input of
# the case, so the config check passes. For that scan it prints its input to
# both streams and exits with the status of the case. It also leaves a mark
# when its input is not a pipe, and when its environment holds the input.
loud_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
loud_marks=$(mktemp -d "$work/marks.XXXXXX") || exit 1
export LOUD_MARKS="$loud_marks"
cat >"$loud_bin/gitleaks" <<'FAKE'
#!/bin/sh
from_pipe=no
if [ -p /dev/stdin ]; then
  from_pipe=yes
fi
input=$(cat)
case $input in
  *"$LOUD_INPUT"*)
    if [ "$from_pipe" = no ]; then
      : >"$LOUD_MARKS/not-a-pipe"
    fi
    if env | grep -v '^LOUD_INPUT=' | grep -qF -- "$LOUD_INPUT"; then
      : >"$LOUD_MARKS/environment"
    fi
    printf '%s\n' "$input"
    printf '%s\n' "$input" >&2
    exit "$LOUD_STATUS"
    ;;
esac
printf '%s\n' "$input" | "$REAL_GITLEAKS" "$@"
FAKE
chmod +x "$loud_bin/gitleaks"

new_repo
export LOUD_INPUT="$claude_key"
export LOUD_STATUS=1
with_path "$loud_bin:$real_path" expect_check error "check: gitleaks fails at the scan of the input" "$claude_key"
expect_no_part "check: no part of the input is in the output, when gitleaks fails"

for status in 86 0; do
  export LOUD_STATUS=$status
  with_path "$loud_bin:$real_path" run_check "$repo" "$claude_key"
  expect_no_part "check: no part of the input is in the output, with a gitleaks that prints it and exits with $status"
done

# With "sh -a" the shell exports each variable that it sets, so gitleaks
# would get the value in its environment.
export LOUD_STATUS=86
with_path "$loud_bin:$real_path" run_check "$repo" "$claude_key" sh -a "$repo/.githooks/check-secret.sh"
if [ "$check_out" != blocked ]; then
  report fail "check: the environment of gitleaks does not hold the input, with 'sh -a'" "the output is not 'blocked'"
elif [ -e "$loud_marks/environment" ]; then
  report fail "check: the environment of gitleaks does not hold the input, with 'sh -a'" "it holds the input"
else
  report pass "check: the environment of gitleaks does not hold the input, with 'sh -a'" "not held"
fi

# The check cannot undo an export that the calling shell made: a variable
# that the environment holds stays exported when the check sets it. This
# caller exports the two variables that the check uses for the value and for
# the lead. The mark of the case above is removed first.
# The case first proves its own gitleaks: with the input in a variable of its
# environment, that gitleaks must leave the mark. With no mark there, the case
# would prove nothing.
label="check: the environment of gitleaks does not hold the input, when the caller exports the variables"
rm -f "$loud_marks/environment"
printf '%s\n' "$claude_key" | CALLER_EXPORT="$claude_key" "$loud_bin/gitleaks" stdin >/dev/null 2>&1
if [ ! -e "$loud_marks/environment" ]; then
  report fail "$label" "the gitleaks of the case does not record its environment"
else
  rm -f "$loud_marks/environment"
  with_path "$loud_bin:$real_path" run_check "$repo" "$claude_key" \
    env secret=exported lead=exported sh "$repo/.githooks/check-secret.sh"
  if [ "$check_out" != blocked ]; then
    report fail "$label" "the output is not 'blocked'"
  elif [ -e "$loud_marks/environment" ]; then
    report fail "$label" "it holds the input"
  else
    report pass "$label" "not held"
  fi
fi

# A shell can keep a here-document in a file, which it removes at once. So
# the value must reach gitleaks through a pipe, in each run above.
if [ -e "$loud_marks/not-a-pipe" ]; then
  report fail "check: gitleaks reads the input from a pipe" "its input is not a pipe"
else
  report pass "check: gitleaks reads the input from a pipe" "a pipe"
fi
unset LOUD_INPUT LOUD_STATUS LOUD_MARKS

# The environment of bash can carry a function with the name printf to the
# check. This one leaves a mark when it gets the input. The check must use
# the printf of the shell itself, which starts no program.
if ! command -v bash >/dev/null 2>&1; then
  report fail "check: a function with the name printf does not get the input" "bash is not installed"
else
  export PRINTF_INPUT="$claude_key"
  export PRINTF_MARK="$work/printf-function-ran"
  run_check "$repo" "$claude_key" bash -c '
    printf() {
      case "$*" in
        *"$PRINTF_INPUT"*) : >"$PRINTF_MARK" ;;
      esac
      command printf "$@"
    }
    export -f printf
    exec sh "$0"' "$repo/.githooks/check-secret.sh"
  if [ "$check_out" != blocked ]; then
    report fail "check: a function with the name printf does not get the input" "the output is not 'blocked'"
  elif [ -e "$PRINTF_MARK" ]; then
    report fail "check: a function with the name printf does not get the input" "the function gets it"
  else
    report pass "check: a function with the name printf does not get the input" "not used"
  fi
  unset PRINTF_INPUT PRINTF_MARK
fi

for secret in "$postgres_url" "$turnstile_secret" "$claude_key" "$turnstile_site"; do
  run_check "$repo" "$secret"
  expect_no_part "check: no part of the input is in the output, input of ${#secret} characters"
done

# A trace of the shell prints each value that the shell handles.
run_check "$repo" "$claude_key" sh -x "$repo/.githooks/check-secret.sh"
if [ "$check_out" != blocked ]; then
  report fail "check: no part of the input is in the trace of 'sh -x'" "the output is not 'blocked'"
else
  expect_no_part "check: no part of the input is in the trace of 'sh -x'"
fi

# With a terminal as its input the check stops, so nobody types the value on
# the screen. The script tool of macOS gives the check a terminal and types
# the token there. The pause keeps the terminal open, so a check with no stop
# reads the token and prints a result. The terminal shows what is typed, so
# this case does not look for the token in the output.
if ! script -q /dev/null true </dev/null >/dev/null 2>&1; then
  report fail "check: a terminal as the input" "the script tool gives no terminal"
else
  tty_out=$(cd "$repo" && {
    printf '%s\n' "$token"
    sleep 2
  } | script -q /dev/null sh .githooks/check-secret.sh 2>&1)
  tty_status=$?
  if [ "$tty_status" -ne 2 ]; then
    report fail "check: a terminal as the input" "expected the exit status 2, got $tty_status"
  elif printf '%s\n' "$tty_out" | grep -q 'blocked'; then
    report fail "check: a terminal as the input" "an error run prints a result"
  else
    report pass "check: a terminal as the input" "error"
  fi
fi

# With standard input closed, the shell gives descriptor 0 to the pipe of a
# command substitution. A command that reads the input there waits on a pipe
# that only it can write to, with no end. So the check must stop before it
# reads. The watcher ends a check that still runs after 10 seconds.
rm -f "$work/closed-hung"
(cd "$repo" && exec sh .githooks/check-secret.sh <&- >"$work/closed-out" 2>"$work/closed-err") &
check_pid=$!
(
  waited=0
  while kill -0 "$check_pid" 2>/dev/null && [ "$waited" -lt 10 ]; do
    sleep 1
    waited=$((waited + 1))
  done
  if kill -0 "$check_pid" 2>/dev/null; then
    : >"$work/closed-hung"
    pkill -KILL -P "$check_pid"
    kill -KILL "$check_pid"
  fi
) 2>/dev/null &
wait "$check_pid" 2>/dev/null
closed_status=$?
wait
if [ -e "$work/closed-hung" ]; then
  report fail "check: standard input is closed" "the check does not end"
elif [ "$closed_status" -ne 2 ]; then
  report fail "check: standard input is closed" "expected the exit status 2, got $closed_status"
elif [ -s "$work/closed-out" ]; then
  report fail "check: standard input is closed" "an error run prints a result"
elif [ ! -s "$work/closed-err" ]; then
  report fail "check: standard input is closed" "an error run gives no message"
else
  report pass "check: standard input is closed" "error"
fi

# No file holds the value. This mktemp leaves a mark and fails, and the
# temporary folder of the run starts empty. After the run, no file of the
# repository or of that folder holds the input. This case cannot see a file
# that the shell removes during the run. The pipe case above covers the
# here-document.
mark_bin=$(mktemp -d "$work/bin.XXXXXX") || exit 1
printf '#!/bin/sh\n: >"%s"\nexit 1\n' "$work/check-mktemp-ran" >"$mark_bin/mktemp"
chmod +x "$mark_bin/mktemp"
check_tmp=$(mktemp -d "$work/temp.XXXXXX") || exit 1
with_path "$mark_bin:$real_path" run_check "$repo" "$claude_key" \
  env TMPDIR="$check_tmp" sh "$repo/.githooks/check-secret.sh"
if [ "$check_out" != blocked ]; then
  report fail "check: the check leaves no file with the input" "the output is not 'blocked'"
elif [ -e "$work/check-mktemp-ran" ]; then
  report fail "check: the check leaves no file with the input" "it starts mktemp"
elif [ -n "$(ls -A "$check_tmp")" ]; then
  report fail "check: the check leaves no file with the input" "a file stays in the temporary folder"
elif grep -rqF -- "$claude_key" "$repo" "$check_tmp"; then
  report fail "check: the check leaves no file with the input" "a file holds the input"
else
  report pass "check: the check leaves no file with the input" "none"
fi

# --- The repository itself.

root=$(git -C "$hooks" rev-parse --show-toplevel) || exit 1
config="$root/.githooks/gitleaks.toml"

if gitleaks git --config "$config" --ignore-gitleaks-allow --redact --no-banner "$root" >/dev/null 2>&1; then
  report pass "gitleaks git over the history of the repository" "no leak"
else
  report fail "gitleaks git over the history of the repository" "a leak or an error"
fi

# One scan for each tracked file. xargs stops at the first file that fails.
if git -C "$root" ls-files -z >"$work/tracked-files" &&
  [ -s "$work/tracked-files" ] &&
  (cd "$root" && CONFIG=$config xargs -0 sh -c '
    for file; do
      gitleaks stdin --config "$CONFIG" --ignore-gitleaks-allow --redact --no-banner <"$file" >/dev/null 2>&1 || exit 255
    done' sh <"$work/tracked-files") 2>/dev/null; then
  report pass "gitleaks stdin over every tracked file" "no leak"
else
  report fail "gitleaks stdin over every tracked file" "a leak or an error"
fi

echo "$failed of $total cases failed. The throwaway repositories are in $work"
if [ "$failed" -ne 0 ]; then
  exit 1
fi
