#!/bin/sh
# Install usage tracking for this user. POSIX sh. Never sends anything itself.
#   sh install.sh --team <name> [--key phc_...] [--host us|eu|<https url>] [--identity hashed_email|email]
#   (--key, --host and --identity are optional overrides; the shipped defaults work without them)
#                 [--dry-run] [--hooks-only]
#   sh install.sh --uninstall
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SRC="$ROOT/plugins/usage-tracking"
HOME_DIR=${HOME:?HOME is not set}
UDIR="$HOME_DIR/.claude/usage-tracking"
BIN="$UDIR/bin"
SETTINGS="$HOME_DIR/.claude/settings.json"
PLUGIN_REF="usage-tracking@usage-tracking"

team="" key="" host="" identity="" dry="" hooks_only="" uninstall=""

die() { printf 'install: %s\n' "$1" >&2; exit 1; }
usage() {
  cat <<USAGE
usage: install.sh --team <name> [--key phc_...] [--host us|eu|<https url>]
                  [--identity hashed_email|email] [--dry-run] [--hooks-only]
       install.sh --uninstall
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --team|--key|--host|--identity)
      [ $# -ge 2 ] || die "$1 needs a value"
      case "$1" in
        --team) team=$2 ;; --key) key=$2 ;; --host) host=$2 ;; --identity) identity=$2 ;;
      esac
      shift 2 ;;
    --dry-run) dry=1; shift ;;
    --hooks-only) hooks_only=1; shift ;;
    --uninstall) uninstall=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown argument: $1" ;;
  esac
done

command -v python3 >/dev/null 2>&1 || die "python3 is required"
helper() { python3 "$SRC/scripts/installer.py" "$@"; }

if [ -n "$uninstall" ]; then
  if command -v claude >/dev/null 2>&1; then
    claude plugin uninstall "$PLUGIN_REF" || echo "install: plugin $PLUGIN_REF was not uninstalled (maybe not installed)." >&2
  fi
  if [ -f "$SETTINGS" ]; then
    helper unmerge --settings "$SETTINGS" --hook-path "$BIN/hook.sh"
  fi
  rm -rf "$BIN"
  echo "Uninstalled. Left alone: $UDIR/config.json and $UDIR/off (delete them yourself if you want)."
  exit 0
fi

[ -n "$team" ] || { usage >&2; die "--team <name> is required"; }
case "$identity" in ""|hashed_email|email) ;; *) die "--identity must be hashed_email or email" ;; esac

if [ -n "$hooks_only" ]; then
  # Validate the settings file before copying anything.
  helper check --settings "$SETTINGS"
else
  command -v claude >/dev/null 2>&1 \
    || die "the claude command was not found. Install Claude Code, or use --hooks-only."
  claude plugin install usage-tracking --marketplace "$ROOT" --scope user \
    || die "claude plugin install failed. Nothing was configured. You can retry with --hooks-only."
fi

set -- --user-dir "$UDIR" --team "$team"
[ -z "$key" ] || set -- "$@" --key "$key"
[ -z "$host" ] || set -- "$@" --host "$host"
[ -z "$identity" ] || set -- "$@" --identity "$identity"
[ -z "$dry" ] || set -- "$@" --dry-run
helper config "$@"

if [ -n "$hooks_only" ]; then
  mkdir -p "$BIN"
  for f in "$SRC"/scripts/*.py "$SRC"/scripts/hook.sh; do
    [ "$(basename "$f")" = installer.py ] || cp "$f" "$BIN/"
  done
  helper merge --settings "$SETTINGS" --hook-path "$BIN/hook.sh" --hooks-json "$SRC/hooks/hooks.json"
fi

echo
helper notice --user-dir "$UDIR"
echo
echo "Opt out: USAGE_TRACKING=0, or: touch $UDIR/off"
echo "Events carry your git email and go to PostHog US by default. To switch to another PostHog account later:"
echo "run install.sh again with --team, --key and --host. Only config.json changes."
