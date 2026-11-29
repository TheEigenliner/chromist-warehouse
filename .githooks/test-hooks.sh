#!/bin/sh
# Tests the hooks of this folder through real git commands. Run it from any
# folder of the repository:
#   .githooks/test-hooks.sh
# It needs git, gitleaks and the default shell tools of macOS. It prints one
# line per case and exits with 1 when any case fails.
#
# Each commit case gets its own throwaway repository, with core.hooksPath set
# to a copy of the hooks under test. A blocked case has a control: the same
# commit must pass with --no-verify, so only the hook can be the cause.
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
  for file in pre-commit gitleaks.toml check-config.sh scan-text.sh; do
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

# expect_config_block <label> [refused]: stages a clean change in $repo,
# commits it and expects the config check to block the commit. A config that
# is present must be one that gitleaks accepts, so only the check of the hook
# can be the cause; "refused" marks the one case where gitleaks must refuse
# it. The message must name the config and must not blame the staged changes.
expect_config_block() {
  label=$1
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
  elif printf '%s\n' "$message" | grep -qF 'hold a secret'; then
    report fail "$label" "the message blames the staged changes"
  elif ! (cd "$repo" && git commit -q --no-verify -m "control") >/dev/null 2>&1 </dev/null; then
    report fail "$label" "the commit also fails without the hook"
  else
    report pass "$label" "blocked"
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
    expect blocked "$label" "$repo"
  fi
}

# with_path <PATH> <command>: runs the command with another PATH.
with_path() {
  PATH=$1
  shift
  "$@"
  PATH=$real_path
}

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

for line in "path = '''env\$'''" 'keywords = ["neon"]' 'skipReport = true'; do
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
# on the cut. Scan 2 skips each file name below, so only scan 1 can block.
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

# --- Each scan alone. This gitleaks does nothing for one scan and is the real
# gitleaks for the other, so the scan that is left must hold the tracked
# config to block a Postgres URL.
# A stdin scan of one line is a canary scan of the config check. It stays
# real, so the config check cannot be the cause of a blocked commit. The clean
# commit of each round proves that.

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
