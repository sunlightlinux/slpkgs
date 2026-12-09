#!/bin/sh
# Checks the Markdown documents of this branch, which holds documentation
# only: every relative link names a file or directory that exists, and no
# document carries a typographic quote (the host editors turn ' and " into
# them, and they break copy-pasted commands).
#
# Run from the top of the checkout. Needs GNU grep with -P and a UTF-8
# locale; the script sets one, because in the C locale grep rejects the
# pattern and the quote check would pass without having looked.
set -eu
export LC_ALL=C.UTF-8
bad=0
for f in $(git ls-files '*.md'); do
    d=$(dirname "$f")
    links=$(grep -oE '\]\([^)[:space:]]+\)' "$f" | sed -E 's/^\]\(//; s/\)$//; s/#.*//') || true
    while IFS= read -r l; do
        case "$l" in ''|*://*|mailto:*) continue ;; esac
        case "$l" in /*) p=".$l" ;; *) p="$d/$l" ;; esac
        [ -e "$p" ] || { echo "$f: broken link $l"; bad=1; }
    done <<END
$links
END
    q=$(grep -nP '[\x{2018}\x{2019}\x{201C}\x{201D}]' "$f" | cut -d: -f1 | tr '\n' ' ') || true
    [ -z "$q" ] || { echo "$f: typographic quote on line(s) $q"; bad=1; }
done
[ "$bad" = 0 ] && echo "check-md: all checks passed"
exit "$bad"
