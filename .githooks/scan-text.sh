#!/bin/sh
# Scan 1 of a hook: gives one text file to "gitleaks stdin", prepared so that
# gitleaks reads all of it and no token sits on a read boundary. A hook calls
# it:
#   sh .githooks/scan-text.sh <hook name> <config file> <text file>
# It prints nothing and exits with 0 when gitleaks finds no leak. It exits
# with 1 when gitleaks finds a leak or when a step fails, and the hook blocks.
# For each leak it prints the rule and the line of the text file, in the
# words "at line <number> of its text". The pre-push hook reads the number
# from those words, so they stay as they are.
# Every hook of this folder calls this one file for its scan 1.
#
# Two facts about "gitleaks stdin" (probes of 2026-11-29, gitleaks 8.30.1):
# - The read boundary. gitleaks reads 100,000 bytes of its input, reads up to
#   25,000 more to find an empty line, and cuts there. It scans each part
#   alone, so it misses a token that sits on a cut.
# - The skip. gitleaks looks at its first read for the marker of a binary
#   format, at the first bytes and at fixed places such as byte 128, byte 257
#   and byte 32,769. When it sees one, it scans nothing and reports no leak.
#
# The preparation. This file cuts the text into pieces of 80,000 bytes and
# gives each piece to gitleaks on its own.
# - 100,000 newlines come before each piece. They fill the first read of
#   gitleaks exactly, so gitleaks looks for a marker in the newlines only,
#   and the piece is its second read.
# - A piece is smaller than one read, so gitleaks makes no cut inside it.
# - Each piece starts 64,000 bytes after the one before it, so two neighbours
#   share 16,000 bytes. So a token of 16,000 bytes or fewer is whole in one
#   piece or more, also inside one very long line and across lines.
# - gitleaks reads from a regular file. From a pipe it gets short reads, and
#   then it cuts at other places.
#
# Its limits:
# - A token that is longer than 16,000 bytes can sit on a cut.
# - A piece can start or end inside a token. A rule can then match the part
#   that is left, so one token can give two findings.
# - The preparation fits the read size of gitleaks 8.30.1. The boundary cases
#   of test-hooks.sh fail when a later gitleaks reads in another way.

name=$1
config=$2
text=$3
if [ -z "$name" ] || [ -z "$config" ] || [ ! -f "$text" ]; then
  echo "scan-text: it needs a hook name, a config file and a text file." >&2
  exit 1
fi

# No variable may give gitleaks another config.
unset GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML

# The three sizes, each in blocks of 1,000 bytes.
lead_blocks=100
piece_blocks=80
step_blocks=64

input=$(mktemp) || {
  echo "$name: mktemp failed, so scan 1 cannot run." >&2
  exit 1
}
trap 'rm -f "$input"' EXIT
trap 'exit 1' HUP INT TERM

text_bytes=$(wc -c <"$text") || exit 1
text_bytes=$((text_bytes))

# print_findings <lines of the text before the piece>: reads a JSON report of
# gitleaks and prints one line for each finding. gitleaks counts the lines of
# its input, so the count changes to a line of the text. Only the message
# depends on the form of the report. The result of the scan is the exit code
# of gitleaks.
print_findings() {
  awk -v name="$name" -v shift="$(($1 - lead_blocks * 1000))" '
    $1 == "\"RuleID\":" { rule = $2; gsub(/[",]/, "", rule) }
    $1 == "\"StartLine\":" {
      printf "%s: scan 1 found a leak, rule %s, at line %d of its text.\n", name, rule, $2 + shift
    }'
}

found=0
findings=
start=0
while :; do
  # dd copies every byte as it is, also a NUL byte.
  {
    dd if=/dev/zero bs=1000 count="$lead_blocks" 2>/dev/null | tr '\0' '\n'
    dd if="$text" bs=1000 skip="$start" count="$piece_blocks" 2>/dev/null
  } >"$input"

  # A wrong size means that a step above failed. gitleaks would then read
  # the input in another way, so the scan stops here.
  piece_bytes=$((text_bytes - start * 1000))
  if [ "$piece_bytes" -gt $((piece_blocks * 1000)) ]; then
    piece_bytes=$((piece_blocks * 1000))
  fi
  input_bytes=$(wc -c <"$input")
  if [ "$((input_bytes))" -ne $((lead_blocks * 1000 + piece_bytes)) ]; then
    echo "$name: the input of scan 1 has a wrong size, so scan 1 cannot run." >&2
    exit 1
  fi

  if ! output=$(gitleaks stdin --config "$config" --redact --no-banner --log-level error \
    --ignore-gitleaks-allow --report-format json --report-path - <"$input" 2>&1); then
    found=1
    lines_before=$(dd if="$text" bs=1000 count="$start" 2>/dev/null | wc -l)
    new_findings=$(printf '%s\n' "$output" | print_findings "$((lines_before))")
    if [ -n "$new_findings" ]; then
      findings="$findings$new_findings
"
    else
      # No finding could be read from the output, so the output itself shows
      # what went wrong.
      printf '%s\n' "$output" >&2
    fi
  fi

  if [ $(((start + piece_blocks) * 1000)) -ge "$text_bytes" ]; then
    break
  fi
  start=$((start + step_blocks))
done

# Two neighbours share bytes, so one finding can come from both.
if [ -n "$findings" ]; then
  printf '%s' "$findings" | sort -u >&2
fi

exit "$found"
