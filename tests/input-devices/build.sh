#!/usr/bin/env bash
# Builds inputmon.prg, joylow.prg and joyecho.prg from their .bas sources with petcat of VICE
# (BASIC V2, load address $0801).
# The sources are written with uppercase keywords as on a C64 screen; petcat expects lowercase
# keywords in its ASCII input, so a source is lowercased on the way in (the letters inside
# the strings then become the uppercase PETSCII letters that the C64 shows).
# PETCAT can point to another petcat binary (default: the macOS VICE installation).
set -eu
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null && pwd -P)"
PETCAT="${PETCAT:-/Applications/Vice/bin/petcat}"
TMP="$(mktemp "${TMPDIR:-/tmp}/inputdev.XXXXXX")"
trap 'rm -f "$TMP"' EXIT
for NAME in inputmon joylow joyecho; do
   tr 'A-Z' 'a-z' < "$HERE/$NAME.bas" > "$TMP"
   rm -f "$HERE/$NAME.prg"
   "$PETCAT" -w2 -l 0801 -o "$HERE/$NAME.prg" -- "$TMP"
   echo "$NAME.prg: $(wc -c < "$HERE/$NAME.prg" | tr -d ' ') bytes"
done
