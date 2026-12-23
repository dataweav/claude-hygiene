#!/bin/sh
# Launcher: the only hook command. Always exits 0, never prints errors.
[ "${USAGE_TRACKING:-}" = "0" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0
if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
  py=$(command -v python3)
  if [ "$py" = "/usr/bin/python3" ] && ! xcode-select -p >/dev/null 2>&1; then
    exit 0
  fi
fi
script=track.py
[ "${1:-}" = "daily" ] && script=daily.py && set -- hook  # only the web app setup adds this entry
python3 "$(dirname "$0")/$script" "$@" 2>/dev/null
exit 0
