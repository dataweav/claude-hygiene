#!/bin/bash
# Compare a candidate hygiene check against the golden outputs of hygiene_check.py.
# Works with bash 3.2 (macOS /bin/bash). Needs only cp, mv, rm, mkdir, sed, awk, diff.
#
#   compare.sh [options] -- CMD [ARGS...]
#
# For each fixture it stages a copy under $GOLDEN_STAGE (default <real /tmp>/claude-hygiene-golden),
# then runs, from inside the staged project folder and with HOME set to the staged home:
#     CMD [ARGS...] --json <project>     -> compared with expected/<name>.json
#     CMD [ARGS...] <project>            -> compared with expected/<name>.txt
# Outputs are normalised first: the stage path becomes @STAGE@, its dash form @STAGEDASH@,
# and a final "PDF report saved: ..." line (with the blank line before it) is dropped.
#
# Options:
#   --json-only | --text-only   compare one form only
#   --checks "1 2 5"            compare only the outcome of these checks (from --json output),
#                               against expected/<name>.outcomes; score and wording are ignored
#   --fixtures "a b"            only these fixtures (default: every folder in fixtures/)
#   --record [--out DIR]        write the outputs as the expected set (default DIR: expected/)
#   --keep                      leave the staged copies in place
#   --no-wording                with --json-only: blank "found", "change" and "reason" on both sides first, so an
#                               edition that does not write them yet is compared on everything else
# Exit: 0 when everything compared matches, 1 on any difference, 2 on bad usage.
# Give CMD with absolute paths: it runs from inside each staged project folder.
# A run that exits non-zero counts as a difference, and is never recorded.

GOLDEN=$(cd "$(dirname "$0")" && pwd -P)
FIX="$GOLDEN/fixtures"
EXP="$GOLDEN/expected"
STAGE=${GOLDEN_STAGE:-"$(cd /tmp && pwd -P)/claude-hygiene-golden"}
MODE=both
CHECKS=""
ONLY=""
RECORD=0
KEEP=0
NOWORDING=0

while [ $# -gt 0 ]; do
    case "$1" in
        --json-only) MODE=json ;;
        --text-only) MODE=text ;;
        --checks) shift; CHECKS="$1" ;;
        --fixtures) shift; ONLY="$1" ;;
        --record) RECORD=1 ;;
        --out) shift; EXP="$1" ;;
        --keep) KEEP=1 ;;
        --no-wording) NOWORDING=1 ;;
        --) shift; break ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done
if [ $# -eq 0 ]; then
    echo "usage: compare.sh [options] -- CMD [ARGS...]" >&2
    exit 2
fi
case "$STAGE" in
    *[!A-Za-z0-9/._-]*) echo "the stage path must be plain ASCII: $STAGE" >&2; exit 2 ;;
    /*) ;;
    *) echo "the stage path must be absolute: $STAGE" >&2; exit 2 ;;
esac

# Python's memory_folder_name: every character that is not A-Z, a-z or 0-9 becomes "-".
STAGEDASH=$(printf '%s' "$STAGE" | LC_ALL=C sed 's/[^A-Za-z0-9]/-/g')
STAGE_RE=$(printf '%s' "$STAGE" | sed 's/[].[\*^$|]/\\&/g')
DASH_RE=$(printf '%s' "$STAGEDASH" | sed 's/[].[\*^$|]/\\&/g')
export PYTHONIOENCODING=utf-8

normalise() {  # stdin -> stdout
    sed -e "s|$STAGE_RE|@STAGE@|g" -e "s|$DASH_RE|@STAGEDASH@|g" | if [ "$NOWORDING" = 1 ]; then strip_wording; else cat; fi
}

# --no-wording: blank the per-check "found", "change" and "reason" so an edition that does not write them yet
# is compared on everything else (folders, score, number, title, short name, outcome, source).
strip_wording() {
    awk '
        /^      "(found|change)": \[/ {
            key = $0; sub(/^      "/, "", key); sub(/".*/, "", key)
            print "      \"" key "\": [],"
            if ($0 !~ /\[\],?$/) skip = 1
            next
        }
        skip { if ($0 ~ /^      \],?$/) skip = 0; next }
        /^      "reason": / { print "      \"reason\": \"\","; next }
        { print }'
}

drop_pdf_line() {  # stdin -> stdout
    awk '{ line[NR] = $0 }
        END {
            n = NR
            if (n > 0 && (line[n] ~ /^PDF report saved: / || line[n] ~ /^The PDF report could not be saved /)) {
                n--
                if (n > 0 && line[n] == "") n--
            }
            for (i = 1; i <= n; i++) print line[i]
        }'
}

outcomes() {  # JSON from --json on stdin -> "N outcome" lines, then "score P C"
    awk '
        /^      "number": [0-9]+,$/ { gsub(/[^0-9]/, ""); num = $0 }
        /^      "outcome": "/ { o = $0; sub(/^      "outcome": "/, "", o); sub(/".*/, "", o); print num, o }
        /^    "passed": / { p = $0; gsub(/[^0-9]/, "", p) }
        /^    "counted": / { c = $0; gsub(/[^0-9]/, "", c); print "score", p, c }
    '
}

pick_checks() {  # keep the lines of the checks named in $CHECKS
    awk -v want=" $CHECKS " '$1 != "score" && index(want, " " $1 " ") > 0'
}

stage_fixture() {  # $1 = fixture name
    local name="$1" dest="$STAGE/$1"
    case "$name" in ""|*/*|.*) echo "bad fixture name: $name" >&2; return 1 ;; esac
    rm -rf "$dest"
    mkdir -p "$dest/home" "$dest/work"
    # git does not keep empty folders: a fixture lists them in "mkdirs" (one path per line, below the fixture)
    [ -d "$FIX/$name/home" ] && { cp -R "$FIX/$name/home/." "$dest/home/" || return 1; }
    [ -d "$FIX/$name/work" ] && { cp -R "$FIX/$name/work/." "$dest/work/" || return 1; }
    if [ -f "$FIX/$name/mkdirs" ]; then
        while IFS= read -r sub; do
            [ -n "$sub" ] && mkdir -p "$dest/$sub"
        done < "$FIX/$name/mkdirs"
    fi
    if [ -f "$FIX/$name/memory-dir" ]; then
        local suffix
        suffix=$(sed -n '1p' "$FIX/$name/memory-dir")
        mv "$dest/home/.claude/projects/__MEMORY__" "$dest/home/.claude/projects/$STAGEDASH$suffix" || return 1
    fi
}

mkdir -p "$STAGE"
[ "$RECORD" = 1 ] && mkdir -p "$EXP"
TMPOUT="$STAGE/.out"
mkdir -p "$TMPOUT"
status=0
count=0
same=0

if [ -n "$ONLY" ]; then
    names="$ONLY"
else
    names=""
    for dir in "$FIX"/*/; do
        names="$names $(basename "$dir")"
    done
fi

for name in $names; do
    count=$((count + 1))
    stage_fixture "$name" || { echo "FAIL $name: could not stage" >&2; status=1; continue; }
    proj="$STAGE/$name/work/proj"
    home="$STAGE/$name/home"
    ok=1

    if [ "$MODE" != text ] || [ -n "$CHECKS" ]; then
        (cd "$proj" && HOME="$home" "$@" --json "$proj") > "$TMPOUT/raw.json" 2> "$TMPOUT/err.json"
        rc=$?
        if [ $rc -ne 0 ]; then
            echo "note $name: --json exited $rc: $(sed -n '1p' "$TMPOUT/err.json")" >&2
            ok=0
            [ "$RECORD" = 1 ] && { status=1; rm -rf "$STAGE/$name"; continue; }
        fi
        normalise < "$TMPOUT/raw.json" > "$TMPOUT/cand.json"
        outcomes < "$TMPOUT/cand.json" > "$TMPOUT/cand.outcomes"
        if [ "$RECORD" = 1 ]; then
            cp "$TMPOUT/cand.json" "$EXP/$name.json"
            cp "$TMPOUT/cand.outcomes" "$EXP/$name.outcomes"
        elif [ -n "$CHECKS" ]; then
            pick_checks < "$EXP/$name.outcomes" > "$TMPOUT/want.sel"
            pick_checks < "$TMPOUT/cand.outcomes" > "$TMPOUT/cand.sel"
            diff -u --label "expected/$name.outcomes" --label "candidate" "$TMPOUT/want.sel" "$TMPOUT/cand.sel" || ok=0
        else
            if [ "$NOWORDING" = 1 ]; then
                strip_wording < "$EXP/$name.json" > "$TMPOUT/want.json"
                diff -u --label "expected/$name.json (no wording)" --label "candidate" "$TMPOUT/want.json" "$TMPOUT/cand.json" || ok=0
            else
                diff -u --label "expected/$name.json" --label "candidate" "$EXP/$name.json" "$TMPOUT/cand.json" || ok=0
            fi
        fi
    fi

    if [ "$MODE" != json ] && [ -z "$CHECKS" ]; then
        (cd "$proj" && HOME="$home" "$@" "$proj") > "$TMPOUT/raw.txt" 2> "$TMPOUT/err.txt"
        rc=$?
        if [ $rc -ne 0 ]; then
            echo "note $name: text run exited $rc: $(sed -n '1p' "$TMPOUT/err.txt")" >&2
            ok=0
            [ "$RECORD" = 1 ] && { status=1; rm -rf "$STAGE/$name"; continue; }
        fi
        normalise < "$TMPOUT/raw.txt" | drop_pdf_line > "$TMPOUT/cand.txt"
        if [ "$RECORD" = 1 ]; then
            cp "$TMPOUT/cand.txt" "$EXP/$name.txt"
        else
            diff -u --label "expected/$name.txt" --label "candidate" "$EXP/$name.txt" "$TMPOUT/cand.txt" || ok=0
        fi
    fi

    if [ "$RECORD" = 1 ]; then
        echo "recorded $name"
    elif [ $ok = 1 ]; then
        echo "same $name"
        same=$((same + 1))
    else
        echo "DIFF $name"
        status=1
    fi
    [ "$KEEP" = 1 ] || rm -rf "$STAGE/$name"
done

rm -rf "$TMPOUT"
[ "$KEEP" = 1 ] || rmdir "$STAGE" 2>/dev/null
[ "$RECORD" = 1 ] || echo "$same of $count fixture(s) match"
exit $status
