#!/usr/bin/env python3
"""Where the packages lag: Sunlight's own templates behind their
project's newest tag, and the mirror behind the templates on next.

Usage: packages-behind.py SRCPKGS-DIR [REPODATA-FILE]

SRCPKGS-DIR is the srcpkgs/ directory of the next branch. REPODATA-FILE
is the mirror's x86_64-repodata, already decompressed to a tar file;
without it only the first half runs. The report is Markdown on stdout.
Tags are read with gh(1) (GH_TOKEN or a login).

Nothing here needs judgement, so nothing here asks a model: both halves
are comparisons of two version strings.
"""
import json, os, plistlib, re, subprocess, sys, tarfile

ORG = "sunlightlinux"
# Template -> (repository, how its tags look, how the template names the
# release it packages).
OWN = {
    "slinit": ("slinit", r"^v(\d+\.\d+\.\d+)$", "version"),
    "slpam": ("slpam", r"^v(\d+\.\d+\.\d+)$", "version"),
    "slinstaller": ("slinstaller", r"^v(\d+\.\d+\.\d+)$", "version"),
    "linux-next": ("slkernel", r"^(\d+\.\d+\.\d+-lowlatency-sunlight-n\d+)$", "_kernver"),
    "linux-next-full": ("slkernel", r"^(\d+\.\d+\.\d+-lowlatency-sunlight-nf\d+)$", "_kernver"),
}
MAX_LIST = 80


def vkey(v):
    """Order version strings the way their numbers read: 1.10 after 1.9,
    nf10 after nf9. Not xbps's full rules; enough to say which side of a
    difference is the newer one, and the report prints both sides."""
    def parts(s):
        return [(0, int(p)) if p.isdigit() else (1, p) for p in re.findall(r"\d+|[A-Za-z]+", s)]
    # version_revision: the revision decides only between equal versions
    # (2.12_3 is older than 2.12.1_2).
    ver, sep, rev = v.rpartition("_")
    if sep and rev.isdigit():
        return (parts(ver), int(rev))
    return (parts(v), 0)


def template_vars(path):
    """version, revision and the _vars of a template, with ${_var} and
    $var substituted when the value is a literal. None for a value that
    is computed."""
    raw = {}
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    for m in re.finditer(r'^([A-Za-z_][A-Za-z0-9_]*)=("?)([^\n"]*)\2\s*$', text, re.M):
        raw.setdefault(m.group(1), m.group(3))

    def resolve(name, depth=0):
        v = raw.get(name)
        if v is None or depth > 5:
            return None
        def sub(m):
            r = resolve(m.group(1) or m.group(2), depth + 1)
            if r is None:
                raise KeyError(name)
            return r
        try:
            v = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", sub, v)
        except KeyError:
            return None
        return None if re.search(r"[$`(]", v) else v

    return {k: resolve(k) for k in raw if k in ("version", "revision") or k.startswith("_")}


def gh_tags(repo):
    out = subprocess.run(
        ["gh", "api", "--paginate", f"repos/{ORG}/{repo}/tags?per_page=100", "--jq", ".[].name"],
        capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return out.stdout.split()


def own(srcpkgs):
    rows, problems = [], []
    tags = {}
    for pkg, (repo, pattern, var) in OWN.items():
        v = template_vars(os.path.join(srcpkgs, pkg, "template"))
        have = v and v.get(var)
        if not have:
            problems.append(f"`{pkg}`: `{var}` not read from its template")
            continue
        if repo not in tags:
            tags[repo] = gh_tags(repo)
        if tags[repo] is None:
            problems.append(f"`{pkg}`: the tags of {repo} could not be listed")
            continue
        found = [m.group(1) for t in tags[repo] if (m := re.match(pattern, t))]
        if not found:
            problems.append(f"`{pkg}`: no tag of {repo} matches `{pattern}`")
            continue
        newest = max(found, key=vkey)
        rows.append((pkg, have, newest, vkey(have) < vkey(newest)))
    print("### Sunlight's own packages against their newest tag\n")
    behind = [r for r in rows if r[3]]
    if behind:
        print("| Package | Template on next | Newest tag |\n|---|---|---|")
        for pkg, have, newest, _ in behind:
            print(f"| `{pkg}` | {have} | **{newest}** |")
    else:
        print("Every template packages its project's newest tag: " +
              ", ".join(f"`{p}` {h}" for p, h, _, _ in rows) + ".")
    for p in problems:
        print(f"- Not checked: {p}")
    print()
    return bool(behind)


def mirror(srcpkgs, repodata):
    with tarfile.open(repodata) as t:
        index = plistlib.load(t.extractfile("index.plist"))
    behind, ahead, gone, unread = [], [], [], 0
    for name, meta in sorted(index.items()):
        pkgver = meta.get("pkgver", "")
        have = pkgver[len(name) + 1:] if pkgver.startswith(name + "-") else pkgver
        tpl = os.path.join(srcpkgs, name, "template")  # a subpackage is a symlink to its template's directory
        if not os.path.exists(tpl):
            gone.append(f"`{name}` {have}")
            continue
        v = template_vars(tpl)
        if not v or not v.get("version") or not v.get("revision"):
            unread += 1
            continue
        want = f"{v['version']}_{v['revision']}"
        if want == have:
            continue
        (behind if vkey(have) < vkey(want) else ahead).append(f"`{name}` {have} -> {want}")

    def section(title, items, note=""):
        print(f"### {title}: {len(items)}\n")
        if note:
            print(note + "\n")
        if items:
            print(", ".join(items[:MAX_LIST]) + (f", and {len(items) - MAX_LIST} more" if len(items) > MAX_LIST else "") + "\n")

    print(f"The mirror's index holds {len(index)} packages.\n")
    section("Mirror behind next (mirror -> template)", behind,
            "A rebuild and a publish bring these up to date. Void updates dozens of "
            "templates a day, so this list is never empty for long; what matters is what is on it.")
    section("Mirror ahead of next", ahead,
            "The mirror serves something newer than the template: next was rebased over it, "
            "or the package was published from another tree.")
    section("On the mirror, no template on next", gone)
    if unread:
        print(f"_{unread} packages not compared: their template computes its version._\n")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    srcpkgs = sys.argv[1]
    if not os.path.isdir(srcpkgs):
        sys.exit(f"packages-behind: {srcpkgs} is not a directory")
    own(srcpkgs)
    if len(sys.argv) > 2:
        mirror(srcpkgs, sys.argv[2])


if __name__ == "__main__":
    main()
