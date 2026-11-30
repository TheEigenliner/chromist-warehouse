#!/bin/sh
# The real-secret check: says whether the secret scan of this folder would
# block one secret. The owner runs it, in the owner's own terminal, once for
# each real secret, and reports only the result. No agent runs it on a real
# secret. The tests in .githooks/test-hooks.sh use strings that they build
# themselves.
#
# How to run it. Copy the secret on the page of its provider. Then give the
# clipboard to the check, from the top folder of the repository:
#   pbpaste | .githooks/check-secret.sh
# From another folder, give the path of this file. The command line holds no
# value, so the value stays out of the shell history. Never type or paste the
# value on a command line, as in "echo <value> | ...". After the last run,
# empty the clipboard:
#   pbcopy </dev/null
#
# The result. A normal run prints one line and nothing more:
#   blocked      the scan finds the secret. The exit status is 0.
#   not blocked  the scan finds nothing. The exit status is 1.
# An error prints a short message on standard error, and the exit status is
# 2. An error means that no scan gave a result: the input is empty, closed
# or a terminal, gitleaks is missing or fails, a root file of gitleaks is
# present, or the tracked config fails the shared check of
# .githooks/check-config.sh. So the check never reports on a config that the
# hooks would refuse.
#
# The scan. The whole input is one secret. gitleaks reads it with the tracked
# config, .githooks/gitleaks.toml, and with --ignore-gitleaks-allow, as the
# hooks do. 100,000 newlines come before the input, as in scan 1 of the hooks
# (.githooks/scan-text.sh). The first read of gitleaks is 100,000 bytes or
# fewer, so it holds newlines only. So the marker of a binary format at the
# start of the input does not make gitleaks skip the scan.
#
# The value. The check never prints, logs or stores the input:
# - It makes no file. It uses no here-document, because a shell can write
#   one to a temporary file.
# - The value goes to gitleaks through a pipe, from the printf of the shell
#   itself. So no process list shows it.
# - The trace of the shell is off, and the shell exports no variable. The
#   check also removes its own two variables for the value and for the lead
#   before it reads the input, so an export of the calling shell does not
#   carry the value to gitleaks. All output of gitleaks is discarded.
#
# Its limits:
# - The check scans the secret alone, with a newline after it. A rule that
#   needs a certain character after the value can still miss the same value
#   in a file.
# - gitleaks reads a pipe in parts, and it joins a part that ends inside a
#   line with the next 25,000 bytes. So a secret of one line is whole up to
#   that length. A longer secret, or a secret that holds an empty line, can
#   sit on a cut.
# - The hooks miss text that is not UTF-8, and so does the check. A NUL byte
#   of the input becomes a newline, because the shell would drop it and join
#   the bytes around it.
# - The lead fits the read size of gitleaks 8.30.1, as in scan-text.sh.

# A trace of the shell would print the value. With the export of every
# variable on, gitleaks would get the value in its environment.
set +x
set +a

# "set +a" stops a new export. It does not undo an export that the calling
# shell already made: a variable that the environment holds stays exported
# when the check sets it. So the check removes the variable that gets the
# value, and the variable of the lead, before it reads the input.
unset secret lead

# fail <message>: every message is fixed text. None holds a part of the
# input.
fail() {
  echo "check-secret: $1" >&2
  exit 2
}
trap 'exit 2' HUP INT TERM

# With standard input closed, the shell gives descriptor 0 to the pipe of a
# command substitution. The command that reads the input would then wait on
# that pipe with no end. A copy of descriptor 0 fails when it is closed.
if ! (: 3<&0) 2>/dev/null; then
  fail "standard input is closed, so no scan ran."
fi

# The value is an argument of printf. A printf that is a program of its own
# would show it in the process list, and so would a function with that name
# that starts a program.
unset -f printf
if [ "$(command -v printf)" != printf ]; then
  fail "this shell has no printf of its own, so no scan ran."
fi

# A terminal as the input would show the value on the screen.
if [ -t 0 ]; then
  fail "give the secret through a pipe, as in 'pbpaste | .githooks/check-secret.sh'."
fi

if ! command -v gitleaks >/dev/null 2>&1; then
  fail "gitleaks is not installed, so no scan ran."
fi

# No variable may give gitleaks another config.
unset GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML

# The check uses the config and the shared file beside it, from any folder.
root=$(CDPATH= cd "$(dirname "$0")/.." && pwd) || fail "the top folder of the repository cannot be found, so no scan ran."
cd "$root" || fail "the top folder of the repository cannot be opened, so no scan ran."

# The hooks block every commit and every push while one of these is present.
for file in .gitleaks.toml .gitleaksignore; do
  if [ -e "$file" ]; then
    fail "$file can switch off the secret scan, so no scan ran."
  fi
done

if [ ! -f .githooks/check-config.sh ]; then
  fail ".githooks/check-config.sh is missing, so no scan ran."
fi

# The config check prints the reason when the config fails. It gets no part
# of the input.
config=.githooks/gitleaks.toml
if ! sh .githooks/check-config.sh check-secret "$config" </dev/null; then
  fail "the scan config did not pass its check, so no scan ran."
fi

# The lead of 100,000 newlines. The x keeps the newlines at the end, which a
# command substitution removes. A wrong length means that a step failed.
# gitleaks could then skip the scan, so the check stops here.
lead=$(
  dd if=/dev/zero bs=1000 count=100 2>/dev/null | tr '\0' '\n'
  echo x
)
lead=${lead%x}
if [ "${#lead}" -ne 100000 ]; then
  fail "the lead of the scan has a wrong length, so no scan ran."
fi

secret=$(tr '\000' '\n') || fail "the input cannot be read, so no scan ran."
case $secret in
  *[![:space:]]*) ;;
  *) fail "the input is empty, so no scan ran." ;;
esac

# gitleaks exits with this code for a leak. It exits with 1 for an error, so
# the default code cannot tell a found secret from a scan that failed.
leak=86

printf '%s%s\n' "$lead" "$secret" |
  gitleaks stdin --config "$config" --exit-code "$leak" --ignore-gitleaks-allow --redact --no-banner >/dev/null 2>&1
case $? in
  "$leak")
    echo "blocked"
    exit 0
    ;;
  0)
    echo "not blocked"
    exit 1
    ;;
  *) fail "gitleaks failed, so no scan gave a result." ;;
esac
