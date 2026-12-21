#!/usr/bin/env python3
"""Resolve the one kind of conflict "Sync next" meets every day.

Sunlight's delta bumps `revision=` in every Void template it changes.
When Void then updates one of those packages, it changes `version=`
(and `revision=`, back to 1) on the neighbouring line, and git sees both
sides edit the same lines. The answer is always the same: Void's version
and checksum, a revision one above Void's, and Sunlight's other changes
untouched -- which git has already merged, since they sit elsewhere.
When the version stays the one Sunlight already built (Void only raised
its revision, for a rebuild), the revision goes one above Sunlight's as
well: Void's + 1 alone could land below a package already on the mirror,
which xbps would then never install (qemu 11.1.3_4 under _5, 2026-12-20).

Usage:
  resolve-template-conflict.py FILE...
      Resolve the diff3 conflict hunks in each srcpkgs/<pkg>/template.
      Run inside a rebase with merge.conflictStyle=diff3: the HEAD side
      of a hunk is Void's (mainline-check plus the commits replayed so
      far), the other side is the Sunlight commit being replayed.

  resolve-template-conflict.py --fix-revisions UPSTREAM SUNLIGHT_BASE
      After the rebase: for every template the Sunlight commits change
      (UPSTREAM..HEAD), where the version equals Void's and the revision
      is not above it, set the revision to Void's + 1. This catches the
      case git merges silently: Void and Sunlight both moving revision
      from N to N+1. SUNLIGHT_BASE is unused today but kept so the
      workflow states which range it means. Prints the packages changed.

Anything else -- a hunk with another line, a value both sides changed
differently, a multi-line value, a file that is not a template -- is
refused with exit status 2, and the workflow pushes nothing. Those are
for a person (or a reviewed pull request), not for this script.
"""

import re
import subprocess
import sys

TEMPLATE = re.compile(r"^srcpkgs/[^/]+/template$")
HUNK = re.compile(
    r"^<<<<<<< [^\n]*\n(.*?)^\|\|\|\|\|\|\| [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n",
    re.S | re.M,
)
ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
# The keys a version update touches on Void's side.
KEYS = {"version", "revision", "checksum"}


class Refuse(Exception):
    pass


def parse(block, side):
    """A hunk side as an ordered list of (key, value), or refuse."""
    pairs = []
    for line in block.splitlines():
        m = ASSIGN.match(line)
        if not m:
            raise Refuse(f"{side} side has a line that is not key=value: {line!r}")
        key, value = m.groups()
        if key not in KEYS:
            raise Refuse(f"{side} side changes {key}=, not only version/revision/checksum")
        if value.startswith('"') and not value.endswith('"'):
            raise Refuse(f"{side} side has a multi-line {key}=")
        pairs.append((key, value))
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise Refuse(f"{side} side sets a key twice")
    return pairs


def resolve_hunk(void_b, base_b, sun_b):
    void = parse(void_b, "Void's")
    base = dict(parse(base_b, "the base"))
    sun = dict(parse(sun_b, "Sunlight's"))
    if set(sun) - {k for k, _ in void}:
        raise Refuse("Sunlight's side sets a key Void's side does not")
    out = {}
    for key, value in void:
        if key == "revision":
            continue
        b, s = base.get(key), sun.get(key)
        if s is None or s == b or s == value:
            out[key] = value
        elif value == b:
            out[key] = s
        else:
            raise Refuse(f"both sides changed {key}= differently")
    if "revision" in dict(void):
        out["revision"] = str(new_revision(dict(void), base, sun, out.get("version")))
    elif "revision" in sun:
        raise Refuse("Sunlight's side sets revision= but Void's side does not")
    return "".join(f"{key}={out[key]}\n" for key, _ in void)


def new_revision(void, base, sun, version):
    """Sunlight's change goes on top of Void's package, and never below a
    package Sunlight already built of the same version: that one may be
    on the mirror, and a lower revision would never reach the systems
    that have it."""
    vr, br, sr = void["revision"], base.get("revision"), sun.get("revision")
    if not vr.isdigit():
        raise Refuse(f"Void's revision is not a number: {vr!r}")
    rev = int(vr) + 1
    # A version outside the hunk is one neither side changed here.
    sun_version = sun.get("version", base.get("version"))
    if version is None or sun_version is None or version == sun_version:
        if sr is not None and not sr.isdigit():
            raise Refuse(f"Sunlight's revision is not a number: {sr!r}")
        if sr is not None:
            # Void raised its revision for a rebuild: build above both.
            # Otherwise Sunlight's own revision already sits above Void's.
            rev = max(rev, int(sr) + 1 if vr != br else int(sr))
    return rev


def resolve_file(path):
    if not TEMPLATE.match(path):
        raise Refuse("not a srcpkgs/<pkg>/template")
    text = open(path, encoding="utf-8").read()
    if not HUNK.search(text):
        raise Refuse("no diff3 conflict hunk (is merge.conflictStyle=diff3 set?)")
    result = HUNK.sub(lambda m: resolve_hunk(*m.groups()), text)
    if re.search(r"^(<<<<<<<|\|\|\|\|\|\|\||=======|>>>>>>>)( |$)", result, re.M):
        raise Refuse("conflict markers left after resolving")
    open(path, "w", encoding="utf-8").write(result)


def git(*args):
    return subprocess.run(("git",) + args, check=True, capture_output=True, text=True).stdout


def field(text, key):
    m = re.search(rf"^{key}=(.*)$", text, re.M)
    return m.group(1) if m else None


def fix_revisions(upstream):
    changed = []
    for path in git("diff", "--name-only", "--diff-filter=M", upstream, "HEAD", "--", "srcpkgs/*/template").split():
        if not TEMPLATE.match(path):
            continue
        void = git("show", f"{upstream}:{path}")
        ours = open(path, encoding="utf-8").read()
        if field(void, "version") != field(ours, "version"):
            continue
        vr, orr = field(void, "revision"), field(ours, "revision")
        if not (vr and vr.isdigit() and orr and orr.isdigit()):
            continue
        if int(orr) <= int(vr):
            ours = re.sub(r"^revision=\d+$", f"revision={int(vr) + 1}", ours, count=1, flags=re.M)
            open(path, "w", encoding="utf-8").write(ours)
            changed.append(f"{path.split('/')[1]} {field(ours, 'version')}_{orr} -> _{int(vr) + 1}")
    print("\n".join(changed))


def main(argv):
    if len(argv) == 3 and argv[0] == "--fix-revisions":
        fix_revisions(argv[1])
        return 0
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 1
    status = 0
    for path in argv:
        try:
            resolve_file(path)
            print(f"resolved {path}")
        except Refuse as e:
            print(f"::error file={path}::not resolved automatically: {e}")
            status = 2
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
