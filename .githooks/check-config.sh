#!/bin/sh
# Proves the scan config before a hook scans with it. A hook calls it from the
# top folder of the repository:
#   sh .githooks/check-config.sh <hook name> <config file>
# It prints nothing and exits with 0 when the config passes. When the config
# fails, it prints the reason and exits with 1, and the hook blocks.
# Every hook of this folder calls this one file, so the check cannot differ
# between two hooks.
#
# The text check. The config must exist, and it may only add rules. The check
# reads the whole file, so the words of an allow path are also not allowed in
# a comment.
#
# Another config file. The [extend] table of a config can name another file
# by the key "path". gitleaks then reads the rules and the allow paths of
# that file, so the words above are not in the config, and the canary scan
# still finds its strings. TOML has many forms for that key: a table, a
# dotted key, an inline table, any letter case. So the check refuses the word
# "path" in any place of the file, also in a comment. A rule of the config
# can therefore not name a path.
#
# The escapes. TOML reads an escape inside a quoted key, so a key can spell
# such a word with no such word in the file. The canary scan does not see
# that, because the three canary strings still match. Three forms of escape
# can spell any character: a backslash before "u", "U" or "x". In a key,
# gitleaks 8.30.1 reads the "u" form, with four digits, and the "U" form,
# with eight. It refuses the "x" form. The other escapes that it reads there
# spell no letter. So the check refuses all three forms, in any place of the
# file. The rules of the config use none of them.
#
# The bytes. gitleaks makes each key lower-case and compares it with no
# regard to letter case. So a letter outside ASCII can spell an ASCII letter
# with no escape: U+0130, a capital I with a dot, reads as "i", and U+017F,
# the long s, reads as "s". So the check refuses every byte that is not
# printable ASCII, a tab or a newline. The config is plain ASCII.
#
# The canary scan. The text check cannot see whether a rule still works. So
# gitleaks scans three canary strings with the config, each one on its own,
# and it must find all three:
# - a string with the shape of a Claude API key, which a default rule covers;
# - a Postgres URL with a password;
# - a string with the shape of a Turnstile secret key.
# The canary scan fails a config in which no rule finds one of the three
# strings: a config that leaves the default rules off and has no rule of its
# own for the Claude canary, and a config that makes one of the three rules
# too narrow for its canary.
#
# Its limit: the canary scan proves three strings and no more.
# - A rule that is made narrower can still find its canary.
# - A config can leave the default rules off and still pass, when a rule of
#   its own finds the Claude canary.
# - A rule of the config with the id of another default rule replaces that
#   rule, and a higher entropy value makes a rule narrower. The canary scan
#   sees neither.
# A change to the config needs the owner's review.

name=$1
config=$2
if [ -z "$name" ] || [ -z "$config" ]; then
  echo "check-config: it needs a hook name and a config file." >&2
  exit 1
fi

# No variable may give gitleaks another config.
unset GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML

fail() {
  echo "$name: the scan config $config $1." >&2
  exit 1
}

if [ ! -f "$config" ]; then
  fail "is missing"
fi

LC_ALL=C grep -Eiq 'allowlist|disabledrules' "$config"
case $? in
  1) ;;
  0) fail "holds an allowlist or a disabled rule" ;;
  *) fail "cannot be read" ;;
esac

# The [extend] table can name another config file by this key.
LC_ALL=C grep -iq 'path' "$config"
case $? in
  1) ;;
  0) fail "holds the word \"path\", which can make gitleaks load another config" ;;
  *) fail "cannot be read" ;;
esac

# An escape can spell a key that the checks above do not see.
LC_ALL=C grep -Eq '\\[uUx]' "$config"
case $? in
  1) ;;
  0) fail "holds an escape that can spell a character, a backslash before u, U or x" ;;
  *) fail "cannot be read" ;;
esac

# A letter outside ASCII can spell such a key too. tr removes each byte that
# the config may hold: a tab, a newline and printable ASCII. No byte may stay.
# A pipe hides the exit status of tr, so tr first runs alone.
other_bytes() {
  LC_ALL=C tr -d '\11\12\40-\176' <"$config"
}
other_bytes >/dev/null || fail "cannot be read"
other=$(other_bytes | wc -c) || fail "cannot be read"
case $((other)) in
  0) ;;
  *) fail "holds a byte that is not printable ASCII, a tab or a newline. Such a byte can spell a letter of a key" ;;
esac

# Each canary is built here from pieces. No tracked file holds a string in
# token shape, because the scan has no allow path.
# Each canary has a shape that is hard for its rule, so that more of the
# ways to make a rule narrower miss it:
# - the Postgres URL has an upper-case scheme, a driver suffix with an
#   underscore, an empty user name and a password of six characters with a
#   quote;
# - the Turnstile string follows a word character directly, and it has the
#   shortest length that the rule blocks.
filler=aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zC
sep='://'
claude_canary="sk-ant-api03-$(printf '%s%s%.29s' "$filler" "$filler" "$filler")AA"
postgres_canary="POSTGRESQL+psycopg_async${sep}:a\"3dE5@db.example.invalid/shop"
turnstile_canary="x_0x4AAAAAAA$(printf '%.23s' "$filler")_-"

# gitleaks exits with this code for a leak. It exits with 1 for an error, so
# the default code cannot tell a found canary from a config that gitleaks
# refuses.
leak=86

# canary <what it is> <string>: fails the config unless gitleaks finds the
# string. It prints nothing when gitleaks finds it.
canary() {
  printf '%s\n' "$2" |
    gitleaks stdin --config "$config" --exit-code "$leak" --ignore-gitleaks-allow --redact --no-banner >/dev/null 2>&1
  case $? in
    "$leak") ;;
    0) fail "does not find $1, so a rule is off or too narrow" ;;
    *) fail "makes gitleaks fail" ;;
  esac
}

canary "a Claude API key" "$claude_canary"
canary "a Postgres URL with a password" "$postgres_canary"
canary "a Turnstile secret key" "$turnstile_canary"
