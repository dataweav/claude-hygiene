#!/bin/sh
# Install usage tracking for this user. POSIX sh. Never sends anything itself.
#   sh usage-tracking/install.sh            one command, no required flags (run from any folder)
# Optional:
#   --email <addr>  your work email; asked once when omitted and stdin is a terminal, else the saved one, else install fails
#   --team <name>   asked once when omitted and stdin is a terminal; otherwise the saved team, else "unknown"
#   --hooks-only    skip the plugin route and use the hooks route
#   --company-marketplace <name>  repeatable; skills from that marketplace or plugin are tagged "company"
#   --key phc_... --host us|eu|<https url> --identity hashed_email|email --dry-run
#   sh install.sh --uninstall
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SRC="$ROOT/plugins/usage-tracking"
HOME_DIR=${HOME:?HOME is not set}
UDIR="$HOME_DIR/.claude/usage-tracking"
BIN="$UDIR/bin"
SETTINGS="$HOME_DIR/.claude/settings.json"
PLUGIN_REF="usage-tracking@usage-tracking"

companies="" team="" email="" key="" host="" identity="" dry="" hooks_only="" uninstall=""

die() { printf 'install: %s\n' "$1" >&2; exit 1; }
usage() {
  cat <<USAGE
usage: install.sh [--team <name>] [--key phc_...] [--host us|eu|<https url>]
                  [--identity hashed_email|email] [--email <addr>] [--company-marketplace <name>]... [--dry-run] [--hooks-only]
       install.sh --uninstall
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --team|--key|--host|--identity|--email)
      [ $# -ge 2 ] || die "$1 needs a value"
      case "$1" in
        --team) team=$2 ;; --key) key=$2 ;; --host) host=$2 ;; --identity) identity=$2 ;; --email) email=$2 ;;
      esac
      shift 2 ;;
    --company-marketplace)
      [ $# -ge 2 ] || die "$1 needs a value"
      companies="$companies
$2"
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

case "$identity" in ""|hashed_email|email) ;; *) die "--identity must be hashed_email or email" ;; esac

# Team: --team, else the one already saved, else ask once (terminal only), else "unknown".
if [ -z "$team" ]; then
  team=$(helper hasteam --user-dir "$UDIR")
  if [ -z "$team" ]; then
    if [ -t 0 ]; then
      printf 'Team name (e.g. platform, scraping, qa): '
      read -r team || team=""
    fi
    [ -n "$team" ] || team=unknown
  fi
fi

# Email: --email, else the one already saved, else ask once (terminal only, up to 3 tries), else fail.
# Claude account emails are never used: some Claude accounts are shared.
valid_email() {
  case "$1" in *[!\ ]*@*.*) ;; *) return 1 ;; esac
  case "$1" in *\ *|*"	"*) return 1 ;; esac
  rest=${1#*@}
  case "$rest" in *@*) return 1 ;; esac
  case "$1" in @*) return 1 ;; esac
  case "$rest" in .*|*.) return 1 ;; esac
  return 0
}
if [ -n "$email" ]; then
  valid_email "$email" || die "--email must look like name@company.com"
else
  email=$(helper whoami --user-dir "$UDIR")
  if [ -z "$email" ]; then
    if [ -t 0 ]; then
      tries=0
      while [ "$tries" -lt 3 ]; do
        printf 'Email to tag your usage with (your work email): '
        read -r email || email=""
        if valid_email "$email"; then break; fi
        email=""; tries=$((tries + 1))
        echo "That does not look like an email address (name@company.com)."
      done
    fi
    [ -n "$email" ] || die "an email is required to tag your usage. Run again with --email <your work email>."
  fi
fi

if [ -n "$hooks_only" ]; then
  # Validate the settings file before copying anything.
  helper check --settings "$SETTINGS"
fi

set -- --user-dir "$UDIR" --team "$team"
[ -z "$key" ] || set -- "$@" --key "$key"
[ -z "$host" ] || set -- "$@" --host "$host"
[ -z "$identity" ] || set -- "$@" --identity "$identity"
set -- "$@" --email "$email"
# One --company-marketplace per name (names cannot hold spaces, so splitting on lines is safe).
oldifs=$IFS
IFS='
'
for c in $companies; do
  [ -z "$c" ] || set -- "$@" --company-marketplace "$c"
done
IFS=$oldifs
[ -z "$dry" ] || set -- "$@" --dry-run
helper config "$@"

route=plugin
if [ -z "$hooks_only" ]; then
  why=""
  if ! command -v claude >/dev/null 2>&1; then
    why="the claude command was not found"
  elif ! claude plugin install usage-tracking --marketplace "$ROOT" --scope user; then
    why="claude plugin install failed"
    # Make sure a half-finished install does not stay behind: one route only.
    claude plugin uninstall "$PLUGIN_REF" >/dev/null 2>&1 || true
  fi
  if [ -n "$why" ]; then
    echo "install: $why; using the hooks route instead."
    hooks_only=1
    helper check --settings "$SETTINGS"
  fi
fi

if [ -n "$hooks_only" ]; then
  route=hooks
  mkdir -p "$BIN"
  for f in "$SRC"/scripts/*.py "$SRC"/scripts/hook.sh; do
    [ "$(basename "$f")" = installer.py ] || cp "$f" "$BIN/"
  done
  helper merge --settings "$SETTINGS" --hook-path "$BIN/hook.sh" --hooks-json "$SRC/hooks/hooks.json"
fi

echo
helper notice --user-dir "$UDIR"
echo

found=$(helper whoami --user-dir "$UDIR")
if [ "$route" = plugin ]; then route_text="plugin"; else route_text="hooks (scripts in $BIN, entries in $SETTINGS)"; fi
if [ -n "$dry" ]; then where="a local file only (dry run), under $UDIR"; else where="PostHog (US by default; see the notice above)"; fi
cat <<DONE
Done.
  Route:      $route_text
  Team:       $team
  Events go:  $where
  Email:      $found (events are tagged with it)
  Opt out:    USAGE_TRACKING=0, or: touch $UDIR/off
  Uninstall:  sh $ROOT/install.sh --uninstall
Start a new Claude Code session for it to take effect. The first session shows the notice and sends nothing.
To change team, email, key or host later, run install.sh again with --team, --email, --key or --host. Only config.json changes.
DONE
