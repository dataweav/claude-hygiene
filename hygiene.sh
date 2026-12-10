#!/bin/bash
# hygiene.sh - bash edition (preview) of hygiene_check.py, for machines with no Python.
# Runs on bash 3.2 (the macOS /bin/bash) with these tools only: cat, sed, awk, tr, find, ls, od, wc, grep, cut,
# cksum, dirname, basename. It needs no jq, python, perl or ruby. It reads files, changes none, writes none
# (not even a temporary file), sends nothing, and uses no AI.
# What it does: decides passed / failed / not counted for each of the 13 checks and the score, the same as the
# Python edition (tests/golden holds the proof). What it does not do yet: the "found" and "change" wording, the
# "by level" map and the evidence text, and there is no PDF. Use hygiene_check.py for those.
# Usage: hygiene.sh [--json] [folder]      (HOME is read from the environment, as the Python does)

# BEGIN GENERATED DATA (python3 hygiene_check.py --data; a test fails when this block is out of date)
check_data() {
    cat <<'DATA_EOF'
1	Each project folder checked has an instructions file where Claude Code loads it	an instructions file loads	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08
2	No instructions file sits in a folder, or under a name, that Claude Code does not load	no stray instructions file	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08
3	Each instructions file is under 200 lines	instructions files are short	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08
4	Every settings file is valid JSON, so Claude Code does not skip it	settings files are valid	Anthropic, Settings files and precedence, https://code.claude.com/docs/en/settings, read 2026-12-08
5	Settings deny reading secrets files such as .env	secrets files are denied	Anthropic, Best practices for Claude Code, https://code.claude.com/docs/en/best-practices, read 2026-12-08
6	Permission bypass is not the default mode	bypass is not the default	Anthropic, Permission modes, https://code.claude.com/docs/en/permission-modes, read 2026-12-08
7	No allow rule approves every shell command	no allow rule for every command	Anthropic, Configure permissions, https://code.claude.com/docs/en/permissions, read 2026-12-08
8	The sandbox is on for shell commands	the sandbox is on	Anthropic, Configure the sandboxed Bash tool, https://code.claude.com/docs/en/sandboxing, read 2026-12-08
9	The instructions file names how to check the work: a test, lint or build command	names how to check the work	Anthropic, Best practices for Claude Code, https://code.claude.com/docs/en/best-practices, read 2026-12-08
10	The instructions file refers to no file that is missing	no missing file references	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08
11	Imports do not pull large documents into every session	imports are small	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08. The 200-line limit for an imported file is this check's own. Anthropic gives that number for instruction files.
12	The memory file is within the size that loads: 200 lines or 25KB	the memory file fits	Anthropic, How Claude remembers your project, https://code.claude.com/docs/en/memory, read 2026-12-08
13	Every skill has a description	skills have descriptions	Anthropic, Extend Claude with skills, https://code.claude.com/docs/en/skills, read 2026-12-08
DATA_EOF
}
DATA=$(check_data)
# END GENERATED DATA

LC_ALL=C
export LC_ALL

CR=$(printf '\r')
TAB=$(printf '\t')
NL='
'
BOM=$(printf '\357\273\277')
NEL=$(printf '\302\205')
LSEP=$(printf '\342\200\250')
PSEP=$(printf '\342\200\251')

JSON=0
FOLDERS=""
for a in "$@"; do
    case "$a" in
        --json) JSON=1 ;;
        --pdf|--pdf=*|--advice|--advice=*|--evidence|--data)
            echo "$a is only in the Python edition (hygiene_check.py); this edition has no PDF." >&2; exit 2 ;;
        --*) echo "unknown option: $a" >&2; exit 2 ;;
        *) FOLDERS="$FOLDERS$a$NL" ;;
    esac
done
[ -n "$FOLDERS" ] || FOLDERS="$(pwd)$NL"
FIRST=$(printf '%s' "$FOLDERS" | sed -n '1p')
P=$(cd "$FIRST" 2>/dev/null && pwd -P)
if [ -z "$P" ] || [ ! -d "$P" ]; then
    echo "Not a folder: $FIRST" >&2
    exit 2
fi
HOMEDIR="$HOME"
USERCLAUDE="$HOMEDIR/.claude"

# ---------------------------------------------------------------- text helpers

# File text with Python's universal newlines and str.splitlines() breaks turned into "\n".
prep() {
    sed -e "s/$CR\$//" "$1" 2>/dev/null | tr '\r\013\014\034\035\036' '\n\n\n\n\n\n' |
        sed -e "s/$NEL/\\
/g" -e "s/$LSEP/\\
/g" -e "s/$PSEP/\\
/g"
}
nlines() { prep "$1" | awk 'END{print NR}'; }

# Lexical normpath, as os.path.normpath.
normpath() {
    printf '%s\n' "$1" | awk '{
        abs = (substr($0, 1, 1) == "/"); n = split($0, a, "/"); m = 0
        for (i = 1; i <= n; i++) {
            s = a[i]
            if (s == "" || s == ".") continue
            if (s == "..") { if (m > 0 && st[m] != "..") m--; else if (!abs) st[++m] = ".."; continue }
            st[++m] = s
        }
        out = abs ? "/" : ""
        for (i = 1; i <= m; i++) out = out st[i] (i < m ? "/" : "")
        if (out == "") out = abs ? "/" : "."
        print out }'
}
expand_path() {  # text base
    case "$1" in
        "~") normpath "$HOMEDIR/" ;;
        "~/"*) normpath "$HOMEDIR/${1#"~/"}" ;;
        /*) normpath "$1" ;;
        *) normpath "$2/$1" ;;
    esac
}
looks_like_file() {
    local t="$1" low last
    case "$t" in ./*|../*|"~/"*|/*) return 0 ;; esac
    case "$t" in
        */*)
            last=$(printf '%s' "$t" | sed 's|/*$||' | sed 's|.*/||')
            printf '%s' "$last" | grep -Eq '\.[A-Za-z0-9]{1,8}$'
            return $?
            ;;
    esac
    low=$(printf '%s' "$t" | tr 'A-Z' 'a-z')
    case "$low" in *.md|*.mdx|*.markdown|*.txt|*.rst|*.json|*.yaml|*.yml|*.toml) return 0 ;; esac
    return 1
}

# ------------------------------------------------------------- awk programs

# "@path" import tokens from prepped text: prints  LINE<TAB>TOKEN
TOK_AWK='
function isws(c) { return (c == " " || c == "\t" || c == "\f" || c == "\013" || c == "\r") }
BEGIN { infence = 0 }
{
    line = $0
    if (line ~ /^[ \t]?[ \t]?[ \t]?(```|~~~)/) { infence = !infence; next }
    if (infence) next
    out = ""; i = 1; L = length(line)
    while (i <= L) {
        c = substr(line, i, 1)
        if (c == "`") {
            j = i + 1
            while (j <= L && substr(line, j, 1) != "`") j++
            if (j <= L) { for (k = i; k <= j; k++) out = out " "; i = j + 1; continue }
        }
        out = out c; i++
    }
    L = length(out); i = 1
    while (i <= L) {
        c = substr(out, i, 1)
        if (c == "@" && (i == 1 || isws(substr(out, i - 1, 1)))) {
            tok = ""; j = i + 1
            while (j <= L) {
                d = substr(out, j, 1)
                if (d == "\\") { if (substr(out, j + 1, 1) == " ") { tok = tok "\\ "; j += 2; continue } else break }
                if (isws(d)) break
                tok = tok d; j++
            }
            if (tok != "") {
                gsub(/\\ /, " ", tok)
                p = index(tok, "#"); if (p > 0) tok = substr(tok, 1, p - 1)
                if (tok != "" && tok ~ /^[A-Za-z0-9._~\/-]/) print NR "\t" tok
            }
            i = (j > i + 1) ? j : i + 1
            continue
        }
        i++
    }
}'

# Paths written in backticks (path_mentions): prints  LINE<TAB>PATH
MENT_AWK='
function strip(x) { sub(/^[ \t\r\f]+/, "", x); sub(/[ \t\r\f]+$/, "", x); return x }
BEGIN { infence = 0; bad = " \t\r\n\f*?<>{}$|()[]=,;:\"\047\\" }
{
    line = $0
    if (line ~ /^[ \t]?[ \t]?[ \t]?(```|~~~)/) { infence = !infence; next }
    if (infence) next
    L = length(line); i = 1
    while (i <= L) {
        if (substr(line, i, 1) != "`") { i++; continue }
        j = i + 1
        while (j <= L && substr(line, j, 1) != "`") j++
        if (j > L) break
        if (j == i + 1) { i++; continue }
        body = strip(substr(line, i + 1, j - i - 1))
        i = j + 1
        while (body ~ /:[0-9]+$/) sub(/:[0-9]+$/, "", body)
        p = index(body, "#"); if (p > 0) body = substr(body, 1, p - 1)
        if (index(body, "/") == 0) continue
        f = substr(body, 1, 1); if (f == "@" || f == "-") continue
        skip = 0
        for (k = 1; k <= length(body); k++) if (index(bad, substr(body, k, 1)) > 0) { skip = 1; break }
        if (skip) continue
        last = body
        while ((q = index(last, "/")) > 0) last = substr(last, q + 1)
        if (match(last, /\.[A-Za-z0-9]+$/) && RLENGTH - 1 >= 1 && RLENGTH - 1 <= 8) print NR "\t" body
    }
}'

# Strict UTF-8 check on  od -An -v -tx1  output.
UTF8_AWK='
function hx(h,   v, i, c) { v = 0; for (i = 1; i <= 2; i++) { c = index("0123456789abcdef", substr(h, i, 1)) - 1; v = v * 16 + c } return v }
BEGIN { need = 0; lo = 128; hi = 191 }
{
    for (i = 1; i <= NF; i++) {
        b = hx($i)
        if (need > 0) {
            if (b < lo || b > hi) bad = 1
            need--; lo = 128; hi = 191
        } else if (b < 128) { }
        else if (b >= 194 && b <= 223) { need = 1 }
        else if (b == 224) { need = 2; lo = 160; hi = 191 }
        else if (b >= 225 && b <= 236) { need = 2 }
        else if (b == 237) { need = 2; lo = 128; hi = 159 }
        else if (b >= 238 && b <= 239) { need = 2 }
        else if (b == 240) { need = 3; lo = 144; hi = 191 }
        else if (b >= 241 && b <= 243) { need = 3 }
        else if (b == 244) { need = 3; lo = 128; hi = 143 }
        else bad = 1
    }
}
END { if (need > 0) bad = 1; print bad ? "BAD" : "OK" }'

# JSON flattener / validator. Accepts what Python json.loads accepts (NaN, Infinity, duplicate keys,
# lone surrogates) and refuses comments, trailing commas, single quotes, raw control characters.
# Prints INVALID, or lines  PATH<TAB>TYPE<TAB>VALUE  (TYPE: object array string number bool null).
JSON_AWK='
function ws(c) { return (c == " " || c == "\t" || c == "\n" || c == "\r") }
function skipws() { while (pos <= n && ws(substr(s, pos, 1))) pos++ }
function curpath(   d, r) { r = ""; for (d = 1; d <= depth; d++) r = r seg[d]; return r }
function emit(p, t, v) { out[++cnt] = p "\t" t "\t" v }
function readstr(   c, o, e, h) {
    pos++; o = ""
    while (1) {
        if (pos > n) { bad = 1; return "" }
        c = substr(s, pos, 1)
        if (c == "\"") { pos++; return o }
        if (c < " ") { bad = 1; return "" }
        if (c == "\\") {
            e = substr(s, pos + 1, 1)
            if (e != "" && index("\"\\/bfnrt", e) > 0) { o = o c e; pos += 2 }
            else if (e == "u") {
                h = substr(s, pos + 2, 4)
                if (h ~ /^[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]$/) { o = o c e h; pos += 6 } else { bad = 1; return "" }
            } else { bad = 1; return "" }
        } else { o = o c; pos++ }
    }
}
{ s = s $0 "\n" }
END {
    n = length(s); pos = 1; depth = 0; expect = "value"; cap = 980
    while (!bad) {
        skipws()
        if (expect == "value") {
            c = substr(s, pos, 1)
            if (c == "{" || c == "[") {
                p = curpath(); depth++
                if (depth > cap) { bad = 1; break }
                typ[depth] = (c == "{") ? "o" : "a"
                oid[depth] = ++objcount
                emit(p, (c == "{") ? "object" : "array", "")
                pos++; skipws(); c2 = substr(s, pos, 1)
                if (typ[depth] == "o" && c2 == "}") { pos++; depth--; expect = "after" }
                else if (typ[depth] == "a" && c2 == "]") { pos++; depth--; expect = "after" }
                else if (typ[depth] == "o") { expect = "key" }
                else { idx[depth] = 0; seg[depth] = "/0"; expect = "value" }
            } else if (c == "\"") {
                v = readstr(); if (bad) break
                emit(curpath(), "string", v); expect = "after"
            } else {
                j = pos
                while (j <= n && index("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+-.", substr(s, j, 1)) > 0) j++
                tok = substr(s, pos, j - pos)
                if (tok == "") { bad = 1; break }
                if (tok == "true" || tok == "false") t = "bool"
                else if (tok == "null") t = "null"
                else if (tok == "NaN" || tok == "Infinity" || tok == "-Infinity") t = "number"
                else if (tok ~ /^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$/) t = "number"
                else { bad = 1; break }
                pos = j; emit(curpath(), t, tok); expect = "after"
            }
        } else if (expect == "key") {
            if (substr(s, pos, 1) != "\"") { bad = 1; break }
            k = readstr(); if (bad) break
            skipws()
            if (substr(s, pos, 1) != ":") { bad = 1; break }
            pos++
            kk = oid[depth] SUBSEP k
            if (kk in seenk) {   # duplicate key: the last value replaces the earlier one entirely
                pre = ""; for (d = 1; d < depth; d++) pre = pre seg[d]
                pre = pre "/" k
                for (q = 1; q <= cnt; q++) {
                    if (out[q] == "") continue
                    pth = substr(out[q], 1, index(out[q], "\t") - 1)
                    if (pth == pre || index(pth, pre "/") == 1) out[q] = ""
                }
            }
            seenk[kk] = 1
            seg[depth] = "/" k; expect = "value"
        } else {
            if (depth == 0) { skipws(); if (pos <= n) bad = 1; break }
            c = substr(s, pos, 1)
            if (c == ",") {
                pos++
                if (typ[depth] == "o") expect = "key"
                else { idx[depth]++; seg[depth] = "/" idx[depth]; expect = "value" }
            } else if ((c == "}" && typ[depth] == "o") || (c == "]" && typ[depth] == "a")) { pos++; depth--; expect = "after" }
            else { bad = 1; break }
        }
    }
    if (bad) { print "INVALID"; exit }
    for (i = 1; i <= cnt; i++) if (out[i] != "") print out[i]
}'

# ---------------------------------------------------------------- settings

# load_settings PREFIX FILE  ->  PREFIX_EXISTS (0/1), PREFIX_ERR (0/1), PREFIX_FLAT
load_settings() {
    local p="$1" f="$2" ok flat first
    printf -v "${p}_EXISTS" '%s' 0
    printf -v "${p}_ERR" '%s' 0
    printf -v "${p}_FLAT" '%s' ''
    [ -f "$f" ] || return 0
    printf -v "${p}_EXISTS" '%s' 1
    if [ ! -r "$f" ]; then printf -v "${p}_ERR" '%s' 1; return 0; fi
    ok=$(od -An -v -tx1 "$f" 2>/dev/null | awk "$UTF8_AWK")
    if [ "$ok" != "OK" ]; then printf -v "${p}_ERR" '%s' 1; return 0; fi
    flat=$(sed "1s/^$BOM//" "$f" | awk "$JSON_AWK")
    first=$(printf '%s\n' "$flat" | sed -n '1p')
    case "$first" in
        "${TAB}object${TAB}") printf -v "${p}_FLAT" '%s' "$flat" ;;
        *) printf -v "${p}_ERR" '%s' 1 ;;
    esac
}
flat_of() { eval "printf '%s' \"\${$1_FLAT}\""; }
# sget PREFIX PATH -> "TYPE<TAB>VALUE" of the last occurrence (duplicate keys: last wins)
sget() {
    flat_of "$1" | awk -F"$TAB" -v p="$2" '$1 == p { t = $2; v = $3; f = 1 } END { if (f) print t "\t" v }'
}
# slist PREFIX PATH -> the string values of the array at PATH (nothing when it is not an array)
slist() {
    local t
    t=$(sget "$1" "$2" | cut -f1)
    [ "$t" = "array" ] || return 0
    flat_of "$1" | awk -F"$TAB" -v p="$2" 'index($1, p "/") == 1 && substr($1, length(p) + 2) ~ /^[0-9]+$/ && $2 == "string" { print $3 }'
}
# denies_env PREFIX -> exit 0 when a deny rule covers .env files
denies_env() {
    slist "$1" /permissions/deny | awk '
        /^Read\(.+\)$/ {
            inner = substr($0, 6, length($0) - 6)
            seg = inner; while ((q = index(seg, "/")) > 0) seg = substr(seg, q + 1)
            if (seg == ".env" || seg == ".env*" || seg == "*.env" || seg == "*.env*") found = 1
        }
        END { exit found ? 0 : 1 }'
}
allows_all() {
    slist "$1" /permissions/allow | awk '/^(Bash|PowerShell)(\((\*+|:\*)\))?$/ { found = 1 } END { exit found ? 0 : 1 }'
}

# ----------------------------------------------------------------- discovery

INSTR=""   # lines  status|problem|path
add_instr() { INSTR="$INSTR$1|$2|$3$NL"; }

USERFILE="$USERCLAUDE/CLAUDE.md"
USER_HAS=0
[ -f "$USERFILE" ] && USER_HAS=1

LF=""
d="$P"
while [ "$d" != "/" ] && [ -n "$d" ]; do
    LF="$LF$d$NL"
    d=$(dirname "$d")
done

CLAUDE_IN_PATH=0
while IFS= read -r f; do
    [ -n "$f" ] || continue
    for n in CLAUDE.md .claude/CLAUDE.md CLAUDE.local.md; do
        p="$f/$n"
        if [ -f "$p" ]; then
            if [ $USER_HAS = 1 ] && [ "$p" -ef "$USERFILE" ]; then continue; fi
            add_instr launch - "$p"
            CLAUDE_IN_PATH=1
        fi
    done
done <<EOF
$LF
EOF
while IFS= read -r f; do
    [ -n "$f" ] || continue
    for n in AGENTS.md .claude/AGENTS.md; do
        p="$f/$n"
        if [ -f "$p" ]; then
            if [ $CLAUDE_IN_PATH = 1 ]; then add_instr not_loaded overridden "$p"; else add_instr launch - "$p"; fi
        fi
    done
done <<EOF
$LF
EOF

SUBS=$(find "$P" -mindepth 1 \( -name '.*' -o -name node_modules -o -name vendor -o -name dist -o -name build -o -name target -o -name venv -o -name __pycache__ -o -name site-packages \) -prune -o -type d -print 2>/dev/null)
while IFS= read -r s; do
    [ -n "$s" ] || continue
    own=0
    for n in CLAUDE.md .claude/CLAUDE.md CLAUDE.local.md; do
        if [ -f "$s/$n" ]; then add_instr on_demand - "$s/$n"; own=1; fi
    done
    for n in AGENTS.md .claude/AGENTS.md; do
        if [ -f "$s/$n" ]; then
            if [ $CLAUDE_IN_PATH = 1 ] || [ $own = 1 ]; then add_instr not_loaded overridden "$s/$n"; else add_instr on_demand - "$s/$n"; fi
        fi
    done
done <<EOF
$SUBS
EOF

# misnamed files in every launch folder and its .claude
while IFS= read -r f; do
    [ -n "$f" ] || continue
    for sub in "$f" "$f/.claude"; do
        [ -d "$sub" ] || continue
        in_dot=0; [ "$sub" != "$f" ] && in_dot=1
        names=$(ls -A "$sub" 2>/dev/null)
        while IFS= read -r name; do
            [ -n "$name" ] || continue
            low=$(printf '%s' "$name" | tr 'A-Z' 'a-z')
            if [ $in_dot = 1 ]; then case "$low" in *local*) continue ;; esac; fi
            wanted=""
            case "$low" in
                claude.md.txt|claude.txt) wanted=CLAUDE.md ;;
                claude.local.md.txt) wanted=CLAUDE.local.md ;;
                agents.md.txt|agents.txt) wanted=AGENTS.md ;;
                claude.md|claude.local.md|agents.md)
                    case "$low" in claude.md) w=CLAUDE.md ;; claude.local.md) w=CLAUDE.local.md ;; *) w=AGENTS.md ;; esac
                    if [ "$name" != "$w" ]; then
                        if printf '%s\n' "$names" | grep -Fxq "$w" || [ ! -f "$sub/$w" ]; then wanted=$w; fi
                    fi
                    ;;
            esac
            if [ -n "$wanted" ] && [ -f "$sub/$name" ]; then add_instr not_loaded misnamed "$sub/$name"; fi
        done <<EOF2
$names
EOF2
    done
done <<EOF
$LF
EOF

# files that sit beside the project, only when nothing loads at launch
if ! printf '%s' "$INSTR" | grep -q '^launch|'; then
    parent=$(dirname "$P")
    for sib in "$parent"/*/; do
        sib=${sib%/}
        [ -d "$sib" ] || continue
        bn=$(basename "$sib")
        [ "$sib" = "$P" ] && continue
        case "$bn" in .*|node_modules|vendor|dist|build|target|venv|__pycache__|site-packages) continue ;; esac
        for n in CLAUDE.md .claude/CLAUDE.md CLAUDE.local.md AGENTS.md; do
            [ -f "$sib/$n" ] && add_instr not_loaded beside "$sib/$n"
        done
    done
fi

# ------------------------------------------------------------------- imports

IMP=""     # lines  path|from|line|exists|launch
SEEN=""
follow() {  # source hop launch
    local src="$1" hop="$2" launch="$3" base toks ln tok target trimmed exists
    [ "$hop" -gt 4 ] && return 0
    base=$(dirname "$src")
    toks=$(prep "$src" | awk "$TOK_AWK")
    [ -n "$toks" ] || return 0
    while IFS="$TAB" read -r ln tok; do
        [ -n "$tok" ] || continue
        target=$(expand_path "$tok" "$base")
        if [ ! -e "$target" ]; then
            trimmed=$(printf '%s' "$tok" | sed "s/[.,;:!?)'\"]*\$//")
            if [ "$trimmed" != "$tok" ] && [ -e "$(expand_path "$trimmed" "$base")" ]; then
                tok=$trimmed
                target=$(expand_path "$tok" "$base")
            fi
        fi
        [ -d "$target" ] && continue
        case "$NL$SEEN" in *"$NL$target$NL"*) continue ;; esac
        if [ -f "$target" ]; then exists=1; else exists=0; fi
        if [ $exists = 0 ] && ! looks_like_file "$tok"; then continue; fi
        SEEN="$SEEN$target$NL"
        IMP="$IMP$target|$src|$ln|$exists|$launch$NL"
        [ $exists = 1 ] && follow "$target" $((hop + 1)) "$launch"
    done <<EOF
$toks
EOF
    return 0
}
collect() {  # ROOTS (lines status|path), launch roots first
    local roots="$1" line st path
    SEEN=""
    IMP=""
    for pass in launch other; do
        while IFS= read -r line; do
            [ -n "$line" ] || continue
            st=${line%%|*}
            path=${line#*|}
            if [ "$pass" = launch ] && [ "$st" != launch ]; then continue; fi
            if [ "$pass" = other ] && [ "$st" = launch ]; then continue; fi
            follow "$path" 1 "$([ "$st" = launch ] && echo 1 || echo 0)"
        done <<EOF
$roots
EOF
    done
}

PROJ_ROOTS=$(printf '%s' "$INSTR" | awk -F'|' '$1 != "not_loaded" { print $1 "|" substr($0, length($1) + length($2) + 3) }')
collect "$PROJ_ROOTS"
PROJ_IMP="$IMP"
if [ $USER_HAS = 1 ]; then collect "launch|$USERFILE"; else IMP=""; fi
USER_IMP="$IMP"

# an AGENTS.md reached by an import, or by a link to a loaded file, is loaded after all
FIXED=""
while IFS= read -r line; do
    [ -n "$line" ] || continue
    st=${line%%|*}
    rest=${line#*|}
    prob=${rest%%|*}
    path=${rest#*|}
    if [ "$st" = not_loaded ] && [ "$(basename "$path")" = AGENTS.md ]; then
        hit=""
        if printf '%s%s' "$PROJ_IMP" "$USER_IMP" | awk -F'|' -v t="$path" '$1 == t && $4 == 1 { f = 1 } END { exit f ? 0 : 1 }'; then
            hit=on_demand
        else
            while IFS= read -r l2; do
                [ -n "$l2" ] || continue
                s2=${l2%%|*}
                p2=${l2##*|}
                if [ "$s2" != not_loaded ] && [ -f "$p2" ] && [ "$p2" -ef "$path" ]; then hit=$s2; fi
            done <<EOF
$INSTR
EOF
        fi
        if [ -n "$hit" ]; then line="$hit|-|$path"; fi
    fi
    FIXED="$FIXED$line$NL"
done <<EOF
$INSTR
EOF
INSTR="$FIXED"

# ------------------------------------------------------------------ settings

load_settings U "$USERCLAUDE/settings.json"
load_settings PS "$P/.claude/settings.json"
load_settings PL "$P/.claude/settings.local.json"

# --------------------------------------------------------------------- checks

O1=failed; O2=passed; O3=not_counted; O4=not_counted; O5=not_counted; O6=not_counted
O7=not_counted; O8=not_counted; O9=not_counted; O10=not_counted; O11=not_counted; O12=not_counted; O13=not_counted

# 1. a file loads
if printf '%s' "$INSTR" | grep -q '^launch|'; then O1=passed; fi

# 2. no stray file
if printf '%s' "$INSTR" | grep -q '^not_loaded|'; then O2=failed; fi

# 3. files are short (launch and on_demand files, plus the user's own file)
LOADED=$(printf '%s' "$INSTR" | awk -F'|' '$1 != "not_loaded" { print substr($0, length($1) + length($2) + 3) }')
[ $USER_HAS = 1 ] && LOADED="$USERFILE$NL$LOADED"
LOADED=$(printf '%s\n' "$LOADED" | awk 'NF && !seen[$0]++')
if [ -n "$LOADED" ]; then
    O3=passed
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        [ "$(nlines "$f")" -ge 200 ] && O3=failed
    done <<EOF
$LOADED
EOF
fi

# 4. settings valid
any4=0; bad4=0
if [ $U_EXISTS = 1 ]; then any4=1; [ $U_ERR = 1 ] && bad4=1; fi
if [ $PS_EXISTS = 1 ]; then any4=1; [ $PS_ERR = 1 ] && bad4=1; fi
if [ $PL_EXISTS = 1 ]; then any4=1; [ $PL_ERR = 1 ] && bad4=1; fi
if [ $any4 = 1 ]; then if [ $bad4 = 1 ]; then O4=failed; else O4=passed; fi; fi

# 5. .env denied
if [ $U_ERR = 0 ] && denies_env U; then
    O5=passed
else
    covered=0
    if [ $PS_ERR = 0 ] && denies_env PS; then covered=1; fi
    if [ $PL_ERR = 0 ] && denies_env PL; then covered=1; fi
    if [ $covered = 1 ]; then O5=passed
    elif [ $U_ERR = 1 ] || [ $PS_ERR = 1 ] || [ $PL_ERR = 1 ]; then O5=not_counted
    else O5=failed; fi
fi

# 6. bypass is not the default (user file only)
if [ $U_ERR = 1 ]; then O6=not_counted
else
    O6=passed
    [ "$(sget U /permissions/defaultMode)" = "string${TAB}bypassPermissions" ] && O6=failed
fi

# 7. no allow-all rule
fail7=0; err7=0
for pre in U PS PL; do
    eval "e=\$${pre}_ERR; x=\$${pre}_EXISTS"
    if [ "$e" = 1 ]; then err7=1; continue; fi
    [ "$x" = 1 ] && allows_all $pre && fail7=1
done
if [ $fail7 = 1 ]; then O7=failed; elif [ $err7 = 1 ]; then O7=not_counted; else O7=passed; fi

# 8. sandbox on (macOS / Linux behaviour; the Windows edition is always not counted here)
state8=off; unread8=0
for pre in PL PS U; do
    eval "e=\$${pre}_ERR"
    if [ "$e" = 1 ]; then unread8=1; state8=unread; break; fi
    r=$(sget $pre /sandbox/enabled)
    if [ "$r" = "bool${TAB}true" ]; then state8=on; break; fi
    if [ "$r" = "bool${TAB}false" ]; then state8=off; break; fi
done
case "$state8" in
    on) O8=passed ;;
    unread) O8=not_counted ;;
    *) O8=failed ;;
esac

# 9. names a verify command
VERIFY_RE='(^|[^A-Za-z0-9_])(npm|pnpm|yarn|bun)[ \t]+(run[ \t]+)?(test|lint|build|typecheck|type-check|check|verify)([^A-Za-z0-9_]|$)'
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(npm|pnpm|yarn|bun)[ \t]+run[ \t]+(test|lint|build|typecheck|check|verify)[A-Za-z0-9_:.-]*"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])npx[ \t]+(jest|vitest|eslint|tsc|playwright|cypress|mocha)([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(pytest|py[.]test|unittest|ruff|flake8|pylint|mypy|pyright)(\$|[^A-Za-z0-9_-])"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(jest|vitest|eslint|tsc|rspec|rubocop|phpunit|shellcheck|golangci-lint|xcodebuild|ctest)(\$|[^A-Za-z0-9_-])"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])make[ \t]+(test|tests|lint|build|check|ci|all|verify|fmt|format)([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(go|cargo|dotnet|swift|deno)[ \t]+(test|build|vet|check|clippy|lint)([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(mvn|gradle)[ \t]+[A-Za-z0-9_:-]+|([.]/)?gradlew([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(tox|nox|pre-commit)[ \t]+(run|-e|-s)([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])(uv|poetry|pipenv|bundle)[ \t]+(run|exec)[ \t]+[^ \t]+"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])playwright[ \t]+test([^A-Za-z0-9_]|\$)|(^|[^A-Za-z0-9_])cypress[ \t]+run([^A-Za-z0-9_]|\$)|(^|[^A-Za-z0-9_])terraform[ \t]+(validate|plan)([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|([.]/|(^|[^A-Za-z0-9_])(bash|sh)[ \t]+)[A-Za-z0-9_./-]*(test|lint|check|verify|build)[A-Za-z0-9_./-]*[.]sh([^A-Za-z0-9_]|\$)"
VERIFY_RE="$VERIFY_RE|(^|[^A-Za-z0-9_])python3?[ \t]+(-m[ \t]+)?[A-Za-z0-9_./-]*test[A-Za-z0-9_./-]*"
export VERIFY_RE

has_code=0
for sign in package.json pyproject.toml setup.py setup.cfg requirements.txt Pipfile Makefile Cargo.toml go.mod pom.xml build.gradle build.gradle.kts Gemfile composer.json CMakeLists.txt tsconfig.json deno.json mix.exs Package.swift tox.ini pytest.ini; do
    [ -f "$P/$sign" ] && has_code=1
done
has_launch=0
printf '%s' "$INSTR" | grep -q '^launch|' && has_launch=1
if [ $has_code = 0 ]; then
    O9=not_counted
elif [ $has_launch = 0 ]; then
    O9=not_counted
else
    TEXTS=$(printf '%s' "$INSTR" | awk -F'|' '$1 == "launch" { print substr($0, length($1) + length($2) + 3) }')
    [ $USER_HAS = 1 ] && TEXTS="$TEXTS$NL$USERFILE"
    TEXTS="$TEXTS$NL$(printf '%s%s' "$PROJ_IMP" "$USER_IMP" | awk -F'|' '$5 == 1 && $4 == 1 { print $1 }')"
    hit=0
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        if prep "$f" | awk 'BEGIN { re = ENVIRON["VERIFY_RE"] } $0 ~ re { found = 1 } END { exit found ? 0 : 1 }'; then hit=1; break; fi
    done <<EOF
$TEXTS
EOF
    if [ $hit = 1 ]; then O9=passed; else O9=failed; fi
fi

# 10. no missing references
if [ -z "$LOADED" ]; then
    O10=not_counted
else
    O10=passed
    REPOROOT="$P"
    d="$P"
    while :; do
        if [ -d "$d/.git" ]; then REPOROOT="$d"; break; fi
        if [ -f "$d/.git" ]; then
            ptr=$(prep "$d/.git" | sed 's/\\/\//g' | sed -n '1p' | sed 's/^[ \t]*//;s/[ \t]*$//')
            case "$ptr" in
                gitdir:*/.git/worktrees/*) REPOROOT=$(printf '%s' "${ptr#gitdir:}" | sed 's/^[ \t]*//' | sed 's|/\.git/worktrees/.*||'); ;;
                *) REPOROOT="$d" ;;
            esac
            break
        fi
        [ "$d" = "/" ] && break
        d=$(dirname "$d")
    done
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        isuser=0; [ "$f" = "$USERFILE" ] && isuser=1
        ments=$(prep "$f" | awk "$MENT_AWK")
        [ -n "$ments" ] || continue
        while IFS="$TAB" read -r ln m; do
            [ -n "$m" ] || continue
            anyexist=0; parentdir=0
            case "$m" in
                "~/"*) places="$HOMEDIR" ;;
                *) if [ $isuser = 1 ]; then places="$(dirname "$f")"; else places="$(dirname "$f")$NL$P$NL$REPOROOT"; fi ;;
            esac
            while IFS= read -r place; do
                [ -n "$place" ] || continue
                t=$(expand_path "$m" "$place")
                [ -e "$t" ] && anyexist=1
                [ -d "$(dirname "$t")" ] && parentdir=1
            done <<EOF3
$places
EOF3
            if [ $anyexist = 0 ] && [ $parentdir = 1 ]; then O10=failed; fi
        done <<EOF2
$ments
EOF2
    done <<EOF
$LOADED
EOF
    if printf '%s%s' "$PROJ_IMP" "$USER_IMP" | awk -F'|' '$4 == 0 { f = 1 } END { exit f ? 0 : 1 }'; then O10=failed; fi
fi

# 11. imports are small
IMPS=$(printf '%s%s' "$PROJ_IMP" "$USER_IMP" | awk -F'|' '$5 == 1 && $4 == 1 && !seen[$1]++ { print $1 }')
if [ -z "$IMPS" ]; then
    O11=not_counted
else
    O11=passed
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        [ "$(nlines "$f")" -gt 200 ] && O11=failed
    done <<EOF
$IMPS
EOF
fi

# 12. memory fits
dashname() {  # Python re.sub(r"[^A-Za-z0-9]", "-") works per code point: fold UTF-8 sequences first
    printf '%s' "$1" | sed \
        -e "s/$(printf '[\360-\364][\200-\277][\200-\277][\200-\277]')/-/g" \
        -e "s/$(printf '[\340-\357][\200-\277][\200-\277]')/-/g" \
        -e "s/$(printf '[\302-\337][\200-\277]')/-/g" \
        -e 's/[^A-Za-z0-9]/-/g'
}
REPOROOT_FOR_MEMORY="$P"
d="$P"
while :; do
    if [ -d "$d/.git" ]; then REPOROOT_FOR_MEMORY="$d"; break; fi
    if [ -f "$d/.git" ]; then
        ptr=$(prep "$d/.git" | sed 's/\\/\//g' | sed -n '1p' | sed 's/^[ \t]*//;s/[ \t]*$//')
        case "$ptr" in
            gitdir:*/.git/worktrees/*) REPOROOT_FOR_MEMORY=$(printf '%s' "${ptr#gitdir:}" | sed 's/^[ \t]*//' | sed 's|/\.git/worktrees/.*||') ;;
            *) REPOROOT_FOR_MEMORY="$d" ;;
        esac
        break
    fi
    [ "$d" = "/" ] && break
    d=$(dirname "$d")
done
MEM="$USERCLAUDE/projects/$(dashname "$REPOROOT_FOR_MEMORY")/memory/MEMORY.md"
if [ -f "$MEM" ]; then
    O12=passed
    ml=$(nlines "$MEM")
    mb=$(wc -c < "$MEM" | tr -d ' ')
    if [ "$ml" -gt 200 ] || [ "$mb" -gt 25000 ]; then O12=failed; fi
fi

# 13. skills have descriptions
SKILL_AWK='
function strip(x) { sub(/^[ \t\r\f]+/, "", x); sub(/[ \t\r\f]+$/, "", x); return x }
{ l[NR] = $0 }
END {
    if (NR == 0 || strip(l[1]) != "---") { print "NONE"; exit }
    n = 0; closed = 0
    for (i = 2; i <= NR; i++) { t = strip(l[i]); if (t == "---" || t == "...") { closed = 1; break } b[++n] = l[i] }
    if (!closed) { print "NONE"; exit }
    for (k = 1; k <= n; k++) {
        if (match(b[k], /^description[ \t\r\f]*:/)) {
            val = strip(substr(b[k], RLENGTH + 1))
            if (val == "" || val == ">" || val == "|" || val == ">-" || val == "|-" || val == ">+" || val == "|+") {
                val = ""
                for (m = k + 1; m <= n; m++) {
                    if (strip(b[m]) != "" && substr(b[m], 1, 1) != " " && substr(b[m], 1, 1) != "\t") break
                    part = strip(b[m]); if (part != "") val = (val == "" ? part : val " " part)
                }
            }
            while (val ~ /^["\047]/) val = substr(val, 2)
            while (val ~ /["\047]$/) val = substr(val, 1, length(val) - 1)
            val = strip(val)
            print (val == "" ? "NONE" : "DESC")
            exit
        }
    }
    print "NONE"
}'
SKILLS=""
for base in "$USERCLAUDE/skills" "$P/.claude/skills"; do
    [ -d "$base" ] || continue
    for sd in "$base"/*/; do
        sd=${sd%/}
        [ -d "$sd" ] && [ -f "$sd/SKILL.md" ] && SKILLS="$SKILLS$sd/SKILL.md$NL"
    done
done
SKILLS=$(printf '%s\n' "$SKILLS" | awk 'NF && !seen[$0]++')
if [ -n "$SKILLS" ]; then
    O13=passed
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        r=$(prep "$f" | awk "$SKILL_AWK")
        [ "$r" = DESC ] || O13=failed
    done <<EOF
$SKILLS
EOF
fi

# ------------------------------------------------------------------- output

PASSED=0; COUNTED=0
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13; do
    eval "o=\$O$n"
    case "$o" in passed) PASSED=$((PASSED + 1)); COUNTED=$((COUNTED + 1)) ;; failed) COUNTED=$((COUNTED + 1)) ;; esac
done

esc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }

# A string as json.dumps writes it (ensure_ascii): non-ASCII as \uXXXX, control characters escaped.
JSTR_AWK='
function hx(h,   v, i, c) { v = 0; for (i = 1; i <= 2; i++) { c = index("0123456789abcdef", substr(h, i, 1)) - 1; v = v * 16 + c } return v }
{ for (i = 1; i <= NF; i++) b[++n] = hx($i) }
END {
    out = ""; i = 1
    while (i <= n) {
        c = b[i]
        if (c < 128) {
            if (c == 34) out = out "\\\""
            else if (c == 92) out = out "\\\\"
            else if (c == 8) out = out "\\b"
            else if (c == 12) out = out "\\f"
            else if (c == 10) out = out "\\n"
            else if (c == 13) out = out "\\r"
            else if (c == 9) out = out "\\t"
            else if (c < 32) out = out sprintf("\\u%04x", c)
            else out = out sprintf("%c", c)
            i++
        } else {
            if (c >= 240) { cp = (c - 240) * 262144 + (b[i + 1] - 128) * 4096 + (b[i + 2] - 128) * 64 + (b[i + 3] - 128); i += 4 }
            else if (c >= 224) { cp = (c - 224) * 4096 + (b[i + 1] - 128) * 64 + (b[i + 2] - 128); i += 3 }
            else { cp = (c - 192) * 64 + (b[i + 1] - 128); i += 2 }
            if (cp > 65535) { cp -= 65536; out = out sprintf("\\u%04x\\u%04x", 55296 + int(cp / 1024), 56320 + cp % 1024) }
            else out = out sprintf("\\u%04x", cp)
        }
    }
    print out
}'
jstr() { printf '%s' "$1" | od -An -v -tx1 | awk "$JSTR_AWK"; }

# The fixed text of the checks comes from the generated block at the top of this file.
while IFS="$TAB" read -r n t s src; do
    [ -n "$n" ] || continue
    printf -v "TITLE$n" '%s' "$t"
    printf -v "SHORT$n" '%s' "$s"
    printf -v "SOURCE$n" '%s' "$src"
done <<EOF
$DATA
EOF

if [ $JSON = 1 ]; then
    printf '{\n  "folders": [\n    "%s"\n  ],\n  "score": {\n    "passed": %s,\n    "counted": %s\n  },\n  "checks": [\n' "$(jstr "$P")" "$PASSED" "$COUNTED"
    for n in 1 2 3 4 5 6 7 8 9 10 11 12 13; do
        eval "o=\$O$n; t=\$TITLE$n; s=\$SHORT$n; src=\$SOURCE$n"
        printf '    {\n      "number": %s,\n      "title": "%s",\n      "short": "%s",\n      "outcome": "%s",\n      "found": [],\n      "change": [],\n      "reason": "",\n      "source": "%s"\n    }' "$n" "$(esc "$t")" "$(esc "$s")" "$o" "$(esc "$src")"
        if [ $n -lt 13 ]; then printf ',\n'; else printf '\n'; fi
    done
    printf '  ]\n}\n'
else
    echo "Claude Code setup check (bash edition: outcomes only, no wording, no PDF)"
    echo "Folder checked: $P"
    if [ $COUNTED -gt 0 ]; then echo "Score: $PASSED of $COUNTED checks passed"; else echo "No score can be given"; fi
    for n in 1 2 3 4 5 6 7 8 9 10 11 12 13; do
        eval "o=\$O$n; t=\$TITLE$n"
        echo "Check $n. $t: $o"
    done
    echo "Data checksum: $(printf '%s\n' "$DATA" | cksum | cut -d' ' -f1)"
fi
exit 0
